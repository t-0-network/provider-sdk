# CLAUDE.md - T-0 Provider SDK Monorepo

## CRITICAL CRYPTOGRAPHIC REQUIREMENT

Sign and verify the raw wire bytes, never a re-encoded protobuf message. Rule S2 in [`docs/CROSS_SDK_RULES.md`](docs/CROSS_SDK_RULES.md). All languages.

## One behavior in every SDK

The five SDKs (Go, Java, Node, Python, C#) are kept as alike as the languages allow. Every default, input check, SDK-raised error code and message, public helper and option exists in every SDK, with the same value, under one name in each language's casing. Each value is one named constant per SDK, and the cross-language tests check it against `cross_test/test_vectors.json`; where it is a behavior, they run it against every server. A change to one SDK is made in all five in the same PR, together with `cross_test/test_vectors.json`. A difference is allowed only as an exception the user approved, stated in [`docs/CROSS_SDK_RULES.md`](docs/CROSS_SDK_RULES.md). Values that come from the underlying stack and that the SDK does not set itself are not differences.

## The same structure in every starter

The five starter templates follow the same steps, not the same bytes:

- The same variables and defaults (sandbox endpoint, `8080`, `5000`). The process environment wins over `.env`. A missing `.env` prints one notice and startup continues.
- A missing key, or a `PORT` that is not a port number, prints `ERROR: <message>` and one help line on stderr and exits 1. Any other startup failure prints `Provider failed to start: <cause>` and exits 1. Neither prints a stack trace.
- The server binds before any startup call, and the listening line comes after the bind. SIGINT and SIGTERM stop the timers, drain the server and exit 0; Java exits with the JVM's 130 or 143 (an approved exception).
- After startup, a failed call to the network prints one line on stderr, the call that failed and the error message, without a stack trace. The provider keeps serving, and the quote timers keep running.

Inside those steps each starter uses its platform's standard parser and library behavior. Do not add code that makes parsing, messages or edge cases identical across languages. Add a check only where the platform default causes a real failure, for example Node `PORT=abc` listening on a Unix socket, or `PORT=0` binding a random port. Write the least code that keeps the steps. The READMEs describe the shared steps and defaults, not per-language parsing. A change to these steps is made in all five starters in the same PR. A difference in parsing or wording between starters is not a defect.

## Docs

- **A doc says what the code cannot show:** the reason for a rule, the contract with the network, an approved difference between SDKs, a procedure with its order and its risks, and what a client needs before opening the code (install, first call, settings, what to do on an error).
- **What the code, the types, a config file or `--help` shows is not written a second time.** No tables of classes, files or dependencies, no error texts, no walk through a function. Link to the file.
- **Each rule has one home,** and every other place links to it: the rules of all SDKs in [`docs/CROSS_SDK_RULES.md`](docs/CROSS_SDK_RULES.md); how one SDK is built, and its traps, in its `<language>/CLAUDE.md`; usage in its README; processes in the other pages of `docs/`.
- **No history,** except what a client needs in order to upgrade.
- **The change that makes a doc wrong also fixes it.** When you change behavior, a name, a file or a command, `git grep` the Markdown files for it, and fix or delete the statement in the same PR. When a doc and the code disagree, the shared rules and vectors decide which of them is wrong.
- **Prefer a test to a sentence.** `scripts/check-docs.py` runs in CI and finds dead links, file paths, rule numbers and vector names. It cannot tell whether a sentence is true.

## Versioning

All SDKs share a unified version managed via git tags (`vX.Y.Z`). The version lives in three categories of files (package-level, starter-template pin, runtime constant) across five ecosystems. **Whenever you add a new version site, also update [`release.yaml`](.github/workflows/release.yaml) (bump + validate) and [`publish.yaml`](.github/workflows/publish.yaml) (per-job tag-vs-version assertion) — otherwise the tag will silently drift.** The files: [`docs/VERSIONING.md`](docs/VERSIONING.md). The release flow: [`docs/RELEASE_AND_PUBLISH.md`](docs/RELEASE_AND_PUBLISH.md).

## Starter Templates

All starter templates are buildable standalone projects using `my-provider` as the literal project name (and `MyProvider` as PascalCase). The unified CLI (`cli/`) replaces these literals with the actual project name during scaffolding. Go's module path is read from `go.mod.tmpl` at scaffold time and replaced with the `--module` value. Each template ships `dot-gitignore` which the scaffolder renames to `.gitignore`.

`cli/` is also the scaffolder of other products: `cli_sync.yaml` copies the files listed in `.github/workflows/cli-sync-config/<product>.yaml` into each product repo as a PR, overwriting them there. `config.go` is deliberately not in that list — it is where a product describes itself (`CLIConfig`), and the flags and the usage text follow it. Keep the synced files free of product specifics and everything product-shaped behind `CLIConfig`; a downstream `config.go` that stops compiling after a sync is a breaking change of that contract.

## Generated code

Only `go/api/` is committed. The Node, Python and C# protobuf code is generated in each checkout by `scripts/buf-generate.sh`.

- After cloning, and in a new worktree, run `scripts/buf-generate.sh` once. It generates the code and turns on the Git hooks in `.githooks/`, which then run it after every checkout, pull and rebase.
- Before building or testing the Node, Python or C# SDK, run `scripts/buf-generate.sh` if you are not sure the code is current; it does nothing when none of its inputs changed (the protos, the Buf configuration, `python/uv.lock` and the script itself).
- Never edit or commit the generated files. After changing a proto, regenerate the committed `go/api/` with `buf generate` from the root.

Prerequisites and details: [CONTRIBUTING.md, "Generated code"](CONTRIBUTING.md#generated-code).

## Build, test and Definition of Done

The commands of every language are in [CONTRIBUTING.md, "Build and test"](CONTRIBUTING.md#build-and-test).

Before a change is done:

1. Rebuild the Go helper and run its tests (`cross_test/go_helper`). The binary is not in the repository.
2. Run the full suite of every SDK you changed, not only the cross tests: other tests read the shared vectors too. A change of shared behavior runs all five.
3. A suite that skips because the helper is missing has not run. Do not report the skip as a pass.

A rule change follows [`docs/CROSS_SDK_RULES.md`](docs/CROSS_SDK_RULES.md). Vectors, the helper and the server-to-server matrix: [`docs/CROSS_LANGUAGE_TESTING.md`](docs/CROSS_LANGUAGE_TESTING.md).

## Signature Protocol

Read [`docs/CROSS_SDK_RULES.md`](docs/CROSS_SDK_RULES.md) before you change signing or verification in one SDK. Streaming: [`docs/STREAMING.md`](docs/STREAMING.md).

**gRPC-Web is out of scope for good.** The network never speaks it and no SDK supports it. Do not add handling, tests, vectors or docs for `application/grpc-web*`, and do not raise it in reviews or plans.

The gRPC dual path (the framed body, then the uncompressed message without its 5-byte prefix) is required, not defensive. See [`docs/java/SIGNATURE_VERIFICATION.md`](docs/java/SIGNATURE_VERIFICATION.md) before touching it.

## Releasing

**NEVER release manually.** Releases are handled exclusively by the `release.yaml` GitHub Actions workflow.

- DO NOT run `gh workflow run release.yaml` without explicit user request
- DO NOT create version tags manually (e.g., `git tag vX.Y.Z`) — the release workflow manages all tags
- DO NOT push tags directly — the workflow creates and pushes `vX.Y.Z`, `go/vX.Y.Z`, etc.
- The publish workflow (`publish.yaml`) is triggered automatically by tag push — never trigger it manually

When the user asks to release, trigger it via `gh workflow run release.yaml -f bump=<type> --ref master`. Use `patch` only when the release has nothing but fixes; a release with new API or breaking changes needs `minor` (see [`docs/RELEASE_AND_PUBLISH.md`](docs/RELEASE_AND_PUBLISH.md)). The user's choice of bump wins.

## Dependency updates

When triaging a Dependabot PR or bumping a library, follow [`docs/DEPENDENCY_UPDATES.md`](docs/DEPENDENCY_UPDATES.md). Every dep lands in a single weekly `ci-batch` PR across all ecosystems (`patterns: ["*"]`: in a multi-ecosystem group Dependabot never opens a PR for a dep outside the patterns). CI is the gate; read the changelogs in the batch. `.github/tools/sumtool`, `cross_test/go_helper` and the Python starter's floors are updated by hand. A crypto / signing-path dep that the batch moves gets the seven-step audit in that PR, or is held back with `@dependabot ignore` and updated on its own: direct tests before the bump, then byte-identical cross-language vectors after it (PR #99 pattern). The list is in the header of `.github/dependabot.yml`.

## Git Workflow

- Run builds/tests locally before suggesting commits
