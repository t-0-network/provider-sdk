# Node SDK

How the Node SDK is built, and the traps in it. Rules shared by every SDK: [`docs/CROSS_SDK_RULES.md`](../docs/CROSS_SDK_RULES.md). Streaming: [`docs/STREAMING.md`](../docs/STREAMING.md). Usage: [`sdk/README.md`](sdk/README.md).

## How it is built

- **Client:** `createClient` gives connect-es an HTTP client that signs the bytes connect-es built and sends them through connect-node. It speaks the Connect protocol.
- **Server:** `createService` wraps every handler of the Connect router, health included, so the signature is verified over the raw body before connect-es reads the request. `createHandler` is the same for `node:http` and `node:http2`.
- **Without an SDK server:** `createRequestDecoder` and `createRequestVerifier` verify a request that the application received itself, for frameworks that are not built on `node:http`. Such an application also answers the health check itself.
- The package is published as ESM and CommonJS.

## Rules and traps

- **Raw bytes.** Sign and verify the bytes on the wire, never a re-encoded message (S2).
- **Public exports.** A client can import only what `sdk/src/index.ts` exports, so every service, message and enum that a client passes or gets is exported there, directly or in a namespace such as `KycSharing`. The list is kept by hand: when a proto file is added, moved or deleted, also in a sync PR from the backend, update it in the same PR. `sdk/test/package_exports.test.ts` reads the generated files from disk and fails when one of their services, messages or enums is not exported.
- **Enum values.** Never write one as a number, in the SDK, the starter, the tests or the docs: `NaturalPersonNameTypeCode.LEGL`, not `4`.
- When the starter needs a type that the SDK does not export, export it from the SDK in the same PR. Do not copy the value into a local constant.
- **Exact pins.** `@connectrpc/connect` and `@connectrpc/connect-node` are pinned to one exact version and move together, as a signing-path update ([`docs/DEPENDENCY_UPDATES.md`](../docs/DEPENDENCY_UPDATES.md)), because the client relies on `@private` parts of both. `@noble/curves` and `@noble/hashes` are pinned and moved together too.
- **Leaving a server stream early** must cancel the call and read it to its end. connect-es's own `return()` leaves the call open when it comes before the first message or while one is awaited, so the SDK replaces the server-streaming methods of the client. The "leaving a server stream" tests hold this.
- **Publishing** uses npm provenance and trusted publishing (OIDC, no token). Provenance needs a GitHub-hosted runner: npm refuses Blacksmith and other self-hosted ones. The trusted publisher on npmjs.com must name this repository and workflow.
- `sdk/src/common/gen/` is generated and not committed ([CONTRIBUTING.md](../CONTRIBUTING.md#generated-code)).
