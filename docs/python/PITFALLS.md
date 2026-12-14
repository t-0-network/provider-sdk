# Pitfalls & Wrong Directions

Lessons from the initial implementation session. Saves future debugging time.

---

## 1. Keccak256 ≠ SHA3-256

| Approach | Result |
|----------|--------|
| `hashlib.sha3_256()` | **WRONG** — SHA3-256 uses different padding (NIST) than Keccak256 (pre-NIST). Produces different hashes. Go SDK uses pre-NIST Keccak256. |
| `pysha3` | **BROKEN** — incompatible with Python 3.13, fails to compile. |
| `pycryptodome` `Crypto.Hash.keccak` | **CORRECT** — `keccak.new(digest_bits=256)` produces Ethereum-compatible Keccak256. |

```python
# WRONG
import hashlib
hashlib.sha3_256(data).digest()  # Different padding, different output

# CORRECT
from Crypto.Hash import keccak
keccak.new(digest_bits=256, data=data).digest()
```

---

## 2. `connectrpc` PyPI Package — Historical Naming

| Version range | PyPI name | Notes |
|---|---|---|
| ≤ 0.9.0 | `connect-python` | Original name. Imported as `connectrpc`. |
| ≥ 0.10.0 | `connectrpc` | Distribution renamed by upstream. **Pin `>=0.10.0`** so resolvers skip the squatted v0.0.1 by Gaudiy. |
| ≥ 0.11.0 | `connectrpc` | Default codec switched to the protobuf-py runtime. Stubs must be generated with `protobuf=google` (they then import `connectrpc.compat`); 0.11.0's compat layer was broken upstream. Symptom of a mismatch: every request fails with `ConnectError('to_binary')`. |
| ≥ 0.12.1 | `connectrpc` | The generated stubs also import `DEFAULT_READ_MAX_BYTES`, which 0.11 lacks. |
| 0.12.1 with protobuf-py ≥ 0.7 | `connectrpc` | Importing connectrpc fails with `cannot import name 'api_pb' from 'protobuf.wkt'`, because protobuf-py 0.7 no longer re-exports the `*_pb` modules from `protobuf.wkt`. connectrpc 0.13.0 imports them from `protobuf.wkt.google.protobuf`. protovalidate 2.0 fails the same way, so the SDK floor is **`protovalidate>=2.1`**. |
| ≥ 0.13.0 | `connectrpc` | `MethodInfo` requires `stream_type`. Stubs from an older plugin, and a `MethodInfo` built by hand without it (see `provider/health.py`), fail on import with `TypeError: MethodInfo.__init__() missing 1 required keyword-only argument: 'stream_type'`. |
| ≥ 0.14.0 | `connectrpc` | The client sends a Connect unary call through `http_client.stream()` with a bytes body, where 0.13 called `post()` (see [section 10](#10-pyqwestclient--wrapper-not-subclass)). SDK 1.4.3 and older read that body as envelopes. Symptom: unary calls fail with `streaming request ends inside its first message`. An exception of the HTTP client that is not an I/O error is `INTERNAL`, where 0.13 reports `UNAVAILABLE`. The SDK floor is **`>=0.14.0`**, the version the stubs are generated with. |

The lesson: the same PyPI name can mean different things across versions. Pin the floor (`>=0.10.0`) — never `>=0.0.1` — so the squat can't satisfy the constraint.

---

## 3. `buf.validate` Dependency — 3 Failed Approaches

Generated protobuf code imports `from buf.validate import validate_pb2`. Resolving this was the hardest dependency issue.

### Attempt 1: `protovalidate` PyPI package
```bash
uv add --package t0-provider-sdk protovalidate
```
**Failed** — `protovalidate` itself needs `buf.validate` stubs, doesn't ship them. (From 2.0 it carries a private copy for its own use, `protovalidate._gen.buf.validate`, but still not the `buf.validate.validate_pb2` module that the generated code imports.)

### Attempt 2: BSR (Buf Schema Registry) generated SDK
```bash
uv pip install --extra-index-url https://buf.build/gen/python \
  bufbuild-protovalidate-protocolbuffers-python
```
**Worked standalone** but couldn't be added to `pyproject.toml` reproducibly.

### Attempt 3: BSR as `uv` index
```toml
# pyproject.toml
[[tool.uv.index]]
name = "buf"
url = "https://buf.build/gen/python"
```
**Failed** — `uv sync` hangs indefinitely. BSR's package index is apparently not fully compatible with PEP 503 / uv's resolver.

### Solution: generate the stubs into `api/`
The Python plugins in the root `buf.gen.yaml` set `include_imports: true`, so `buf generate` writes `buf/validate/validate_pb2.py` inside `api/` next to the SDK's own messages, from the protovalidate version `buf.lock` pins. Like the rest of `api/` the stubs are not committed; `api/buf/__init__.py` and `api/buf/validate/__init__.py` are handwritten and committed, and the SDK's `__init__.py` puts `api/` on `sys.path` (see pitfall #4). [`python/CLAUDE.md`](../../python/CLAUDE.md#proto-code-generation) describes how the code is generated.

**`protovalidate` stays a dependency:** `provider/validate.py` uses its validator. From 2.0 protovalidate carries its own copy of the `buf.validate` messages, so it does not need these stubs and the order of imports does not matter. The stubs in `api/` are for the SDK's generated `_pb2` code.

### buf.gen.yaml — managed.disable
Add to prevent buf from managing third-party proto options:
```yaml
managed:
  enabled: true
  disable:
    - module: buf.build/googleapis/googleapis
    - module: buf.build/bufbuild/protovalidate
```

---

## 4. Generated Proto Imports Need `sys.path` Hack

Generated code uses **absolute top-level imports**:
```python
from tzero.v1.common import common_pb2      # not t0_provider_sdk.api.tzero...
from buf.validate import validate_pb2        # not t0_provider_sdk.api.buf...
```

These packages live inside `sdk/src/t0_provider_sdk/api/` but Python doesn't know that.

**Fix** in `sdk/src/t0_provider_sdk/__init__.py`:
```python
import sys
from pathlib import Path

_api_dir = str(Path(__file__).parent / "api")
if _api_dir not in sys.path:
    sys.path.insert(0, _api_dir)
```

This must execute before any proto imports. Works for both editable installs and installed packages.

---

## 5. `subprocess.run()` Blocks asyncio Event Loop

In cross-tests, running a Go client via `subprocess.run()` while a Python uvicorn server is running in the same event loop **blocks the loop entirely**. The server never processes the Go client's request → timeout.

```python
# WRONG — blocks event loop, server can't respond
result = subprocess.run(["./go_helper", "call-pay-out", ...], capture_output=True, timeout=15)

# CORRECT — non-blocking subprocess
proc = await asyncio.create_subprocess_exec(
    "./go_helper", "call-pay-out", ...,
    stdout=asyncio.subprocess.PIPE,
    stderr=asyncio.subprocess.PIPE,
)
stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=15)
```

Similarly, port-readiness checks must be async:
```python
# WRONG
def _wait_for_port(port, timeout=10):
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1)
            return
        except OSError:
            time.sleep(0.1)  # blocks event loop

# CORRECT
async def _async_wait_for_port(port, timeout=10):
    deadline = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < deadline:
        try:
            _, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.close()
            await writer.wait_closed()
            return
        except OSError:
            await asyncio.sleep(0.1)
```

---

## 6. pytest Collects Classes with `Test` Prefix

Any class named `TestSomething` with an `__init__` causes:
```
PytestCollectionWarning: cannot collect test class 'TestProviderService'
because it has a __init__ constructor
```

**Fix**: prefix non-test classes with `_`:
```python
# WRONG
class TestProviderService:  # pytest tries to collect this
    def __init__(self, network_client): ...

# CORRECT
class _ProviderService:     # underscore prefix, pytest ignores
    def __init__(self, network_client): ...
```

---

## 7. `tests/__init__.py` Breaks pytest Import Resolution

Adding `__init__.py` to `tests/` and `tests/cross_test/` causes:
```
ModuleNotFoundError: No module named 'tests.cross_test'
```

pytest's default import mode (`importlib`) conflicts with treating `tests` as a regular package. The `tests` directory is a namespace, not a package.

**Fix**: Don't create `__init__.py` in `tests/` or `tests/cross_test/`. Only SDK's internal `sdk/tests/` has `__init__.py` files.

---

## 8. Protobuf Non-Canonical Encoding

**Critical for signatures.** Re-encoding a deserialized protobuf message produces **different bytes** from the original wire format. Field ordering, unknown fields, default values — all can change.

```python
# WRONG — signature verification will fail
msg = SomeMessage()
msg.ParseFromString(body)
digest = keccak256(msg.SerializeToString() + timestamp_bytes)  # different bytes!
verify_signature(pub_key, digest, sig)

# CORRECT — use original wire bytes
digest = keccak256(raw_body_bytes + timestamp_bytes)
verify_signature(pub_key, digest, sig)
```

The ASGI middleware intercepts raw body bytes from `receive()` and the WSGI middleware reads from `environ["wsgi.input"]` BEFORE ConnectRPC deserializes them. This is by design — never re-serialize for signature operations.

---

## 9. ConnectRPC Python: `Interceptor` Is a Union Type

```python
# WRONG — no base class to inherit from
class MyInterceptor(Interceptor):  # TypeError: cannot subclass Union
    ...

# CORRECT — implement the UnaryInterceptor Protocol
class MyInterceptor:
    async def intercept_unary(self, call_next, request, ctx):
        # ... pre-processing
        response = await call_next(request, ctx)
        # ... post-processing
        return response
```

`Interceptor = UnaryInterceptor | ClientStreamInterceptor | ServerStreamInterceptor | BidiStreamInterceptor | MetadataInterceptor` — it's a type alias, not a class.

Each kind runs for its own kind of method only: a `UnaryInterceptor` never sees a streaming call. A check that must cover every call, such as the signature check, is a `MetadataInterceptor` (`on_start`, `on_end`). On a server, the metadata interceptors at the front of the list run before the request body is read, so one there can refuse a call without decoding its body. `SignatureErrorInterceptor` is one, and `handler()` keeps it first.

---

## 10. `pyqwest.Client` — Wrapper, Not Subclass

A subclass of `pyqwest.Client` inherits every request method it does not override, and each of those would send requests unsigned. The wrapper exposes only the methods it signs.

```python
# WRONG — every method not overridden here sends unsigned
class SigningClient(pyqwest.Client):
    def post(self, url, headers=None, content=None):
        headers = self._sign(content, headers)
        return super().post(url, headers=headers, content=content)

# CORRECT — wrapper/delegation pattern
class SigningClient:
    def __init__(self, sign_fn):
        self._inner = pyqwest.Client()
        self._sign_fn = sign_fn

    async def post(self, url, headers=None, content=None):
        headers = self._sign(content or b"", headers)
        return await self._inner.post(url, headers=headers, content=content)
```

ConnectRPC calls at most 3 methods: `get()`, `post()`, `stream()`. Only these need wrapping, and a GET is refused: it has no body to sign.

Do not choose what to sign by the method called. Which method carries a Connect unary call differs between connectrpc versions, and `stream()` gets bytes of two kinds:

| Call | connectrpc 0.13 | connectrpc 0.14 |
|---|---|---|
| Connect unary | `post()`, bytes | `stream()`, bytes |
| gRPC unary, server streaming | `stream()`, bytes of one envelope | `stream()`, bytes of one envelope |
| Client streaming | `stream()`, iterator of envelopes | `stream()`, iterator of envelopes |

The content type tells a bytes body that holds envelopes (`application/connect+*`, `application/grpc`, `application/grpc+*`) from a unary one. The first is signed over its first envelope as sent, the second whole; see [docs/STREAMING.md](../STREAMING.md#what-is-signed). The bytes do not tell them apart: those of `DoubleValue(1.0)` (`09 00 00 00 00 00 00 f0 3f`) also read as an envelope with an empty payload and more data after it.

---

## 11. Signature Byte Format: pycryptodome vs Go

| SDK | Format | Layout |
|-----|--------|--------|
| Go (`btcec.SignCompact`) | `[v+27, r(32), s(32)]` → rearranged to `[r(32), s(32), v-27]` | 65 bytes |
| Python (`DSS.sign`) | `[r(32), s(32)]`, then `v` appended by the signer | 65 bytes |

Both produce the same final format: `r(32) || s(32) || v(1)` where `v ∈ {0, 1}`.

Go's `VerifySignature()` uses only `signature[:64]` (strips v), and so does Python's `verify_signature`.

DSS takes a hash object, not bytes, and its deterministic mode builds the RFC 6979 HMAC from that object. A Keccak object would make the nonce come from HMAC-Keccak and give signatures no other SDK makes. The signer passes `_Prehashed(digest)`, whose `new` is SHA-256's (rule S6).

---

## 12. Python Plugins Without `include_imports`

Without `include_imports: true` on the Python plugins in `buf.gen.yaml`, `buf generate` does NOT generate stubs for dependencies like `buf.validate`, and the SDK fails at import with `ModuleNotFoundError: No module named 'buf.validate'`. Keep the option, and keep the committed `__init__.py` files that make `api/buf/` and `api/buf/validate/` regular packages.

---

## 13. WSGI Body Replay: Must Replace `wsgi.input`

WSGI middleware that reads `environ["wsgi.input"]` consumes the stream — the downstream app gets an empty body. After reading, you must replace `wsgi.input` with a `BytesIO` and update `CONTENT_LENGTH`.

```python
# WRONG — downstream app gets empty body
body = environ["wsgi.input"].read()
# ... verify signature ...
return app(environ, start_response)  # app reads empty stream

# CORRECT — replay body via BytesIO
body = environ["wsgi.input"].read()
# ... verify signature ...
environ["wsgi.input"] = io.BytesIO(body)
environ["CONTENT_LENGTH"] = str(len(body))
return app(environ, start_response)
```

The WSGI middleware (`middleware_wsgi.py`) handles this automatically. This is the WSGI equivalent of the ASGI `_replay_receive()` pattern.

---

## 14. WSGI Headers: `HTTP_` Prefix in `environ`

WSGI stores HTTP headers with a `HTTP_` prefix and underscores instead of hyphens: `X-Public-Key` becomes `HTTP_X_PUBLIC_KEY`. `Content-Type` and `Content-Length` are special cases with no prefix.

```python
# WRONG — looking for the header directly
pub_key = environ.get("X-Public-Key")  # None

# CORRECT — WSGI format
pub_key = environ.get("HTTP_X_PUBLIC_KEY")
```

The `_parse_wsgi_headers()` function in `middleware_wsgi.py` converts all `HTTP_*` keys to lowercase-hyphenated format for the checks it shares with the ASGI middleware (`_check_headers()` and `_verify_body()`).

---

## 15. ASGI Body Replay: Report a Disconnect Only When the Server Does

ASGI middleware that reads the body gives the app a `receive` that replays it. What that `receive` returns after the body matters: connectrpc watches it while a handler runs and cancels the handler on `http.disconnect`. A replay that answers `http.disconnect` right after the body cancels every handler that awaits (a call to the network, a database query): the caller gets `canceled` (HTTP 499), while a handler that never awaits still answers, so a health check passes.

```python
# WRONG — every handler that awaits is cancelled
async def receive():
    if not sent:
        return {"type": "http.request", "body": body, "more_body": False}
    return {"type": "http.disconnect"}

# CORRECT — after the body, the server's own receive: a disconnect when the client disconnects
async def replay():
    if not sent:
        return {"type": "http.request", "body": body, "more_body": False}
    return await receive()
```

`_replay_receive()` in `middleware.py` does this. Test harnesses must model the server the same way: a `receive` that returns the body and then waits. One that keeps returning immediately hides this bug, or spins connectrpc's disconnect watch.

---

## Quick Reference: Dependency Gotchas

| Want | Don't Use | Use Instead | Why |
|------|-----------|-------------|-----|
| Keccak256 | `pysha3`, `hashlib.sha3_256` | `pycryptodome` (`Crypto.Hash.keccak`) | py3.13 compat, correct padding |
| ConnectRPC | `connectrpc<0.14.0` | `connectrpc>=0.14.0` | The floor is the version the stubs are generated with (protoc-gen-connectrpc 0.14). The stubs target the `google.protobuf` compat codec introduced in v0.11 and pass `stream_type` to `MethodInfo`, so runtimes before 0.13 reject them, and stubs from an older plugin fail to import on 0.13 or newer |
| protovalidate | `protovalidate<2.1` | `protovalidate>=2.1` | 2.0 imports `FieldOptions` from `protobuf.wkt`, which protobuf-py 0.7 no longer re-exports, so it fails to import |
| buf.validate stubs | the `protovalidate` package (ships no stubs), BSR index | `include_imports: true` on the Python plugins in `buf.gen.yaml`, generated under `api/` | Self-contained, no external index |
| Async subprocess | `subprocess.run()` | `asyncio.create_subprocess_exec()` | Non-blocking in event loop |
