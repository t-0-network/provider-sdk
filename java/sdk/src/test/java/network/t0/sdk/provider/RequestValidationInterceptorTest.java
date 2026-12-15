package network.t0.sdk.provider;

import com.google.protobuf.DynamicMessage;
import com.google.protobuf.Message;
import io.grpc.Metadata;
import io.grpc.MethodDescriptor;
import io.grpc.ServerCall;
import io.grpc.ServerCallHandler;
import io.grpc.Status;
import io.grpc.protobuf.ProtoUtils;
import io.grpc.stub.ServerCalls;
import network.t0.sdk.proto.tzero.v1.common.Decimal;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

import java.util.ArrayList;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * A request that fails validation is refused with INVALID_ARGUMENT, once, and its handler does not
 * run. The handler is grpc's own unary one, which closes a call it gets no message for.
 */
class RequestValidationInterceptorTest {

    private final List<Message> served = new ArrayList<>();

    @Test
    @DisplayName("A request that breaks a rule is refused with its violations")
    void invalidRequest() {
        Call<Message> call = serve(Decimal.newBuilder().setExponent(100).build());

        assertRefused(call, "request validation failed: "
                + "exponent: must be greater than or equal to -8 and less than or equal to 8");
    }

    @Test
    @DisplayName("A request with a rule that cannot be evaluated is refused with the cause")
    void unevaluableRule() {
        Call<Message> call = serve(UnevaluableRuleMessage.message());

        assertRefused(call, "request validation error: " + UnevaluableRuleMessage.cause());
    }

    @Test
    @DisplayName("A predefined rule of the application's own protos applies with no configuration")
    void predefinedRule() {
        Call<Message> call = serve(PredefinedRuleMessage.message("abc"));

        assertRefused(call, "request validation failed: to: must start with 0x");
    }

    @Test
    @DisplayName("A valid request reaches the handler")
    void validRequest() {
        for (Message request : List.of(
                Decimal.newBuilder().setExponent(2).build(), PredefinedRuleMessage.message("0xabc"))) {
            served.clear();

            Call<Message> call = serve(request);

            assertThat(served).containsExactly(request);
            assertThat(call.closed).extracting(Status::getCode).containsExactly(Status.Code.OK);
        }
    }

    private void assertRefused(Call<Message> call, String description) {
        assertThat(served).isEmpty();
        assertThat(call.sent).isEmpty();
        assertThat(call.closed).hasSize(1);
        assertThat(call.closed.get(0).getCode()).isEqualTo(Status.Code.INVALID_ARGUMENT);
        assertThat(call.closed.get(0).getDescription()).isEqualTo(description);
    }

    /** A unary call with this request, delivered as grpc delivers it. */
    private Call<Message> serve(Message request) {
        ServerCallHandler<Message, Message> handler = ServerCalls.asyncUnaryCall((message, observer) -> {
            served.add(message);
            observer.onNext(message);
            observer.onCompleted();
        });
        Call<Message> call = new Call<>(MethodDescriptor.<Message, Message>newBuilder()
                .setType(MethodDescriptor.MethodType.UNARY)
                .setFullMethodName("t0.sdk.test.Service/Call")
                .setRequestMarshaller(ProtoUtils.marshaller(DynamicMessage.getDefaultInstance(request.getDescriptorForType())))
                .setResponseMarshaller(ProtoUtils.marshaller(DynamicMessage.getDefaultInstance(request.getDescriptorForType())))
                .build());
        ServerCall.Listener<Message> listener =
                new RequestValidationInterceptor().interceptCall(call, new Metadata(), handler);
        listener.onReady();
        listener.onMessage(request);
        listener.onHalfClose();
        listener.onComplete();
        return call;
    }

    /** Records what is sent and every close. */
    private static final class Call<T> extends ServerCall<T, T> {
        final List<T> sent = new ArrayList<>();
        final List<Status> closed = new ArrayList<>();
        private final MethodDescriptor<T, T> method;

        Call(MethodDescriptor<T, T> method) {
            this.method = method;
        }

        @Override public void request(int numMessages) {}
        @Override public void sendHeaders(Metadata headers) {}
        @Override public void sendMessage(T message) { sent.add(message); }
        @Override public void close(Status status, Metadata trailers) { closed.add(status); }
        @Override public boolean isCancelled() { return false; }
        @Override public MethodDescriptor<T, T> getMethodDescriptor() { return method; }
    }
}
