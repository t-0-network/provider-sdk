"""Tests for new_asgi_app / new_wsgi_app: the network public key check at startup, and how the
built app answers a call by the result of its signature check.

Mirrors Go's handler_test.go: a missing or malformed key fails at startup. The calls go to the app
in-process; the answer is read as the Connect error code ("ok" for a response).
"""

import asyncio
import io
import json
import logging
from urllib.parse import unquote

import pytest
from t0_provider_sdk._version import __version__
from t0_provider_sdk.crypto.keys import private_key_from_hex
from t0_provider_sdk.crypto.signer import new_signer_from_hex
from t0_provider_sdk.network.signing import _sign_request
from t0_provider_sdk.provider import (
    NetworkPublicKeyRequiredError,
    handler,
    handler_sync,
    new_asgi_app,
    new_wsgi_app,
)
from t0_provider_sdk.provider.health import HealthASGIApplication, HealthImpl, HealthImplSync, HealthWSGIApplication
from t0_provider_sdk.provider.interceptor import SignatureErrorInterceptor, SignatureErrorInterceptorSync
from t0_provider_sdk.provider.middleware import (
    DEFAULT_MAX_BODY_SIZE,
    new_verify_signature,
    signature_verification_middleware,
)
from tzero.v1.manage.kyc_sharing import file_pb2
from tzero.v1.manage.kyc_sharing.file_connect import KycFileServiceASGIApplication, KycFileServiceWSGIApplication
from tzero.v1.payment import provider_pb2 as payment_pb2
from tzero.v1.payment import quote_pb2
from tzero.v1.payment.provider_connect import ProviderServiceASGIApplication, ProviderServiceWSGIApplication
from tzero.v1.payment.quote_connect import (
    QuoteService,
    QuoteServiceASGIApplication,
    QuoteServiceSync,
    QuoteServiceWSGIApplication,
)

from ..valid_requests import pay_out
from .unevaluable_rule import TYPE_NAME as UNEVALUABLE_TYPE_NAME
from .unevaluable_rule import UnevaluableRule
from .unevaluable_rule import cause as unevaluable_cause

PRIVATE_KEY = "0x6b30303de7b26bfb1222b317a52113357f8bb06de00160b4261a2fef9c8b9bd8"
PUBLIC_KEY = "0x044fa1465c087aaf42e5ff707050b8f77d2ce92129c5f300686bdd3adfffe44567713bb7931632837c5268a832512e75599b6964f4484c9531c02e96d90384d9f0"
COMPRESSED_PUBLIC_KEY = (
    "0x" + private_key_from_hex(PRIVATE_KEY).public_key().export_key(format="SEC1", compress=True).hex()
)
OTHER_PUBLIC_KEY = "0x049bb924680bfba3f64d924bf9040c45dcc215b124b5b9ee73ca8e32c050d042c0bbd8dbb98e3929ed5bc2967f28c3a3b72dd5e24312404598bbf6c6cc47708dc7"

CHECK_PATH = "/grpc.health.v1.Health/Check"
PAY_OUT_PATH = "/tzero.v1.payment.ProviderService/PayOut"
PAY_OUT_BODY = pay_out().SerializeToString()

BUILDERS = [pytest.param(new_asgi_app, id="asgi"), pytest.param(new_wsgi_app, id="wsgi")]
TRANSPORTS = ["asgi", "wsgi"]


@pytest.mark.parametrize("build", BUILDERS)
@pytest.mark.parametrize("key", ["", "  \n"], ids=["empty", "whitespace only"])
def test_missing_key_is_rejected(build, key):
    with pytest.raises(NetworkPublicKeyRequiredError, match="network public key is not set"):
        build(key)


@pytest.mark.parametrize(
    ("register", "app_class"),
    [(handler, ProviderServiceASGIApplication), (handler_sync, ProviderServiceWSGIApplication)],
    ids=["handler", "handler_sync"],
)
def test_service_must_not_be_none(register, app_class):
    with pytest.raises(ValueError, match="^service must not be null$"):
        register(app_class, None)


def test_network_public_key_required_error_is_importable_from_handler():
    """1.2.0 and 1.2.1 had it in this module's namespace; code that imports it from there still works."""
    from t0_provider_sdk.provider.handler import NetworkPublicKeyRequiredError as FromHandler

    assert FromHandler is NetworkPublicKeyRequiredError


@pytest.mark.parametrize("build", BUILDERS)
@pytest.mark.parametrize(
    "key",
    [
        "0xnot-a-key",
        "0x",
        PUBLIC_KEY[:-2],
        "0x04" + "00" * 64,
        "0x02" + PUBLIC_KEY[4:],
        PUBLIC_KEY[:40] + " " + PUBLIC_KEY[40:],
    ],
    ids=["non-hex", "prefix only", "truncated", "off-curve", "02 prefix on 65 bytes", "whitespace inside"],
)
def test_malformed_key_is_rejected(build, key):
    with pytest.raises(ValueError, match="invalid network public key") as exc_info:
        build(key)
    assert not isinstance(exc_info.value, NetworkPublicKeyRequiredError)


@pytest.mark.parametrize("build", BUILDERS)
@pytest.mark.parametrize(
    "key",
    [PUBLIC_KEY, f"  {PUBLIC_KEY}\n", "0X" + PUBLIC_KEY[2:], COMPRESSED_PUBLIC_KEY],
    ids=["valid", "valid with surrounding whitespace", "0X prefix", "compressed"],
)
def test_valid_key_builds_an_app(build, key):
    assert callable(build(key))


class _StubProviderService:
    async def pay_out(self, request, ctx):
        return payment_pb2.PayoutResponse()

    async def update_payment(self, request, ctx):
        return payment_pb2.UpdatePaymentResponse()

    async def update_limit(self, request, ctx):
        return payment_pb2.UpdateLimitResponse()

    async def append_ledger_entries(self, request, ctx):
        return payment_pb2.AppendLedgerEntriesResponse()

    async def approve_payment_quotes(self, request, ctx):
        return payment_pb2.ApprovePaymentQuoteResponse()


class _StubProviderServiceSync:
    def pay_out(self, request, ctx):
        return payment_pb2.PayoutResponse()

    def update_payment(self, request, ctx):
        return payment_pb2.UpdatePaymentResponse()

    def update_limit(self, request, ctx):
        return payment_pb2.UpdateLimitResponse()

    def append_ledger_entries(self, request, ctx):
        return payment_pb2.AppendLedgerEntriesResponse()

    def approve_payment_quotes(self, request, ctx):
        return payment_pb2.ApprovePaymentQuoteResponse()


def _signed_headers(**override: str) -> dict[str, str]:
    """Headers signing an empty body (an empty request message) with PRIVATE_KEY."""
    headers = dict(_sign_request(new_signer_from_hex(PRIVATE_KEY), b"", None).items())
    headers.update(override)
    return headers


def _answer(status: int, body: bytes) -> tuple[str, str]:
    if status == 200:
        return "ok", ""
    error = json.loads(body)
    return error["code"], error.get("message", "")


async def _send_asgi(
    app, path: str, headers: dict[str, str], body: bytes = b"", content_type: str = "application/proto"
) -> list[dict]:
    scope = {
        "type": "http",
        "method": "POST",
        "path": path,
        "root_path": "",
        "query_string": b"",
        "headers": [(b"content-type", content_type.encode())] + [(k.encode(), v.encode()) for k, v in headers.items()],
        "extensions": {"http.response.trailers": {}},  # gRPC needs trailers
    }
    request = [{"type": "http.request", "body": body, "more_body": False}]
    sent = []

    async def receive():
        # As an ASGI server's: the body, then nothing while the client stays connected.
        if request:
            return request.pop()
        await asyncio.Event().wait()

    async def send(message):
        sent.append(message)

    await app(scope, receive, send)
    return sent


async def _call_asgi(
    app, path: str, headers: dict[str, str], body: bytes = b"", content_type: str = "application/proto"
) -> tuple[str, str]:
    sent = await _send_asgi(app, path, headers, body, content_type)
    return _answer(sent[0]["status"], b"".join(m.get("body", b"") for m in sent[1:]))


def _call_wsgi(
    app, path: str, headers: dict[str, str], body: bytes = b"", content_type: str = "application/proto"
) -> tuple[str, str]:
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": path,
        "SCRIPT_NAME": "",
        "CONTENT_TYPE": content_type,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
        "wsgi.errors": io.StringIO(),
    }
    for name, value in headers.items():
        environ["HTTP_" + name.upper().replace("-", "_")] = value
    statuses = []

    def start_response(status, response_headers, exc_info=None):
        statuses.append(int(status.split()[0]))

    response = b"".join(app(environ, start_response))
    return _answer(statuses[0], response)


def _call(
    transport: str,
    headers: dict[str, str],
    *options,
    path: str = CHECK_PATH,
    body: bytes = b"",
    content_type: str = "application/proto",
) -> tuple[str, str]:
    """Call new_asgi_app / new_wsgi_app, with a ProviderService registered with the given options."""
    if transport == "asgi":
        app = new_asgi_app(PUBLIC_KEY, handler(ProviderServiceASGIApplication, _StubProviderService(), *options))
        return asyncio.run(_call_asgi(app, path, headers, body, content_type))
    app = new_wsgi_app(PUBLIC_KEY, handler_sync(ProviderServiceWSGIApplication, _StubProviderServiceSync(), *options))
    return _call_wsgi(app, path, headers, body, content_type)


@pytest.mark.parametrize("transport", TRANSPORTS)
@pytest.mark.parametrize(
    ("public_key", "code"),
    [
        (PUBLIC_KEY, "ok"),
        (COMPRESSED_PUBLIC_KEY, "ok"),
        ("0X" + PUBLIC_KEY[2:], "ok"),
        ("0xnot-a-key", "unauthenticated"),
        (PUBLIC_KEY[:-1], "unauthenticated"),
        (PUBLIC_KEY[:40] + " " + PUBLIC_KEY[40:], "unauthenticated"),
        (PUBLIC_KEY + "zz", "unauthenticated"),
        ("0x", "unauthenticated"),
        ("0x02" + PUBLIC_KEY[4:], "unauthenticated"),
        (PUBLIC_KEY[:-2], "unauthenticated"),
        ("0x04" + "00" * 64, "unauthenticated"),
        (OTHER_PUBLIC_KEY, "unauthenticated"),
    ],
    ids=[
        "uncompressed",
        "compressed",
        "0X prefix",
        "not hex",
        "odd length",
        "whitespace inside",
        "trailing junk",
        "prefix only",
        "02 prefix on 65 bytes",
        "wrong length",
        "off-curve",
        "other key",
    ],
)
def test_public_key_header(transport, public_key, code):
    """X-Public-Key: either form of the network key passes; anything else present (not hex, not a key,
    another key) is unauthenticated."""
    assert _call(transport, _signed_headers(**{"x-public-key": public_key}))[0] == code


@pytest.mark.parametrize("transport", TRANSPORTS)
def test_missing_public_key_header(transport):
    headers = _signed_headers()
    del headers["x-public-key"]
    assert _call(transport, headers)[0] == "invalid_argument"


@pytest.mark.parametrize("transport", TRANSPORTS)
@pytest.mark.parametrize("timestamp", ["-1", str(2**63), str(2**64), "+1"])
def test_malformed_timestamp_is_a_bad_request(transport, timestamp):
    assert _call(transport, _signed_headers(**{"x-signature-timestamp": timestamp}))[0] == "invalid_argument"


@pytest.mark.parametrize("transport", TRANSPORTS)
@pytest.mark.parametrize("content_type", ["application/proto", "application/json"])
def test_body_over_the_limit_is_resource_exhausted(transport, content_type):
    body = b"\x00" * (DEFAULT_MAX_BODY_SIZE + 1)
    assert _call(transport, _signed_headers(), body=body, content_type=content_type) == (
        "resource_exhausted",
        f"max payload size of {DEFAULT_MAX_BODY_SIZE} bytes exceeded",
    )


def test_body_over_the_limit_is_resource_exhausted_over_grpc():
    """The interceptor answers before connectrpc reads the body, so the answer is the interceptor's,
    not a decoding error ("unary request has zero messages")."""
    app = new_asgi_app(PUBLIC_KEY, handler(ProviderServiceASGIApplication, _StubProviderService()))
    body = b"\x00" * (DEFAULT_MAX_BODY_SIZE + 1)
    sent = asyncio.run(_send_asgi(app, CHECK_PATH, _signed_headers(), body, "application/grpc"))
    statuses = [v for m in sent for k, v in m.get("headers", []) if k == b"grpc-status"]
    assert statuses == [b"8"]  # RESOURCE_EXHAUSTED


# A client that sends one byte over this limit and then nothing, without ending the body.
OPEN_BODY_LIMIT = 16
# How soon the answer to such a client must be out.
ANSWER_TIMEOUT = 1.0


def _start_open_body_call(protocol: str, headers: dict[str, str]):
    """Calls a new_asgi_app limited to OPEN_BODY_LIMIT bytes from a client that sends one byte over
    the limit and then stalls. Returns the call's task, the messages it has sent, and the event that
    ends the body."""
    app = new_asgi_app(PUBLIC_KEY, max_body_size=OPEN_BODY_LIMIT)
    grpc = protocol == "grpc"
    scope = {
        "type": "http",
        "http_version": "2" if grpc else "1.1",
        "method": "POST",
        "path": CHECK_PATH,
        "root_path": "",
        "query_string": b"",
        "headers": [(b"content-type", b"application/grpc" if grpc else b"application/proto")]
        + [(k.encode(), v.encode()) for k, v in headers.items()],
        "extensions": {"http.response.trailers": {}} if grpc else {},
    }
    first = [{"type": "http.request", "body": b"\x00" * (OPEN_BODY_LIMIT + 1), "more_body": True}]
    body_ended = asyncio.Event()
    sent: list[dict] = []

    async def receive():
        if first:
            return first.pop()
        await body_ended.wait()
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    return asyncio.create_task(app(scope, receive, send)), sent, body_ended


async def _wait_for_answer(protocol: str, sent: list[dict]) -> tuple[str, str]:
    """The code and message of the answer, once all of it is sent; fails after ANSWER_TIMEOUT."""
    deadline = asyncio.get_running_loop().time() + ANSWER_TIMEOUT
    while asyncio.get_running_loop().time() < deadline:
        if protocol == "grpc":
            trailers = {k: v for m in sent if m["type"] == "http.response.trailers" for k, v in m["headers"]}
            if b"grpc-status" in trailers:
                return trailers[b"grpc-status"].decode(), unquote(trailers[b"grpc-message"].decode())
        else:
            body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
            if body:
                start = next(m for m in sent if m["type"] == "http.response.start")
                # The client knows where the answer ends without waiting for the end of the response.
                assert dict(start["headers"])[b"content-length"] == str(len(body)).encode()
                return _answer(start["status"], body)
        await asyncio.sleep(0.01)
    pytest.fail(f"no answer within {ANSWER_TIMEOUT}s while the body is still arriving; sent: {sent}")


_OVER_THE_LIMIT = ("resource_exhausted", f"max payload size of {OPEN_BODY_LIMIT} bytes exceeded")
_HEADER_REFUSED = ("invalid_argument", "missing required header: X-Signature")
_GRPC_CODES = {"resource_exhausted": "8", "invalid_argument": "3"}


@pytest.mark.parametrize("protocol", ["connect", "grpc"])
@pytest.mark.parametrize("case", ["body over the limit", "declared length over the limit", "header refusal"])
async def test_refusal_is_answered_while_the_body_is_still_arriving(protocol, case):
    """Rule V7: a refused request is answered at once, not after the rest of its body. The answer goes
    out while the client is still sending, and the response ends once the body has ended."""
    # Signed here, not at collection, so the timestamp is inside the window.
    headers = _signed_headers()
    expected = _OVER_THE_LIMIT
    if case == "declared length over the limit":
        headers["content-length"] = "1000"
    elif case == "header refusal":
        del headers["x-signature"]
        expected = _HEADER_REFUSED
    task, sent, body_ended = _start_open_body_call(protocol, headers)
    try:
        code, message = await _wait_for_answer(protocol, sent)
        expected_code, expected_message = expected
        assert (code, message) == (
            (_GRPC_CODES[expected_code] if protocol == "grpc" else expected_code),
            expected_message,
        )
        body_ended.set()
        await asyncio.wait_for(task, timeout=ANSWER_TIMEOUT)
    finally:
        task.cancel()
    last = sent[-1]
    assert not last.get("more_body", False) and not last.get("more_trailers", False)


async def test_refused_body_that_never_ends_is_read_for_a_bounded_time():
    """After the answer, what is left of a refused body is read for a bounded time only: a client that
    stalls without ending its body does not hold the call."""
    task, sent, _ = _start_open_body_call("connect", _signed_headers())
    try:
        assert await _wait_for_answer("connect", sent) == _OVER_THE_LIMIT
        await asyncio.wait_for(task, timeout=5.0)
    finally:
        task.cancel()
    assert sent[-1] == {"type": "http.response.body", "body": b"", "more_body": False}


# -- A refusal is answered before connectrpc reads or decodes the body (rule V8) --

GRPC_EMPTY_MESSAGE = b"\x00\x00\x00\x00\x00"  # one uncompressed frame holding an empty message
_REFUSED = ("unauthenticated", "signature verification failed")
_UNAUTHENTICATED_GRPC_STATUS = b"16"


def _headers_signing(body: bytes) -> dict[str, str]:
    """Headers signing body with PRIVATE_KEY."""
    return dict(_sign_request(new_signer_from_hex(PRIVATE_KEY), body, None).items())


def _grpc_answer(sent: list[dict]) -> tuple[bytes, str]:
    """The grpc-status and grpc-message of a gRPC answer, trailers-only or not."""
    fields = {
        k: v for m in sent if m["type"] in ("http.response.start", "http.response.trailers") for k, v in m["headers"]
    }
    return fields[b"grpc-status"], unquote(fields.get(b"grpc-message", b"").decode())


# What a refused body may hold: whatever it is, the answer is the refusal. The headers sign another
# body, so the signature does not verify. (content type, extra headers, body)
_CONNECT_REFUSED_BODIES = [
    pytest.param("application/json", {}, b"{not json", id="json, not json"),
    pytest.param("application/proto", {}, b"\xff\xff\xff", id="proto, not a message"),
    pytest.param("application/proto", {"content-encoding": "br"}, b"\x01\x02", id="unknown content-encoding"),
    pytest.param("application/proto", {"content-encoding": "gzip"}, b"not gzip", id="gzip, not gzip"),
]
_GRPC_REFUSED_BODIES = [
    pytest.param("application/grpc", {}, b"", id="grpc, empty body"),
    pytest.param("application/grpc", {}, b"\x01\x02", id="grpc, cut-short frame"),
    pytest.param("application/grpc", {}, GRPC_EMPTY_MESSAGE * 2, id="grpc, two frames"),
    pytest.param("application/grpc", {"grpc-encoding": "snappy"}, GRPC_EMPTY_MESSAGE, id="unknown grpc-encoding"),
    pytest.param("application/grpc+json", {}, b"\x00\x00\x00\x00\x01{", id="grpc+json, not json"),
]


@pytest.mark.parametrize("transport", TRANSPORTS)
@pytest.mark.parametrize(("content_type", "extra", "body"), _CONNECT_REFUSED_BODIES)
def test_refusal_wins_over_what_the_body_holds(transport, content_type, extra, body):
    """A refused Connect call gets the refusal, not a decoding or compression error: the body and its
    encoding headers reach connectrpc as sent, and the interceptor answers before they are read."""
    headers = {**_headers_signing(b"another body"), **extra}
    assert _call(transport, headers, path=PAY_OUT_PATH, body=body, content_type=content_type) == _REFUSED


@pytest.mark.parametrize(("content_type", "extra", "body"), _GRPC_REFUSED_BODIES)
def test_refusal_wins_over_what_the_body_holds_over_grpc(content_type, extra, body):
    app = new_asgi_app(PUBLIC_KEY, handler(ProviderServiceASGIApplication, _StubProviderService()))
    headers = {**_headers_signing(b"another body"), **extra}
    sent = asyncio.run(_send_asgi(app, PAY_OUT_PATH, headers, body, content_type))
    assert _grpc_answer(sent) == (_UNAUTHENTICATED_GRPC_STATUS, _REFUSED[1])


def _behind_receive_spy(reads: list[dict]):
    """A ProviderService app with only the signature interceptor, behind the signature middleware,
    with every message the app receives recorded in reads."""
    app = ProviderServiceASGIApplication(_StubProviderService(), interceptors=[SignatureErrorInterceptor()])

    async def spy(scope, receive, send):
        async def recording_receive():
            message = await receive()
            reads.append(message)
            return message

        await app(scope, recording_receive, send)

    return signature_verification_middleware(spy, new_verify_signature(PUBLIC_KEY))


@pytest.mark.parametrize(
    ("content_type", "body"),
    [("application/proto", b""), ("application/grpc", GRPC_EMPTY_MESSAGE)],
    ids=["connect", "grpc"],
)
async def test_refused_call_is_answered_without_reading_the_body(content_type, body):
    """connectrpc runs the signature interceptor, a leading metadata interceptor, before it reads the
    body: a refused call is answered and the app never calls receive. The accepted call shows that
    the spy sees a read."""
    reads: list[dict] = []
    app = _behind_receive_spy(reads)

    await _send_asgi(app, PAY_OUT_PATH, _headers_signing(body), body, content_type)
    assert [m["body"] for m in reads] == [body]

    reads.clear()
    sent = await _send_asgi(app, PAY_OUT_PATH, _headers_signing(b"another body"), body, content_type)
    assert reads == []
    if content_type == "application/grpc":
        assert _grpc_answer(sent) == (_UNAUTHENTICATED_GRPC_STATUS, _REFUSED[1])
    else:
        assert _answer(sent[0]["status"], b"".join(m.get("body", b"") for m in sent[1:])) == _REFUSED


class _RecordingInput:
    """A wsgi.input that records every read."""

    def __init__(self, body: bytes) -> None:
        self._inner = io.BytesIO(body)
        self.reads: list[int] = []

    def read(self, size: int = -1) -> bytes:
        chunk = self._inner.read(size)
        self.reads.append(len(chunk))
        return chunk


def test_refused_wsgi_body_is_not_read_by_the_app():
    """On a refusal the WSGI app gets an empty input with CONTENT_LENGTH 0. Over HTTP/1, connectrpc
    reads what is left of the input after an error, up to CONTENT_LENGTH; given the caller's input it
    would read a body whose declared length is over the limit."""
    app = new_wsgi_app(PUBLIC_KEY, handler_sync(ProviderServiceWSGIApplication, _StubProviderServiceSync()))
    wsgi_input = _RecordingInput(b"\x00" * (DEFAULT_MAX_BODY_SIZE + 1))
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": PAY_OUT_PATH,
        "SCRIPT_NAME": "",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "CONTENT_TYPE": "application/proto",
        "CONTENT_LENGTH": str(DEFAULT_MAX_BODY_SIZE + 1),
        "wsgi.input": wsgi_input,
        "wsgi.errors": io.StringIO(),
    }
    for name, value in _signed_headers().items():
        environ["HTTP_" + name.upper().replace("-", "_")] = value
    statuses = []
    body = b"".join(app(environ, lambda status, headers, exc_info=None: statuses.append(int(status.split()[0]))))
    assert _answer(statuses[0], body) == (
        "resource_exhausted",
        f"max payload size of {DEFAULT_MAX_BODY_SIZE} bytes exceeded",
    )
    assert wsgi_input.reads == []


# -- Streaming endpoints: the signature check runs before their handler too --

DOWNLOAD_FILE_PATH = "/tzero.v1.manage.kyc_sharing.KycFileService/DownloadFile"
UPLOAD_FILE_PATH = "/tzero.v1.manage.kyc_sharing.KycFileService/UploadFile"
_DOWNLOAD_REQUEST = file_pb2.DownloadFileRequest(file_id=7).SerializeToString()
_DOWNLOAD_BODY = b"\x00" + len(_DOWNLOAD_REQUEST).to_bytes(4, "big") + _DOWNLOAD_REQUEST
_UPLOAD_REQUEST = file_pb2.UploadFileRequest(
    metadata=file_pb2.UploadFileRequest.Metadata(upload_id="u1")
).SerializeToString()
_UPLOAD_BODY = b"\x00" + len(_UPLOAD_REQUEST).to_bytes(4, "big") + _UPLOAD_REQUEST
# A streaming endpoint of each kind that verifies as one body: (path, body of one message).
_STREAMS = [
    pytest.param(DOWNLOAD_FILE_PATH, _DOWNLOAD_BODY, id="server stream"),
    pytest.param(UPLOAD_FILE_PATH, _UPLOAD_BODY, id="client stream"),
]


class _RecordingKycFileService:
    def __init__(self) -> None:
        self.calls = 0

    async def upload_file(self, request, ctx):
        self.calls += 1
        async for _ in request:
            pass
        return file_pb2.UploadFileResponse(file_id=1)

    async def download_file(self, request, ctx):
        self.calls += 1
        yield file_pb2.DownloadFileResponse(chunk=file_pb2.DownloadFileResponse.Chunk(data=b"file"))


class _RecordingKycFileServiceSync:
    def __init__(self) -> None:
        self.calls = 0

    def upload_file(self, request, ctx):
        self.calls += 1
        for _ in request:
            pass
        return file_pb2.UploadFileResponse(file_id=1)

    def download_file(self, request, ctx):
        self.calls += 1
        yield file_pb2.DownloadFileResponse(chunk=file_pb2.DownloadFileResponse.Chunk(data=b"file"))


def _stream_end(body: bytes) -> dict:
    """The JSON of the end-of-stream message that ends a Connect streaming response body."""
    offset = 0
    while offset < len(body):
        flags, length = body[offset], int.from_bytes(body[offset + 1 : offset + 5], "big")
        if flags & 0b10:
            return json.loads(body[offset + 5 : offset + 5 + length])
        offset += 5 + length
    raise AssertionError(f"no end-of-stream message in {body!r}")


@pytest.mark.parametrize("transport", TRANSPORTS)
@pytest.mark.parametrize(("path", "stream_body"), _STREAMS)
def test_refused_stream_never_starts_its_handler(transport, path, stream_body):
    """A streaming call that fails the signature check gets the refusal and its handler never runs; a
    signed one is served. (A provider server receives unary calls; this is what V8 asks of a
    streaming endpoint mounted with handler().)"""
    headers = _headers_signing(stream_body)
    # With an unknown connect-content-encoding too: the signature check answers first.
    refused = {**_headers_signing(b"another body"), "connect-content-encoding": "snappy"}
    if transport == "asgi":
        service = _RecordingKycFileService()
        app = new_asgi_app(PUBLIC_KEY, handler(KycFileServiceASGIApplication, service))

        def call(headers):
            sent = asyncio.run(_send_asgi(app, path, headers, stream_body, "application/connect+proto"))
            return _stream_end(b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body"))
    else:
        service = _RecordingKycFileServiceSync()
        app = new_wsgi_app(PUBLIC_KEY, handler_sync(KycFileServiceWSGIApplication, service))

        def call(headers):
            environ = {
                "REQUEST_METHOD": "POST",
                "PATH_INFO": path,
                "SCRIPT_NAME": "",
                "CONTENT_TYPE": "application/connect+proto",
                "CONTENT_LENGTH": str(len(stream_body)),
                "wsgi.input": io.BytesIO(stream_body),
                "wsgi.errors": io.StringIO(),
            }
            for name, value in headers.items():
                environ["HTTP_" + name.upper().replace("-", "_")] = value
            return _stream_end(b"".join(app(environ, lambda status, headers, exc_info=None: None)))

    assert call(refused) == {"error": {"code": "unauthenticated", "message": "signature verification failed"}}
    assert service.calls == 0
    assert call(headers) == {}
    assert service.calls == 1


@pytest.mark.parametrize("transport", TRANSPORTS)
@pytest.mark.parametrize(("path", "stream_body"), _STREAMS)
def test_unverified_stream_is_refused(transport, path, stream_body):
    """Served without the signature middleware: no result, and the streaming handler never runs."""
    headers = _headers_signing(stream_body)
    if transport == "asgi":
        service = _RecordingKycFileService()
        app = KycFileServiceASGIApplication(service, interceptors=[SignatureErrorInterceptor()])
        sent = asyncio.run(_send_asgi(app, path, headers, stream_body, "application/connect+proto"))
        body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    else:
        service = _RecordingKycFileServiceSync()
        app = KycFileServiceWSGIApplication(service, interceptors=[SignatureErrorInterceptorSync()])
        environ = {
            "REQUEST_METHOD": "POST",
            "PATH_INFO": path,
            "SCRIPT_NAME": "",
            "CONTENT_TYPE": "application/connect+proto",
            "CONTENT_LENGTH": str(len(stream_body)),
            "wsgi.input": io.BytesIO(stream_body),
            "wsgi.errors": io.StringIO(),
        }
        body = b"".join(app(environ, lambda status, headers, exc_info=None: None))
    assert _stream_end(body) == {"error": {"code": "internal", "message": "no signature result in context"}}
    assert service.calls == 0


class _AwaitingProviderService(_StubProviderService):
    async def pay_out(self, request, ctx):
        await asyncio.sleep(0.01)  # any await: a call to the network, a database query
        return payment_pb2.PayoutResponse(accepted=payment_pb2.PayoutResponse.Accepted())


async def test_handler_that_awaits_answers_while_the_client_stays_connected():
    """A handler that awaits, as the starter's pay_out awaits FinalizePayout, runs to its answer:
    it is not cancelled as if the client had disconnected."""
    app = new_asgi_app(PUBLIC_KEY, handler(ProviderServiceASGIApplication, _AwaitingProviderService()))
    call = _call_asgi(app, PAY_OUT_PATH, _headers_signing(PAY_OUT_BODY), PAY_OUT_BODY)
    answer = await asyncio.wait_for(call, timeout=ANSWER_TIMEOUT)
    assert answer == ("ok", "")


@pytest.mark.parametrize("transport", TRANSPORTS)
def test_option_cannot_remove_the_signature_check(transport):
    """An option is handed the interceptor list and may empty it; the signature check is still run."""

    def clear_interceptors(opts):
        opts.interceptors.clear()

    assert _call(transport, _signed_headers(), clear_interceptors, path=PAY_OUT_PATH)[0] == "ok"
    assert _call(transport, {}, clear_interceptors, path=PAY_OUT_PATH)[0] == "invalid_argument"


def test_unverified_call_is_refused_over_asgi():
    """Served without the signature middleware, or after a request it verified: no result, no service."""
    unwrapped = HealthASGIApplication(HealthImpl([]), interceptors=[SignatureErrorInterceptor()])

    async def calls():
        assert (await _call_asgi(new_asgi_app(PUBLIC_KEY), CHECK_PATH, _signed_headers()))[0] == "ok"
        return await _call_asgi(unwrapped, CHECK_PATH, _signed_headers())

    assert asyncio.run(calls()) == ("internal", "no signature result in context")


def test_unverified_call_is_refused_over_wsgi():
    """Served without the signature middleware, or after a request it verified in the same thread: no
    result, no service."""
    unwrapped = HealthWSGIApplication(HealthImplSync([]), interceptors=[SignatureErrorInterceptorSync()])

    assert _call_wsgi(new_wsgi_app(PUBLIC_KEY), CHECK_PATH, _signed_headers())[0] == "ok"
    assert _call_wsgi(unwrapped, CHECK_PATH, _signed_headers()) == ("internal", "no signature result in context")


class _Records(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


def _version_header(headers) -> str:
    return next(
        v.decode() if isinstance(v, bytes) else v
        for k, v in headers
        if k.lower() in (b"t0-sdk-version", "t0-sdk-version")
    )


def _report_of(transport: str, version: str | None) -> tuple[str, str]:
    """The version a server built with this override reports: in the health headers, and in the log
    line of a response that fails validation (the stub's PayoutResponse has no result)."""
    logger = logging.getLogger(f"t0_provider_sdk.tests.version.{transport}")
    logger.propagate = False
    records = _Records()
    logger.addHandler(records)
    try:
        if transport == "asgi":
            app = new_asgi_app(
                PUBLIC_KEY,
                handler(ProviderServiceASGIApplication, _StubProviderService()),
                logger=logger,
                version=version,
            )
            health = asyncio.run(_send_asgi(app, CHECK_PATH, _signed_headers()))[0]["headers"]
            call = _call_asgi(app, PAY_OUT_PATH, _headers_signing(PAY_OUT_BODY), PAY_OUT_BODY)
            assert asyncio.run(call)[0] == "internal"
        else:
            app = new_wsgi_app(
                PUBLIC_KEY,
                handler_sync(ProviderServiceWSGIApplication, _StubProviderServiceSync()),
                logger=logger,
                version=version,
            )
            captured = []
            environ = {
                "REQUEST_METHOD": "POST",
                "PATH_INFO": CHECK_PATH,
                "SCRIPT_NAME": "",
                "CONTENT_TYPE": "application/proto",
                "CONTENT_LENGTH": "0",
                "wsgi.input": io.BytesIO(b""),
                "wsgi.errors": io.StringIO(),
            }
            for name, value in _signed_headers().items():
                environ["HTTP_" + name.upper().replace("-", "_")] = value
            b"".join(app(environ, lambda status, headers, exc_info=None: captured.append(headers)))
            health = captured[0]
            assert _call_wsgi(app, PAY_OUT_PATH, _headers_signing(PAY_OUT_BODY), PAY_OUT_BODY)[0] == "internal"
    finally:
        logger.removeHandler(records)
    [record] = records.records
    return _version_header(health), record.sdk_version


@pytest.mark.parametrize("transport", TRANSPORTS)
@pytest.mark.parametrize(
    ("version", "reported"),
    [("0.2.9", "0.2.9"), (None, __version__), ("", __version__), (" \t", __version__)],
    ids=["override", "none", "empty", "whitespace"],
)
def test_version_override_reaches_health_headers_and_validation_log(transport, version, reported):
    """One server reports one version: the override when it is not blank, else the SDK's."""
    assert _report_of(transport, version) == (reported, reported)


class _UnevaluableProviderService(_StubProviderService):
    async def pay_out(self, request, ctx):
        return UnevaluableRule()


class _UnevaluableProviderServiceSync(_StubProviderServiceSync):
    def pay_out(self, request, ctx):
        return UnevaluableRule()


@pytest.mark.parametrize("transport", TRANSPORTS)
def test_response_rule_that_cannot_be_evaluated_is_internal(transport):
    """A response whose rule protovalidate cannot evaluate is Internal "response validation error:
    <cause>" (V12), logged once like an invalid one."""
    logger = logging.getLogger(f"t0_provider_sdk.tests.unevaluable.{transport}")
    logger.propagate = False
    records = _Records()
    logger.addHandler(records)
    try:
        if transport == "asgi":
            app = new_asgi_app(
                PUBLIC_KEY,
                handler(ProviderServiceASGIApplication, _UnevaluableProviderService()),
                logger=logger,
                version="9.9.9-test",
            )
            answer = asyncio.run(_call_asgi(app, PAY_OUT_PATH, _headers_signing(PAY_OUT_BODY), PAY_OUT_BODY))
        else:
            app = new_wsgi_app(
                PUBLIC_KEY,
                handler_sync(ProviderServiceWSGIApplication, _UnevaluableProviderServiceSync()),
                logger=logger,
                version="9.9.9-test",
            )
            answer = _call_wsgi(app, PAY_OUT_PATH, _headers_signing(PAY_OUT_BODY), PAY_OUT_BODY)
    finally:
        logger.removeHandler(records)
    assert answer == ("internal", f"response validation error: {unevaluable_cause()}")
    [record] = records.records
    assert record.levelno == logging.ERROR
    assert record.getMessage() == f"response validation error: {unevaluable_cause()}"
    assert record.rpc_method == "tzero.v1.payment.ProviderService/PayOut"
    assert record.response_type == UNEVALUABLE_TYPE_NAME
    assert record.error == unevaluable_cause()
    assert record.sdk_version == "9.9.9-test"


def _status(transport: str, method: str, path: str, query: str = "", content_type: str = "application/proto") -> int:
    """The HTTP status a signed call with an empty body gets from new_asgi_app / new_wsgi_app."""
    headers = _signed_headers()
    if transport == "asgi":
        app = new_asgi_app(PUBLIC_KEY, handler(ProviderServiceASGIApplication, _StubProviderService()))
        scope = {
            "type": "http",
            "method": method,
            "path": path,
            "root_path": "",
            "query_string": query.encode(),
            "headers": [(b"content-type", content_type.encode())]
            + [(k.encode(), v.encode()) for k, v in headers.items()],
            "extensions": {"http.response.trailers": {}},
        }
        sent = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)

        asyncio.run(app(scope, receive, send))
        return sent[0]["status"]
    app = new_wsgi_app(PUBLIC_KEY, handler_sync(ProviderServiceWSGIApplication, _StubProviderServiceSync()))
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "SCRIPT_NAME": "",
        "QUERY_STRING": query,
        "CONTENT_TYPE": content_type,
        "CONTENT_LENGTH": "0",
        "wsgi.input": io.BytesIO(b""),
        "wsgi.errors": io.StringIO(),
    }
    for name, value in headers.items():
        environ["HTTP_" + name.upper().replace("-", "_")] = value
    statuses = []
    b"".join(app(environ, lambda status, headers, exc_info=None: statuses.append(int(status.split()[0]))))
    return statuses[0]


@pytest.mark.parametrize("transport", TRANSPORTS)
def test_health_check_is_post_only(transport):
    """A provider server refuses GET, as in every SDK: HTTP 501, Unimplemented."""
    assert _status(transport, "POST", CHECK_PATH) == 200
    assert _status(transport, "GET", CHECK_PATH, query="encoding=proto&message=") == 501


class _CountingQuoteService(QuoteService):
    """QuoteService, whose GetQuotes is NO_SIDE_EFFECTS: Connect serves it over GET as well."""

    def __init__(self) -> None:
        self.calls = 0

    async def get_quotes(self, request, ctx):
        self.calls += 1
        return quote_pb2.GetQuotesResponse()


class _CountingQuoteServiceSync(QuoteServiceSync):
    def __init__(self) -> None:
        self.calls = 0

    def get_quotes(self, request, ctx):
        self.calls += 1
        return quote_pb2.GetQuotesResponse()


GET_QUOTES_PATH = "/tzero.v1.payment.QuoteService/GetQuotes"
GET_QUERY = "connect=v1&encoding=proto&base64=1&message="


def _request(
    transport: str, app, method: str, path: str, query: str, headers: dict[str, str], content_type: str | None
) -> tuple[int, dict[str, str], bytes]:
    """Sends a request with an empty body to app; returns the status, the headers and the body."""
    pairs = [(k.lower(), v) for k, v in headers.items()]
    if content_type is not None:
        pairs.append(("content-type", content_type))
    if transport == "asgi":
        scope = {
            "type": "http",
            "method": method,
            "http_version": "1.1",
            "path": path,
            "root_path": "",
            "query_string": query.encode(),
            "headers": [(k.encode(), v.encode()) for k, v in pairs],
            "extensions": {"http.response.trailers": {}},
        }
        sent = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent.append(message)

        asyncio.run(app(scope, receive, send))
        start = sent[0]
        answer_headers = {k.decode().lower(): v.decode() for k, v in start["headers"]}
        return start["status"], answer_headers, b"".join(m.get("body", b"") for m in sent[1:])
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "SCRIPT_NAME": "",
        "QUERY_STRING": query,
        "CONTENT_LENGTH": "0",
        "wsgi.input": io.BytesIO(b""),
        "wsgi.errors": io.StringIO(),
    }
    for name, value in pairs:
        if name == "content-type":
            environ["CONTENT_TYPE"] = value
        else:
            environ["HTTP_" + name.upper().replace("-", "_")] = value
    started = []

    def start_response(status, response_headers, exc_info=None):
        started.append((int(status.split()[0]), {k.lower(): v for k, v in response_headers}))

    body = b"".join(app(environ, start_response))
    return started[0][0], started[0][1], body


@pytest.mark.parametrize("transport", TRANSPORTS)
@pytest.mark.parametrize(
    ("method", "path", "query", "signed", "content_type"),
    [
        ("GET", GET_QUOTES_PATH, GET_QUERY, True, None),
        ("GET", CHECK_PATH, GET_QUERY, True, None),
        ("GET", GET_QUOTES_PATH, GET_QUERY, False, None),
        ("GET", GET_QUOTES_PATH, "", True, "application/grpc"),
        ("PUT", GET_QUOTES_PATH, "", True, "application/proto"),
        ("DELETE", GET_QUOTES_PATH, "", True, "application/proto"),
    ],
    ids=[
        "GET of a NO_SIDE_EFFECTS method",
        "GET of the health service",
        "GET without signature headers",
        "GET with a gRPC content type",
        "PUT",
        "DELETE",
    ],
)
def test_methods_other_than_post_are_refused_before_anything_else(transport, method, path, query, signed, content_type):
    """A provider server refuses a request whose method is not POST before everything else, the
    signature headers included: a call's message must be in its signed body. Not even a method that
    Connect serves over GET (NO_SIDE_EFFECTS) reaches its handler. The answer is a Connect unary
    error, whatever the Content-Type, as in every SDK."""
    if transport == "asgi":
        service = _CountingQuoteService()
        app = new_asgi_app(PUBLIC_KEY, handler(QuoteServiceASGIApplication, service))
    else:
        service = _CountingQuoteServiceSync()
        app = new_wsgi_app(PUBLIC_KEY, handler_sync(QuoteServiceWSGIApplication, service))
    headers = _signed_headers() if signed else {}

    status, answer_headers, body = _request(transport, app, method, path, query, headers, content_type)

    assert status == 501, body
    assert answer_headers["content-type"] == "application/json"
    assert json.loads(body) == {"code": "unimplemented", "message": "GET requests are not supported"}
    assert service.calls == 0, "the request reached its handler"

    # The same call, signed and sent with POST, reaches the handler.
    status, _, body = _request(transport, app, "POST", GET_QUOTES_PATH, "", _signed_headers(), "application/proto")
    assert status == 200, body
    assert service.calls == 1


@pytest.mark.parametrize(
    ("transport", "content_type"),
    [("asgi", "application/proto"), ("asgi", "application/grpc"), ("wsgi", "application/proto")],
    ids=["asgi connect", "asgi grpc", "wsgi connect"],
)
@pytest.mark.parametrize("method", ["Watch", "List"])
def test_health_watch_and_list_are_not_served(transport, content_type, method):
    """HTTP 404, which Connect and gRPC clients read as UNIMPLEMENTED, the code of every SDK."""
    assert _status(transport, "POST", f"/grpc.health.v1.Health/{method}", content_type=content_type) == 404
