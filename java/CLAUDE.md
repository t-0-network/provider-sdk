# Java SDK

How the Java SDK is built, and the traps in it. Rules shared by every SDK: [`docs/CROSS_SDK_RULES.md`](../docs/CROSS_SDK_RULES.md). Streaming: [`docs/STREAMING.md`](../docs/STREAMING.md). Usage: [`sdk/README.md`](sdk/README.md).

## How it is built

- The SDK speaks gRPC only, through grpc-java.
- **Client:** an interceptor serializes each message once and sends those bytes on, so gRPC cannot encode them again. It signs the first message only. It sits above the gRPC framer, so the signature does not cover the 5-byte prefix.
- **Server:** `ProviderServer` takes messages as raw streams, and an interceptor verifies them before they are decoded. gRPC has already removed the prefix, so the interceptor rebuilds it for the second check.
- `common/` holds classes that are public only because packages of one library cannot share a class otherwise, such as `PublicKeys`. They are internal.

## Rules and traps

- **Raw bytes.** Sign and verify the bytes on the wire, never a re-encoded message (S2).
- **Both framings are load-bearing. Do not remove either** (V6). Each has real callers, and without it those callers get `UNAUTHENTICATED`. Read [`docs/java/SIGNATURE_VERIFICATION.md`](../docs/java/SIGNATURE_VERIFICATION.md) before you touch `SignatureVerificationInterceptor`.
- **The client call starts with its first message,** because the signature headers need it. One lock is held until that message is sent. Before then, a cancel sends nothing and closes the listener with `CANCELLED`, and a deadline that passes fails the call only when the message comes. Read [`docs/STREAMING.md`](../docs/STREAMING.md) before you touch `SigningClientInterceptor`.
- Bidirectional calls are refused, and so are calls with a compressor other than identity: the signature would not cover the compressed bytes.
- **Java 17 for clients, JDK 21 to build.** The SDK compiles with `--release 17`. The starter template compiles for 21.
- The runtime version is in `META-INF/sdk-version.properties`, a classpath resource, so that it survives shading.
- The starter's Docker images are Ubuntu-based, not alpine, because ARM64 is needed. Its `applicationName = "provider"` keeps the install path the same for every project name.
- The CLI replaces `sdkRepository` and the SDK version in the template's `build.gradle.kts` by exact text. Change both sides together.
- Git tags are `vX.Y.Z`; the Maven Central and JitPack version is `X.Y.Z`. JitPack builds `:sdk:publishToMavenLocal` on demand. Maven Central can take from minutes to hours.
- The protos and the generated code: [`docs/java/PROTO_SCHEMA_MANAGEMENT.md`](../docs/java/PROTO_SCHEMA_MANAGEMENT.md). Publishing setup: [`docs/java/GITHUB_SETUP.md`](../docs/java/GITHUB_SETUP.md).

## Git

Never commit or push without the user's request.
