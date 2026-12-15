# C# Provider SDK — Architecture

## Overview

The C# SDK provides tools for building T-0 Network payment providers on ASP.NET Core with gRPC. It handles cryptographic signing/verification (secp256k1 + Keccak-256), HTTP request authentication, and server lifecycle management.

## Project Structure

| Path in `csharp/sdk/T0.ProviderSdk/` | Responsibility |
|------|----------------|
| `Crypto/` | Keccak-256, secp256k1 ECDSA signing and verification, the `SignFn` delegate |
| `Network/` | The client factory, the signing `DelegatingHandler` and the default deadlines |
| `Provider/` | The signature verification middleware, response validation and the health service |
| `Common/` | Header names, hex helpers and every SDK-raised error text (checked against `cross_test/test_vectors.json`) |
| `KycSharing/` | Helpers that upload and download KYC files |
| `Api/` | Code generated from the root `proto/`, not committed |
| `T0ProviderServer.cs`, `T0Config.cs` | The server builder and the typed configuration |

The unit tests are in `csharp/sdk/T0.ProviderSdk.Tests/`, and the starter template is in `csharp/starter/template/`.

## Key Design Decisions

### Raw Bytes for Signatures

**CRITICAL**: Protobuf encoding is not canonical. Re-encoding a deserialized message produces different bytes. All signing and verification operates on original wire bytes:

- **Server-side**: `SignatureVerificationMiddleware` reads `Request.Body` as raw bytes BEFORE gRPC deserialization
- **Client-side**: `SigningDelegatingHandler` signs `request.Content` bytes as sent. For enveloped content (`application/grpc`, `application/grpc+*`, `application/connect+*`) it signs only the first envelope and pipes the rest through unbuffered (`FirstFrameThenPipeContent`); other content is read whole before sending. See [STREAMING.md](../STREAMING.md).

### Deadlines

Timeouts are gRPC call deadlines: a call without its own deadline gets its method's timeout option from the proto (`tzero.v1.common.timeout`), else `NetworkClientOptions.Timeout` (unary, 30 s) or `StreamTimeout` (client and server streams, 5 min), and the caller's own deadline replaces the default. `NetworkClient.Create` reads the options once per client type, from the static `Descriptor` of the generated client's service class; a client type without one gets the client's timeouts. Every `NetworkClient` factory applies both through an interceptor, which also refuses bidirectional streams; `HttpClient.Timeout` is infinite. All clients share one transport (connection pool), so a client is cheap to create and needs no disposing; the transport sends no keepalive pings, keeps no cookies and does not follow redirects, which would re-send the signed request to another server. The client does not validate requests; the network does. See [STREAMING.md](../STREAMING.md#stream-timeout).

### Two-Phase Server Architecture

```
HTTP Request
  → SignatureVerificationMiddleware (raw bytes, signature check)
  → gRPC deserialization (protobuf → typed message)
  → ProviderService handler (business logic)
```

The middleware runs before gRPC deserialization. If signature verification fails, a gRPC error frame is written directly, with the status code that every SDK uses for that failure ([`CROSS_SDK_RULES.md`](../CROSS_SDK_RULES.md#error-codes-and-messages)).

### T0ProviderServer Builder

Uses a two-phase build pattern because ASP.NET Core requires service registration before `Build()`:

1. **Configuration phase**: Constructor + `Services` / `MapService<THandler>()` / `AddHostedService()` register services on `WebApplicationBuilder`. `MapService` takes the handler of any generated service and reports the service in health
2. **Run phase**: `RunAsync()` calls `Build()`, wires middleware, maps endpoints, starts the server and waits until it stops. `StartAsync()` does the same but returns the running host once the address is bound

### Pluggable Crypto

The client takes a `SignFn` delegate, digest → (signature, 65-byte uncompressed public key), so a test or an external key store needs no real key. `Signer` converts to it:

```csharp
// Production
SignFn signer = Signer.FromHex(privateKey);

// Test or external key store
SignFn signer = digest => (fakeSignature, fakePublicKey);
```

The obsolete `ISigner` interface still works as a compatibility path: `Signer` implements it, every factory has an `ISigner` overload, and the server registers it for dependency injection. New code uses `SignFn`.

Before a request is sent, the client checks the output: the signature is 64 or 65 bytes, then the key is 65 bytes uncompressed. A failure, or a signer that throws, fails the call with Internal "signing the request failed: <cause>", and nothing is sent ([rule S7](../CROSS_SDK_RULES.md#signing)).

## Signature Protocol

```
digest  = Keccak256(body_bytes || LE_uint64(timestamp_ms))
headers = {
  X-Public-Key: "0x" + hex(uncompressed_pubkey_65_bytes),
  X-Signature: "0x" + hex(r[32] + s[32] + v[1]),
  X-Signature-Timestamp: "<milliseconds>"
}
```

- **body_bytes**: for enveloped content, the first envelope as sent, 5-byte prefix included (for a unary gRPC call, the whole body); otherwise the whole body ([STREAMING.md](../STREAMING.md#what-is-signed))
- **Hash**: Keccak-256 (legacy, NOT NIST SHA-3)
- **Curve**: secp256k1 (same as Ethereum)
- **Nonce**: RFC 6979 deterministic (HMAC-SHA256)
- **Canonical**: `s` forced to lower half of curve order
- **Server rules** (timestamp window, key, framing, body limit, error codes): [`CROSS_SDK_RULES.md`](../CROSS_SDK_RULES.md)

## Dependencies

BouncyCastle.Cryptography does secp256k1, ECDSA and Keccak-256. The target framework, the other package references and every version are in [`T0.ProviderSdk.csproj`](../../csharp/sdk/T0.ProviderSdk/T0.ProviderSdk.csproj).
