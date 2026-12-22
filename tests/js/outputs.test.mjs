// Stage 18 in 1B (spec 1B part 5): attempts[].outputs carries the bytes of every non-score
// inventory path, checked in seq order, then paths in UTF-8 byte order.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { toExpected } from './helpers/expected.mjs';
import { encodeBase64 } from '../../web/verify/base64.js';
import { makeReceipt, toBytes } from './helpers/make_receipt.mjs';

const enc = (s) => new TextEncoder().encode(s);
const b64 = (s) => encodeBase64(enc(s));
const sc = { numerator: 1, denominator: 2 };
const files = (seq) => [{ path: `out/b-${seq}.txt`, content: `b ${seq}` }, { path: 'out/a.txt', content: `a ${seq}` }];
const outputsFor = (seq) => ({ 'out/a.txt': b64(`a ${seq}`), [`out/b-${seq}.txt`]: b64(`b ${seq}`) });

async function check(edit, attempts) {
  const outer = await makeReceipt({ attempts: attempts ?? [{ score: sc, files: files(1) }, { score: sc, files: files(2) }, { score: null, files: files(3) }] });
  edit(outer);
  return verifyReceiptBytes(toBytes(outer));
}
const fails = async (edit, seq, detail) => {
  const r = await check(edit);
  assert.deepEqual([r.stage, r.reason, r.field, r.seq, r.exit_code], [18, 'artifact_mismatch', 'outputs', seq, 2]);
  if (detail) assert.equal(r.detail, detail);
};

test('valid outputs for every attempt', async () => {
  const r = await check((o) => o.attempts.forEach((a, i) => { a.outputs = outputsFor(i + 1); }));
  assert.equal(r.integrity, 'intact');
  assert.deepEqual(toExpected(r).proofs.artifacts, { score: 'checked', other: 'checked', other_count: 6, other_checked: 6 });
  assert.ok(r.attempts.every((a) => a.artifacts.every((x) => x.status === 'checked')));
  assert.equal(r.output_line, 'Output bytes: 6 of 6 output files are in this file and match their hashes.');
});

test('outputs for some attempts only, and {} for an attempt with no output paths', async () => {
  let r = await check((o) => { o.attempts[1].outputs = outputsFor(2); });
  assert.equal(r.integrity, 'intact');
  assert.deepEqual(r.artifacts, { score: 'checked', other: '2 of 6 checked; the rest committed, bytes not included', other_count: 6, other_checked: 2 });
  assert.deepEqual(r.attempts[0].artifacts.map((a) => a.status), ['committed, bytes not included', 'committed, bytes not included', 'checked']);
  r = await check((o) => { o.attempts[0].outputs = {}; }, [{ score: sc, files: [] }]);
  assert.equal(r.integrity, 'intact');
  assert.deepEqual(r.artifacts, { score: 'checked', other: 'checked', other_count: 0, other_checked: 0 });
  r = await check(() => {});
  assert.equal(r.artifacts.other, 'committed, bytes not included');
});

test('key set mismatches: missing, extra, the score path', async () => {
  await fails((o) => { o.attempts[0].outputs = { 'out/a.txt': b64('a 1') }; }, 1, 'the output paths differ from the inventory');
  await fails((o) => { o.attempts[1].outputs = { ...outputsFor(2), 'out/c.txt': b64('c') }; }, 2);
  await fails((o) => { o.attempts[0].outputs = { ...outputsFor(1), 'score.json': b64('{"score":1}') }; }, 1);
  // With result.score null every inventory path is a key, so seq 3 needs both files.
  await fails((o) => { o.attempts[2].outputs = { 'out/a.txt': b64('a 3') }; }, 3);
});

test('values: canonical base64, length, digest, non-strings, in UTF-8 path order', async () => {
  await fails((o) => { o.attempts[0].outputs = { ...outputsFor(1), 'out/a.txt': 'YSB=' }; }, 1, 'out/a.txt: not canonical base64');
  await fails((o) => { o.attempts[0].outputs = { ...outputsFor(1), 'out/a.txt': 'YSAx\n' }; }, 1, 'out/a.txt: not canonical base64');
  await fails((o) => { o.attempts[0].outputs = { ...outputsFor(1), 'out/a.txt': b64('a 11') }; }, 1, 'out/a.txt: bytes');
  await fails((o) => { o.attempts[0].outputs = { ...outputsFor(1), 'out/a.txt': b64('a 2') }; }, 1, 'out/a.txt: sha256');
  for (const v of [1, null, {}, [], true]) await fails((o) => { o.attempts[0].outputs = { ...outputsFor(1), 'out/a.txt': v }; }, 1, 'out/a.txt: not canonical base64');
  // out/a.txt sorts before out/b-1.txt, so it is reported first.
  await fails((o) => { o.attempts[0].outputs = { 'out/b-1.txt': b64('x'), 'out/a.txt': b64('y') }; }, 1, 'out/a.txt: bytes');
  // Attempts in seq order.
  await fails((o) => { o.attempts[1].outputs = {}; o.attempts[2].outputs = {}; }, 2);
});

test('a stage 17 failure is reported before a stage 18 failure', async () => {
  const r = await check((o) => { o.attempts[0].score_artifact = encodeBase64(enc('{"score":9}')); o.attempts[1].outputs = {}; });
  assert.deepEqual([r.stage, r.reason], [17, 'artifact_mismatch']);
});
