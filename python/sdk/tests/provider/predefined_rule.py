"""A message with a predefined rule that an application declares in its own protos: an extension of
buf.validate.StringRules, ``valid_address``, which requires the prefix ``0x``."""

from __future__ import annotations

# Import SDK first to ensure api/ is on sys.path (needed for buf.validate stubs)
import t0_provider_sdk  # noqa: F401

# isort: split
from buf.validate import validate_pb2
from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

_RULE_NUMBER = 100001


def _message_class() -> type:
    pool = descriptor_pool.Default()

    rule_file = descriptor_pb2.FileDescriptorProto(
        name="t0/sdk/test/predefined_rule.proto",
        package="t0.sdk.test",
        syntax="proto2",
        dependency=[validate_pb2.DESCRIPTOR.name],
    )
    extension = rule_file.extension.add(
        name="valid_address",
        number=_RULE_NUMBER,
        type=descriptor_pb2.FieldDescriptorProto.TYPE_BOOL,
        label=descriptor_pb2.FieldDescriptorProto.LABEL_OPTIONAL,
        extendee=".buf.validate.StringRules",
    )
    extension.options.Extensions[validate_pb2.predefined].cel.add(
        id="string.valid_address",
        expression="this.startsWith('0x') ? '' : 'must start with 0x'",
    )
    pool.Add(rule_file)
    valid_address = pool.FindExtensionByName("t0.sdk.test.valid_address")

    message_file = descriptor_pb2.FileDescriptorProto(
        name="t0/sdk/test/predefined_rule_message.proto",
        package="t0.sdk.test",
        syntax="proto3",
        dependency=[validate_pb2.DESCRIPTOR.name, rule_file.name],
    )
    field = message_file.message_type.add(name="PredefinedRule").field.add(
        name="to",
        number=1,
        type=descriptor_pb2.FieldDescriptorProto.TYPE_STRING,
        label=descriptor_pb2.FieldDescriptorProto.LABEL_OPTIONAL,
    )
    field.options.Extensions[validate_pb2.field].string.Extensions[valid_address] = True
    pool.Add(message_file)
    return message_factory.GetMessageClass(pool.FindMessageTypeByName("t0.sdk.test.PredefinedRule"))


PredefinedRule = _message_class()
