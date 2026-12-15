# Go SDK

How the Go SDK is built, and the traps in it. Rules shared by every SDK: [`docs/CROSS_SDK_RULES.md`](../docs/CROSS_SDK_RULES.md). Streaming: [`docs/STREAMING.md`](../docs/STREAMING.md). Usage: [`README.md`](README.md).

## How it is built

- **Client** (`network/`): `NewServiceClient` returns a generated ConnectRPC client whose HTTP transport signs the bytes that connect-go built, below the gRPC framer.
- **Server** (`provider/` on top of `signature/`): a middleware verifies the raw request before connect-go sees it. It answers a rejected request itself and puts the verdict of an accepted one into the request context.
- The content type decides what is signed, with one rule for the client and the server (`internal/envelope`): the first envelope of `application/connect+*`, `application/grpc` and `application/grpc+*`, the whole body of anything else. A unary gRPC call is safe with this, because connect-go accepts its body only as exactly one frame.
- `signature/` is public and takes a `KeyResolver`, because the T-0 backend verifies the calls of providers with it (an approved exception).
- Every message is a constant in `internal/contract`. `internal/pubkey` is the only parser of public keys.

## Rules and traps

- **Raw bytes.** Sign and verify the bytes on the wire, never a re-encoded message (S2).
- **Do not narrow what the middleware accepts** (V6). The envelope with its prefix comes from callers that sign the HTTP body: the network over gRPC, and the Go, Python and C# clients. The payload alone comes from signers above the gRPC framer, such as the Java client. Without either path, its callers get `Unauthenticated`.
- **Never buffer a stream.** The middleware checks the length of the first envelope against the limit, reads only that envelope and passes the rest on unread. `Handler` gives the limit to `connect.WithReadMaxBytes` too, which limits each later message.
- **Fail closed.** `signatureErrorInterceptor` refuses a call that has no verdict in its context (V8). A caller's option must not replace it.
- **Keccak-256 is the legacy one:** `sha3.NewLegacyKeccak256()`, not the standard SHA-3 (S1).
- HTTP/2 without TLS is on through `http.Server.Protocols`, with prior knowledge only. HTTP/2 settings belong to the `HTTP2` field of the server that `NewServer` returns.
- `StartServer` returns once the address is bound. An error that ends serving later comes from the shutdown function, which is idempotent and safe for concurrent calls.
- `go/api/` is the only generated code in the repository, because a tagged Go module is its source. The module has a tag of its own, `go/vX.Y.Z`, which `publish.yaml` pushes.
- The shared client and server cases run from the helper's tests (`cross_test/go_helper`), so `go test ./...` here does not cover them.

## Git

Never commit or push without the user's request.
