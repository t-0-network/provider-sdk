import { Code, ConnectError } from "@connectrpc/connect";
import type { Interceptor } from "@connectrpc/connect";
import { createValidator, violationsToProto, type Validator } from "@bufbuild/protovalidate";
import type { DescMessage, MessageShape, Registry } from "@bufbuild/protobuf";
import { fieldPathString } from "./field-path.js";
import type { Logger } from "./logger.js";
import { defaultLogger } from "./logger.js";
import { reportedVersion } from "../version.js";
import { REQUEST_INVALID, REQUEST_VALIDATION_ERROR, RESPONSE_INVALID, RESPONSE_VALIDATION_ERROR } from "./messages.js";

export type { Logger } from "./logger.js";

export interface ValidationInterceptorOptions {
  logger?: Logger;
  registry?: Registry;
  version?: string;
}

/**
 * Creates a ConnectRPC interceptor that validates requests and responses
 * against buf.validate proto annotations.
 *
 * An invalid request is refused with Code.InvalidArgument "request validation
 * failed: <field>: <message>[; …]" before the handler runs; an invalid response
 * returns Code.Internal "response validation failed: …".
 *
 * Pass a `registry` when your protos define custom predefined rules
 * (proto2 `extend buf.validate.*Rules`).
 */
export function createValidationInterceptor(loggerOrOptions?: Logger | ValidationInterceptorOptions): Interceptor {
  const opts: ValidationInterceptorOptions =
    loggerOrOptions && typeof (loggerOrOptions as Logger).error === "function"
      ? { logger: loggerOrOptions as Logger }
      : (loggerOrOptions as ValidationInterceptorOptions | undefined) ?? {};
  const logger = opts.logger ?? defaultLogger;
  const version = reportedVersion(opts.version);
  const validator = createValidator(opts.registry ? { registry: opts.registry } : undefined);

  return (next) => async (req) => {
    const check = (message: MessageShape<DescMessage>) => checkRequest(validator, req.method.input, message);
    if (!req.stream) {
      check(req.message);
    }
    const resp = await next(req.stream ? { ...req, message: checkEach(req.message, check) } : req);

    const schema = req.method.output as DescMessage;
    const msg = resp.message as MessageShape<DescMessage>;
    const result = validator.validate(schema, msg);
    if (result.kind === "invalid") {
      const violations = result.violations.map((v) => ({
        field: fieldPathString(v.field),
        message: v.message,
        ruleId: v.ruleId,
      }));
      const details = violations.map((v) => `${v.field}: ${v.message}`).join("; ");
      const fields: Record<string, unknown> = {
        rpc_method: `${req.service.typeName}/${req.method.name}`,
        response_type: schema.typeName,
        violations,
      };
      fields.sdk_version = version;
      logger.error("response validation failed", fields);
      throw new ConnectError(RESPONSE_INVALID(details), Code.Internal);
    }
    if (result.kind === "error") {
      const fields: Record<string, unknown> = {
        rpc_method: `${req.service.typeName}/${req.method.name}`,
        response_type: schema.typeName,
        error: result.error.message,
      };
      fields.sdk_version = version;
      logger.error("response validation error", fields);
      throw new ConnectError(RESPONSE_VALIDATION_ERROR(result.error.message), Code.Internal);
    }

    return resp;
  };
}

// The messages of a request stream, each checked before it is passed on.
async function* checkEach<T>(messages: AsyncIterable<T>, check: (message: T) => void): AsyncGenerator<T> {
  for await (const message of messages) {
    check(message);
    yield message;
  }
}

// Throws Code.InvalidArgument for a request that breaks its rules, with the violations as a
// buf.validate.Violations detail, or that has a rule protovalidate cannot evaluate.
function checkRequest(validator: Validator, schema: DescMessage, msg: MessageShape<DescMessage>): void {
  const result = validator.validate(schema, msg);
  if (result.kind === "invalid") {
    const violations = result.violations.map((v) => `${fieldPathString(v.field)}: ${v.message}`).join("; ");
    const [value, desc] = violationsToProto(result.violations);
    throw new ConnectError(REQUEST_INVALID(violations), Code.InvalidArgument, undefined, [{ desc, value }], result.error);
  }
  if (result.kind === "error") {
    throw new ConnectError(REQUEST_VALIDATION_ERROR(result.error.message), Code.InvalidArgument, undefined, undefined, result.error);
  }
}
