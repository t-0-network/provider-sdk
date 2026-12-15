# Versioning

All SDKs share a unified version managed via git tags `vX.Y.Z`. The same version appears in many places across the monorepo. This document is the **single source of truth for where the version lives** and the rules for keeping all sites in lockstep.

The release flow that bumps these sites and the publish flow that validates them is documented in [`RELEASE_AND_PUBLISH.md`](./RELEASE_AND_PUBLISH.md).

---

## Three categories of version sites

Each ecosystem has up to three places that hold a version. Knowing the category makes it clear who reads it and when it must be bumped.

### A) Package-level version

The version field that the package manager (npm / PyPI / Maven Central / NuGet / Go module proxy) consumes. This is what shows up in dependency listings.

### B) Starter-template SDK pin

The SDK dependency declared in the starter template that gets scaffolded into a new customer project. Determines the version a freshly scaffolded project starts with. Some ecosystems pin exactly, others use floating ranges (so customers always pick up the newest published SDK without a starter regeneration).

### C) Runtime version constant

A constant compiled or bundled into the SDK, so the running server can report which SDK build it is. Independent of package-level version because it must work under packaging modes that lose package metadata (Go binaries with `-trimpath`, jar shading, editable installs, bundlers that tree-shake `package.json`).

---

## Locations per ecosystem

| Ecosystem | (A) Package version | (B) Starter-template pin | (C) Runtime constant |
|---|---|---|---|
| **Go** | `go/go.mod` (module path; tagged via git, not edited at release time) | `go/starter/template/go.mod` — `github.com/t-0-network/provider-sdk/go vX.Y.Z` (exact, rewritten by release) | `go/sdkversion/version.go` — `const Version = "X.Y.Z"` |
| **Node** | `node/sdk/package.json` — `"version"` | `node/starter/template/package.json` — `"@t-0/provider-sdk": "^X.Y.Z"` (caret, rewritten by release) | `node/sdk/src/version.ts` — `export const SDK_VERSION = "X.Y.Z"` |
| **Python** | `python/sdk/pyproject.toml` — `version =` | `python/starter/template/pyproject.toml` — `t0-provider-sdk>=X.Y.Z` (floor, **NOT bumped** by release; raised by hand when the template needs a newer SDK) | `python/sdk/src/t0_provider_sdk/_version.py` — `__version__ = "X.Y.Z"` |
| **Java** | `java/gradle.properties` — `version=X.Y.Z` | `java/starter/template/build.gradle.kts` — `provider-sdk:+` (**NOT bumped** by release; a released `t0-init` replaces `+` with its own version when it scaffolds a project, see [`cli/scaffold.go`](../cli/scaffold.go)) | `java/sdk/src/main/resources/META-INF/sdk-version.properties` — `sdk.version=X.Y.Z` (classpath resource) |
| **C#** | `csharp/sdk/T0.ProviderSdk/T0.ProviderSdk.csproj` — `<Version>` | `csharp/starter/template/my-provider.csproj` — `T0.ProviderSdk" Version="X.Y.Z"` (rewritten by release) | none of its own: `HealthServiceImpl.LoadSdkVersion()` reads the assembly's `AssemblyInformationalVersionAttribute`, which MSBuild fills from the `.csproj` `<Version>` (column A) |

---

## Starter pinning strategies — why they differ

When a new SDK is published, customer projects scaffolded from the starter should pick it up. Different ecosystems handle this differently:

| Strategy | Used by | Behaviour | Implication for customers |
|---|---|---|---|
| **Exact pin, rewritten on release** | Go (`vX.Y.Z`), C# (embedded `Version="X.Y.Z"`) | The template literally references one version. The release workflow rewrites the line. | A customer who scaffolded **before** the bump keeps the old version until they re-scaffold or manually edit `go.mod`. |
| **Caret range, rewritten on release** | Node (`^X.Y.Z`) | Range allows minor/patch updates within the same major; release rewrites the floor. | `package-lock.json` keeps the installed version. `npm update` moves it within the major, with no re-scaffolding. |
| **Floor only, NOT rewritten** | Python (`>=X.Y.Z`) | Lower bound only. A first `uv sync` resolves to the newest published version and writes `uv.lock`. | A new project starts on the latest version and stays on it until the customer upgrades. The template never has to be re-released to bump SDK pins. |
| **Exact pin, set by `t0-init` at scaffold time** | Java (`+` in the template) | The template keeps `+`. A released `t0-init` replaces it with its own version when it scaffolds a project. | A scaffolded project keeps the SDK version of the `t0-init` that created it until the customer edits `build.gradle.kts`. |

Trade-off: exact-pin gives reproducible scaffolds at the cost of stale starters; floor/floating gives auto-upgrade at the cost of non-deterministic generation. We don't try to unify the strategies — we follow the convention of each ecosystem.

### Per-ecosystem upgrade UX

What a customer runs to pick up a new SDK version:

| Ecosystem | Dependency line | Operation to pull new version |
|---|---|---|
| Go | `go/starter/template/go.mod`: `github.com/t-0-network/provider-sdk/go vX.Y.Z` (exact) | `go get -u github.com/t-0-network/provider-sdk/go && go mod tidy` |
| Node | `node/starter/template/package.json`: `"@t-0/provider-sdk": "^X.Y.Z"` (caret) | `npm update @t-0/provider-sdk` (within the same major) |
| Python | `python/starter/template/pyproject.toml`: `"t0-provider-sdk>=X.Y.Z"` (floor) | `uv sync --upgrade-package t0-provider-sdk` |
| Java | `java/starter/template/build.gradle.kts`: `provider-sdk:+`, which a released `t0-init` replaces with its own version (exact) | edit the version in `build.gradle.kts` |
| C# | `csharp/starter/template/my-provider.csproj`: pinned per release | re-scaffold or edit `.csproj` |

---

## Why a separate runtime constant?

The SDK must be able to report its own version at runtime even when:

- The Go binary was built with `-trimpath` (no module path / version metadata available).
- A jar was shaded into a customer's fat jar, losing the `META-INF/MANIFEST.MF` Maven metadata.
- The Python wheel is installed in editable mode (`importlib.metadata.version` is unreliable across `uv` / `pip --user` / system / venv combinations).
- The Node bundle was tree-shaken to remove `package.json` reads.

A small runtime constant (one line of code or a properties file) is the most robust way to bake the version in. Maintaining it is cheap because the release workflow updates the four constant files (Go, Node, Python, Java) in lockstep with the package-level versions. C# needs no constant file: MSBuild compiles the `.csproj` `<Version>` into the assembly.

What reads it: [`HEALTH_SERVICE.md`](./HEALTH_SERVICE.md).

---

## The rule for adding a new version site

Whenever a new place needs to know the SDK version (a new ecosystem, a new consumer of the version, a new starter-template pin), update **all four** of the following:

1. The new file itself (write the version into it).
2. [`release.yaml`](../.github/workflows/release.yaml) — add a `sed` / equivalent in the "Update …" steps so the new file is rewritten at release time.
3. [`release.yaml`](../.github/workflows/release.yaml) — add a check in the "Validate updated files" step so a missed bump fails the release.
4. [`publish.yaml`](../.github/workflows/publish.yaml) — add a check in the relevant publish-* job's "Verify SDK version matches tag" step so a stale value blocks publish.

Skip any of those four and the next release will silently drift.

---

## Quick reference: how to check what version is in flight

```bash
# Package-level
grep '^version' python/sdk/pyproject.toml
grep '^version' java/gradle.properties
node -p "require('./node/sdk/package.json').version"
grep '<Version>' csharp/sdk/T0.ProviderSdk/T0.ProviderSdk.csproj

# Starter-template pins
grep 'provider-sdk' go/starter/template/go.mod
node -p "require('./node/starter/template/package.json').dependencies['@t-0/provider-sdk']"
grep 'T0.ProviderSdk' csharp/starter/template/my-provider.csproj

# Runtime constants
grep 'const Version' go/sdkversion/version.go
grep 'SDK_VERSION' node/sdk/src/version.ts
grep '__version__' python/sdk/src/t0_provider_sdk/_version.py
grep 'sdk.version' java/sdk/src/main/resources/META-INF/sdk-version.properties
```

All of the above should match the current git tag during a release; mismatches are caught by the release validation step or the publish gate.
