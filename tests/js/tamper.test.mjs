// "Try a sample" and "Tamper with it": the sample is a real, intact board
// receipt, and one changed digit in a copy breaks it without touching the input.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { tamperOneByte, tamperText } from '../../web/verify/tamper.js';
import { verifyReceiptBytes } from '../../web/verify/verify.js';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'web', 'verify');
const sample = () => new Uint8Array(readFileSync(join(WEB, 'sample.tallylock.json')));
const bytes = (s) => new TextEncoder().encode(s);
const text = (b) => new TextDecoder().decode(b);
const differing = (a, b) => a.reduce((n, x, i) => n + (x !== b[i] ? 1 : 0), 0);

test('the sample is an intact receipt and states the M of N limit', async () => {
  const res = await verifyReceiptBytes(sample());
  assert.equal(res.integrity, 'intact');
  assert.equal(res.exit_code, 0);
  assert.equal(res.claim, 'match');
  assert.equal(res.completeness,
    'This file holds 5 of the 100 attempts this plan allows. It cannot rule out later attempts left out of the file.');
});

test('tampering copies the input and changes exactly one byte', () => {
  const input = sample();
  const before = input.slice();
  const t = tamperOneByte(input);
  assert.deepEqual(input, before, 'input untouched');
  assert.notEqual(t.bytes, input);
  assert.equal(t.bytes.length, input.length);
  assert.equal(differing(input, t.bytes), 1);
  assert.equal(t.bytes[t.offset], t.to.charCodeAt(0));
  assert.equal(input[t.offset], t.from.charCodeAt(0));
  assert.equal(Number(t.to), (Number(t.from) + 1) % 10);
  // The digit sits inside the first ledger line.
  const mark = text(input).indexOf('"ledger":["');
  assert.ok(mark >= 0 && t.offset > mark);
  const firstLineEnd = text(input).indexOf('","', mark + 11);
  assert.ok(t.offset < new TextEncoder().encode(text(input).slice(0, firstLineEnd)).length);
});

test('tampering the sample breaks it with exit 2, the same way every time', async () => {
  const input = sample();
  const first = tamperOneByte(input);
  const res = await verifyReceiptBytes(first.bytes);
  assert.equal(res.integrity, 'broken');
  assert.equal(res.exit_code, 2);
  assert.ok(res.reason);
  // Pressing it again starts from the original, so the result is the same.
  const again = tamperOneByte(input);
  assert.equal(again.offset, first.offset);
  assert.deepEqual(again.bytes, first.bytes);
  // The reader changed a copy, so no word may sound as if the file was bad.
  const has = (attempts_in_file, max_attempts) => ({ attempts_in_file, max_attempts });
  assert.deepEqual(tamperText(first, res, has(5, 100)), ['You changed a copy, and this page noticed.', `One byte of the copy is different: at position ${first.offset} stands a 2, and in the original a 1.`,
    'What does not fit now: a recorded result or entry was changed or is missing.', 'This page cannot notice other words in the title, or last runs that were left out.', 'The original file is as it was.']);
  // In a record that is all there, a missing run would show.
  assert.equal(tamperText(first, res, has(5, 5))[3], 'This page cannot notice other words in the title.');
});

test('a 9 becomes 0', () => {
  const t = tamperOneByte(bytes('{"ledger":["x9"]}'));
  assert.deepEqual(t, { bytes: bytes('{"ledger":["x0"]}'), offset: 13, from: '9', to: '0' });
});

test('without a ledger array, the first digit in the file changes', () => {
  assert.deepEqual(tamperOneByte(bytes('{"a":"b7","c":3}')).offset, 7);
  // A ledger array with no digit after it also falls back to the first digit.
  const t = tamperOneByte(bytes('{"n":42,"ledger":["x"]}'));
  assert.equal(t.offset, 5);
  assert.equal(text(t.bytes), '{"n":52,"ledger":["x"]}');
  assert.equal(tamperOneByte(bytes('{"a":"b"}')), null);
});

test('a change that the page does not see is not called noticed', () => {
  assert.deepEqual(tamperText({ offset: 3, from: '1', to: '2' }, { integrity: 'intact', reason: null }, { attempts_in_file: 5, max_attempts: 100 }),
    ['You changed a copy, and this page did not notice.', 'One byte of the copy is different: at position 3 stands a 2, and in the original a 1.', 'The original file is as it was.']);
});
