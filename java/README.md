# T-0 Provider SDK -- Java

Java SDK for building T-0 Network payment provider integrations. The SDK provides a gRPC-based framework with automatic secp256k1 cryptographic signing and verification for secure cross-border payment network communication.

## Prerequisites

- **Java** 17 or later for the SDK. The starter project needs Java 21 or later.

## Quick Start

Scaffold a new provider project with one command:

```bash
curl -fsSL https://github.com/t-0-network/provider-sdk/releases/latest/download/start.sh | sh -s -- --lang=java my-provider
```

`--repository maven-central` selects Maven Central; JitPack is the default. All flags and the install-only form: [cli/README.md](../cli/README.md). What `init` creates: [starter template README](starter/template/README.md).

## Installation

To use the SDK directly, add the dependency to your `build.gradle.kts`:

**JitPack** (recommended):

```kotlin
repositories {
    mavenCentral()
    maven { url = uri("https://jitpack.io") }
}

dependencies {
    implementation("com.github.t-0-network:provider-sdk:<version>")
}
```

**Maven Central:**

```kotlin
dependencies {
    implementation("network.t-0:provider-sdk-java:<version>")
}
```

## Available Commands

The commands to run, test and deploy the starter project: [starter template README](starter/template/README.md).

To generate a new keypair, run `t0-init keygen` and set `PROVIDER_PRIVATE_KEY` to the private key it prints (see [`cli/README.md`](../cli/README.md)).

## Troubleshooting

Common problems and their fixes: the [SDK README](sdk/README.md#troubleshooting) and the [starter template README](starter/template/README.md#troubleshooting).
