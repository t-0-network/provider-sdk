using T0.ProviderSdk;
using T0.ProviderSdk.Api.Tzero.V1.Payment;
using T0.ProviderSdk.Api.Tzero.V1.PaymentIntent;
using T0.ProviderSdk.Crypto;
using T0.ProviderSdk.Network;

try
{
    MyProvider.Config.LoadEnv();
    var config = MyProvider.Config.FromEnvironment();
    var signer = Signer.FromHex(config.ProviderPrivateKey);
    Console.WriteLine($"Provider public key: {signer.GetPublicKeyHexPrefixed()}");

    // TODO: Step 1.2 Share the generated public key from .env with the T-0 team

    var clientOptions = new NetworkClientOptions { BaseUrl = config.TZeroEndpoint };

    var server = new T0ProviderServer(config, signer);
    // The handlers and hosted services below take these clients in their constructors.
    var networkClient = NetworkClient.Create(
        clientOptions, signer, invoker => new NetworkService.NetworkServiceClient(invoker));
    var paymentIntentClient = NetworkClient.Create(
        clientOptions, signer, invoker => new PaymentIntentService.PaymentIntentServiceClient(invoker));
    server.Services.AddSingleton(networkClient).AddSingleton(paymentIntentClient);
    server.MapService<MyProvider.Services.PaymentHandler>();
    server.AddHostedService<MyProvider.Services.QuotePublisher>();

    // TODO: Step 2.2 Deploy your integration and provide t-0 team with the base URL
    // TODO: Step 2.3 Test payment submission (see Services/SubmitPayment.cs)
    // TODO: Step 2.5 Ask t-0 team to submit a payment to test your PayOut endpoint
    // TODO: Step 2.6 (optional) Complete manual AML checks if your PayOut returns ManualAmlCheck
    // (see Services/CompleteManualAmlCheck.cs)

    // ──────────────────────────────────────────────────────────────
    // Payment Intent Flow — Phase 3
    //
    // Implement the role that applies to you. See the README for details.
    // ──────────────────────────────────────────────────────────────

    // Phase 3A — Pay-In Provider role. Comment out if you are only a beneficiary.
    server.MapService<MyProvider.Services.PaymentIntentPayInHandler>();
    // TODO: Step 3A.1 Replace with your own pay-in quote publishing logic
    server.AddHostedService<MyProvider.Services.PaymentIntentQuotePublisher>();

    // Phase 3B — Beneficiary Provider role. Comment out if you are only a pay-in provider.
    server.MapService<MyProvider.Services.PaymentIntentBeneficiaryHandler>();
    // TODO: Step 3B.2 Create a payment intent for a real end-user when they want to pay
    // (see Services/CreatePaymentIntent.cs)

    using var host = await server.StartAsync();
    Console.WriteLine($"Step 1.1: Provider server initialized on port {config.Port}");

    // TODO: Step 1.4 Verify that quotes for target currency are successfully received
    _ = MyProvider.Services.GetQuote.FetchAsync(networkClient);
    // Phase 3B — Beneficiary Provider role. Comment out if you are only a pay-in provider.
    // TODO: Step 3B.1 Check that indicative quotes are being returned
    _ = MyProvider.Services.GetPaymentIntentQuote.FetchAsync(paymentIntentClient);

    try
    {
        await host.WaitForShutdownAsync();
    }
    catch (Exception ex)
    {
        Console.Error.WriteLine($"Provider failed to shut down: {ex.Message}");
    }
}
catch (MyProvider.ConfigException ex)
{
    Console.Error.WriteLine($"ERROR: {ex.Message}");
    Console.Error.WriteLine(ex.Help);
    Environment.Exit(1);
}
catch (OperationCanceledException)
{
    // SIGINT/SIGTERM while the server was starting.
}
catch (Exception ex)
{
    Console.Error.WriteLine($"Provider failed to start: {ex.Message}");
    Environment.Exit(1);
}
