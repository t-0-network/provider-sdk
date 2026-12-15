# Python SDK

How the Python SDK is built, and the traps in it. Rules shared by every SDK: [`docs/CROSS_SDK_RULES.md`](../docs/CROSS_SDK_RULES.md). Streaming: [`docs/STREAMING.md`](../docs/STREAMING.md). Usage: [`README.md`](README.md).

## How it is built

- **Server, two phases.** The check needs the raw body, and no ConnectRPC interceptor sees it. So an ASGI or WSGI middleware verifies the raw bytes and stores the result in a `ContextVar`, and a ConnectRPC interceptor turns that result into the error. Do not merge the two.
- The middleware answers a request that is not a POST itself. Any other rejected request goes on with an empty body, and the interceptor answers it before ConnectRPC reads or decodes anything.
- **Client, a wrapper.** `SigningClient` (sync: `SigningSyncClient`) holds the `pyqwest` client and signs what ConnectRPC sends through it.
- **Generic factories.** `handler()` and `new_service_client()`, and their sync versions, take any generated ConnectRPC class. Keep service-specific code out of them.

## Server traps

- **Fail closed.** `signature_error_var` defaults to `NOT_VERIFIED`, and the middleware resets it when the app returns, so a call that it did not verify is refused. `handler()` puts the signature interceptor first after the options have run, so no option can remove it.
- The signature interceptor is a `MetadataInterceptor`. Only that kind runs for every method, streaming included, and before the body is read. `Interceptor` is a union of Protocols, not a base class.
- **ASGI replay.** After the replayed body, `receive` must be the server's own. One that reports `http.disconnect` right after the body makes connectrpc cancel every handler that awaits, while a health check still passes. A test harness must also wait after the body.
- A rejected ASGI request is answered at once, and the rest of its body is read before the response ends. The docstring of `_AnswerThenDrain` gives the reason.
- **WSGI replay.** Reading `wsgi.input` consumes it, so the middleware puts back a `BytesIO` and sets `CONTENT_LENGTH`.

## Client traps

- **Wrap `pyqwest.Client`, never subclass it.** A subclass sends every method that it does not override unsigned. ConnectRPC calls only `get()`, `post()` and `stream()`; a GET is refused, because it has no body to sign.
- **The content type decides what is signed, not the method called.** `stream()` carries every kind of call. Bytes that hold envelopes are signed over the first one, other bytes whole, and an iterator is always read as envelopes. The bytes cannot tell them apart: `DoubleValue(1.0)` also reads as an envelope.
- The SDK's transports set `follow_redirects=False`, or the signed request goes to another server, and `tls_include_system_certs=True`, without which they trust no CA and every `https://` call fails.

## Dependencies and generated code

- **Keccak-256** comes from `Crypto.Hash.keccak`. `hashlib.sha3_256` pads differently, and `pysha3` does not build on Python 3.13.
- `DSS` derives the RFC 6979 nonce from the hash object it gets. The signer passes one whose `new` is SHA-256's, or the signatures differ from those of the other SDKs (S6).
- The exact `protoc-gen-connectrpc` pin in `pyproject.toml` equals the `connectrpc` floor in `sdk/pyproject.toml`. Stubs of one minor version can fail to import on another. Move both together.
- The stubs are generated with `protobuf=google`. An app or client assembled by hand passes the `connectrpc.compat` codecs, and a `MethodInfo` built by hand needs a `stream_type`, as in `provider/health.py`.
- Generated code imports `tzero.v1...` and `buf.validate` as top-level packages, so `t0_provider_sdk/__init__.py` puts `api/` on `sys.path`. Applications import the types through `t0_provider_sdk.api`, which works whatever was imported before.
- Keep `include_imports: true` in `buf.gen.yaml` and the committed `__init__.py` files under `api/buf/`. Without them the import of `buf.validate` fails.
- The dependency floors in `starter/template/pyproject.toml` belong to the customer's project, and Dependabot does not touch them. Raise one by hand, after checking how the template uses the library and that a test covers it.

## Test traps

- `subprocess.run()` in an async test blocks the event loop that also runs the server, and the call times out. Use `asyncio.create_subprocess_exec`, and wait for a port with `asyncio.open_connection`.
- Do not add `__init__.py` to `tests/` or `tests/cross_test/`. `sdk/tests/` is already a package named `tests`, and the two clash.

## Git

Never commit or push without the user's request.
