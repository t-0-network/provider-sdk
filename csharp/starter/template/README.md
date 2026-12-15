# my-provider

T-0 Network provider implementation generated from the official C# starter.

## Quick Start

```bash
dotnet run
```

Share the provider public key (printed by the initializer; also on the comment line under `# Your provider's public key` in `.env`) with the T-0 team so t-0 can verify the requests you sign.

## Generated Project Structure

```
my-provider/
├── Services/
│   ├── PaymentHandler.cs        # ProviderService implementation (modify this)
│   ├── QuotePublisher.cs        # Quote publishing logic (modify this)
│   ├── QuotePublisherService.cs # Periodic timer that calls QuotePublisher
│   ├── GetQuote.cs              # Quote sample; runs after the server is listening
│   ├── SubmitPayment.cs         # Payment submission utility
│   ├── CompleteManualAmlCheck.cs # Manual AML check completion utility
│   ├── PaymentIntentPayInHandler.cs       # Phase 3A: PayInProviderService handler
│   ├── PaymentIntentQuotePublisher.cs     # Phase 3A: pay-in quote publishing
│   ├── ConfirmFundsReceived.cs            # Phase 3A: confirm funds received
│   ├── PaymentIntentBeneficiaryHandler.cs # Phase 3B: BeneficiaryService handler
│   ├── GetPaymentIntentQuote.cs           # Phase 3B: indicative quote retrieval
│   └── CreatePaymentIntent.cs             # Phase 3B: create a payment intent
├── Program.cs                   # Entry point
├── Config.cs                    # Reads the environment variables below
├── tests/                       # Test project
│   ├── ConfigTests.cs           # Tests of Config.cs
│   ├── SubmitPaymentTests.cs    # Tests of the payment submission sample
│   ├── AssemblyInfo.cs          # Test settings: the tests run one at a time
│   └── my-provider.Tests.csproj # Build configuration of the tests
├── my-provider.csproj           # Build configuration
├── appsettings.json             # ASP.NET Core configuration
├── README.md                    # This file
├── .env                         # Your configuration (git-ignored)
├── .env.example                 # Example environment file
├── .gitignore                   # Files Git ignores
├── .dockerignore                # Files left out of the Docker build
└── Dockerfile                   # Docker deployment
```

## Key Files to Modify

| File | Purpose |
|------|---------|
| `Services/PaymentHandler.cs` | Implement your payment processing logic. Look for `TODO` comments. |
| `Services/QuotePublisher.cs` | Replace sample quotes with your FX rate source. |
| `Services/PaymentIntentPayInHandler.cs` | Pay-in provider role: return payment details for an end-user. |
| `Services/PaymentIntentBeneficiaryHandler.cs` | Beneficiary provider role: handle payment intent updates. |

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

ASP.NET Core also reads configuration from the environment. `Kestrel__Endpoints__*` replaces the address `PORT` selects, rather than listening beside it. The server speaks gRPC over cleartext HTTP/2 only.

## Getting Started

### Phase 1: Quoting

1. **Step 1.1** Start the application: `dotnet run`
2. **Step 1.2** Open `.env` and copy the public key on the comment line under `# Your provider's public key`. Share it with the T-0 team to register your provider.
3. **Step 1.3** Replace sample quote publishing logic in `Services/QuotePublisher.cs`.
4. **Step 1.4** Verify quotes are received by checking application logs.

### Phase 2: Payments

1. **Step 2.1** Implement `UpdatePayment` handler in `Services/PaymentHandler.cs`.
2. **Step 2.2** Deploy your service and share the base URL with the T-0 team.
3. **Step 2.3** Test payment submission using the included `SubmitPayment` utility.
4. **Step 2.4** Implement `PayOut` handler in `Services/PaymentHandler.cs`.
5. **Step 2.5** Coordinate with the T-0 team to test end-to-end payment flows.
6. **Step 2.6** Optional: if your `PayOut` handler responds with a manual AML check, report the outcome using the included `CompleteManualAmlCheck` utility.

The SDK validates each request against the rules in the protos before it calls your handler. A request that breaks a rule is refused with `InvalidArgument` and is not logged.

### Phase 3: Payment Intent Flow

The payment intent flow is independent of Phase 2. It is an asynchronous pay-in flow where an end-user pays a pay-in provider in fiat (bank transfer, mobile money, etc.) and a beneficiary provider receives settlement on the crypto side. Quotes are indicative until funds are received, settlement happens periodically, and a confirmation code links the end-user's payment back to a specific payment intent.

Implement **one** of the two sub-phases below depending on your role. If you participate on both sides, implement both.

**Phase 3A -- Pay-In Provider role** (skip if you're a beneficiary):

1. **Step 3A.1** Replace the sample pay-in quote publishing in `Services/PaymentIntentQuotePublisher.cs` with your own.
2. **Step 3A.2** Implement `GetPaymentDetails` in `Services/PaymentIntentPayInHandler.cs` -- return bank account / mobile money details plus a payment reference the end-user will include in their transfer.
3. **Step 3A.3** When you detect the end-user's fiat payment, call `ConfirmFundsReceived` (see `Services/ConfirmFundsReceived.cs`).

**Phase 3B -- Beneficiary Provider role** (skip if you're pay-in):

1. **Step 3B.1** Verify indicative quotes are returned (`Services/GetPaymentIntentQuote.cs`).
2. **Step 3B.2** Create payment intents for your end-users via `CreatePaymentIntent` (see `Services/CreatePaymentIntent.cs`).
3. **Step 3B.3** Implement `PaymentIntentUpdate` in `Services/PaymentIntentBeneficiaryHandler.cs` to receive notifications when funds are received.

If you only play one role, delete the files for the other role. In `Program.cs`, also remove that role's handler registration, and that role's quote publishing and sample calls.

## Available Commands

```bash
dotnet run                 # Run the application
dotnet build               # Build the project
dotnet test tests          # Run tests
```

## Deployment

```bash
docker build -t my-provider .
docker run -p 8080:8080 --env-file .env my-provider
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| `PROVIDER_PRIVATE_KEY is not set` | Run from the directory that holds `.env`, or set `PROVIDER_PRIVATE_KEY` in the environment. An existing `.env` already has the generated key; its private half cannot be recovered from the public key. |
| Signature verification failures | Ensure system clock is synchronized (NTP). Tolerance is +/- 60 seconds. |
| gRPC connection refused | Verify `TZERO_ENDPOINT` is correct and reachable. |
| Port already in use | Stop the process that uses the port, or choose another port with `PORT`. If `PORT` is set in the process environment, change it there, because that value wins over `.env`. |

## SDK Reference

For direct SDK usage (without the starter), see the [C# SDK documentation](https://github.com/t-0-network/provider-sdk/tree/master/csharp).
