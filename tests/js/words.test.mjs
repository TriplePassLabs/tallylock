// The verdict lines: only a file that earns it reads as good, and the comparison says what it means.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { compareReceipts } from '../../web/verify/noise.js';
import { headline, compareHeadline, claimRows, compareNotes } from '../../web/verify/words.js';
import { makeImportReceipt, baseLock } from './helpers/make_import.mjs';
import { toBytes } from './helpers/make_receipt.mjs';

const VECTORS = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors');

test('over every shared receipt, the good line appears exactly where the check passes', async () => {
  let good = 0, bad = 0;
  for (const family of ['receipt-file', 'claims']) {
    for (const name of readdirSync(join(VECTORS, family))) {
      const file = join(VECTORS, family, name, 'receipt.tallylock.json');
      if (!existsSync(file)) continue;
      const res = await verifyReceiptBytes(new Uint8Array(readFileSync(file)));
      const [text, cls] = headline(res);
      const passes = res.integrity === 'intact' && res.proofs.code === 0;
      assert.equal(cls === 'state-ok', passes, `${family}/${name}: ${text}`);
      assert.equal(/claim matches|makes no claim/.test(text), passes, `${family}/${name}: ${text}`);
      if (passes) good += 1;
      else bad += 1;
    }
  }
  assert.ok(good > 20 && bad > 100, `${good} good, ${bad} bad`);
});

let made = 0;
const NUMBERS = { P: 'pass', F: 'fail' };
async function side(runs, edit = {}) {
  made += 1;
  const lock = baseLock(runs[0].length, (l) => {
    if (!edit.cost) l.cost = null;
    if (!edit.human) l.interventions = null;
    l.tolerance = { pass_rate: edit.tol ?? '0', cost_per_finished_task: '0', intervention_rate: '0' };
  });
  const nonce = made.toString(16).padStart(32, '0');
  const attempts = runs.map((text, i) => ({
    verdict: [...text].map((c) => NUMBERS[c]), exportText: edit.exportText ?? `${made}-${i}`,
    ...(edit.cost ? { cost: [...text].map(() => edit.cost[i]) } : {}), ...(edit.human ? { interventions: [...text].map((_, k) => (k < edit.human ? 1 : 0)) } : {}),
  }));
  return verifyReceiptBytes(toBytes(await makeImportReceipt({ lock, N: 20, attempts, editPlan: (p) => { p.nonce = nonce; } })));
}
const say = async (a, b, ea, eb) => {
  const got = compareReceipts(await side(a, ea), await side(b, eb));
  return { got, head: compareHeadline(got), rows: claimRows(got), notes: compareNotes(got) };
};
const three = (text) => [text, text, text];

test('worse, better, no clear change, not enough runs', async () => {
  const worse = await say(three('PPPPPPPP'), three('FFFFPPPP'));
  assert.deepEqual(worse.head, ['Worse: pass rate', 'state-bad']);
  const better = await say(three('FFFFPPPP'), three('PPPPPPPP'));
  assert.deepEqual(better.head, ['Better: pass rate', 'state-ok']);
  assert.deepEqual(better.rows[0].lines, ['It rose from 0.500 to 1.000.']);
  const same = await say(three('PPPPFFFF'), three('PPPPFFFF'));
  assert.deepEqual(same.head, ['No clear change', null]);
  assert.deepEqual(same.rows[0].lines, ['It stayed at 0.500.']);
  assert.ok(same.notes.includes('Every case gave the same result in every run.'));
  const few = await say(['PPPPPPPP'], ['PPPPPPFF']);
  assert.deepEqual(few.head, ['Not enough runs', 'state-warn']);
  assert.ok(few.notes.includes('With these runs, no drop in pass rate could be told from chance.'));
  assert.ok(few.notes.some((x) => x.includes('Make 3 to 5 runs on each side')));
  assert.deepEqual(few.rows[0].lines, ['It fell from 1.000 to 0.750.', 'If nothing had changed, a difference this large could still happen by chance in up to 25% of comparisons.']);
  const unclear = await say(['PPPPPPPPPP', 'PPPPPPPPPF'], ['PPPPPPPPPF', 'PPPPPPPPFF']);
  assert.deepEqual(unclear.head, ['Not enough runs', 'state-warn']);
});

test('N-17: what the comparison could have seen', async () => {
  const { got, notes } = await say(three('PPPPPPPPPP'), three('PPPPPPPPFF'));
  assert.equal(got.claims.pass_rate.test.least, 0);
  assert.deepEqual(notes, [
    'Compared 3 runs of the candidate with 3 runs of the baseline, on 10 cases in the locked set.',
    'The smallest drop in pass rate this comparison could tell from chance is 0.200.',
    'Each comparison has at most a 5% chance to say "worse" when nothing changed.',
  ]);
});

test('cost and interventions read in their own direction', async () => {
  const dear = await say(three('PPPP'), three('PPPP'), { cost: ['0.1', '0.1', '0.1'] }, { cost: ['0.2', '0.2', '0.2'] });
  assert.deepEqual(dear.head, ['Worse: cost per finished task', 'state-bad']);
  assert.deepEqual(dear.rows[1], { name: 'Cost per finished task', word: 'Worse.', cls: 'state-bad',
    lines: ['It went from 0.100000 USD to 0.200000 USD.', 'If nothing had changed, that would happen by chance in at most 0.5% of comparisons.'] });
  const loud = await say(three('PPPPPP'), three('PPPPPP'), { human: 0.1 }, { human: 4 });
  assert.equal(loud.rows[1].name, 'Human intervention rate');
  assert.match(loud.rows[1].lines[0], /^It rose from 0\.167 to 0\.667\.$/);
  const calm = await say(three('PPPPPP'), three('PPPPPP'), { human: 4 }, { human: 0.1 });
  assert.match(calm.rows[1].lines[0], /^It fell from 0\.667 to 0\.167\.$/);
  assert.equal(calm.rows[1].word, 'Better.');
  assert.deepEqual(calm.head, ['Better: human intervention rate', 'state-ok']);
});

test('a copied run is named', async () => {
  const { notes } = await say(['PPPP'], ['PPPP'], { exportText: 'same' }, { exportText: 'same' });
  assert.ok(notes.some((x) => x.startsWith('Candidate attempt 1 holds the same results file as baseline attempt 1.')));
});
