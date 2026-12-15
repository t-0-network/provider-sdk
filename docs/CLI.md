# The CLI, for maintainers

`cli/` is the Go program that creates a provider project from the starter templates. Users read [`cli/README.md`](../cli/README.md). This page explains what the code does not show: why the templates look as they do, what other repositories rely on, and how to add a language.

The product is named `t0` in the program's own output. The binary, the release assets and the installers are named `t0-init`.

## Templates

A template is the directory `<lang>/starter/template/`, a project that builds on its own. `go generate ./...` in `cli/` copies the templates into `cli/internal/embed/`, which is generated and never edited by hand.

- The project is named `my-provider`, and `MyProvider` in PascalCase. The CLI replaces both in file names and contents. A text file that must stay as it is needs an extension from `binaryExts` in `cli/scaffold.go`.
- The Git ignore file is named `dot-gitignore`, because Gradle and NuGet packaging strip dotfiles.
- Go files are embedded with a `.tmpl` suffix, or the CLI would compile them. The template keeps its real module path, and the CLI replaces it with the value of `--module`.
- `.env.example` has an active `PROVIDER_PRIVATE_KEY=` line and the line `# your_public_key_here`. The CLI writes the new keys there. A local `.env` is never embedded, so a developer's key cannot reach a release.
- The Java template has the line `val sdkRepository = "jitpack"` and the SDK at version `+`. The CLI rewrites both by exact text. A released CLI pins the SDK to its own version, so a project starts on the SDK that was released with its CLI.

**To change a template,** edit it and run `go generate ./... && go test ./...` in `cli/`. That covers the scaffolding only. [`ci-cli.yaml`](../.github/workflows/ci-cli.yaml) also builds each new project against the SDKs of the same commit.

## Other products

Other t-0 repositories build the same CLI under their own name. [`cli_sync.yaml`](../.github/workflows/cli_sync.yaml) copies the files listed in `.github/workflows/cli-sync-config/<product>.yaml` to each of them as a pull request and overwrites them there. The rest of `cli/` belongs to the repository that it is in: `config.go`, `generate.go`, the installers, the README, the tests of its own templates.

- A synced file holds nothing about a product: no name, language list, SDK coordinates or next steps. All of that is in the product's `config.go`, as a `CLIConfig`. The fields are described in `cli/scaffold.go`.
- `CLIConfig` is a contract. A `config.go` that no longer compiles after a sync is a breaking change. The zero value of a new field keeps the old behavior.
- The flags and the usage text follow the config. A product without Go has no `--module`, one without `JavaRepositories` no `--repository`, one without roles no `--role`.

## Adding a language

1. Create `<lang>/starter/template/` by the rules above, with a `Dockerfile` and one Docker ignore file.
2. Add the language to `cli/generate.go`, to `Languages` in `cli/config.go`, and to `entryFiles` in `cli/starters_test.go`.
3. Add its run command to `defaultRunSteps` in `cli/main.go`. That file is synced, so every product gets it.
4. In `ci-cli.yaml`, add the template to the `paths` lists, a step that creates a project, and a step that builds it.
5. A product that offers the language adds its own template and its own entries. The sync never copies templates.
