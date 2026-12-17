// Shared conformance corpus: tests/vectors/receipt-file/<case>/ holds one
// receipt file plus expected.json. Passes vacuously while the corpus is absent.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { verifyReceiptBytes, toExpected, proofsExpected } from '../../web/verify/verify.js';
import { fakeNet } from './helpers/fake_net.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors', 'receipt-file');

// 1A cases whose result 1B changes on purpose (spec 1B 8.5). While expected.json still holds
// the 1A value, the case checks the 1B result instead and says so.
const CHANGED_IN_1B = {
  'invalid-outputs-not-null': (e) => e.stage === 18 && e.reason === 'unsupported',
};

// Optional roots/*.der replace the pinned roots, in file-name order (spec 1B 8.1).
export function rootsOverride(dir) {
  const d = join(dir, 'roots');
  if (!existsSync(d)) return undefined;
  return readdirSync(d).filter((f) => f.endsWith('.der')).sort().map((f) => ({ name: f, der: new Uint8Array(readFileSync(join(d, f))) }));
}

// The receipt file is the one non-expected.json file in the case directory.
// Prefer *.tallylock.json when there is more than one candidate.
export function findReceiptFile(dir) {
  const files = readdirSync(dir).filter((f) => !['expected.json', 'recipe.json', 'replies.json'].includes(f) && statSync(join(dir, f)).isFile());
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
    if (CHANGED_IN_1B[name] && CHANGED_IN_1B[name](expected)) {
      assert.deepEqual([result.stage, result.reason, result.exit_code], [18, 'artifact_mismatch', 2]);
      t.diagnostic(`${name}: expected.json still holds the 1A result; checked the 1B result instead`);
      ran++;
      return;
    }
    if (expected.proofs_online !== undefined && existsSync(join(dir, 'replies.json'))) {
      const net = fakeNet(JSON.parse(readFileSync(join(dir, 'replies.json'), 'utf8')));
      result.proofs_online = proofsExpected(await verifyReceiptBytes(bytes, { roots, online: net.deps }));
    }
    const compared = Object.keys(expected).filter((k) => Object.hasOwn(result, k));
    const unmapped = Object.keys(expected).filter((k) => !Object.hasOwn(result, k));
    if (unmapped.length) t.diagnostic(`expected.json fields with no JS mapping yet: ${unmapped.join(', ')}`);
    for (const k of compared) assert.deepEqual(result[k], expected[k], `${name}: ${k}`);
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
