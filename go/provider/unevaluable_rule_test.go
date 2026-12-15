package provider

import (
	"testing"

	"buf.build/gen/go/bufbuild/protovalidate/protocolbuffers/go/buf/validate"
	"github.com/stretchr/testify/require"
	"google.golang.org/protobuf/proto"
	"google.golang.org/protobuf/reflect/protodesc"
	"google.golang.org/protobuf/reflect/protoregistry"
	"google.golang.org/protobuf/types/descriptorpb"
	"google.golang.org/protobuf/types/dynamicpb"
)

// unevaluableRule is a message with a protovalidate rule that cannot be
// evaluated: its message-level CEL rule `100 / this.divisor > 0` divides by
// zero when divisor is 0.
func unevaluableRule(t *testing.T) *dynamicpb.Message {
	t.Helper()
	options := &descriptorpb.MessageOptions{}
	proto.SetExtension(options, validate.E_Message, &validate.MessageRules{
		Cel: []*validate.Rule{{Id: proto.String("divisor_divides"), Expression: proto.String("100 / this.divisor > 0")}},
	})
	file, err := protodesc.NewFile(&descriptorpb.FileDescriptorProto{
		Name:       proto.String("t0/sdk/test/unevaluable_rule.proto"),
		Package:    proto.String("t0.sdk.test"),
		Syntax:     proto.String("proto3"),
		Dependency: []string{validate.File_buf_validate_validate_proto.Path()},
		MessageType: []*descriptorpb.DescriptorProto{{
			Name: proto.String("UnevaluableRule"),
			Field: []*descriptorpb.FieldDescriptorProto{{
				Name:     proto.String("divisor"),
				JsonName: proto.String("divisor"),
				Number:   proto.Int32(1),
				Type:     descriptorpb.FieldDescriptorProto_TYPE_INT64.Enum(),
				Label:    descriptorpb.FieldDescriptorProto_LABEL_OPTIONAL.Enum(),
			}},
			Options: options,
		}},
	}, protoregistry.GlobalFiles)
	require.NoError(t, err)
	return dynamicpb.NewMessage(file.Messages().ByName("UnevaluableRule"))
}
