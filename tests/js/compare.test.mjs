// I-4: two receipt files in, the Part 1 answer out: states (1.6), the same plan twice (N-1), and
// what keeps two files from being compared.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { outcomeText } from '../../web/verify/words.js';
import { compareReceipts } from '../../web/verify/noise.js';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { recordedDataset } from '../../web/verify/protocol.js';
import { makeImportReceipt, baseLock } from './helpers/make_import.mjs';
import { toBytes } from './helpers/make_receipt.mjs';

const VECTORS = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors', 'compare');
const check = async (outer) => verifyReceiptBytes(toBytes(outer));
// One attempt from a string: a case per character, P pass, F fail, E error, M missing.
const WORD = { P: 'pass', F: 'fail', E: 'error', M: 'missing' };
const run = (text, more = {}) => ({ verdict: [...text].map((c) => WORD[c]), ...more });
let made = 0;
async function receipt(runs, { tol = '0', costTol, cost = null, human = false, edit, N = 20 } = {}) {
  const K = runs[0].verdict.length;
  const lock = baseLock(K, (l) => {
    l.tolerance = { pass_rate: tol, cost_per_finished_task: costTol ?? tol, intervention_rate: tol };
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

const P = (n) => 'P'.repeat(n);
const F = (n) => 'F'.repeat(n);

test('nothing changed: not worse, not better', async () => {
  const got = await both(times(3, P(20) + F(10)), times(3, P(20) + F(10)));
  assert.equal(got.reason, null);
  const p = got.claims.pass_rate;
  assert.deepEqual([p.state, p.reason, p.better, p.by, p.notes, p.baseline, p.candidate, p.drop], ['not_worse', null, false, [], [], [2n, 3n], [2n, 3n], [0n, 1n]]);
  assert.deepEqual([got.claims.cost, got.claims.interventions], [null, null]);
  assert.deepEqual([got.runs, got.cases, got.same_plan], [{ baseline: 3, candidate: 3 }, 30, false]);
});

test('N-8: a real drop is worse, and the broken cases are named in order', async () => {
  const p = (await both(times(3, P(8) + F(2)), times(3, F(5) + P(4) + F(1)))).claims.pass_rate;
  assert.equal(p.state, 'worse');
  assert.deepEqual(p.by, ['D', 'B']);
  assert.deepEqual(p.newly_broken, { ids: ['case-0000', 'case-0001', 'case-0002', 'case-0003', 'case-0004'], left_out: 0 });
  assert.deepEqual(p.newly_fixed, { ids: ['case-0008'], left_out: 0 });
  assert.equal(p.guard, 'agrees');
});

test('N-2: under 3 runs a side nothing is decided, though the tests are shown', async () => {
  for (const [nA, nB] of [[1, 1], [2, 5], [5, 2]]) {
    const got = await both(times(nA, P(30)), times(nB, F(20) + P(10)), { cost: 1, human: true });
    for (const c of Object.values(got.claims)) assert.deepEqual([c.state, c.reason, c.better], ['unknown', 'too_few_runs', false]);
    assert.deepEqual([got.claims.pass_rate.test.significant, got.claims.pass_rate.broken.broken], [true, 20]);
    assert.equal(got.claims.pass_rate.newly_broken.ids.length, 20);
  }
  assert.equal((await both(times(3, P(30)), times(3, F(20) + P(10)))).claims.pass_rate.state, 'worse');
});

test('N-2: a side with no completed run', async () => {
  const failed = run('PPPP', { outcome: 'failed' });
  for (const [a, b, runs] of [[[failed], times(3, 'PPPP'), [0, 3]], [times(3, 'PPPP'), [failed], [3, 0]]]) {
    const got = await both(a, b, { cost: 1, human: true });
    assert.deepEqual([got.runs.baseline, got.runs.candidate], runs);
    assert.deepEqual(Object.values(got.claims), Array(3).fill({ state: 'unknown', reason: 'too_few_runs', better: false }));
  }
});

test('N-9: a drop the tests cannot tell from chance is unclear', async () => {
  const p = (await both(times(3, P(40)), [run(P(40)), run(P(40)), run(F(2) + P(38))])).claims.pass_rate;
  assert.deepEqual([p.state, p.by, p.test.p, p.guard], ['unclear', [], '0.2500', 'disagrees']);
  // Within the tolerance the same drop is not worse.
  assert.equal((await both(times(3, P(40)), [run(P(40)), run(P(40)), run(F(2) + P(38))], { tol: '0.1' })).claims.pass_rate.state, 'not_worse');
});

test('N-8a: too little power is not a pass', async () => {
  // 3 runs a side and no flaky case: 2 broken cases are the least the test notices.
  const at = async (K, tol = '0') => (await both(times(3, P(K)), times(3, P(K)), { tol })).claims.pass_rate;
  // The floor counts whole cases: a loss of 10% of 11 cases is a loss of 2, of 10 cases a loss of 1.
  assert.deepEqual([(await at(11)).state, (await at(11)).seen], ['not_worse', 2]);
  assert.deepEqual([(await at(10)).state, (await at(10)).reason, (await at(10)).seen], ['unknown', 'too_few_runs', 2]);
  assert.equal((await at(10, '0.11')).state, 'not_worse', 'a wider tolerance is the bound');
  // The tolerance as an exact fraction: just over 1 case of 10 is 2 cases, 1 case exactly is 1.
  assert.equal((await at(10, '0.100000000000000001')).state, 'not_worse');
  assert.equal((await at(10, '0.1')).state, 'unknown');
  // Steady cases: 5 runs a side are enough for a set of any size but one case, 3 runs from 11 cases.
  const steady = async (n, K) => (await both(times(n, P(K)), times(n, P(K)))).claims.pass_rate.state;
  for (const K of [2, 3, 5, 8, 10, 11, 15, 21, 40]) assert.deepEqual([await steady(3, K), await steady(5, K)], [K < 11 ? 'unknown' : 'not_worse', 'not_worse'], `${K} cases`);
  assert.deepEqual([(await at(1)).state, (await at(1)).seen], ['unknown', null]);
  // A drop that is worse stays worse, however small the set.
  assert.equal((await both(times(3, P(4)), times(3, F(4)))).claims.pass_rate.state, 'worse');
});

test('N-8a: the floor does not stop a clear improvement', async () => {
  // Fixed cases have as many passes as the baseline has runs, so c counts them as company: 15 and 6 of them.
  for (const [n, K, fixed, seen] of [[3, 30, 15, 5], [3, 19, 6, 3], [5, 9, 6, 2]]) {
    const p = (await both(times(n, F(fixed) + P(K - fixed)), times(n, P(K)))).claims.pass_rate;
    assert.deepEqual([p.state, p.reason, p.better, p.seen], ['not_worse', null, true, seen]);
  }
  // One fixed case is not a clear improvement, so the floor holds.
  const p = (await both(times(3, F(1) + P(9)), times(3, P(10)))).claims.pass_rate;
  assert.deepEqual([p.state, p.reason, p.better], ['unknown', 'too_few_runs', false]);
});

test('N-5: one bad run does not make a side worse', async () => {
  const p = (await both(times(3, P(100)), [run(P(100)), run(P(100)), run(F(30) + P(70))])).claims.pass_rate;
  assert.deepEqual([p.test.significant, p.guard, p.broken.significant, p.state, p.notes], [true, 'disagrees', false, 'unclear', ['runs_disagree']]);
  // N-8b needs a drop over the tolerance.
  const q = (await both(times(3, P(100)), [run(P(100)), run(P(100)), run(F(30) + P(70))], { tol: '0.2' })).claims.pass_rate;
  assert.deepEqual([q.state, q.notes], ['not_worse', []]);
  // A set too small for the check stays too small.
  const r = (await both(times(3, P(10)), [run(P(10)), run(P(10)), run(F(8) + P(2))])).claims.pass_rate;
  assert.deepEqual([r.state, r.reason, r.notes, r.test.significant], ['unknown', 'too_few_runs', [], true]);
});

test('N-5: one very bad run cannot hide a drop in the others', async () => {
  // 100 cases that pass in 9 of 10 runs or so; the candidate loses 25 to 27 of them, and 80 in one bad run.
  const lose = (from, n) => run(Array.from({ length: 100 }, (_, i) => ((i - from + 100) % 100 < n ? 'F' : 'P')).join(''));
  const base = [lose(0, 8), lose(30, 9), lose(60, 10)];
  const p = (await both(base, [lose(10, 25), lose(40, 27), lose(5, 80)])).claims.pass_rate;
  assert.deepEqual([p.state, p.guard, p.by.includes('D')], ['worse', 'agrees', true]);
  assert.equal((await both(base, [lose(10, 9), lose(40, 10), lose(5, 80)])).claims.pass_rate.state, 'unclear');
});

test('N-5: up to half of the runs may be very bad without hiding a drop in the others', async () => {
  const lose = (from, n) => run(Array.from({ length: 100 }, (_, i) => ((i - from + 100) % 100 < n ? 'F' : 'P')).join(''));
  const base = [lose(0, 8), lose(30, 9), lose(60, 10), lose(45, 9), lose(80, 8)];
  const [good, bad] = [[lose(10, 16), lose(40, 17), lose(70, 16)], [lose(5, 80), lose(25, 85)]];
  const p = (await both(base, [...good, ...bad])).claims.pass_rate;
  assert.deepEqual([p.state, p.guard, p.by, p.notes], ['worse', 'agrees', ['D'], []]);
  // The same runs as the baseline: the sides are swapped as a whole, so the new version is better.
  const q = (await both([...good, ...bad], base)).claims.pass_rate;
  assert.deepEqual([q.state, q.better], ['not_worse', true]);
  // Three good runs like the baseline's and two bad ones: the runs disagree.
  const r = (await both(base, [lose(10, 9), lose(40, 8), lose(70, 9), ...bad])).claims.pass_rate;
  assert.deepEqual([r.state, r.guard, r.notes], ['unclear', 'disagrees', ['runs_disagree']]);
});

test('N-8b: with fewer than 3 runs the guard says nothing, so nothing says that the runs disagree', async () => {
  for (const [n, m] of [[2, 2], [5, 2], [2, 5]]) {
    const p = (await both(times(n, P(60)), times(m, F(20) + P(40)))).claims.pass_rate;
    assert.deepEqual([p.reason, p.test.significant, p.guard, p.notes], ['too_few_runs', true, 'not_possible', []], `${n} and ${m} runs`);
  }
});

test('N-8: a drop inside the tolerance is only named when the mean moved the wrong way', async () => {
  let seed = 7;
  const next = () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647; };
  let [named, rose] = [0, 0];
  for (let i = 0; i < 150; i++) {
    const [p, q] = [0.5 + next() / 2, 0.5 + next() / 2];
    const side = (n, rate) => Array.from({ length: n }, () => run(Array.from({ length: 40 }, () => (next() < (next() < 0.2 ? rate / 4 : rate) ? 'P' : 'F')).join('')));
    const c = (await both(side(3 + (i % 4), p), side(3 + (i % 3), q), { tol: '0.4' })).claims.pass_rate;
    if (c.notes.includes('drop_within_tolerance')) { named += 1; assert.equal(c.drop[0] > 0n, true); }
    if (c.drop[0] <= 0n) rose += 1;
  }
  assert.ok(named > 10 && rose > 10, `${named} named, ${rose} rose`);
});

test('a killed run is no completed run: it is named in the receipt and not compared', async () => {
  const killed = { killed: true, verdict: [] };
  const [a, b] = [await check(await receipt(times(3, P(20)))), await check(await receipt([run(P(20)), killed, run(P(20)), run(P(20))]))];
  assert.deepEqual([b.integrity, b.import.state, b.recovered], ['intact', 'consistent', [2]]);
  const got = compareReceipts(a, b);
  assert.deepEqual([got.reason, got.runs, got.claims.pass_rate.state], [null, { baseline: 3, candidate: 3 }, 'not_worse']);
  assert.equal(outcomeText(b.attempts[1]), 'aborted (recovered after a crash): TallyLock stopped before it could record this run, so its result is not known and no file was kept');
  assert.equal(outcomeText(b.attempts[0]), 'completed');
  // A finished seal that a later run added to the ledger has its result.
  assert.equal(outcomeText({ ...b.attempts[0], recovered: true }), 'completed (recovered after a crash)');
  assert.equal(outcomeText({ ...b.attempts[1], recovered: false }), 'aborted');
});

test('N-8: broken cases under a mean that did not fall are a warning, not worse', async () => {
  const [a, b] = [P(3) + F(5) + P(32), F(3) + P(37)];
  const p = (await both(times(3, a), times(3, b))).claims.pass_rate;
  assert.deepEqual([p.state, p.by, p.notes, p.drop[0] < 0n], ['not_worse', ['B'], ['cases_broken'], true]);
  assert.equal(p.newly_broken.ids.length, 3);
  // D past its level, with the drop inside the tolerance.
  const q = (await both(times(3, P(40)), times(3, F(4) + P(36)), { tol: '0.1' })).claims.pass_rate;
  assert.deepEqual([q.state, q.by, q.notes], ['not_worse', ['D', 'B'], ['cases_broken', 'drop_within_tolerance']]);
});

test('A-6: better is a higher mean and the same tests with the sides swapped', async () => {
  const [a, b] = [times(3, F(6) + P(24)), times(3, P(30))];
  const p = (await both(a, b)).claims.pass_rate;
  assert.deepEqual([p.state, p.better], ['not_worse', true]);
  assert.equal(p.newly_fixed.ids.length, 6);
  assert.equal((await both(b, a)).claims.pass_rate.state, 'worse');
  // As many fixed as broken: the mean did not rise.
  assert.equal((await both(times(3, F(4) + P(36)), times(3, P(36) + F(4)))).claims.pass_rate.better, false);
});

test('an error or a missing case is not a pass, and a missing case needed a human', async () => {
  const got = await both(times(3, P(10)), times(3, 'EEEMMMPPPP'), { human: true });
  assert.equal(got.claims.pass_rate.state, 'worse');
  assert.deepEqual([got.claims.interventions.baseline, got.claims.interventions.candidate, got.claims.interventions.drop], [[0n, 1n], [3n, 10n], [3n, 10n]]);
  assert.equal(got.claims.interventions.state, 'worse');
  assert.deepEqual(got.claims.interventions.newly_broken.ids, ['case-0003', 'case-0004', 'case-0005']);
});

test('1.4: interventions use the 0.5% level', async () => {
  // k cases needed a human in all 3 candidate runs and never before: 20^-k.
  const K = 40;
  const loud = (k) => run(P(K), { interventions: Array.from({ length: K }, (_, i) => (i < k ? 2 : 0)) });
  const at = async (k) => (await both([0, 1, 2].map(() => loud(0)), [0, 1, 2].map(() => loud(k)), { human: true })).claims.interventions;
  assert.deepEqual([(await at(2)).state, (await at(2)).test.p, (await at(2)).drop], ['worse', '0.0025', [1n, 20n]]);
  assert.deepEqual([(await at(1)).state, (await at(1)).test.p], ['unclear', '0.0500']);
  // Test B at 0.5%: 2 cases are 1 in 400, and 2 of 40 is what the check could see.
  assert.deepEqual([(await at(2)).by, (await at(2)).broken.p, (await at(0)).seen], [['D', 'B'], '0.0025', 2]);
  assert.deepEqual([(await at(2)).newly_broken.ids, (await at(2)).newly_fixed.ids], [['case-0000', 'case-0001'], []]);
  assert.equal((await at(0)).state, 'not_worse');
});

test('N-7: cost', async () => {
  const pay = (list) => list.map((c) => run('PPPP', { cost: [c, c, c, c] }));
  const cost = async (a, b, tol = '0') => (await both(a, b, { cost: 1, costTol: tol })).claims.cost;
  const state = async (...a) => { const c = await cost(...a); return [c.state, c.reason]; };
  const three = (c) => pay([c, c, c]);
  assert.deepEqual(await state(three('0.1'), three('0.2')), ['worse', null]);
  assert.deepEqual(await state(three('0.1'), three('0.2'), '1'), ['not_worse', null]);
  assert.deepEqual([(await cost(three('0.1'), three('0.2'), '1')).notes, (await cost(three('0.1'), three('0.1'), '1')).notes], [['drop_within_tolerance'], []]);
  // t = 4.243 with 4 degrees of freedom: past the 1% value 3.747, not past the 0.5% value 4.604.
  assert.deepEqual(await state(pay(['0.1', '0.101', '0.099']), pay(['0.1034642', '0.1044642', '0.1024642'])), ['unclear', null]);
  assert.deepEqual(await state(pay(['0.1', '0.101', '0.099']), pay(['0.1', '0.103', '0.101'])), ['unclear', null]);
  // A half width over 25% of the baseline could hide a real rise.
  assert.deepEqual(await state(pay(['0.1', '0.15', '0.05']), pay(['0.1', '0.13', '0.08'])), ['unknown', 'too_few_runs']);
  assert.deepEqual(await state(pay(['0.1', '0.1']), three('9')), ['unknown', 'too_few_runs']);
  const cheaper = await cost(three('0.2'), three('0.1'));
  assert.deepEqual([cheaper.state, cheaper.better], ['not_worse', true]);
  // A run that finished nothing is not usable.
  const idle = run('FFFF', { cost: ['0', '0', '0', '0'] });
  const fewer = await cost(three('0.1'), [...pay(['0.1', '0.1']), idle]);
  assert.deepEqual([fewer.state, fewer.reason, fewer.usable], ['unknown', 'too_few_runs', [3, 2]]);
  // 0.2's rules for unknown costs and for a side that finished nothing.
  const part = [...pay(['0.1', '0.1']), run('PPPP', { cost: ['0.1', '0.1', '0.1', null] })];
  assert.deepEqual(await state(part, three('0.1')), ['unknown', 'cost_unknown']);
  assert.deepEqual(await state(three('0.1'), part), ['unknown', 'cost_unknown']);
  // The candidate's known costs are 0.1, 0.1 and 0.075 a task: worse than 0.001 by the test, however high the rest.
  assert.deepEqual(await state(three('0.001'), part), ['worse', null]);
  assert.deepEqual(await state(three('0.001'), part, '99'), ['unknown', 'cost_unknown']);
  // t = 9.8 with 2 degrees of freedom: past the 1% value 6.96, not past the 0.5% value 9.92.
  assert.deepEqual(await state(three('0.01'), part), ['unknown', 'cost_unknown']);
  // Past the tolerance, but not past the test: noise alone does not block.
  const wild = [...pay(['0.1', '0.5']), run('PPPP', { cost: ['0.1', '0.1', '0.1', null] })];
  assert.deepEqual(await state(three('0.1'), wild), ['unknown', 'cost_unknown']);
  // Three completed runs, but only two finished a task.
  assert.deepEqual(await state(three('0.01'), [pay(['0.1'])[0], part[2], idle]), ['unknown', 'cost_unknown']);
  // Clearly cheaper, though the runs vary by more than the floor allows.
  const varied = await cost(pay(['1.2', '1.6', '1.4']), three('0.01'));
  assert.deepEqual([varied.state, varied.better], ['not_worse', true]);
  assert.deepEqual(await state(three('0.1'), [idle, idle, idle]), ['worse', null]);
  assert.deepEqual(await state([idle, idle, idle], three('0.1')), ['unknown', 'cost_unknown']);
});

test('N-16: at most 50 case IDs are listed, in UTF-8 byte order', async () => {
  // U+FFFF sorts before U+10000 in UTF-8, and after it in UTF-16.
  const [low, high] = ['z\uffff', 'z\u{10000}'];
  const edit = (l) => { l.set.case_ids.splice(-2, 2, low, high); };
  const p = (await both(times(3, P(60)), times(3, F(60)), { edit })).claims.pass_rate;
  assert.deepEqual([p.newly_broken.ids.length, p.newly_broken.left_out], [50, 10]);
  const q = (await both(times(3, P(60)), times(3, P(50) + F(10)), { edit })).claims.pass_rate;
  assert.deepEqual(q.newly_broken.ids.slice(-3), ['case-0057', low, high]);
  // A lock in UTF-16 order is not a lock.
  const wrong = await receipt(times(3, P(60)), { edit: (l) => { l.set.case_ids.splice(-2, 2, high, low); } });
  assert.equal((await check(wrong)).import.reason, 'lock_invalid');
});

test('N-1: the same plan twice compares only the later runs', async () => {
  const runs = [...times(3, 'PPPPPPPP'), ...times(3, 'FFFFPPPP')];
  const full = await receipt(runs);
  const cut = (M) => ({ ...full, ledger: full.ledger.slice(0, M), attempts: full.attempts.slice(0, M), claim: null });
  const got = compareReceipts(await check(cut(3)), await check(full));
  assert.deepEqual([got.same_plan, got.runs, got.claims.pass_rate.state], [true, { baseline: 3, candidate: 3 }, 'worse']);
  const same = compareReceipts(await check(full), await check(full));
  assert.deepEqual([same.reason, same.runs, same.claims.pass_rate.reason], [null, { baseline: 6, candidate: 0 }, 'too_few_runs']);
  // The candidate is an earlier copy, or a fork: nothing to compare.
  assert.equal(compareReceipts(await check(full), await check(cut(3))).reason, 'forked');
});

test('two forks of one plan are not compared', async () => {
  const lock = baseLock(4, (l) => { l.cost = null; l.interventions = null; });
  const make = (second) => makeImportReceipt({ lock, N: 5, attempts: [run('PPPP'), run(second), run('PPPP')] });
  assert.equal(compareReceipts(await check(await make('PPPP')), await check(await make('FPPP'))).reason, 'forked');
});

// r3.6: a candidate whose lock has more cases than the baseline's. names: the case IDs, in the order of the lock.
const named = (names, more = () => {}) => (l) => { l.set.case_ids = names; more(l); };

test('r3.6: new cases are left out wherever they sort, and the answer is the one of the old cases alone', async () => {
  let seed = 7;
  const draw = (n) => { seed = (seed * 48271) % 2147483647; return seed % n; };
  const all = Array.from({ length: 26 }, (_, i) => `case-${String.fromCharCode(97 + i)}`);
  // One case of one run: right in so many of 10, with a cost and a human now and then. A new case is as bad as it gets.
  const cell = (right) => {
    const verdict = draw(10) < right ? 'pass' : ['fail', 'error', 'missing'][draw(3)];
    return verdict === 'missing' ? { verdict, cost: null, human: null } : { verdict, cost: draw(300) === 0 ? null : `0.0${1 + draw(9)}`, human: draw(5) === 0 ? 1 : 0 };
  };
  const side = async (names, runs) => check(await receipt(runs.map((r) => ({ verdict: names.map((id) => r[id].verdict), cost: names.map((id) => r[id].cost), interventions: names.map((id) => r[id].human) })),
    { cost: 1, human: true, edit: named(names) }));
  const seen = new Set();
  for (let i = 0; i < 40; i++) {
    const added = all.filter((id, k) => k === i % 26 || draw(4) === 0);
    const old = all.filter((id) => !added.includes(id));
    const runs = (right) => Array.from({ length: 3 + draw(3) }, () => Object.fromEntries(all.map((id) => [id, added.includes(id) ? { verdict: 'fail', cost: '9', human: 5 } : cell(right)])));
    const [before, after] = [await side(old, runs(9)), runs([10, 9, 6, 3][i % 4])];
    const [wide, narrow] = [compareReceipts(before, await side(all, after)), compareReceipts(before, await side(old, after))];
    assert.deepEqual([wide.added_cases, wide.cases, narrow.added_cases, narrow.reason], [added.length, old.length, 0, null]);
    // Every new case fails, so none of them passed. Only whether most results are errors or missing is a question about all cases.
    assert.deepEqual({ ...wide, added_cases: 0, results: null }, { ...narrow, results: null }, `draw ${i}: ${added}`);
    for (const c of Object.values(wide.claims)) seen.add(c.state);
  }
  assert.ok(seen.size >= 3, [...seen].join());
});

test('r3.6: a broken case keeps its name when new ones sort before it, and a copy is found by its export', async () => {
  const before = await check(await receipt(times(5, 'PPPP', { exportText: '{"copied":1}' }).map((r, i) => (i === 1 ? r : run('PPPP'))), { human: true, edit: named(['b', 'd', 'f', 'h']) }));
  const after = await check(await receipt([...times(4, 'FPFFPPF', { interventions: [3, 0, 3, 1, 0, 0, 3] }), run('PPFFPPP', { interventions: [3, 0, 3, 1, 0, 0, 3], exportText: '{"copied":1}' })],
    { human: true, edit: named(['a', 'b', 'c', 'd', 'f', 'h', 'z']) }));
  const got = compareReceipts(before, after);
  const { pass_rate: p, interventions: h } = got.claims;
  // Of the new cases a, c and z, two passed once.
  assert.deepEqual([got.reason, got.cases, got.added_cases, got.added_passed, got.copies], [null, 4, 3, 2, [{ seq: 5, same_as: 2 }]]);
  assert.deepEqual([p.baseline, p.candidate, p.newly_broken.ids], [[1n, 1n], [3n, 4n], ['d']]);
  // The third claim still reads the other way: the share of case runs that needed a human.
  assert.deepEqual([h.baseline, h.candidate, h.newly_broken.ids], [[0n, 1n], [1n, 4n], ['d']]);
});

test('r3.6: only new cases are allowed, nothing else', async () => {
  const of = async (names, more, opts = {}) => check(await receipt(times(3, P(names.length)), { edit: named(names, more), ...opts }));
  const base = await of(['b', 'd', 'f']);
  const reason = async (...given) => compareReceipts(base, await of(...given)).reason;
  assert.equal(await reason(['a', 'b', 'd', 'f']), null);
  // The set around the new cases may have another name, version and digest. The baseline's tolerance counts, as before.
  assert.equal(await reason(['b', 'c', 'd', 'f'], (l) => { Object.assign(l.set, { name: 'grown', tool_ref: null, content_sha256: 'a'.repeat(64) }); l.tolerance.pass_rate = '0.5'; }), null);
  assert.deepEqual(compareReceipts(base, await of(['b', 'c', 'd', 'f'], (l) => { l.tolerance.pass_rate = '0.5'; })).claims.pass_rate.tolerance, [0n, 1n]);
  // Whether the test data changed can only be said when both sets carry a digest.
  const [one, two] = ['a', 'b'].map((c) => (l) => { l.set.content_sha256 = c.repeat(64); });
  const [grown, plain] = [['b', 'c', 'd', 'f'], ['b', 'd', 'f']];
  const changed = async (before, after) => compareReceipts(await of(plain, before), await of(grown, after)).data_changed;
  assert.deepEqual([await changed(one, two), await changed(one, one), await changed(one), await changed(undefined, two), await changed()], [true, false, false, false, false]);
  for (const [what, names, more] of [
    ['a case is gone', ['b', 'd']], ['one gone, two new', ['a', 'b', 'c', 'd']], ['one renamed', ['b', 'd', 'g']],
    ['the same cases under another name', ['b', 'd', 'f'], (l) => { l.set.name = 'grown'; }],
    ['a new case and another pass rule', ['a', 'b', 'd', 'f'], (l) => { l.pass_rule.conditions[0].value = '0.5'; }],
    ['a new case and a claim more', ['a', 'b', 'd', 'f'], (l) => { l.interventions = baseLock().interventions; }],
  ]) assert.equal(await reason(names, more), 'different_lock', what);
  assert.equal(compareReceipts(await of(['a', 'b', 'd', 'f']), base).reason, 'different_lock', 'the baseline has more cases');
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

// The 0.2 vectors hold for what 0.3 keeps: what stops a comparison. Their sides have 1 or 2 runs, so every
// claim that is compared at all has too few runs.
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
    const few = Math.min(got.runs.baseline, got.runs.candidate) < 3;
    for (const claim of ['pass_rate', 'cost', 'interventions']) {
      assert.equal(got.claims[claim] === null, want[claim] === null, claim);
      if (few && got.claims[claim] !== null) assert.equal(got.claims[claim].reason, 'too_few_runs');
    }
  });
}

test('the dataset file that a plan recorded: its digest, and nothing from a setup that breaks the rules of its format', () => {
  const [a, b, wide] = ['a'.repeat(64), 'b'.repeat(64), '\u{1f600}'.repeat(256)];
  const good = { format: 'tallylock.setup.v1', dataset: { name: 'x', version: '1', sha256: a }, harness: { name: 'h', version: '2' }, model: { name: 'm', revision: 'r' },
    prompt_template_sha256: b, decoding: { temperature: '0.2', top_k: 40, stream: false, stop: '' }, notes: 'n'.repeat(4096) };
  for (const setup of [good, { dataset: { sha256: a } }, { dataset: { name: wide, sha256: a } }]) assert.equal(recordedDataset(setup), a);
  for (const none of [undefined, null, 7, '', [], {}, { dataset: {} }, { dataset: { name: 'x' } }]) assert.equal(recordedDataset(none), null);
  const bad = [['format', 'tallylock.setup.v2'], ['other', {}], ['__proto__', {}], ['dataset', null], ['dataset', { sha256: a, path: 'x' }], ['dataset', { sha256: a.toUpperCase() }], ['dataset', { sha256: null }],
    ['dataset', { name: '', sha256: a }], ['dataset', { name: `${wide}x`, sha256: a }], ['dataset', { name: 7, sha256: a }], ['harness', { name: 'h', sha256: a }], ['harness', 'h'], ['model', { version: '1' }],
    ['prompt_template_sha256', 'b'], ['prompt_template_sha256', null], ['notes', ''], ['notes', 'n'.repeat(4097)], ['notes', 1], ['decoding', []], ['decoding', { '': 1 }], ['decoding', { ['k'.repeat(65)]: 1 }],
    ['decoding', { a: null }], ['decoding', { a: 'x'.repeat(257) }], ['decoding', { a: {} }], ['decoding', Object.fromEntries(Array.from({ length: 65 }, (_, i) => [`k${i}`, i]))]];
  for (const [key, value] of bad) assert.equal(recordedDataset(Object.defineProperty({ ...good }, key, { value, enumerable: true, configurable: true })), null, `${key} ${JSON.stringify(value).slice(0, 60)}`);
});
