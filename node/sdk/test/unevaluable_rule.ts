import { create, createFileRegistry, setExtension, type DescMessage } from '@bufbuild/protobuf';
import {
  FileDescriptorProtoSchema,
  FieldDescriptorProto_Label,
  FieldDescriptorProto_Type,
  MessageOptionsSchema,
} from '@bufbuild/protobuf/wkt';
import { MessageRulesSchema, file_buf_validate_validate, message as messageRules } from '../src/common/gen/buf/validate/validate_pb.js';

// A message whose rule protovalidate cannot evaluate: 100 / this.divisor divides by zero when
// divisor is 0.
export function unevaluableRuleSchema(): DescMessage {
  const options = create(MessageOptionsSchema);
  setExtension(options, messageRules, create(MessageRulesSchema, {
    cel: [{ id: 'divisor_divides', expression: '100 / this.divisor > 0' }],
  }));
  const file = create(FileDescriptorProtoSchema, {
    name: 't0/sdk/test/unevaluable_rule.proto',
    package: 't0.sdk.test',
    syntax: 'proto3',
    dependency: [file_buf_validate_validate.proto.name],
    messageType: [{
      name: 'UnevaluableRule',
      field: [{
        name: 'divisor',
        number: 1,
        type: FieldDescriptorProto_Type.INT64,
        label: FieldDescriptorProto_Label.OPTIONAL,
      }],
      options,
    }],
  });
  const dependencies = [file_buf_validate_validate, ...file_buf_validate_validate.dependencies];
  const registry = createFileRegistry(file, (name) => dependencies.find((f) => f.proto.name === name));
  return registry.getMessage('t0.sdk.test.UnevaluableRule')!;
}
