// Shared conformance corpus: tests/vectors/receipt-file/<case>/ holds one
// receipt file plus expected.json. Passes vacuously while the corpus is absent.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { toExpected, proofsExpected } from './helpers/expected.mjs';
import { fakeNet } from './helpers/fake_net.mjs';
import { rootsOverride } from './helpers/vector_io.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors', 'receipt-file');

// The receipt file is the one non-expected.json file in the case directory.
// Prefer *.tallylock.json when there is more than one candidate.
export function findReceiptFile(dir) {
  const files = readdirSync(dir).filter((f) => !['expected.json', 'recipe.json', 'replies.json', 'request.json'].includes(f) && statSync(join(dir, f)).isFile());
  if (files.length <= 1) return files.length ? join(dir, files[0]) : null;
  const preferred = files.filter((f) => f.endsWith('.tallylock.json'));
  if (preferred.length === 1) return join(dir, preferred[0]);
  throw new Error(`${dir}: cannot tell which file is the receipt: ${files.join(', ')}`);
}

const cases = existsSync(ROOT)
  ? readdirSync(ROOT).filter((d) => statSync(join(ROOT, d)).isDirectory()).sort()
  : [];

let ran = 0;
let skipped = 0;

for (const name of cases) {
  test(`vector ${name}`, async (t) => {
    const dir = join(ROOT, name);
    const expected = JSON.parse(readFileSync(join(dir, 'expected.json'), 'utf8'));
    // recipe.json: {"base": CASE, "pad_spaces_to": N} = CASE's receipt bytes padded with spaces to N bytes.
    if (existsSync(join(dir, 'recipe.json'))) {
      const recipe = JSON.parse(readFileSync(join(dir, 'recipe.json'), 'utf8'));
      const base = readFileSync(findReceiptFile(join(ROOT, recipe.base)));
      const bytes = new Uint8Array(recipe.pad_spaces_to).fill(0x20);
      bytes.set(base);
      const result = toExpected(await verifyReceiptBytes(bytes));
      for (const k of Object.keys(expected)) assert.deepEqual(result[k], expected[k], `${name}: ${k}`);
      ran++;
      return;
    }
    const file = findReceiptFile(dir);
    if (file === null) {
      // Export-only cases (for example too_large at export) write no file.
      skipped++;
      t.skip('no receipt file in this case (export-only)');
      return;
    }
    const bytes = new Uint8Array(readFileSync(file));
    const roots = rootsOverride(dir);
    const result = toExpected(await verifyReceiptBytes(bytes, { roots }));
    if (expected.proofs_online !== undefined && existsSync(join(dir, 'replies.json'))) {
      const { now } = JSON.parse(readFileSync(join(dir, 'request.json'), 'utf8'));
      const net = fakeNet(JSON.parse(readFileSync(join(dir, 'replies.json'), 'utf8')), { now });
      result.proofs_online = proofsExpected(await verifyReceiptBytes(bytes, { roots, online: net.deps }));
      assert.deepEqual(net.unexpected, [], `${name}: requests with no recorded reply`);
    }
    for (const k of Object.keys(expected)) assert.deepEqual(result[k], expected[k], `${name}: ${k}`);
    ran++;
  });
}

test('vector corpus summary', (t) => {
  const msg = existsSync(ROOT)
    ? `receipt-file vectors: ${cases.length} cases found, ${ran} ran, ${skipped} export-only skipped`
    : `receipt-file vectors: corpus directory ${ROOT} is missing, 0 cases ran`;
  t.diagnostic(msg);
  console.log(msg);
});
