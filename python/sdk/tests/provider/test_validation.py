"""Tests for the protovalidate interceptors of the provider: requests and responses."""

from __future__ import annotations

import logging

import protovalidate
import pytest
from connectrpc.code import Code
from connectrpc.errors import ConnectError
from connectrpc.method import IdempotencyLevel, MethodInfo, StreamType
from connectrpc.request import Headers, RequestContext
from t0_provider_sdk._version import __version__
from t0_provider_sdk.api.tzero.v1.common.common_pb2 import Decimal
from t0_provider_sdk.api.tzero.v1.payment.provider_pb2 import (
    AppendLedgerEntriesRequest,
    PayoutResponse,
    UpdatePaymentResponse,
)
from t0_provider_sdk.provider.validate_response import (
    ValidationInterceptor,
    ValidationInterceptorSync,
)

from .predefined_rule import PredefinedRule
from .unevaluable_rule import UnevaluableRule
from .unevaluable_rule import cause as unevaluable_cause

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


# A valid request, for the tests about responses.
REQUEST = Decimal(exponent=2)


class FakeContext:
    """Minimal RequestContext stub for interceptor tests."""

    pass


# ---------------------------------------------------------------------------
# Server-side: request validation
# ---------------------------------------------------------------------------


async def _intercept(kind: str, request: object) -> tuple[ConnectError, list[object]]:
    """The error the async or sync interceptor raises for request, and the requests its handler got."""
    served: list[object] = []

    async def call_next(req, ctx):
        served.append(req)
        return REQUEST

    def call_next_sync(req, ctx):
        served.append(req)
        return REQUEST

    with pytest.raises(ConnectError) as exc_info:
        if kind == "async":
            await ValidationInterceptor().intercept_unary(call_next, request, FakeContext())
        else:
            ValidationInterceptorSync().intercept_unary_sync(call_next_sync, request, FakeContext())
    return exc_info.value, served


@pytest.mark.parametrize("kind", ["async", "sync"])
class TestRequestValidation:
    """A request that fails validation is refused with INVALID_ARGUMENT before the handler runs."""

    async def test_invalid_request(self, kind):
        with pytest.raises(protovalidate.ValidationError) as broken:
            protovalidate.validate(Decimal(exponent=100))
        [violation] = broken.value.violations

        error, served = await _intercept(kind, Decimal(exponent=100))

        assert error.code == Code.INVALID_ARGUMENT
        assert error.message == f"request validation failed: exponent: {violation.proto.message}"
        assert served == []

    async def test_rule_that_cannot_be_evaluated(self, kind):
        error, served = await _intercept(kind, UnevaluableRule())

        assert error.code == Code.INVALID_ARGUMENT
        assert error.message == f"request validation error: {unevaluable_cause()}"
        assert served == []

    async def test_predefined_rule_of_the_application(self, kind):
        """A rule the application declares in its own protos applies with no configuration."""
        error, served = await _intercept(kind, PredefinedRule(to="abc"))

        assert error.code == Code.INVALID_ARGUMENT
        assert error.message == "request validation failed: to: must start with 0x"
        assert served == []


# ---------------------------------------------------------------------------
# Server-side: response validation
# ---------------------------------------------------------------------------


class TestResponseValidation:
    """Test that the server interceptor validates provider responses."""

    @pytest.fixture
    def interceptor(self):
        return ValidationInterceptor()

    @pytest.mark.asyncio
    async def test_valid_response_passes(self, interceptor):
        response = Decimal(unscaled=100, exponent=2)

        async def call_next(req, ctx):
            return response

        result = await interceptor.intercept_unary(call_next, REQUEST, FakeContext())
        assert result is response

    @pytest.mark.asyncio
    async def test_invalid_response_returns_internal(self, interceptor):
        response = Decimal(exponent=100)  # outside [-8, 8]

        async def call_next(req, ctx):
            return response

        with pytest.raises(ConnectError) as exc_info:
            await interceptor.intercept_unary(call_next, REQUEST, FakeContext())
        assert exc_info.value.code == Code.INTERNAL
        assert "response validation failed" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_invalid_response_exponent_too_low(self, interceptor):
        response = Decimal(exponent=-20)

        async def call_next(req, ctx):
            return response

        with pytest.raises(ConnectError) as exc_info:
            await interceptor.intercept_unary(call_next, REQUEST, FakeContext())
        assert exc_info.value.code == Code.INTERNAL

    @pytest.mark.asyncio
    async def test_empty_response_without_constraints_passes(self, interceptor):
        response = UpdatePaymentResponse()

        async def call_next(req, ctx):
            return response

        result = await interceptor.intercept_unary(call_next, REQUEST, FakeContext())
        assert result is response

    @pytest.mark.asyncio
    async def test_boundary_exponent_values_pass(self, interceptor):
        for exp in [-8, 0, 8]:
            response = Decimal(exponent=exp)

            async def call_next(req, ctx, r=response):
                return r

            result = await interceptor.intercept_unary(call_next, REQUEST, FakeContext())
            assert result.exponent == exp

    @pytest.mark.asyncio
    async def test_boundary_exponent_values_fail(self, interceptor):
        for exp in [-9, 9]:
            response = Decimal(exponent=exp)

            async def call_next(req, ctx, r=response):
                return r

            with pytest.raises(ConnectError) as exc_info:
                await interceptor.intercept_unary(call_next, REQUEST, FakeContext())
            assert exc_info.value.code == Code.INTERNAL


class TestResponseValidationSync:
    """Test the sync variant of the server interceptor."""

    @pytest.fixture
    def interceptor(self):
        return ValidationInterceptorSync()

    def test_valid_response_passes(self, interceptor):
        response = Decimal(unscaled=100, exponent=2)
        result = interceptor.intercept_unary_sync(lambda req, ctx: response, REQUEST, FakeContext())
        assert result is response

    def test_invalid_response_returns_internal(self, interceptor):
        response = Decimal(exponent=100)
        with pytest.raises(ConnectError) as exc_info:
            interceptor.intercept_unary_sync(lambda req, ctx: response, REQUEST, FakeContext())
        assert exc_info.value.code == Code.INTERNAL


# ---------------------------------------------------------------------------
# Direct protovalidate sanity checks
# ---------------------------------------------------------------------------


class TestProtovalidateDirect:
    """Verify protovalidate catches violations on our proto messages."""

    def test_valid_decimal(self):
        protovalidate.validate(Decimal(exponent=2))

    def test_invalid_decimal(self):
        with pytest.raises(protovalidate.ValidationError):
            protovalidate.validate(Decimal(exponent=100))

    def test_valid_payout_response(self):
        msg = PayoutResponse()
        msg.accepted.CopyFrom(PayoutResponse.Accepted())
        protovalidate.validate(msg)

    def test_empty_append_ledger_request_fails(self):
        with pytest.raises(protovalidate.ValidationError):
            protovalidate.validate(AppendLedgerEntriesRequest())


# ---------------------------------------------------------------------------
# Logger override on the response-validation interceptor
# ---------------------------------------------------------------------------


class _CapturingHandler(logging.Handler):
    """Test handler that retains every emitted ``LogRecord``."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def request_context(method: str) -> RequestContext:
    """The context connectrpc gives an interceptor for a call of this ProviderService method."""
    info = MethodInfo(
        name=method,
        service_name="tzero.v1.payment.ProviderService",
        input=Decimal,
        output=Decimal,
        idempotency_level=IdempotencyLevel.UNKNOWN,
        stream_type=StreamType.UNARY,
    )
    return RequestContext(method=info, http_method="POST", request_headers=Headers())


class TestValidationInterceptorLogger:
    """Confirm the response interceptor logs validation failures with structured fields."""

    @pytest.fixture
    def captured(self) -> tuple[logging.Logger, _CapturingHandler]:
        logger = logging.getLogger(f"t0_provider_sdk.tests.{id(self)}")
        logger.setLevel(logging.DEBUG)
        # Don't bubble to the root logger — keeps test output clean.
        logger.propagate = False
        handler = _CapturingHandler()
        logger.addHandler(handler)
        yield logger, handler
        logger.removeHandler(handler)

    @pytest.mark.asyncio
    async def test_async_logs_one_error_record(self, captured):
        logger, handler = captured
        interceptor = ValidationInterceptor(logger=logger)
        response = Decimal(exponent=100)

        async def call_next(req, ctx):
            return response

        ctx = request_context("PayOut")
        with pytest.raises(ConnectError):
            await interceptor.intercept_unary(call_next, REQUEST, ctx)

        assert len(handler.records) == 1
        record = handler.records[0]
        assert record.levelno == logging.ERROR
        assert record.rpc_method == "tzero.v1.payment.ProviderService/PayOut"
        assert record.response_type == "tzero.v1.common.Decimal"
        assert "exponent" in record.violations.lower() or record.violations
        assert record.sdk_version == __version__

    def test_sync_logs_one_error_record(self, captured):
        logger, handler = captured
        interceptor = ValidationInterceptorSync(logger=logger)
        response = Decimal(exponent=100)
        ctx = request_context("PayOutSync")

        with pytest.raises(ConnectError):
            interceptor.intercept_unary_sync(lambda req, ctx: response, REQUEST, ctx)

        assert len(handler.records) == 1
        record = handler.records[0]
        assert record.levelno == logging.ERROR
        assert record.rpc_method == "tzero.v1.payment.ProviderService/PayOutSync"
        assert record.response_type == "tzero.v1.common.Decimal"
        assert record.sdk_version == __version__

    @pytest.mark.asyncio
    async def test_valid_response_does_not_log(self, captured):
        logger, handler = captured
        interceptor = ValidationInterceptor(logger=logger)
        response = Decimal(unscaled=100, exponent=2)

        async def call_next(req, ctx):
            return response

        await interceptor.intercept_unary(call_next, REQUEST, FakeContext())
        assert handler.records == []

    @pytest.mark.asyncio
    async def test_default_logger_when_none_provided(self):
        # Default name documented in handler / validate_response.
        default = logging.getLogger("t0_provider_sdk")
        handler = _CapturingHandler()
        default.addHandler(handler)
        previous_propagate = default.propagate
        default.propagate = False
        try:
            interceptor = ValidationInterceptor()  # no logger kwarg
            response = Decimal(exponent=100)

            async def call_next(req, ctx):
                return response

            with pytest.raises(ConnectError):
                await interceptor.intercept_unary(call_next, REQUEST, FakeContext())

            assert len(handler.records) == 1
            assert handler.records[0].levelno == logging.ERROR
        finally:
            default.removeHandler(handler)
            default.propagate = previous_propagate
