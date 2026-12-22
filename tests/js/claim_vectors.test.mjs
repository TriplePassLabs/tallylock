// Spec 7.2: tests/vectors/claims/<case>/ holds one receipt file plus expected.json, written by the
// Python reference. Every expected.json field must come out the same from the browser verifier.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { toExpected } from './helpers/expected.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors', 'claims');

const cases = existsSync(ROOT)
  ? readdirSync(ROOT).filter((d) => statSync(join(ROOT, d)).isDirectory()).sort()
  : [];

let ran = 0;
let skipped = 0;

for (const name of cases) {
  test(`claim vector ${name}`, async (t) => {
    const dir = join(ROOT, name);
    const expected = JSON.parse(readFileSync(join(dir, 'expected.json'), 'utf8'));
    const file = join(dir, 'receipt.tallylock.json');
    if (!existsSync(file)) {
      // Export-only cases (claim_too_long at export) write no file.
      skipped++;
      t.skip('no receipt file in this case (export-only)');
      return;
    }
    const result = toExpected(await verifyReceiptBytes(new Uint8Array(readFileSync(file))));
    for (const k of Object.keys(expected)) assert.deepEqual(result[k], expected[k], `${name}: ${k}`);
    ran++;
  });
}

test('claim vector corpus summary', (t) => {
  const msg = `claim vectors: ${cases.length} found, ${ran} ran, ${skipped} skipped`;
  t.diagnostic(msg);
  console.log(msg);
});
