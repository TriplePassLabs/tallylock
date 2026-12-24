// Step 2: the import row (5.1), the three claim grammars and the claim set (3.1 to 3.5), from the
// spec's own examples until the Python vectors arrive.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { makeImportReceipt, baseLock, tailOf, ruleOf, check, checkFull, verdicts } from './helpers/make_import.mjs';
import { lockError } from '../../web/verify/imports.js';
import { parseClaimSet, scaled, atto, formatMillionths, CLAIM_TYPES } from '../../web/verify/claim.js';
import { headline } from '../../web/verify/words.js';
import { SAID } from './helpers/verdicts.mjs';

const K200 = 200;

// The Goal section's receipt: 200 cases, 5 completed attempts passing 180, 182, 182, 184 and 184,
// 7 errors and 3 missing over the slots; 31 runs needed a human (3 of them missing), 40 interventions.
async function goalReceipt({ withMissing }) {
  const lock = baseLock(K200);
  const pass = [180, 182, 182, 184, 184];
  const costs = ['0.79236', '0.75', '0.75', '0.77358', '0.77358'];
  // needed per attempt: 9 (3 missing + 6), 6, 6, 5, 5; twelve slots count 2, the rest 1.
  const needed = [6, 6, 6, 5, 5];
  let twos = 12;
  const attempts = pass.map((p, i) => {
    const missing = withMissing && i === 0 ? 3 : 0;
    const error = i === 1 ? 7 : withMissing || i !== 0 ? 0 : 3;
    const v = verdicts({ pass: p, error, missing, fail: K200 - p - error - missing });
    const cost = v.map((x, k) => (x === 'missing' ? null : k === 0 ? costs[i] : '0'));
    const interventions = v.map((x, k) => {
      if (x === 'missing') return null;
      if (k >= needed[i]) return 0;
      return twos-- > 0 ? 2 : 1;
    });
    return { verdict: v, cost, interventions };
  });
  return makeImportReceipt({ lock, attempts });
}

test('Goal example lines parse and recompute: pass rate and intervention with 3 missing', async () => {
  const outer = await goalReceipt({ withMissing: true });
  const tail = await tailOf(outer);
  const pass = `pass rate 0.912 mean ± 0.011 (95% CI), worst 0.900; 912 of 1000 case runs passed, 7 errors, 3 missing; 5 runs, 5 completed, 0 failed; ${tail}`;
  const intv = `human intervention rate 0.031 (31 of 1000 case runs, 3 of them missing, 40 interventions), worst 0.045; rule ${await ruleOf(outer)}; 5 runs, 5 completed, 0 failed; ${tail}`;
  for (const claim of [pass, intv, `${pass} | ${intv}`]) {
    const r = await check(outer, claim);
    assert.equal(r.import, 'consistent');
    assert.deepEqual([r.claim, r.claim_fields, r.exit_code], ['match', [], 0], claim);
  }
  assert.equal(parseClaimSet(pass)[0].type, 'pass_rate');
});

test('Goal example cost line recomputes on the same runs with no missing case (3 errors instead)', async () => {
  const outer = await goalReceipt({ withMissing: false });
  const tail = await tailOf(outer);
  const cost = `cost per finished task 0.004210 USD, worst 0.004402 USD; total 3.839520 USD, 912 finished of 1000 case runs, 0 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; ${tail}`;
  const r = await check(outer, cost);
  assert.deepEqual([r.claim, r.claim_fields, r.claim_segments], ['match', [], [{ segment: 1, type: 'cost', state: 'match', fields: [] }]]);
  const pass = `pass rate 0.912 mean ± 0.011 (95% CI), worst 0.900; 912 of 1000 case runs passed, 10 errors, 0 missing; 5 runs, 5 completed, 0 failed; ${tail}`;
  const intv = `human intervention rate 0.028 (28 of 1000 case runs, 0 of them missing, 40 interventions), worst 0.030; rule ${await ruleOf(outer)}; 5 runs, 5 completed, 0 failed; ${tail}`;
  const set = `${pass} | ${cost} | ${intv}`;
  const s = await check(outer, set);
  assert.deepEqual([s.claim, s.exit_code, s.claim_segments.map((x) => x.type)], ['match', 0, ['pass_rate', 'cost', 'intervention']]);
  // With 3 missing, the old Goal cost line said 0 with unknown cost: missing is always unknown.
  const withMissing = await goalReceipt({ withMissing: true });
  const t2 = await tailOf(withMissing);
  const c = await check(withMissing, cost.replace(tail, t2));
  assert.deepEqual(c.claim_fields.map((x) => x.field), ['pbound', 'wbound', 'tbound', 'unknown']);
  // Build note 13: the Goal cost line, as fixed in the spec, recomputes on the same receipt as the other two.
  const goal = `cost per finished task at least 0.004210 USD, worst at least 0.004402 USD; total at least 3.839520 USD, 912 finished of 1000 case runs, 3 with unknown cost; scope task; 5 runs, 5 completed, 0 failed; ${t2}`;
  const goalPass = `pass rate 0.912 mean ± 0.011 (95% CI), worst 0.900; 912 of 1000 case runs passed, 7 errors, 3 missing; 5 runs, 5 completed, 0 failed; ${t2}`;
  const goalIntv = `human intervention rate 0.031 (31 of 1000 case runs, 3 of them missing, 40 interventions), worst 0.045; rule ${await ruleOf(withMissing)}; 5 runs, 5 completed, 0 failed; ${t2}`;
  const g = await check(withMissing, `${goalPass} | ${goal} | ${goalIntv}`);
  assert.deepEqual([g.claim, g.claim_fields, g.exit_code], ['match', [], 0]);
});

// A small lock (4 cases) and helpers for the row and claim cases below.
const V = (p, f = 0, e = 0, m = 0) => verdicts({ pass: p, fail: f, error: e, missing: m });
const row = (r) => [r.import, r.import_reason, r.import_seq];
const small = (attempts, edit) => makeImportReceipt({ lock: baseLock(4, edit), attempts });

test('lock table and Supports lines (I1)', () => {
  const bad = (edit) => lockError(baseLock(4, edit));
  assert.equal(bad(), null);
  assert.equal(bad((l) => { l.profile = 'deepeval-test-run-v1'; l.interventions = null; }), 'cost.basis'); // tool_docs
  assert.equal(bad((l) => { l.profile = 'deepeval-test-run-v1'; l.interventions = null; l.cost.basis = 'lock_declared'; }), null);
  assert.equal(bad((l) => { l.profile = 'langsmith-runs-v1'; l.interventions = null; l.cost.scope = 'task_and_eval'; }), 'cost.scope');
  assert.equal(bad((l) => { l.cost.currency = 'EUR'; }), 'cost.currency');
  assert.equal(bad((l) => { l.extra = 1; }), 'lock');
  assert.equal(bad((l) => { l.set.extra = 1; }), 'set');
  assert.equal(bad((l) => { l.format = 'tallylock.lock.v2'; }), 'format');
  assert.equal(bad((l) => { l.profile = 'phoenix-experiment-v2'; }), 'profile');
  assert.equal(bad((l) => { l.profile = 'toString'; }), 'profile');
  assert.equal(bad((l) => { l.set.case_ids.reverse(); }), 'set.case_ids');
  assert.equal(bad((l) => { l.set.case_ids[1] = l.set.case_ids[0]; }), 'set.case_ids');
  assert.equal(bad((l) => { l.set.case_count = 5; }), 'set.case_ids');
  assert.equal(bad((l) => { l.set.case_count = 0; l.set.case_ids = []; }), 'set.case_count');
  assert.equal(bad((l) => { l.set.case_ids[3] = 'x'.repeat(129); }), 'set.case_ids');
  assert.equal(bad((l) => { l.set.case_ids[3] = 'x'.repeat(128); }), null);
  assert.equal(bad((l) => { l.set.case_ids[3] = 'case​'; }), 'set.case_ids');
  assert.equal(bad((l) => { l.set.case_ids[3] = 'case '; }), 'set.case_ids');
  assert.equal(bad((l) => { l.set.content_sha256 = 'A'.repeat(64); }), 'set.content_sha256');
  assert.equal(bad((l) => { l.set.tool_ref = ''; }), 'set.tool_ref');
  for (const value of ['0.10', '1.0', '-0', '01', '1e3', '.5', '0.1234567890123456789', '12345678901234567']) {
    assert.equal(bad((l) => { l.pass_rule.conditions[0].value = value; }), 'pass_rule.conditions', value);
  }
  for (const value of ['-0.5', '0', '-12', '0.123456789012345678', '1234567890123456']) {
    assert.equal(bad((l) => { l.pass_rule.conditions[0].value = value; }), null, value);
  }
  assert.equal(bad((l) => { l.pass_rule.conditions[0].test = '=>'; }), 'pass_rule.conditions');
  assert.equal(bad((l) => { l.pass_rule.conditions = []; }), 'pass_rule.conditions');
  const label = { name: 'grade', source: 'human', label_in: ['A', 'B'] };
  assert.equal(bad((l) => { l.pass_rule.conditions.push(label); }), null);
  assert.equal(bad((l) => { l.pass_rule.conditions.push({ ...label, label_in: ['A', 'A'] }); }), 'pass_rule.conditions');
  assert.equal(bad((l) => { l.profile = 'braintrust-events-v1'; l.pass_rule.conditions.push(label); }), 'pass_rule.conditions');
  assert.equal(bad((l) => { l.profile = 'otlp-json-v1'; l.options = { case_id_attribute: 'case.id', cost_attribute: null }; l.cost.basis = 'lock_declared'; }), null);
  assert.equal(bad((l) => { l.profile = 'otlp-json-v1'; l.options = { case_id_attribute: 'case.id', cost_attribute: null }; l.cost.basis = 'lock_declared'; l.pass_rule.conditions[0].source = 'human'; }), 'pass_rule.conditions');
  assert.equal(bad((l) => { l.profile = 'otlp-json-v1'; l.cost.basis = 'lock_declared'; }), 'options');
  assert.equal(bad((l) => { l.options = { case_id_attribute: 'x', cost_attribute: null }; }), 'options');
  assert.equal(bad((l) => { l.interventions.matchers.push({ field: 'tag', equals: 'x' }); }), 'interventions.matchers');
  assert.equal(bad((l) => { l.interventions.matchers.push({ field: 'attribute', key: 'k', equals: 'v' }); }), null);
  assert.equal(bad((l) => { l.interventions.matchers.push({ field: 'attribute', equals: 'v' }); }), 'interventions.matchers');
  assert.equal(bad((l) => { l.tolerance.pass_rate = '1'; l.tolerance.cost_per_finished_task = '1000'; }), null);
  assert.equal(bad((l) => { l.tolerance.pass_rate = '1.5'; }), 'tolerance.pass_rate');
  assert.equal(bad((l) => { l.tolerance.cost_per_finished_task = '1000.1'; }), 'tolerance.cost_per_finished_task');
});

test('the lock table and the closed form of deepeval-test-run-v2', async () => {
  const V2 = 'deepeval-test-run-v2';
  const own = (edit = () => {}) => (l) => { l.profile = V2; l.pass_rule.conditions = [{ name: 'success', source: 'any', test: '==', value: '1' }]; l.cost = null; l.interventions = null; edit(l); };
  const bad = (edit) => lockError(baseLock(4, own(edit)));
  assert.equal(bad(), null);
  for (const scope of ['task', 'task_and_eval']) assert.equal(bad((l) => { l.cost = { currency: 'USD', basis: 'lock_declared', scope }; }), null);
  assert.equal(bad((l) => { l.cost = { currency: 'USD', basis: 'tool_docs', scope: 'task' }; }), 'cost.basis');
  for (const field of ['tag', 'metadata']) assert.equal(bad((l) => { l.interventions = { matchers: [{ field, ...(field === 'tag' ? {} : { key: 'k' }), equals: 'v' }] }; }), null);
  assert.equal(bad((l) => { l.interventions = { matchers: [{ field: 'event_name', equals: 'v' }] }; }), 'interventions.matchers');
  assert.equal(bad((l) => { l.pass_rule.conditions[0].source = 'automated'; }), null);
  assert.equal(bad((l) => { l.pass_rule.conditions[0].source = 'human'; }), 'pass_rule.conditions');
  assert.equal(bad((l) => { l.pass_rule.conditions = [{ name: 'x', source: 'any', label_in: ['a'] }]; }), 'pass_rule.conditions');
  assert.equal(bad((l) => { l.options = { a: 1 }; }), 'options');
  // The same list pins the Python verifier.
  const parts = JSON.parse(readFileSync(new URL('../vectors/evaltool/tool-part.json', import.meta.url), 'utf8'));
  for (const { name, verdict, tool_disagreements, tool, field } of parts) {
    const outer = await makeImportReceipt({ lock: baseLock(3, own()), attempts: [{ verdict, editCr: (cr) => Object.assign(cr, { tool_disagreements, tool }) }] });
    const { state, reason, field: at } = (await checkFull(outer)).import;
    assert.deepEqual([state, reason ?? null, at ?? null], field === null ? ['consistent', null, null] : ['inconsistent', 'case_results_malformed', field], name);
  }
  assert.ok(parts.length >= 51);
  // A line to paste names the profile.
  const claimed = await makeImportReceipt({ lock: baseLock(3, own()), attempts: [{ verdict: V(2, 1), editCr: (cr) => { cr.tool = { success: [true, true, false], metrics: null, case_metrics: null }; } }] });
  const tail = await tailOf(claimed);
  assert.match(tail, /^via deepeval-test-run-v2; /);
  const line = await check(claimed, passLine(tail, '0.667 mean (no interval), worst 0.667; 2 of 3 case runs passed, 0 errors, 0 missing'));
  assert.deepEqual([line.claim, line.claim_fields, line.exit_code], ['match', [], 0]);
  // The part belongs to this profile alone, and it has to be there.
  const one = async (edit, editCr) => (await checkFull(await makeImportReceipt({ lock: baseLock(3, edit), attempts: [{ verdict: V(3), editCr }] }))).import.field ?? null;
  const tool = { success: [true, true, true], metrics: null, case_metrics: null };
  assert.deepEqual([await one(own(), (cr) => { cr.tool = tool; }), await one(own()), await one(own(), (cr) => { cr.tool = tool; cr.more = 1; }), await one((l) => { l.cost = null; l.interventions = null; }, (cr) => { cr.tool = tool; })],
    [null, 'case_results', 'case_results', 'case_results']);
});

test('import row field: a lock that is not the closed table is named lock (build note 17)', async () => {
  const r = await check(await makeImportReceipt({ lock: baseLock(4, (l) => { l.extra = 1; }), attempts: [{ verdict: V(4) }] }));
  assert.deepEqual([r.import, r.import_reason, r.import_field], ['inconsistent', 'lock_invalid', 'lock']);
});

test('import row: consistent, and not an import plan for a 1A file', async () => {
  const ok = await check(await small([{ verdict: V(3, 1) }]));
  assert.deepEqual(row(ok), ['consistent', null, null]);
  const plain = await check(await makeImportReceipt({ lock: null, attempts: [{ verdict: [] }] }));
  assert.deepEqual(row(plain), ['not_an_import_plan', null, null]);
});

test('import row: one case per reason I1 to I8, first failure in seq order', async () => {
  const cases = [
    [await makeImportReceipt({ lock: baseLock(4, (l) => { l.profile = 'deepeval-test-run-v1'; l.interventions = null; }), attempts: [{ verdict: V(4) }] }),
      'lock_invalid', null],
    [await small([{ verdict: V(4) }, { verdict: V(4), noScore: true, exportText: '{"b":1}' }]), 'case_results_missing', 2],
    [await small([{ verdict: V(4), scoreText: '{ "x": 1 }' }]), 'case_results_malformed', 1],
    [await small([{ verdict: V(4), editCr: (cr) => { cr.verdict = cr.verdict.slice(1); cr.error.pop(); cr.human.pop(); } }]), 'case_results_malformed', 1],
    [await small([{ verdict: V(3, 0, 1), editCr: (cr) => { cr.error[3] = null; } }]), 'case_results_malformed', 1],
    [await small([{ verdict: V(4), editCr: (cr) => { cr.lock_sha256 = '0'.repeat(64); } }]), 'case_results_lock', 1],
    [await small([{ verdict: V(4), editCr: (cr) => { cr.profile = 'langsmith-runs-v1'; } }]), 'case_results_lock', 1],
    [await small([{ verdict: V(3, 1), aggregate: { numerator: 4, denominator: 4 }, editCr: (cr) => { cr.aggregate.numerator = 4; } }]), 'case_results_aggregate', 1],
    [await small([{ verdict: V(4), cost: ['0.10', '0', '0', '0'] }]), 'case_results_malformed', 1],
    [await small([{ verdict: V(4), cost: ['1000000000', '0', '0', '0'] }]), 'case_results_malformed', 1],
    [await small([{ verdict: V(3, 0, 0, 1), interventions: [0, 0, 0, 0] }]), 'case_results_malformed', 1],
    [await small([{ verdict: V(4), interventions: [null, 0, 0, 0] }]), 'case_results_malformed', 1],
    [await small([{ verdict: V(4) }, { outcome: 'failed', verdict: [], scoreText: '{}' }]), 'case_results_unexpected', 2],
    [await small([{ verdict: V(4), editCr: (cr) => { cr.source.files[0].bytes += 1; } }]), 'case_results_source', 1],
    [await small([{ verdict: V(4) }, { verdict: V(3, 1) }, { verdict: V(2, 2) }, { verdict: V(1, 3), exportText: '{"export":2}' }]),
      'case_results_duplicate_source', 4],
  ];
  for (const [outer, reason, seq] of cases) {
    const r = await check(outer);
    assert.deepEqual([r.integrity, ...row(r)], ['intact', 'inconsistent', reason, seq], reason);
    assert.equal(r.exit_code, 2);
    assert.equal(r.claim, 'no_claim');
    assert.equal(r.proofs.code, 2);
  }
  // 2 also wins over the 3 of a damaged timestamp.
  const [outer] = cases.at(-1);
  outer.heads = [{ seq: 1, ots: null, tsr: ['AAAA'] }];
  const r = await checkFull(outer);
  assert.deepEqual([r.proofs.code, r.proofs.time.tokens[0].reason, headline(r)], [2, 'malformed', [SAID.import, 'state-bad']]);
});

test('import row: replays, run references and the pair cases', async () => {
  // Five completed attempts reusing one export: reported at seq 2.
  const five = await small(Array.from({ length: 5 }, () => ({ verdict: V(4), exportText: '{"same":1}' })));
  assert.deepEqual(row(await check(five)), ['inconsistent', 'case_results_duplicate_source', 2]);
  // A replayed export in a failed attempt is allowed.
  const failed = await small([{ verdict: V(4), exportText: '{"same":1}' }, { outcome: 'failed', verdict: [], exportText: '{"same":1}' }]);
  assert.deepEqual(row(await check(failed)), ['consistent', null, null]);
  // LangSmith and Braintrust run references must differ; DeepEval's identifier may repeat.
  for (const [profile, state] of [['langsmith-runs-v1', 'inconsistent'], ['braintrust-events-v1', 'inconsistent'], ['deepeval-test-run-v1', 'consistent']]) {
    const lock = baseLock(4, (l) => { l.profile = profile; l.interventions = null; l.cost.basis = 'lock_declared'; });
    const outer = await makeImportReceipt({ lock, attempts: [{ verdict: V(4), runRef: 'exp-1' }, { verdict: V(3, 1), runRef: 'exp-1' }] });
    const r = await check(outer);
    assert.equal(r.import, state, profile);
    if (state === 'inconsistent') assert.deepEqual([r.import_reason, r.import_seq], ['case_results_duplicate_source', 2]);
  }
  const nullRefs = await makeImportReceipt({ lock: baseLock(4, (l) => { l.profile = 'langsmith-runs-v1'; l.interventions = null; }),
    attempts: [{ verdict: V(4) }, { verdict: V(3, 1) }] });
  assert.equal((await check(nullRefs)).import, 'consistent');
  // I3 and I5 in one attempt reports I3; I5 in attempt 1 and I3 in attempt 2 reports I5 at seq 1.
  const i3i5 = await small([{ verdict: V(3, 1), aggregate: { numerator: 4, denominator: 4 }, editCr: (cr) => { cr.aggregate.numerator = 4; cr.extra_rows = -1; } }]);
  assert.deepEqual(row(await check(i3i5)), ['inconsistent', 'case_results_malformed', 1]);
  const i5then3 = await small([
    { verdict: V(3, 1), aggregate: { numerator: 4, denominator: 4 }, editCr: (cr) => { cr.aggregate.numerator = 4; } },
    { verdict: V(4), editCr: (cr) => { cr.extra_rows = -1; } },
  ]);
  assert.deepEqual(row(await check(i5then3)), ['inconsistent', 'case_results_aggregate', 1]);
});

test('identical_case_results: disclosed, never a failure', async () => {
  const two = await small([{ verdict: V(3, 1) }, { verdict: V(3, 1) }]);
  const r = await checkFull(two);
  assert.deepEqual([r.import.state, r.identical_case_results, r.proofs.code], ['consistent', [{ seq: 2, same_as: 1 }], 0]);
  const three = await small([{ verdict: V(3, 1) }, { verdict: V(2, 2) }, { verdict: V(3, 1) }]);
  assert.deepEqual((await check(three)).identical_case_results, [{ seq: 3, same_as: 1 }]);
  const costs = await small([{ verdict: V(3, 1) }, { verdict: V(3, 1), cost: ['0.5', '0', '0', '0'] }]);
  assert.deepEqual((await check(costs)).identical_case_results, []);
});

// Lines built from parts, so each case states only the numbers it is about.
const passLine = (t, body, runs = '1 runs, 1 completed, 0 failed') => `pass rate ${body}; ${runs}; ${t}`;
const costLine = (t, body, runs = '1 runs, 1 completed, 0 failed') => `cost per finished task ${body}; ${runs}; ${t}`;
const intvLine = (t, rule, body, runs = '1 runs, 1 completed, 0 failed') => `human intervention rate ${body}; rule ${rule}; ${runs}; ${t}`;

test('all attempts failed: none values, no interval, nothing in the total', async () => {
  const outer = await small([{ outcome: 'failed', verdict: [] }, { outcome: 'failed', verdict: [] }]);
  const t = await tailOf(outer);
  const runs = '2 runs, 0 completed, 2 failed';
  const set = [
    passLine(t, 'none mean (no interval), worst none; 0 of 0 case runs passed, 0 errors, 0 missing', runs),
    costLine(t, 'none USD, worst none USD; total 0.000000 USD, 0 finished of 0 case runs, 0 with unknown cost; scope task', runs),
    intvLine(t, await ruleOf(outer), 'none (0 of 0 case runs, 0 of them missing, 0 interventions), worst none', runs),
  ].join(' | ');
  const r = await check(outer, set);
  assert.deepEqual([r.import, r.claim, r.claim_fields], ['consistent', 'match', []]);
});

test('cost: unknown costs make lower bounds, finished 0 makes worst unbounded', async () => {
  const outer = await small([
    { verdict: V(2, 1, 0, 1), cost: ['0.001', '0.002', '0.0000003', null] },
    { verdict: V(0, 4), cost: ['0.01', '0', '0', '0'] },
  ]);
  const t = await tailOf(outer);
  const runs = '2 runs, 2 completed, 0 failed';
  // total 0.0130003 (at least, rounded down), per 0.0130003 / 2 = 0.00650015 (at least, down).
  const line = costLine(t, 'at least 0.006500 USD, worst unbounded USD; total at least 0.013000 USD, 2 finished of 8 case runs, 1 with unknown cost; scope task', runs);
  assert.deepEqual((await check(outer, line)).claim, 'match');
  const flip = await check(outer, line.replace('at least 0.006500', '0.006500'));
  assert.deepEqual(flip.claim_fields, [{ segment: 1, field: 'pbound' }]);
  // A worst lower bound: every attempt finished something and one has an unknown cost.
  const lb = await small([{ verdict: V(1, 2, 0, 1), cost: ['0.0000019', '0', '0', null] }, { verdict: V(1, 3), cost: ['0.0000001', '0', '0', '0'] }]);
  const t2 = await tailOf(lb);
  const want = costLine(t2, 'at least 0.000001 USD, worst at least 0.000001 USD; total at least 0.000002 USD, 2 finished of 8 case runs, 1 with unknown cost; scope task', runs);
  assert.equal((await check(lb, want)).claim, 'match');
});

test('cost: USD as declared and task and eval; money rounds half to even when exact', async () => {
  const lock = baseLock(4, (l) => { l.profile = 'deepeval-test-run-v1'; l.interventions = null; l.cost = { currency: 'USD', basis: 'lock_declared', scope: 'task_and_eval' }; });
  const at = async (c, body) => {
    const outer = await makeImportReceipt({ lock, attempts: [{ verdict: V(1, 3), cost: [c, '0', '0', '0'] }] });
    return check(outer, costLine(await tailOf(outer), body));
  };
  assert.equal((await at('0.0000005', '0.000000 USD as declared, worst 0.000000 USD as declared; total 0.000000 USD as declared, 1 finished of 4 case runs, 0 with unknown cost; scope task and eval')).claim, 'match');
  assert.equal((await at('0.0000015', '0.000002 USD as declared, worst 0.000002 USD as declared; total 0.000002 USD as declared, 1 finished of 4 case runs, 0 with unknown cost; scope task and eval')).claim, 'match');
  const r = await at('0.0000015', '0.000002 USD, worst 0.000002 USD as declared; total 0.000002 USD as declared, 1 finished of 4 case runs, 0 with unknown cost; scope task');
  assert.deepEqual(r.claim_fields, [{ segment: 1, field: 'currency' }, { segment: 1, field: 'scope' }]);
});

test('rates round half to even on the exact fraction', async () => {
  const K = 2000;
  for (const [p, shown] of [[1, '0.000'], [3, '0.002'], [5, '0.002'], [7, '0.004']]) {
    const outer = await makeImportReceipt({ lock: baseLock(K, (l) => { l.cost = null; l.interventions = null; }), attempts: [{ verdict: V(p, K - p) }] });
    const line = passLine(await tailOf(outer), `${shown} mean (no interval), worst ${shown}; ${p} of ${K} case runs passed, 0 errors, 0 missing`);
    assert.equal((await check(outer, line)).claim, 'match', `${p}/${K}`);
  }
});

test('pass rate interval equals the classic interval at the T-table row edges', async () => {
  const { tally, formatThousandths } = await import('../../web/verify/claim.js');
  for (const n of [2, 31, 32, 41, 121, 501]) {
    const attempts = Array.from({ length: n }, (_, i) => ({ verdict: V(i % 5, 4 - (i % 5)) }));
    attempts.forEach((a, i) => { a.exportText = `{"run":${i}}`; });
    const outer = await small(attempts, (l) => { l.cost = null; l.interventions = null; });
    const lines = outer.ledger.map((l) => JSON.parse(l));
    const classic = tally(lines);
    const r = await checkFull(outer, passLine(await tailOf(outer),
      `${formatThousandths(classic.mean)} mean ± ${formatThousandths(classic.half)} (95% CI), worst 0.000; ${lines.reduce((s, l) => s + l.score.numerator, 0)} of ${4 * n} case runs passed, 0 errors, 0 missing`,
      `${n} runs, ${n} completed, 0 failed`));
    assert.deepEqual([r.claim, r.claim_fields], ['match', []], `n=${n}`);
  }
});

test('claim sets: order, separators, classic alone, no-lock plan, disabled claim types', async () => {
  const { autoClaim } = await import('./helpers/make_receipt.mjs');
  const outer = await small([{ verdict: V(3, 1) }]);
  const t = await tailOf(outer);
  const classic = await autoClaim(outer, outer.ledger);
  const pass = passLine(t, '0.750 mean (no interval), worst 0.750; 3 of 4 case runs passed, 0 errors, 0 missing');
  const cost = costLine(t, '0.000000 USD, worst 0.000000 USD; total 0.000000 USD, 3 finished of 4 case runs, 0 with unknown cost; scope task');
  const intv = intvLine(t, await ruleOf(outer), '0.000 (0 of 4 case runs, 0 of them missing, 0 interventions), worst 0.000');
  for (const set of [classic, pass, `${classic} | ${pass}`, `${pass} | ${intv}`, `${classic} | ${pass} | ${cost}`, `${classic} | ${pass} | ${cost} | ${intv}`]) {
    const r = await check(outer, set);
    assert.deepEqual([r.claim, r.exit_code], ['match', 0], set);
  }
  const four = await check(outer, `${classic} | ${pass} | ${cost} | ${intv}`);
  assert.deepEqual(four.claim_segments.map((s) => s.type), ['classic', 'pass_rate', 'cost', 'intervention']);
  // A trailing or leading separator leaves an outer space, which the receipt-file claim field refuses (stage 20).
  assert.equal(parseClaimSet(`${pass} | `), null);
  assert.equal(parseClaimSet(`${pass} | ${cost} | ${intv} | ${classic} | ${pass}`), null);
  assert.equal((await check(outer, `${pass} | `)).reason, 'malformed');
  for (const set of [`${pass} | ${classic}`, `${pass} | ${pass}`, `${pass} |${cost}`, `${pass}| ${cost}`, `${pass} ${cost}`, `${pass} | | ${cost}`]) {
    const r = await check(outer, set);
    assert.deepEqual([r.claim, r.claim_segments, r.exit_code], ['not_a_claim', [], 3], set);
  }
  // Mismatch reasons name the segment when the set has more than one.
  const m = await check(outer, `${pass} | ${cost.replace('3 finished', '2 finished')}`);
  assert.deepEqual([m.claim, m.claim_fields, m.exit_code], ['mismatch', [{ segment: 2, field: 'finished' }], 3]);
  // A new segment on a plan with no lock: field lock.
  const plain = await makeImportReceipt({ lock: null, attempts: [{ verdict: [] }] });
  const p = await check(plain, `${await autoClaim(plain, plain.ledger)} | ${pass}`);
  assert.deepEqual([p.import, p.claim, p.claim_fields], ['not_an_import_plan', 'mismatch', [{ segment: 2, field: 'lock' }]]);
  // A cost or intervention segment on a lock that does not enable it: its currency or rule group (Build note 2).
  const off = await small([{ verdict: V(3, 1) }], (l) => { l.cost = null; l.interventions = null; });
  const t3 = await tailOf(off);
  const r = await check(off, `${cost.replace(t, t3)} | ${intv.replace(t, t3)}`);
  assert.deepEqual(r.claim_fields, [{ segment: 1, field: 'currency' }, { segment: 2, field: 'rule' }]);
});

test('every field of every grammar is compared, leading zeros never matter', async () => {
  const outer = await small([{ verdict: V(2, 1, 0, 1), interventions: [0, 2, 1, null] }, { verdict: V(3, 1), interventions: [0, 0, 0, 0] }]);
  const t = await tailOf(outer);
  const runs = '2 runs, 2 completed, 0 failed';
  const rule = await ruleOf(outer);
  const lines = {
    pass_rate: passLine(t, '0.625 mean ± 1.589 (95% CI), worst 0.500; 5 of 8 case runs passed, 0 errors, 1 missing', runs),
    cost: costLine(t, 'at least 0.000000 USD, worst at least 0.000000 USD; total at least 0.000000 USD, 5 finished of 8 case runs, 1 with unknown cost; scope task', runs),
    intervention: intvLine(t, rule, '0.375 (3 of 8 case runs, 1 of them missing, 3 interventions), worst 0.750', runs),
  };
  let mutations = 0;
  for (const [type, line] of Object.entries(lines)) {
    assert.equal((await check(outer, line)).claim, 'match', type);
    const grammar = CLAIM_TYPES.find(([name]) => name === type)[1];
    const m = new RegExp(grammar.source, 'd').exec(line);
    for (const [k, v] of Object.entries(m.groups)) {
      if (v === undefined || k === 'plans') continue;
      let changed;
      if (/^[0-9]+$/.test(v)) changed = String(BigInt(v) + 1n);
      else if (/^[0-9]+\.[0-9]+$/.test(v)) changed = v.replace(/.$/, (d) => String((Number(d) + 1) % 10));
      else if (/^[0-9a-f]{8}$/.test(v)) changed = v.replace(/^./, (d) => (d === 'a' ? 'b' : 'a'));
      else if (k === 'profile') changed = 'otlp-json-v1';
      else if (k.startsWith('currency')) changed = 'USD as declared';
      else if (k === 'scope') changed = 'task and eval';
      else if (k.endsWith('bound')) changed = '';
      else continue;
      const [from, to] = m.indices.groups[k];
      const mutated = line.slice(0, from) + changed + line.slice(to);
      assert.notEqual(parseClaimSet(mutated), null, mutated);
      const r = await check(outer, mutated);
      assert.ok(r.claim_fields.some((f) => f.field === k), `${type} ${k}: ${mutated} -> ${JSON.stringify(r.claim_fields)}`);
      mutations++;
    }
  }
  assert.equal(mutations, 54);
  const zeros = await check(outer, lines.pass_rate.replace('5 of 8', '0005 of 0008'));
  assert.equal(zeros.claim, 'match');
  const money = await check(outer, lines.cost.replace('total at least 0.000000', 'total at least 00.000000'));
  assert.equal(money.claim, 'match');
});

test('exact helpers: atto, scaled, millionths', () => {
  assert.equal(atto('0.1'), 10n ** 17n);
  assert.equal(atto('999999999.000000000000000001'), 999999999n * 10n ** 18n + 1n);
  assert.equal(scaled(1n, 2000n, 1000n), 0n);
  assert.equal(scaled(3n, 2000n, 1000n), 2n);
  assert.equal(scaled(19n, 10n ** 7n, 10n ** 6n, true), 1n);
  assert.equal(formatMillionths(4210n), '0.004210');
  assert.equal(formatMillionths(3839520n), '3.839520');
});
