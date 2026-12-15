# my-provider

T-0 Network provider implementation generated from the official Go starter.

## Quick Start

```bash
go run ./cmd
```

Share the provider public key (printed by the initializer; also on the comment line under `# Your provider's public key` in `.env`) with the T-0 team so t-0 can verify the requests you sign.

## Generated Project Structure

```
my-provider/
├── cmd/
│   ├── main.go                                # Entry point
│   ├── config.go                              # Configuration loading
│   └── config_test.go                         # Tests for config.go
├── internal/
│   ├── handler/
│   │   ├── payment.go                         # Phase 2: ProviderService handler
│   │   ├── payment_intent_pay_in.go           # Phase 3A: PayInProviderService handler
│   │   └── payment_intent_beneficiary.go      # Phase 3B: BeneficiaryService handler
│   ├── get_quote.go                           # Phase 1: quote retrieval
│   ├── publish_quotes.go                      # Phase 1: payout quote publishing
│   ├── submit_payment.go                      # Phase 2: payment submission
│   ├── submit_payment_test.go                 # Tests for submit_payment.go
│   ├── publish_payment_intent_quotes.go       # Phase 3A: pay-in quote publishing
│   ├── get_payment_intent_quote.go            # Phase 3B: indicative quote retrieval
│   ├── create_payment_intent.go               # Phase 3B: create a payment intent
│   ├── confirm_funds_received.go              # Phase 3A: confirm funds received
│   └── complete_manual_aml_check.go           # Phase 2: report a manual AML check outcome
├── .dockerignore                              # Files kept out of the Docker build
├── .env                                       # Environment variables (with generated keys)
├── .env.example                               # Example environment file
├── .gitignore                                 # Git ignore rules
├── Dockerfile                                 # Docker configuration
├── go.mod                                     # Go module definition
└── go.sum                                     # Go dependencies checksums
```

## Key Files to Modify

| File | Purpose |
|------|---------|
| `internal/handler/payment.go` | Implement your payment processing logic. Look for `TODO` comments. |
| `internal/publish_quotes.go` | Replace sample quotes with your FX rate source. |

## Environment Variables

`t0-init` creates `.env` from `.env.example` and writes a new private key into it. The other values in that file are for the sandbox.

| Variable | In `.env` after `t0-init` | If unset or empty | Description |
|----------|---------------------------|-------------------|-------------|
| `PROVIDER_PRIVATE_KEY` | A new key generated for this project | The provider does not start | Your secp256k1 private key (hex) |
| `NETWORK_PUBLIC_KEY` | The sandbox network key | The provider does not start | T-0 Network public key for signature verification |
| `TZERO_ENDPOINT` | `https://api-sandbox.t-0.network` | `https://api-sandbox.t-0.network` | T-0 Network API endpoint |
| `PORT` | `8080` | `8080` | Server port |
| `QUOTE_PUBLISHING_INTERVAL` | not set | `5000` | Quote publishing interval in milliseconds |

The process reads `.env` from the working directory. A variable set in the process environment wins over `.env`, even when its value is empty, and an empty value counts as unset. For example, if `.env` has `PORT=9000` and the environment has `PORT=`, the server listens on 8080. To use the value from `.env`, unset the variable. If `.env` is missing, the process prints one notice on stderr and continues with the process environment.

For production, set both `NETWORK_PUBLIC_KEY` and `TZERO_ENDPOINT` to the values the T-0 team gives you. If `TZERO_ENDPOINT` is unset, the provider connects to the sandbox. `.env` holds your private key, so keep it out of Git. Use a separate private key in production.

If a key is missing, or `PORT` is not a port number, the process prints `ERROR: <message>` and one help line on stderr and exits with status 1. Any other startup failure, for example a malformed key or a port already in use, prints `Provider failed to start: <cause>` and exits with status 1. After startup, a failed call to the network is logged as one line, and the provider keeps running. On SIGINT or SIGTERM, the provider stops publishing quotes and waits for the calls in progress. Then it exits with status 0.

The server listens on `PORT` and serves Connect and gRPC over HTTP/1.1 and HTTP/2 cleartext (h2c).

## Getting Started

### Phase 1: Quoting

1. **Step 1.1** Start the development server: `go run ./cmd`
2. **Step 1.2** Review the generated keys in `.env` -- share your public key (shown as a comment) with the T-0 team to register your provider.
3. **Step 1.3** Edit `internal/publish_quotes.go` to implement your quote publishing logic.
4. **Step 1.4** Verify quotes are received by the network.

### Phase 2: Payments

1. **Step 2.1** Implement `UpdatePayment` handler in `internal/handler/payment.go`.
2. **Step 2.2** Deploy your service and share the base URL with the T-0 team.
3. **Step 2.3** Test payment submission by uncommenting the `internal.SubmitPayment` call in `cmd/main.go` (see `internal/submit_payment.go`). An accepted result is not a completed payout: the `PaymentUpdate` notifications carry the outcome. A retry must resend the same payment client id and request — the network deduplicates on it; running the demo again creates a new id and therefore a new payment.
4. **Step 2.4** Implement `PayOut` handler in `internal/handler/payment.go`.
5. **Step 2.5** Coordinate with the T-0 team to test end-to-end payment flows.
6. **Step 2.6** *(Optional)* If your `PayOut` handler responds with `manual_aml_check`, report the outcome of your AML check via `CompleteManualAmlCheck` (see `internal/complete_manual_aml_check.go`).

The SDK validates each request against the rules in the protos before it calls your handler. A request that breaks a rule is refused with `connect.CodeInvalidArgument` and is not logged.

### Phase 3: Payment Intent Flow

The payment intent flow is independent of Phase 2. It is an asynchronous pay-in flow where an end-user pays a pay-in provider in fiat (bank transfer, mobile money, etc.) and a beneficiary provider receives settlement on the crypto side. Quotes are indicative until funds are received, settlement happens periodically, and a confirmation code links the end-user's payment back to a specific payment intent.

Implement **one** of the two sub-phases below depending on your role. If you participate on both sides, implement both.

**Phase 3A -- Pay-In Provider role** (skip if you're a beneficiary):

1. **Step 3A.1** Replace the sample pay-in quote publishing in `internal/publish_payment_intent_quotes.go` with your own.
2. **Step 3A.2** Implement `GetPaymentDetails` in `internal/handler/payment_intent_pay_in.go` -- return bank account / mobile money details plus a payment reference the end-user will include in their transfer.
3. **Step 3A.3** When you detect the end-user's fiat payment, call `ConfirmFundsReceived` (see `internal/confirm_funds_received.go`).

**Phase 3B -- Beneficiary Provider role** (skip if you're pay-in):

1. **Step 3B.1** Verify indicative quotes are returned (`internal/get_payment_intent_quote.go`).
2. **Step 3B.2** Create payment intents for your end-users via `CreatePaymentIntent` (see `internal/create_payment_intent.go`).
3. **Step 3B.3** Implement `PaymentIntentUpdate` in `internal/handler/payment_intent_beneficiary.go` to receive notifications when funds are received.

If you only play one role, delete the files for the other role. In `cmd/main.go`, also remove that role's handler registration, and that role's quote publishing and sample calls.

## Available Commands

```bash
go run ./cmd             # Run in development mode
go build -o provider ./cmd/  # Build for production
go test ./...            # Run tests
go fmt ./...             # Format code
go vet ./...             # Static analysis
```

## Configuring logging

The SDK writes a single `slog.Error` line when its response-validation interceptor catches a handler returning a protobuf message that fails the buf.validate rules. The wire response is still `connect.CodeInternal` (unchanged), so this is a developer-facing safety net for failures the handler did not catch with `provider.Validate(...)`.

**Default behaviour**: `slog.Default()`, which writes text lines to stderr; in production you typically replace it before starting the server.

**Override via `provider.WithLogger`** (already wired in `cmd/main.go`):

```go
import (
    "log/slog"
    "os"

    "github.com/t-0-network/provider-sdk/go/provider"
)

logger := slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{
    Level: slog.LevelInfo,
}))

handler, err := provider.NewHttpHandlerWithOptions(
    networkPublicKey,
    []provider.HttpHandlerOption{provider.WithLogger(logger)},
    provider.Handler(/* ... */),
)
```

Log fields: `rpc_method`, `response_type`, `violations`, `sdk_version`.

`response_type` is captured from the method descriptor when the validator fails before producing a response; it should always be the response message's FQN. `unknown` indicates a non-protobuf custom transport, which is unusual.

**Catching the failure in your own code**: wrap responses with `provider.Validate(...)` before returning. It runs the same rules and either returns the typed message unchanged or returns an error prefixed `response validation failed: ...`. Propagating the error keeps the wire shape; catching it lets you translate the failure into a domain-level signal (for example, the `Failed` arm of a oneof result).

```go
resp, err := provider.Validate(&payment.PayoutResponse{ /* ... */ })
if err != nil {
    return nil, err
}
return connect.NewResponse(resp), nil
```

**Bridging to zap**: zap has an `slog.Handler` adapter in the `go.uber.org/zap/exp/zapslog` package. Build your bridge handler and pass `slog.New(handler)` to `provider.WithLogger`.

## Deployment

```bash
docker build -t my-provider:latest .
docker run -p 8080:8080 --env-file .env my-provider:latest
```

## SDK Reference

For direct SDK usage (without the starter), see the [Go SDK documentation](https://github.com/t-0-network/provider-sdk/tree/master/go).
