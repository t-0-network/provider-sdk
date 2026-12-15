# T-0 Provider SDK -- C#

C# SDK for building T-0 Network payment provider integrations. The SDK provides a gRPC-based framework with automatic secp256k1 cryptographic signing and verification for secure cross-border payment network communication.

## Prerequisites

- **.NET** 10.0 or later

## Quick Start

Scaffold a new provider project with one command:

```bash
curl -fsSL https://github.com/t-0-network/provider-sdk/releases/latest/download/start.sh | sh -s -- --lang=csharp my-provider
```

All flags and the install-only form: [cli/README.md](../cli/README.md). What `init` creates, and how to run, test, deploy and troubleshoot it: [starter template README](starter/template/README.md).

## Installation

To use the SDK directly, add the NuGet package:

```bash
dotnet add package T0.ProviderSdk
```

## Server

Register the clients, handlers and hosted services first, then start the server:

```csharp
var server = new T0ProviderServer(config, signer); // config is a T0Config, signer a Signer
server.Services.AddSingleton(client);              // handlers take it in their constructors
server.MapService<PaymentHandler>();               // the handler of any generated service
server.AddHostedService<QuotePublisher>();
await server.RunAsync();
```

`RunAsync` serves until the process is stopped. `StartAsync` returns the running host once the address is bound, for code that must run after that. The server verifies every request and answers the health check itself. A complete server: [`Program.cs` of the starter](starter/template/Program.cs).

## Streaming and timeouts

```csharp
var signer = Signer.FromHex(privateKeyHex);
var options = new NetworkClientOptions
{
    BaseUrl = NetworkClientOptions.DefaultBaseUrl, // required: the SDK sets no default
    Timeout = TimeSpan.FromSeconds(30),       // unary calls, the default
    StreamTimeout = TimeSpan.FromMinutes(5),  // client and server streams, whole call, the default
};

// Any generated gRPC client, for example PaymentIntentService.PaymentIntentServiceClient, the same way.
var client = NetworkClient.Create(options, signer, invoker => new NetworkService.NetworkServiceClient(invoker));

// A deadline on the call replaces the default, shorter or longer.
await client.UpdateQuoteAsync(request, deadline: DateTime.UtcNow.AddMinutes(1));
```

A call gets the timeout its method has in the proto (the `tzero.v1.common.timeout` option). The network answers within that time, so `Timeout` does not shorten or lengthen it. A method without the option gets the client's timeout: `Timeout` for a unary call, `StreamTimeout` for a stream. A deadline on the call replaces both, shorter or longer.

A client or server stream is signed over its first message and sent as soon as that message is written; bidirectional streams are refused. A timeout must be greater than zero and at most 2147483647 ms (`NetworkClientOptions.MaxTimeout`). The streaming rules shared by all SDKs: [`docs/STREAMING.md`](../docs/STREAMING.md).

## Custom signer

A client signs each request with a `SignFn`: it takes the 32-byte digest and returns the signature
and the 65-byte uncompressed public key it verifies against. `Signer.FromHex(privateKeyHex)`
converts to one, as above. To sign elsewhere, such as in an HSM or a KMS, pass your own:

```csharp
SignFn sign = digest =>
{
    byte[] signature = hsm.Sign(digest);   // 64 bytes r‖s, or 65 bytes r‖s‖v
    return (signature, hsm.PublicKey);     // 65 bytes, uncompressed (0x04 ‖ x ‖ y)
};
var client = NetworkClient.Create(options, sign, invoker => new NetworkService.NetworkServiceClient(invoker));
```

The client checks the output before it sends anything. A signature that is not 64 or 65 bytes, a
public key that is not 65 bytes uncompressed, or an exception from the signer fails the call with
Internal `signing the request failed: <message>`.

A test can pass a lambda too, so it needs no key.

`ISigner` is obsolete but still works: `Signer` implements it, the
server registers its signer as it, and every client factory and `SigningDelegatingHandler` take one
through obsolete overloads that sign with the same checks. New code passes a `SignFn` or a `Signer`.

## KYC files

`KycFiles.UploadFileAsync` and `KycFiles.DownloadFileAsync` run a `KycFileService` stream on a client the caller already built. They do not sign or retry. `UploadId` is sent as given.

`KycFileService` is served by the KYB API, not by the network, so the client needs the KYB base URL. By default T-0 registers the network key with the KYB API, and the client signs with it, as the network client does. The KYB API's base URL, key and signing: [`docs/KYB_API.md`](../docs/KYB_API.md).

```csharp
var signer = Signer.FromHex(privateKeyHex); // the network key
var kybUrl = "https://app-api.t-0.network";
var files = NetworkClient.Create(new NetworkClientOptions { BaseUrl = kybUrl }, signer,
    i => new KycFileService.KycFileServiceClient(i));
long fileId = await KycFiles.UploadFileAsync(files, new UploadFileRequest.Types.Metadata
{
    PayoutProviderId = pid, ClientId = cid, FileName = "passport.pdf",
}, await File.ReadAllBytesAsync(path));
var (metadata, data) = await KycFiles.DownloadFileAsync(files, new DownloadFileRequest { FileId = fileId });
```

A download holds up to twice the file in memory: the chunks and the joined bytes. A 50 MiB file can take 100 MiB. One transfer uses the stream timeout (5 minutes) unless the caller sets a longer `deadline` on the call, or a longer `StreamTimeout` on the client.
