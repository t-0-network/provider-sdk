using T0.ProviderSdk.Api.Ivms101.V1.Ivms;
using T0.ProviderSdk.Api.Tzero.V1.Common;
using T0.ProviderSdk.Api.Tzero.V1.Payment;
using T0.ProviderSdk.Api.Tzero.V1.PaymentIntent;
using ProtoDecimal = T0.ProviderSdk.Api.Tzero.V1.Common.Decimal;

namespace T0.ProviderSdk.Tests;

/// <summary>
/// Requests that pass their buf.validate rules, for tests whose subject is what happens after the
/// server has validated the request.
/// </summary>
internal static class ValidRequests
{
    internal static PayoutRequest PayOut() => new()
    {
        PaymentId = 1,
        Currency = "EUR",
        ClientQuoteId = "quote-1",
        Amount = new ProtoDecimal { Unscaled = 1 },
        PayInProviderId = 1,
        PayoutRate = new PayoutRate { Rate = new ProtoDecimal { Unscaled = 1 }, Fix = new ProtoDecimal() },
        TravelRuleData = new PayoutRequest.Types.TravelRuleData
        {
            Originator = { Person() },
            Beneficiary = { Person() },
        },
    };

    internal static ApprovePaymentQuoteRequest ApprovePaymentQuotes() => new()
    {
        PaymentId = 1,
        PayOutQuoteId = 1,
        PayOutRate = new ProtoDecimal { Unscaled = 1 },
        PayOutAmount = new ProtoDecimal { Unscaled = 1 },
        SettlementAmount = new ProtoDecimal { Unscaled = 1 },
        PayOutFix = new ProtoDecimal(),
    };

    internal static GetPaymentDetailsRequest GetPaymentDetails() => new()
    {
        PaymentIntentId = 7,
        ConfirmationCode = "code-1",
        PaymentMethods = { PaymentMethodType.Sepa },
        Currency = "EUR",
        Amount = new ProtoDecimal { Unscaled = 1 },
        TravelRule = new GetPaymentDetailsRequest.Types.TravelRuleData
        {
            Beneficiary = { Person() },
            BeneficiaryProvider = LegalPerson(),
        },
        BeneficiaryProviderId = 1,
    };

    internal static PaymentIntentUpdateRequest PaymentIntentUpdate() => new()
    {
        PaymentIntentId = 7,
        FundsReceived = new PaymentIntentUpdateRequest.Types.FundsReceived
        {
            TransactionReference = "reference-1",
            TravelRuleData = new PaymentIntentUpdateRequest.Types.FundsReceived.Types.TravelRuleData
            {
                OriginatorProvider = LegalPerson(),
            },
            PayInProviderId = 1,
        },
    };

    private static LegalPerson LegalPerson() => new()
    {
        GeographicAddresses =
        {
            new Address { AddressType = AddressTypeCode.Bizz, AddressLine = { "Street 1" }, TownName = "Berlin", Country = "DE" },
        },
        Name = new LegalPersonName
        {
            NameIdentifiers =
            {
                new LegalPersonNameId
                {
                    LegalPersonName = "Provider Ltd",
                    LegalPersonNameIdentifierType = LegalPersonNameTypeCode.Legl,
                },
            },
        },
    };

    private static Person Person() => new()
    {
        NaturalPerson = new NaturalPerson
        {
            Name = new NaturalPersonName
            {
                NameIdentifiers =
                {
                    new NaturalPersonNameId
                    {
                        PrimaryIdentifier = "Doe",
                        NameIdentifierType = NaturalPersonNameTypeCode.Legl,
                    },
                },
            },
        },
    };
}
