import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { secp256k1 } from '@noble/curves/secp256k1.js';
import { toJsonString, toBinary, create } from '@bufbuild/protobuf';
import { createValidator } from '@bufbuild/protovalidate';
import {
  computeDigest,
  rejectRequest,
} from '../src/index.js';
import { createRequestDecoder } from '../src/service/validate_response.js';
import { createRequestDecoder as createGenericDecoder } from '../src/crypto/index.js';
import { createRequestDecoder as createBaseDecoder } from '../src/common/crypto/decode.js';
import {
  HealthCheckRequestSchema,
  HealthCheckResponseSchema,
  HealthCheckResponse_ServingStatus,
} from '../src/common/health_pb.js';
import {
  DecimalSchema,
} from '../src/common/gen/tzero/v1/common/common_pb.js';
import { networkRegistry } from '../src/service/validate_response.js';
import { SDK_VERSION } from '../src/version.js';
import { unevaluableRuleSchema } from './unevaluable_rule.js';

function newKeypair() {
  const priv = Uint8Array.from(randomBytes(32));
  const pub = secp256k1.getPublicKey(priv, false);
  return {
    priv,
    publicKeyHex: '0x' + Buffer.from(pub).toString('hex'),
  };
}

function sign(body: Uint8Array, priv: Uint8Array) {
  const ts = Date.now();
  const digest = computeDigest(body, ts);
  const sig = secp256k1.sign(digest, priv, { prehash: false });
  const sigBytes = Buffer.from(sig).subarray(0, 64);
  return {
    'x-signature': '0x' + sigBytes.toString('hex'),
    'x-public-key': '0x' + Buffer.from(secp256k1.getPublicKey(priv, false)).toString('hex'),
    'x-signature-timestamp': String(ts),
  };
}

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

describe('createRequestDecoder (generic)', () => {
  it('decodes a JSON request and encodeResponse returns JSON', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const msg = create(HealthCheckRequestSchema, { service: 'test' });
    const jsonBody = new TextEncoder().encode(toJsonString(HealthCheckRequestSchema, msg));
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(HealthCheckRequestSchema, { body: jsonBody, headers });
    assert.equal(result.ok, true);
    if (!result.ok) return;
    assert.equal(result.format, 'json');
    assert.equal(result.request.service, 'test');

    const wire = result.encodeResponse(HealthCheckRequestSchema, msg);
    assert.equal(wire.status, 200);
    assert.equal(wire.headers['Content-Type'], 'application/json');
    assert.equal(typeof wire.body, 'string');
  });

  it('decodes a binary proto request and encodeResponse returns proto', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const msg = create(HealthCheckRequestSchema, { service: 'binary-test' });
    const protoBody = toBinary(HealthCheckRequestSchema, msg);
    const headers = { ...sign(protoBody, priv), 'content-type': 'application/proto' };

    const result = decode(HealthCheckRequestSchema, { body: protoBody, headers });
    assert.equal(result.ok, true);
    if (!result.ok) return;
    assert.equal(result.format, 'proto');
    assert.equal(result.request.service, 'binary-test');

    const wire = result.encodeResponse(HealthCheckRequestSchema, msg);
    assert.equal(wire.status, 200);
    assert.equal(wire.headers['Content-Type'], 'application/proto');
    assert.ok(wire.body instanceof Uint8Array);
  });

  it('accepts a request whose X-Public-Key is the compressed network key', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const protoBody = toBinary(HealthCheckRequestSchema, create(HealthCheckRequestSchema, { service: 'compressed' }));
    const headers = {
      ...sign(protoBody, priv),
      'x-public-key': '0x' + Buffer.from(secp256k1.getPublicKey(priv, true)).toString('hex'),
      'content-type': 'application/proto',
    };

    const result = decode(HealthCheckRequestSchema, { body: protoBody, headers });
    assert.equal(result.ok, true);
    if (!result.ok) return;
    assert.equal(result.request.service, 'compressed');
  });

  it('encodeResponse accepts a different schema than the request', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const reqMsg = create(HealthCheckRequestSchema, { service: 'test' });
    const jsonBody = new TextEncoder().encode(toJsonString(HealthCheckRequestSchema, reqMsg));
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(HealthCheckRequestSchema, { body: jsonBody, headers });
    assert.equal(result.ok, true);
    if (!result.ok) return;

    const respMsg = create(HealthCheckResponseSchema, {
      status: HealthCheckResponse_ServingStatus.SERVING,
    });
    const wire = result.encodeResponse(HealthCheckResponseSchema, respMsg);
    assert.equal(wire.status, 200);
    assert.equal(wire.headers['Content-Type'], 'application/json');
    const parsed = JSON.parse(wire.body as string);
    assert.equal(parsed.status, 'SERVING');
  });

  it('accepts fetch Headers object', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const msg = create(HealthCheckRequestSchema, { service: '' });
    const jsonBody = new TextEncoder().encode(toJsonString(HealthCheckRequestSchema, msg));
    const rawHeaders = sign(jsonBody, priv);
    const fetchHeaders = new Headers({
      ...rawHeaders,
      'content-type': 'application/json',
    });

    const result = decode(HealthCheckRequestSchema, { body: jsonBody, headers: fetchHeaders });
    assert.equal(result.ok, true);
  });

  it('accepts Node record with string[] values', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const msg = create(HealthCheckRequestSchema, { service: '' });
    const jsonBody = new TextEncoder().encode(toJsonString(HealthCheckRequestSchema, msg));
    const rawHeaders = sign(jsonBody, priv);
    const nodeHeaders: Record<string, string | string[]> = {
      ...rawHeaders,
      'content-type': ['application/json'],
    };

    const result = decode(HealthCheckRequestSchema, { body: jsonBody, headers: nodeHeaders });
    assert.equal(result.ok, true);
  });

  it('strips Content-Type parameters (charset)', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const msg = create(HealthCheckRequestSchema, { service: '' });
    const jsonBody = new TextEncoder().encode(toJsonString(HealthCheckRequestSchema, msg));
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json; charset=utf-8' };

    const result = decode(HealthCheckRequestSchema, { body: jsonBody, headers });
    assert.equal(result.ok, true);
    if (!result.ok) return;
    assert.equal(result.format, 'json');
  });

  it('verifies and decodes raw JSON bytes with unknown fields (raw-bytes regression)', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const rawJson = '{"service":"hello","unknownField":42}';
    const jsonBody = new TextEncoder().encode(rawJson);
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(HealthCheckRequestSchema, { body: jsonBody, headers });
    assert.equal(result.ok, true);
    if (!result.ok) return;
    assert.equal(result.request.service, 'hello');
  });

  it('handles mixed-case record keys', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const msg = create(HealthCheckRequestSchema, { service: '' });
    const jsonBody = new TextEncoder().encode(toJsonString(HealthCheckRequestSchema, msg));
    const rawHeaders = sign(jsonBody, priv);
    const mixedHeaders: Record<string, string> = {
      'X-Signature': rawHeaders['x-signature'],
      'X-Public-Key': rawHeaders['x-public-key'],
      'X-Signature-Timestamp': rawHeaders['x-signature-timestamp'],
      'Content-Type': 'application/json',
    };

    const result = decode(HealthCheckRequestSchema, { body: jsonBody, headers: mixedHeaders });
    assert.equal(result.ok, true);
  });

  it('rejects missing Content-Type with 415', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const body = new TextEncoder().encode('{}');
    const headers = sign(body, priv);

    const result = decode(HealthCheckRequestSchema, { body, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    assert.equal(result.error.status, 415);
  });

  it('rejects malformed binary body with 400', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const body = new Uint8Array([0xff, 0xff, 0xff, 0xff, 0xff]);
    const headers = { ...sign(body, priv), 'content-type': 'application/proto' };

    const result = decode(HealthCheckRequestSchema, { body, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    assert.equal(result.error.status, 400);
    const parsed = JSON.parse(result.error.body as string);
    assert.equal(parsed.code, 'invalid_argument');
  });

  it('rejects bad signature with same result as rejectRequest', () => {
    const { publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const body = new Uint8Array([1, 2, 3]);
    const headers = {
      'x-signature': '0x' + '00'.repeat(64),
      'x-public-key': publicKeyHex,
      'x-signature-timestamp': String(Date.now()),
      'content-type': 'application/json',
    };

    const result = decode(HealthCheckRequestSchema, { body, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    const expected = rejectRequest('signature_failed');
    assert.equal(result.error.status, expected.status);
  });

  it('rejects missing signature headers cleanly', () => {
    const { publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const body = new Uint8Array([1, 2, 3]);
    const headers = { 'content-type': 'application/json' };

    const result = decode(HealthCheckRequestSchema, { body, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    assert.ok(result.error.status === 400 || result.error.status === 401);
  });

  it('rejects a signed timestamp followed by other characters with invalid_timestamp', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const body = new TextEncoder().encode('{}');
    const signed = sign(body, priv);
    const headers = { ...signed, 'x-signature-timestamp': signed['x-signature-timestamp'] + 'abc', 'content-type': 'application/json' };

    const result = decode(HealthCheckRequestSchema, { body, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    assert.deepEqual(result.error, rejectRequest('invalid_timestamp'));
  });

  it('rejects unsupported Content-Type with 415', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const body = new TextEncoder().encode('hello');
    const headers = { ...sign(body, priv), 'content-type': 'text/plain' };

    const result = decode(HealthCheckRequestSchema, { body, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    assert.equal(result.error.status, 415);
  });

  it('rejects malformed body with 400', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const body = new TextEncoder().encode('not json {{{');
    const headers = { ...sign(body, priv), 'content-type': 'application/json' };

    const result = decode(HealthCheckRequestSchema, { body, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    assert.equal(result.error.status, 400);
    const parsed = JSON.parse(result.error.body as string);
    assert.equal(parsed.code, 'invalid_argument');
  });

  it('rejects contract-invalid request with 400 and violations', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({
      networkPublicKey: publicKeyHex,
      registry: networkRegistry,
    });

    const msg = create(DecimalSchema, { unscaled: BigInt(100), exponent: 99 });
    const jsonBody = new TextEncoder().encode(
      toJsonString(DecimalSchema, msg, { registry: networkRegistry }),
    );
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(DecimalSchema, { body: jsonBody, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    assert.equal(result.error.status, 400);
    const parsed = JSON.parse(result.error.body as string);
    assert.equal(parsed.code, 'invalid_argument');
    assert.ok(Array.isArray(parsed.violations));
    assert.ok(parsed.violations.length > 0);
  });

  it('encodeResponse returns 500 on invalid response with violations and log', () => {
    const { priv, publicKeyHex } = newKeypair();
    const { logger, calls } = spyLogger();
    const decode = createGenericDecoder({
      networkPublicKey: publicKeyHex,
      registry: networkRegistry,
      logger,
      version: '1.2.3',
    });

    const validMsg = create(DecimalSchema, { unscaled: BigInt(100), exponent: -2 });
    const jsonBody = new TextEncoder().encode(
      toJsonString(DecimalSchema, validMsg, { registry: networkRegistry }),
    );
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(DecimalSchema, { body: jsonBody, headers });
    if (!result.ok) {
      assert.fail('Expected decode to succeed for encodeResponse test');
    }

    const badResponse = create(DecimalSchema, { unscaled: BigInt(100), exponent: 99 });
    const wire = result.encodeResponse(DecimalSchema, badResponse);
    assert.equal(wire.status, 500);
    const parsed = JSON.parse(wire.body as string);
    assert.equal(parsed.code, 'internal');
    assert.match(parsed.message, /response validation failed:/);
    assert.ok(Array.isArray(parsed.violations));
    assert.ok(parsed.violations.length > 0);
    assert.ok(parsed.violations[0].field);
    assert.ok(parsed.violations[0].message);

    assert.ok(Array.isArray(wire.violations));
    assert.ok(wire.violations!.length > 0);
    assert.equal(wire.violations![0].field, parsed.violations[0].field);

    assert.equal(calls.length, 1, 'logger.error called once for response validation failure');
    assert.equal(calls[0].msg, 'response validation failed');
    const fields = calls[0].fields!;
    assert.equal(fields.response_type, DecimalSchema.typeName);
    assert.equal(fields.sdk_version, '1.2.3');
    assert.ok(Array.isArray(fields.violations));
    const logViolations = fields.violations as Array<{ field: string; message: string; ruleId?: string }>;
    assert.ok(logViolations.length > 0);
    assert.ok(logViolations[0].field);
    assert.ok(logViolations[0].message);
  });

  it('logger not called on valid round-trip', () => {
    const { priv, publicKeyHex } = newKeypair();
    const { logger, calls } = spyLogger();
    const decode = createGenericDecoder({
      networkPublicKey: publicKeyHex,
      logger,
    });

    const msg = create(HealthCheckRequestSchema, { service: 'test' });
    const jsonBody = new TextEncoder().encode(toJsonString(HealthCheckRequestSchema, msg));
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(HealthCheckRequestSchema, { body: jsonBody, headers });
    assert.equal(result.ok, true);
    if (!result.ok) return;

    const wire = result.encodeResponse(HealthCheckRequestSchema, msg);
    assert.equal(wire.status, 200);
    assert.equal(calls.length, 0, 'logger not called on success');
  });

  it('logger not called on request-validation 400', () => {
    const { priv, publicKeyHex } = newKeypair();
    const { logger, calls } = spyLogger();
    const decode = createGenericDecoder({
      networkPublicKey: publicKeyHex,
      registry: networkRegistry,
      logger,
    });

    const msg = create(DecimalSchema, { unscaled: BigInt(100), exponent: 99 });
    const jsonBody = new TextEncoder().encode(
      toJsonString(DecimalSchema, msg, { registry: networkRegistry }),
    );
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(DecimalSchema, { body: jsonBody, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    assert.equal(result.error.status, 400);
    assert.equal(calls.length, 0, 'logger not called on request validation failure');
  });

  it('a rule that cannot be evaluated is refused as the server refuses it, and not logged', () => {
    const { priv, publicKeyHex } = newKeypair();
    const { logger, calls } = spyLogger();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex, logger });
    const schema = unevaluableRuleSchema();
    const cause = createValidator().validate(schema, create(schema)).error!.message;
    const body = toBinary(schema, create(schema));

    const result = decode(schema, { body, headers: { ...sign(body, priv), 'content-type': 'application/proto' } });

    assert.equal(result.ok, false);
    if (result.ok) return;
    assert.equal(result.error.status, 400);
    assert.deepEqual(JSON.parse(result.error.body as string), {
      code: 'invalid_argument',
      message: `request validation error: ${cause}`,
    });
    assert.equal(calls.length, 0);
  });

  it('request-validation violations include ruleId', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({
      networkPublicKey: publicKeyHex,
      registry: networkRegistry,
    });

    const msg = create(DecimalSchema, { unscaled: BigInt(100), exponent: 99 });
    const jsonBody = new TextEncoder().encode(
      toJsonString(DecimalSchema, msg, { registry: networkRegistry }),
    );
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(DecimalSchema, { body: jsonBody, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    const parsed = JSON.parse(result.error.body as string);
    assert.ok(parsed.violations[0].ruleId !== undefined, 'ruleId present on request violations');
    assert.equal(parsed.code, 'invalid_argument');
    assert.equal(parsed.message, `request validation failed: exponent: ${parsed.violations[0].message}`);
  });

  it('logs SDK_VERSION as sdk_version when version is undefined or blank', () => {
    const { priv, publicKeyHex } = newKeypair();
    const { logger, calls } = spyLogger();
    const decode = createBaseDecoder({
      networkPublicKey: publicKeyHex,
      registry: networkRegistry,
      logger,
    });

    const validMsg = create(DecimalSchema, { unscaled: BigInt(100), exponent: -2 });
    const jsonBody = new TextEncoder().encode(
      toJsonString(DecimalSchema, validMsg, { registry: networkRegistry }),
    );
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(DecimalSchema, { body: jsonBody, headers });
    if (!result.ok) assert.fail('decode should succeed');

    const badResponse = create(DecimalSchema, { unscaled: BigInt(100), exponent: 99 });
    result.encodeResponse(DecimalSchema, badResponse);

    assert.equal(calls.length, 1);
    assert.equal(calls[0].fields!.sdk_version, SDK_VERSION, 'sdk_version defaults to SDK_VERSION');

    const decodeBlank = createBaseDecoder({ networkPublicKey: publicKeyHex, registry: networkRegistry, logger, version: ' ' });
    const blank = decodeBlank(DecimalSchema, { body: jsonBody, headers });
    if (!blank.ok) assert.fail('decode should succeed');
    blank.encodeResponse(DecimalSchema, badResponse);
    assert.equal(calls[1].fields!.sdk_version, SDK_VERSION, 'a blank version reports SDK_VERSION');
  });
});

describe('createRequestDecoder (network-preconfigured)', () => {
  it('decodes a network message with registry-aware validation', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createRequestDecoder({ networkPublicKey: publicKeyHex });

    const msg = create(DecimalSchema, { unscaled: BigInt(12345), exponent: -2 });
    const jsonBody = new TextEncoder().encode(
      toJsonString(DecimalSchema, msg, { registry: networkRegistry }),
    );
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(DecimalSchema, { body: jsonBody, headers });
    assert.equal(result.ok, true);
    if (!result.ok) return;
    assert.equal(result.request.unscaled, BigInt(12345));
    assert.equal(result.request.exponent, -2);
  });

  it('rejects contract-invalid network message with violations', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createRequestDecoder({ networkPublicKey: publicKeyHex });

    const msg = create(DecimalSchema, { unscaled: BigInt(100), exponent: 99 });
    const jsonBody = new TextEncoder().encode(
      toJsonString(DecimalSchema, msg, { registry: networkRegistry }),
    );
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(DecimalSchema, { body: jsonBody, headers });
    assert.equal(result.ok, false);
    if (result.ok) return;
    assert.equal(result.error.status, 400);
    const parsed = JSON.parse(result.error.body as string);
    assert.ok(parsed.violations.length > 0);
  });

  it('logger passes through and sdk_version defaults to SDK_VERSION', () => {
    const { priv, publicKeyHex } = newKeypair();
    const { logger, calls } = spyLogger();
    const decode = createRequestDecoder({ networkPublicKey: publicKeyHex, logger });

    const validMsg = create(DecimalSchema, { unscaled: BigInt(100), exponent: -2 });
    const jsonBody = new TextEncoder().encode(
      toJsonString(DecimalSchema, validMsg, { registry: networkRegistry }),
    );
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(DecimalSchema, { body: jsonBody, headers });
    if (!result.ok) assert.fail('decode should succeed');

    const badResponse = create(DecimalSchema, { unscaled: BigInt(100), exponent: 99 });
    const wire = result.encodeResponse(DecimalSchema, badResponse);
    assert.equal(wire.status, 500);

    assert.equal(calls.length, 1);
    assert.equal(calls[0].msg, 'response validation failed');
    assert.equal(calls[0].fields!.sdk_version, SDK_VERSION, 'sdk_version defaults to SDK_VERSION');
    assert.ok(Array.isArray(calls[0].fields!.violations));
  });
});

describe('createRequestDecoder (generic, from crypto subpath)', () => {
  it('decodes without network registry when imported from crypto', () => {
    const { priv, publicKeyHex } = newKeypair();
    const decode = createGenericDecoder({ networkPublicKey: publicKeyHex });

    const msg = create(HealthCheckRequestSchema, { service: 'generic' });
    const jsonBody = new TextEncoder().encode(toJsonString(HealthCheckRequestSchema, msg));
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(HealthCheckRequestSchema, { body: jsonBody, headers });
    assert.equal(result.ok, true);
    if (!result.ok) return;
    assert.equal(result.request.service, 'generic');
  });

  it('sdk_version defaults to SDK_VERSION from crypto subpath', () => {
    const { priv, publicKeyHex } = newKeypair();
    const { logger, calls } = spyLogger();
    const decode = createGenericDecoder({
      networkPublicKey: publicKeyHex,
      registry: networkRegistry,
      logger,
    });

    const validMsg = create(DecimalSchema, { unscaled: BigInt(100), exponent: -2 });
    const jsonBody = new TextEncoder().encode(
      toJsonString(DecimalSchema, validMsg, { registry: networkRegistry }),
    );
    const headers = { ...sign(jsonBody, priv), 'content-type': 'application/json' };

    const result = decode(DecimalSchema, { body: jsonBody, headers });
    if (!result.ok) assert.fail('decode should succeed');

    const badResponse = create(DecimalSchema, { unscaled: BigInt(100), exponent: 99 });
    result.encodeResponse(DecimalSchema, badResponse);

    assert.equal(calls.length, 1);
    assert.equal(calls[0].fields!.sdk_version, SDK_VERSION, 'crypto subpath also defaults sdk_version');
  });
});
