// I-4: two receipt files in, the Part 1 answer out: states (1.6), the same plan twice (N-1), and
// what keeps two files from being compared.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { compareReceipts } from '../../web/verify/noise.js';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { makeImportReceipt, baseLock } from './helpers/make_import.mjs';
import { toBytes } from './helpers/make_receipt.mjs';

const VECTORS = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors', 'compare');
const check = async (outer) => verifyReceiptBytes(toBytes(outer));
// One attempt from a string: a case per character, P pass, F fail, E error, M missing.
const WORD = { P: 'pass', F: 'fail', E: 'error', M: 'missing' };
const run = (text, more = {}) => ({ verdict: [...text].map((c) => WORD[c]), ...more });
let made = 0;
async function receipt(runs, { tol = '0', cost = null, human = false, edit, N = 20 } = {}) {
  const K = runs[0].verdict.length;
  const lock = baseLock(K, (l) => {
    l.tolerance = { pass_rate: tol, cost_per_finished_task: tol, intervention_rate: tol };
    if (cost === null) l.cost = null;
    if (!human) l.interventions = null;
    if (edit) edit(l);
  });
  made += 1;
  // Every receipt is its own plan, unless a test gives the plan a name.
  const nonce = made.toString(16).padStart(32, '0');
  return makeImportReceipt({ lock, N, attempts: runs.map((r, i) => ({ exportText: `{"made":${made},"run":${i}}`, ...r })), editPlan: (p) => { p.nonce = nonce; } });
}
const both = async (a, b, opts) => compareReceipts(await check(await receipt(a, opts)), await check(await receipt(b, opts)));
const times = (n, text, more) => Array.from({ length: n }, () => run(text, more));

test('nothing changed: not worse, not better', async () => {
  const got = await both(times(3, 'PPPPFF'), times(3, 'PPPPFF'));
  assert.equal(got.reason, null);
  const p = got.claims.pass_rate;
  assert.deepEqual([p.state, p.better, p.by, p.baseline, p.candidate, p.drop], ['not_worse', false, [], [2n, 3n], [2n, 3n], [0n, 1n]]);
  assert.deepEqual([got.claims.cost, got.claims.interventions], [null, null]);
  assert.deepEqual([got.runs, got.cases, got.same_plan], [{ baseline: 3, candidate: 3 }, 6, false]);
});

test('N-8: a real drop is worse, and the broken cases are named in order', async () => {
  const p = (await both(times(3, 'PPPPPPPPFF'), times(3, 'FFFFFPPPPF'))).claims.pass_rate;
  assert.equal(p.state, 'worse');
  assert.deepEqual(p.by, ['D', 'B']);
  assert.deepEqual(p.newly_broken, { ids: ['case-0000', 'case-0001', 'case-0002', 'case-0003', 'case-0004'], left_out: 0 });
  assert.deepEqual(p.newly_fixed, { ids: ['case-0008'], left_out: 0 });
  assert.equal(p.guard, 'agrees');
});

test('N-9: a drop the tests cannot tell from chance is unclear', async () => {
  const p = (await both([run('PPPPPPPPPP')], [run('PPPPPPPFFF')])).claims.pass_rate;
  assert.deepEqual([p.state, p.by, p.test.p, p.guard, p.test.least, p.smallest], ['unclear', [], '0.1250', 'not_possible', null, null]);
  // Within the tolerance the same drop is not worse.
  assert.equal((await both([run('PPPPPPPPPP')], [run('PPPPPPPFFF')], { tol: '0.3' })).claims.pass_rate.state, 'not_worse');
});

test('N-5: one bad run does not make a side worse', async () => {
  const good = 'P'.repeat(40);
  const bad = 'F'.repeat(30) + 'P'.repeat(10);
  const p = (await both(times(3, good), [run(good), run(good), run(bad)])).claims.pass_rate;
  assert.deepEqual([p.test.significant, p.guard, p.broken.significant, p.state], [true, 'disagrees', false, 'unclear']);
  // With two runs a side the guard is not possible, so test D decides alone.
  const q = (await both(times(2, good), [run(good), run(bad)])).claims.pass_rate;
  assert.deepEqual([q.test.significant, q.guard, q.state], [true, 'not_possible', 'worse']);
});

test('N-8: test B counts at tolerance 0 though the mean did not fall', async () => {
  // 3 cases broke while 5 others came good.
  const [a, b] = ['PPPFFFFFPPPPPPPPPPPP', 'FFFPPPPPPPPPPPPPPPPP'];
  const p = (await both(times(3, a), times(3, b))).claims.pass_rate;
  assert.deepEqual([p.state, p.by, p.better, p.drop[0] < 0n], ['worse', ['B'], false, true]);
  // Tolerance above 0: 3 of 20 broken cases count past 0.14, not past 0.15.
  assert.equal((await both(times(3, a), times(3, b), { tol: '0.14' })).claims.pass_rate.state, 'worse');
  const q = (await both(times(3, a), times(3, b), { tol: '0.15' })).claims.pass_rate;
  assert.deepEqual([q.state, q.better], ['not_worse', true]);
});

test('A-6: better is the same tests with the sides swapped', async () => {
  const [a, b] = [times(3, 'FFFFFFPPPP'), times(3, 'PPPPPPPPPP')];
  const p = (await both(a, b)).claims.pass_rate;
  assert.deepEqual([p.state, p.better], ['not_worse', true]);
  assert.equal(p.newly_fixed.ids.length, 6);
  assert.equal((await both(b, a)).claims.pass_rate.state, 'worse');
});

test('N-2: a side with no completed run is unknown', async () => {
  const failed = { verdict: run('PPPP').verdict, outcome: 'failed' };
  for (const [a, b, runs] of [[[failed], times(2, 'PPPP'), [0, 2]], [times(2, 'PPPP'), [failed], [2, 0]]]) {
    const got = await both(a, b, { cost: 1, human: true });
    assert.deepEqual([got.runs.baseline, got.runs.candidate], runs);
    assert.deepEqual(Object.values(got.claims).map((c) => c.state), ['unknown', 'unknown', 'unknown']);
  }
});

test('an error or a missing case is not a pass, and a missing case needed a human', async () => {
  const got = await both(times(3, 'PPPPPPPPPP'), times(3, 'EEEMMMPPPP'), { human: true });
  assert.equal(got.claims.pass_rate.state, 'worse');
  assert.deepEqual(got.claims.interventions.candidate, [3n, 10n]);
  // Interventions are judged at 1%: 9 of 30 against 0 of 30 is far past it.
  assert.equal(got.claims.interventions.state, 'worse');
  assert.equal(got.claims.interventions.broken, null);
});

test('1.4: interventions use the 1% level', async () => {
  // Two cases needed a human in all 3 candidate runs and never before: p = 1/400 for both levels;
  // one case: 1/20 is past neither.
  const quiet = run('PPPPPP', { interventions: [0, 0, 0, 0, 0, 0] });
  const loud = (k) => run('PPPPPP', { interventions: [0, 0, 0, 0, 0, 0].map((_, i) => (i < k ? 2 : 0)) });
  const at = async (k) => (await both(times(3, 'PPPPPP').map(() => quiet), times(3, 'PPPPPP').map(() => loud(k)), { human: true })).claims.interventions;
  assert.deepEqual([(await at(2)).state, (await at(2)).test.p, (await at(2)).drop], ['worse', '0.0025', [1n, 3n]]);
  assert.deepEqual([(await at(1)).state, (await at(1)).test.p], ['unclear', '0.0500']);
  assert.equal((await at(0)).state, 'not_worse');
});

test('N-7: cost', async () => {
  const pay = (list) => list.map((c) => run('PPPP', { cost: [c, c, c, c] }));
  const cost = async (a, b, tol = '0') => (await both(a, b, { cost: 1, tol })).claims.cost;
  assert.equal((await cost(pay(['0.1', '0.1', '0.1']), pay(['0.2', '0.2', '0.2']))).state, 'worse');
  assert.equal((await cost(pay(['0.1', '0.1', '0.1']), pay(['0.2', '0.2', '0.2']), '1')).state, 'not_worse');
  assert.equal((await cost(pay(['0.1', '0.12', '0.09']), pay(['0.1', '0.13', '0.11']))).state, 'unclear');
  assert.equal((await cost(pay(['0.1']), pay(['9', '9']))).state, 'unclear');
  const cheaper = await cost(pay(['0.2', '0.2']), pay(['0.1', '0.1']));
  assert.deepEqual([cheaper.state, cheaper.better], ['not_worse', true]);
  // 0.2's rules for unknown costs and for a side that finished nothing.
  const part = [run('PPPP', { cost: ['0.1', '0.1', '0.1', null] })];
  assert.equal((await cost(part, pay(['0.1']))).state, 'unknown');
  assert.equal((await cost(pay(['0.1']), part)).state, 'unknown');
  assert.equal((await cost(pay(['0.01']), part)).state, 'worse');
  assert.equal((await cost(pay(['0.1']), [run('FFFF', { cost: ['0.1', '0.1', '0.1', '0.1'] })])).state, 'worse');
  assert.equal((await cost([run('FFFF', { cost: ['0.1', '0.1', '0.1', '0.1'] })], pay(['0.1']))).state, 'unknown');
});

test('N-1: the same plan twice compares only the later runs', async () => {
  const runs = [...times(3, 'PPPPPPPP'), ...times(3, 'FFFFPPPP')];
  const full = await receipt(runs);
  const cut = (M) => ({ ...full, ledger: full.ledger.slice(0, M), attempts: full.attempts.slice(0, M), claim: null });
  const got = compareReceipts(await check(cut(3)), await check(full));
  assert.deepEqual([got.same_plan, got.runs, got.claims.pass_rate.state], [true, { baseline: 3, candidate: 3 }, 'worse']);
  const same = compareReceipts(await check(full), await check(full));
  assert.deepEqual([same.reason, same.runs, same.claims.pass_rate.state], [null, { baseline: 6, candidate: 0 }, 'unknown']);
  // The candidate is an earlier copy, or a fork: nothing to compare.
  assert.equal(compareReceipts(await check(full), await check(cut(3))).reason, 'forked');
});

test('two forks of one plan are not compared', async () => {
  const lock = baseLock(4, (l) => { l.cost = null; l.interventions = null; });
  const make = (second) => makeImportReceipt({ lock, N: 5, attempts: [run('PPPP'), run(second), run('PPPP')] });
  assert.equal(compareReceipts(await check(await make('PPPP')), await check(await make('FPPP'))).reason, 'forked');
});

test('files that cannot be compared say why', async () => {
  const good = await receipt(times(2, 'PPPP'));
  const plain = await makeImportReceipt({ lock: null, attempts: [{}] });
  const broken = { ...good, ledger: [good.ledger[0].replace('"seq":1', '"seq":2'), good.ledger[1]] };
  const other = await receipt(times(2, 'PPPP'), { edit: (l) => { l.set.case_ids[0] = 'another'; l.set.case_ids.sort(); } });
  const wider = await receipt(times(2, 'PPPP'), { tol: '0.5' });
  const g = await check(good);
  const reason = async (a, b) => { const r = compareReceipts(a, b); return [r.reason, r.side, r.claims === null]; };
  assert.deepEqual(await reason(await check(broken), g), ['not_valid', 'baseline', true]);
  assert.deepEqual(await reason(g, await check(broken)), ['not_valid', 'candidate', true]);
  assert.deepEqual(await reason(await check(plain), g), ['no_lock', 'baseline', true]);
  assert.deepEqual(await reason(g, await check(plain)), ['no_lock', 'candidate', true]);
  assert.deepEqual(await reason(g, await check(other)), ['different_lock', null, true]);
  assert.deepEqual(await reason(g, await check(wider)), [null, null, false]);
});

// The 0.2 vectors hold for what 0.3 keeps: what stops a comparison, when a cost is unknown, and that
// a state can only be worse or unclear where the exact rule already called the headline worse.
for (const name of readdirSync(VECTORS).filter((d) => statSync(join(VECTORS, d)).isDirectory()).sort()) {
  test(`0.2 compare vector ${name}`, async () => {
    const read = (f) => new Uint8Array(readFileSync(join(VECTORS, name, f)));
    const want = JSON.parse(readFileSync(join(VECTORS, name, 'expected.json'), 'utf8'));
    const [base, cand] = [await verifyReceiptBytes(read('baseline.tallylock.json')), await verifyReceiptBytes(read('candidate.tallylock.json'))];
    // Both files of a pair come from one fixture plan, which 0.2 compares and 0.3 refuses as a fork: treat them as two plans here.
    if (base.evidence !== null && cand.evidence !== null && base.evidence.plan_id === cand.evidence.plan_id) {
      assert.equal(compareReceipts(base, cand).reason, want.reason ?? 'forked');
      cand.evidence.plan_id = 'another plan';
    }
    const got = compareReceipts(base, cand);
    assert.equal(got.reason, want.reason);
    if (want.reason !== null) {
      assert.equal(got.claims, null);
      return;
    }
    for (const [claim, headline] of [['pass_rate', 'mean'], ['cost', 'per'], ['interventions', 'rate']]) {
      const c = got.claims[claim];
      assert.equal(c === null, want[claim] === null, claim);
      if (c === null) continue;
      const old = want.tests[claim][headline];
      assert.equal(c.state === 'unknown', old === 'unknown', `${claim}: ${c.state} ${old}`);
      if (old === 'worse') assert.ok(['worse', 'unclear'].includes(c.state), `${claim}: ${c.state}`);
      if (old === 'not_worse' && claim !== 'pass_rate') assert.equal(c.state, 'not_worse');
    }
  });
}
