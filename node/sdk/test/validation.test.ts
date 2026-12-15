import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { createValidator, violationsToProto } from '@bufbuild/protovalidate';
import { Code, ConnectError } from '@connectrpc/connect';
import { DecimalSchema, Decimal } from '../src/common/gen/tzero/v1/common/common_pb.js';
import {
  UpdatePaymentResponseSchema,
  AppendLedgerEntriesRequestSchema,
  AppendLedgerEntriesRequest_TransactionSchema,
  AppendLedgerEntriesRequest_LedgerEntrySchema,
  AppendLedgerEntriesRequest_Transaction_PayoutSchema,
} from '../src/common/gen/tzero/v1/payment/provider_pb.js';
import { create } from '@bufbuild/protobuf';
import { createValidationInterceptor, createNetworkValidationInterceptor } from '../src/service/validate_response.js';
import { SDK_VERSION } from '../src/version.js';
import { unevaluableRuleSchema } from './unevaluable_rule.js';

const validator = createValidator();
// buf.validate.Violations, the detail of a refused request.
const [, ViolationsSchema] = violationsToProto([]);

describe('Response validation', () => {
  it('valid Decimal response passes', () => {
    const msg = create(DecimalSchema, { unscaled: 12345n, exponent: 2 });
    const result = validator.validate(DecimalSchema, msg);
    assert.equal(result.kind, 'valid');
  });

  it('invalid Decimal response fails - exponent too high', () => {
    const msg = create(DecimalSchema, { exponent: 100 });
    const result = validator.validate(DecimalSchema, msg);
    assert.equal(result.kind, 'invalid');
  });

  it('invalid Decimal response fails - exponent too low', () => {
    const msg = create(DecimalSchema, { exponent: -20 });
    const result = validator.validate(DecimalSchema, msg);
    assert.equal(result.kind, 'invalid');
  });

  it('boundary exponent values pass', () => {
    for (const exp of [-8, 0, 8]) {
      const msg = create(DecimalSchema, { exponent: exp });
      const result = validator.validate(DecimalSchema, msg);
      assert.equal(result.kind, 'valid', `exponent ${exp} should pass`);
    }
  });

  it('boundary exponent values fail', () => {
    for (const exp of [-9, 9]) {
      const msg = create(DecimalSchema, { exponent: exp });
      const result = validator.validate(DecimalSchema, msg);
      assert.equal(result.kind, 'invalid', `exponent ${exp} should fail`);
    }
  });

  it('empty response without constraints passes', () => {
    const msg = create(UpdatePaymentResponseSchema);
    const result = validator.validate(UpdatePaymentResponseSchema, msg);
    assert.equal(result.kind, 'valid');
  });
});

describe('Request validation', () => {
  it('valid AppendLedgerEntriesRequest passes', () => {
    const msg = create(AppendLedgerEntriesRequestSchema, {
      transactions: [
        create(AppendLedgerEntriesRequest_TransactionSchema, {
          transactionId: 1n,
          entries: [create(AppendLedgerEntriesRequest_LedgerEntrySchema)],
          transactionDetails: {
            case: 'payout',
            value: create(AppendLedgerEntriesRequest_Transaction_PayoutSchema, { paymentId: 1n }),
          },
        }),
      ],
    });
    const result = validator.validate(AppendLedgerEntriesRequestSchema, msg);
    assert.equal(result.kind, 'valid');
  });

  it('invalid AppendLedgerEntriesRequest fails - empty transactions', () => {
    const msg = create(AppendLedgerEntriesRequestSchema);
    const result = validator.validate(AppendLedgerEntriesRequestSchema, msg);
    assert.equal(result.kind, 'invalid');
  });

  it('valid Decimal request passes', () => {
    const msg = create(DecimalSchema, { unscaled: 100n, exponent: 2 });
    const result = validator.validate(DecimalSchema, msg);
    assert.equal(result.kind, 'valid');
  });

  it('invalid Decimal request fails', () => {
    const msg = create(DecimalSchema, { exponent: 100 });
    const result = validator.validate(DecimalSchema, msg);
    assert.equal(result.kind, 'invalid');
  });
});

// A unary request to test.Service/Test carrying message.
function makeReq(message: Decimal) {
  return {
    stream: false as const,
    service: { typeName: 'test.Service' },
    method: { name: 'Test', kind: 0, input: DecimalSchema, output: DecimalSchema, idempotency: undefined },
    header: new Headers(),
    contextValues: undefined,
    message,
  };
}

// A logger that records every error call.
function spyLogger() {
  const calls: Array<{ msg: string; fields?: Record<string, unknown> }> = [];
  return {
    logger: {
      error: (msg: string, fields?: Record<string, unknown>) => {
        calls.push({ msg, fields });
      },
    },
    calls,
  };
}

describe('Validation interceptor', () => {
  const interceptor = createValidationInterceptor();

  it('rejects invalid response with Code.Internal', async () => {
    const handler = interceptor((req: any) =>
      Promise.resolve({ stream: false, header: new Headers(), trailer: new Headers(), message: create(DecimalSchema, { exponent: 100 }) })
    );
    await assert.rejects(() => handler(makeReq(create(DecimalSchema, { exponent: 2 }))), (err: any) => {
      assert.ok(err instanceof ConnectError);
      assert.equal(err.code, Code.Internal);
      assert.match(err.message, /response validation failed/);
      return true;
    });
  });

  it('calls custom logger with structured fields on invalid response', async () => {
    const { logger, calls } = spyLogger();
    const customInterceptor = createValidationInterceptor(logger);
    const handler = customInterceptor((req: any) =>
      Promise.resolve({ stream: false, header: new Headers(), trailer: new Headers(), message: create(DecimalSchema, { exponent: 100 }) })
    );
    await assert.rejects(
      () => handler(makeReq(create(DecimalSchema, { exponent: 2 }))),
      (err: any) => {
        // Wire behavior preserved: still Code.Internal with same wording.
        assert.ok(err instanceof ConnectError);
        assert.equal(err.code, Code.Internal);
        assert.match(err.message, /response validation failed/);
        return true;
      },
    );
    assert.equal(calls.length, 1, 'logger.error should be called exactly once');
    assert.equal(calls[0].msg, 'response validation failed');
    const fields = calls[0].fields!;
    assert.equal(fields.rpc_method, 'test.Service/Test');
    assert.equal(fields.response_type, DecimalSchema.typeName);
    assert.ok(Array.isArray(fields.violations));
    const violations = fields.violations as Array<{ field: string; message: string; ruleId?: string }>;
    assert.ok(violations.length > 0, 'at least one violation reported');
    assert.ok(violations[0].ruleId !== undefined, 'ruleId present on violations');
  });

  it('custom logger is NOT called on valid response', async () => {
    const { logger, calls } = spyLogger();
    const customInterceptor = createValidationInterceptor(logger);
    const handler = customInterceptor((req: any) =>
      Promise.resolve({ stream: false, header: new Headers(), trailer: new Headers(), message: create(DecimalSchema, { exponent: 2 }) })
    );
    const resp = await handler(makeReq(create(DecimalSchema, { exponent: 2 })));
    assert.equal(resp.message.exponent, 2);
    assert.equal(calls.length, 0, 'logger.error should not be called on success');
  });

  it('passes valid response through', async () => {
    const handler = interceptor((req: any) =>
      Promise.resolve({ stream: false, header: new Headers(), trailer: new Headers(), message: create(DecimalSchema, { exponent: 2 }) })
    );
    const resp = await handler(makeReq(create(DecimalSchema, { exponent: 2 })));
    assert.equal(resp.message.exponent, 2);
  });

  it('rejects invalid request with Code.InvalidArgument', async () => {
    let called = false;
    const handler = interceptor((req: any) => {
      called = true;
      return Promise.resolve({ stream: false, header: new Headers(), trailer: new Headers(), message: create(DecimalSchema, { exponent: 2 }) });
    });
    await assert.rejects(() => handler(makeReq(create(DecimalSchema, { exponent: 100 }))), (err: any) => {
      assert.ok(err instanceof ConnectError);
      assert.equal(err.code, Code.InvalidArgument);
      const [detail, ...rest] = err.findDetails(ViolationsSchema);
      assert.equal(rest.length, 0);
      assert.equal(detail.violations.length, 1);
      assert.equal(detail.violations[0].field?.elements[0].fieldName, 'exponent');
      assert.equal(err.rawMessage, `request validation failed: exponent: ${detail.violations[0].message}`);
      return true;
    });
    assert.equal(called, false, 'next should not be called for invalid request');
  });

  it('checks each message of a request stream', async () => {
    const received: number[] = [];
    const handler = interceptor(async (req: any) => {
      for await (const message of req.message) {
        received.push(message.exponent);
      }
      return { stream: false, header: new Headers(), trailer: new Headers(), message: create(DecimalSchema) } as any;
    });
    async function* messages() {
      yield create(DecimalSchema, { exponent: 2 });
      yield create(DecimalSchema, { exponent: 100 });
    }
    await assert.rejects(() => handler({ ...makeReq(create(DecimalSchema)), stream: true, message: messages() } as any), (err: any) => {
      assert.ok(err instanceof ConnectError);
      assert.equal(err.code, Code.InvalidArgument);
      assert.match(err.rawMessage, /^request validation failed: exponent: /);
      return true;
    });
    assert.deepEqual(received, [2], 'the handler gets only the valid message');
  });

  it('rejects a request with a rule that cannot be evaluated with Code.InvalidArgument', async () => {
    let called = false;
    const handler = interceptor((req: any) => {
      called = true;
      return Promise.resolve({ stream: false, header: new Headers(), trailer: new Headers(), message: create(DecimalSchema) });
    });
    const schema = unevaluableRuleSchema();
    const message = create(schema);
    const result = validator.validate(schema, message);
    assert.equal(result.kind, 'error');
    const req = makeReq(message as unknown as Decimal);
    await assert.rejects(() => handler({ ...req, method: { ...req.method, input: schema } } as any), (err: any) => {
      assert.ok(err instanceof ConnectError);
      assert.equal(err.code, Code.InvalidArgument);
      assert.equal(err.rawMessage, `request validation error: ${result.error!.message}`);
      return true;
    });
    assert.equal(called, false, 'next should not be called');
  });
});

describe('createNetworkValidationInterceptor', () => {
  it('logs sdk_version from SDK_VERSION on response validation failure', async () => {
    const { logger, calls } = spyLogger();
    const netInterceptor = createNetworkValidationInterceptor(logger);
    const handler = netInterceptor((req: any) =>
      Promise.resolve({ stream: false, header: new Headers(), trailer: new Headers(), message: create(DecimalSchema, { exponent: 100 }) })
    );

    await assert.rejects(
      () => handler(makeReq(create(DecimalSchema, { exponent: 2 }))),
      (err: any) => {
        assert.ok(err instanceof ConnectError);
        assert.equal(err.code, Code.Internal);
        return true;
      },
    );
    assert.equal(calls.length, 1);
    assert.equal(calls[0].fields!.sdk_version, SDK_VERSION, 'sdk_version equals SDK_VERSION');
    const violations = calls[0].fields!.violations as Array<{ ruleId?: string }>;
    assert.ok(violations[0].ruleId !== undefined, 'ruleId present');
  });
});
