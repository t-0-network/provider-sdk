# T-0 Provider SDK -- Python

Python SDK for building T-0 Network payment provider integrations. The SDK provides ConnectRPC communication, secp256k1 cryptographic signing/verification, and ASGI/WSGI middleware for signature validation.

## Prerequisites

- Python >= 3.13
- [uv](https://docs.astral.sh/uv/) -- dependency management and runner
- Docker (optional, for containerized deployment)

## Quick Start

Scaffold a new provider project with one command:

```bash
curl -fsSL https://github.com/t-0-network/provider-sdk/releases/latest/download/start.sh | sh -s -- --lang=python my_provider
```

All flags and the install-only form: [cli/README.md](../cli/README.md). What `init` creates, and how to run and deploy it: [starter template README](starter/template/README.md).

## Installation

To use the SDK directly without the starter CLI:

```bash
uv add t0-provider-sdk
```

Or with pip:

```bash
pip install t0-provider-sdk
```

## WSGI Alternative

The default generated project uses async ASGI (uvicorn). If you prefer a synchronous WSGI server (e.g. gunicorn, waitress), replace the ASGI setup in `src/provider/main.py`:

```python
from t0_provider_sdk.api.tzero.v1.payment.provider_connect import ProviderServiceWSGIApplication
from t0_provider_sdk.api.tzero.v1.payment_intent.beneficiary_connect import BeneficiaryServiceWSGIApplication
from t0_provider_sdk.api.tzero.v1.payment_intent.pay_in_provider_connect import PayInProviderServiceWSGIApplication
from t0_provider_sdk.provider import handler_sync, new_wsgi_app
from provider.handler.payment_intent_beneficiary_sync import BeneficiaryServiceSyncImplementation
from provider.handler.payment_intent_pay_in_sync import PayInProviderServiceSyncImplementation
from provider.handler.payment_sync import ProviderServiceSyncImplementation


def create_provider_app(config, network_client_sync, payment_intent_client_sync):
    provider_service = ProviderServiceSyncImplementation(network_client_sync)
    pay_in_service = PayInProviderServiceSyncImplementation(payment_intent_client_sync)
    beneficiary_service = BeneficiaryServiceSyncImplementation()
    return new_wsgi_app(
        config.network_public_key,
        handler_sync(ProviderServiceWSGIApplication, provider_service),
        handler_sync(PayInProviderServiceWSGIApplication, pay_in_service),
        handler_sync(BeneficiaryServiceWSGIApplication, beneficiary_service),
    )
```

Expose the application at module level and run with a WSGI server (`pip install gunicorn` or add it to `pyproject.toml`):

```python
# src/provider/wsgi.py
from provider.config import load_config
from provider.main import create_provider_app
from t0_provider_sdk.api.tzero.v1.payment.network_connect import NetworkServiceClientSync
from t0_provider_sdk.api.tzero.v1.payment_intent.network_connect import PaymentIntentServiceClientSync
from t0_provider_sdk.network.client import new_service_client_sync

config = load_config()
network_client_sync = new_service_client_sync(
    config.provider_private_key,
    NetworkServiceClientSync,
    base_url=config.tzero_endpoint,
)
payment_intent_client_sync = new_service_client_sync(
    config.provider_private_key,
    PaymentIntentServiceClientSync,
    base_url=config.tzero_endpoint,
)
app = create_provider_app(config, network_client_sync, payment_intent_client_sync)
```

```bash
gunicorn provider.wsgi:app --bind 0.0.0.0:8080
```

The sync variant uses the `_sync.py` handlers in `src/provider/handler/`: implement the same RPC methods as regular `def` functions instead of `async def`.

## Streaming and timeouts

`new_service_client()` and `new_service_client_sync()` sign every request. A streaming call is signed over its first message and sent as soon as that message exists, so send a message (or close the stream) before waiting for a response. A call waits as long as its method's timeout option in the proto (`tzero.v1.common.timeout`) says; most payment and payment-intent methods have one; KYC and health methods have none. A method without it waits `timeout` if unary (30 seconds by default) and `stream_timeout` if streaming (5 minutes by default). A call's own `timeout_ms` replaces all of them, shorter or longer, and a `timeout_ms` of 0 or less fails the call with `DEADLINE_EXCEEDED` before it is sent. `timeout` and `stream_timeout` are at most `MAX_TIMEOUT` (2147483647 ms).

```python
from provider.config import load_config
from t0_provider_sdk.api.tzero.v1.payment.network_connect import NetworkServiceClient
from t0_provider_sdk.network import Protocol, WireFormat, new_service_client

config = load_config()
network_client = new_service_client(
    config.provider_private_key,
    NetworkServiceClient,
    base_url=config.tzero_endpoint,
    timeout=30.0,  # unary calls of methods without a timeout option in the proto, seconds
    stream_timeout=600.0,  # streaming calls, seconds (default 300)
    wire_format=WireFormat.BINARY,  # or WireFormat.JSON
    protocol=Protocol.CONNECT,  # or Protocol.GRPC
)
```

The streaming rules shared by every SDK: [`docs/STREAMING.md`](../docs/STREAMING.md).

## KYC files

`upload_file` and `download_file` (and the `_sync` pair) run a `KycFileService` stream on a client the caller already built. They are not re-exported from the package root. They do not sign or retry. `upload_id` is sent as given. Pass `timeout_ms` to set this call's deadline.

`KycFileService` is served by the KYB API, not by the network, so the client needs the KYB base URL. By default T-0 registers the network key with the KYB API, and the client signs with it, as the network client does. The KYB API's base URL, key and signing: [`docs/KYB_API.md`](../docs/KYB_API.md).

```python
from pathlib import Path

from t0_provider_sdk.api.tzero.v1.manage.kyc_sharing.file_connect import KycFileServiceClient
from t0_provider_sdk.api.tzero.v1.manage.kyc_sharing.file_pb2 import DownloadFileRequest, UploadFileRequest
from t0_provider_sdk.kyc_sharing import download_file, upload_file
from t0_provider_sdk.network import new_service_client

private_key = config.provider_private_key  # the network key
KYB_URL = "https://app-api.t-0.network"
files = new_service_client(private_key, KycFileServiceClient, base_url=KYB_URL)
file_id = await upload_file(
    files,
    UploadFileRequest.Metadata(payout_provider_id=pid, client_id=cid, file_name="passport.pdf"),
    Path("passport.pdf").read_bytes(),
)
metadata, data = await download_file(files, DownloadFileRequest(file_id=file_id))
```

A download holds up to twice the file in memory: the chunks and the joined bytes. A 50 MiB file can take 100 MiB. One transfer uses the stream timeout (5 minutes) unless the caller sets a longer `timeout_ms` on the call, or a longer `stream_timeout` on the client.

## Signer

The first argument of `new_service_client()` and `new_service_client_sync()` is the signer: the hex private key, or a `SignFn`. A `SignFn` takes the 32-byte digest of a request and returns `(signature, public_key)`, for example by signing with a key held in a KMS; `new_signer_from_hex()` builds one from a hex key.

```python
from t0_provider_sdk.crypto import new_signer_from_hex
from t0_provider_sdk.network import DEFAULT_BASE_URL, new_service_client

network_client = new_service_client(
    new_signer_from_hex(config.provider_private_key),
    NetworkServiceClient,
    base_url=DEFAULT_BASE_URL,
)
```

Before a request is sent, the client checks what a `SignFn` returned: a signature of 64 or 65 bytes, sent as it is, then the 65-byte uncompressed public key. A failed check, or an exception of the function, fails the call with `INTERNAL` "signing the request failed: <cause>". `sign_fn=` is the same as passing the signer first, and needs `None` or `""` as the first argument; a key and a signer given together raise `ValueError`.

## Troubleshooting

**`ERROR: PROVIDER_PRIVATE_KEY is not set`** -- `.env` is generated with a fresh key next to `pyproject.toml`; run commands from that directory. To generate a new key, run `t0-init keygen` and set `PROVIDER_PRIVATE_KEY` to the private key it prints (see [`cli/README.md`](../cli/README.md)).

**`ModuleNotFoundError: No module named 'provider'`** and other errors of a generated project: see [Troubleshooting in the starter template README](starter/template/README.md#troubleshooting).

**Signature verification failures** -- Ensure the server clock is synchronized (NTP). Timestamps outside the allowed window are rejected ([rules](../docs/CROSS_SDK_RULES.md)). Verify that `NETWORK_PUBLIC_KEY` matches the key provided by the T-0 team.

**`ImportError: cannot import name 'api_pb' from 'protobuf.wkt'`** or **`TypeError: MethodInfo.__init__() missing 1 required keyword-only argument: 'stream_type'`** -- SDK 1.3.1 and older do not work with connectrpc 0.13 or protobuf-py 0.7, which a fresh install picks. Upgrade the SDK. If you can't upgrade yet, add `connectrpc<0.13` and `protobuf-py<0.7` to your project's dependencies.

**`streaming request ends inside its first message`** on a unary call such as `update_quote` -- SDK 1.4.3 and older do not work with connectrpc 0.14, which a fresh install picks. Upgrade the SDK. If you can't upgrade yet, add `connectrpc<0.14` to your project's dependencies.
