# t0-init

`t0-init` creates a standalone T-0 Network provider project in Go, Node, Python, Java or C# from the starter templates in this repository, with a fresh secp256k1 keypair already written to `.env`.

## Install

Linux and macOS -- the installer picks the release asset for your OS and architecture and puts it in `/usr/local/bin` when that is writable, otherwise in `~/.local/bin`:

```bash
curl -fsSL https://github.com/t-0-network/provider-sdk/releases/latest/download/start.sh | sh
```

Windows (PowerShell) -- installs to `%LOCALAPPDATA%\t0-init\t0-init.exe` and adds that directory to your user `PATH`:

```powershell
iwr -useb https://github.com/t-0-network/provider-sdk/releases/latest/download/start.ps1 | iex
```

Or scaffold directly without installing -- downloads, runs, cleans up:

```bash
curl -fsSL https://github.com/t-0-network/provider-sdk/releases/latest/download/start.sh | sh -s -- --lang=go my-provider
```

Both installers take the latest release. For another one, download the file for your platform from that release and make it executable:

```bash
curl -fsSL -o t0-init https://github.com/t-0-network/provider-sdk/releases/download/v<X.Y.Z>/t0-init-<os>-<arch>
chmod +x t0-init
```

`<os>` is `linux`, `darwin` or `windows`, and `<arch>` is `amd64` or `arm64`. The Windows files end in `.exe`.

## Create a project

```bash
t0-init init --lang=<language> <project-name>
```

The project name is trimmed and lowercased, spaces become `-`, and characters outside `[a-z0-9_-]` are dropped. The result must start with a letter and end with a letter or digit. Flags go before or after the name.

| `--lang` | Language-specific flag | Run command printed by `init` |
|---|---|---|
| `go` | `--module <path>` -- Go module path, default: the project name | `go run ./cmd` |
| `node` | -- | `npm install && npm run dev` |
| `python` | -- | `uv sync && uv run python -m provider.main` |
| `java` | `--repository jitpack\|maven-central` -- where the SDK is resolved from, default `jitpack` | `./gradlew run` |
| `csharp` | -- | `dotnet run` |

Optional for every language:

| Flag | Effect |
|---|---|
| `--dir <path>` | Target directory, default `./<project-name>`. An existing directory is accepted when it is empty. |
| `--no-color` | Plain output without ANSI colors. |

## What you get

- The template for the language with every `my-provider` and `MyProvider` literal replaced by your project name and its PascalCase form, in file names as well as file contents.
- `.gitignore`, from the template's `dot-gitignore`, and `.dockerignore`, from `dot-dockerignore` when the template ships that name.
- `.env` with mode `0600`: `.env.example` with `PROVIDER_PRIVATE_KEY=` set to a freshly generated key and the matching public key recorded in the comment block below it.
- The public key printed on the terminal -- share it with the T-0 team to register your provider.
- Next steps printed on the terminal: `cd` into the project, then the run command from the table above.

## Generate a keypair

`init` writes the project's keypair itself. For a key outside a scaffold -- a rotation, or a project that was not scaffolded -- `keygen` prints a fresh pair and exits:

```bash
t0-init keygen
```

It prints `Private key: 0x...` and `Public key:  0x04...`. Put the private key in `PROVIDER_PRIVATE_KEY` in `.env`, replace the public key `init` recorded in the comment below it so the two stay matched, and share the new public key with the T-0 team.

## Maintainer notes

The templates, the sync to other product repositories and adding a language: [`docs/CLI.md`](../docs/CLI.md).
