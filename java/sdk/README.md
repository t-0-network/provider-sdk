# T-0 Provider SDK: Java library

Signs the calls you make to the T-0 Network and verifies the calls the network makes to you. Installation: [java/README.md](../README.md#installation). A complete provider: the [starter template](../starter/template/README.md).

## Client

```java
import network.t0.sdk.crypto.Signer;
import network.t0.sdk.network.BlockingNetworkClient;

Signer signer = Signer.fromHex(privateKeyHex);

try (var client = BlockingNetworkClient.create(
        "https://api.t-0.network",
        signer,
        NetworkServiceGrpc::newBlockingStub)) {

    var response = client.stub().updateQuote(request);
}
```

`AsyncNetworkClient` takes `NetworkServiceGrpc::newStub` and calls back a `StreamObserver`. `FutureNetworkClient` takes `NetworkServiceGrpc::newFutureStub` and returns a `ListenableFuture`. Each works with the stub of any generated service. Clients and servers are thread-safe: create one client and share it.

### Custom signer

The signer is any `DigestSigner`; `Signer` holds the key in memory. A key held elsewhere (an HSM, a KMS) is a function from the 32-byte digest to the signature and the public key:

```java
DigestSigner signer = digest -> new SignResult(
        hsm.sign(digest),    // 64 bytes r‖s, or 65 bytes r‖s‖v
        hsm.publicKey());    // 65 bytes, uncompressed (0x04 ‖ x ‖ y)
```

The client checks the output before it sends anything: a signature that is not 64 or 65 bytes, then a public key that is not 65 bytes uncompressed, fails the call with `INTERNAL` "signing the request failed: <cause>", as does a signer that throws. The signature is sent as it is.

A signer of your own must be thread-safe. It runs while the call's lock is held, so it must return quickly and must not block on network I/O.

## Server

```java
import network.t0.sdk.provider.ProviderServer;

ProviderServer server = ProviderServer.create(8080, networkPublicKeyHex)
    .withService(new MyProviderService())
    .withMaxBodySize(8 * 1024 * 1024)            // default: ProviderServer.DEFAULT_MAX_BODY_SIZE
    .start();

server.awaitTermination();
```

The server verifies and validates every request before your service sees it, validates your responses, and answers the health check itself.

## Raw bytes

The SDK signs the exact message bytes it sends and verifies the exact bytes it receives. Never parse and re-serialize a message to sign or verify it: protobuf encoding is not canonical, so the bytes can differ and the signature fails.

`Signer`, `SignatureVerifier` and `Keccak256` are public, for code that signs or verifies on its own. The digest and the headers: [signature scheme](../../docs/CROSS_SDK_RULES.md#signing). The gRPC frame prefix in signatures: [`docs/java/SIGNATURE_VERIFICATION.md`](../../docs/java/SIGNATURE_VERIFICATION.md).

## Streaming and timeouts

Client- and server-streaming calls are signed over their first request message only, and the call goes out as soon as that message is sent. Each call gets a deadline when it is created: the timeout its method has in the proto (the `tzero.v1.common.timeout` option). The network answers within that time, so the client's timeout does not shorten or lengthen it. A method without the option gets the client's timeout: 30 seconds by default for a unary call, 5 minutes for a streaming call. A deadline that passes before the first message fails the call when that message, or the half-close, comes. A deadline set on the stub or on the caller's `Context` replaces both, shorter or longer. Bidirectional streams and calls with a non-identity compressor are refused with `UNIMPLEMENTED` before anything is sent.

```java
// Methods without a timeout option: 30 s for unary calls, 30 min for streaming calls
try (var client = AsyncNetworkClient.create("https://api.t-0.network", signer,
        NetworkServiceGrpc::newStub, Duration.ofSeconds(30), Duration.ofMinutes(30))) {
    client.stub(2, TimeUnit.MINUTES).updateQuote(request, responseObserver); // this call only
    // Wait for the observer's onCompleted or onError here: leaving the block closes the client.
}
```

The streaming rules shared by every SDK: [`docs/STREAMING.md`](../../docs/STREAMING.md).

## KYC files

`KycFiles.uploadFile` and `KycFiles.downloadFile` run a `KycFileService` stream on a blocking V2 stub the caller already built. They do not sign or retry. `upload_id` is sent as given. `downloadFile` returns `DownloadedFile`, the generated metadata and the bytes.

`KycFileService` is served by the KYB API, not by the network, so the client needs the KYB base URL. By default T-0 registers the network key with the KYB API, and the client signs with it, as the network client does. The KYB API's base URL, key and signing: [`docs/KYB_API.md`](../../docs/KYB_API.md).

```java
Signer signer = Signer.fromHex(privateKeyHex); // the network key
String kybUrl = "https://app-api.t-0.network";
var files = BlockingNetworkClient.create(kybUrl, signer, KycFileServiceGrpc::newBlockingV2Stub);
long fileId = KycFiles.uploadFile(files.stub(), UploadFileRequest.Metadata.newBuilder()
        .setPayoutProviderId(pid).setClientId(cid).setFileName("passport.pdf").build(),
        Files.readAllBytes(path));
DownloadedFile file = KycFiles.downloadFile(files.stub(),
        DownloadFileRequest.newBuilder().setFileId(fileId).build());
```

A download holds the file in memory at least twice: the buffer it grows and the bytes it returns. A 50 MiB file takes 100 MiB or more. One transfer uses the stream timeout (5 minutes) unless the caller sets a longer deadline on the stub (`withDeadlineAfter`), or a longer stream timeout on the client.

## Errors and troubleshooting

A failed blocking call throws `StatusRuntimeException`; an async one calls `onError`, and a future's `get()` throws an `ExecutionException` with it as the cause. A wrong setting (endpoint, key, timeout) throws `IllegalArgumentException` when the client or server is built.

| What you see | Cause |
|---|---|
| `UNAUTHENTICATED` "signature verification failed" | The signed bytes are not the bytes that arrived, most often because a message was parsed and serialized again. The logger `network.t0.sdk.provider.SignatureVerificationInterceptor` at `DEBUG` says which form of the body was tried. |
| `UNAUTHENTICATED` "request signed with unknown public key" | The server was created with another network public key than the caller's. Sandbox and production have different keys. |
| `INVALID_ARGUMENT` with a timestamp message | The clocks differ by more than 60 seconds. Synchronize them (NTP). |
| `DEADLINE_EXCEEDED` | The call's deadline passed. Set a longer one on the call: `client.stub(60, TimeUnit.SECONDS)`. A longer client timeout does not help a method that has its own ([Streaming and timeouts](#streaming-and-timeouts)). |
| `INTERNAL` "signing the request failed" | Your signer failed or returned a wrong result. Nothing was sent. |
| `UNAVAILABLE` | The connection failed. |

## Contributing

[CONTRIBUTING.md](../../CONTRIBUTING.md), and [java/CLAUDE.md](../CLAUDE.md) for how the SDK is built. Benchmarks of the cryptography: `./gradlew :sdk:jmh`.
