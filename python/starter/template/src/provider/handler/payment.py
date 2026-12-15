"""Provider service implementation.

Implements all ProviderService RPC methods. Each method returns an empty
response with TODO comments indicating what to implement.

Please refer to docs, proto definition comments, or source code comments
to understand the purpose of each function.
"""

from __future__ import annotations

import logging

from connectrpc.request import RequestContext
from t0_provider_sdk import validate
from t0_provider_sdk.api.tzero.v1.common.payment_receipt_pb2 import PaymentReceipt
from t0_provider_sdk.api.tzero.v1.payment.network_connect import NetworkServiceClient
from t0_provider_sdk.api.tzero.v1.payment.network_pb2 import FinalizePayoutRequest
from t0_provider_sdk.api.tzero.v1.payment.provider_pb2 import (
    AppendLedgerEntriesRequest,
    AppendLedgerEntriesResponse,
    ApprovePaymentQuoteRequest,
    ApprovePaymentQuoteResponse,
    PayoutRequest,
    PayoutResponse,
    UpdateLimitRequest,
    UpdateLimitResponse,
    UpdatePaymentRequest,
    UpdatePaymentResponse,
)

logger = logging.getLogger(__name__)


class ProviderServiceImplementation:
    """Implements the ProviderService protocol from the generated ConnectRPC code."""

    def __init__(self, network_client: NetworkServiceClient) -> None:
        self._network_client = network_client

    # TODO: Step 2.1 implement how you handle updates of payment initiated by you
    async def update_payment(
        self, request: UpdatePaymentRequest, ctx: RequestContext[UpdatePaymentRequest, UpdatePaymentResponse]
    ) -> UpdatePaymentResponse:
        return UpdatePaymentResponse()

    # TODO: Step 2.4 implement how you do payouts (payments initiated by your counterparts)
    async def pay_out(
        self, request: PayoutRequest, ctx: RequestContext[PayoutRequest, PayoutResponse]
    ) -> PayoutResponse:
        # optional: if this payout requires a manual AML check on your side, return
        # PayoutResponse(manual_aml_check=PayoutResponse.ManualAmlCheck()) here, before making the
        # payout, and report the check outcome later via complete_manual_aml_check.py. Do not
        # finalize on this path — pay out only after that call answers approved.

        # TODO: FinalizePayout should be called when your system notifies
        # that payout has been made successfully
        try:
            await self._network_client.finalize_payout(
                FinalizePayoutRequest(
                    payment_id=request.payment_id,
                    success=FinalizePayoutRequest.Success(
                        receipt=PaymentReceipt(
                            sepa=PaymentReceipt.Sepa(
                                banking_transaction_reference_id="123456",
                            ),
                        ),
                    ),
                ),
            )
        except Exception as e:
            logger.error("Error finalizing payout: %s", e)
            raise

        # optional: if your provider has multiple legal entities, set legal_entity_id
        response = PayoutResponse()
        response.accepted.CopyFrom(PayoutResponse.Accepted())
        return validate(response)

    async def update_limit(
        self, request: UpdateLimitRequest, ctx: RequestContext[UpdateLimitRequest, UpdateLimitResponse]
    ) -> UpdateLimitResponse:
        # TODO: optionally implement handling of the notifications about
        # updates on your limits and limits usage
        return UpdateLimitResponse()

    async def append_ledger_entries(
        self,
        request: AppendLedgerEntriesRequest,
        ctx: RequestContext[AppendLedgerEntriesRequest, AppendLedgerEntriesResponse],
    ) -> AppendLedgerEntriesResponse:
        # TODO: optionally implement handling of the notifications about
        # new ledger transactions and new ledger entries
        return AppendLedgerEntriesResponse()

    async def approve_payment_quotes(
        self,
        request: ApprovePaymentQuoteRequest,
        ctx: RequestContext[ApprovePaymentQuoteRequest, ApprovePaymentQuoteResponse],
    ) -> ApprovePaymentQuoteResponse:
        # TODO: this is the endpoint to have a last look at quote
        # and approve after AML check is done.
        # The request includes pay_out_fix — the fixed charge in USD for this payout.
        # Consider it alongside pay_out_rate and pay_out_amount when deciding to accept.
        return ApprovePaymentQuoteResponse(accepted=ApprovePaymentQuoteResponse.Accepted())
