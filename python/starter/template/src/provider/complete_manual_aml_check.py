"""Complete a manual AML check for a payout.

Pay-Out Provider role — Step 2.6 (optional). If your pay_out handler returned
manual_aml_check instead of accepted (see handler/payment.py), run your AML
check out-of-band and report the outcome with this call. Pay out only after an
approved response, at the amounts it carries. An approval can still get
rejected: the payment failed and must not be paid out.
"""

from __future__ import annotations

import logging

from t0_provider_sdk.api.tzero.v1.payment.network_connect import NetworkServiceClient
from t0_provider_sdk.api.tzero.v1.payment.network_pb2 import CompleteManualAmlCheckRequest

logger = logging.getLogger(__name__)


async def complete_manual_aml_check(
    network_client: NetworkServiceClient,
    payment_id: int,
) -> None:
    try:
        response = await network_client.complete_manual_aml_check(
            CompleteManualAmlCheckRequest(
                payment_id=payment_id,
                approved=CompleteManualAmlCheckRequest.Approved(),
                # If your check failed, report a rejection instead:
                # rejected=CompleteManualAmlCheckRequest.Rejected(reason="AML check failed"),
            ),
        )

        if response.HasField("approved"):
            # Pay out at the amounts in this response, then report the outcome via finalize_payout.
            logger.info(
                "Manual AML check approved for payment %d: pay_out_amount=%s settlement_amount=%s "
                "pay_out_quote_id=%d pay_out_client_quote_id=%s",
                payment_id,
                response.approved.pay_out_amount,
                response.approved.settlement_amount,
                response.approved.pay_out_quote_id,
                response.approved.pay_out_client_quote_id,
            )
        elif response.HasField("rejected"):
            # The payment failed, even if you approved it — do NOT pay out. The reason tells why.
            logger.info("Payment %d failed, do not pay out: %s", payment_id, str(response.rejected).strip())
        else:
            logger.info("Unknown response type")
    except Exception as e:
        logger.error("Error completing manual AML check: %s", e)
