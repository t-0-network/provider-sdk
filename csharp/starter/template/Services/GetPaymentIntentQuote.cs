using T0.ProviderSdk.Api.Tzero.V1.PaymentIntent;
using Decimal = T0.ProviderSdk.Api.Tzero.V1.Common.Decimal;

namespace MyProvider.Services;

// Beneficiary Provider role — Step 3B.1. Fetches indicative pay-in quotes for a currency and amount,
// to check the available rates before you create a payment intent. The settlement rate is set when
// the pay-in provider confirms funds received.
public static class GetPaymentIntentQuote
{
    public static async Task FetchAsync(PaymentIntentService.PaymentIntentServiceClient client)
    {
        try
        {
            var response = await client.GetQuoteAsync(new GetQuoteRequest
            {
                Currency = "EUR",
                Amount = new Decimal { Unscaled = 500, Exponent = 0 } // 500 EUR
            });

            switch (response.ResultCase)
            {
                case GetQuoteResponse.ResultOneofCase.Success:
                    Console.WriteLine($"Step 3B.1: Got {response.Success.BestQuotes.Count} best pay-in quotes and {response.Success.AllQuotes.Count} total quotes");
                    break;
                case GetQuoteResponse.ResultOneofCase.QuoteNotFound:
                    Console.WriteLine("No pay-in quotes available for this currency and amount");
                    break;
                default:
                    Console.WriteLine("Unknown result type");
                    break;
            }
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"Error getting payment intent quote: {ex.Message}");
        }
    }
}
