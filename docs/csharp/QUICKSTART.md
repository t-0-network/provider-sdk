# C# Provider SDK — Quick Start

## Create a New Provider

```bash
curl -fsSL https://github.com/t-0-network/provider-sdk/releases/latest/download/start.sh | sh -s -- --lang=csharp my-provider
cd my-provider
```

All flags and the install-only form: [`cli/README.md`](../../cli/README.md).

The initializer generates a complete project with:
- `.env` with auto-generated secp256k1 keypair
- `PaymentHandler.cs` with all gRPC methods stubbed
- `Config.cs`, which reads the environment into a `T0Config`
- `QuotePublisher.cs` for periodic quote publishing (on the starter's `QuotePublisherService`)
- `Dockerfile` for deployment

## Minimal Program.cs

```csharp
using T0.ProviderSdk;
using T0.ProviderSdk.Api.Tzero.V1.Payment;
using T0.ProviderSdk.Crypto;
using T0.ProviderSdk.Network;

MyProvider.Config.LoadEnv();
var config = MyProvider.Config.FromEnvironment();
var signer = Signer.FromHex(config.ProviderPrivateKey);

var server = new T0ProviderServer(config, signer);
// PaymentHandler and QuotePublisher take the client in their constructors.
server.Services.AddSingleton(NetworkClient.Create(
    new NetworkClientOptions { BaseUrl = config.TZeroEndpoint }, signer,
    invoker => new NetworkService.NetworkServiceClient(invoker)));
server.MapService<MyProvider.Services.PaymentHandler>();
// Prints the listening line. QuotePublisher waits for it before its first publish.
MyProvider.Listening.Port = config.Port;
server.AddHostedService<MyProvider.Listening>();
server.AddHostedService<MyProvider.Services.QuotePublisher>();
await server.RunAsync();
```

`NetworkClient.Create` takes the client of any generated service. `NetworkClientOptions` also sets `Timeout` (unary calls, default 30 s) and `StreamTimeout` (client and server streams, default 5 min), for methods without a timeout option in the proto; see [Streaming and timeouts](../../csharp/README.md#streaming-and-timeouts). `MapService` maps the handler of any generated service and reports the service in health.

## Environment Variables

The variables, their defaults and the startup errors: [Environment Variables in the starter README](../../csharp/starter/template/README.md#environment-variables).

## Integration Steps

The steps from quoting to payments and the payment intent flow: [Getting Started in the starter README](../../csharp/starter/template/README.md#getting-started).

## PaymentIntent Support

```csharp
server.Services.AddSingleton(NetworkClient.Create(
    new NetworkClientOptions { BaseUrl = config.TZeroEndpoint }, signer,
    invoker => new PaymentIntentService.PaymentIntentServiceClient(invoker)));

// Pay-in provider role
server.MapService<MyProvider.Services.PaymentIntentPayInHandler>();
// Beneficiary provider role
server.MapService<MyProvider.Services.PaymentIntentBeneficiaryHandler>();
```

## Testing Your Handler

A client takes a `SignFn` delegate, so a test can pass a plain lambda instead of a key:

```csharp
// In your test
SignFn fakeSigner = digest => (new byte[65], fakeUncompressedPublicKey);
```
