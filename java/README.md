# T-0 Provider SDK -- Java

Java SDK for building T-0 Network payment provider integrations. The SDK provides a gRPC-based framework with automatic secp256k1 cryptographic signing and verification for secure cross-border payment network communication.

## Prerequisites

- **Java** 17 or later for the SDK. The starter project needs Java 21 or later.

## Quick Start

Scaffold a new provider project with one command:

```bash
curl -fsSL https://github.com/t-0-network/provider-sdk/releases/latest/download/start.sh | sh -s -- --lang=java my-provider
```

The scaffold resolves the SDK from JitPack. All flags and the install-only form: [cli/README.md](../cli/README.md). What `init` creates: [starter template README](starter/template/README.md).

## Installation

To use the SDK directly, add the dependency to your `build.gradle.kts`:

The SDK is published only on JitPack:

```kotlin
repositories {
    mavenCentral()
    maven { url = uri("https://jitpack.io") }
}

dependencies {
    implementation("com.github.t-0-network:provider-sdk:<version>")
}
```

How to use the library: [SDK README](sdk/README.md). Common problems: [in the SDK](sdk/README.md#errors-and-troubleshooting) and [in the starter project](starter/template/README.md#troubleshooting).
