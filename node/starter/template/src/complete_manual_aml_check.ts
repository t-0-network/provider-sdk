import {type Client, CompleteManualAmlCheckResponse_Rejected_Reason, NetworkService} from "@t-0/provider-sdk";
import {decimalToString} from "./lib.js";

export default async function completeManualAmlCheck(
    networkClient: Client<typeof NetworkService>,
    paymentId: bigint,
): Promise<void> {
  // Pay-Out Provider role — Step 2.6 (optional). If your payOut handler returned
  // manualAmlCheck instead of accepted (see ./service.ts), run your AML check
  // out-of-band and report the outcome with this call.
  try {
    const response = await networkClient.completeManualAmlCheck({
      paymentId,
      result: {case: 'approved', value: {}},
      // If your check failed, report a rejection instead:
      // result: {case: 'rejected', value: {reason: 'AML check failed'}},
    })

    switch (response.result.case) {
      case 'approved': {
        const approved = response.result.value;
        // Pay out at the amounts in this response, then report the outcome via finalizePayout.
        const payOutAmount = approved.payOutAmount === undefined ? "not provided" : decimalToString(approved.payOutAmount);
        const settlementAmount = approved.settlementAmount === undefined ? "not provided" : decimalToString(approved.settlementAmount);
        console.log(`Manual AML check approved for payment ${paymentId}: quoteId=${approved.payOutQuoteId}, clientQuoteId=${approved.payOutClientQuoteId}, payOutAmount=${payOutAmount}, settlementAmount=${settlementAmount}`)
        break;
      }
      case 'rejected': {
        // The payment failed, even if you approved it — do NOT pay out. The reason tells why.
        const reason = response.result.value.reason;
        console.log(`Payment ${paymentId} failed, do not pay out: ${CompleteManualAmlCheckResponse_Rejected_Reason[reason] ?? reason}`)
        break;
      }
      default:
        console.error("unexpected result type")
    }
  } catch (error) {
    // A failed call is logged, and the provider keeps serving.
    console.error(`Error completing manual AML check: ${error instanceof Error ? error.message : String(error)}`)
  }
}
