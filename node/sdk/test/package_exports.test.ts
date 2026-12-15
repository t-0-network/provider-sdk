import { strict as assert } from 'node:assert';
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

// src/index.ts lists the generated files by hand, so a message that moves or a new proto file is easy to miss there.
test('every type that the exported services and messages use is exported', async () => {
  const root: Record<string, unknown> = await import('@t-0/provider-sdk');
  const namespaces = Object.values(root).filter((value) => (value as object | null)?.[Symbol.toStringTag as never] === 'Module');
  const types = [root, ...(namespaces as Record<string, unknown>[])]
    .flatMap((module) => Object.values(module) as (DescMessage | DescEnum | DescService | undefined)[])
    .filter((value) => value?.typeName !== undefined) as (DescMessage | DescEnum | DescService)[];
  const exported = new Set(types.map((type) => type.typeName));
  assert.ok(namespaces.length > 0 && exported.has('tzero.v1.payment.NetworkService'));

  for (const type of types) {
    const used =
      type.kind === 'message' ? type.fields.map((field) => field.message ?? field.enum)
      : type.kind === 'service' ? type.methods.flatMap((method) => [method.input, method.output])
      : [];
    for (const dependency of used) {
      if (!dependency || dependency.file.proto.package === 'google.protobuf') continue;
      assert.ok(exported.has(dependency.typeName), `${type.typeName} uses ${dependency.typeName}, which is not exported`);
    }
  }
});
