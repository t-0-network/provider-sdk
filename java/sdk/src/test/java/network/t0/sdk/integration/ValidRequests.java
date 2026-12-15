package network.t0.sdk.integration;

import network.t0.sdk.proto.ivms101.NaturalPerson;
import network.t0.sdk.proto.ivms101.NaturalPersonName;
import network.t0.sdk.proto.ivms101.NaturalPersonNameId;
import network.t0.sdk.proto.ivms101.NaturalPersonNameTypeCode;
import network.t0.sdk.proto.ivms101.Person;
import network.t0.sdk.proto.tzero.v1.common.Decimal;
import network.t0.sdk.proto.tzero.v1.payment.AppendLedgerEntriesRequest;
import network.t0.sdk.proto.tzero.v1.payment.ApprovePaymentQuoteRequest;
import network.t0.sdk.proto.tzero.v1.payment.PayoutRate;
import network.t0.sdk.proto.tzero.v1.payment.PayoutRequest;
import network.t0.sdk.proto.tzero.v1.payment.UpdateLimitRequest;
import network.t0.sdk.proto.tzero.v1.payment.UpdatePaymentRequest;

/**
 * ProviderService requests that pass their buf.validate rules, for tests whose subject is what
 * happens after the server has validated the request.
 */
final class ValidRequests {

    private static final Decimal ONE = Decimal.newBuilder().setUnscaled(1).build();
    private static final Decimal ZERO = Decimal.getDefaultInstance();

    private ValidRequests() {}

    static PayoutRequest payOut() {
        return PayoutRequest.newBuilder()
                .setPaymentId(1)
                .setCurrency("USD")
                .setClientQuoteId("quote-1")
                .setAmount(ONE)
                .setPayInProviderId(42)
                .setPayoutRate(PayoutRate.newBuilder().setRate(ONE).setFix(ZERO))
                .setTravelRuleData(PayoutRequest.TravelRuleData.newBuilder()
                        .addOriginator(person())
                        .addBeneficiary(person()))
                .build();
    }

    static UpdatePaymentRequest updatePayment() {
        return UpdatePaymentRequest.newBuilder()
                .setPaymentId(1)
                .setPaymentClientId("payment-1")
                .setFailed(UpdatePaymentRequest.Failed.getDefaultInstance())
                .build();
    }

    static UpdateLimitRequest updateLimit() {
        return UpdateLimitRequest.newBuilder().addLimits(limit(1)).build();
    }

    static UpdateLimitRequest.Limit limit(int counterpartId) {
        return UpdateLimitRequest.Limit.newBuilder()
                .setVersion(1)
                .setCounterpartId(counterpartId)
                .setPayoutLimit(ZERO)
                .setCreditLimit(ZERO)
                .setCreditUsage(ZERO)
                .setReserve(ZERO)
                .build();
    }

    static AppendLedgerEntriesRequest appendLedgerEntries() {
        return AppendLedgerEntriesRequest.newBuilder()
                .addTransactions(AppendLedgerEntriesRequest.Transaction.newBuilder()
                        .setTransactionId(1)
                        .addEntries(AppendLedgerEntriesRequest.LedgerEntry.getDefaultInstance())
                        .setPayout(AppendLedgerEntriesRequest.Transaction.Payout.newBuilder().setPaymentId(1)))
                .build();
    }

    static ApprovePaymentQuoteRequest approvePaymentQuotes() {
        return ApprovePaymentQuoteRequest.newBuilder()
                .setPaymentId(1)
                .setPayOutQuoteId(1)
                .setPayOutRate(ONE)
                .setPayOutAmount(ONE)
                .setSettlementAmount(ONE)
                .setPayOutFix(ZERO)
                .build();
    }

    private static Person person() {
        return Person.newBuilder()
                .setNaturalPerson(NaturalPerson.newBuilder()
                        .setName(NaturalPersonName.newBuilder()
                                .addNameIdentifiers(NaturalPersonNameId.newBuilder()
                                        .setPrimaryIdentifier("Doe")
                                        .setNameIdentifierType(
                                                NaturalPersonNameTypeCode.NATURAL_PERSON_NAME_TYPE_CODE_LEGL))))
                .build();
    }
}
