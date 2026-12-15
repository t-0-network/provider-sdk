import { strict as assert } from 'node:assert';
import { readdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { test } from 'node:test';
import type { DescEnum, DescMessage, DescService } from '@bufbuild/protobuf';

const privateKey = '0000000000000000000000000000000000000000000000000000000000000001';
const publicKey = '0x0479be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798483ada7726a3c4655da4fbfc0e1108a8fd17b448a68554199c47d08ffb10d4b8';

test('root and crypto package exports work from ESM and CommonJS builds', async () => {
  const esmRoot = await import('@t-0/provider-sdk');
  const esmCrypto = await import('@t-0/provider-sdk/crypto');
  const require = createRequire(import.meta.url);
  const cjsRoot = require('@t-0/provider-sdk');
  const cjsCrypto = require('@t-0/provider-sdk/crypto');

  for (const entrypoint of [esmRoot, esmCrypto, cjsRoot, cjsCrypto]) {
    assert.equal(typeof entrypoint.publicKeyFromPrivateKey, 'function');
    assert.equal(entrypoint.publicKeyFromPrivateKey(privateKey), publicKey);
    assert.equal(typeof entrypoint.newSignerFromHex, 'function');
    assert.equal('0x' + (await entrypoint.newSignerFromHex(privateKey)(Buffer.alloc(32, 1))).publicKey.toString('hex'), publicKey);
    // The server's own key and timestamp parsers are not public API.
    assert.equal(entrypoint.parsePublicKeyPoint, undefined);
    assert.equal(entrypoint.parseTimestamp, undefined);
  }
});

// The names of the services, messages and enums that a module exports.
function protoTypes(module: object): string[] {
  return (Object.values(module) as (DescService | DescMessage | DescEnum | undefined)[])
    .flatMap((value) => (value?.kind === 'service' || value?.kind === 'message' || value?.kind === 'enum' ? [value.typeName] : []));
}

// src/index.ts lists the generated files by hand, so a new proto file is easy to miss there. The files on disk are
// the list to compare with. They are read from src, because lib keeps the output of protos that are gone.
test('every generated service, message and enum is exported', async () => {
  const gen = new URL('../src/common/gen/', import.meta.url);
  const files = readdirSync(gen, { recursive: true, encoding: 'utf8' })
    .filter((file) => file.endsWith('_pb.ts') && !file.startsWith('buf'));
  const generated = (await Promise.all(files.map((file) => import(new URL(file, gen).href)))).flatMap(protoTypes);
  assert.ok(generated.includes('tzero.v1.payment.NetworkService'), 'the generated code was not found');

  const root = await import('@t-0/provider-sdk');
  const namespaces = Object.values(root).filter((value) => Object.prototype.toString.call(value) === '[object Module]');
  const exported = new Set([root, ...namespaces].flatMap(protoTypes));
  const missing = generated.filter((typeName) => !exported.has(typeName));
  assert.equal(missing.length, 0, `src/index.ts does not export:\n${missing.join('\n')}`);
});
