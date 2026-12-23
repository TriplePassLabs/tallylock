// casefold.js holds its two Unicode tables packed as steps. They unpack to the lists that the page carried up to 0.3.1.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { FOLD, UNASSIGNED, UNICODE_VERSION } from '../../web/verify/casefold.js';

const PYTHON = JSON.parse(readFileSync(new URL('../../src/tallylock/data/unicode15.json', import.meta.url), 'utf8'));
const pairs = [...FOLD].sort(([a], [b]) => a - b);
const digest = (list) => createHash('sha256').update(JSON.stringify(list)).digest('hex');

test('the foldings are the ones Python uses, code point for code point', () => {
  assert.equal(UNICODE_VERSION, PYTHON.version);
  assert.deepEqual(pairs.map(([code, text]) => [code, ...Array.from(text, (c) => c.codePointAt(0))]), PYTHON.fold);
});

test('both tables equal the plain lists of 0.3.1, value for value', () => {
  assert.deepEqual([pairs.length, UNASSIGNED.length], [1530, 1414]);
  assert.equal(digest(pairs), 'cc6ec69a8adecd19bf378b121517a34a19c250ae9d05416570978d75948bce92');
  assert.equal(digest(UNASSIGNED), '237c368fed7d04ee32c55efd8a67b51133180e53c60308ee87bfe1184961e162');
});
