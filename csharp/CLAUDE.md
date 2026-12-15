# C# SDK

How the C# SDK is built, and the traps in it. Rules shared by every SDK: [`docs/CROSS_SDK_RULES.md`](../docs/CROSS_SDK_RULES.md). Streaming: [`docs/STREAMING.md`](../docs/STREAMING.md). Usage: [`README.md`](README.md).

## How it is built

- The SDK speaks gRPC only, on ASP.NET Core and Grpc.Net.Client.
- **Client:** `NetworkClient.Create` takes the client of any generated service. A `DelegatingHandler` signs the content as it is sent, below the gRPC framer, so the signature covers the 5-byte prefix.
- **Server:** `T0ProviderServer` collects registrations first and builds afterwards, because ASP.NET Core takes services only before `Build()`. A middleware verifies the raw body before gRPC decodes it and answers a rejected request itself.
- `RunAsync` serves until the host stops. `StartAsync` returns the running host once the address is bound.

## Rules and traps

- **Raw bytes.** Sign and verify the bytes on the wire, never a re-encoded message (S2).
- **Never buffer a stream.** Enveloped content is signed over its first envelope, and the rest is piped on unread.
- **Timeouts are call deadlines,** set by an interceptor (C1). `HttpClient.Timeout` stays infinite: it runs until the response headers, which for a client stream is the whole upload.
- **All clients share one transport,** so a client is cheap and needs no disposing. It does not follow redirects (C3), keeps no cookies and sends no keepalive pings.
- **`ISigner` is obsolete but must keep working:** `Signer` implements it, the server registers it, and each factory has an overload for it. `[OverloadResolutionPriority(-1)]` on those overloads makes a `Signer` pick the `SignFn` one.
- `Api/` is generated and not committed ([CONTRIBUTING.md](../CONTRIBUTING.md#generated-code)).
- A test that needs the Go helper is marked `[GoHelperFact]`. Without the helper it is skipped on a developer's machine and fails in CI.
