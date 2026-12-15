package network.t0.sdk.provider;

import build.buf.validate.FieldRules;
import build.buf.validate.PredefinedRules;
import build.buf.validate.Rule;
import build.buf.validate.StringRules;
import build.buf.validate.ValidateProto;
import com.google.protobuf.DescriptorProtos.DescriptorProto;
import com.google.protobuf.DescriptorProtos.FieldDescriptorProto;
import com.google.protobuf.DescriptorProtos.FieldOptions;
import com.google.protobuf.DescriptorProtos.FileDescriptorProto;
import com.google.protobuf.Descriptors.Descriptor;
import com.google.protobuf.Descriptors.DescriptorValidationException;
import com.google.protobuf.Descriptors.FieldDescriptor;
import com.google.protobuf.Descriptors.FileDescriptor;
import com.google.protobuf.DynamicMessage;
import com.google.protobuf.Message;

/**
 * A message with a predefined rule that an application declares in its own protos: an extension of
 * {@code buf.validate.StringRules}, {@code valid_address}, which requires the prefix {@code 0x}.
 */
final class PredefinedRuleMessage {

    private static final Descriptor DESCRIPTOR = buildDescriptor();

    private PredefinedRuleMessage() {}

    /** @return a message whose field {@code to}, the one with the rule, is {@code to} */
    static Message message(String to) {
        return DynamicMessage.newBuilder(DESCRIPTOR)
                .setField(DESCRIPTOR.findFieldByName("to"), to)
                .build();
    }

    private static Descriptor buildDescriptor() {
        FileDescriptorProto ruleFile = FileDescriptorProto.newBuilder()
                .setName("t0/sdk/test/predefined_rule.proto")
                .setPackage("t0.sdk.test")
                .setSyntax("proto2")
                .addDependency(ValidateProto.getDescriptor().getName())
                .addExtension(FieldDescriptorProto.newBuilder()
                        .setName("valid_address")
                        .setNumber(100001)
                        .setType(FieldDescriptorProto.Type.TYPE_BOOL)
                        .setLabel(FieldDescriptorProto.Label.LABEL_OPTIONAL)
                        .setExtendee(".buf.validate.StringRules")
                        .setOptions(FieldOptions.newBuilder()
                                .setExtension(ValidateProto.predefined, PredefinedRules.newBuilder()
                                        .addCel(Rule.newBuilder()
                                                .setId("string.valid_address")
                                                .setExpression("this.startsWith('0x') ? '' : 'must start with 0x'"))
                                        .build())))
                .build();
        try {
            FileDescriptor rules = FileDescriptor.buildFrom(
                    ruleFile, new FileDescriptor[] {ValidateProto.getDescriptor()});
            FieldDescriptor validAddress = rules.findExtensionByName("valid_address");
            FileDescriptorProto messageFile = FileDescriptorProto.newBuilder()
                    .setName("t0/sdk/test/predefined_rule_message.proto")
                    .setPackage("t0.sdk.test")
                    .setSyntax("proto3")
                    .addDependency(ValidateProto.getDescriptor().getName())
                    .addDependency(rules.getName())
                    .addMessageType(DescriptorProto.newBuilder()
                            .setName("PredefinedRule")
                            .addField(FieldDescriptorProto.newBuilder()
                                    .setName("to")
                                    .setNumber(1)
                                    .setType(FieldDescriptorProto.Type.TYPE_STRING)
                                    .setLabel(FieldDescriptorProto.Label.LABEL_OPTIONAL)
                                    .setOptions(FieldOptions.newBuilder()
                                            .setExtension(ValidateProto.field, FieldRules.newBuilder()
                                                    .setString(StringRules.newBuilder().setField(validAddress, true))
                                                    .build()))))
                    .build();
            return FileDescriptor.buildFrom(messageFile, new FileDescriptor[] {ValidateProto.getDescriptor(), rules})
                    .findMessageTypeByName("PredefinedRule");
        } catch (DescriptorValidationException e) {
            throw new IllegalStateException(e);
        }
    }
}
