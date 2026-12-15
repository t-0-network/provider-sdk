# my-provider

T-0 Network provider implementation generated from the official TypeScript starter.

## Quick Start

```bash
npm install
npm run dev
```

Requires Node.js 22.12 or newer.

Share the provider public key (printed by the initializer; also on the comment line under `# Your provider's public key` in `.env`) with the T-0 team so t-0 can verify the requests you sign.

## Generated Project Structure

```
my-provider/
├── src/
│   ├── index.ts                                  # Entry point
│   ├── config.ts                                 # Environment and startup checks
│   ├── config.test.ts                            # Tests for config.ts
│   ├── service.ts                                # Phase 2: ProviderService handlers
│   ├── payment_intent_pay_in_service.ts          # Phase 3A: PayInProviderService handler
│   ├── payment_intent_beneficiary_service.ts     # Phase 3B: BeneficiaryService handler
│   ├── publish_quotes.ts                         # Phase 1: payout quote publishing
│   ├── get_quote.ts                              # Phase 1: quote retrieval
│   ├── publish_payment_intent_quotes.ts          # Phase 3A: pay-in quote publishing
│   ├── get_payment_intent_quote.ts               # Phase 3B: indicative quote retrieval
│   ├── create_payment_intent.ts                  # Phase 3B: create a payment intent
│   ├── confirm_funds_received.ts                 # Phase 3A: confirm funds received
│   ├── submit_payment.ts                         # Phase 2: payment submission
│   ├── submit_payment.test.ts                    # Tests for submit_payment.ts
│   ├── complete_manual_aml_check.ts              # Phase 2: manual AML check completion
│   ├── lib.ts                                    # Utility functions
│   └── lib.test.ts                               # Tests for lib.ts
├── Dockerfile                                    # Docker configuration
├── .dockerignore                                 # Files kept out of the Docker build
├── .env                                          # Environment variables (with generated keys)
├── .env.example                                  # Example environment file
├── .gitignore                                    # Git ignore rules
├── package.json                                  # Project dependencies
└── tsconfig.json                                 # TypeScript configuration
```

## Key Files to Modify

| File | Purpose |
|------|---------|
| `src/service.ts` | Implement your payment processing logic. Look for `TODO` comments. |
| `src/publish_quotes.ts` | Replace sample quotes with your FX rate source. |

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

The process serves Connect on HTTP/1.1 only.

## Getting Started

### Phase 1: Quoting

1. **Step 1.1** Start the dev server (`npm run dev`) and verify quotes are published.
2. **Step 1.2** Copy the generated public key from the comment in `.env` and share it with the T-0 team to register your provider.
3. **Step 1.3** Implement your quote publishing logic in `src/publish_quotes.ts`.
4. **Step 1.4** Confirm quote retrieval works by checking the output of `getQuote` in `src/index.ts`.

### Phase 2: Payments

1. **Step 2.1** Implement `updatePayment` handler in `src/service.ts`.
2. **Step 2.2** Deploy your service and share the base URL with the T-0 team.
3. **Step 2.3** Test payment submission by uncommenting the `submitPayment` call in `src/index.ts`.
4. **Step 2.4** Implement `payOut` handler in `src/service.ts`.
5. **Step 2.5** Coordinate with the T-0 team to test end-to-end payment flows.
6. **Step 2.6** (Optional) If your `payOut` handler responds with `manualAmlCheck`, report the check outcome via `src/complete_manual_aml_check.ts`.

The SDK validates each request against the rules in the protos before it calls your handler. A request that breaks a rule is refused with `Code.InvalidArgument` and is not logged.

### Phase 3: Payment Intent Flow

The payment intent flow is independent of Phase 2. It is an asynchronous pay-in flow where an end-user pays a pay-in provider in fiat (bank transfer, mobile money, etc.) and a beneficiary provider receives settlement on the crypto side. Quotes are indicative until funds are received, settlement happens periodically, and a confirmation code links the end-user's payment back to a specific payment intent.

Implement **one** of the two sub-phases below depending on your role. If you participate on both sides, implement both.

**Phase 3A -- Pay-In Provider role** (skip if you're a beneficiary):

1. **Step 3A.1** Replace the sample pay-in quote publishing in `src/publish_payment_intent_quotes.ts` with your own.
2. **Step 3A.2** Implement `getPaymentDetails` in `src/payment_intent_pay_in_service.ts` -- return bank account / mobile money details plus a payment reference the end-user will include in their transfer.
3. **Step 3A.3** When you detect the end-user's fiat payment, call `confirmFundsReceived` (see `src/confirm_funds_received.ts`).

**Phase 3B -- Beneficiary Provider role** (skip if you're pay-in):

1. **Step 3B.1** Verify indicative quotes are returned (`src/get_payment_intent_quote.ts`).
2. **Step 3B.2** Create payment intents for your end-users via `createPaymentIntent` (see `src/create_payment_intent.ts`).
3. **Step 3B.3** Implement `paymentIntentUpdate` in `src/payment_intent_beneficiary_service.ts` to receive notifications when funds are received.

If you only play one role, delete the files for the other role. In `src/index.ts`, also remove that role's `r.service(...)` registration, and that role's quote publishing and sample calls.

## Available Commands

```bash
npm run dev        # Run src/index.ts with tsx (no type check; use npm run build for that)
npm run build      # Compile TypeScript to dist/
npm start          # Run compiled production build
npm test           # Run src/*.test.ts under tsx
```

## Configuring logging

The SDK emits a structured `error`-level log line when a handler returns a response that fails its `buf.validate` rules. The safety-net interceptor still produces a `Code.Internal` wire response, but first writes a line with the RPC method, response type, violations, and SDK version. Call `validate(Schema, create(Schema, {...}))` inside the handler (see `src/service.ts`) if you want the failure raised on your own stack frame instead. `validate` takes a message built with `create` from `@bufbuild/protobuf`, not a plain object.

### Default logger

If you do not pass a `logger` option to `createService`, the SDK uses:

```ts
import type { Logger } from "@t-0/provider-sdk";

const defaultLogger: Logger = {
  error: (msg, fields) => console.error(JSON.stringify({ msg, ...fields })),
};
```

Output goes to **stderr** as a single JSON line per event.

### Plug in pino (or any other logger)

The SDK accepts any object with an `error(msg, fields?)` method. Adapter for pino:

```ts
import pino from "pino";

const pinoLogger = pino();

createService(networkPublicKeyHex, (r) => { /* ... */ }, {
  logger: {
    error: (msg, fields) => pinoLogger.error(fields, msg),
  },
});
```

Same shape works for winston, bunyan, or any custom transport — the SDK only needs `error(msg, fields)` to exist.

The same `logger` object is accepted by `createRequestDecoder`, so standalone integrations (Hono, Fastify, etc.) get the same structured error lines for response-validation failures.

## Deployment

The Dockerfile runs `npm ci`, which needs `package-lock.json`. Run `npm install` once before you build the image, so that the file exists.

```bash
npm install
docker build -t my-provider .
docker run -p 8080:8080 --env-file .env my-provider
```

## SDK Reference

For direct SDK usage (without the starter), see the [TypeScript SDK documentation](https://github.com/t-0-network/provider-sdk/tree/master/node/sdk).
