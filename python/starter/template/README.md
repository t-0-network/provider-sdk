# my-provider

T-0 Network provider implementation generated from the official Python starter.

## Quick Start

```bash
uv sync
uv run python -m provider.main
```

The process listens on all interfaces and serves HTTP/1.1 only.

Share the provider public key (printed by the initializer; also on the comment line under `# Your provider's public key` in `.env`) with the T-0 team so t-0 can verify the requests you sign.

## Generated Project Structure

```
my-provider/
├── src/provider/
│   ├── main.py                              # Entry point: wires clients, server, background tasks
│   ├── config.py                            # Loads .env into a typed Config
│   ├── handler/
│   │   ├── payment.py                       # Phase 2: ProviderService handlers (async)
│   │   ├── payment_sync.py                  # Phase 2: ProviderService handlers (sync / WSGI)
│   │   ├── payment_intent_pay_in.py         # Phase 3A: PayInProviderService handler (async)
│   │   ├── payment_intent_pay_in_sync.py    # Phase 3A: PayInProviderService handler (sync)
│   │   ├── payment_intent_beneficiary.py    # Phase 3B: BeneficiaryService handler (async)
│   │   └── payment_intent_beneficiary_sync.py # Phase 3B: BeneficiaryService handler (sync)
│   ├── publish_quotes.py                    # Phase 1: payout quote publishing
│   ├── get_quote.py                         # Phase 1: quote retrieval
│   ├── submit_payment.py                    # Phase 2: payment submission
│   ├── complete_manual_aml_check.py         # Phase 2: report a manual AML check outcome
│   ├── publish_payment_intent_quotes.py     # Phase 3A: pay-in quote publishing
│   ├── get_payment_intent_quote.py          # Phase 3B: indicative quote retrieval
│   ├── create_payment_intent.py             # Phase 3B: create a payment intent
│   └── confirm_funds_received.py            # Phase 3A: confirm funds received
├── tests/                                   # Unit tests (uv run pytest)
├── Dockerfile                               # Docker configuration
├── .dockerignore                            # Files left out of the Docker build
├── .env                                     # Environment variables (with generated keys)
├── .env.example                             # Example environment file
├── .gitignore                               # Keeps .env, .venv/ and build output out of Git
├── README.md                                # This file
└── pyproject.toml                           # Project dependencies
```

## Key Files to Modify

| File | Purpose |
|------|---------|
| `src/provider/handler/payment.py` | Implement your payment processing logic. Look for `TODO` comments. |
| `src/provider/publish_quotes.py` | Replace sample quotes with your FX rate source. |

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

python-dotenv reads `PYTHON_DOTENV_DISABLED`. Set it to `1`, `true`, `t`, `yes`, or `y` (any case) to skip `.env`.

## Getting Started

### Phase 1: Quoting

1. **Step 1.1** Start the dev server (`uv run python -m provider.main`) and verify quotes are published.
2. **Step 1.2** Open `.env` and copy the public key on the comment line under `# Your provider's public key`. Share it with the T-0 team to register your provider.
3. **Step 1.3** Implement your quote publishing logic in `src/provider/publish_quotes.py`.
4. **Step 1.4** Confirm quote retrieval works by checking the `get_quote` task output.

### Phase 2: Payments

1. **Step 2.1** Implement `update_payment` in `src/provider/handler/payment.py`.
2. **Step 2.2** Deploy your service and share the base URL with the T-0 team.
3. **Step 2.3** Test payment submission by uncommenting the `submit_payment` call in `src/provider/main.py` (see `src/provider/submit_payment.py`). An accepted result is not a completed payout: the `payment_update` notifications carry the outcome. A retry must resend the same payment client id and request — the network deduplicates on it; running the demo again creates a new id and therefore a new payment.
4. **Step 2.4** Implement `pay_out` in `src/provider/handler/payment.py`.
5. **Step 2.5** Coordinate with the T-0 team to test end-to-end payment flows.
6. **Step 2.6** *(Optional)* If your `pay_out` handler responds with `manual_aml_check`, report the outcome of your AML check via `complete_manual_aml_check` (see `src/provider/complete_manual_aml_check.py`).

The SDK validates each request against the rules in the protos before it calls your handler. A request that breaks a rule is refused with `Code.INVALID_ARGUMENT` and is not logged.

Wrap responses with `validate()` (see "Returning a validated response" below) so protovalidate failures surface in your own code.

### Phase 3: Payment Intent Flow

The payment intent flow is independent of Phase 2. It is an asynchronous pay-in flow where an end-user pays a pay-in provider in fiat (bank transfer, mobile money, etc.) and a beneficiary provider receives settlement on the crypto side. Quotes are indicative until funds are received, settlement happens periodically, and a confirmation code links the end-user's payment back to a specific payment intent.

Implement **one** of the two sub-phases below depending on your role. If you participate on both sides, implement both.

**Phase 3A -- Pay-In Provider role** (skip if you're a beneficiary):

1. **Step 3A.1** Replace the sample pay-in quote publishing in `src/provider/publish_payment_intent_quotes.py` with your own.
2. **Step 3A.2** Implement `get_payment_details` in `src/provider/handler/payment_intent_pay_in.py` -- return bank account / mobile money details plus a payment reference the end-user will include in their transfer.
3. **Step 3A.3** When you detect the end-user's fiat payment, call `confirm_funds_received` (see `src/provider/confirm_funds_received.py`).

**Phase 3B -- Beneficiary Provider role** (skip if you're pay-in):

1. **Step 3B.1** Verify indicative quotes are returned (`src/provider/get_payment_intent_quote.py`).
2. **Step 3B.2** Create payment intents for your end-users via `create_payment_intent` (see `src/provider/create_payment_intent.py`).
3. **Step 3B.3** Implement `payment_intent_update` in `src/provider/handler/payment_intent_beneficiary.py` to receive notifications when funds are received.

If you only play one role, remove the other role's handler registration from `create_provider_app` in `src/provider/main.py`. In `main()`, also remove that role's quote publishing and sample calls.

## Available Commands

```bash
uv sync                                   # Install dependencies, at the versions in uv.lock
uv sync --upgrade-package t0-provider-sdk # Upgrade the SDK
uv run python -m provider.main            # Run the ASGI server (uvicorn)
uv run pytest                             # Run tests
uvx ruff check .                          # Lint (ruff is not a project dependency)
uvx ruff format .                         # Format
```

## Returning a validated response

The SDK exports a generic `validate()` helper. Wrap responses with it to surface protovalidate failures in your own code rather than as opaque `Code.INTERNAL` errors on the wire:

```python
from t0_provider_sdk import validate
from t0_provider_sdk.api.tzero.v1.payment.provider_pb2 import PayoutResponse


async def pay_out(self, request, ctx):
    return validate(PayoutResponse(...))
```

On success `validate()` returns the same instance. On failure it raises `ConnectError(Code.INTERNAL, "response validation failed: <details>")`, or `ConnectError(Code.INTERNAL, "response validation error: <cause>")` when protovalidate cannot compile or evaluate a rule — the exact shape the SDK's safety-net interceptor would emit, so propagating the error keeps wire behavior identical. Catch it locally if you want to log context or convert to a domain-level error.

## Configuring logging

The SDK emits structured `error`-level log lines for events that would otherwise be silent to your code:

1. **Response validation failures** — when a handler returns a message that fails its `buf.validate` rules, the SDK's safety-net interceptor still produces a `Code.INTERNAL` wire response, but first writes a log record with `rpc_method`, `response_type`, `violations`, and `sdk_version` in the `extra` fields. Call `validate(resp)` inside the handler (see above) if you want the failure raised on your own stack frame instead.
2. **Rules protovalidate cannot evaluate**: when protovalidate cannot compile or evaluate a rule of the returned message, the interceptor produces a `Code.INTERNAL` wire response ("response validation error: <cause>"), but first writes a log record with `rpc_method`, `response_type`, `error` and `sdk_version` in the `extra` fields.

### Default logger

If you don't pass `logger=` to `new_asgi_app` / `new_wsgi_app`, the SDK uses `logging.getLogger("t0_provider_sdk")`. Once a handler is attached to that logger (or to root), Python's `logging` module writes the line to stderr by default. The generated `main.py` calls `logging.basicConfig(...)` near the top, which attaches a default StreamHandler to the root logger, so out of the box you'll see SDK errors on stderr.

### Custom logger (stdlib)

```python
import logging
import sys

sdk_logger = logging.getLogger("provider.sdk")
sdk_logger.setLevel(logging.INFO)
log_handler = logging.StreamHandler(sys.stderr)
log_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
sdk_logger.addHandler(log_handler)

app = new_asgi_app(
    config.network_public_key,
    handler(ProviderServiceASGIApplication, provider_service),
    logger=sdk_logger,
)
```

### Plug in structlog (or any other logger)

`structlog`'s stdlib adapter is a drop-in replacement — pass the wrapped logger to `new_asgi_app`:

```python
import logging
import structlog


def merge_extra(logger, method_name, event_dict):
    event_dict.update(event_dict.pop("extra", {}))
    return event_dict


structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.stdlib.PositionalArgumentsFormatter(),
        merge_extra,
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    logger_factory=structlog.stdlib.LoggerFactory(),
)

sdk_logger = structlog.get_logger("provider.sdk")

app = new_asgi_app(
    config.network_public_key,
    handler(ProviderServiceASGIApplication, provider_service),
    logger=sdk_logger,
)
```

structlog keeps the fields of the SDK's log call (`extra={...}`) under one `extra` key, and the message argument under `positional_args`. `PositionalArgumentsFormatter()` puts the argument into the message, and `merge_extra` moves the fields to the top level of the JSON output, so log scrapers can match on `rpc_method`, `response_type` and the other fields.

## Deployment

Run `uv sync` before building the Docker image to generate `uv.lock` for reproducible builds.

```bash
uv sync
docker build -t my-provider .
docker run -p 8080:8080 --env-file .env my-provider
```

## SDK Reference

For direct SDK usage (without the starter), see the [Python SDK documentation](https://github.com/t-0-network/provider-sdk/blob/master/python/README.md).

## Troubleshooting

**`uv: command not found`** -- Install uv (`curl -LsSf https://astral.sh/uv/install.sh | sh` on macOS/Linux, see [astral.sh/uv](https://astral.sh/uv) for other platforms).

**`uv sync` fails** -- Ensure Python >= 3.13 is available: `python3 --version`. uv will fetch a managed interpreter if needed.

**`ModuleNotFoundError: No module named 'provider'`** -- The project is not installed in `.venv` yet. Run `uv sync`, then start the server with `uv run python -m provider.main`.

**Port already in use** -- Stop the process that uses the port, or choose another port with `PORT`. If `PORT` is set in the process environment, change it there, because that value wins over `.env`.
