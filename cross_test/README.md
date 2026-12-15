# Cross-language tests

What keeps the five SDKs the same: one file of test vectors that every SDK reads, and one Go program, the helper, that every SDK's client and server runs against. The rules they check: [`docs/CROSS_SDK_RULES.md`](../docs/CROSS_SDK_RULES.md).

## Test vectors

`test_vectors.json` is shared, so a change in it is a change that all five SDKs have to agree with. The `*_note` entries in the file describe the sections and how a test uses them. `git grep -l <section>` lists the tests that read one.

What the notes do not say:

- Hex values carry no `0x` prefix, except the `input` of the `*_parsing` sections, which is exactly what a caller passes.
- Signatures are deterministic (S6), so a vector is an equality check and not a sign-then-verify round trip.
- `body_hex` in the signing cases is what the transport put in the body, before anything decodes it. `grpc-framed-body` has the gRPC prefix, because that is what the network signs over gRPC.
- `stream_signing_cases`: `body_hex` is the whole body, `signed_hex` the part that is signed. `covers` says which part: `first_envelope` for a signer below the gRPC framer, `first_payload` for the Java SDK. A client decides by `content_type`.
- `signature_verification` says only whether a signature verifies. Whether a request is accepted also depends on the clock, so each SDK tests that in its own middleware.

To add a signing case, sign it with one SDK and run the other four.

## Go helper

```sh
cd cross_test/go_helper && go build -o go_helper . && go vet ./... && go test ./...
```

The binary is not in the repository. Without it the cross tests skip on your machine, and a skipped suite has not run. In CI they fail. Each command prints its arguments when called without them.

| Command | Used for |
|---|---|
| `probe` | sends every `server_cases` request to a running server and checks the answer |
| `client-probe` | a server that checks every request an SDK's client sends for `client_cases` |
| `serve` | a provider server built with the Go SDK, with a streaming test service and `KycFileService` |
| `call-health`, `call-pay-out` | signed calls to an SDK's server |
| `hash`, `sign`, `verify`, `pubkey` | single steps of the signature scheme |

### What the tests rely on

The tests of all SDKs read the helper's output, so these texts are a contract. Change them together with the tests.

- `client-probe` prints `READY <base_url>` as its first line on stdout, then `PASS <case>` or `FAIL <case>: <reason>` on stderr for each request. A test looks for a `FAIL` line after each call, and again once the probe has stopped, because a call that ends on its own deadline can end before the probe logs its request.
- `serve` starts every reply of the streaming service with the framing that it verified, `envelope:` or `payload:`.
- `serve` logs `<path> verified over the first envelope` (or `payload`) to stderr before the handler reads past the first message, and `<path> rejected: <reason>` for a refused request. The tests wait for this line to prove that a request went out with its first message, and look for its absence when nothing may be sent.

`stream_test.proto` is for reference only. Every SDK builds the two methods by hand, on `google.protobuf.StringValue`.

## What each SDK tests

- Its constants and messages against the file, its server with `probe`, its client with `client-probe`.
- Calls in both directions between its client and server and the helper. The Java ↔ Go calls are the ones that cover the payload without the gRPC prefix (V6).
- Streams in one direction only, from its client to the helper, because those servers receive no streams.
- Four KYC file tests, in this order: 1. upload and download of the same bytes; 2. download of an unknown file; 3. a download stream of the wrong shape; 4. a denied upload.

Go is the exception. Its client and server run against the probes from the helper's own tests, so `go test ./...` in `go/` does not cover them.

## Adding an SDK

1. Read every section of the vectors that applies to the SDK, and run everything in the list above.
2. Use `.github/actions/setup-go-helper` in the SDK's test action, as `.github/actions/test-python/action.yml` does. Add `go/**`, `cross_test/**` and `.github/actions/setup-go-helper/**` to the paths that trigger its CI workflow.
3. Make the tests fail in CI, not skip, when the helper is missing.
4. Set `service` in the health requests, so that the signed body is not empty.
5. For streams, also test a large first message, that message 2 is produced only after the helper logged message 1 as verified, and the refusal of a stale timestamp and of an empty stream.
