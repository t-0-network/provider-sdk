# Contributing

This repository holds the T-0 Network provider SDKs for Go, TypeScript, Python, Java and C#, a starter template for each, and the `t0-init` CLI that scaffolds a project from those templates. This guide covers how to build, test and change them. How to use the SDKs is in the [README](README.md) and each SDK's README. How they work is in [`docs/`](docs/).

## Prerequisites

- [buf](https://buf.build/docs/installation/), for protobuf code generation
- [Go](https://go.dev/dl/), at least the version in the `go` line of `go/go.mod`
- [Node.js](https://nodejs.org/) with npm, a version that `engines` in `node/sdk/package.json` allows
- [Python](https://www.python.org/downloads/) with [uv](https://docs.astral.sh/uv/), a version that `requires-python` in `python/sdk/pyproject.toml` allows
- A [Java](https://adoptium.net/) JDK of at least the version that `java/starter/template/build.gradle.kts` compiles for, because `./gradlew build` in `java/` also builds the starter template (the Gradle wrapper is included)
- The [.NET](https://dotnet.microsoft.com/download) SDK for the `<TargetFramework>` in `csharp/sdk/T0.ProviderSdk/T0.ProviderSdk.csproj`

## After cloning

Run this once from the repository root:

```sh
scripts/buf-generate.sh
```

It generates the Node, Python and C# protobuf code, which is not committed, and turns on the Git hooks that keep it current after every checkout, pull and rebase. See [Generated code](#generated-code).

## Repository layout

```
proto/          Shared protobuf definitions (source of truth)
cli/            Unified starter CLI (t0-init), embeds every starter template
go/             Go SDK + starter template
node/sdk/       TypeScript SDK (@t-0/provider-sdk)
node/starter/   TypeScript starter template
python/sdk/     Python SDK (t0-provider-sdk)
python/starter/ Python starter template
java/sdk/       Java SDK (network.t-0:provider-sdk-java)
java/starter/   Java starter template
csharp/         C# SDK + starter template
cross_test/     Cross-language test vectors + shared Go helper
scripts/        buf-generate.sh: generates the Node, Python and C# protobuf code
.githooks/      Runs scripts/buf-generate.sh after checkout, pull and rebase
.github/        CI, release and publish workflows, composite actions, tools/sumtool
docs/           Design and process documentation
```

## Build and test

These are the checks CI runs. Run them for every area you change, after generating the code (see [Generated code](#generated-code)):

```sh
cd go && go vet ./... && go test -race ./...
cd node/sdk && npm ci && npm run build && npm test
cd python && uv sync --all-packages && uv run ruff check . && uv run ruff format --check . && uv run pytest
cd java && ./gradlew build
cd csharp && dotnet test
cd cli && go generate ./... && go test ./...
python3 scripts/check-docs.py   # dead references in the docs
```

The Node, Python, Java and C# suites include cross-language tests against a shared Go helper, so build the helper first (see below).

To try the CLI against your checkout, run `go generate` first, then build the CLI and scaffold a project. `go generate` copies the starter templates from your tree into the CLI.

```sh
cd cli && go generate ./... && go build -o /tmp/t0-init .
/tmp/t0-init init --lang=java --dir=/tmp/my-test-project my-test-project
```

The CLI's flags are documented in [cli/README.md](cli/README.md). [docs/CLI.md](docs/CLI.md) covers how it embeds the templates and what it syncs to other repositories.

## Cross-language tests

All SDKs check their crypto against the vectors in `cross_test/test_vectors.json`. They also call a Go helper, and the helper calls them back, to check that signed requests verify in both directions. Build the helper and run its own tests:

```sh
cd cross_test/go_helper && go build -o go_helper . && go vet ./... && go test ./...
```

The suites above run the cross tests too. In CI they fail rather than skip when the helper is missing. [docs/CROSS_LANGUAGE_TESTING.md](docs/CROSS_LANGUAGE_TESTING.md) covers the vectors, the helper's commands and the steps for adding an SDK.

## Definition of done

Before you open a pull request, check that:

- The checks above pass for every area you changed. The helper is rebuilt, and the cross tests pass in all five SDKs.
- A change to behaviour that the SDKs share is made in all five SDKs. Update the shared test rows or vectors too: `cross_test/test_vectors.json`, and the tables every SDK tests, such as the base URL rows.
- The READMEs and docs that describe the changed behaviour are updated.
- Generated code was regenerated, not edited by hand.

## Rules that are easy to break

- **Sign and verify raw wire bytes.** Protobuf encoding is not canonical, so re-encoding a parsed message gives different bytes. Never sign or verify re-serialized output, in any language.
- **Every provider server accepts both gRPC framings.** A gRPC request verifies whether its signature covers the framed body or the message without its 5-byte prefix, because a signer below the gRPC framer, such as the network, covers the prefix and one above it, such as the Java SDK's client, does not (rule V6 in [docs/CROSS_SDK_RULES.md](docs/CROSS_SDK_RULES.md)). How Java does it: [docs/java/SIGNATURE_VERIFICATION.md](docs/java/SIGNATURE_VERIFICATION.md).
- **In a stream, only the first message is signed, and it is sent at once.** Never buffer a stream to sign it. Every SDK follows [docs/STREAMING.md](docs/STREAMING.md).
- **Every place that holds the version is listed in the release workflows.** If you add one, add it to `release.yaml` and `publish.yaml` too. See [docs/VERSIONING.md](docs/VERSIONING.md).
- **Dependencies follow [docs/DEPENDENCY_UPDATES.md](docs/DEPENDENCY_UPDATES.md).** Dependabot puts every update into one weekly pull request. A dependency on the signing path gets an audit, in that pull request or in one of its own.
- **`cli/` is copied into other product repositories.** Keep product-specific values in `config.go`. See [docs/CLI.md](docs/CLI.md).

## Generated code

`proto/` is the source of truth. The backend's proto sync updates it, and `generate-clients.yaml` then regenerates `go/api/` and commits it. Only `go/api/` is committed, because a tagged Go module is the repository's source. The Node, Python and C# code is generated in every checkout and ignored by Git:

- `node/sdk/src/common/gen/`
- `python/sdk/src/t0_provider_sdk/api/`, apart from the handwritten `buf/__init__.py` and `buf/validate/__init__.py`
- `csharp/sdk/T0.ProviderSdk/Api/`

`scripts/buf-generate.sh` generates them from the root `buf.gen.yaml`; it leaves `go/api/` alone. It needs `buf`, `uv` (the Python connect plugin runs through it) and access to buf.build. After cloning, run it once:

```sh
scripts/buf-generate.sh
```

The first run also turns on the repository's Git hooks in `.githooks/` (`git config core.hooksPath .githooks`); Git does not let a repository turn its hooks on by itself. The hooks run the script after every checkout, pull and rebase, and then the hooks Git ran before, from `.git/hooks/` and a global `core.hooksPath`. The script generates only when the protos, the Buf configuration or `python/uv.lock` changed since its last run, and then it replaces the previous output, so a removed proto leaves no generated file behind. A failed run leaves the previous output in place. `scripts/buf-generate.sh --force` generates anyway. CI runs the same script before it builds an SDK (`.github/actions/buf-generate`).

When you change a proto yourself, also regenerate `go/api/` and commit it: run `buf generate` from the repository root, which writes every language's output.

Without a login, buf.build allows 10 generations an hour from one IP address. `buf registry login` raises the limit.

The published npm, PyPI and NuGet packages contain the generated code, so installing them needs neither Buf nor protoc. Java generates its code during its Gradle build. For language-specific details, see [python/CLAUDE.md](python/CLAUDE.md#dependencies-and-generated-code) and [docs/java/PROTO_SCHEMA_MANAGEMENT.md](docs/java/PROTO_SCHEMA_MANAGEMENT.md).

## Pull requests

- Branch from `master`, and keep each pull request to one topic.
- Write the title as a [Conventional Commit](https://www.conventionalcommits.org/), for example `feat(cli): …`, `fix: …`, `docs: …` or `chore(deps): …`. Pull requests are squash-merged, so the title becomes the commit message on `master`.
- In the description, describe each change in behaviour relative to `master`, and list the breaking changes separately. They decide the version bump of the next release.
- A pull request needs passing CI and one approving review.

## Releases

Maintainers release only from GitHub Actions. They run the Release workflow (`release.yaml`) with a `patch`, `minor` or `major` bump. It updates every version, tags `vX.Y.Z`, and the tag starts `publish.yaml`. Never create or push tags, and never run `publish.yaml` by hand. [docs/RELEASE_AND_PUBLISH.md](docs/RELEASE_AND_PUBLISH.md) covers how to choose the bump, what each publish job does, and the secrets the workflows use.

## Further reading

- [docs/STREAMING.md](docs/STREAMING.md): the streaming rules every SDK follows
- [docs/CROSS_LANGUAGE_TESTING.md](docs/CROSS_LANGUAGE_TESTING.md): test vectors and the Go helper
- [docs/HEALTH_SERVICE.md](docs/HEALTH_SERVICE.md): the health service
- [docs/KYB_API.md](docs/KYB_API.md): the KYB API that serves the `kyc_sharing` services, its base URL, key and signing
- [docs/CLI.md](docs/CLI.md): the CLI, its templates and the product-repository sync
- [docs/VERSIONING.md](docs/VERSIONING.md) and [docs/RELEASE_AND_PUBLISH.md](docs/RELEASE_AND_PUBLISH.md): versions, releases and publishing
- [docs/DEPENDENCY_UPDATES.md](docs/DEPENDENCY_UPDATES.md): handling Dependabot pull requests, and the audit for signing-path libraries
- [docs/CROSS_SDK_RULES.md](docs/CROSS_SDK_RULES.md): the rules that every SDK follows
- How each SDK is built, and its traps: [Go](go/CLAUDE.md), [TypeScript](node/CLAUDE.md), [Python](python/CLAUDE.md), [Java](java/CLAUDE.md), [C#](csharp/CLAUDE.md)
- How to use each SDK: [Go](go/README.md), [TypeScript](node/sdk/README.md), [Python](python/README.md), [Java](java/README.md), [C#](csharp/README.md)
- [docs/java/](docs/java/): signature verification in Java, proto schemas, GitHub and Maven Central setup
