// The verdict lines: only a file that earns it reads as good, and the comparison says what it means.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { compareReceipts, otherMetrics } from '../../web/verify/noise.js';
import { differs } from '../../web/verify/reimport.js';
import { headline, belowHeadline, inShort, opening, theNumber, saidToBe, aboutQuotes, notShown, outputLine, whichFiles, signedBefore, caseFile, compareHeadline, compareWarnings, claimRows, compareNotes, caseLists, NOTHING } from '../../web/verify/words.js';
import { makeImportReceipt, baseLock } from './helpers/make_import.mjs';
import { toBytes, makeReceipt } from './helpers/make_receipt.mjs';
import { SAID, VERDICTS, NO_RECEIPT } from './helpers/verdicts.mjs';
import { rootsOverride } from './helpers/vector_io.mjs';
import { fakeNet } from './helpers/fake_net.mjs';

const VECTORS = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors');
const worseFile = (side) => verifyReceiptBytes(new Uint8Array(readFileSync(join(VECTORS, 'compare-noise', 'worse', `${side}.tallylock.json`))));

const NONE = { state: 'no_proof', seq: null };
const FINE = { integrity: 'intact', foreign: false, import: { state: 'not an import plan' }, reimport: null, claim: 'match',
  proofs: { proof_mismatch_kind: null, damaged: false, time: NONE, bitcoin: NONE }, attempts_in_file: 2, max_attempts: 3 };

test('the first line and the lines below it, for every kind of file with nothing wrong', () => {
  for (const { runs, allowed, claim, signed, block, lines: { claim: _, ...lines } } of VERDICTS.examples) {
    assert.deepEqual(opening(runs, allowed, signed, block), lines);
    const state = (seq, all) => ({ state: seq === runs ? all : 'older_head', seq });
    const res = { ...FINE, claim, attempts_in_file: runs, max_attempts: allowed, proofs: { ...FINE.proofs,
      time: signed ? { ...state(signed.seq, 'checked'), pick: signed } : NONE, bitcoin: block ? { ...state(block.seq, 'anchored'), checked_against: 'online', items: [block] } : NONE } };
    // No colour, whatever the file holds: a stranger took one for a seal.
    assert.deepEqual(headline(res), [lines.first, null]);
    // A file without a checked time on its newest run looks no calmer than one that was cut.
    const weak = [signed, block].every((x) => x?.seq !== runs);
    const under = [[[lines.time, lines.block].filter(Boolean).join(' '), weak ? 'state-warn' : null], ...(lines.left_out ? [[lines.left_out, 'state-warn']] : [])];
    assert.deepEqual(belowHeadline(res), [...under, [lines.limits, null]]);
    // Beside bad news, only what may be missing.
    assert.deepEqual(belowHeadline({ ...res, claim: 'mismatch' }), under.slice(1));
  }
  assert.ok(VERDICTS.examples.length >= 28);
});

test('what no file shows: all of it beside bad news, else only what the lines above did not say', () => {
  const bad = { ...FINE, claim: 'mismatch' };
  assert.deepEqual([[FINE, false], [FINE, true], [bad, false], [bad, true]].map((x) => Object.values(notShown(...x))), [
    ['What else this file does not show', null], ['What else this file does not show', 'That the owner of its address on GitHub made it.'],
    ['What this file does not show', 'Who made it, what really ran, and how many other tries there were.'],
    ['What this file does not show', 'Who made it (its address on GitHub does not show that either), what really ran, and how many other tries there were.']]);
});

test('every intact shared receipt gets the lines that tallylock verify prints, offline and online', async () => {
  const seen = new Set();
  let fresh = 0;
  const all = [...Object.entries(VERDICTS.receipts), ...Object.entries(VERDICTS.receipts_online).map((x) => [...x, true])];
  for (const [at, { says, claim: _, first: one, left_out: left, limits, ...date }, online] of all) {
    const dir = join(VECTORS, at);
    const net = online && fakeNet(JSON.parse(readFileSync(join(dir, 'replies.json'), 'utf8')), { now: JSON.parse(readFileSync(join(dir, 'request.json'), 'utf8')).now });
    const res = await verifyReceiptBytes(new Uint8Array(readFileSync(join(dir, 'receipt.tallylock.json'))), { roots: rootsOverride(dir), ...(net ? { online: net.deps } : {}) });
    // The page always derives the case results again, the command only with --reimport.
    const mine = differs(res.reimport) ? 'export' : says;
    const [first, cls] = headline(res);
    seen.add(mine);
    if (mine in SAID) {
      assert.deepEqual([first, cls], [SAID[mine], mine === 'unchecked' ? 'state-warn' : 'state-bad'], at);
      continue;
    }
    const waits = online && res.proofs.bitcoin.items.at(-1)?.state === 'pending';
    fresh += waits ? 1 : 0;
    assert.equal([first, ...belowHeadline(res).map(([text]) => text)].join(' '), [one, ...Object.values(date), waits && VERDICTS.bitcoin_not_finished, left, limits].filter(Boolean).join(' '), at);
    const checked = res.proofs.time.state === 'checked' || res.proofs.bitcoin.state === 'anchored';
    assert.equal(cls, null, at);
    assert.equal(first.includes('not changed since'), checked, at);
  }
  assert.deepEqual([[...seen].sort(), fresh], [[...Object.keys(SAID), 'good', 'no_claim'].sort(), 1]);
});

test('a file that is no receipt file is called that, and only a damaged one is called damaged', async () => {
  const good = worseFile('baseline');
  let seen = 0;
  const { malformed } = VERDICTS.broken;
  for (const { name, text, receipt_file: known } of NO_RECEIPT.files) {
    const res = await verifyReceiptBytes(new TextEncoder().encode(text));
    assert.deepEqual([res.integrity, res.reason, res.exit_code], ['broken', 'malformed', 2], name);
    assert.deepEqual(headline(res), known ? [`${malformed.opening}.`, 'state-bad'] : [`${NO_RECEIPT.sentence}.`, 'state-warn'], name);
    assert.deepEqual(belowHeadline(res).length, known ? 2 : 0, name);
    assert.match(res.integrity_text, known ? /^broken: malformed at file/ : /^not a receipt file: malformed at file/, name);
    // The same in a comparison, for either side.
    const said = (a, b) => compareNotes(compareReceipts(a, b));
    const base = known ? ['The baseline did not pass its own check, so nothing was compared with it.'] : [`The baseline is not a receipt file, so nothing was compared with it. ${NO_RECEIPT.writes_one}`];
    const cand = known ? ['The candidate did not pass its own check, so nothing was compared with it.'] : [`The candidate is not a receipt file, so nothing was compared. ${NO_RECEIPT.writes_one}`];
    assert.deepEqual([said(res, await good), said(await good, res)], [base, cand], name);
    seen += known ? 1 : 0;
  }
  assert.ok(seen >= 3 && NO_RECEIPT.files.length - seen >= 9);
  // Damaged in other places, of a later version, and too large to be judged.
  const bytes = readFileSync(join(VECTORS, 'compare-noise', 'worse', 'baseline.tallylock.json'), 'latin1');
  for (const change of [bytes.slice(0, 900), bytes.replace('"heads":', '"head":'), `\u00ef\u00bb\u00bf${bytes}`, `[${bytes}]`]) {
    assert.equal(headline(await verifyReceiptBytes(new Uint8Array(Buffer.from(change, 'latin1'))))[0], `${malformed.opening}.`, change.slice(0, 60));
  }
  assert.deepEqual(headline(await verifyReceiptBytes(new Uint8Array(16 * 1024 * 1024 + 1))), ['This page cannot check this file.', 'state-warn']);
});

test('a real receipt with every run of its record and a checked time, and what stands there without its last run', async () => {
  const text = readFileSync(join(VECTORS, 'display', 'full-plan.tallylock.json'), 'utf8');
  const says = async (edit) => {
    const file = JSON.parse(text);
    edit(file);
    const res = await verifyReceiptBytes(new TextEncoder().encode(JSON.stringify(file)));
    return [...headline(res), ...belowHeadline(res)];
  };
  const limits = ['This file does not show who ran this, what really ran, or how many other tries there were.', null];
  assert.deepEqual(await says(() => {}), ['All 5 runs of this record are here, and they have not changed since 23 December 2026.', null,
    ["Signed at 2026-12-23 17:04 UTC by DigiCert SHA256 RSA4096 Timestamp Responder 2026 1. The date is that service's word.", null], limits]);
  const cut = (file) => { for (const part of ['ledger', 'attempts', 'heads']) file[part].pop(); file.claim = null; };
  const [first, cls, , left, last] = await says(cut);
  assert.deepEqual([first, cls, last], ['These 4 runs have not changed since 23 December 2026.', null, limits]);
  assert.deepEqual(left, ['This record has room for 5 runs, and 4 are in this file. Later runs may have been left out.', 'state-warn']);
  // Beside the other file of a comparison both sentences stand in one line.
  const short = async (edit) => { const file = JSON.parse(text); edit(file); return inShort(await verifyReceiptBytes(new TextEncoder().encode(JSON.stringify(file)))); };
  assert.deepEqual([await short(() => {}), await short(cut)], ['All 5 runs of this record are here, and they have not changed since 23 December 2026.', `${first} ${left[0]}`]);
  assert.equal(await short((file) => { file.ledger = []; }), 'This file is damaged or not complete.');
  // Without the timestamps a file that somebody rewrote would look the same.
  assert.deepEqual((await says((file) => { file.heads = []; })).slice(0, 2), ['All 5 runs of this record are here, but with no checked time.', null]);
});

test('a broken file is called changed or damaged, with what does not fit and what to do', async () => {
  const seen = new Set();
  const AGAIN = 'Do not use its numbers. Get the file again from where you found it, and check that one.';
  for (const name of readdirSync(join(VECTORS, 'receipt-file'))) {
    const file = join(VECTORS, 'receipt-file', name, 'receipt.tallylock.json');
    if (!existsSync(file)) continue;
    const res = await verifyReceiptBytes(new Uint8Array(readFileSync(file)));
    if (res.integrity !== 'broken' || res.foreign || /(^|\.)format$/.test(res.field ?? '')) continue;
    const { opening: first, why } = VERDICTS.broken[res.reason];
    assert.deepEqual([headline(res), ...belowHeadline(res)], [[`${first}.`, 'state-bad'], [`What does not fit: ${why}.`, null], [AGAIN, null]], name);
    seen.add(res.reason);
  }
  assert.deepEqual([...seen].sort(), Object.keys(VERDICTS.broken).sort());
});

test('nobody is said to have changed a file of a later version', async () => {
  const doc = () => JSON.parse(readFileSync(join(VECTORS, 'receipt-file', 'valid-full-plan', 'receipt.tallylock.json'), 'utf8'));
  const line = doc();
  line.ledger[0] = JSON.stringify({ ...JSON.parse(line.ledger[0]), format: 'tallylock.ledger.v9' });
  const attempt = JSON.parse(readFileSync(join(VECTORS, 'receipt-file', 'invalid-binding-attempt-format', 'receipt.tallylock.json'), 'utf8'));
  for (const [file, field] of [[{ ...doc(), format: 'tallylock.receipt-file.v2' }, 'format'], [line, 'ledger.format'], [attempt, 'tallylock_attempt.format']]) {
    const res = await verifyReceiptBytes(new TextEncoder().encode(JSON.stringify(file)));
    assert.deepEqual([res.integrity, res.field], ['broken', field]);
    assert.deepEqual(headline(res), [`${VERDICTS.other_format.opening}.`, 'state-bad']);
    const [why, what] = belowHeadline(res).map(([text]) => text);
    assert.equal(why, `What does not fit: ${VERDICTS.other_format.why.replace('this version', 'this page')}.`);
    assert.match(what, /^Do not use its numbers\. Reload this page, .* get the file again from where you found it, and check that one\.$/);
  }
});

test('the verdict of one receipt: every sentence, and which one wins', () => {
  const signed = { state: 'checked', seq: 2, pick: { seq: 2, time: '2026-11-08T04:16:21Z', signer: 'a.example' } };
  const res = { ...FINE, max_attempts: 2, import: { state: 'consistent' }, proofs: { ...FINE.proofs, time: signed, bitcoin: { ...NONE } } };
  const good = 'All 2 runs of this record are here, and they have not changed since 8 November 2026.';
  // Each step adds one more fault to the same result, and that fault takes over.
  for (const [fault, want, cls] of [
    [() => {}, good, null],
    [() => { res.claim = 'no_claim'; }, good, null],
    [() => { res.proofs.bitcoin.state = 'unsupported'; }, SAID.unchecked, 'state-warn'],
    [() => { res.proofs.damaged = true; }, SAID.timestamp, 'state-bad'],
    [() => { res.claim = 'not_a_claim'; }, SAID.not_a_claim, 'state-bad'],
    [() => { res.claim = 'mismatch'; }, SAID.claim, 'state-bad'],
    [() => { res.proofs.proof_mismatch_kind = 'ots_digest'; }, SAID.timestamp, 'state-bad'],
    [() => { res.reimport = [{ seq: 1, state: 'differs', reason: null }]; }, SAID.export, 'state-bad'],
    [() => { res.import.state = 'inconsistent'; }, SAID.import, 'state-bad'],
    [() => { res.integrity = 'unsupported'; }, 'This page cannot check this file.', 'state-warn'],
    [() => { Object.assign(res, { integrity: 'broken', reason: 'edited', field: 'score' }); }, `${VERDICTS.broken.edited.opening}.`, 'state-bad'],
  ]) {
    fault();
    assert.deepEqual(headline(res), [want, cls]);
  }
});

// scores: one for each run, [n, d], or null for a finished run without one, or 'failed', or ['failed', n, d].
async function plainFile(scores, more = {}) {
  const attempts = scores.map((s) => {
    const failed = s === 'failed' || s?.[0] === 'failed';
    const [n, d] = s === null || s === 'failed' ? [] : failed ? s.slice(1) : s;
    return { outcome: failed ? 'failed' : 'completed', exitCode: failed ? 1 : 0, ...(d ? { score: { numerator: n, denominator: d } } : {}) };
  });
  return verifyReceiptBytes(toBytes(await makeReceipt({ attempts, ...more })));
}
const lockedFile = async (runs, K, more = {}) => verifyReceiptBytes(toBytes(await makeImportReceipt({ lock: baseLock(K), N: runs.length,
  attempts: runs.map((passed, i) => (passed === null ? { outcome: 'failed' } : { exportText: `{"run":${i}}`, verdict: Array.from({ length: K }, (_, k) => (k < passed ? 'pass' : 'fail')) })), ...more })));

test('the number: what it is, how far it moved, and each run', async () => {
  const say = async (scores) => {
    const got = theNumber(await plainFile(scores));
    return [got.name, got.value, got.about, got.runs, ...got.notes];
  };
  const HOW = 'as the eval reported it';
  assert.deepEqual(await say([[107, 400]]), ['Score', '0.268', `from 1 run (107 of 400), ${HOW}. That is 26.8%.`, '']);
  assert.deepEqual(await say([[107, 400], [120, 400]]), ['Score', '0.284', `the average of 2 runs (about 114 of 400 in each), ${HOW}. That is 28.4%.`, 'Each run: 107/400, 120/400', 'Two runs are too few to tell how far the number moves by itself.']);
  assert.deepEqual(await say([[107, 400], [107, 400]]), ['Score', '0.268', `the same in both runs (107 of 400 in each), ${HOW}. That is 26.8%.`, 'Each run: 107/400, 107/400', 'Two runs are too few to tell how far the number moves by itself.']);
  assert.deepEqual(await say(Array(5).fill([107, 400])), ['Score', '0.268', `the same in all 5 runs (107 of 400 in each), ${HOW}. That is 26.8%.`, 'Each run: 107/400, 107/400, 107/400, 107/400, 107/400']);
  const [, , three, , few] = await say([[100, 400], [110, 400], [120, 400]]);
  assert.match(three, /^± 0\.\d{3}, the average of 3 runs \(about 110 of 400 in each\), as the eval reported it\. That is 27\.5%\.$/);
  assert.equal(few, 'The range comes from only 3 runs. 5 or more make it useful.');
  assert.equal((await say([[1, 4], [2, 4], [3, 4], [2, 4], [2, 4]])).length, 4, 'five runs are enough');
  // Of one number that a run went over, the counts are no share.
  assert.equal((await say([[5, 4], [1, 4], [2, 4]]))[2], `± 1.293, the average of 3 runs (about 3 of 4 in each), ${HOW}`);
  assert.equal((await say([[4, 4], [4, 4], [4, 4]]))[2], `the same in all 3 runs (4 of 4 in each), ${HOW}. That is 100.0%.`);
  // Nearly all is not all, and nearly none is not none.
  assert.equal((await say([[400, 400], [400, 400], [399, 400]]))[2], `± 0.004, the average of 3 runs, ${HOW}. That is 99.9%.`);
  assert.equal((await say([[0, 400], [0, 400], [1, 400]]))[2], `± 0.004, the average of 3 runs, ${HOW}. That is 0.1%.`);
  assert.equal((await say([[0, 400], [0, 400], [0, 400]]))[2], `the same in all 3 runs (0 of 400 in each), ${HOW}. That is 0.0%.`);
  // Two totals are no share of one number, and a decimal is no count, also when every run has the same number of digits.
  assert.equal((await say([[249, 1000]]))[2], `from 1 run, ${HOW}`);
  assert.equal((await say([[107, 400], [60, 200]]))[2], `the average of 2 runs, ${HOW}`);
  assert.deepEqual((await say([[875, 1000], [5, 10], [9, 10]])).slice(2, 4), [`± 0.557, the average of 3 runs, ${HOW}`, 'Each run: 0.875, 0.5, 0.9']);
  const many = await say(Array.from({ length: 13 }, (_, i) => [i, 40]));
  assert.equal(many[3], `Each run: ${Array.from({ length: 10 }, (_, i) => `${i}/40`).join(', ')} and 3 more below`);
  assert.ok((await say(Array.from({ length: 10 }, (_, i) => [i, 40])))[3].endsWith(', 9/40'), 'ten are shown');
  // What is not in the number. A failed run can hold a score: the eval printed one and then stopped with an error.
  assert.deepEqual((await say([[1, 4], ['failed', 3, 4], [2, 4], null, [1, 4], [2, 4], [1, 4]])).slice(-4), ['Each run: 1/4, 2/4, 1/4, 2/4, 1/4', '1 run failed. It is not in the average.', 'In 1 of 7 runs, the reason is not known.', '1 finished run has no score.']);
  assert.deepEqual((await say(['failed', 'failed', null, null, [1, 4]])).slice(2), [`from 1 run (1 of 4), ${HOW}. That is 25.0%.`, '', '2 runs failed. They are not in the number.', 'In 2 of 5 runs, the reason is not known.', '2 finished runs have no score.']);
  assert.deepEqual([await say(['failed', 'failed']), await say([null, null, 'failed']), await say([null])], [[null, 'No score', 'No results from either of the 2 runs.', ''], [null, 'No score', 'No results from any of the 3 runs.', ''], [null, 'No score', 'No results from the only run.', '']]);
});

test('the number of a plan with a lock is its pass rate, and only all or nothing reads as 100.0% or 0.0%', async () => {
  const say = async (runs, K) => { const got = theNumber(await lockedFile(runs, K)); return [got.name, got.value, got.about, got.runs, ...got.notes]; };
  const FEW = 'With only 24 cases, one case that breaks in every run moves this number by 4.2 points.';
  const HOW = 'as the eval reported it';
  assert.deepEqual(await say([21, 21, 20, 22, 21], 24), ['Pass rate', '87.5%', `± 3.7 points, the average of 5 runs with 24 cases each, ${HOW}`, 'Each run: 21/24, 21/24, 20/24, 22/24, 21/24', FEW]);
  assert.deepEqual(await say([24, 24, 24], 24), ['Pass rate', '100.0%', `the same in all 3 runs, with 24 cases each, ${HOW}`, 'Each run: 24/24, 24/24, 24/24', FEW]);
  // With few cases, one of them weighs much.
  assert.deepEqual(await say([1], 1), ['Pass rate', '100.0%', `from 1 run with 1 case, ${HOW}`, '', 'With only 1 case, each run can only be 0% or 100%.']);
  assert.deepEqual([(await say([6], 6)).at(-1), (await say([1], 2)).at(-1), (await say([1], 29)).at(-1)], [[6, '16.7'], [2, '50.0'], [29, '3.4']].map(([k, x]) => `With only ${k} cases, one case that breaks in every run moves this number by ${x} points.`));
  assert.deepEqual((await say([1], 30)).slice(3), ['']);
  assert.deepEqual((await say([0, 0], 24)).slice(0, 3), ['Pass rate', '0.0%', `the same in both runs, with 24 cases each, ${HOW}`]);
  assert.deepEqual([(await say([3000, 2999], 3000))[1], (await say([1, 0], 3000))[1]], ['99.98%', '0.02%']);
  assert.deepEqual((await say([21, null, 22], 24)).slice(-4), ['1 run failed. It is not in the average.', 'In 1 of 3 runs, the reason is not known.', FEW, 'Two runs are too few to tell how far the number moves by itself.']);
});

test('errors and missing results stand beside the number, because both count as failed', async () => {
  const E = (n) => 'E'.repeat(n);
  const M = (n) => 'M'.repeat(n);
  const say = async (...runs) => { const { value, warnings, notes } = theNumber(await side(runs)); return [value, warnings, notes.filter((x) => / results? /.test(x))]; };
  const NO_ANSWER = 'the eval got no answer or no score there. They count as failed.';
  // A wrong key: 0.0% alone would look like a bad version.
  assert.deepEqual(await say(...five(E(20))), ['0.0%', [`100 of 100 results are errors: ${NO_ANSWER}`], []]);
  assert.deepEqual(await say(...three(M(20))), ['0.0%', ['60 of 60 results are missing and count as failed.'], []]);
  assert.deepEqual(await say(...three(E(12) + M(8))), ['0.0%', [`36 of 60 results are errors: ${NO_ANSWER}`, '24 of 60 results are missing and count as failed.'], []]);
  // As in the gate, errors are counted of the results that are there, and of all of them when half or more are errors or missing.
  assert.deepEqual(await say(E(5) + M(4) + P(11)), ['55.0%', [`5 of 16 results are errors: ${NO_ANSWER}`, '4 of 20 results are missing and count as failed.'], []]);
  assert.deepEqual(await say(E(6) + M(4) + P(10)), ['50.0%', [`6 of 20 results are errors: ${NO_ANSWER}`, '4 of 20 results are missing and count as failed.'], []]);
  assert.deepEqual(await say(E(6) + M(5) + P(9)), ['45.0%', [`6 of 20 results are errors: ${NO_ANSWER}`, '5 of 20 results are missing and count as failed.'], []]);
  // From a tenth of the results on it is a warning, as in a comparison, and before that a quiet line. Both kinds count together.
  assert.deepEqual(await say(E(2) + P(18), P(20), E(4) + P(16)), ['90.0%', [`6 of 60 results are errors: ${NO_ANSWER}`], []]);
  assert.deepEqual(await say(E(2) + P(18), P(20), E(3) + P(17)), ['91.7%', [], [`5 of 60 results are errors: ${NO_ANSWER}`]]);
  assert.deepEqual(await say(E(1) + P(19), M(1) + P(19), P(20)), ['96.7%', [], ['1 of 59 results is an error: the eval got no answer or no score there. It counts as failed.', '1 of 60 results is missing and counts as failed.']]);
  assert.deepEqual((await say(E(3) + P(17), M(3) + P(17), P(20)))[1].length, 2);
  assert.deepEqual(await say(...three(P(18) + F(2))), ['90.0%', [], []], 'a wrong answer is an answer');
  // A failed run has no results at all, and a plain score has no cases.
  assert.deepEqual([theNumber(await lockedFile([20, null, 20], 20)).warnings, theNumber(await plainFile([[0, 20]])).warnings], [[], []]);
});

test('no number beside a file that is broken or whose results do not follow from its exports', async () => {
  const fine = await plainFile([[1, 4]]);
  assert.equal(theNumber(fine).value, '0.250');
  for (const change of [{ integrity: 'broken' }, { integrity: 'unsupported' }, { import: { state: 'inconsistent' } }, { reimport: [{ state: 'differs' }] }]) assert.equal(theNumber({ ...fine, ...change }), null, JSON.stringify(change));
});

test('what the maker says it is: a quote, and beside it only what the plan fixed and somebody filled in', async () => {
  const say = async (label, edit) => saidToBe(await plainFile([[1, 4]], { ...(label ? { label } : {}), editPlan: edit }));
  assert.deepEqual(await say(), { title: 'Demo receipt', submitter: 'tester', fixed: [['Model', 'demo-model'], ['Test set', 'demo-data']] });
  const none = (p) => { p.model.id = 'unspecified'; p.dataset.name = 'unspecified'; };
  assert.deepEqual((await say(null, none)).fixed, []);
  // The setup says it where the plan does not, and the plan comes first.
  const setup = (p) => { p.metadata.tallylock_plan.setup = { format: 'tallylock.setup.v1', dataset: { name: 'gsm8k' }, model: { name: 'qwen' } }; };
  assert.deepEqual((await say(null, (p) => { none(p); setup(p); })).fixed, [['Model', 'qwen'], ['Test set', 'gsm8k']]);
  assert.deepEqual((await say(null, setup)).fixed, [['Model', 'demo-model'], ['Test set', 'demo-data']]);
  // A title and a submitter that TallyLock wrote because nobody gave one say nothing.
  const file = await plainFile([[1, 4]]);
  const label = { title: `TallyLock plan ${file.plan.plan_id.slice(0, 8)}`, submitted_by: 'not stated', links: [] };
  assert.deepEqual([saidToBe({ ...file, label }).title, saidToBe({ ...file, label }).submitter], [null, null]);
  assert.equal(saidToBe({ ...file, label: { ...label, title: 'TallyLock plan 00000000' } }).title, 'TallyLock plan 00000000');
  // A lock has a name of its own.
  const locked = await lockedFile([1, 1], 2, { editPlan: (p) => { none(p); } });
  assert.deepEqual(saidToBe(locked).fixed, locked.lock.name ? [['Test set', locked.lock.name]] : []);
});

test('the files that the eval wrote: in this file, left out, or some of them', () => {
  const say = (n, k) => outputLine({ other_count: n, other_checked: k });
  assert.equal(say(0, 0), 'The runs name no output files.');
  assert.deepEqual([say(1, 0), say(20, 0)], ['This file leaves out what the eval wrote: 1 file is named only by its hash.', 'This file leaves out what the eval wrote: 20 files are named only by their hashes.']);
  assert.deepEqual([say(1, 1), say(3, 3)], ['The file that the eval wrote is in this file and matches its hash.', 'The 3 files that the eval wrote are in this file and match their hashes.']);
  assert.deepEqual([say(3, 1), say(3, 2)], ['1 of the 3 files that the eval wrote is in this file and matches its hash. The other 2 are named only by their hashes.',
    '2 of the 3 files that the eval wrote are in this file and match their hashes. The other 1 is named only by its hash.']);
});

test('a Bitcoin proof that is not finished yet is said right after the words about the date, and never beside bad news', () => {
  const pending = (state, more = {}) => ({ ...FINE, ...more, proofs: { ...FINE.proofs, ...more.proofs, bitcoin: { state, seq: null, checked_against: 'online', items: [{ seq: 1, state: 'pending' }, { seq: 2, state }], ...more.bitcoin } } });
  const [date, left, limits] = belowHeadline(FINE);
  for (const state of ['pending', 'insufficient_confirmations']) assert.deepEqual(belowHeadline(pending(state)), [date, [VERDICTS.bitcoin_not_finished, null], left, limits]);
  for (const res of [pending('unknown_block'), pending('pending', { bitcoin: { checked_against: null } })]) assert.deepEqual(belowHeadline(res), [date, left, limits]);
  assert.deepEqual(belowHeadline(pending('pending', { claim: 'mismatch' })), [left]);
});

let made = 0;
const NUMBERS = { P: 'pass', F: 'fail', M: 'missing', E: 'error' };
// runs: a text for each run, or what a failed run is made of.
async function side(runs, edit = {}) {
  made += 1;
  const lock = baseLock(runs.find((run) => typeof run === 'string')?.length ?? edit.K, (l) => {
    if (!edit.cost) l.cost = null;
    if (!edit.human && !edit.needs) l.interventions = null;
    l.tolerance = { pass_rate: edit.tol ?? '0', cost_per_finished_task: edit.costTol ?? '0', intervention_rate: '0' };
  });
  const nonce = edit.nonce ?? made.toString(16).padStart(32, '0');
  // A case without a result has no cost and no count.
  const each = (text, fn) => [...text].map((c, k) => (c === 'M' ? null : fn(k)));
  const attempts = runs.map((text, i) => (typeof text !== 'string' ? { outcome: 'failed', exportText: `none-${i}`, ...text } : {
    verdict: [...text].map((c) => NUMBERS[c]), exportText: edit.exportText?.(i) ?? `${made}-${i}`,
    ...(edit.cost ? { cost: each(text, () => edit.cost[i]) } : {}), ...(edit.human ? { interventions: each(text, (k) => (k < edit.human ? 1 : 0)) } : {}),
    ...(edit.needs ? { interventions: each(text, (k) => Number((edit.needs[i]?.includes ? edit.needs[i] : edit.needs).includes(k))) } : {}),
  }));
  return verifyReceiptBytes(toBytes(await makeImportReceipt({ lock, N: edit.N ?? runs.length, attempts, editPlan: (p) => { p.nonce = nonce; } })));
}
const say = async (a, b, ea, eb) => {
  const got = compareReceipts(await side(a, ea), await side(b, eb));
  return { got, head: compareHeadline(got), rows: claimRows(got), notes: compareNotes(got) };
};
const three = (text) => [text, text, text];

const P = (n) => 'P'.repeat(n);
const F = (n) => 'F'.repeat(n);

test('worse, better, no clear change, not enough runs', async () => {
  const worse = await say(three(P(30)), three(F(4) + P(26)));
  assert.deepEqual(worse.head, ['Worse', 'state-bad']);
  assert.deepEqual(worse.rows[0].lines, ['It fell from 100.0% to 86.7%, by 13.3 points.', 'That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000.',
    '4 of 30 cases passed all 3 runs before and none of the 3 runs now.']);
  const better = await say(three(F(4) + P(26)), three(P(30)));
  assert.deepEqual(better.head, ['Better', null]);
  assert.deepEqual(better.rows[0].lines, ['It rose from 86.7% to 100.0%, by 13.3 points.']);
  const same = await say(three(P(20) + F(10)), three(P(20) + F(10)));
  assert.deepEqual(same.head, ['No clear change', null]);
  assert.deepEqual(same.rows[0].lines, ['It stayed at 66.7%.']);
  const unclear = await say(three(P(40)), [P(40), P(40), F(2) + P(38)]);
  assert.deepEqual(unclear.head, ['No clear change', 'state-warn']);
  assert.equal(unclear.rows[0].lines[1], 'This check cannot tell that from noise: with nothing changed, a drop this large shows up as often as 25 times in 100.');
  const few = await say([P(30)], [F(20) + P(10)]);
  assert.deepEqual(few.head, ['Not enough runs', 'state-warn']);
  assert.deepEqual(few.rows[0], { name: 'Pass rate', word: 'Not enough runs.', cls: 'state-warn', lines: ['It fell from 100.0% to 33.3%, by 66.7 points.'] });
  assert.deepEqual(compareWarnings(few.got), ['Too few runs to judge: 1 completed run before and 1 now, and each side needs at least 3. This is not a pass and not a fail. Record 5 runs of each version.']);
  assert.deepEqual(few.notes, ['1 run before and 1 now, with 30 cases each.', 'No file with the test cases was recorded, so this cannot show whether they changed.']);
  assert.ok(!few.notes.join(' ').includes('Worse'));
  const small = await say(three(P(8)), three(P(8)));
  assert.deepEqual(small.head, ['Not enough runs', 'state-warn']);
  assert.deepEqual(small.rows[0].lines.slice(1), ['If 1 of 8 cases broke outright, this check might not notice it. That is too coarse to call it fine.', 'Record at least 5 runs of each version to notice that.']);
  // Five cases that passed once on each side do not count for test B now, but each of them can the next time.
  const flaky = [P(10), P(5) + F(5), P(5) + F(5)];
  assert.match((await say(flaky, flaky)).rows[0].lines.at(-1), /^Record at least 6 runs of each version/);
});

test('better overall with broken cases says both, and a drop inside the tolerance is still called real', async () => {
  const swapped = await say(three(P(3) + F(5) + P(32)), three(F(3) + P(37)));
  assert.deepEqual(swapped.head, ['Better overall, but 3 cases broke', 'state-warn']);
  assert.ok(swapped.rows[0].lines.includes('3 of 40 cases passed all 3 runs before and none of the 3 runs now, more than chance explains. The pass rate did not fall, because other cases improved. Look at these cases.'));
  assert.deepEqual([swapped.rows[0].word, swapped.rows[0].cls], ['Better.', 'state-warn']);
  // Fewer others improved: the average fell, by no more than chance, and the broken cases alone say that it is worse.
  const alone = await say(Array(5).fill(P(3) + F(2) + P(25)), Array(5).fill(F(3) + P(27)));
  assert.deepEqual([alone.head[0], alone.rows[0].lines], ['Worse', ['It fell from 93.3% to 90.0%, by 3.3 points.', '3 of 30 cases passed all 5 runs before and none of the 5 runs now, more than chance explains: with nothing changed, that many show up at most 1 time in 10,000.']]);
  // The same cases, and as many others repaired: the average stayed, and that is no reason to say nothing.
  const hidden = await say(three(P(3) + F(3) + P(34)), three(F(3) + P(37)));
  assert.deepEqual([hidden.head, hidden.rows[0].word, hidden.rows[0].cls], [['No clear change overall, but 3 cases broke', 'state-warn'], 'No clear change.', 'state-warn']);
  // One case can be chance (test B), so the headline leaves it to the list.
  assert.deepEqual((await say(three(P(1) + F(5) + P(34)), three(F(1) + P(39)))).head, ['Better', null]);
  const real = await say(three(P(40)), three(F(4) + P(36)), { tol: '0.1' }, { tol: '0.1' });
  assert.deepEqual([real.head, real.rows[0].word, real.rows[0].lines.at(-1)], [['A real drop, inside the tolerance', 'state-warn'], 'A real drop, inside the tolerance.',
    'This is a real drop, more than chance explains, but inside the tolerance of 0.1 (10.0 points).']);
  const dear = await say(three(P(20)), three(P(20)), { cost: ['0.1', '0.1', '0.1'], costTol: '0.25' }, { cost: ['0.12', '0.12', '0.12'], costTol: '0.25' });
  assert.deepEqual([dear.head, dear.rows[1].lines], [['A real rise, inside the tolerance', 'state-warn'],
    ['It rose from 0.100000 to 0.120000 USD.', 'This is a real rise, more than chance explains, but inside the tolerance of 0.25 (25% of the cost).']]);
});

test('two values that differ never look the same, and other cases improved only when the rate did not fall', async () => {
  const { got } = await say(three(P(30)), three(F(4) + P(26)), { cost: ['0.1', '0.1', '0.1'] }, { cost: ['0.1', '0.1', '0.1'] });
  const line = (claim, more) => claimRows({ ...got, claims: { ...got.claims, [claim]: { ...got.claims[claim], ...more } } }).find((row) => row.name[0].toLowerCase() === claim[0]).lines;
  assert.equal(line('pass_rate', { baseline: [9000n, 10000n], candidate: [8999n, 10000n], drop: [1n, 10000n] })[0], 'It fell from 90.00% to 89.99%, by 0.01 points.');
  assert.equal(line('pass_rate', { baseline: [2999n, 3000n], candidate: [2990n, 3000n], drop: [9n, 3000n] })[0], 'It fell from 99.97% to 99.67%, by 0.3 points.');
  assert.match(line('pass_rate', { test: { ...got.claims.pass_rate.test, p: '0.0995' } })[1], /shows up at most 10 times in 100\.$/);
  assert.equal(line('pass_rate', { baseline: [1n, 2n], candidate: [49999999999n, 100000000000n], drop: [1n, 100000000000n] })[0], 'It fell from 50.0000000% to 50.0000000%, by 0.0000000 points.');
  assert.equal(line('cost', { baseline: [1n, 10n], candidate: [10000004n, 100000000n] })[0], 'It rose from 0.10000000 to 0.10000004 USD.');
  // What stands after "at least" is never too much, also when it looks like the first value or is the same.
  const least = (candidate) => line('cost', { baseline: [1n, 10n], candidate, bounds: [false, true] })[0];
  assert.deepEqual([least([10000196n, 100000000n]), least([10000004n, 100000000n]), least([1n, 10n])],
    ['It rose from 0.100000 to at least 0.100001 USD.', 'It rose from 0.10000000 to at least 0.10000004 USD.', 'It went from 0.100000 to at least 0.100000 USD.']);
  const broken = (drop, notes) => line('pass_rate', { state: 'not_worse', drop, notes, tolerance: [125n, 1000n], typed: '0.1250' }).slice(1);
  const seen = '4 of 30 cases passed all 3 runs before and none of the 3 runs now, more than chance explains.';
  const held = 'The pass rate fell by no more than the tolerance of 0.1250 (12.5 points). Look at these cases.';
  assert.deepEqual([broken([0n, 1n], ['cases_broken']), broken([1n, 100n], ['cases_broken']), broken([1n, 100n], ['cases_broken', 'drop_within_tolerance'])], [[`${seen} The pass rate did not fall, because other cases improved. Look at these cases.`],
    [`${seen} ${held}`], [`${seen} ${held}`, 'This is a real drop, more than chance explains, but inside the tolerance of 0.1250 (12.5 points).']]);
  // Beyond a tolerance, the words say how large that is.
  assert.equal(line('pass_rate', { tolerance: [2n, 100n], typed: '0.02' })[0], 'It fell from 100.0% to 86.7%, by 13.3 points. That is beyond the tolerance of 0.02 (2.0 points).');
});

test('N-8b: runs that disagree are named as that', async () => {
  const odd = await say(three(P(100)), [P(100), P(100), F(30) + P(70)]);
  assert.deepEqual([odd.head, odd.rows[0].word, odd.rows[0].lines], [['The runs disagree with each other', 'state-warn'], 'The runs disagree with each other.', ['It fell from 100.0% to 90.0%, by 10.0 points.',
    'The drop is more than case noise explains, but only some of the runs show it. They disagree with each other, even when the worst runs now are left out. Something such as an outage may have hit some of them. Run it again.']]);
});

test('N-8c: a baseline run that hides a drop is named, in the words of the gate', async () => {
  const low = await say([P(100), F(60) + P(40), P(100), P(100), P(100)], Array(5).fill(F(5) + P(95)));
  assert.deepEqual([low.head, low.rows[0].word, low.rows[0].cls, low.rows[0].lines], [['The baseline runs disagree with each other', 'state-warn'], 'The baseline runs disagree with each other.', 'state-warn', [
    'It rose from 88.0% to 95.0%, by 7.0 points, but run 2 of the runs before pulls their average down.',
    'Run 2 of the runs before is far below the others. Without it, this comparison would say that the pass rate got worse. Check that run, or record that side again.']]);
  assert.equal(low.got.claims.pass_rate.better, false);
  // The runs and the claim are those of the shared vectors, which the gate wrote.
  let read = 0;
  for (const name of readdirSync(join(VECTORS, 'gate-noise'))) {
    if (!/baseline-runs?-far-/.test(name)) continue;
    const file = (side) => verifyReceiptBytes(new Uint8Array(readFileSync(join(VECTORS, 'gate-noise', name, `${side}.tallylock.json`))));
    const want = JSON.parse(readFileSync(join(VECTORS, 'gate-noise', name, 'expected.json'), 'utf8')).reasons.filter((r) => r.code === 'runs_disagree');
    const rows = claimRows(compareReceipts(await file('baseline'), await file('candidate')));
    const said = (r) => r.detail.replace(/ of the baseline (is|are) far (below|above) its other runs\./, ' of the runs before $1 far $2 the others.').replace('record the baseline again', 'record that side again');
    assert.deepEqual(want.map(said), rows.filter((r) => /^The baseline runs/.test(r.word)).map((r) => r.lines[1]), name);
    read += want.length;
  }
  assert.ok(read >= 4, `${read} sentences`);
  const many = claimRows({ reason: null, cases: 9, failed: { baseline: 0, candidate: 0 }, lost_runs: { baseline: [], candidate: [] }, results: { baseline: {}, candidate: {} }, runs: { baseline: 30, candidate: 30 }, claims: { cost: null, interventions: null, pass_rate: {
    ...low.got.claims.pass_rate, disagree: { side: 'baseline', runs: [...Array(12).keys()].map((i) => i + 1) } } } });
  assert.match(many[0].lines[1], /^Runs 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 and 2 more of the runs before are far below the others\. Without them, .* Check those runs, or/);
});

test('plain scores and one missing lock say what to do', async () => {
  const words = (side) => compareNotes({ reason: 'no_lock', side });
  assert.deepEqual(words(null), ['This page compares test cases, and these two receipts hold none. They were recorded without a lock, the fixed list of cases, so they have at most one score for each run.',
    'On a computer, TallyLock compares such scores. Put the two files in the place of NEW and OLD, and write lower when less is better: `tallylock gate NEW --baseline OLD --score-direction higher --no-require-timestamp --human`']);
  // Two files of one record say that first.
  const file = async (scores, nonce) => verifyReceiptBytes(toBytes(await makeReceipt({ N: 5, editPlan: (p) => { p.nonce = nonce ?? p.nonce; }, attempts: scores.map((numerator) => ({ outcome: 'completed', score: { numerator, denominator: 10 } })) })));
  const said = async (was, is, nonce) => compareNotes(compareReceipts(await file(was), await file(is, nonce)));
  const holds = (m, n) => `Both files are one record: the one shown as before holds ${m}, the one shown as now ${n}.`;
  const FORK = 'Both files began as one record, but their runs differ: a copy of it went on by itself.';
  const all = [5, 4, 6, 5, 7];
  for (const [was, is, first] of [[all.slice(0, 3), all, holds('3 runs', 5)], [all, all.slice(0, 3), holds('5 runs', 3)], [all, all, holds('5 runs', 5)], [[5], all, holds('1 run', 5)],
    [all, [3, 4, 2, 3, 4], FORK], [all, [5, 4, 2, 3, 4], FORK], [[5, 4, 2], all, FORK], [all, [5, 4, 6, 5, 1], FORK]]) assert.deepEqual(await said(was, is), [first, ...words(null)], `${was} | ${is}`);
  assert.deepEqual(await said(all, all, 'f'.repeat(32)), words(null), 'two records with the same runs');
  assert.deepEqual(words('candidate'), ['The candidate has no lock, the fixed list of test cases, and the other receipt has one, so they do not measure the same thing. To compare, record the new version again with the lock of the baseline: run it with --lock and --import.']);
  assert.deepEqual(words('baseline'), ['The baseline has no lock, the fixed list of test cases, and the other receipt has one, so they do not measure the same thing. '
    + 'To compare, record the old version again with the new eval: keep the new test cases and the new lock, put back only what you are testing (the old prompt, model or code), and run it.']);
});

test('which cases got worse: the broken, the falling and the fixed ones, and a sentence when none broke', async () => {
  const lists = async (a, b) => changes((await say(a, b)).got).map(({ title, note, rows, more }) => [title, note, ...rows.map((r) => r.join('')), more].filter(Boolean).join(' | '));
  const none = (some, it = 'each of them', n = 3) => `No case broke. ${some} passed all ${n} runs before, and ${it} passed at least one of the ${n} runs now.`;
  const [all, id] = [three(P(30)), (i) => `case-${String(i).padStart(4, '0')}`];
  assert.deepEqual(await lists(all, [F(1) + P(29), P(30), P(30)]), [none('All 30 cases'),
    'Case that passed less often | One case alone can also move by chance. | case-0000: 3 of 3 runs before, 2 of 3 now']);
  // The largest fall comes first, then the order of the lock. Ten are shown.
  const fell = `Cases that passed less often | The largest moves come first, and one case alone can also move by chance. | case-0012: 3 of 3 runs before, 1 of 3 now | ${Array.from({ length: 9 }, (_, i) => `${id(i)}: 3 of 3 runs before, 2 of 3 now`).join(' | ')} | 3`;
  assert.deepEqual(await lists(all, [F(4) + P(8) + F(1) + P(17), P(4) + F(4) + P(4) + F(1) + P(17), P(8) + F(4) + P(18)]), [none('All 30 cases'), fell]);
  // The same falls, nearly all in one run: the runs disagree, so nothing is said about the cases that held.
  assert.deepEqual(await lists(all, [F(13) + P(17), P(12) + F(1) + P(17), P(30)]), [fell]);
  // An eval with one case only.
  assert.match((await say(Array(5).fill('P'), Array(5).fill('F'))).rows[0].lines.join(' '), / 1 of 1 case passed all 5 runs before and none of the 5 runs now\b/);
  const [broke, fixed] = ['Broken cases | They passed all 3 runs before and none of the 3 runs now.', 'Fixed cases | They passed none of the 3 runs before and all 3 runs now.'];
  assert.deepEqual(await lists(three(P(28) + F(2)), [F(6) + P(24), F(5) + P(25), F(5) + P(25)]), [`${broke} | ${[0, 1, 2, 3, 4].map(id).join(' | ')}`,
    'Other case that passed less often | One case alone can also move by chance. | case-0005: 3 of 3 runs before, 2 of 3 now', `${fixed} | case-0028 | case-0029`]);
  assert.deepEqual(await lists(all, three(F(1) + P(29))), ['Possibly broken case | It passed all 3 runs before and none of the 3 runs now, which chance can do with this many runs. | case-0000']);
  // Too few cases for an answer: they are named all the same, as in the gate's comment.
  assert.deepEqual(await lists(['PF', 'PP', 'PF'], ['PF', 'PF', 'FF']), [none('1 of 2 cases', 'it'),
    'Cases that passed less often | The largest moves come first, and one case alone can also move by chance. | case-0000: 3 of 3 runs before, 2 of 3 now | case-0001: 1 of 3 runs before, 0 of 3 now']);
  // Every one of them passed every run now: the sentence says so.
  assert.deepEqual(await lists(three('P'), three('P')), ['No case broke. 1 of 1 case passed all 3 runs before, and it passed all 3 runs now.']);
  assert.deepEqual(await lists(all, all), ['No case broke. All 30 cases passed all 3 runs before and all 3 runs now.']);
  const some = three(P(28) + F(2));
  assert.deepEqual(await lists(some, some), ['No case broke. 28 of 30 cases passed all 3 runs before, and each of them passed all 3 runs now.']);
  // A failed attempt on either side gave no results, so nobody passed every run beside it.
  const { got } = await say(all, all);
  assert.deepEqual(got.failed, { baseline: 0, candidate: 0 });
  const beside = (baseline, candidate) => caseLists({ ...got, failed: { baseline, candidate } })[0].note;
  const [before, now] = [none('All 30 cases').replace('all 3 runs', 'all 3 compared runs'), (text) => text.replace('of the 3 runs', 'of the 3 compared runs')];
  assert.deepEqual([beside(0, 1), beside(1, 0), beside(2, 1)], [now(none('All 30 cases')), before, now(before)]);
  // 55 cases fell from 4 runs of 5 to 1. The list ends after 50, so nobody can see there whether one of the other 5 is among them.
  const five = (hit, miss) => Array.from({ length: 5 }, (_, run) => `${P(5)}${Array.from({ length: 55 }, (_, i) => (i % 5 === run ? hit : miss)).join('')}`);
  assert.equal((await lists(five('F', 'P'), five('P', 'F')))[0], none('5 of 60 cases', undefined, 5));
  // Nothing to say: no case could have broken, too few runs, and nothing compared.
  assert.deepEqual([await lists(['PF', 'FP', 'FF'], ['PF', 'FP', 'FF']), await lists([P(30)], [P(30)]), caseLists({ claims: null })], [[], [], []]);
});

const five = (text) => Array(5).fill(text);
const M = (n) => 'M'.repeat(n);
const NOT_RUN = (n) => `${n === 1 ? '1 case has' : `${n} cases have`} no result now. ${n === 1 ? 'Was it' : 'Were they'} taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.`;
const NOBODY = { needs: [] };
const E2 = 'EE';
// The lists of what changed. The one of the cases that passed no run has a test of its own.
const changes = (got) => caseLists(got).filter(({ title }) => !/passed none of the runs/.test(title));
const listed = (got) => changes(got).map(({ title, note, rows, more }) => [title ?? note, ...rows.map((r) => r.join('')), more].filter(Boolean).join(' | '));
// What each list says about its cases, but not the note about chance.
const notesOf = (got) => changes(got).filter(({ title, note }) => title && !/by chance\.$/.test(note)).map(({ note }) => note);

test('one and two runs a side, two cases that need a human, and a cost that every run agrees on', async () => {
  const lists = async (n) => notesOf((await say(Array(n).fill(P(10)), Array(n).fill(F(2) + P(8)))).got)[0];
  assert.deepEqual([await lists(1), await lists(2)], ['They passed the one run before and not the one run now, which chance can do with this many runs.', 'They passed both runs before and none of the 2 runs now, which chance can do with this many runs.']);
  // Two other cases need nobody any more, so the rate stays as it was.
  const people = await say(five(P(30)), five(P(30)), { needs: [2, 3] }, { needs: [0, 1] });
  assert.deepEqual(people.rows[1].lines, ['It stayed at 6.7%.', '2 of 30 cases needed a human in none of the 5 runs before and in all 5 runs now, more than chance explains. The human intervention rate did not rise, because other cases improved. Look at these cases.']);
  // Beyond a tolerance, the words say how large that is, also for a cost.
  const cost = (one, costTol = '0') => ({ cost: Array(4).fill(one), costTol });
  const dear = await say(three(P(20)), three(P(20)), cost('0.1', '0.25'), cost('0.2', '0.25'));
  assert.deepEqual(dear.rows[1].lines, ['It rose from 0.100000 to 0.200000 USD. That is beyond the tolerance of 0.25 (25% of the cost).', 'Every run on each side gave the same value, so noise does not explain the rise.']);
  // A run that finished nothing has no cost of its own, and what it spent is in the total.
  const spent = await say([...three(P(20)), P(20)], [...three(P(20)), F(20)], cost('0.1'), cost('0.1'));
  assert.deepEqual(spent.rows[1].lines, ['It rose from 0.100000 to 0.133333 USD.', 'But the average over the runs did not get worse.']);
});

const LOST = { reason: 'import import_unreadable' };
const UNREADABLE = 'the results file was missing, was older than the run, or could not be read';
const FAILURES = JSON.parse(readFileSync(join(VECTORS, 'display', 'failures.json'), 'utf8'));

// What a run of these vectors is made of. A run without a lock has its score as counts.
const runOf = ({ outcome, reason, exit_code: exitCode, scored, files }, i, K) => (outcome !== 'completed' || K === null
  ? { outcome, reason, exitCode, exportText: `run ${i}`, ...(scored ? { score: { numerator: 1, denominator: 4 } } : {}), editResult: (r) => { if (files?.length) r.metadata.tallylock_attempt.import_names = files; } } : 'P'.repeat(K));

test('why runs gave no results: the sentences of the gate, for one file and for both sides of a comparison', async () => {
  const seen = { alone: 0, beside: 0, compared: 0 };
  for (const { name, lock, when, runs, says } of FAILURES) {
    if (when === null) {
      const file = lock ? await side(runs.map((run, i) => runOf(run, i, 4)), { K: 4 }) : await verifyReceiptBytes(toBytes(await makeReceipt({ attempts: runs.map((run, i) => runOf(run, i, null)) })));
      const { value, warnings, notes } = theNumber(file);
      const none = value === 'No score';
      // Beside runs that have a number, they are quiet lines below it.
      assert.deepEqual(none ? warnings : notes.filter((x) => /^(?:In |The results file |One of |TallyLock |Signal )/.test(x) || x.includes('other reasons')), says, name);
      seen[none ? 'alone' : 'beside'] += 1;
    } else if (lock && when !== 'in the baseline') {
      const [here, good] = [runs.map((run, i) => runOf(run, i, 30)), five(P(30))];
      const { got } = await say(...(when === 'now' ? [good, here] : [here, good]), { K: 30 }, { K: 30 });
      assert.deepEqual(compareWarnings(got).map((w) => w.replace(/^.*? (?:so there is nothing to compare(?: with)?|at least 3 on each side|do(?:es)? not show (?:it|them))\. /, '')), [says.join(' ')], name);
      seen.compared += 1;
    }
  }
  assert.ok(seen.alone >= 15 && seen.beside >= 5 && seen.compared >= 4, JSON.stringify(seen));
  // The reason is text of the file, so nothing else of it is ever shown.
  const one = async (reason, exitCode = 0) => theNumber(await side([{ reason, exitCode }], { K: 4 })).warnings;
  for (const reason of ['import import_your_prize', 'import import_constructor', 'import_no_rows', 'import import_no_rows or so', 'an import import_no_rows', 'exit code 7', 'exit code 0 or so', 'recording failed, call me', 'the recording failed', 'interrupted by SIGTERM or so', 'interrupted by a friend']) {
    assert.deepEqual(await one(reason), ['The reason is not known.'], reason);
  }
  assert.deepEqual(await one('interrupted by SIGINT', 130), ['TallyLock was stopped before the command ended.']);
  // Three reasons and all the others, however many runs those are.
  const exits = [2, 2, 2, 3, 3, 3, 4, 4, 4, 5, 5].map((exitCode) => ({ reason: `exit code ${exitCode}`, exitCode }));
  assert.deepEqual(theNumber(await side(exits, { K: 4 })).warnings, [...[2, 3, 4].map((n) => `In 3 of 11 runs, the command ended with exit code ${n}.`), 'In 2 of 11 runs, there were other reasons.']);
});

test('a file without any results says so in place of a number', async () => {
  const say = async (...runs) => { const { name, value, about, runs: each, notes } = theNumber(await side(runs, { K: 4 })); return [name, value, about, each, notes]; };
  for (const [runs, about] of [[[LOST], 'No results from the only run.'], [[LOST, LOST], 'No results from either of the 2 runs.'], [five(LOST), 'No results from any of the 5 runs.']]) assert.deepEqual(await say(...runs), [null, 'No score', about, '', []]);
  const { notes } = theNumber(await side(['PPPF', LOST, 'PPPP', LOST]));
  assert.deepEqual(notes.slice(0, 2), ['2 runs failed. They are not in the average.', `In 2 of 4 runs, ${UNREADABLE}.`]);
  // A finished run without a score has a line of its own beside a score.
  assert.ok(!theNumber(await plainFile([null, [1, 4]])).notes.join(' ').includes('gave no score'));
});

test('a side without results, or with too few because runs failed: the title says it, and the sentence below why', async () => {
  const told = async (a, b, ea = { K: 30 }, eb = { K: 30 }) => { const { got, head } = await say(a, b, ea, eb); return [head[0], ...compareWarnings(got)]; };
  const [good, none, least] = [five(P(30)), five(LOST), ', and an answer needs at least 3 on each side.'];
  const [now, before] = ['No results from any of the 5 runs now', 'No results from any of the 5 runs before'];
  const [why, whyBefore] = [`${now}, so there is nothing to compare. In 5 of 5 runs now, ${UNREADABLE}.`, `${before}, so there is nothing to compare with. In 5 of 5 runs before, ${UNREADABLE}.`];
  assert.deepEqual([await told(good, none), await told(none, good), await told(none, none)], [[now, why], [before, whyBefore], [now, why, whyBefore]]);
  assert.deepEqual(await told(good, [LOST]), ['No results from the only run now', `No results from the only run now, so there is nothing to compare. In the one run now, ${UNREADABLE}.`]);
  assert.deepEqual(await told(good, [LOST, LOST]), ['No results from either of the 2 runs now', `No results from either of the 2 runs now, so there is nothing to compare. In both runs now, ${UNREADABLE}.`]);
  // No answer, so no colour of one, and nothing to say for each claim.
  const { head, rows, notes, got } = await say(good, none, {}, { K: 30 });
  assert.deepEqual([head[1], rows, notes[0]], ['state-warn', [], '5 runs with results before and 0 now, with 30 cases each.']);
  const [two, few] = [[P(30), ...three(LOST), P(30)], 'Only 2 of the 5 runs now gave results'];
  assert.deepEqual(await told(good, two), [few, `${few}${least} In 3 of 5 runs now, ${UNREADABLE}.`]);
  assert.deepEqual(await told(two, good), [few.replace('now', 'before'), `${few.replace('now', 'before')}${least} In 3 of 5 runs before, ${UNREADABLE}.`]);
  const short = await say(good, [P(30), ...three(LOST), F(1) + P(29)]);
  assert.deepEqual([short.rows, caseLists(short.got), short.notes[0]], [[], [], '5 runs with results before and 2 now, with 30 cases each.']);
  // Three are enough, and no more than that is said. Too few that were asked for are another matter, also beside failed runs.
  const lost = `2 runs now failed, so they were not compared, and these numbers do not show them. In 2 of 5 runs now, ${UNREADABLE}.`;
  assert.deepEqual(await told(good, [P(30), LOST, P(30), LOST, F(1) + P(29)]), ['No clear change', lost]);
  const stopped = { outcome: 'aborted', reason: 'interrupted by SIGTERM', exitCode: 143 };
  assert.deepEqual(await told(good, [...good, stopped]), ['No clear change', '1 run now failed, so it was not compared, and these numbers do not show it. In 1 of 6 runs now, TallyLock was stopped before the command ended.']);
  const asked = (a, b) => `Too few runs to judge: ${a} completed runs before and ${b} now, and each side needs at least 3. This is not a pass and not a fail. Record 5 runs of each version.`;
  assert.deepEqual(await told([P(30), P(30)], good), ['Not enough runs', asked(2, 5)]);
  assert.deepEqual(await told([P(30), P(30)], two), [few, `${few}${least} In 3 of 5 runs now, ${UNREADABLE}.`, asked(2, 2)]);
  assert.deepEqual(await told([P(30), P(30)], [P(30), LOST, P(30), LOST, P(30)]), ['Not enough runs', asked(2, 3), lost]);
  // What else can make an answer a wrong one stands behind it.
  assert.equal(compareHeadline({ ...got, dataset_changed: true })[0], `${now}, and the file with the test cases differs`);
  // Of one record, only the later runs are now, and the earlier failed ones are those of before.
  const one = { N: 9, nonce: 'a'.repeat(32), exportText: (i) => `one-${i}` };
  const first = [...three(P(30)), LOST];
  const longer = async (more) => compareWarnings((await say(first, [...first, ...more], one, one)).got).filter((w) => !w.startsWith('Now: the record has room'));
  const old = `1 run before failed, so it was not compared, and these numbers do not show it. In 1 of 4 runs before, ${UNREADABLE}.`;
  assert.deepEqual(await longer(three(P(30))), [old]);
  assert.deepEqual(await longer(three(LOST)), [`No results from any of the 3 runs now, so there is nothing to compare. In 3 of 3 runs now, ${UNREADABLE}.`,
    // Where nothing is compared, no numbers stand there that could leave a run out.
    `1 run before failed. In 1 of 4 runs before, ${UNREADABLE}.`]);
  // Nothing is later. That is no failed run, and the rows say it.
  const same = await say(first, first, one, one);
  assert.deepEqual([same.head[0], same.rows[0].word], ['Not enough runs', 'Not enough runs.']);
});

test('a side with more errors than answers: the title says it, in place of an answer', async () => {
  const E = (n) => 'E'.repeat(n);
  const title = async (a, b) => (await say(a, b)).head;
  assert.deepEqual(await title(three(P(14)), three(E(14))), ['Every case ended in an error in all 3 runs now', 'state-warn']);
  assert.deepEqual(await title(three(E(14)), three(P(14))), ['Every case ended in an error in all 3 runs before', 'state-warn']);
  assert.deepEqual([(await title(three(P(14)), [E(14)]))[0], (await title(three(P(14)), [E(14), E(14)]))[0]], ['Every case ended in an error in the only run now', 'Every case ended in an error in both runs now']);
  assert.equal((await title(three(P(14)), three(E(12) + 'MM')))[0], 'No case passed or failed in any of the 3 runs now');
  // Before the number of runs, as in the gate.
  assert.equal((await title([E(12) + 'MM', LOST, E(12) + 'MM'], three(P(14))))[0], 'No case passed or failed in either of the 2 finished runs before');
  assert.equal((await title([...three(E(12) + 'MM'), LOST], three(P(14))))[0], 'No case passed or failed in any of the 3 finished runs before');
  assert.equal((await title(three(P(14)), [E(14), E(14), LOST, E(14)]))[0], 'Every case ended in an error in all 3 finished runs now');
  assert.equal((await title(three(P(14)), [LOST, E(14)]))[0], 'Every case ended in an error in the only finished run now');
  // More than half of the cases times the runs, with the missing ones: the kind that alone is more than half, or both.
  assert.deepEqual(await title(three(P(14)), [E(14), E(8) + P(6), P(14)]), ['Most results now are errors (22 of 42)', 'state-warn']);
  assert.deepEqual(await title([E(14), E(8) + F(6), 'MMPPPPPPPPPPPP'], three(P(14))), ['Most results before are errors (22 of 42)', 'state-warn']);
  assert.deepEqual(await title(three(P(14)), three(M(9) + P(5))), ['Most results now are missing (27 of 42)', 'state-warn']);
  assert.equal((await title(three(M(8) + E(2) + P(4)), three(P(14))))[0], 'Most results before are missing (24 of 42)');
  assert.equal((await title(three(P(14)), three(E(6) + M(3) + P(5))))[0], 'Most results now are errors or missing (27 of 42)');
  assert.equal((await title(three(P(14)), three(E(7) + M(7))))[0], 'No case passed or failed in any of the 3 runs now');
  // Exactly half is enough since 0.3.10, and "most" would not be true of it.
  assert.deepEqual(await title(three(P(14)), three(E(7) + P(7))), ['Half of the results now are errors (21 of 42)', 'state-warn']);
  assert.equal((await title(three(E(4) + M(3) + P(7)), three(P(14))))[0], 'Half of the results before are errors or missing (21 of 42)');
  assert.equal((await title(three(P(14)), three(M(7) + P(7))))[0], 'Half of the results now are missing (21 of 42)');
  assert.equal((await title(three(P(14)), [E(7) + M(1) + P(6), E(7) + P(7), E(7) + P(7)]))[0], 'Most results now are errors or missing (22 of 42)');
  // One less is an answer, with a word on the errors.
  assert.equal((await title(three(P(14)), [E(6) + P(8), E(7) + P(7), E(7) + P(7)]))[0], 'Worse, but many results are errors');
  assert.equal((await title(three(P(14)), [E(3) + M(3) + P(8), E(4) + M(3) + P(7), E(4) + M(3) + P(7)]))[0], 'Worse, but many results are errors');
  assert.equal((await title(three(P(14)), [M(6) + P(8), M(7) + P(7), M(7) + P(7)]))[0], 'Worse');
  // Fewer errors on the other side are nothing to speak of: there is no answer that they could change.
  assert.equal((await title(three(E(2) + P(12)), three(E(14))))[0], 'Every case ended in an error in all 3 runs now');
  assert.equal((await title(three(E(14)), three(E(14))))[0], 'Every case ended in an error in all 3 runs now');
  // Nothing is said about claims and cases, as with a side without results: "Better." would stand below it.
  for (const [a, b] of [[P(14), E(14)], [E(14), P(14)], [E(8) + P(6), P(14)], [P(14), M(8) + P(6)]]) {
    const { got, rows, notes } = await say(three(a), three(b));
    assert.deepEqual([rows, caseLists(got), notes], [[], [], ['3 runs before and 3 now, with 14 cases each.']]);
  }
  assert.deepEqual((await say(three(P(14)), three(E(6) + P(8)))).rows.map((row) => row.word), ['Worse.']);
});

test('a side with mostly errors or missing results: below the title stands what they are, with its numbers', async () => {
  const E = (n) => 'E'.repeat(n);
  const said = async (a, b) => { const { got, notes } = await say(a, b); return [compareWarnings(got), notes.filter((n) => /^\d+ of \d+ results /.test(n))]; };
  const [errors, missing] = ['the eval got no answer or no score there.', 'the results file had no result for these cases.'];
  const [look, early] = ['Check the key, the service and its limits.', 'That can be a run that stopped early or ran only some of the cases.'];
  assert.deepEqual(await said(three(P(14)), three(E(14))), [[`There is nothing to compare. 42 of 42 results now are errors: ${errors} ${look}`], []]);
  assert.deepEqual(await said(three(E(14)), three(P(14))), [[`There is nothing to compare with. 42 of 42 results before are errors: ${errors}`], []]);
  assert.deepEqual(await said(three(P(14)), three(M(9) + P(5))), [[`There is nothing to compare. 27 of 42 results now are missing: ${missing} ${early}`], []]);
  assert.deepEqual(await said(three(M(9) + P(5)), three(P(14))), [[`There is nothing to compare with. 27 of 42 results before are missing: ${missing}`], []]);
  assert.deepEqual(await said(three(P(14)), three(E(4) + M(4) + P(6))), [[`There is nothing to compare. 12 of 42 results now are errors: ${errors} ${look} 12 of 42 results now are missing: ${missing} ${early}`], []]);
  assert.deepEqual(await said(three(E(4) + M(4) + P(6)), three(P(14))), [[`There is nothing to compare with. 12 of 42 results before are errors: ${errors} 12 of 42 results before are missing: ${missing}`], []]);
  assert.deepEqual(await said(three(P(14)), [E(1) + M(9) + P(4), M(10) + P(4), M(10) + P(4)]), [[`There is nothing to compare. 1 of 42 results now is an error: ${errors} ${look} 29 of 42 results now are missing: ${missing} ${early}`], []]);
  // Behind it the runs that failed, and the other side, the candidate first.
  assert.deepEqual(await said(three(P(14)), [E(14), LOST, E(14), E(14)]), [[`There is nothing to compare. 42 of 42 results now are errors: ${errors} ${look} In 1 of 4 runs now, the results file was missing, was older than the run, or could not be read.`], []]);
  assert.deepEqual(await said(three(E(14)), three(M(9) + P(5))), [[`There is nothing to compare. 27 of 42 results now are missing: ${missing} ${early}`, `There is nothing to compare with. 42 of 42 results before are errors: ${errors}`], []]);
  assert.deepEqual(await said([...three(P(14)), LOST, LOST], three(E(14))), [[`There is nothing to compare. 42 of 42 results now are errors: ${errors} ${look}`, '2 runs before failed. In 2 of 5 runs before, the results file was missing, was older than the run, or could not be read.'], []]);
  assert.deepEqual(await said(three(E(4) + P(10)), three(E(14))), [[`There is nothing to compare. 42 of 42 results now are errors: ${errors} ${look}`], []]);
  // The new cases of the candidate count there too: a sentence on every case has to be true of them. Behind an answer they do not.
  const erred = `${errors} They count as failed. Check the key, the service and its limits before you look at the cases.`;
  const more = async (text) => { const { got, head } = await say(three(P(14)), three(text)); return [head[0], ...compareWarnings(got)]; };
  assert.deepEqual(await more(P(14) + E(16)), ['Most results now are errors (48 of 90)', `There is nothing to compare. 48 of 90 results now are errors: ${errors} ${look}`]);
  assert.deepEqual(await more(E(14) + P(16)), ['Worse, but many results are errors', `42 of 42 results now are errors: ${erred}`]);
  assert.deepEqual(await more(P(14) + E(2) + P(8)), ['No clear change']);
  // With an answer in the title, the rows name the cases without a result, and nothing more is said of them.
  assert.deepEqual(await said(three(P(14)), three(M(6) + P(8))), [[], []]);
  assert.deepEqual(await said(three(M(6) + P(8)), three(P(14))), [[], []]);
  assert.equal((await said([P(3)], ['EMP']))[0][0], `There is nothing to compare. 1 of 3 results now is an error: ${errors} ${look} 1 of 3 results now is missing: ${missing} ${early}`);
});

test('a comparison says when later runs may have been left out of a file, because the cut could be made where it helps', async () => {
  const { got } = await say(three(P(30)), three(P(30)));
  const told = (baseline, candidate, same_plan = false) => compareWarnings({ ...got, in_file: { baseline, candidate }, same_plan });
  const end = ' Later runs may have been left out.';
  assert.deepEqual(told([3, 3], [3, 3]), []);
  assert.deepEqual(told([5, 100], [5, 100]), [`Both records have room for 100 runs, and 5 are in each file.${end}`]);
  assert.deepEqual(told([1, 100], [1, 100]), [`Both records have room for 100 runs, and 1 is in each file.${end}`]);
  assert.deepEqual(told([5, 100], [5, 5]), [`Before: the record has room for 100 runs, and 5 are in the file.${end}`]);
  assert.deepEqual(told([5, 5], [1, 2]), [`Now: the record has room for 2 runs, and 1 is in the file.${end}`]);
  assert.deepEqual(told([5, 100], [4, 100]), [`Before: the record has room for 100 runs, and 5 are in the file. Now: the record has room for 100 runs, and 4 are in the file.${end}`]);
  assert.deepEqual(compareWarnings((await say(three(P(30)), three(P(30)), { N: 100 }, { N: 5 })).got), [`Before: the record has room for 100 runs, and 3 are in the file. Now: the record has room for 5 runs, and 3 are in the file.${end}`]);
  // Of one plan, the newer file holds what the older one lacks.
  assert.deepEqual([told([5, 10], [10, 10], true), told([5, 100], [10, 100], true)], [[], [`Now: the record has room for 100 runs, and 10 are in the file.${end}`]]);
  assert.deepEqual(compareWarnings({ ...got, reason: 'different_lock', runs: null, failed: null, in_file: null }), []);
});

test('a case that no candidate run has a result for: the list says so, and the reason asks once whether it was taken out', async () => {
  const id = (i) => `case-${String(i).padStart(4, '0')}`;
  const mark = ': no result now';
  const gone = await say(five(P(30)), five(M(1) + P(29)), NOBODY, NOBODY);
  assert.deepEqual([gone.head, gone.rows[0].lines], [['Worse', 'state-bad'], ['It fell from 100.0% to 96.7%, by 3.3 points.', 'That is more than noise: with nothing changed, a drop this large shows up at most 4 times in 1,000.',
    '1 of 30 cases passed all 5 runs before and none of the 5 runs now.', NOT_RUN(1)]]);
  // Behind the first claim only, though both say worse.
  assert.deepEqual([gone.rows[1].word, gone.rows[1].lines.includes(NOT_RUN(1))], ['Worse.', false]);
  assert.deepEqual(listed(gone.got), [`Broken case | ${id(0)}${mark}`, `Case that now always needs a human | ${id(0)}${mark}`]);
  assert.deepEqual(notesOf(gone.got), ['It passed all 5 runs before and none of the 5 runs now.', 'It needed one in all 5 runs now and in none of the 5 runs before.']);
  // A case without a result in only some of the runs is a case like any other. One that passed only sometimes before stands in the other list.
  const some = await say(['PPP' + P(27), 'PPF' + P(27), 'PPP' + P(27), 'PPF' + P(27), 'PPP' + P(27)], ['MFM' + P(27), ...Array(4).fill('MMM' + P(27))]);
  assert.deepEqual(listed(some.got), [`Broken cases | ${id(0)}${mark} | ${id(1)}`, `Other case that passed less often | ${id(2)}: 3 of 5 runs before, no result now`]);
  assert.deepEqual(some.rows[0].lines.slice(-2), ['3 of 30 cases passed less often than before. 2 of them passed all 5 runs before and none of the 5 runs now.', NOT_RUN(2)]);
  // With so few runs a broken case can be chance, and the list says so. That it was not run stays true.
  const few = await say(three(P(30)), three(M(1) + P(29)));
  assert.deepEqual([few.rows[0].word, few.rows[0].lines.at(-1), listed(few.got)], ['No clear change.', NOT_RUN(1), [`Possibly broken case | ${id(0)}${mark}`]]);
  // It passed in no run, so the pass rate says nothing about it. The next claim does.
  const never = await say(five(F(3) + P(27)), five(M(3) + P(27)), NOBODY, NOBODY);
  assert.deepEqual([never.rows.map((r) => r.word), never.rows.map((r) => r.lines.includes(NOT_RUN(3)))], [['No clear change.', 'Worse.'], [false, true]]);
  // A case that had no result before either was not taken out, and it explains nothing about the one that broke.
  const both = await say(five(M(1) + P(29)), five(M(1) + F(1) + P(28)), NOBODY, NOBODY);
  assert.deepEqual([both.head[0], both.rows.map((r) => r.lines.filter((line) => line.includes('no result'))), both.got.claims.pass_rate.no_result, both.got.claims.interventions.no_result],
    ['Worse', [[], []], undefined, undefined]);
  assert.deepEqual(listed(both.got), [`Broken case | ${id(1)}`]);
  // One result in one baseline run is enough.
  assert.deepEqual((await say(['F' + P(29), ...Array(4).fill('M' + P(29))], five(M(1) + F(1) + P(28)))).got.claims.pass_rate.no_result, { count: 1, broken: 0, cases: [] });
});

test('the headline does not call a case broken that was not run', async () => {
  const head = async (a, b, ...edits) => (await say(five(a), five(b), ...edits)).head;
  const one = await say(five(P(1) + F(1) + P(28)), five(M(1) + P(29)));
  assert.deepEqual([one.head, one.rows[0].lines], [['No clear change overall, but 1 case has no result', 'state-warn'], ['It stayed at 96.7%.',
    '1 of 30 cases passed all 5 runs before and none of the 5 runs now, more than chance explains. The pass rate did not fall, because other cases improved. Look at this case.', NOT_RUN(1)]]);
  assert.deepEqual(await head(P(2) + F(2) + P(26), M(2) + P(28)), ['No clear change overall, but 2 cases have no result', 'state-warn']);
  assert.deepEqual(await head(P(2) + F(5) + P(33), M(2) + P(38)), ['Better overall, but 2 cases have no result', 'state-warn']);
  // One of the two did run, and failed.
  assert.deepEqual(await head(P(2) + F(2) + P(26), 'MF' + P(28)), ['No clear change overall, but 2 cases broke', 'state-warn']);
  // Two have no result, but one of them passed in no run before, so it did not break either.
  assert.deepEqual(await head(P(2) + F(3) + P(25), 'MFM' + P(27)), ['No clear change overall, but 2 cases broke', 'state-warn']);
  // Cases that passed in no run: only the human interventions show that they are gone.
  const people = [{ needs: [5, 6, 7] }, { needs: [] }];
  assert.deepEqual(await head(F(3) + P(37), M(3) + P(37), ...people), ['No clear change overall, but 3 cases have no result', 'state-warn']);
  assert.deepEqual(await head(F(3) + P(37), `MMF${P(37)}`, people[0], { needs: [2] }), ['No clear change overall, but 3 cases now always need a human', 'state-warn']);
});

test('cases that passed none of the runs, before or now: the last list of the pass rate, because nothing changed there', async () => {
  const id = (i) => `case-${String(i).padStart(4, '0')}`;
  const last = async (a, b) => caseLists((await say(a, b)).got).at(-1);
  // One wrong in every run, one an error or without a result somewhere, one that passed once.
  assert.deepEqual(await last(five('FFF' + P(27)), ['FEF' + P(27), 'FMP' + P(27), ...three('FFF' + P(27))]), { title: 'Cases that passed none of the runs, before or now', rows: [[id(0), ''], [id(1), '']], more: 0 });
  // "None of the runs" is true for a wrong answer, an error and a missing result alike, on one side or on both, for one case and also when
  // half of all results are errors. So the title is the same for all of them.
  const one = 'Case that passed none of the runs, before or now';
  const title = async (a, b) => (await last(a, b)).title;
  for (const a of 'FEM') for (const b of 'FEM') assert.equal(await title(five(a + P(29)), five(b + P(29))), one, a + b);
  assert.equal(await title(five('FF' + P(28)), five('FE' + P(28))), 'Cases that passed none of the runs, before or now');
  const errors = five('F' + P(29)).map((_, i) => (i ? 'F' + P(29) : 'F' + 'E'.repeat(15) + P(14)));
  assert.deepEqual([await title(errors, five('F' + P(29))), await title(five('F' + P(29)), errors)], [one, one]);
  // One pass on either side is enough to stand elsewhere: among the fixed, the broken or those that moved.
  const none = async (a, b) => caseLists((await say(a, b)).got).filter((list) => /passed none/.test(list.title)).length;
  assert.deepEqual([await none(five(F(2) + P(28)), five(P(30))), await none(five(P(30)), five(F(2) + P(28))), await none(five('E' + P(29)), five(P(30)))], [0, 0, 0]);
  assert.deepEqual([await none(five(F(1) + P(29)), [P(30), ...Array(4).fill(F(1) + P(29))]), await none([P(30), ...Array(4).fill(F(1) + P(29))], five(F(1) + P(29)))], [0, 0]);
  // Ten names, as for the cases that moved. The count is that of all.
  const { rows, more } = await last(three(F(60) + P(10)), three(F(60) + P(10)));
  assert.deepEqual([rows.length, rows.at(-1)[0], more], [10, id(9), 50]);
  // One or two runs say little, as in the gate. Where nothing is compared, there are no lists.
  const few = async (n) => (await last(Array(n).fill('F' + P(29)), five('F' + P(29))))?.title;
  assert.deepEqual([await few(3), await few(2)], [one, undefined]);
  assert.deepEqual(caseLists((await say(five(F(2) + P(28)), five(LOST))).got), []);
  // The human interventions have no such list, also when a case needed somebody in every run.
  const people = await say(five(F(1) + P(29)), five(F(1) + P(29)), { needs: [0, 1] }, { needs: [0, 1] });
  assert.equal(caseLists(people.got).filter(({ title }) => title?.includes('passed none')).length, 1);
});

test('a case that the baseline never ran did not fail there', async () => {
  const id = (i) => `case-${String(i).padStart(4, '0')}`;
  const both = await say(['MFMF' + P(26), ...Array(4).fill('MFFF' + P(26))], five(P(30)), NOBODY, NOBODY);
  assert.deepEqual(both.head, ['Better', null]);
  // The third case has a result in some baseline runs, and it failed there. So nobody can say that it failed all five.
  assert.deepEqual(listed(both.got).slice(1), [`Fixed cases | ${[1, 2, 3].map(id).join(' | ')}`, `Case without a result before | ${id(0)}`, `Case that needs no human now, and had no result before | ${id(0)}`,
    `Other case that needed a human less often | ${id(2)}: 1 of 5 runs before, 0 of 5 now`]);
  assert.deepEqual(notesOf(both.got), ['They passed none of the 5 runs before and all 5 runs now.', 'It had no result in any of the 5 runs before and passed all 5 runs now.', 'It had no result in any of the 5 runs before and needed a human in none of the 5 runs now.']);
  // One kind alone gets one list.
  assert.deepEqual([listed((await say(five('MM' + P(28)), five(P(30)))).got).slice(1), listed((await say(five('FF' + P(28)), five(P(30)))).got).slice(1)],
    [[`Cases without a result before | ${id(0)} | ${id(1)}`], [`Fixed cases | ${id(0)} | ${id(1)}`]]);
  // Names stop after 50. Each list counts its own, also when none of its names is left.
  const many = async (text) => caseLists((await say(three(text), three(P(70)))).got).filter((l) => l.title).map(({ title, rows, more }) => [title, rows.length, more]);
  assert.deepEqual(await many(F(25) + M(30) + P(15)), [['Fixed cases', 25, 0], ['Cases without a result before', 25, 5]]);
  assert.deepEqual(await many(F(55) + M(5) + P(10)), [['Fixed cases', 50, 5], ['Cases without a result before', 0, 5]]);
});

test('one or two runs, and runs that failed: the words count them', async () => {
  // Fixed, without a result before and without an answer before, with n runs of each version.
  const notes = async (n) => notesOf((await say(Array(n).fill('FME' + P(27)), Array(n).fill(P(30)))).got);
  assert.deepEqual(await notes(1), ['It failed the one run before and passed the one run now.', 'It had no result in the one run before and passed the one run now.', 'It had an error or no result in the one run before and passed the one run now.']);
  assert.deepEqual(await notes(2), ['It passed none of the 2 runs before and both runs now.', 'It had no result in either of the 2 runs before and passed both runs now.', 'It had an error or no result in both runs before and passed both runs now.']);
  const people = (n) => say(Array(n).fill(P(30)), Array(n).fill(P(30)), { needs: [0] }, { needs: [1] });
  assert.deepEqual(notesOf((await people(1)).got), ['It needed one in the one run now and not in the one run before, which chance can do with this many runs.', 'It needed one in the one run before and not in the one run now.']);
  const { got } = await say(five('FME' + P(27)), five(P(30)));
  assert.deepEqual(notesOf({ ...got, failed: { baseline: 1, candidate: 2 } }), ['It passed none of the 5 compared runs before and all 5 compared runs now.', 'It had no result in any of the 5 compared runs before and passed all 5 compared runs now.',
    'It had an error or no result in all 5 compared runs before and passed all 5 compared runs now.']);
  // A cost for each finished task: none was finished before, or none now.
  const cost = (n) => ({ cost: Array(n).fill('0.1') });
  const line = async (a, b) => (await say(a, b, cost(a.length), cost(b.length))).rows.find((row) => row.name === 'Cost per finished task').lines[0];
  const [no, all] = [F(30), P(30)];
  assert.deepEqual([await line(five(no), five(all)), await line([no, no], [all, all]), await line([no], [all])], ['None of the 5 runs before', 'None of the 2 runs before', 'The one run before'].map((runs, i) => `${runs} finished ${i === 2 ? 'no' : 'a'} task, so there is no cost to compare with.`));
  assert.deepEqual([await line(five(all), three(no)), await line(five(all), [no]), await line([all], [no])], [['None of the 3 runs now finished a', 'The runs'], ['The one run now finished no', 'The runs'], ['The one run now finished no', 'The one run']].map(([none, before]) => `${none} task, so the cost per finished task has no upper limit. ${before} before finished some.`));
});

test('N-17: what the comparison could have seen', async () => {
  const { notes } = await say(three(P(30)), three(P(28) + F(2)));
  assert.deepEqual(notes, [
    '3 runs before and 3 now, with 30 cases each.',
    'No file with the test cases was recorded, so this cannot show whether they changed.',
    'This check would usually notice if 2 cases broke, out of the 30 that passed all 3 runs before.',
    'A drop of the pass rate under 8.9 points can look like noise when it is spread over many cases.',
    'Five runs of each version can see smaller changes than three.',
    'When nothing changed, the runs are independent and both sides have equally many, at most 5 comparisons in 100 say "worse". Runs that go bad together, as in an outage, can raise that.',
  ]);
});

test('N-17: which drop can hide, beside the one of this comparison', async () => {
  const { got } = await say(five(P(30)), five(P(30)), NOBODY, NOBODY);
  const { pass_rate, interventions } = got.claims;
  const told = (claim, more, runs = got.runs) => compareNotes({ ...got, runs, claims: { pass_rate: { ...pass_rate, seen: null }, interventions: null, [claim]: { ...got.claims[claim], ...more } } })
    .filter((n) => /usually notice|look like noise|can only see/.test(n));
  const m = (n) => [BigInt(n), 1000000n];
  const [limit, more] = [{ half_width: m(40000), half_width_4x: m(10000) }, ' More runs find smaller drops: with 20 runs of each version the limit would be about 1.0 points.'];
  const alone = 'A drop of the pass rate under 4.0 points can look like noise when it is spread over many cases';
  const under = (here) => `${alone}${here}.${more}`;
  const quiet = { ...limit, seen: null };
  assert.deepEqual(told('pass_rate', { ...quiet, drop: m(12345) }), [under(', and the drop here, 1.2 points, is under that')]);
  // A gain, no change, a drop as large as the number, and one that a test saw, also inside a tolerance: nothing to set beside it.
  const seen = (one) => ({ drop: m(12345), [one]: { ...pass_rate[one], significant: true } });
  for (const other of [{ drop: [-1n, 100n] }, { drop: [0n, 1n] }, { drop: m(40000) }, seen('test'), seen('broken')]) assert.deepEqual(told('pass_rate', { ...quiet, ...other }), [under('')]);
  // It is never shown as nothing, nor as the number itself: then it gets more places.
  assert.deepEqual(told('pass_rate', { ...quiet, drop: m(400) }), [under(', and the drop here, 0.04 points, is under that')]);
  assert.deepEqual(told('pass_rate', { ...quiet, drop: m(39960) }), [under(', and the drop here, 3.996 points, is under that')]);
  // Rounded up: 3.9001 points are not promised as 3.9, and a drop of 3.95 points is not under them.
  assert.deepEqual(told('pass_rate', { ...quiet, half_width: m(39001), drop: m(39500) }), [under('')]);
  assert.match(told('pass_rate', { ...quiet, half_width: m(39001), half_width_4x: m(1), drop: [0n, 1n] })[0], / under 4\.0 points .* about 0\.1 points\.$/);
  assert.match(told('pass_rate', { ...quiet, drop: [0n, 1n] }, { baseline: 5, candidate: 6 })[0], /\. More runs find smaller drops: with four times as many runs the limit would be about 1\.0 points\.$/);
  // The rate can fall as far as the limit, less far, and not as far as the limit with more runs either. When nothing passed before, nothing can fall.
  const from = (baseline, more) => told('pass_rate', { ...quiet, baseline, drop: [0n, 1n], ...more });
  const any = 'Spread over many cases, a drop of the pass rate of any size can look like noise.';
  const fewer = `${any} More runs help: with 20 runs of each version, only one under about 1.0 points could.`;
  assert.deepEqual([from(m(40000)), from(m(39999)), from(m(10000)), from([0n, 1n])], [[under('')], [fewer], [any], []]);
  // Not even a loss of all would do, now and with more runs. And nothing of the kind stands beside a claim that is worse.
  assert.deepEqual([from(m(500000), { half_width: null }), from(m(500000), { half_width: null, half_width_4x: null }), from(m(39999), { state: 'worse' }), from(m(500000), { half_width: null, state: 'worse' }), from(m(40000), { state: 'worse' })],
    [[fewer], [any], [], [], [`${alone}.`]]);
  // What more runs could see is of no use beside a clear answer: worse, better, or a drop inside the tolerance.
  for (const other of [{ state: 'worse' }, { better: true }, { notes: ['drop_within_tolerance'] }]) assert.deepEqual(from(m(500000), other), [`${alone}.`]);
  assert.deepEqual(from(m(500000), { better: true, half_width: null }), [any]);
  assert.deepEqual(from(m(500000), { state: 'unclear', better: false }), [under('')]);
  // The third claim reads the other way: it can rise by what is left above it.
  const people = (more) => told('interventions', { ...limit, seen: 2, drop: [0n, 1n], ...more });
  const notice = 'This check would usually notice if 2 cases needed a human in all 5 runs now, out of the 30 that needed none in the 5 runs before.';
  assert.deepEqual(people({ drop: m(12345), baseline: m(100000) }).filter((n) => !n.includes('pass rate')),
    [notice, `A rise of the human intervention rate under 4.0 points can look like noise when it is spread over many cases, and the rise here, 1.2 points, is under that.${more.replace('drops', 'rises')}`]);
  assert.equal(people({ baseline: m(970000) }).at(-1), 'Spread over many cases, a rise of the human intervention rate of any size can look like noise. More runs help: with 20 runs of each version, only one under about 1.0 points could.');
  assert.ok(!people({ baseline: [1n, 1n] }).some((n) => n.includes('intervention')));
  // Only cases that were good in every baseline run can break, and all of them may be too few to be noticed.
  const steady = (n, k = 0) => ({ ...(k ? interventions : pass_rate), seen: 2, broken: { ...pass_rate.broken, steady: n } });
  const breaks = (first, second = null) => compareNotes({ ...got, claims: { pass_rate: first, interventions: second } }).filter((n) => /notice if/.test(n));
  const [out, only] = ['out of the 3 that passed all 5 runs before', (n) => `the only one${n === 1 ? '' : 's'} that passed all 5 runs before`];
  assert.deepEqual([0, 1, 2, 3].map((n) => breaks(steady(n))), [[], [`This check might not notice if 1 case broke, ${only(1)}.`],
    [`This check would usually notice if 2 cases broke, ${only(2)}.`], [`This check would usually notice if 2 cases broke, ${out}.`]]);
  assert.deepEqual(breaks({ ...steady(3), seen: 1 }), [`This check would usually notice if 1 case broke, ${out}.`]);
  assert.deepEqual(breaks(steady(1), steady(3, 1)), [`This check would usually notice if 2 cases needed a human in all 5 runs now, out of the 3 that needed none in the 5 runs before, but it might not notice if 1 case broke, ${only(1)}.`]);
  assert.deepEqual(breaks({ ...steady(30), seen: 31 }, { ...steady(1, 1), seen: 4 }), [`This check might not notice if 30 cases broke, ${only(30)}, or if 1 case needed a human in all 5 runs now, the only one that needed none in the 5 runs before.`]);
  // Beside failed runs, the words say which runs they mean.
  const beside = compareNotes({ ...got, runs: { baseline: 4, candidate: 3 }, failed: { baseline: 1, candidate: 2 }, claims: { pass_rate: steady(3), interventions: steady(2, 1) } }).find((n) => /notice if/.test(n));
  assert.equal(beside, 'This check would usually notice if 2 cases broke, out of the 3 that passed all 4 compared runs before, or if 2 cases needed a human in all 3 compared runs now, the only ones that needed none in the 4 compared runs before.');
  assert.ok(interventions.half_width[0] > pass_rate.half_width[0]);
});

test('errors are no answers: a warning right under the headline, or a quiet line', async () => {
  const [E, id] = [(n) => 'E'.repeat(n), (i) => `case-${String(i).padStart(4, '0')}`];
  const all = await say(three(P(14)), three(E(14)));
  assert.deepEqual(all.got.results, { baseline: { errors: 0, missing: 0, all: 42, mostly: false }, candidate: { errors: 42, missing: 0, all: 42, mostly: true } });
  const part = await say(three(P(14)), three(E(6) + P(8)));
  assert.deepEqual(compareWarnings(part.got), ['18 of 42 results now are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.']);
  assert.deepEqual(caseLists(part.got)[0].rows.map(([, what]) => what), Array(6).fill(': only errors or no result now'));
  const before = await say(three(E(6) + P(8)), three(P(14)));
  assert.equal(before.head[0], 'Better, but many results are errors');
  assert.deepEqual(compareWarnings(before.got), ['18 of 42 results before are errors and count as failed, so that side may look worse than it was. Record it again before you trust this answer.']);
  // One in ten is enough for the warning. Below that, one line stands among the notes.
  const some = async (...runs) => { const { got, notes } = await say(three(P(10)), runs); return [compareWarnings(got), notes.filter((n) => / results /.test(n))]; };
  assert.deepEqual(await some(E(1) + P(9), P(10), E(2) + P(8)), [['3 of 30 results now are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.'], []]);
  assert.deepEqual(await some(E(1) + P(9), P(10), E(1) + P(9)), [[], ['2 of 30 results now are errors and count as failed.']]);
  assert.deepEqual(await some(P(10), P(10), E(1) + P(9)), [[], ['1 of 30 results now is an error and counts as failed.']]);
  assert.deepEqual(await some(P(10), P(10), P(10)), [[], []]);
  assert.match(compareWarnings((await say([P(9)], [E(1) + P(8)])).got)[0], /^1 of 9 results now is an error: .* there\. It counts as failed\. Check /);
  // A case that is missing has no result, so it is not among them: with it, 5 would be less than a tenth.
  assert.match(compareWarnings((await say(three(P(20)), [E(5) + M(10) + P(5), P(20), P(20)])).got)[0], /^5 of 50 results now are errors: /);
  assert.deepEqual(await some(E(2) + M(1) + P(7), P(10), P(10)), [[], ['2 of 29 results now are errors and count as failed.']]);
  // Both sides: the candidate first, because its cases are listed below.
  const both = await say(three(E(4) + P(6)), three(E(2) + P(8)));
  assert.deepEqual(compareWarnings(both.got).map((w) => w.split(/ (?:are|is an) error/)[0]), ['6 of 30 results now', '12 of 30 results before']);
  // A case with nothing but errors is not called broken in the headline, and the lists say what it was.
  const one = await say(five(P(1) + F(1) + P(28)), five(E(1) + P(29)));
  assert.deepEqual([one.head[0], one.got.claims.pass_rate.errored, listed(one.got)[0]],
    ['No clear change overall, but 1 case gave only errors or no result', { broken: 1, count: 1, cases: [id(0)] }, `Broken case | ${id(0)}: only errors or no result now`]);
  assert.equal((await say(five(P(2) + F(2) + P(26)), five('EF' + P(28)))).head[0], 'No clear change overall, but 2 cases broke');
  // An error that needed no human is among those that needed one less often, or never now. The lists say there, too, what it was.
  const alone = await say(five(P(30)), five(E(2) + P(28)), { needs: [[0], [0], [0, 1], [0, 1], [0]] }, NOBODY);
  assert.deepEqual(listed(alone.got).slice(-2), [`Case that no longer needs a human | ${id(0)}: only errors or no result now`, `Other case that needed a human less often | ${id(1)}: 2 of 5 runs before, 0 of 5 now (only errors or no result)`]);
  // A side without any result has no share of errors.
  assert.deepEqual(compareWarnings((await say(five('MMMM'), five('EPPP'))).got).map((w) => w.split(/ and count|:/)[0]), ['There is nothing to compare with. 20 of 20 results before are missing']);
  // An error in one run and no result in the others is no answer either. With one that has no result at all, the headline names both.
  const mixed = await say(five(P(2) + F(2) + P(26)), ['EM', ...Array(4).fill('MM')].map((two) => two + P(28)));
  assert.deepEqual([mixed.head[0], mixed.got.claims.pass_rate.errored, mixed.got.claims.pass_rate.no_result, listed(mixed.got)[0]], ['No clear change overall, but 2 cases gave only errors or no result',
    { broken: 1, count: 1, cases: [id(0)] }, { broken: 1, count: 1, cases: [id(1)] },
    `Broken cases | ${id(0)}: only errors or no result now | ${id(1)}: no result now`]);
  // One wrong answer among the errors is an answer. So is one in the baseline, and then nothing is new without one.
  assert.equal((await say(five(P(30)), ['F', 'E', 'E', 'E', 'M'].map((one) => one + P(29)))).got.claims.pass_rate.errored, undefined);
  assert.equal((await say(['E', 'M', 'M', 'M', 'M'].map((one) => one + P(29)), five(E(1) + P(29)))).got.claims.pass_rate.errored, undefined);
  assert.deepEqual((await say(['F', 'M', 'M', 'M', 'E'].map((one) => one + P(29)), five(E(1) + P(29)))).got.claims.pass_rate.errored, { broken: 0, count: 1, cases: [] });
  // It passed sometimes before, so it is in the other list. One that was always an error explains nothing.
  const fell = await say([E(1) + 'F' + P(28), ...Array(4).fill(E(1) + P(29))], five(E(2) + P(28)));
  assert.deepEqual([fell.got.claims.pass_rate.errored, listed(fell.got).filter((l) => l.startsWith('Case that'))], [{ broken: 0, count: 1, cases: [id(1)] }, [`Case that passed less often | ${id(1)}: 4 of 5 runs before, 0 of 5 now (only errors or no result)`]]);
});

test('what speaks against an answer stands in the title, in the words of the warning below it', async () => {
  const title = (got, more) => compareHeadline({ ...got, ...more });
  const [better, worse, same, few] = await Promise.all([[three(F(4) + P(26)), three(P(30))], [three(P(30)), three(F(4) + P(26))], [three(P(30)), three(P(30))], [[P(30)], [P(30)]]].map(async ([a, b]) => (await say(a, b)).got));
  const [data, errors] = [{ dataset_changed: true }, (a, b) => ({ results: { baseline: { errors: a, missing: 0, all: 100 }, candidate: { errors: b, missing: 0, all: 100 } } })];
  assert.deepEqual([title(better, data), title(worse, data), title(same, data)], [['Better, but the file with the test cases differs', 'state-warn'], ['Worse, but the file with the test cases differs', 'state-bad'], ['No clear change, but the file with the test cases differs', 'state-warn']]);
  // On either side, once for both, and from a tenth of the results on, as the warning.
  const many = 'Worse, but many results are errors';
  assert.deepEqual([[0, 10], [10, 0], [10, 10], [9, 9], [0, 0]].map(([a, b]) => title(worse, errors(a, b))[0]), [many, many, many, 'Worse', 'Worse']);
  assert.equal(title(better, { ...data, ...errors(0, 50) })[0], 'Better, but many results are errors and the file with the test cases differs');
  // Beside a title that is no answer, or that has its own "but".
  assert.deepEqual(title(few, data), ['Not enough runs, and the file with the test cases differs', 'state-warn']);
  const broken = (await say(five(P(3) + F(6) + P(31)), five(F(3) + P(6) + P(31)))).got;
  assert.deepEqual([title(broken, {}), title(broken, data)], [['Better overall, but 3 cases broke', 'state-warn'], ['Better overall, but 3 cases broke, and the file with the test cases differs', 'state-warn']]);
  assert.deepEqual(title({ reason: 'different_lock', dataset_changed: false }, {}), ['Not compared', 'state-warn']);
});

// tallylock gate and compare --claims say it to the person whose eval it is, and the page to anybody.
const forAnybody = (text) => text && text.replace('of your DeepEval metrics', 'of the DeepEval metrics').replace('of your cases', 'of the cases');
const named = (name) => (/^[A-Za-z0-9._/-]+$/.test(name) ? name : `'${name}'`);

test('metrics of DeepEval that are not the same on both sides stand in the title and below it', async () => {
  const vectors = JSON.parse(readFileSync(join(VECTORS, 'evaltool', 'metrics-changed.json'), 'utf8'));
  const { got } = await say(three(P(30)), three(P(30)));
  assert.deepEqual([got.metrics_changed, got.metrics_unknown, compareHeadline(got)[0], compareWarnings(got)], [[], false, 'No clear change', []]);
  // A case with a result passed, unless the vector says something else.
  const evidence = ({ case_ids, runs }) => ({ lock: { set: { case_ids } }, runs: runs.map((tool) => ({ cr: { tool,
    verdict: tool.verdict ?? case_ids.map((_, k) => (tool.case_metrics && tool.case_metrics[k] === null ? 'missing' : 'pass')) } })) });
  const seen = { changed: 0, unknown: 0, none: 0 };
  for (const { name, before, now, text } of vectors) {
    const [a, b] = [before, now].map(evidence);
    const differ = { ...got, ...otherMetrics(a, b, b.runs) };
    assert.deepEqual(compareWarnings(differ, [], named), text === null ? [] : [forAnybody(text)], name);
    const what = text === null ? 'none' : text.includes(' did not fit into the record ') ? 'unknown' : 'changed';
    assert.deepEqual(compareHeadline(differ), { none: ['No clear change', null], changed: ['No clear change, but the DeepEval metrics differ', 'state-warn'],
      unknown: ['No clear change, but the DeepEval metrics are not on record', 'state-warn'] }[what], name);
    seen[what] += 1;
  }
  assert.ok(seen.changed >= 17 && seen.unknown === 3 && seen.none >= 11, JSON.stringify(seen));
  // The other profiles never have them on record. Beside one of those, the profile that could have them says so.
  const [none, few, many] = [undefined, { metrics: [], case_metrics: [[]] }, { metrics: null, case_metrics: null }].map((tool) => ({ lock: { set: { case_ids: ['a'] } }, runs: [{ cr: { tool, verdict: ['pass'] } }] }));
  assert.deepEqual([[none, none], [none, few], [few, none], [none, many], [many, none]].map(([a, b]) => otherMetrics(a, b, b.runs)),
    [false, false, false, true, true].map((metrics_unknown) => ({ metrics_changed: [], metrics_unknown })));
  // The file with the test cases often holds the metrics too, so the general sentence comes first.
  const [a, b] = [vectors[1].before, vectors[1].now].map(evidence);
  const both = { ...got, dataset_changed: true, ...otherMetrics(a, b, b.runs) };
  assert.equal(compareHeadline(both)[0], 'No clear change, but the file with the test cases differs and the DeepEval metrics differ');
  assert.deepEqual(compareWarnings(both).map((text) => text.split(' not the same')[0]), ['The file with the test cases is', 'The thresholds of the DeepEval metrics are']);
});

test('without a file with the test cases, a comparison cannot show whether they changed, and says so', async () => {
  const { got } = await say(three(P(30)), three(P(30)));
  const told = (data_known) => compareNotes({ ...got, data_known }).filter((n) => /whether they changed/.test(n));
  assert.equal(got.data_known, 'none');
  assert.deepEqual([told('none'), told('one'), told('both')], [['No file with the test cases was recorded, so this cannot show whether they changed.'], ['Only one side recorded a file with its test cases, so this cannot show whether they changed.'], []]);
  // The digest can stand in the plan, as the one of a dataset file, or in the lock.
  const of = (a, b) => compareReceipts(...[a, b].map(([dataset, content], i) => { const one = structuredClone(sides[i]); one.evidence.dataset = dataset; one.evidence.lock.set.content_sha256 = content; return one; })).data_known;
  const sides = await Promise.all([side(three(P(30))), side(three(P(30)))]);
  assert.deepEqual([of(['a', null], ['a', null]), of(['a', null], ['b', null]), of(['a', null], [null, null]), of([null, null], ['b', null]), of([null, 'c'], [null, 'c']), of([null, null], [null, null])], ['both', 'both', 'one', 'one', 'both', 'none']);
});

test('which two files a comparison shows: commit and date first, the words of the maker apart, and the order only as a fact', async () => {
  const at = (seq, time, more = {}) => ({ attempts_in_file: 2, plan: { plan_id: 'ab'.repeat(32), plan_fields: { head: '3c363838'.padEnd(40, 'a'), diff_sha256: NOTHING }, model: {}, dataset: {} }, lock: null, label: { title: 'Release 2.4', submitted_by: 'x' },
    proofs: { time: { pick: seq && { seq, time, signer: 'a.example' } }, bitcoin: { seq: null } }, ...more });
  const none = at(0);
  const one = (res) => whichFiles(res, none)[0];
  const late = at(2, '2026-12-20T23:59:59Z');
  const a = one(late);
  assert.deepEqual([a.said, a.title], ['commit 3c363838, signed 20 December 2026', 'Release 2.4']);
  assert.equal(one(at(1, '2026-12-20T00:00:00Z')).said, 'commit 3c363838, no checked time for its newest run');
  assert.deepEqual([one(none).said, one(none).signed], ['commit 3c363838, no checked time', null]);
  assert.equal(one(at(0, null, { proofs: { time: {}, bitcoin: { seq: 2, items: [{ seq: 2, time: 1798000000, height: 1 }] } } })).said, 'commit 3c363838, in a Bitcoin block of 23 December 2026');
  const plan = (fields) => ({ plan: { ...at(0).plan, plan_fields: fields } });
  assert.equal(one(at(0, null, plan({ head: 'f'.repeat(40), diff_sha256: 'a'.repeat(64) }))).said, 'commit ffffffff with changes that were not committed, no checked time');
  assert.equal(one(at(0, null, plan({}))).said, 'no checked time');
  assert.equal(one(at(0, null, { label: { title: 'TallyLock plan abababab', submitted_by: 'x' } })).title, null);
  // The plan may hold any text as its commit, so only a commit is shown.
  const hostile = ['</p><img src=x onerror=alert(1)>', '\u202e3c363838', '3c363838', `${'a'.repeat(40)} `, 'A'.repeat(40), 'a'.repeat(41), ['a'.repeat(40)], 7, null];
  for (const head of hostile) assert.equal(one(at(0, null, plan({ head, diff_sha256: 'a'.repeat(64) }))).said, 'no checked time', String(head));
  assert.equal(one(at(0, null, plan({ head: 'b'.repeat(64) }))).said, 'commit bbbbbbbb, no checked time');
  // The baseline may well be recorded again, later than the new version. So this is no guess that they were swapped.
  const swapped = (...both) => signedBefore(...whichFiles(...both));
  const early = at(2, '2026-12-20T23:59:58.5Z');
  assert.deepEqual([swapped(late, early), swapped(early, late), swapped(late, late), swapped(late, none), swapped(none, early)], ['The file shown as now was signed earlier than the one shown as before.', null, null, null, null]);
  // Never within the same second, because the two lines would show the same time.
  assert.equal(swapped(early, at(2, '2026-12-20T23:59:58.2Z')), null);
  // On one day, the time of day shows which one came first.
  assert.deepEqual(whichFiles(late, early).map((file) => file.said), ['commit 3c363838, signed 20 December 2026 at 23:59:59 UTC', 'commit 3c363838, signed 20 December 2026 at 23:59:58 UTC']);
  assert.deepEqual(whichFiles(late, at(2, '2026-12-21T00:00:01Z')).map((file) => file.said), ['commit 3c363838, signed 20 December 2026', 'commit 3c363838, signed 21 December 2026']);
});

test('the quotes of the maker: free text, and not where the numbers come from', () => {
  const number = { name: 'Score' };
  assert.equal(aboutQuotes(1, number), 'This quote is free text: anyone can change it, and no check would show it. The numbers above do not come from it.');
  assert.equal(aboutQuotes(2, number), 'Both quotes are free text: anyone can change them, and no check would show it. The numbers above do not come from them.');
  // No numbers stand above.
  for (const none of [null, { name: null }]) assert.equal(aboutQuotes(1, none), 'This quote is free text: anyone can change it, and no check would show it.');
});

test('cases with only errors before did not fail there, and another dataset file is said first', async () => {
  const id = (i) => `case-${String(i).padStart(4, '0')}`;
  // The first two were an error in every run, the third in all but one, the fourth has no result, and the fifth is still an error.
  const { got } = await say([`EEEME${P(25)}`, ...Array(4).fill(`EEFME${P(25)}`)], five(`PPPPE${P(25)}`), NOBODY, NOBODY);
  assert.deepEqual(listed(got).slice(1), [`Fixed case | ${id(2)}`, `Case without a result before | ${id(3)}`, `Cases without an answer before | ${id(0)} | ${id(1)}`, `Case that needs no human now, and had no result before | ${id(3)}`]);
  assert.equal(notesOf(got)[2], 'They had an error or no result in all 5 runs before and passed all 5 runs now.');
  // For the third claim only when they also needed a human then.
  const people = await say(five(E2 + P(28)), five(P(30)), { needs: [0] }, NOBODY);
  assert.deepEqual(listed(people.got).slice(-1), [`Case that needs no human now, and had no answer before | ${id(0)}`]);
  assert.deepEqual(compareWarnings(people.got), []);
  const other = 'The file with the test cases is not the same on both sides. The lock fixes which cases count, not what stands in that file, so an easier question or check there can look like a better version. Look at that change first.';
  assert.deepEqual(compareWarnings({ ...people.got, dataset_changed: true }), [other]);
  // When the receipts name the file, the warning does.
  const named = (...names) => compareWarnings({ ...people.got, dataset_changed: true }, names)[0].split('. The lock')[0];
  assert.deepEqual([named('“a.jsonl”', '“a.jsonl”'), named('“a.jsonl”', '“b.jsonl”'), named('“a.jsonl”', null), named(null, '“b.jsonl”'), named(null, null)],
    ['The file with the test cases, “a.jsonl”, is not the same on both sides', 'The file with the test cases is not the same on both sides: “a.jsonl” before, “b.jsonl” now', ...Array(3).fill('The file with the test cases is not the same on both sides')]);
  const plan = (setup) => ({ plan: { plan_fields: { setup } } });
  assert.deepEqual([plan({ dataset: { name: 'a.jsonl', sha256: 'a'.repeat(64) } }), plan({ dataset: { sha256: 'a'.repeat(64) } }), plan({ dataset: { name: ['a.jsonl'] } }), plan(undefined), { plan: null }].map(caseFile), ['a.jsonl', null, null, null, null]);
  assert.deepEqual(compareWarnings({ ...got, dataset_changed: true }).map((w) => w.split(' are errors ')[0]), ['16 of 145 results before', other]);
});

test('which cases passed more often, last and for every answer', async () => {
  const [bad, good] = [F(20) + P(20), 'F'.repeat(2) + P(38)];
  const { got, head } = await say([bad, bad, bad, 'P' + bad.slice(1), bad], [good, good, 'P' + good.slice(1), 'P' + good.slice(1), good]);
  assert.equal(head[0], 'Better');
  const rose = changes(got).at(-1);
  assert.deepEqual([rose.title, rose.note, rose.rows, rose.more], ['Other case that passed more often', 'One case alone can also move by chance.', [['case-0000', ': 1 of 5 runs before, 2 of 5 now']], 0]);
  // Ten names, the largest rise first.
  const steps = await say(five(F(15) + P(25)), [0, 1, 2, 3, 4].map((run) => [...Array(15).keys()].map((i) => (run < 1 + (i % 4) ? 'P' : 'F')).join('') + P(25)));
  const list = caseLists(steps.got).find((l) => / more often$/.test(l.title));
  assert.deepEqual([steps.head[0], list.title, list.rows.length, list.more, list.rows.slice(0, 4).map(([name, what]) => name + what)], ['Better', 'Cases that passed more often', 10, 5,
    ['case-0003: 0 of 5 runs before, 4 of 5 now', 'case-0007: 0 of 5 runs before, 4 of 5 now', 'case-0011: 0 of 5 runs before, 4 of 5 now', 'case-0002: 0 of 5 runs before, 3 of 5 now']]);
  const same = await say(five(F(1) + P(29)), ['P' + P(29), F(1) + P(29), F(1) + P(29), F(1) + P(29), F(1) + P(29)]);
  assert.deepEqual([same.head[0], listed(same.got).at(-1)], ['No clear change', 'Case that passed more often | case-0000: 0 of 5 runs before, 1 of 5 now']);
});

test('r3.6: new cases of the candidate are named, also when there are too few runs', async () => {
  const { got } = await say(three(P(30)), three(P(30)));
  const second = (more) => compareNotes({ ...got, ...more })[1];
  const two = '2 cases are new and passed 5 of 6 times now. The baseline does not have them, so they were not compared, and the numbers here are those of the other 30 cases.';
  assert.equal(second({ added_cases: 1, added_passed: 0 }), '1 case is new and passed 0 of 3 times now. The baseline does not have it, so it was not compared, and the numbers here are those of the other 30 cases.');
  assert.equal(second({ added_cases: 2, added_passed: 5 }), two);
  assert.equal(second({ added_cases: 2, added_passed: 5, data_changed: true }), `${two} The test data changed with it. This page cannot see whether the old cases are still the same there.`);
  assert.match(second({ added_cases: 1, added_passed: 1, runs: { baseline: 1, candidate: 1 } }), /passed 1 of 1 time now\. The baseline/);
  assert.ok(!compareNotes(got).some((text) => / new and passed /.test(text)));
});

test('r3.6: the numbers about new cases are those of the gate', async () => {
  let read = 0;
  for (const name of readdirSync(join(VECTORS, 'gate-noise'))) {
    const at = (file) => join(VECTORS, 'gate-noise', name, file);
    const said = existsSync(at('expected.json')) && JSON.parse(readFileSync(at('expected.json'), 'utf8')).reasons.find((r) => r.code === 'cases_added');
    if (!said) continue;
    const [base, cand] = await Promise.all(['baseline', 'candidate'].map((side) => verifyReceiptBytes(new Uint8Array(readFileSync(at(`${side}.tallylock.json`))))));
    assert.equal(compareNotes(compareReceipts(base, cand))[1], said.detail.replace(" in the candidate's lock and", ' and').replace(/ times?\. /, (end) => end.replace('.', ' now.')).replace('This check', 'This page'), name);
    read += 1;
  }
  assert.ok(read >= 4, `${read} notes`);
});

test('cost and interventions read in their own direction', async () => {
  const dear = await say(three(P(20)), three(P(20)), { cost: ['0.1', '0.1', '0.1'] }, { cost: ['0.2', '0.2', '0.2'] });
  assert.deepEqual(dear.head, ['Worse', 'state-bad']);
  assert.deepEqual(dear.rows[1], { name: 'Cost per finished task', word: 'Worse.', cls: 'state-bad',
    lines: ['It rose from 0.100000 to 0.200000 USD.', 'Every run on each side gave the same value, so noise does not explain the rise.'] });
  const uneven = await say(three(P(20)), three(P(20)), { cost: ['0.1', '0.11', '0.12'] }, { cost: ['0.2', '0.21', '0.22'] });
  assert.deepEqual(uneven.rows[1].lines, ['It rose from 0.110000 to 0.210000 USD.', 'That is more than noise: with nothing changed, a rise this large shows up less than about 5 times in 1,000.']);
  const loud = await say(three(P(100)), three(P(100)), { human: 0.1 }, { human: 16 });
  assert.deepEqual([loud.head, loud.rows[1].name, loud.rows[1].lines[0]], [['Worse', 'state-bad'], 'Human intervention rate', 'It rose from 1.0% to 16.0%, by 15.0 points.']);
  const calm = await say(three(P(100)), three(P(100)), { human: 16 }, { human: 0.1 });
  // Cases that now always need a human, while others stopped needing one.
  const people = (runs) => say(three(P(40)), three(P(40)), { needs: runs[0] }, { needs: runs[1] });
  assert.deepEqual((await people([[4, 5, 6], [0, 1, 2]])).head, ['No clear change overall, but 3 cases now always need a human', 'state-warn']);
  assert.deepEqual([calm.head, calm.rows[1].word, calm.rows[1].lines[0]], [['Better', null], 'Better.', 'It fell from 16.0% to 1.0%, by 15.0 points.']);
});

test('copied runs are named, the first 20 one by one', async () => {
  const [a, b] = [Array(30).fill('PPPP'), Array(30).fill('PPPP')];
  const { got, notes } = await say(a, b, { exportText: (i) => `same-${i}`, N: 40 }, { exportText: (i) => `same-${i}`, N: 40 });
  assert.equal(got.copies.length, 30);
  assert.equal(notes.filter((x) => /^Run \d+ of the candidate holds /.test(x)).length, 20);
  assert.ok(notes.includes('And 10 more runs like these.'));
});

test('a copied run is named', async () => {
  const { notes } = await say(['PPPP'], ['PPPP'], { exportText: () => 'same' }, { exportText: () => 'same' });
  assert.ok(notes.includes('Run 1 of the candidate holds the same results file as run 1 of the baseline, byte for byte. tallylock gate blocks that, because a copied file is no new run.'));
});
