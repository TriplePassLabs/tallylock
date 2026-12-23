// 0.3 P-5: the three new import profiles, re-derived from export bytes. The rules are those of
// docs/roadmap/V0.3_IMPORT_PROFILES.md; the numbers in the test names are its sections. The shared
// vectors run in reimport_vectors.test.mjs.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { importCases, caseResults, rederive } from '../../web/verify/reimport.js';
import { lockError } from '../../web/verify/imports.js';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { compareReceipts } from '../../web/verify/noise.js';
import { headline, compareHeadline } from '../../web/verify/words.js';
import { canonicalize } from '../../web/verify/canonical.js';
import { encodeBase64 } from '../../web/verify/base64.js';
import { makeImportReceipt } from './helpers/make_import.mjs';
import { toBytes } from './helpers/make_receipt.mjs';
import { SAID } from './helpers/verdicts.mjs';

const enc = (s) => new TextEncoder().encode(s);
const utf8 = (a, b) => Buffer.compare(Buffer.from(a), Buffer.from(b));
const COST = { currency: 'USD', basis: 'tool_docs' };
function lockOf(profile, cases, more = {}) {
  const defaults = {
    'cases-jsonl-v1': { conditions: [{ name: 'pass', source: 'any', test: '==', value: '1' }] },
    'inspect-log-v1': { conditions: [{ name: 'match', source: 'any', test: '==', value: '1' }] },
    'promptfoo-results-v1': { conditions: [{ name: 'success', source: 'any', test: '==', value: '1' }] },
    'deepeval-test-run-v2': { conditions: [{ name: 'success', source: 'any', test: '==', value: '1' }] },
  };
  const ids = [...cases].sort(utf8);
  const lock = {
    format: 'tallylock.lock.v1', profile, set: { name: 'set', tool_ref: null, content_sha256: null, case_count: ids.length, case_ids: ids },
    pass_rule: more.rule ? { conditions: [].concat(more.rule) } : defaults[profile], cost: more.scope ? { ...COST, scope: more.scope } : null,
    interventions: more.matchers ? { matchers: more.matchers } : null,
    options: {},
    tolerance: { pass_rate: '0', cost_per_finished_task: '0', intervention_rate: '0' },
  };
  assert.equal(lockError(lock), null);
  return lock;
}
const run = (lock, text) => importCases(lock, typeof text === 'string' ? enc(text) : text);
const reasonOf = (lock, text) => run(lock, text).reason;
const results = (lock, text) => {
  const got = run(lock, text);
  assert.equal(got.reason, undefined);
  return got.results;
};

// cases-jsonl-v1
const lines = (...rows) => rows.map((r) => (typeof r === 'string' ? r : JSON.stringify(r))).join('\n');
const cases = (ids, more) => lockOf('cases-jsonl-v1', ids, more);

test('2: the example of the document', () => {
  const lock = cases(['arith-1', 'arith-2', 'arith-3', 'arith-4'], { scope: 'task', matchers: [{ field: 'event_name', equals: 'human' }] });
  const got = results(lock, lines(
    '{"case": "arith-1", "pass": true, "scores": {"exact": 1}, "cost_usd": 0.0003, "run": "2026-12-21T09:00:00Z"}',
    '{"case": "arith-2", "pass": false, "human": true, "tags": ["slow"], "metadata": {"topic": "sums"}}',
    '{"case": "arith-3", "error": "the tool call timed out"}',
    '{"case": "other", "pass": true, "zeta": 1, "\\uffff": 2, "\\ud800\\udc00": 3}',
  ));
  assert.deepEqual(got, {
    source: { declared: { tool_version: null, run_ref: '2026-12-21T09:00:00Z', dataset_ref: null }, ignored_keys: ['zeta', '\uffff', '\u{10000}'] },
    verdict: ['pass', 'fail', 'error', 'missing'], error: [null, null, 'task_error', null], human: [false, false, false, false],
    cost: ['0.0003', null, null, null], interventions: [0, 1, 0, null], extra_rows: 1, tool_disagreements: 0,
    aggregate: { numerator: 1, denominator: 4 },
  });
});

test('1.4: one value, a value over several lines, or one value a line', () => {
  const lock = cases(['a', 'b']);
  const both = (text) => results(lock, text).verdict;
  assert.deepEqual(both('{"case":"a","pass":true}'), ['pass', 'missing']);
  assert.deepEqual(both('{\n "case": "a",\n "pass": true\n}\n'), ['pass', 'missing']);
  assert.deepEqual(both('\r\n \t\n{"case":"a","pass":true}\r\n\n{"case":"b","pass":false}\r\n'), ['pass', 'fail']);
  assert.equal(reasonOf(lock, '[{"case":"a","pass":true}]'), 'import_wrong_shape');
  assert.equal(reasonOf(lock, '{"case":"a","pass":true}\n[]'), 'import_wrong_shape');
  for (const bad of ['', ' \n\t\r\n', '{"case":"a","pass":true}\n{', '{"case":"a","pass":true}{"case":"b","pass":true}', '{"case":"a","pass":true}\u2028{"case":"b","pass":true}',
    '\ufeff{"case":"a","pass":true}', '{"case":"a","case":"a","pass":true}', '{"case":"a","pass":true,}', '{"case":"a","pass":True}', '{"case":"a","pass":true,"x":NaN}',
    '{"case":"a","pass":true,"x":"\\ud800"}', '{"case":"a","pass":true,"x":01}', '{"case":"a","pass":true,"x":.5}', '{"case":"a","pass":true,"x":1.}', '{"case":"a","pass":true,"x":+1}',
    '{"case":"a","pass":true,"x":"\t"}', "{'case':'a','pass':true}"]) {
    assert.equal(reasonOf(lock, bad), 'import_malformed_json', JSON.stringify(bad));
  }
  // More than a million lines are too many, before any of them is read.
  assert.equal(reasonOf(lock, 'x\n'.repeat(1000001)), 'import_too_large');
  assert.equal(reasonOf(lock, 'x\n'.repeat(1000000)), 'import_malformed_json');
  assert.equal(reasonOf(lock, new Uint8Array([0x7b, 0x22, 0xff, 0x22, 0x7d])), 'import_malformed_json');
});

test('1.4.2: the header line names the run and is no row', () => {
  const lock = cases(['a', 'b']);
  const [a, b] = ['{"case":"a","pass":true}', '{"case":"b","pass":false}'];
  const ref = (text) => { const r = results(lock, text); return [r.source.declared.run_ref, r.verdict, r.extra_rows, r.source.ignored_keys]; };
  const both = ['r1', ['pass', 'fail'], 0, []];
  assert.deepEqual(ref(`{"run":"r1"}\n${a}\n${b}`), both);
  assert.deepEqual(ref(`\r\n \t\n { "run" : "r\\u0031" } \r\n\n${a}\r\n${b}\n`), both);
  assert.deepEqual(ref(`{"run":"r1"}\n{"case":"a","pass":true,"run":"r1"}\n{"case":"b","pass":false,"run":""}`), both);
  // One row, or one record over several lines, below the header.
  assert.deepEqual(ref(`{"run":"r1"}\n${a}`), ['r1', ['pass', 'missing'], 0, []]);
  assert.deepEqual(ref('{"run":"r1"}\n{\n"case": "a",\n"pass": true\n}\n'), ['r1', ['pass', 'missing'], 0, []]);
  assert.equal(reasonOf(lock, `{"run":"r1"}\n{"case":"a","pass":true,"run":"r2"}`), 'import_bad_value');
  assert.equal(reasonOf(lock, `{"run":"${'r'.repeat(257)}"}\n${a}`), 'import_bad_value');
  for (const bad of ['{"run":"r1"}', '{"run":"r1"}\n\n', `{"run":"r1"}\n\ufeff${a}`, `{"run":"r1"}${a}`, `{"run":"r1","run":"r1"}\n${a}`]) assert.equal(reasonOf(lock, bad), 'import_malformed_json', bad);
  // Anything else on the first line, and a second header, is a row without a case.
  for (const bad of [`{"run":""}\n${a}`, `{"run":1}\n${a}`, `{"run":null}\n${a}`, `{"run":"r1","note":1}\n${a}`, `{"run":"r1"}\n{"run":"r1"}\n${a}`, `${a}\n{"run":"r1"}`, `{"run":"r1"}\n[${a}]`, `"run"\n${a}`]) assert.equal(reasonOf(lock, bad), 'import_wrong_shape', bad);
});

test('1.4.2: a line has at most 1 MiB, tested before anything is read', () => {
  const lock = cases(['a']);
  const MIB = 1048576;
  const padded = (n) => { const row = '{"case":"a","pass":true,"x":""}'; return row.replace('""', `"${'x'.repeat(n - row.length)}"`); };
  assert.equal(padded(MIB).length, MIB);
  assert.equal(reasonOf(lock, padded(MIB)), undefined);
  assert.equal(reasonOf(lock, `${padded(MIB)}\n`), undefined);
  // Bytes count, the carriage return too, and a blank line has the same limit.
  assert.equal(reasonOf(lock, `${padded(MIB)}\r\n`), 'import_too_large');
  assert.equal(reasonOf(lock, padded(MIB).replace('xx', 'xé')), 'import_too_large');
  assert.equal(reasonOf(lock, `${padded(100)}\n${' '.repeat(MIB)}`), undefined);
  assert.equal(reasonOf(lock, `${padded(100)}\n${' '.repeat(MIB + 1)}`), 'import_too_large');
  assert.equal(reasonOf(lock, `not json\n${'x'.repeat(MIB + 1)}\n`), 'import_too_large');
  // One record over several lines: up to 1 MiB in all, without the header.
  const record = (n) => { const text = '{"case":"a",\n"pass":true,\n"x":""}'; return text.replace('""', `"${'x'.repeat(n - text.length)}"`); };
  assert.equal(reasonOf(lock, record(MIB)), undefined);
  assert.equal(reasonOf(lock, record(MIB + 1)), 'import_malformed_json');
  assert.equal(reasonOf(lock, `{"run":"r1"}\n${record(MIB)}`), undefined);
});

test('1.4: depth, length and exponent limits of numbers', () => {
  const lock = cases(['a']);
  const row = (x) => `{"case":"a","pass":true,"x":${x}}`;
  const ok = (x) => reasonOf(lock, row(x)) === undefined;
  // The row is depth 0, x is depth 1: 127 arrays more hold a scalar at depth 128.
  assert.equal(ok(`${'['.repeat(127)}1${']'.repeat(127)}`), true);
  assert.equal(ok(`${'['.repeat(128)}1${']'.repeat(128)}`), false);
  assert.equal(ok('['.repeat(128) + ']'.repeat(128)), true);
  assert.equal(ok('['.repeat(129) + ']'.repeat(129)), false);
  for (const good of ['1e60', '1E+60', '123e58', '0.05e-58', '1e-60', '0', '-0', '0.00', '0e60', '0e-60', '0.0e61', `1.${'0'.repeat(398)}`, `0.${'0'.repeat(59)}1`]) assert.equal(ok(good), true, good.slice(0, 20));
  for (const bad of ['1e61', '10e60', '0.5e-60', '1e-61', '0e61', '0.0e-60', '0.0e62', `1.${'0'.repeat(399)}`, `0.${'0'.repeat(60)}1`, `1${'0'.repeat(61)}`, '1e99999999999999999999', '1e', '1e+', '--1', '-']) assert.equal(ok(bad), false, bad.slice(0, 20));
});

test('2.1: the shape of a row', () => {
  const lock = cases(['a', '7', '0']);
  const good = { case: 'a', pass: true };
  for (const row of [{ pass: true }, { case: null, pass: true }, { case: true, pass: true }, '{"case":7.0,"pass":true}', '{"case":7e0,"pass":true}', { case: 'a' }, { case: 'a', pass: null, scores: null, error: null },
    { ...good, pass: 1 }, { ...good, pass: 'true' }, { ...good, scores: [] }, { ...good, scores: 1 }, { ...good, metadata: 'x' }, { ...good, error: 1 }, { ...good, run: 1 }, { ...good, tags: 'x' },
    { ...good, tags: {} }, { ...good, human: -1 }, '{"case":"a","pass":true,"human":1.0}', { ...good, human: '1' }]) {
    assert.equal(reasonOf(lock, lines(row)), 'import_wrong_shape', JSON.stringify(row));
    // A later row is checked too, also one that is not in the lock.
    assert.equal(reasonOf(lock, lines(good, typeof row === 'string' ? row.replace('"a"', '"z"') : { ...row, ...(row.case === 'a' ? { case: 'z' } : {}) })), 'import_wrong_shape');
  }
  assert.deepEqual(results(lock, lines('{"case":7,"pass":true}', '{"case":-0,"pass":true}', { ...good, scores: null, error: null, run: null, tags: null, human: null, metadata: null })).verdict, ['pass', 'pass', 'pass']);
  // cost_usd is not part of the shape.
  assert.equal(reasonOf(lock, lines({ ...good, cost_usd: 'free' })), undefined);
  assert.equal(reasonOf(cases(['a'], { scope: 'task' }), lines({ ...good, cost_usd: 'free' })), 'import_bad_cost');
  assert.equal(reasonOf(cases(['a'], { scope: 'task' }), lines(good, { case: 'z', pass: true, cost_usd: 'free' })), undefined, 'only a locked case has a cost');
});

test('1.3: the first check that fails gives the reason', () => {
  const lock = cases(['a', 'b'], { scope: 'task' });
  const twoRuns = [{ case: 'a', pass: true, run: 'x' }, { case: 'b', pass: true, run: 'y' }];
  assert.equal(reasonOf(lock, lines(...twoRuns)), 'import_bad_value');
  assert.equal(reasonOf(lock, lines(...twoRuns, { case: 'a', pass: true })), 'import_duplicate_case');
  assert.equal(reasonOf(lock, lines(...twoRuns, { case: 'a', pass: true }, { case: ' b', pass: true })), 'import_bad_case_id');
  assert.equal(reasonOf(lock, lines({ case: 'a', pass: true, run: 'x', cost_usd: -1 }, { case: 'b', pass: true, run: 'y' })), 'import_bad_value');
  assert.equal(reasonOf(lock, lines({ case: 'z', pass: true })), 'import_no_rows');
  assert.equal(reasonOf(cases(['a'], { matchers: [{ field: 'event_name', equals: 'human' }], scope: 'task' }), lines({ case: 'a', pass: true, human: 1000001, cost_usd: -1 })), 'import_bad_cost');
  assert.equal(reasonOf(cases(['a'], { matchers: [{ field: 'event_name', equals: 'human' }] }), lines({ case: 'a', pass: true, human: 1000001 })), 'import_too_large');
  for (const id of ['', ' a', 'a ', 'x'.repeat(129), 'a\u200bb', 'a\nb', 'é'.repeat(65)]) assert.equal(reasonOf(lock, lines({ case: id, pass: true })), 'import_bad_case_id', JSON.stringify(id));
  assert.equal(reasonOf(lock, lines({ case: 'a', pass: true, run: 'r'.repeat(257) })), 'import_bad_value');
  assert.equal(reasonOf(lock, lines({ case: 'a', pass: true, run: 'r ' })), 'import_bad_value');
  assert.equal(results(lock, lines({ case: 'a', pass: true, run: '' }, { case: 'b', pass: true, run: 'one' })).source.declared.run_ref, 'one');
});

test('1.5: cost is exact, rounded half to even at 18 places, and has one spelling', () => {
  const lock = cases(['a'], { scope: 'task' });
  const cost = (x) => { const got = run(lock, `{"case":"a","pass":true,"cost_usd":${x}}`); return got.reason ?? got.results.cost[0]; };
  for (const [x, want] of [['0', '0'], ['-0', '0'], ['0.0', '0'], ['1.50', '1.5'], ['100', '100'], ['1e2', '100'], ['25e-2', '0.25'], ['0.00030000000000000003', '0.0003'], ['0.0000000000000000005', '0'],
    ['0.0000000000000000015', '0.000000000000000002'], ['0.0000000000000000025', '0.000000000000000002'], ['0.00000000000000000250001', '0.000000000000000003'], ['999999999.999999999999999999', '999999999.999999999999999999'],
    ['null', null], ['999999999.9999999999999999999', 'import_bad_cost'], ['1e9', 'import_bad_cost'], ['-0.01', 'import_bad_cost'], ['-1e-30', 'import_bad_cost'], ['"0.1"', 'import_bad_cost'], ['true', 'import_bad_cost'], ['{}', 'import_bad_cost'], ['[1]', 'import_bad_cost']]) {
    assert.equal(cost(x), want, x);
  }
});

test('1.6 and 2.2: scores, names and the writer\'s own flag', () => {
  const rule = (name, test = '>=', value = '0.5') => ({ name, source: 'any', test, value });
  const one = (row, conditions) => { const r = results(cases(['a'], { rule: conditions }), lines(typeof row === 'string' ? row : { case: 'a', ...row })); return [r.verdict[0], r.error[0], r.tool_disagreements]; };
  assert.deepEqual(one({ scores: { q: 0.5 } }, rule('q')), ['pass', null, 0]);
  assert.deepEqual(one({ scores: { q: 0.4999999999999999 } }, rule('q')), ['fail', null, 0]);
  assert.deepEqual(one('{"case":"a","scores":{"q":0.1000000000000000000000000001}}', rule('q', '==', '0.1')), ['fail', null, 0]);
  assert.deepEqual(one('{"case":"a","scores":{"q":1e-1}}', rule('q', '==', '0.1')), ['pass', null, 0]);
  assert.deepEqual(one({ scores: { q: true } }, rule('q', '==', '1')), ['pass', null, 0]);
  assert.deepEqual(one({ scores: { q: null }, pass: true }, rule('q')), ['error', 'score_missing', 1]);
  assert.deepEqual(one({ scores: {} }, rule('q')), ['error', 'score_missing', 0]);
  for (const v of ['1', {}, []]) assert.deepEqual(one({ scores: { q: v } }, rule('q')), ['error', 'score_not_numeric', 0]);
  assert.deepEqual(one({ scores: { pass: 1 }, pass: true }, rule('pass', '==', '1')), ['error', 'score_ambiguous', 1]);
  assert.deepEqual(one({ scores: { pass: null }, pass: true }, rule('pass', '==', '1')), ['pass', null, 0]);
  assert.deepEqual(one({ scores: { q: 0 }, pass: true }, rule('q')), ['fail', null, 1]);
  assert.deepEqual(one({ pass: true, error: 'boom' }, rule('pass')), ['error', 'task_error', 1]);
  assert.deepEqual(one({ pass: true, error: '' }, rule('pass')), ['pass', null, 0]);
  // A failed condition does not hide an error in a later one.
  assert.deepEqual(one({ scores: { q: 0 } }, [rule('q'), rule('r')]), ['error', 'score_missing', 0]);
  assert.deepEqual(one('{"case":"a","scores":{"__proto__":1}}', rule('__proto__')), ['pass', null, 0]);
  assert.deepEqual(one({ scores: {} }, rule('constructor')), ['error', 'score_missing', 0]);
});

test('2.2: interventions', () => {
  const count = (matchers, row) => results(cases(['a'], { matchers }), lines({ case: 'a', pass: true, ...row })).interventions[0];
  const human = { field: 'event_name', equals: 'human' };
  const tag = { field: 'tag', equals: 'asked' };
  const meta = (equals) => ({ field: 'metadata', key: 'k', equals });
  assert.equal(count([human], { human: 3 }), 3);
  assert.equal(count([human], { human: true }), 1);
  assert.equal(count([human], { human: false }), 0);
  assert.equal(count([human], {}), 0);
  assert.equal(count([{ field: 'event_name', equals: 'other' }], { human: 3 }), 0);
  assert.equal(count([tag], { human: 3, tags: ['asked', 'asked', 1, null] }), 1);
  assert.equal(count([human, tag, meta('v')], { human: 2, tags: ['asked'], metadata: { k: 'v' } }), 3);
  for (const [v, text] of [[7, '7'], [true, 'true'], [0.5, '0.5'], ['x', 'x']]) assert.equal(count([meta(text)], { metadata: { k: v } }), 1, text);
  for (const [raw, text] of [['1.50', '1.5'], ['1e2', '100'], ['-0.0', '0'], ['-2.50', '-2.5'], ['5e-3', '0.005'], ['3.0', '3']]) {
    assert.equal(results(cases(['a'], { matchers: [meta(text)] }), `{"case":"a","pass":true,"metadata":{"k":${raw}}}`).interventions[0], 1, raw);
  }
  for (const v of [null, {}, ['v']]) assert.equal(count([meta('v'), meta('null')], { metadata: { k: v } }), 0);
});

// inspect-log-v1
const inspectLog = (samples, edit) => {
  const log = { version: 2, status: 'success', eval: { eval_id: 'E1', packages: { inspect_ai: '0.3.298' }, dataset: { name: 'arith' }, config: { epochs: 1 } }, samples };
  if (edit) edit(log);
  return JSON.stringify(log).replaceAll('"@NaN"', 'NaN').replaceAll('"@Infinity"', 'Infinity').replaceAll('"@-Infinity"', '-Infinity');
};
const sample = (id, value, more) => ({ id, epoch: 1, scores: { match: { value } }, ...more });
const inspect = (ids, more) => lockOf('inspect-log-v1', ids, more);

test('3: letters, edits, dictionary scores, NaN and errors', () => {
  const ids = ['1', 'C', 'I', 'N', 'P', 'edited', 'invalid', 'nan', 'raised', 'text'];
  const text = inspectLog([sample(1, 1), sample('C', 'C'), sample('I', 'I'), sample('P', 'P'), sample('N', 'N'), sample('nan', '@NaN'), sample('raised', 'C', { error: { message: 'x' } }),
    sample('invalid', 'C', { invalidation: { reason: 'x' } }), sample('text', 'yes'), { ...sample('edited', 'C'), scores: { match: { value: 'C', history: [{}] } } }]);
  const got = results(inspect(ids), text);
  const by = Object.fromEntries(ids.sort(utf8).map((id, i) => [id, [got.verdict[i], got.error[i], got.human[i]]]));
  assert.deepEqual(by, { 1: ['pass', null, false], C: ['pass', null, false], I: ['fail', null, false], N: ['fail', null, false], P: ['fail', null, false], edited: ['pass', null, true],
    invalid: ['error', 'task_error', false], nan: ['error', 'metric_error', false], raised: ['error', 'task_error', false], text: ['error', 'score_not_numeric', false] });
  assert.deepEqual(got.source.declared, { tool_version: '0.3.298', run_ref: 'E1', dataset_ref: 'arith' });
  assert.equal(got.tool_disagreements, 0);
  const only = (source, value, history) => { const r = results(inspect(['a'], { rule: { name: 'match', source, test: '==', value: '1' } }), inspectLog([{ id: 'a', epoch: 1, scores: { match: { value, ...(history ? { history } : {}) } } }])); return [r.verdict[0], r.error[0]]; };
  assert.deepEqual([only('human', 'C'), only('human', 'C', []), only('human', 'C', [{}]), only('automated', 'C', [{}]), only('automated', 'C')],
    [['error', 'score_missing'], ['error', 'score_missing'], ['pass', null], ['error', 'score_missing'], ['pass', null]]);
  const label = (value) => { const r = results(inspect(['a'], { rule: { name: 'match', source: 'any', label_in: ['C', 'yes'] } }), inspectLog([sample('a', value)])); return [r.verdict[0], r.error[0]]; };
  assert.deepEqual([label('C'), label('yes'), label('no'), label(1), label('@NaN'), label('@Infinity'), label(null)], [['pass', null], ['pass', null], ['fail', null], ['error', 'label_missing'], ['error', 'metric_error'], ['error', 'label_missing'], ['error', 'score_missing']]);
  const dict = (scores, name = 's/k') => { const r = results(inspect(['a'], { rule: { name, source: 'any', test: '==', value: '1' } }), inspectLog([{ id: 'a', epoch: 1, scores }])); return [r.verdict[0], r.error[0]]; };
  assert.deepEqual(dict({ s: { value: { k: 1 } } }), ['pass', null]);
  assert.deepEqual(dict({ s: { value: { k: 1 } }, 's/k': { value: 1 } }), ['error', 'score_ambiguous']);
  assert.deepEqual(dict({ s: { value: { k: 1 } } }, 's'), ['error', 'score_not_numeric']);
  assert.deepEqual(dict({ s: { value: '@-Infinity' } }, 's'), ['error', 'score_not_numeric']);
  assert.deepEqual(dict({ 'a/b': { value: { c: 1 } } }, 'a/b/c'), ['pass', null]);
});

test('3.2: shape, version, epochs and status, in order', () => {
  const lock = inspect(['a']);
  const at = (edit) => reasonOf(lock, inspectLog([sample('a', 1)], edit));
  assert.equal(at(), undefined);
  for (const edit of [(l) => { delete l.version; }, (l) => { l.version = '2'; }, (l) => { l.eval = null; }, (l) => { l.status = null; }, (l) => { delete l.samples; }, (l) => { l.samples = {}; },
    (l) => { l.samples[0].id = 1.5; }, (l) => { delete l.samples[0].epoch; }, (l) => { l.samples[0].epoch = 2; }, (l) => { l.eval.config.epochs = 2; }, (l) => { l.samples[0].scores = []; },
    (l) => { l.samples[0].scores.x = 1; }, (l) => { l.samples[0].scores.match.history = {}; }, (l) => { l.samples[0].events = [1]; }, (l) => { l.samples[0].model_usage = { m: 1 }; },
    (l) => { l.samples[0].error_retries = {}; }, (l) => { l.samples.push(null); }, (l) => { l.samples[0].metadata = '@NaN'; }]) assert.equal(at(edit), 'import_wrong_shape', String(edit));
  assert.equal(at((l) => { l.version = 3; delete l.eval; }), 'import_unknown_version');
  assert.equal(at((l) => { l.version = 3; l.status = 'started'; }), 'import_unknown_version');
  assert.equal(at((l) => { l.status = 'started'; }), 'import_bad_value');
  for (const status of ['error', 'cancelled', 'new']) assert.equal(at((l) => { l.status = status; }), undefined);
  assert.equal(at((l) => { l.eval.config = null; }), undefined);
  assert.equal(at((l) => { l.eval.eval_id = 5; }), 'import_bad_value');
  assert.deepEqual(results(lock, inspectLog([sample('a', 1)], (l) => { l.eval.packages = 'x'; l.eval.eval_id = ''; delete l.eval.dataset; })).source.declared, { tool_version: null, run_ref: null, dataset_ref: null });
  assert.equal(reasonOf(lock, enc('PK\u0003\u0004')), 'import_malformed_json');
  assert.equal(reasonOf(lock, '{"version":2.0}'), 'import_wrong_shape');
});

test('1.3, check 7: a used string has at most 1 MiB', () => {
  const long = 'k'.repeat(1048577);
  assert.equal(reasonOf(inspect(['a']), inspectLog([sample(long, 1)])), 'import_too_large');
  assert.equal(reasonOf(inspect(['a']), inspectLog([sample('a', 1, { scores: { [long]: { value: 1 } } })])), 'import_too_large');
  assert.equal(reasonOf(inspect(['a']), inspectLog([sample('a', 1, { scores: { ['é'.repeat(524289)]: { value: 1 } } })])), 'import_too_large');
  assert.equal(reasonOf(inspect(['a']), inspectLog([sample('é'.repeat(524288), 1)])), 'import_bad_case_id');
});

test('3.3: cost and interventions', () => {
  const cost = (more) => { const got = run(inspect(['a'], { scope: 'task_and_eval' }), inspectLog([sample('a', 1, more)])); return got.reason ?? got.results.cost[0]; };
  assert.equal(cost({ model_usage: { m: { total_cost: 0.1 }, g: { total_cost: 0.2 } } }), '0.3');
  assert.equal(cost({ model_usage: { m: { total_cost: 0.1 }, g: {} } }), null);
  assert.equal(cost({ model_usage: { m: { total_cost: 0.1 } }, error_retries: [{}] }), null);
  assert.equal(cost({ model_usage: { m: { total_cost: 0.1 } }, error_retries: [] }), '0.1');
  assert.equal(cost({}), null);
  assert.equal(cost({ model_usage: {} }), '0');
  assert.equal(cost({ model_usage: {}, events: [{ event: 'state' }, { event: 'model' }] }), null);
  // A bad value is refused also where the cost would be unknown.
  assert.equal(cost({ model_usage: { m: { total_cost: '@NaN' }, g: {} } }), 'import_bad_cost');
  assert.equal(cost({ model_usage: { m: { total_cost: -1 } }, error_retries: [{}] }), 'import_bad_cost');
  assert.equal(cost({ model_usage: { m: { total_cost: 6e8 }, g: { total_cost: 6e8 } } }), 'import_bad_cost');
  assert.equal(cost({ model_usage: { m: { total_cost: 6e8 }, g: { total_cost: 6e8 } }, error_retries: [{}] }), null);
  const count = (matchers, more) => results(inspect(['a'], { matchers }), inspectLog([sample('a', 1, more)])).interventions[0];
  const events = [{ event: 'input' }, { event: 'approval', approver: 'human' }, { event: 'input', approver: 'human' }, { event: '@NaN' }];
  assert.equal(count([{ field: 'event_name', equals: 'input' }, { field: 'attribute', key: 'approver', equals: 'human' }], { events }), 3);
  assert.equal(count([{ field: 'metadata', key: 'by', equals: 'x' }, { field: 'event_name', equals: 'input' }], { events, metadata: { by: 'x' } }), 3);
});

// promptfoo-results-v1
const row = (more = {}) => ({ testCase: {}, provider: { id: 'openai:gpt' }, prompt: { label: 'short' }, success: true, failureReason: 0, ...more });
const foo = (rows, edit) => {
  const doc = { evalId: 'eval-1', results: { version: 3, results: rows }, metadata: { promptfooVersion: '0.128.0' } };
  if (edit) edit(doc);
  return JSON.stringify(doc);
};
const PF = '{}';
const promptfoo = (ids, more) => lockOf('promptfoo-results-v1', ids, more);

test('4.3: the case ID is the description or the variables, with provider and prompt only when there is more than one', () => {
  const ids = (rows) => rows.map((r, i) => {
    // An ID is found by locking it: exactly one of the candidates matches each row.
    const want = r.want;
    const got = results(promptfoo([want, 'other']), foo(rows.map(({ want: _, ...x }) => x)));
    return [got.verdict[got.verdict.length === 2 && want < 'other' ? 0 : 1], got.extra_rows, i];
  });
  const A = { id: 'openai:gpt', label: 'table-a' };
  const B = { id: 'openai:gpt', label: 'table-b' };
  const hashed = (text) => `sha256-${createHash('sha256').update(text).digest('hex').slice(0, 32)}`;
  const long = 'x'.repeat(120);
  const all = [
    [row({ testCase: { description: 'arith-1', vars: { question: '1+1' } }, want: 'arith-1' }), row({ testCase: { vars: { question: '2+2' } }, want: '{"question":"2+2"}' }), row({ want: '{}' })],
    [row({ testCase: { description: '' }, want: '{}' })],
    [row({ testCase: { vars: { b: 1.50, a: [true, null, 'é\n'], '\u{10000}': 1, '\uffff': 2 } }, want: '{"a":[true,null,"é\\n"],"b":1.5,"\u{10000}":1,"\uffff":2}' })],
    [row({ testCase: { description: 'arith-1' }, provider: A, prompt: { label: 'short' }, want: '["arith-1","table-a","short"]' }), row({ testCase: { description: 'arith-1' }, provider: B, prompt: { label: 'long' }, want: '["arith-1","table-b","long"]' })],
    [row({ testCase: { description: 'arith-1' }, provider: A, want: '["arith-1","table-a",null]' }), row({ testCase: { vars: { question: '2+2' } }, provider: B, want: '[{"question":"2+2"},"table-b",null]' })],
    [row({ testCase: { description: 'q' }, prompt: { label: 'p1' }, want: '["q",null,"p1"]' }), row({ testCase: { description: 'q' }, prompt: { label: 'p2' }, want: '["q",null,"p2"]' })],
    [row({ testCase: { description: long + long }, want: hashed(long + long) }), row({ testCase: { description: ' a' }, want: hashed(' a') }), row({ testCase: { description: 'a\u200bb' }, want: hashed('a\u200bb') })],
    // An empty label is no name.
    [row({ testCase: { description: 'q' }, provider: { id: 'x', label: '' }, want: '["q","x",null]' }), row({ testCase: { description: 'q' }, provider: { id: 'y', label: null }, want: '["q","y",null]' })],
  ];
  for (const rows of all) for (const [verdict, extra] of ids(rows)) assert.deepEqual([verdict, extra], ['pass', rows.length - 1], JSON.stringify(rows.map((r) => r.want)));
  assert.equal(reasonOf(promptfoo(['q']), foo([row({ testCase: { description: 'q' } }), row({ testCase: { description: 'q' } })])), 'import_duplicate_case');
  assert.equal(reasonOf(promptfoo(['q']), foo([row({}), row({ testCase: { vars: {} } })])), 'import_duplicate_case');
  assert.equal(reasonOf(promptfoo(['q']), foo([row({})])), 'import_no_rows');
});

test('4.2: shape, version, repeats and cached answers', () => {
  const lock = promptfoo([PF]);
  assert.equal(reasonOf(lock, foo([row()])), undefined);
  for (const more of [{ testCase: { vars: [] } }, { success: 1 }, { failureReason: 3 }, { failureReason: null }, { testCase: null }, { testCase: { description: 1 } }, { provider: 'x' }, { provider: {} },
    { provider: { id: 'x', label: 1 } }, { prompt: {} }, { namedScores: [] }, { gradingResult: 1 }, { response: 'x' }, { metadata: 1 }, { gradingResult: { componentResults: {} } }, { gradingResult: { componentResults: [1] } },
    { gradingResult: { componentResults: [{ componentResults: [null] }] } }, { repeatIndex: 1 }]) assert.equal(reasonOf(lock, foo([row(more)])), 'import_wrong_shape', JSON.stringify(more));
  for (const more of [{ repeatIndex: 0 }, { repeatIndex: null }, { provider: { id: 'x', label: null } }, { gradingResult: { componentResults: null } }]) assert.equal(reasonOf(lock, foo([row(more)])), undefined, JSON.stringify(more));
  assert.equal(reasonOf(lock, foo([], (d) => { d.results.version = 4; d.results.results = 1; })), 'import_unknown_version');
  assert.equal(reasonOf(lock, foo([], (d) => { d.results.version = '3'; })), 'import_wrong_shape');
  assert.equal(reasonOf(lock, foo([row()], (d) => { d.results.results = null; })), 'import_wrong_shape');
  assert.equal(reasonOf(lock, '[]'), 'import_wrong_shape');
  assert.equal(reasonOf(lock, foo([row({ response: { cached: true } })])), 'import_bad_value');
  assert.equal(reasonOf(lock, foo([row(), row({ testCase: { description: 'not locked' }, response: { cached: true } })])), 'import_bad_value');
  assert.equal(reasonOf(lock, foo([row({ response: { cached: 'true' } })])), undefined);
});

test('4.4: scores, grader errors, marks by hand, cost and flags', () => {
  const one = (more, rule = { name: 'success', source: 'any', test: '==', value: '1' }) => { const r = results(promptfoo([PF], { rule, scope: 'task' }), foo([row(more)])); return [r.verdict[0], r.error[0], r.human[0], r.tool_disagreements, r.cost[0]]; };
  const named = (source = 'any') => ({ name: 'acc', source, test: '>=', value: '0.5' });
  const byHand = { componentResults: [{ componentResults: [{ assertion: { type: 'human' } }] }] };
  const broken = (metric) => ({ componentResults: [{ metadata: { graderError: true }, assertion: metric ? { metric } : null }] });
  assert.deepEqual(one({ response: { cost: 0.25 } }), ['pass', null, false, 0, '0.25']);
  assert.deepEqual(one({ cost: 0.25 }), ['pass', null, false, 0, null], "the row's own cost is not used");
  assert.deepEqual(one({ failureReason: 2, success: false }), ['error', 'task_error', false, 0, null]);
  assert.deepEqual(one({ success: false, failureReason: 1 }), ['fail', null, false, 0, null]);
  assert.deepEqual(one({ gradingResult: byHand }), ['pass', null, true, 0, null]);
  assert.deepEqual(one({ gradingResult: byHand }, { name: 'success', source: 'automated', test: '==', value: '1' }), ['error', 'score_missing', false, 1, null]);
  assert.deepEqual(one({ gradingResult: byHand, namedScores: { acc: 1 } }, named('automated')), ['pass', null, false, 0, null]);
  assert.deepEqual(one({ gradingResult: { metadata: { graderError: true } } }), ['error', 'metric_error', false, 1, null]);
  assert.deepEqual(one({ gradingResult: broken('other') }), ['error', 'metric_error', false, 1, null]);
  assert.deepEqual(one({ gradingResult: broken('acc'), namedScores: { acc: 1 } }, named()), ['error', 'metric_error', false, 1, null]);
  assert.deepEqual(one({ gradingResult: broken('other'), namedScores: { acc: 1 } }, named()), ['pass', null, false, 0, null]);
  assert.deepEqual(one({ gradingResult: { metadata: { graderError: true } }, namedScores: { acc: 1 } }, named()), ['pass', null, false, 0, null], 'only components count for a named score');
  assert.deepEqual(one({ score: 0.4 }, { name: 'score', source: 'any', test: '>=', value: '0.5' }), ['fail', null, false, 1, null]);
  assert.deepEqual(one({}, { name: 'score', source: 'any', test: '>=', value: '0.5' }), ['error', 'score_missing', false, 1, null]);
  assert.deepEqual(one({ namedScores: { success: 1 } }), ['error', 'score_ambiguous', false, 1, null]);
  const r = results(promptfoo([PF], { matchers: [{ field: 'metadata', key: 'handoff', equals: 'true' }] }), foo([row({ metadata: { handoff: true }, extra: 1 })]));
  assert.deepEqual([r.interventions, r.source], [[1], { declared: { tool_version: '0.128.0', run_ref: 'eval-1', dataset_ref: null }, ignored_keys: ['extra'] }]);
});

test('1.7: at most 64 ignored keys, the first in byte order', () => {
  const many = Object.fromEntries(Array.from({ length: 70 }, (_, i) => [`k${String(69 - i).padStart(2, '0')}`, 1]));
  const got = results(cases(['a']), lines({ case: 'a', pass: true, ...many })).source.ignored_keys;
  assert.deepEqual([got.length, got[0], got[63]], [64, 'k00', 'k63']);
});

// On the page: receipts whose exports are in the file.
async function receiptWith(texts, { drop = [], edit, lock = cases(['a', 'b', 'c']), editPlan } = {}) {
  const attempts = [];
  for (const t of texts) {
    const { results: want } = await caseResults(lock, enc(t), '0.3.0');
    if (edit) edit(want);
    attempts.push({ verdict: want.verdict, exportText: t, scoreText: canonicalize(want), aggregate: want.aggregate });
  }
  const outer = await makeImportReceipt({ lock, attempts, N: 9, editPlan });
  outer.attempts.forEach((a, i) => { if (!drop.includes(i)) a.outputs = { 'import/1-export.json': encodeBase64(enc(texts[i])) }; });
  return verifyReceiptBytes(toBytes(outer));
}
const three = (tag) => [1, 2, 3].map((i) => lines({ case: 'a', pass: true, run: `${tag}${i}` }, { case: 'b', pass: true }, { case: 'c', pass: false }));

test('1.4.5: a file with more than 10 million values is refused before it is parsed', () => {
  const [lock, MAX] = [lockOf('inspect-log-v1', ['a']), 10000000];
  for (const c of [',', '[', '{']) {
    assert.equal(reasonOf(lock, c.repeat(MAX)), 'import_malformed_json', c);
    assert.equal(reasonOf(lock, c.repeat(MAX + 1)), 'import_too_large', c);
  }
  const many = ','.repeat(MAX + 1);
  // Inside a string they are text. A string without an end runs to the end of the file.
  assert.equal(reasonOf(lock, `"${many}"`), 'import_wrong_shape');
  assert.equal(reasonOf(lock, `"${many}`), 'import_malformed_json');
  // An escaped quote does not end a string, an escaped backslash before the quote does.
  assert.equal(reasonOf(lock, `"\\"${many}"`), 'import_wrong_shape');
  assert.equal(reasonOf(lock, `"\\\\"${many}`), 'import_too_large');
  assert.equal(reasonOf(lock, `"\\\\\\"${many}"`), 'import_wrong_shape');
  // It comes after the size of the file and before the line limit of a cases file.
  const lines = lockOf('cases-jsonl-v1', ['a']);
  assert.equal(reasonOf(lines, `${many}\n`), 'import_too_large');
  assert.equal(reasonOf(lines, '[,]\n'.repeat(MAX / 2)), 'import_too_large', 'too many lines');
  assert.equal(reasonOf(lines, `${',,,,,,,,,,,,,,,,,,,,'}\n`.repeat(MAX / 20 + 1)), 'import_too_large');
});

test('P-5: the page derives the case results again, and a file that does not follow from its exports earns nothing', async () => {
  const good = await receiptWith(three('r'));
  assert.deepEqual([good.integrity, good.import.state, good.reimport], ['intact', 'consistent', [1, 2, 3].map((seq) => ({ seq, state: 'matches', reason: null }))]);
  assert.deepEqual(headline(good), ['3 runs that fit together, but with no checked time.', null]);
  assert.deepEqual((await receiptWith(three('r'), { drop: [1] })).reimport.map((r) => r.state), ['matches', 'not_re_derived', 'matches']);
  assert.deepEqual((await receiptWith(three('r'), { drop: [0, 1, 2] })).reimport.map((r) => r.state), Array(3).fill('not_re_derived'));
  // Hashes, ledger and claim math all agree here; only the export says otherwise.
  const forged = await receiptWith(three('r'), { edit: (cr) => { cr.verdict[2] = 'pass'; cr.aggregate.numerator = 3; } });
  assert.deepEqual([forged.integrity, forged.import.state, forged.reimport], ['intact', 'consistent', [1, 2, 3].map((seq) => ({ seq, state: 'differs', reason: null }))]);
  assert.deepEqual(headline(forged), [SAID.export, 'state-bad']);
  assert.deepEqual([compareReceipts(good, forged).reason, compareReceipts(good, forged).side], ['not_valid', 'candidate']);
  assert.equal(good.exit_code, forged.exit_code, 'the exit code is that of verify without --reimport');
});

test('receipts of a real DeepEval file are read again, and other thresholds are told beside the answer', async () => {
  const real = JSON.parse(readFileSync(new URL('../fixtures/imports/deepeval/v2/groups.json', import.meta.url), 'utf8'));
  const run = (n, edit = () => {}) => { const one = structuredClone(real); one.identifier = `run ${n}`; one.testCases.forEach(edit); return JSON.stringify(one); };
  const lock = lockOf('deepeval-test-run-v2', [...real.testCases, ...(real.conversationalTestCases ?? [])].map((c) => c.name));
  const easier = (c) => (c.metricsData ?? []).filter((m) => m.name === 'Contains').forEach((m) => { m.threshold = 0.25; });
  const [was, is] = await Promise.all([receiptWith([1, 2, 3].map((n) => run(n)), { lock }), receiptWith([4, 5, 6].map((n) => run(n, easier)), { lock, editPlan: (p) => { p.nonce = '1'.repeat(32); } })]);
  for (const res of [was, is]) assert.deepEqual([res.integrity, res.import.state, res.reimport.map((r) => r.state)], ['intact', 'consistent', Array(3).fill('matches')]);
  const got = compareReceipts(was, is);
  const before = real.testCases.flatMap((c) => c.metricsData ?? []).filter((m) => m.name === 'Contains' && m.flaky !== true);
  assert.deepEqual(got.metrics_changed.map(({ name, was: then, is: now }) => [name, then === now, now]), Array(got.metrics_changed.length).fill(['Contains', false, '0.25']));
  assert.equal(got.metrics_changed.reduce((sum, { cases: many }) => sum + many, 0), before.length);
  assert.ok(before.length > 5);
  assert.equal(compareHeadline(got)[0], 'No clear change, but many results are errors and the DeepEval metrics differ');
  // Verdict, counts and hashes agree. Only what the receipt says of DeepEval's metrics is not in the export.
  const forged = await receiptWith([1, 2, 3].map((n) => run(n)), { lock, edit: (cr) => { cr.tool.metrics[0].threshold = '0.9'; } });
  assert.deepEqual([forged.import.state, forged.reimport.map((r) => r.state)], ['consistent', Array(3).fill('differs')]);
  // With the outputs left out, the page takes the receipt's word, as for every other profile.
  assert.deepEqual((await receiptWith([run(1)], { lock, drop: [0] })).reimport.map((r) => r.state), ['not_re_derived']);
});

test('metrics of DeepEval with more than 20,000 places over all cases are left out, and nothing else is', () => {
  const held = (many) => {
    const ids = Array.from({ length: many }, (_, i) => `c${String(i).padStart(3, '0')}`);
    const metricsData = Array.from({ length: 50 }, (_, i) => ({ name: `m${i}`, threshold: 1, success: true, score: 1 }));
    return results(lockOf('deepeval-test-run-v2', ids), JSON.stringify({ testCases: ids.map((name) => ({ name, success: true, metricsData })) }));
  };
  const [most, over] = [held(400), held(401)];
  assert.deepEqual([most.tool.metrics.length, most.tool.case_metrics.length, most.tool.case_metrics[399].length], [50, 400, 50]);
  assert.deepEqual([over.tool.metrics, over.tool.case_metrics, over.tool.success.length, over.aggregate], [null, null, 401, { numerator: 401, denominator: 401 }]);
});

test('1.2: one run_ref twice is one run twice, except where the writer chooses it', async () => {
  const lock = inspect(['a']);
  const make = async (L, texts) => {
    const attempts = [];
    for (const t of texts) {
      const { results: want } = await caseResults(L, enc(t), '0.3.0');
      attempts.push({ verdict: want.verdict, exportText: t, scoreText: canonicalize(want), aggregate: want.aggregate });
    }
    return (await verifyReceiptBytes(toBytes(await makeImportReceipt({ lock: L, attempts, N: 5 })))).import;
  };
  assert.deepEqual(await make(lock, [inspectLog([sample('a', 1)]), inspectLog([sample('a', 0)])]), { state: 'inconsistent', reason: 'case_results_duplicate_source', seq: 2, field: 'source.declared.run_ref' });
  assert.equal((await make(cases(['a']), [lines({ case: 'a', pass: true, run: 'x' }), lines({ case: 'a', pass: false, run: 'x' })])).state, 'consistent');
  assert.deepEqual(await rederive(lock, []), []);
});

test('1.1: the lock table of the new profiles', () => {
  const base = (profile, options) => ({ ...lockOf(profile, ['a']), options });
  for (const profile of ['cases-jsonl-v1', 'inspect-log-v1', 'promptfoo-results-v1']) assert.equal(lockError(base(profile, { provider: null, prompt: null })), 'options');
  const edited = (profile, edit) => { const l = structuredClone(lockOf(profile, ['a'])); edit(l); return lockError(l); };
  assert.equal(edited('inspect-log-v1', (l) => { l.cost = { ...COST, scope: 'task' }; }), 'cost.scope');
  assert.equal(edited('promptfoo-results-v1', (l) => { l.cost = { ...COST, scope: 'task_and_eval' }; }), 'cost.scope');
  assert.equal(edited('cases-jsonl-v1', (l) => { l.pass_rule.conditions[0].source = 'human'; }), 'pass_rule.conditions');
  assert.equal(edited('promptfoo-results-v1', (l) => { l.pass_rule.conditions = [{ name: 'x', source: 'any', label_in: ['a'] }]; }), 'pass_rule.conditions');
  assert.equal(edited('cases-jsonl-v1', (l) => { l.interventions = { matchers: [{ field: 'attribute', key: 'k', equals: 'v' }] }; }), 'interventions.matchers');
  assert.equal(edited('inspect-log-v1', (l) => { l.interventions = { matchers: [{ field: 'tag', equals: 'v' }] }; }), 'interventions.matchers');
});
