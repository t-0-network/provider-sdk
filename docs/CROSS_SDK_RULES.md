# Cross-SDK rules

The rules that the five SDKs (Go, Node, Python, Java, C#) share. Written for maintainers and coding agents. Clients read the README of their SDK.

- **Rule** is what every SDK does. **Why** is given where the rule looks removable without it. **Check** is what fails when an SDK drifts. **Exception** is a difference that the owner approved.
- Names such as `messages.digest_length`, `constants.timestamp_window_ms` and `server_cases` are entries of [`cross_test/test_vectors.json`](../cross_test/test_vectors.json). The exact texts and values are there and are not repeated here.
- "Per-SDK tests" means that each SDK tests the rule on its own, so nothing catches drift between SDKs.

**To change a rule:** change it here, in the vectors or tests that check it, and in all five SDKs, in one pull request. A new exception needs the owner's approval and is added to its rule or to [Approved exceptions](#approved-exceptions).

## General

### G1. One set of values and messages
- Rule: every SDK defines each entry of `constants` and `messages` as one named constant, with the same value, byte for byte. `messages_scope` lists the SDKs of a message that not all five can raise.
- Check: the constants test of each SDK. It fails on a missing, extra or different entry.
- Exception: a text that the RPC library or the language runtime writes may differ. Its error code may not.

## Signing

### S1. Digest and headers
- Rule: `digest = Keccak256(body_bytes ‖ uint64le(timestamp_ms))`, sent with the headers `X-Public-Key`, `X-Signature` and `X-Signature-Timestamp`.
- Why: it is legacy Keccak-256. NIST SHA3-256 pads differently and gives another digest.
- Check: `keccak256`, `request_signing`, `request_signing_cases`.

### S2. Raw bytes
- Rule: sign and verify the bytes on the wire, never a re-encoded message.
- Why: protobuf encoding is not canonical, so the same message can encode to other bytes.
- Check: `request_signing_cases`.

### S3. What a signature covers
- Rule: a unary call signs its whole body. A client- or server-streaming call signs its first request envelope as sent (`flags ‖ uint32be(length) ‖ payload`); later messages are unsigned. Details: [`STREAMING.md`](STREAMING.md).
- Check: `stream_signing_cases`; streaming cross tests (`go_helper serve`).
- Exception: Java signs the message without its 5-byte prefix, because its signer sits above the gRPC framer.

### S4. Streams are sent at once
- Rule: a stream is sent as soon as its first message is signed, and the client never buffers it. A bidirectional stream is refused before anything is sent (`messages.bidi_not_supported`).
- Why: the network checks the timestamp when the headers arrive. It does not accept bidirectional streams.
- Check: streaming cross tests; per-SDK tests for bidirectional streams.

### S5. Private key format
- Rule: an optional `0x` or `0X`, then exactly 64 hex digits, with a value in [1, n-1].
- Check: `private_key_parsing`.

### S6. The SDK's own signer
- Rule: it signs a 32-byte digest and returns 65 bytes r ‖ s ‖ v (v is 0 or 1, s is low) and the 65-byte uncompressed public key. A digest of another length is refused. The signature is deterministic: RFC 6979 with HMAC-SHA256 over the key and the digest reduced mod n. Every SDK has a public helper that gives the public key of a private key.
- Check: `signer_cases`.

### S7. A custom signer
- Rule: it is a function from a 32-byte digest to a signature and a 65-byte uncompressed public key. The signer-from-hex factory returns one, and the client takes it in the same argument.
- Rule: the client checks the output before it sends anything: first the signature (64 or 65 bytes; nothing returned fails here), then the key. The last byte of a 65-byte signature is not checked. The signature is sent exactly as returned.
- Rule: a failed check, or a signer that fails, ends the call with Internal `messages.signing_failed`. A missing signer is `messages.signer_null`. Where the key and the signer are separate arguments (Go, Python), giving both is `messages.key_and_signer`.
- Check: `client_cases` (`factory-signer`, `custom-signer*`).

## Calling the network (clients)

`client_cases` run against every client through `go_helper client-probe`.

### C1. Deadlines
- Rule: the deadline of a call is, in this order: the one the caller sets on the call; the method's `tzero.v1.common.timeout` option, read from the generated descriptors; the client's timeout for unary calls or for streams. It is sent to the server.
- Why: the network answers within a method's option, so the client's own timeout never replaces it, shorter or longer.
- Rule: a configured timeout is greater than zero and at most `constants.max_timeout_ms`. A per-call timeout of zero or less fails the call with DeadlineExceeded, and nothing is sent.
- Check: `constants`; `client_cases` (`*-timeout*`).

### C2. Base URL
- Rule: the client has no default. A missing or empty value is `messages.base_url_not_set`.
- Rule: a value without `://` is read as `https://` + value, then parsed by the language's standard URL parser. Also required: scheme http or https, a host, a port (if any) in 1..65535, no user info, no query, no fragment, no whitespace or control character anywhere. Anything else is `messages.base_url_not_valid`. A path prefixes every call.
- Check: `base_url_parsing`; per-SDK tests for a missing value.

### C3. No redirects
- Rule: redirects are not followed.
- Why: a redirect would send the signed request to another server.
- Check: `client_cases` (`redirect-not-followed`).

## Receiving calls from the network (provider servers)

A provider server receives unary calls only; Go is the exception (V9). `server_cases` run against every server through `go_helper probe`, over Connect and over gRPC where the server speaks both.

### V1. The configured network public key
- Rule: it is checked when the server is set up. Surrounding whitespace is trimmed. A missing or blank key is `messages.network_public_key_not_set`, a malformed one `messages.network_public_key_invalid`.
- Check: `public_key_parsing`; per-SDK tests of the setup error.

### V2. Public key format
- Rule: an optional `0x` or `0X`, strict hex, and a point on secp256k1, compressed (33 bytes) or uncompressed (65 bytes). The hybrid forms (`06`, `07`) and the point at infinity are refused. Keys are compared as points, so either form of the network key is accepted. The configured key, `X-Public-Key` and the public verification helper use the same parser.
- Check: `public_key_parsing`; `signature_verification`; `server_cases`.

### V3. Timestamp format
- Rule: ASCII digits only, in the range of a signed 64-bit integer.
- Check: `timestamp_parsing`; `server_cases`.

### V4. Timestamp window
- Rule: the timestamp is within `constants.timestamp_window_ms` of the server's clock, before or after. No SDK has an option that changes it.
- Check: `constants`; `server_cases`.

### V5. Signature format
- Rule: 64 or 65 bytes, r ‖ s and an optional recovery byte that is ignored. r and s are in [1, n-1], and a high s verifies too. A signature of another length fails like one that does not verify.
- Check: `signature_verification`; `server_cases`.

### V6. Two gRPC framings
- Rule: the signature is verified over the whole body. If that fails and the request is `application/grpc*`, in any letter case, with exactly one uncompressed frame, it is verified again over the message without its 5-byte prefix.
- Why: both forms have real callers. A signer below the gRPC framer, such as the network, covers the prefix; one above it, such as the Java SDK's client, does not. See [`java/SIGNATURE_VERIFICATION.md`](java/SIGNATURE_VERIFICATION.md).
- Check: `server_cases` (`valid-grpc-signed-without-prefix`); Java ↔ Go cross tests.
- Exception: Java gets the message without the prefix and rebuilds the frame. The result is the same.

### V7. Body limit
- Rule: `constants.default_max_body_size` unless configured, over the whole HTTP body, the gRPC prefix included. A declared `Content-Length` over the limit is refused before anything is read, any other body as soon as the bytes read pass the limit. A configured limit of zero or less (Node: also `NaN`) keeps the default.
- Check: `max_body_size_cases`; `server_cases`.
- Exception: in Java, grpc-java refuses the message, with its own text (`library_message`).

### V8. No way around verification
- Rule: no option turns verification off or replaces the network-key check; Go's deprecated `WithVerifySignatureFn` has no effect. A rejected request is answered before the RPC library reads or decodes it, and no handler runs. A call that bypassed the check is refused with Internal `messages.no_signature_result`.
- Check: `server_cases` (`order-*-before-decode`); per-SDK tests.
- Exception: Python's module-level middlewares take a verify function. One that the caller wrote decides the signature itself. `new_asgi_app` and `new_wsgi_app` always use the network key.

### V9. Streaming requests (Go only)
- Rule: a request of type `application/connect+*`, `application/grpc` or `application/grpc+*` is verified over its first envelope, and over gRPC also over the uncompressed first payload alone. Only that envelope is read before the verdict, and its length is checked against the limit first. The rest goes to the handler as it arrives. Each message has the limit, the stream as a whole has none.
- Why Go only: a Go server built with `provider.Handler` may serve streams, and the Go helper's streaming service runs on it. On the other servers the network makes unary calls only.
- Check: `go/provider` tests; streaming cross tests (`go_helper serve`).

### V10. Order of checks
- Rule: 1. the HTTP method is POST; 2. `X-Public-Key` is present; 3. `X-Signature` is present and hex; 4. `X-Signature-Timestamp` is present and well-formed; 5. the window; 6. `X-Public-Key` is the network key; 7. the signature length; 8. the body size; 9. the signature.
- Why: a request with several faults gets the same answer everywhere. A call's message must be in its signed body, so a GET is refused.
- Check: `server_cases` (`order-*`).

### V11. Health service
- Rule: every server that an SDK builds answers `grpc.health.v1.Health/Check`. An unknown service is NotFound. Every reply, NotFound included, carries `T0-Sdk-Ecosystem` and `T0-Sdk-Version`. Reasons: [`HEALTH_SERVICE.md`](HEALTH_SERVICE.md).
- Check: `server_cases` (`health-*`).

### V12. Response validation
- Rule: every response is checked against its protovalidate rules before it is sent, including predefined rules that the application declares in its own protos. An invalid response, and a rule that cannot be evaluated, are Internal and are logged with the RPC method and the SDK version. A handler can run the same check itself.
- Check: `server_cases` (`response-invalid*`); `field_path_cases`; C# `PredefinedRuleTests`.
- Exception: Node needs the application's rules in the `registry` option of `createService`, `createHandler` and `validate`, because protobuf-es has no global registry. The other SDKs find them with no configuration.

### V13. Request validation
- Rule: a request that passed the signature check is checked against its protovalidate rules before the handler runs. One that breaks a rule, and one with a rule that cannot be evaluated, are InvalidArgument and are not logged. Violations are written, and the application's own rules are found, as in V12. In Go this covers each message of a request stream too (V9).
- Check: `server_cases` (`request-invalid`); per-SDK tests of a rule that cannot be evaluated and, in Java, Python and C#, of an application's predefined rule.

### Error codes and messages

| Code | `messages` entry |
|---|---|
| InvalidArgument | `missing_header`, `invalid_header_encoding`, `timestamp_not_decimal`, `timestamp_out_of_range`, `timestamp_outside_window`, `request_invalid`, `request_validation_error` |
| Unauthenticated | `unknown_public_key` (any `X-Public-Key` that is not the network key, malformed or not), `signature_verification_failed`, `no_first_message`, `truncated_first_message`, `request_body_read_failed` |
| ResourceExhausted | `body_too_large` |
| Unimplemented | `get_not_supported` |
| NotFound | `unknown_service` |
| Internal | `no_signature_result`, `response_invalid`, `response_validation_error` |

## KYC files

The caller builds the client. The helpers do not sign, retry, or check the size or type of a file. How a partial upload is aborted: [`STREAMING.md`](STREAMING.md#when-the-request-is-sent).

### K1. Upload
- Rule: sends the metadata, then chunks of at most `constants.kyc_file_chunk_max_bytes`, never an empty one, and returns `file_id`. `upload_id` is sent unchanged. A server error, also in the middle of the upload, is the call's error.
- Check: KYC file cross tests 1 and 4.

### K2. Download
- Rule: returns the metadata and all bytes. A stream that is not one metadata message followed by chunks is cancelled, fails with InvalidArgument `messages.kyc_download_shape` and returns no bytes. A server error is the call's error.
- Check: KYC file cross tests 1, 2 and 3.
- Exception: Java returns a `DownloadedFile`, because it has no tuples, and maps a checked `StatusException` to `StatusRuntimeException` with the same code and description.

## Approved exceptions

Differences that belong to no single rule above.

- **Values of the stack underneath** that the SDK does not set (Netty, Kestrel, `net/http`, `node:http`, the ASGI or WSGI server).
- **Options of one stack:** Go's read, write, read-header and shutdown timeouts and TLS configuration; Java's metadata size and handshake timeout; the streaming internals of each client.
- **Node only:** `createRequestVerifier` and `createRequestDecoder`, for servers that are not built on `node:http`. They raise the server's messages. `networkRegistry` and `createNetworkValidationInterceptor` stay for compatibility.
- **Go only:** the `signature` package, which verifies requests signed by keys that the caller resolves. The T-0 backend verifies the calls of providers with it. It raises the server's messages, and answers with a resolver's own `*connect.Error` unchanged.
- **Deprecated, not removed:** C#'s `ISigner`. Java's `DigestSigner` is the functional interface of S7.
- **Header names** are standalone constants in Go and Python, and members of one holder in Node, Java and C#.
- **Java starter:** SIGINT and SIGTERM end it with the JVM's 130 or 143. The other starters exit 0.
