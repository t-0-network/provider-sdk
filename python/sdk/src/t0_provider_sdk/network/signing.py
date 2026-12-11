"""Signing HTTP transport wrappers for pyqwest Client and SyncClient.

These wrappers add T-0 Network signature headers to outgoing requests before
delegating to the underlying pyqwest client. ConnectRPC uses at most three methods
on the client: get(), post(), and stream(); a GET is refused.

The content type decides what is signed, not the method called: enveloped requests (Connect streaming
and every gRPC call, unary included) over their first envelope as sent, a Connect unary request over
its whole body. connectrpc 0.13 sends a Connect unary call through post(), 0.14 through stream(), which
carries every other call in both. See docs/STREAMING.md.
"""

from __future__ import annotations

import functools
import inspect
import struct
import time
import types
from contextlib import asynccontextmanager, contextmanager
from typing import TYPE_CHECKING, Any

import pyqwest
from connectrpc.code import Code
from connectrpc.errors import ConnectError

from t0_provider_sdk._messages import (
    FIRST_CHUNK_NOT_ONE_ENVELOPE,
    FIRST_MESSAGE_INCOMPLETE,
    GET_NOT_SUPPORTED,
    SIGNER_PUBLIC_KEY_INVALID,
    SIGNER_SIGNATURE_INVALID,
    SIGNING_FAILED,
)
from t0_provider_sdk.common.headers import (
    PUBLIC_KEY_HEADER,
    SIGNATURE_HEADER,
    SIGNATURE_TIMESTAMP_HEADER,
)
from t0_provider_sdk.crypto.hash import legacy_keccak256

if TYPE_CHECKING:
    from collections.abc import AsyncIterable, AsyncIterator, Iterable, Iterator
    from contextlib import AbstractAsyncContextManager, AbstractContextManager

    from t0_provider_sdk.crypto.signer import SignFn

# An envelope is flags (1 byte) || big-endian uint32 payload length || payload.
_ENVELOPE_PREFIX_SIZE = 5


def _timestamp_ms() -> int:
    return int(time.time() * 1000)


def _sign_request(
    sign_fn: SignFn,
    body: bytes,
    headers: pyqwest.Headers | None,
) -> pyqwest.Headers:
    """Compute signature and add signing headers.

    Protocol:
    1. timestamp_ms = current time in milliseconds
    2. timestamp_le = little-endian uint64 encoding of timestamp_ms (8 bytes)
    3. digest = Keccak256(body + timestamp_le)
    4. signature, public_key = sign(digest)
    5. Set X-Public-Key, X-Signature, X-Signature-Timestamp headers

    body is what the signature covers: the whole body, or an enveloped request's first envelope.
    """
    timestamp_ms = _timestamp_ms()
    timestamp_bytes = struct.pack("<Q", timestamp_ms)
    digest = legacy_keccak256(body + timestamp_bytes)
    try:
        signature, pub_key = _check_signer_output(sign_fn(digest))
    except Exception as e:
        # Internal, not the Unavailable connectrpc gives an exception of the transport: a failing
        # signer is not a transient fault, and callers retry Unavailable.
        raise ConnectError(Code.INTERNAL, SIGNING_FAILED.format(cause=e)) from e

    if headers is None:
        headers = pyqwest.Headers()
    headers[PUBLIC_KEY_HEADER] = f"0x{pub_key.hex()}"
    headers[SIGNATURE_HEADER] = f"0x{signature.hex()}"
    headers[SIGNATURE_TIMESTAMP_HEADER] = str(timestamp_ms)
    return headers


def _check_signer_output(result: object) -> tuple[bytes, bytes]:
    """What a SignFn returns, checked before anything is sent: a signature of 64 or 65 bytes (its
    last byte is not checked, and it is sent as it is), then a 65-byte uncompressed public key.
    A result that is not two items, None included, has no signature and fails the first check."""
    if not isinstance(result, tuple | list) or len(result) != 2:
        raise ValueError(SIGNER_SIGNATURE_INVALID)
    signature, public_key = result
    if not isinstance(signature, bytes | bytearray) or len(signature) not in (64, 65):
        raise ValueError(SIGNER_SIGNATURE_INVALID)
    if not isinstance(public_key, bytes | bytearray) or len(public_key) != 65 or public_key[0] != 0x04:
        raise ValueError(SIGNER_PUBLIC_KEY_INVALID)
    return signature, public_key


def _is_enveloped(headers: pyqwest.Headers | None) -> bool:
    """Whether the body is a sequence of envelopes, of which only the first is signed. The same content
    types as in the Go and Node SDKs."""
    content_type = headers.get("content-type") if headers is not None else None
    media_type = (content_type or "").partition(";")[0].strip().lower()
    return media_type == "application/grpc" or media_type.startswith(("application/connect+", "application/grpc+"))


def _broken_first_message() -> ConnectError:
    return ConnectError(Code.INVALID_ARGUMENT, FIRST_MESSAGE_INCOMPLETE)


def _require_one_envelope(chunk: bytes) -> None:
    """connectrpc yields one envelope per chunk. Checked, not trusted: a change in that framing must
    fail the call, never sign the wrong bytes."""
    size = _ENVELOPE_PREFIX_SIZE + int.from_bytes(chunk[1:_ENVELOPE_PREFIX_SIZE], "big")
    if len(chunk) < _ENVELOPE_PREFIX_SIZE or len(chunk) < size:
        raise _broken_first_message()
    if len(chunk) != size:
        raise ConnectError(Code.INTERNAL, FIRST_CHUNK_NOT_ONE_ENVELOPE)


def _get_unsupported() -> ConnectError:
    # A GET carries its message in the URL, which the signature would not cover.
    return ConnectError(Code.UNIMPLEMENTED, GET_NOT_SUPPORTED)


def _remaining_timeout(timeout: float | None, started: float, waited_for: str) -> float | None:
    """Deducts time spent preparing a sync request. Blocking source reads and signing are not
    interrupted: once they return with no time left, this raises TimeoutError and nothing is sent."""
    if timeout is None:
        return None
    timeout -= time.monotonic() - started
    if timeout <= 0:
        raise TimeoutError(f"timed out waiting for {waited_for}")
    return timeout


_BYTES = (bytes, bytearray, memoryview)


def _pre_framed(body: bytes | bytearray | memoryview | None) -> list[bytes]:
    """An enveloped body given whole, cut after its first envelope so that the same reader checks and
    signs that envelope as it does for an iterator. The rest follows unchanged; a body that ends inside
    its first envelope stays one chunk, which the reader refuses."""
    body = bytes(body or b"")
    if not body:
        return []
    size = _ENVELOPE_PREFIX_SIZE + int.from_bytes(body[1:_ENVELOPE_PREFIX_SIZE], "big")
    return [body[:size], body[size:]] if len(body) > size else [body]


async def _chunks(body: bytes | bytearray | memoryview | None) -> AsyncIterator[bytes]:
    for chunk in _pre_framed(body):
        yield chunk


async def _aclose(source: AsyncIterator[bytes]) -> None:
    aclose = getattr(source, "aclose", None)
    if aclose is not None:
        await aclose()


def _close(source: Iterator[bytes]) -> None:
    # pyqwest closes the body from the caller's thread while its writer thread may be inside the
    # generator. It skips a running generator but cannot see the one behind the chain, so do it here.
    if isinstance(source, types.GeneratorType) and inspect.getgeneratorstate(source) == inspect.GEN_RUNNING:
        return
    close = getattr(source, "close", None)
    if close is not None:
        close()


@functools.cache
def _shared_transport(*, sync: bool, http2: bool) -> Any:
    """One per kind for the process: a transport holds its connections, and clients never close it.

    Redirects are not followed: the next request would carry this request's signature to another URL.
    The system's CA certificates are trusted: a transport built here has no roots of its own, so
    every https:// call would fail without them.
    """
    options = {
        "http_version": pyqwest.HTTPVersion.HTTP2 if http2 else None,
        "follow_redirects": False,
        "tls_include_system_certs": True,
    }
    if sync:
        return pyqwest.SyncHTTPTransport(**options)
    return pyqwest.HTTPTransport(**options)


class _AsyncChain:
    """The first envelope, already read, then the rest of source. pyqwest closes only the body it
    is given, so closing the chain closes source."""

    def __init__(self, first: bytes | None, source: AsyncIterator[bytes]) -> None:
        self._first = first
        self._source = source

    def __aiter__(self) -> _AsyncChain:
        return self

    async def __anext__(self) -> bytes:
        if self._first is not None:
            first, self._first = self._first, None
            return first
        return await anext(self._source)

    async def aclose(self) -> None:
        await _aclose(self._source)


class _SyncChain:
    """Sync variant of _AsyncChain."""

    def __init__(self, first: bytes | None, source: Iterator[bytes]) -> None:
        self._first = first
        self._source = source

    def __iter__(self) -> _SyncChain:
        return self

    def __next__(self) -> bytes:
        if self._first is not None:
            first, self._first = self._first, None
            return first
        return next(self._source)

    def close(self) -> None:
        _close(self._source)


class SigningClient:
    """Async signing wrapper for pyqwest.Client.

    Passed to ConnectRPC async client via http_client= parameter.
    Signs post() and stream(); get() is refused, since a GET has no body to sign.

    A streaming request is sent once its first message is available: send one (or close the
    stream) before waiting for a response. Bidirectional streams are not supported; only the
    factory-built clients reject them. See docs/STREAMING.md.

    Redirects are not followed, so a 3xx response fails the call. A transport passed in must not
    follow them either.
    """

    def __init__(self, sign_fn: SignFn, *, transport: Any | None = None) -> None:
        self._inner = pyqwest.Client(transport=transport or _shared_transport(sync=False, http2=False))
        self._sign_fn = sign_fn

    async def get(self, url: str, headers: pyqwest.Headers | None = None) -> Any:
        raise _get_unsupported()

    async def post(self, url: str, headers: pyqwest.Headers | None = None, content: bytes | None = None) -> Any:
        body = content or b""
        headers = _sign_request(self._sign_fn, body, headers)
        return await self._inner.post(url, headers=headers, content=content)

    def stream(
        self,
        method: str,
        url: str,
        headers: pyqwest.Headers | None = None,
        content: bytes | AsyncIterable[bytes] | None = None,
    ) -> AbstractAsyncContextManager[pyqwest.Response]:
        """content: envelopes, one per chunk; or a body given whole, as bytes or None for an empty one,
        which is signed over its first envelope or whole, as its content type says."""
        if method.upper() == "GET":
            raise _get_unsupported()
        if content is not None and not isinstance(content, _BYTES):
            # Envelopes whatever the content type: a first chunk that is not one fails the call.
            return self._stream_signing_first_envelope(method, url, headers, aiter(content))
        if _is_enveloped(headers):
            return self._stream_signing_first_envelope(method, url, headers, _chunks(content))
        body = bytes(content or b"")
        headers = _sign_request(self._sign_fn, body, headers)
        return self._inner.stream(method, url, headers=headers, content=body)

    # The body is read when the context is entered, which connectrpc does inside its call timeout.

    @asynccontextmanager
    async def _stream_signing_first_envelope(
        self, method: str, url: str, headers: pyqwest.Headers | None, source: AsyncIterator[bytes]
    ) -> AsyncIterator[pyqwest.Response]:
        try:
            # An empty client stream is signed over b"" and sent; the network rejects it.
            first = await anext(source, None)
            if first is not None:
                _require_one_envelope(first)
            headers = _sign_request(self._sign_fn, first or b"", headers)
        except BaseException:
            await _aclose(source)
            raise
        content = _AsyncChain(first, source)
        async with self._inner.stream(method, url, headers=headers, content=content) as response:
            yield response


class SigningSyncClient:
    """Sync signing wrapper for pyqwest.SyncClient.

    Passed to ConnectRPC sync client via http_client= parameter.
    Signs post() and stream(); get() is refused, since a GET has no body to sign.

    A streaming request is sent once its first message is available: send one (or close the
    stream) before waiting for a response. Bidirectional streams are not supported; only the
    factory-built clients reject them.

    A blocked source or signer is not interrupted: the time it takes to yield and sign the first
    message is deducted from the call's timeout, and if none is left, nothing is sent, the source
    is closed and the call fails with TimeoutError (DEADLINE_EXCEEDED in connectrpc). Bounding the
    time of each read is up to the source. See docs/STREAMING.md.

    Redirects are not followed, so a 3xx response fails the call. A transport passed in must not
    follow them either.
    """

    def __init__(self, sign_fn: SignFn, *, transport: Any | None = None) -> None:
        self._inner = pyqwest.SyncClient(transport=transport or _shared_transport(sync=True, http2=False))
        self._sign_fn = sign_fn

    def get(self, url: str, headers: pyqwest.Headers | None = None, timeout: float | None = None) -> Any:
        raise _get_unsupported()

    def post(
        self,
        url: str,
        headers: pyqwest.Headers | None = None,
        content: bytes | None = None,
        timeout: float | None = None,
    ) -> Any:
        started = time.monotonic()
        body = content or b""
        headers = _sign_request(self._sign_fn, body, headers)
        timeout = _remaining_timeout(timeout, started, "request signing")
        return self._inner.post(url, headers=headers, content=content, timeout=timeout)

    def stream(
        self,
        method: str,
        url: str,
        headers: pyqwest.Headers | None = None,
        content: bytes | Iterable[bytes] | None = None,
        timeout: float | None = None,
    ) -> AbstractContextManager[pyqwest.SyncResponse]:
        """content as for SigningClient.stream."""
        if method.upper() == "GET":
            raise _get_unsupported()
        if content is not None and not isinstance(content, _BYTES):
            return self._stream_signing_first_envelope(method, url, headers, iter(content), timeout)
        if _is_enveloped(headers):
            return self._stream_signing_first_envelope(method, url, headers, iter(_pre_framed(content)), timeout)
        started = time.monotonic()
        body = bytes(content or b"")
        headers = _sign_request(self._sign_fn, body, headers)
        timeout = _remaining_timeout(timeout, started, "request signing")
        return self._inner.stream(method, url, headers=headers, content=body, timeout=timeout)

    @contextmanager
    def _stream_signing_first_envelope(
        self,
        method: str,
        url: str,
        headers: pyqwest.Headers | None,
        source: Iterator[bytes],
        timeout: float | None,
    ) -> Iterator[pyqwest.SyncResponse]:
        started = time.monotonic()
        try:
            first = next(source, None)
            if first is not None:
                _require_one_envelope(first)
            _remaining_timeout(timeout, started, "the first request message")
            headers = _sign_request(self._sign_fn, first or b"", headers)
            timeout = _remaining_timeout(timeout, started, "request signing")
        except BaseException:
            _close(source)
            raise
        content = _SyncChain(first, source)
        with self._inner.stream(method, url, headers=headers, content=content, timeout=timeout) as response:
            yield response
