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

// Each copy of the file has one number changed by one. It must fail, unless both tables came out the same: how far apart
// the code points of a stretch are does not matter when it has only one.
test('a damaged copy fails, so that no code of the page runs with it', () => {
  const text = readFileSync(new URL('../../web/verify/casefold.js', import.meta.url), 'utf8').replaceAll(/^export /gm, '');
  const load = (code) => new Function(`${code}\nreturn [FOLD, UNASSIGNED];`)();
  assert.deepEqual(load(text), [FOLD, UNASSIGNED]);
  const damaged = { message: "This page's Unicode tables are damaged." };
  assert.throws(() => load(text.replace(/RUNS = \[[^\]]*\]/, 'RUNS = []')), damaged);
  assert.throws(() => load(text.replace('[223,"ss"],', '')), damaged);
  let failed = 0, same = 0;
  for (const list of ['RUNS = [', 'UNASSIGNED = [']) {
    const start = text.indexOf(list), numbers = [...text.slice(start, text.indexOf(']', start)).matchAll(/\d+/g)];
    for (let i = 0; i < numbers.length; i += 9) {
      const at = start + numbers[i].index, n = numbers[i][0];
      const changed = `${text.slice(0, at)}${Number(n) + 1}${text.slice(at + n.length)}`;
      try {
        assert.deepEqual(load(changed), [FOLD, UNASSIGNED]);
        same += 1;
      } catch (e) {
        assert.equal(e.message, damaged.message, `${list} number ${i}`);
        failed += 1;
      }
    }
  }
  assert.ok(failed > 200 && same < 50, `${failed} failed, ${same} the same`);
});
