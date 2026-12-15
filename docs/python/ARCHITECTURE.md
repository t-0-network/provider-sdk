# T-0 Provider Python SDK: architecture

This page explains how the Python SDK verifies the calls it receives and signs the calls it sends, and why it is built that way. Other topics have a page of their own:

- The rules every SDK shares, e.g., headers, key format, timestamp window, body limit, order of checks and error codes: [`docs/CROSS_SDK_RULES.md`](../CROSS_SDK_RULES.md). Streaming calls: [`docs/STREAMING.md`](../STREAMING.md).
- How to use the SDK: [`python/README.md`](../../python/README.md). The starter project: [`python/starter/template/README.md`](../../python/starter/template/README.md).
- Dependency floors and the reason for each: the comments in [`python/sdk/pyproject.toml`](../../python/sdk/pyproject.toml). Known traps: [`PITFALLS.md`](PITFALLS.md).
- Build, tests and generated code: [`CONTRIBUTING.md`](../../CONTRIBUTING.md).

## Modules

| Module | Responsibility |
|--------|---------------|
| `crypto/` | Keccak-256 hashing, secp256k1 keys, ECDSA signing and verification |
| `common/` | HTTP header names shared by the client and the server |
| `network/` | The signing wrappers around the HTTP client, and the client factories |
| `provider/` | The ASGI and WSGI verification middleware, the ConnectRPC interceptors, the health service and the handler factories |
| `api/` | Code generated from the root `proto/`, not committed |

`network/` and `provider/` both use `crypto/` and `common/`, and neither imports the other.

## Server: verification in two phases

The server verifies a signature in two phases, because the check needs the raw body bytes and no ConnectRPC interceptor sees them. An interceptor sees the decoded message or, for a metadata interceptor, only the headers. So the ASGI or WSGI middleware verifies the raw bytes, and a ConnectRPC interceptor turns its result into the error code.

```mermaid
sequenceDiagram
    participant Client
    participant MW as ASGI/WSGI middleware<br/>(phase 1)
    participant CV as contextvars
    participant INT as ConnectRPC interceptor<br/>(phase 2)
    participant H as Service handler

    Client->>MW: HTTP request
    MW->>MW: Check the method and the X-Public-Key,<br/>X-Signature and X-Signature-Timestamp headers,<br/>the window, the network key, the signature length
    MW->>MW: Read the body (size limit),<br/>unless a check failed
    MW->>MW: Verify Keccak256(body ∥ timestamp_LE)

    alt A check failed
        MW->>CV: Store the SignatureVerificationError
    else Verification passed
        MW->>CV: Store None
    end

    MW->>INT: Call the ConnectRPC app with the body replayed<br/>(an empty body if rejected)
    INT->>CV: Read the stored result

    alt Error present
        INT-->>Client: ConnectError with the error's code
    else No error
        INT->>H: Call the service method
        H-->>Client: Response
    end
```

**Phase 1, the ASGI or WSGI middleware:**
- Both variants check the signature headers first (rule V10 in [`docs/CROSS_SDK_RULES.md`](../CROSS_SDK_RULES.md)), then read the body (at most the limit, and a declared `Content-Length` over it is refused unread), then verify the signature over the raw bytes, and store any error in a `contextvars.ContextVar`.
- The signature covers the whole body. If it fails there, and the body is a gRPC body of exactly one uncompressed frame, the middleware verifies it again over the message without its 5-byte prefix, because the Java SDK signs that way (rule V6). `_verify_body()` in `middleware.py` does both.
- **ASGI:** the middleware reads the body through the raw `receive` callable and replays it with a synthetic `receive`. After the body, that `receive` is the server's own, so the app learns of a disconnect when the client disconnects, not before. For a rejected request that the caller is still sending, the middleware sends the answer at once and reads the rest of the body, within limits, before it ends the response. `_AnswerThenDrain` in `middleware.py` does this, and its docstring gives the reason.
- **WSGI:** the middleware reads the body from `environ["wsgi.input"]` and replaces it with a `BytesIO`.
- A rejected request goes on with an empty body. The interceptor answers it before ConnectRPC reads the body, so the answer is the rejection whatever the body and its encoding headers hold. On WSGI the empty input also matters after the answer, because ConnectRPC then reads what is left of the input over HTTP/1, up to `CONTENT_LENGTH`.

**Phase 2, the ConnectRPC interceptor:**
- It is a ConnectRPC metadata interceptor at the front of the list, so it runs before the request body is read or decoded, for every kind of method, unary and streaming.
- It reads the stored result and raises a `ConnectError` with the error's code, or passes the call to the service handler.
- `signature_error_var` defaults to `NOT_VERIFIED`, and the middleware resets it when the app returns. A call that the middleware did not verify gets `INTERNAL` ("no signature result in context").
- `handler()` and `handler_sync()` put the signature interceptor first after the `HandlerOption`s have run, so no option can remove it.

The two phases share the result through `contextvars.ContextVar`, which is scoped to one request in both async code (each ASGI coroutine) and sync code (each WSGI request thread).

## Client: the signing wrapper

On the client side, the SDK wraps the HTTP client and adds the signature headers to each request. ConnectRPC Python calls at most three methods on its HTTP client, `get()`, `post()` and `stream()`. The signing wrapper signs `post()` and `stream()`, adds the headers, and passes the call to the real HTTP client. A GET is refused in `get()` and `stream()`, because it has no body to sign.

```mermaid
sequenceDiagram
    participant App as Provider application
    participant CC as ConnectRPC client
    participant SC as SigningClient
    participant PQ as pyqwest.Client
    participant Net as T-0 Network

    App->>CC: RPC call (e.g., update_quote)
    CC->>SC: stream()
    SC->>SC: timestamp_ms = current time
    SC->>SC: digest = Keccak256(body ∥ LE_u64(timestamp_ms))
    SC->>SC: signature, pub_key = sign(digest)
    SC->>SC: Add X-Public-Key, X-Signature,<br/>X-Signature-Timestamp headers
    SC->>PQ: The same method, with the signed headers
    PQ->>Net: HTTP POST
    Net-->>PQ: HTTP response
    PQ-->>SC: Response
    SC-->>CC: Response
    CC-->>App: Decoded response
```

**What is signed:** the content type decides it, not the method that carries the call. The wrapper signs the first envelope as sent for `application/connect+*`, `application/grpc` and `application/grpc+*`, which covers Connect streams and every gRPC call. It signs the whole body for anything else, which is a Connect unary call. Which method of the HTTP client carries a call is a detail of connectrpc.

**Streaming requests:** for a client-streaming call, ConnectRPC hands `stream()` an iterator of envelopes, one per message. The wrapper signs the first envelope as soon as it is available, sends at once and forwards the rest unbuffered. See [docs/STREAMING.md](../STREAMING.md#when-the-request-is-sent).

**Wrapper, not subclass:** the wrapper holds the real client and delegates to it. ConnectRPC calls only `get()`, `post()` and `stream()`, so the wrapper covers everything it uses, and nothing else of `pyqwest.Client` leaks through.

The SDK has an async wrapper (`SigningClient` around `pyqwest.Client`) and a sync one (`SigningSyncClient` around `pyqwest.SyncClient`). Their transports don't follow redirects, because a redirect would send the signed request, headers included, to another URL. A 3xx response fails the call.

## Generic handler and client factories

The handler and client factories work with any generated ConnectRPC service, and they hold no code for a particular service.

**Server side:** `handler()` takes any generated `ConnectASGIApplication` class and an object that implements the service Protocol. `new_asgi_app()` puts several of them into one ASGI app. For sync servers, `handler_sync()` takes `ConnectWSGIApplication` classes, and `new_wsgi_app()` puts them together.

**Client side:** `new_service_client()` takes any generated `ConnectClient` class and returns an instance that signs every request.

Go does this with generics (`Handler[T any]`, `NewServiceClient[T]`). Python uses `TypeVar` and the Protocol classes that the generator writes:

```python
app = new_asgi_app(
    network_public_key,
    handler(ProviderServiceASGIApplication, my_provider_impl),
    handler(AnotherServiceASGIApplication, my_other_impl),
)

client = new_service_client(private_key, NetworkServiceClient, base_url=DEFAULT_BASE_URL)
```

## Generated code and its imports

`scripts/buf-generate.sh` generates the code in `sdk/src/t0_provider_sdk/api/` from the root `proto/` and `buf.gen.yaml`. Git ignores it, and the wheel and sdist include it, so installing the SDK doesn't need `buf`. See [CONTRIBUTING.md, "Generated code"](../../CONTRIBUTING.md#generated-code).

The generated code imports its own modules by absolute paths, such as `from tzero.v1.payment import provider_pb2`. So the SDK's `__init__.py` adds `api/` to `sys.path` when it is imported. Application code imports the generated types through `t0_provider_sdk.api`, as the starter and the README do: that path does not depend on what was imported before it. Both paths give the same message classes.
