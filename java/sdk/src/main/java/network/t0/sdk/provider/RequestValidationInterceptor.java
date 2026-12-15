package network.t0.sdk.provider;

import build.buf.protovalidate.ValidationResult;
import build.buf.protovalidate.exceptions.ValidationException;
import com.google.protobuf.Message;
import io.grpc.ForwardingServerCallListener;
import io.grpc.Metadata;
import io.grpc.ServerCall;
import io.grpc.ServerCallHandler;
import io.grpc.ServerInterceptor;
import io.grpc.Status;
import network.t0.sdk.common.Messages;
import network.t0.sdk.common.ValidationUtils;

/**
 * gRPC server interceptor that validates incoming requests against buf.validate proto annotations.
 *
 * <p>A request that breaks a rule is refused with {@link Status#INVALID_ARGUMENT}
 * {@code "request validation failed: <violations>"}, and one with a rule {@code protovalidate} cannot
 * evaluate with {@link Status#INVALID_ARGUMENT} {@code "request validation error: <cause>"}. The
 * handler does not run in either case.
 *
 * <p>The validator is the one of {@link ResponseValidationInterceptor} and {@link Validate}
 * ({@link Validators#shared()}).
 */
final class RequestValidationInterceptor implements ServerInterceptor {

    @Override
    public <ReqT, RespT> ServerCall.Listener<ReqT> interceptCall(
            ServerCall<ReqT, RespT> call,
            Metadata headers,
            ServerCallHandler<ReqT, RespT> next) {
        ServerCall.Listener<ReqT> delegate = next.startCall(call, headers);
        return new ForwardingServerCallListener.SimpleForwardingServerCallListener<>(delegate) {
            // Set once the request is refused and the call closed. The handler then gets neither the
            // message nor the half-close: without a message, a half-close makes it close the call again.
            private boolean refused;

            @Override
            public void onMessage(ReqT message) {
                if (refused) {
                    return;
                }
                String refusal = message instanceof Message protoMessage ? refusal(protoMessage) : null;
                if (refusal != null) {
                    refused = true;
                    call.close(Status.INVALID_ARGUMENT.withDescription(refusal), new Metadata());
                    return;
                }
                super.onMessage(message);
            }

            @Override
            public void onHalfClose() {
                if (!refused) {
                    super.onHalfClose();
                }
            }
        };
    }

    /** Why {@code request} is refused, or {@code null} when it is valid. */
    private static String refusal(Message request) {
        try {
            ValidationResult result = Validators.shared().validate(request);
            return result.isSuccess()
                    ? null
                    : String.format(Messages.REQUEST_INVALID, ValidationUtils.formatViolations(result));
        } catch (ValidationException e) {
            return String.format(Messages.REQUEST_VALIDATION_ERROR, e.getMessage());
        }
    }
}
