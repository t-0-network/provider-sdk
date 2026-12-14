# Proto Schema Management

The Java SDK generates its protobuf and gRPC code during the Gradle build. The generated code is not committed.

- The `build.buf` Gradle plugin runs the `bufGenerate` task before `compileJava` and before every jar task. This is set in [`java/sdk/build.gradle.kts`](../../java/sdk/build.gradle.kts).
- The code generators (the protobuf Java and the gRPC Java plugins, both remote plugins on buf.build) and the managed options are set in [`java/sdk/buf.gen.yaml`](../../java/sdk/buf.gen.yaml).
- The code is written to `java/sdk/build/bufbuild/generated/gen/java`, which the build adds to the main source set.
- Every generated Java package starts with `network.t0.sdk.proto` (the `java_package_prefix` option), for example `network.t0.sdk.proto.tzero.v1.payment`, and each top-level message, enum and service gets its own Java file (`java_multiple_files`).
- The protos come from the root [`proto/`](../../proto/) directory: `java/sdk/src/main/proto` is a symbolic link to it. They are synced from the backend, so do not edit them here. For the same reason the build turns off the Buf format and lint checks.

How the generated code of every SDK is handled: [CONTRIBUTING.md, "Generated code"](../../CONTRIBUTING.md#generated-code).
