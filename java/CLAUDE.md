# CLAUDE.md - Project Context & Requirements

## CRITICAL CRYPTOGRAPHIC REQUIREMENT

**Signature verification and signing MUST use raw payload bytes.**

Protobuf encoding is not canonical: re-encoding a deserialized message produces different bytes. Always verify/sign against the original wire bytes, never re-serialized output. The code that does this: `SigningClientInterceptor` in `sdk/src/main/java/network/t0/sdk/network/NetworkClient.java`, and `sdk/src/main/java/network/t0/sdk/provider/SignatureVerificationInterceptor.java`.

```java
// WRONG — re-encoded bytes will differ
Message msg = parseFrom(bytes);
verifySignature(msg.toByteArray(), signature);

// CORRECT — use original wire bytes
byte[] rawBytes = getOriginalRequestBytes();
verifySignature(rawBytes, signature);
```

## Signature Verification — Dual Framing (DO NOT REMOVE)

`SignatureVerificationInterceptor.verifySignature` accepts signatures over **either** unframed protobuf **or** the 5-byte-gRPC-framed body. Both paths are load-bearing in production:

- **Unframed path**: callers that sign above the gRPC framer, such as the Java SDK's own `NetworkClient`.
- **gRPC-framed path** — T-0 Network when configured to call this provider via gRPC protocol. The signer sits below the gRPC framer, so the signed payload covers the 5-byte frame prefix (1 byte compressed flag + 4 bytes big-endian length) followed by the protobuf message bytes.

Removing either path silently breaks one class of caller with `UNAUTHENTICATED` errors. Every SDK's server accepts both framings (rule V6 in [`docs/CROSS_SDK_RULES.md`](../docs/CROSS_SDK_RULES.md)); Java rebuilds the frame from the message, the others strip it from the body.

See [`docs/java/SIGNATURE_VERIFICATION.md`](../docs/java/SIGNATURE_VERIFICATION.md) for the precise signing-payload definitions per transport and conditions under which simplification would be safe.

## Streaming Calls & Deadlines (client side)

`SigningClientInterceptor` signs only the first message of a client/server stream (unframed) and starts the underlying call with it (or with a half-close, signed over empty bytes), holding one lock until that message is sent. Before then it counts `request(n)`, reports `isReady()`, and gives the listener one `onReady`; a `cancel()` sends nothing and closes the listener with `CANCELLED`. A deadline or `Context` that ends before the first message fails the call only when that message comes. Bidi and calls with a non-identity compressor are refused with `UNIMPLEMENTED`. `DefaultDeadlineInterceptor`: the method's `tzero.v1.common.timeout` option, read from its generated descriptor, else unary 30 s and streams 5 min; a deadline the caller set on the call or its `Context` replaces both. Read [`docs/STREAMING.md`](../docs/STREAMING.md) before touching either.

---

## Cross-Language Testing

The tests that call the Go helper at `cross_test/go_helper/` are `integration/CrossServerTests`, `integration/ProbeTest`, `integration/ClientProbeTest` and `kycsharing/CrossServerTests` in `sdk/src/test/java/network/t0/sdk/`. `crypto/CrossVectorTest` checks the shared vectors.

```bash
cd cross_test/go_helper && go build -o go_helper .                              # Build Go helper
cd java && ./gradlew :sdk:test --tests "*.CrossServerTests" --tests "*.ProbeTest" --tests "*.ClientProbeTest" --tests "*.CrossVectorTest" # Run cross-tests
```

In CI, tests **fail** (not skip) if the Go helper binary is missing.

## Build Commands

```bash
./gradlew build              # Build everything
./gradlew test               # Run tests
./gradlew build -x test      # Build without tests
./gradlew :sdk:build         # Build SDK only
```

## Project Structure

```
java/
├── sdk/                  # Core SDK library (published to Maven Central + JitPack)
│   ├── src/main/java/    # Crypto, gRPC interceptors, client/server
│   ├── src/main/proto/   # Protobuf definitions (generated code not committed)
│   ├── src/test/         # Tests
│   └── src/jmh/          # JMH benchmarks
└── starter/template/     # Template project (scaffolded by the unified CLI)
```

CI, Release and Publish workflows live in the repository root's `.github/workflows/`.

## Publishing & Artifacts

| Artifact | JitPack | Maven Central |
|----------|---------|---------------|
| **SDK** | `com.github.t-0-network:provider-sdk:<version>` | `network.t-0:provider-sdk-java:<version>` |

- **JitPack is the default** — fast, builds on demand from GitHub
- Maven Central publication can be slow (10-30 min, sometimes hours)
- Git tags are `vX.Y.Z` (one version for all SDKs); the Maven Central and JitPack version is the bare `X.Y.Z`
- JitPack builds only `:sdk:publishToMavenLocal` (see the root `jitpack.yml`)

### Release Process

1. Trigger "Release" workflow (manual dispatch, select patch/minor/major)
2. Workflow bumps version, commits, tags, creates GitHub Release
3. Tag push triggers "Publish" workflow → Maven Central
4. JitPack verify job checks artifact availability

## Versioning

Runtime version: `META-INF/sdk-version.properties` (classpath resource, so it survives jar shading). Full details: [`docs/VERSIONING.md`](../docs/VERSIONING.md).

## Key Technical Details

- **Java 17+** for SDK users: the SDK compiles with `--release 17`. Building `java/` needs JDK 21, because the starter template compiles for 21. CI's JDK matrix: [`.github/workflows/ci-java.yaml`](../.github/workflows/ci-java.yaml)
- **Protobuf**: Generated code lives in `sdk/build/bufbuild/generated/gen/java` (the `bufGenerate` task, configured in `sdk/buf.gen.yaml`; not committed)
- **Dockerfile**: Uses Ubuntu-based Eclipse Temurin images, not alpine, because ARM64 support is needed. The image tags: `starter/template/Dockerfile`
- **Gradle application plugin**: `applicationName = "provider"` ensures `build/install/provider/` path is stable regardless of `rootProject.name`
- **Template build.gradle.kts**: `sdkRepository` variable controls JitPack vs Maven Central; CLI does exact string replacement

## Git Workflow

- **NEVER commit or push without explicit user request**
- Run builds/tests locally before suggesting commits
- Do not commit debug changes

## Documentation

Docs live in the top-level [`docs/java/`](../docs/java/) directory:
- [`SIGNATURE_VERIFICATION.md`](../docs/java/SIGNATURE_VERIFICATION.md) — dual-path verification rationale (CRITICAL — read before touching `SignatureVerificationInterceptor`)
- [`GITHUB_SETUP.md`](../docs/java/GITHUB_SETUP.md) — CI/CD, secrets, publishing setup
- [`PROTO_SCHEMA_MANAGEMENT.md`](../docs/java/PROTO_SCHEMA_MANAGEMENT.md) — protobuf code generation

The streaming rules shared by every SDK: [`docs/STREAMING.md`](../docs/STREAMING.md).
