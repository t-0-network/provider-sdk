# CLAUDE.md - Node SDK

## CRITICAL CRYPTOGRAPHIC REQUIREMENT

**Signature verification and signing MUST use raw payload bytes.**

Protobuf encoding is not canonical — re-encoding a deserialized message produces different bytes. Always verify/sign against the original wire bytes, never re-serialized output.

## Build Commands

```bash
cd sdk && npm ci && npm run build      # Build SDK
cd sdk && npm test                     # Run SDK tests
```

`sdk/src/common/gen/` is generated, not committed. Run `scripts/buf-generate.sh` from the repository root (or `npm run buf:generate` in `sdk/`) before building; the Git hooks run it after every pull ([CONTRIBUTING.md, "Generated code"](../CONTRIBUTING.md#generated-code)).

## Project Structure

```
node/
├── sdk/                  # @t-0/provider-sdk (published to npm)
│   ├── src/              # TypeScript source (src/common/gen/ is generated, not committed)
│   ├── lib/              # Build output (ESM + CJS dual publish)
│   └── test/             # Tests
└── starter/template/     # Starter template (scaffolded by the unified CLI)
```

## Public exports and enum values

A client can import only what `sdk/src/index.ts` exports: `package.json` opens `.` and `./crypto`, not the generated files. So everything that a client passes to the SDK or gets from it is exported there, directly or in a namespace such as `KycSharing`: services, messages and enums, including the `ivms101` ones.

- `sdk/src/index.ts` lists the generated files by hand. When a proto file is added, moved or deleted, also in a sync PR from the backend, update the list in the same PR. `sdk/test/package_exports.test.ts` fails when a type that the exported services and messages use is not exported.
- Never write an enum value as a number, in the SDK, the starter, the tests or the docs: `NaturalPersonNameTypeCode.LEGL`, not `4`.
- When the starter needs a type that the SDK does not export, export it from the SDK in the same PR. Do not copy the value into a local constant and do not explain the gap in a comment.

## Publishing

- The SDK is published to npm with `--provenance --access public`
- **npm provenance requires GitHub-hosted runners** (`ubuntu-latest`). Blacksmith/self-hosted runners are rejected by npm with "Unsupported GitHub Actions runner environment: self-hosted"
- Trusted publishing uses OIDC (`id-token: write` permission) — no npm tokens needed
- Trusted publisher config on npmjs.com must point to repo `t-0-network/provider-sdk` and the correct workflow/environment

## Dependencies on the signing path

`@connectrpc/connect` and `@connectrpc/connect-node` are pinned to one exact version (no `^`) and bumped together as a signing-path update ([`docs/DEPENDENCY_UPDATES.md`](../docs/DEPENDENCY_UPDATES.md)): the client signs the bytes connect-es builds, relies on connect-es's `@private` `CommonTransportOptions`, and sends through connect-node's `@private` `createNodeHttpClient`. It also replaces the server-streaming methods on the client that connect-es `createClient` returns, so that leaving a `for await` early cancels the call and reads it to its end (test "leaving a server stream early cancels the call"). connect-es before 2.3 had no `return()` on that iterable; the wrapper keeps the behavior independent of the connect-es version.

`@noble/curves` and `@noble/hashes` compute the digest and the signature. They are pinned to one exact version too, and are bumped together.

The streaming rules shared by every SDK: [`docs/STREAMING.md`](../docs/STREAMING.md).

## Versioning

Runtime version constant: `src/version.ts` (`SDK_VERSION`). Full details: [`docs/VERSIONING.md`](../docs/VERSIONING.md).

## Cross-Language Testing

Server-to-server cross-tests in `sdk/test/cross_server.test.ts` exercise bidirectional health check round-trips between Node and Go using the shared helper at `cross_test/go_helper/`. `sdk/test/cross_stream.test.ts` makes signed client- and server-streaming calls to the helper's `test.v1.StreamTest`, which verifies the signature over the first request envelope. Build it first:

```bash
cd ../cross_test/go_helper && go build -o go_helper . && cd ../../node/sdk
npm test   # cross-tests included in the suite
```

CI builds the Go helper automatically. Tests fail (not skip) in CI if the helper is missing.

## Dual ESM/CJS Build

The SDK publishes both ESM and CJS:
- `lib/esm/` — ES modules (via `tsconfig.esm.json`)
- `lib/cjs/` — CommonJS (via `tsconfig.cjs.json`, with generated `package.json` containing `{"type":"commonjs"}`)
- Package exports map routes `import` → ESM, `require` → CJS
