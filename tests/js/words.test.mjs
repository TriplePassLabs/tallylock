// The verdict lines: only a file that earns it reads as good, and the comparison says what it means.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { compareReceipts } from '../../web/verify/noise.js';
import { differs } from '../../web/verify/reimport.js';
import { headline, belowHeadline, opening, compareHeadline, compareWarnings, claimRows, compareNotes, caseLists } from '../../web/verify/words.js';
import { makeImportReceipt, baseLock } from './helpers/make_import.mjs';
import { toBytes } from './helpers/make_receipt.mjs';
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
    // The good colour is for one kind of file: it has every run that its plan allows, and a checked time on the newest one.
    const all = runs === allowed && [signed, block].some((x) => x?.seq === runs);
    assert.deepEqual(headline(res), [lines.first, all ? 'state-ok' : null]);
    const under = [[[lines.time, lines.block].filter(Boolean).join(' '), null], ...(lines.left_out ? [[lines.left_out, 'state-warn']] : [])];
    assert.deepEqual(belowHeadline(res), under);
    // Beside bad news, only what may be missing.
    assert.deepEqual(belowHeadline({ ...res, claim: 'mismatch' }), under.slice(1));
  }
  assert.ok(VERDICTS.examples.length >= 28);
});

test('every intact shared receipt gets the lines that tallylock verify prints, offline and online', async () => {
  const seen = new Set();
  let fresh = 0;
  const all = [...Object.entries(VERDICTS.receipts), ...Object.entries(VERDICTS.receipts_online).map((x) => [...x, true])];
  for (const [at, { says, claim: _, first: one, left_out: left, ...date }, online] of all) {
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
    assert.equal([first, ...belowHeadline(res).map(([text]) => text)].join(' '), [one, ...Object.values(date), waits && VERDICTS.bitcoin_not_finished, left].filter(Boolean).join(' '), at);
    const checked = res.proofs.time.state === 'checked' || res.proofs.bitcoin.state === 'anchored';
    assert.equal(cls, checked && res.attempts_in_file === res.max_attempts ? 'state-ok' : null, at);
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
  const good = 'All 2 runs that this plan allows are here, and they have not changed since 8 November 2026.';
  // Each step adds one more fault to the same result, and that fault takes over.
  for (const [fault, want, cls] of [
    [() => {}, good, 'state-ok'],
    [() => { res.claim = 'no_claim'; }, good, 'state-ok'],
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

test('a Bitcoin proof that is not finished yet is said right after the words about the date, and never beside bad news', () => {
  const pending = (state, more = {}) => ({ ...FINE, ...more, proofs: { ...FINE.proofs, ...more.proofs, bitcoin: { state, seq: null, checked_against: 'online', items: [{ seq: 1, state: 'pending' }, { seq: 2, state }], ...more.bitcoin } } });
  const [date, left] = belowHeadline(FINE);
  for (const state of ['pending', 'insufficient_confirmations']) assert.deepEqual(belowHeadline(pending(state)), [date, [VERDICTS.bitcoin_not_finished, null], left]);
  for (const res of [pending('unknown_block'), pending('pending', { bitcoin: { checked_against: null } })]) assert.deepEqual(belowHeadline(res), [date, left]);
  assert.deepEqual(belowHeadline(pending('pending', { claim: 'mismatch' })), [left]);
});

let made = 0;
const NUMBERS = { P: 'pass', F: 'fail', M: 'missing', E: 'error' };
async function side(runs, edit = {}) {
  made += 1;
  const lock = baseLock(runs[0].length, (l) => {
    if (!edit.cost) l.cost = null;
    if (!edit.human && !edit.needs) l.interventions = null;
    l.tolerance = { pass_rate: edit.tol ?? '0', cost_per_finished_task: edit.costTol ?? '0', intervention_rate: '0' };
  });
  const nonce = made.toString(16).padStart(32, '0');
  // A case without a result has no cost and no count.
  const each = (text, fn) => [...text].map((c, k) => (c === 'M' ? null : fn(k)));
  const attempts = runs.map((text, i) => ({
    verdict: [...text].map((c) => NUMBERS[c]), exportText: edit.exportText?.(i) ?? `${made}-${i}`,
    ...(edit.cost ? { cost: each(text, () => edit.cost[i]) } : {}), ...(edit.human ? { interventions: each(text, (k) => (k < edit.human ? 1 : 0)) } : {}),
    ...(edit.needs ? { interventions: each(text, (k) => Number((edit.needs[i]?.includes ? edit.needs[i] : edit.needs).includes(k))) } : {}),
  }));
  return verifyReceiptBytes(toBytes(await makeImportReceipt({ lock, N: edit.N ?? 20, attempts, editPlan: (p) => { p.nonce = nonce; } })));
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
  assert.deepEqual(worse.rows[0].lines, ['It fell from 1.000 to 0.867.', 'If nothing had changed, that would happen by chance in at most 0.01% of comparisons.',
    '4 of 30 cases passed every baseline run and no candidate run. If nothing had changed, that would happen by chance in at most 0.01% of comparisons.']);
  const better = await say(three(F(4) + P(26)), three(P(30)));
  assert.deepEqual(better.head, ['Better', 'state-ok']);
  assert.deepEqual(better.rows[0].lines, ['It rose from 0.867 to 1.000.']);
  const same = await say(three(P(20) + F(10)), three(P(20) + F(10)));
  assert.deepEqual(same.head, ['No clear change', null]);
  assert.deepEqual(same.rows[0].lines, ['It stayed at 0.667.']);
  const unclear = await say(three(P(40)), [P(40), P(40), F(2) + P(38)]);
  assert.deepEqual(unclear.head, ['No clear change', 'state-warn']);
  assert.equal(unclear.rows[0].lines[1], 'This check cannot tell that change from noise.');
  const few = await say([P(30)], [F(20) + P(10)]);
  assert.deepEqual(few.head, ['Not enough runs', 'state-warn']);
  assert.deepEqual(few.rows[0], { name: 'Pass rate', word: 'Not enough runs.', cls: 'state-warn', lines: ['It fell from 1.000 to 0.333.'] });
  assert.match(few.notes.at(-1), /^Each side needs at least 3 completed runs, and 5 is better\./);
  assert.ok(!few.notes.join(' ').includes('Worse'));
  const small = await say(three(P(8)), three(P(8)));
  assert.deepEqual(small.head, ['Not enough runs', 'state-warn']);
  assert.deepEqual(small.rows[0].lines.slice(1), ['If 1 of 8 cases broke outright, this check might not notice it. That is too coarse to call it fine.', 'Record at least 5 runs a side to notice that.']);
  // Five cases that passed once on each side do not count for test B now, but each of them can the next time.
  const flaky = [P(10), P(5) + F(5), P(5) + F(5)];
  assert.match((await say(flaky, flaky)).rows[0].lines.at(-1), /^Record at least 6 runs a side/);
});

test('better overall with broken cases says both, and a drop inside the tolerance is still called real', async () => {
  const swapped = await say(three(P(3) + F(5) + P(32)), three(F(3) + P(37)));
  assert.deepEqual(swapped.head, ['Better overall, but 3 cases broke', 'state-warn']);
  assert.ok(swapped.rows[0].lines.includes('Look at the list below: 3 cases passed every baseline run and no candidate run. That is more than chance explains, though other cases improved.'));
  assert.deepEqual([swapped.rows[0].word, swapped.rows[0].cls], ['Better.', 'state-warn']);
  // The same cases, and as many others repaired: the average stayed, and that is no reason to say nothing.
  const hidden = await say(three(P(3) + F(3) + P(34)), three(F(3) + P(37)));
  assert.deepEqual([hidden.head, hidden.rows[0].word, hidden.rows[0].cls], [['No clear change overall, but 3 cases broke', 'state-warn'], 'No clear change.', 'state-warn']);
  // One case can be chance (test B), so the headline leaves it to the list.
  assert.deepEqual((await say(three(P(1) + F(5) + P(34)), three(F(1) + P(39)))).head, ['Better', 'state-ok']);
  const real = await say(three(P(40)), three(F(4) + P(36)), { tol: '0.1' }, { tol: '0.1' });
  assert.deepEqual([real.head, real.rows[0].word, real.rows[0].lines.at(-1)], [['A real drop, inside your tolerance', 'state-warn'], 'A real drop, inside your tolerance.',
    'This is a real drop, more than chance explains. It is inside the tolerance of 0.1 set in the lock.']);
  const dear = await say(three(P(20)), three(P(20)), { cost: ['0.1', '0.1', '0.1'], costTol: '0.25' }, { cost: ['0.12', '0.12', '0.12'], costTol: '0.25' });
  assert.deepEqual([dear.head, dear.rows[1].lines], [['A real rise, inside your tolerance', 'state-warn'],
    ['It went from 0.100000 USD to 0.120000 USD.', 'This is a real rise, more than chance explains. It is inside the tolerance of 25% set in the lock.']]);
});

test('two values that differ never look the same, and other cases improved only when the rate did not fall', async () => {
  const { got } = await say(three(P(30)), three(F(4) + P(26)), { cost: ['0.1', '0.1', '0.1'] }, { cost: ['0.1', '0.1', '0.1'] });
  const line = (claim, more) => claimRows({ ...got, claims: { ...got.claims, [claim]: { ...got.claims[claim], ...more } } }).find((row) => row.name[0].toLowerCase() === claim[0]).lines;
  assert.equal(line('pass_rate', { baseline: [9000n, 10000n], candidate: [8999n, 10000n], drop: [1n, 10000n] })[0], 'It fell from 0.9000 to 0.8999.');
  assert.equal(line('pass_rate', { baseline: [1n, 2n], candidate: [49999999999n, 100000000000n], drop: [1n, 100000000000n] })[0], 'It fell from 0.500000000 to 0.500000000.');
  assert.equal(line('cost', { baseline: [1n, 10n], candidate: [10000004n, 100000000n] })[0], 'It went from 0.10000000 USD to 0.10000004 USD.');
  // What stands after "at least" is never too much, also when it looks like the first value or is the same.
  const least = (candidate) => line('cost', { baseline: [1n, 10n], candidate, bounds: [false, true] })[0];
  assert.deepEqual([least([10000196n, 100000000n]), least([10000004n, 100000000n]), least([1n, 10n])],
    ['It went from 0.100000 USD to at least 0.100001 USD.', 'It went from 0.10000000 USD to at least 0.10000004 USD.', 'It went from 0.100000 USD to at least 0.100000 USD.']);
  const broken = (drop, notes) => line('pass_rate', { state: 'not_worse', drop, notes, tolerance: [125n, 1000n] }).slice(1);
  const seen = 'Look at the list below: 4 cases passed every baseline run and no candidate run. That is more than chance explains';
  assert.deepEqual([broken([0n, 1n], ['cases_broken']), broken([1n, 100n], ['cases_broken']), broken([1n, 100n], ['cases_broken', 'drop_within_tolerance'])], [[`${seen}, though other cases improved.`],
    [`${seen}.`, 'The drop is inside the tolerance of 0.125 set in the lock.'], [`${seen}.`, 'This is a real drop, more than chance explains. It is inside the tolerance of 0.125 set in the lock.']]);
});

test('N-8b: runs that disagree are named as that', async () => {
  const odd = await say(three(P(100)), [P(100), P(100), F(30) + P(70)]);
  assert.deepEqual([odd.head, odd.rows[0].word, odd.rows[0].lines], [['The runs disagree with each other', 'state-warn'], 'The runs disagree with each other.', ['It fell from 1.000 to 0.900.',
    'The drop is more than case noise explains, but the runs disagree with each other. Something such as an outage may have hit some of them. Run it again.']]);
});

test('N-8c: a baseline run that hides a drop is named, in the words of the gate', async () => {
  const low = await say([P(100), F(60) + P(40), P(100), P(100), P(100)], Array(5).fill(F(5) + P(95)));
  assert.deepEqual([low.head, low.rows[0].word, low.rows[0].cls, low.rows[0].lines], [['The baseline runs disagree with each other', 'state-warn'], 'The baseline runs disagree with each other.', 'state-warn', [
    'It rose from 0.880 to 0.950.', 'Run 2 of the baseline is far below its other runs. Without it, this comparison would say that the pass rate got worse. Check that run, or record the baseline again.']]);
  assert.equal(low.got.claims.pass_rate.better, false);
  // The words of the shared vectors, which the gate wrote.
  let read = 0;
  for (const name of readdirSync(join(VECTORS, 'gate-noise'))) {
    if (!/baseline-runs?-far-/.test(name)) continue;
    const file = (side) => verifyReceiptBytes(new Uint8Array(readFileSync(join(VECTORS, 'gate-noise', name, `${side}.tallylock.json`))));
    const want = JSON.parse(readFileSync(join(VECTORS, 'gate-noise', name, 'expected.json'), 'utf8')).reasons.filter((r) => r.code === 'runs_disagree');
    const rows = claimRows(compareReceipts(await file('baseline'), await file('candidate')));
    assert.deepEqual(want.map((r) => r.detail), rows.filter((r) => /^The baseline runs/.test(r.word)).map((r) => r.lines[1]), name);
    read += want.length;
  }
  assert.ok(read >= 4, `${read} sentences`);
  const many = claimRows({ reason: null, cases: 9, runs: { baseline: 30, candidate: 30 }, claims: { cost: null, interventions: null, pass_rate: {
    ...low.got.claims.pass_rate, disagree: { side: 'baseline', runs: [...Array(12).keys()].map((i) => i + 1) } } } });
  assert.match(many[0].lines[1], /^Runs 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 and 2 more of the baseline are far below its other runs\. Without them, .* Check those runs, or/);
});

test('plain scores and one missing lock say what to do', async () => {
  const words = (side) => compareNotes({ reason: 'no_lock', side });
  assert.deepEqual(words(null), ['This page does not compare plain scores, which is all that receipts without a locked case list hold; '
    + 'tallylock gate CANDIDATE --baseline BASELINE --score-direction higher --no-require-timestamp --human does (use lower when less is better).']);
  assert.deepEqual(words('candidate'), ['The candidate has no locked case list and the other receipt has one, so they do not measure the same thing. To compare, record the new version again with the lock of the baseline: run it with --lock and --import.']);
  assert.deepEqual(words('baseline'), ['The baseline has no locked case list and the other receipt has one, so they do not measure the same thing. '
    + 'To compare, record the old version again with the new eval: keep the new test cases and the new lock, put back only what you are testing (the old prompt, model or code), and run it.']);
});

test('which cases got worse: the broken, the falling and the fixed ones, and a sentence when none broke', async () => {
  const lists = async (a, b) => caseLists((await say(a, b)).got).map(({ title, note, rows, more }) => [title, note, ...rows.map((r) => r.join('')), more].filter(Boolean).join(' | '));
  const none = (some, it = 'each of them') => `No case broke. ${some} passed every baseline run, and ${it} passed at least one candidate run.`;
  const [all, id] = [three(P(30)), (i) => `case-${String(i).padStart(4, '0')}`];
  assert.deepEqual(await lists(all, [F(1) + P(29), P(30), P(30)]), [none('All 30 cases'),
    'Case that passed less often | One case alone can also move by chance. | case-0000: 3 of 3 runs before, 2 of 3 now']);
  // The largest fall comes first, then the order of the lock. Ten are shown.
  const fell = `Cases that passed less often | The largest moves come first, and one case alone can also move by chance. | case-0012: 3 of 3 runs before, 1 of 3 now | ${Array.from({ length: 9 }, (_, i) => `${id(i)}: 3 of 3 runs before, 2 of 3 now`).join(' | ')} | 3`;
  assert.deepEqual(await lists(all, [F(4) + P(8) + F(1) + P(17), P(4) + F(4) + P(4) + F(1) + P(17), P(8) + F(4) + P(18)]), [none('All 30 cases'), fell]);
  // The same falls, nearly all in one run: the runs disagree, so nothing is said about the cases that held.
  assert.deepEqual(await lists(all, [F(13) + P(17), P(12) + F(1) + P(17), P(30)]), [fell]);
  const [broke, fixed] = ['Cases that passed every baseline run and no candidate run', 'Cases that passed no baseline run and every candidate run'];
  assert.deepEqual(await lists(three(P(28) + F(2)), [F(6) + P(24), F(5) + P(25), F(5) + P(25)]), [`${broke} | ${[0, 1, 2, 3, 4].map(id).join(' | ')}`,
    'Other case that passed less often | One case alone can also move by chance. | case-0005: 3 of 3 runs before, 2 of 3 now', `${fixed} | case-0028 | case-0029`]);
  assert.deepEqual(await lists(all, three(F(1) + P(29))), [`Possibly broken. ${broke} | case-0000`]);
  // Too few cases for an answer: they are named all the same, as in the gate's comment.
  assert.deepEqual(await lists(['PF', 'PP', 'PF'], ['PF', 'PF', 'FF']), [none('1 of 2 cases', 'it'),
    'Cases that passed less often | The largest moves come first, and one case alone can also move by chance. | case-0000: 3 of 3 runs before, 2 of 3 now | case-0001: 1 of 3 runs before, 0 of 3 now']);
  // Every one of them passed every candidate run: the sentence says so.
  assert.deepEqual(await lists(three('P'), three('P')), ['No case broke. 1 of 1 case passed every baseline run, and it passed every candidate run too.']);
  assert.deepEqual(await lists(all, all), ['No case broke. All 30 cases passed every run on both sides.']);
  const some = three(P(28) + F(2));
  assert.deepEqual(await lists(some, some), ['No case broke. 28 of 30 cases passed every baseline run, and each of them passed every candidate run too.']);
  // A failed attempt on either side gave no results, so nobody passed every run beside it.
  const { got } = await say(all, all);
  assert.deepEqual(got.failed, { baseline: 0, candidate: 0 });
  const beside = (baseline, candidate) => caseLists({ ...got, failed: { baseline, candidate } })[0].note;
  const completed = none('All 30 cases').replace('every baseline', 'every completed baseline');
  assert.deepEqual([beside(0, 1), beside(1, 0), beside(2, 1)], [none('All 30 cases'), completed, completed]);
  // 55 cases fell from 4 runs of 5 to 1. The list ends after 50, so nobody can see there whether one of the other 5 is among them.
  const five = (hit, miss) => Array.from({ length: 5 }, (_, run) => `${P(5)}${Array.from({ length: 55 }, (_, i) => (i % 5 === run ? hit : miss)).join('')}`);
  assert.equal((await lists(five('F', 'P'), five('P', 'F')))[0], none('5 of 60 cases'));
  // Nothing to say: no case could have broken, too few runs, and nothing compared.
  assert.deepEqual([await lists(['PF', 'FP', 'FF'], ['PF', 'FP', 'FF']), await lists([P(30)], [P(30)]), caseLists({ claims: null })], [[], [], []]);
});

const five = (text) => Array(5).fill(text);
const M = (n) => 'M'.repeat(n);
const NOT_RUN = (n) => `${n === 1 ? '1 case has' : `${n} cases have`} no result in any candidate run. ${n === 1 ? 'Was it' : 'Were they'} taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.`;
const NOBODY = { needs: [] };
const E2 = 'EE';
const listed = (got) => caseLists(got).map(({ title, note, rows, more }) => [title ?? note, ...rows.map((r) => r.join('')), more].filter(Boolean).join(' | '));

test('a case that no candidate run has a result for: the list says so, and the reason asks once whether it was taken out', async () => {
  const id = (i) => `case-${String(i).padStart(4, '0')}`;
  const mark = ': no result in any candidate run';
  const gone = await say(five(P(30)), five(M(1) + P(29)), NOBODY, NOBODY);
  assert.deepEqual([gone.head, gone.rows[0].lines], [['Worse', 'state-bad'], ['It fell from 1.000 to 0.967.', 'If nothing had changed, that would happen by chance in at most 0.4% of comparisons.',
    '1 of 30 cases passed every baseline run and no candidate run. If nothing had changed, that would happen by chance in at most 0.4% of comparisons.', NOT_RUN(1)]]);
  // Behind the first claim only, though both say worse.
  assert.deepEqual([gone.rows[1].word, gone.rows[1].lines.includes(NOT_RUN(1))], ['Worse.', false]);
  assert.deepEqual(listed(gone.got), [`Cases that passed every baseline run and no candidate run | ${id(0)}${mark}`, `Cases that needed a human in no baseline run and in every candidate run | ${id(0)}${mark}`]);
  // A case without a result in only some of the runs is a case like any other. One that passed only sometimes before stands in the other list.
  const some = await say(['PPP' + P(27), 'PPF' + P(27), 'PPP' + P(27), 'PPF' + P(27), 'PPP' + P(27)], ['MFM' + P(27), ...Array(4).fill('MMM' + P(27))]);
  assert.deepEqual(listed(some.got), [`Cases that passed every baseline run and no candidate run | ${id(0)}${mark} | ${id(1)}`, `Other case that passed less often | ${id(2)}: 3 of 5 runs before, no result now`]);
  assert.deepEqual(some.rows[0].lines.slice(-2), ['3 of 30 cases passed less often than before. 2 of them passed every baseline run and no candidate run. If nothing had changed, that would happen by chance in at most 0.01% of comparisons.', NOT_RUN(2)]);
  // With so few runs a broken case can be chance, and the list says so. That it was not run stays true.
  const few = await say(three(P(30)), three(M(1) + P(29)));
  assert.deepEqual([few.rows[0].word, few.rows[0].lines.at(-1), listed(few.got)], ['No clear change.', NOT_RUN(1), [`Possibly broken. Cases that passed every baseline run and no candidate run | ${id(0)}${mark}`]]);
  // It never passed, so the pass rate says nothing about it. The next claim does.
  const never = await say(five(F(3) + P(27)), five(M(3) + P(27)), NOBODY, NOBODY);
  assert.deepEqual([never.rows.map((r) => r.word), never.rows.map((r) => r.lines.includes(NOT_RUN(3)))], [['No clear change.', 'Worse.'], [false, true]]);
  // A case that had no result before either was not taken out, and it explains nothing about the one that broke.
  const both = await say(five(M(1) + P(29)), five(M(1) + F(1) + P(28)), NOBODY, NOBODY);
  assert.deepEqual([both.head[0], both.rows.map((r) => r.lines.filter((line) => line.includes('no result'))), both.got.claims.pass_rate.no_result, both.got.claims.interventions.no_result],
    ['Worse', [[], []], undefined, undefined]);
  assert.deepEqual(listed(both.got), [`Cases that passed every baseline run and no candidate run | ${id(1)}`]);
  // One result in one baseline run is enough.
  assert.deepEqual((await say(['F' + P(29), ...Array(4).fill('M' + P(29))], five(M(1) + F(1) + P(28)))).got.claims.pass_rate.no_result, { count: 1, broken: 0, cases: [] });
});

test('the headline does not call a case broken that was not run', async () => {
  const head = async (a, b, ...edits) => (await say(five(a), five(b), ...edits)).head;
  const one = await say(five(P(1) + F(1) + P(28)), five(M(1) + P(29)));
  assert.deepEqual([one.head, one.rows[0].lines], [['No clear change overall, but 1 case has no result', 'state-warn'], ['It stayed at 0.967.',
    'Look at the list below: 1 case passed every baseline run and no candidate run. That is more than chance explains, though other cases improved.', NOT_RUN(1)]]);
  assert.deepEqual(await head(P(2) + F(2) + P(26), M(2) + P(28)), ['No clear change overall, but 2 cases have no result', 'state-warn']);
  assert.deepEqual(await head(P(2) + F(5) + P(33), M(2) + P(38)), ['Better overall, but 2 cases have no result', 'state-warn']);
  // One of the two did run, and failed.
  assert.deepEqual(await head(P(2) + F(2) + P(26), 'MF' + P(28)), ['No clear change overall, but 2 cases broke', 'state-warn']);
  // Two have no result, but one of them never passed, so it did not break either.
  assert.deepEqual(await head(P(2) + F(3) + P(25), 'MFM' + P(27)), ['No clear change overall, but 2 cases broke', 'state-warn']);
  // Cases that never passed: only the human interventions show that they are gone.
  const people = [{ needs: [5, 6, 7] }, { needs: [] }];
  assert.deepEqual(await head(F(3) + P(37), M(3) + P(37), ...people), ['No clear change overall, but 3 cases have no result', 'state-warn']);
  assert.deepEqual(await head(F(3) + P(37), `MMF${P(37)}`, people[0], { needs: [2] }), ['No clear change overall, but 3 cases now always need a human', 'state-warn']);
});

test('a case that the baseline never ran did not fail there', async () => {
  const id = (i) => `case-${String(i).padStart(4, '0')}`;
  const [failed, absent] = ['Cases that passed no baseline run and every candidate run', 'Cases that had no result in any baseline run and passed every candidate run'];
  const both = await say(['MFMF' + P(26), ...Array(4).fill('MFFF' + P(26))], five(P(30)), NOBODY, NOBODY);
  assert.deepEqual(both.head, ['Better', 'state-ok']);
  // The third case has a result in some baseline runs, and it failed there.
  assert.deepEqual(listed(both.got).slice(1), [`${failed} | ${[1, 2, 3].map(id).join(' | ')}`, `${absent} | ${id(0)}`, `Cases that had no result in any baseline run and needed a human in no candidate run | ${id(0)}`,
    `Other case that needed a human less often | ${id(2)}: 1 of 5 runs before, 0 of 5 now`]);
  // One kind alone gets one list.
  assert.deepEqual([listed((await say(five('MM' + P(28)), five(P(30)))).got).slice(1), listed((await say(five('FF' + P(28)), five(P(30)))).got).slice(1)],
    [[`${absent} | ${id(0)} | ${id(1)}`], [`${failed} | ${id(0)} | ${id(1)}`]]);
  // Names stop after 50. Each list counts its own, also when none of its names is left.
  const many = async (text) => caseLists((await say(three(text), three(P(70)))).got).filter((l) => l.title).map(({ title, rows, more }) => [title, rows.length, more]);
  assert.deepEqual(await many(F(20) + M(40) + P(10)), [[failed, 20, 0], [absent, 30, 10]]);
  assert.deepEqual(await many(F(55) + M(5) + P(10)), [[failed, 50, 5], [absent, 0, 5]]);
});

test('N-17: what the comparison could have seen', async () => {
  const { notes } = await say(three(P(30)), three(P(28) + F(2)));
  assert.deepEqual(notes, [
    'Compared 3 runs of the candidate with 3 runs of the baseline, on 30 cases in the locked set.',
    'This check would usually notice if 2 of 30 cases that always passed broke.',
    'A drop of the pass rate under 0.089 can look like noise when it is spread over many cases. With 12 runs a side the limit would be about 0.031.',
    'With 5 runs on each side it would notice smaller losses.',
    'When nothing changed, the runs are independent and both sides have equally many, at most 5% of comparisons say "worse". Runs that go bad together, as in an outage, can raise that.',
  ]);
});

test('N-17: which drop can hide, beside the one of this comparison', async () => {
  const { got } = await say(five(P(30)), five(P(30)), NOBODY, NOBODY);
  const { pass_rate, interventions } = got.claims;
  const told = (claim, more, runs = got.runs) => compareNotes({ ...got, runs, claims: { pass_rate: { ...pass_rate, seen: null }, interventions: null, [claim]: { ...got.claims[claim], ...more } } })
    .filter((n) => /usually notice|look like noise|can only see/.test(n));
  const m = (n) => [BigInt(n), 1000000n];
  const [limit, more] = [{ half_width: m(40000), half_width_4x: m(10000) }, 'With 20 runs a side the limit would be about 0.010.'];
  const under = (here) => `A drop of the pass rate under 0.040 can look like noise when it is spread over many cases${here}. ${more}`;
  const quiet = { ...limit, seen: null };
  assert.deepEqual(told('pass_rate', { ...quiet, drop: m(12345) }), [under(', and the drop here, 0.012, is under that')]);
  // A gain, no change, a drop as large as the number, and one that a test saw, also inside a tolerance: nothing to set beside it.
  const seen = (one) => ({ drop: m(12345), [one]: { ...pass_rate[one], significant: true } });
  for (const other of [{ drop: [-1n, 100n] }, { drop: [0n, 1n] }, { drop: m(40000) }, seen('test'), seen('broken')]) assert.deepEqual(told('pass_rate', { ...quiet, ...other }), [under('')]);
  // It is never shown as nothing, nor as the number itself: then it gets more places.
  assert.deepEqual(told('pass_rate', { ...quiet, drop: m(400) }), [under(', and the drop here, 0.0004, is under that')]);
  assert.deepEqual(told('pass_rate', { ...quiet, drop: m(39960) }), [under(', and the drop here, 0.03996, is under that')]);
  // Rounded up: 0.0391 is not promised as 0.039, and a drop of 0.0395 is not under it.
  assert.deepEqual(told('pass_rate', { ...quiet, half_width: m(39001), drop: m(39500) }), [under('')]);
  assert.match(told('pass_rate', { ...quiet, half_width: m(39001), half_width_4x: m(1), drop: [0n, 1n] })[0], / under 0\.040 .* about 0\.001\.$/);
  assert.match(told('pass_rate', { ...quiet, drop: [0n, 1n] }, { baseline: 5, candidate: 6 })[0], / With four times as many runs the limit would be about 0\.010\.$/);
  // The rate can fall as far as the limit, less far, and not as far as the limit with more runs either. When nothing passed before, nothing can fall.
  const from = (baseline, more) => told('pass_rate', { ...quiet, baseline, drop: [0n, 1n], ...more });
  const any = 'Spread over many cases, a drop of the pass rate of any size can look like noise.';
  const fewer = `${any} With 20 runs a side, only one under about 0.010 could.`;
  assert.deepEqual([from(m(40000)), from(m(39999)), from(m(10000)), from([0n, 1n])], [[under('')], [fewer], [any], []]);
  // Not even a loss of all would do, now and with more runs. And nothing of the kind stands beside a claim that is worse.
  assert.deepEqual([from(m(500000), { half_width: null }), from(m(500000), { half_width: null, half_width_4x: null }), from(m(39999), { state: 'worse' }), from(m(500000), { half_width: null, state: 'worse' }), from(m(40000), { state: 'worse' })],
    [[fewer], [any], [], [], [under('')]]);
  // The third claim reads the other way: it can rise by what is left above it.
  const people = (more) => told('interventions', { ...limit, seen: 2, drop: [0n, 1n], ...more });
  const notice = 'This check would usually notice if 2 of 30 cases that never needed a human now always needed one.';
  assert.deepEqual(people({ drop: m(12345), baseline: m(100000) }).filter((n) => !n.includes('pass rate')),
    [notice, `A rise of the human intervention rate under 0.040 can look like noise when it is spread over many cases, and the rise here, 0.012, is under that. ${more}`]);
  assert.equal(people({ baseline: m(970000) }).at(-1), 'Spread over many cases, a rise of the human intervention rate of any size can look like noise. With 20 runs a side, only one under about 0.010 could.');
  assert.ok(!people({ baseline: [1n, 1n] }).some((n) => n.includes('intervention')));
  // Only cases that were good in every baseline run can break, and all of them may be too few to be noticed.
  const steady = (n, k = 0) => ({ ...(k ? interventions : pass_rate), seen: 2, broken: { ...pass_rate.broken, steady: n } });
  const breaks = (first, second = null) => compareNotes({ ...got, claims: { pass_rate: first, interventions: second } }).filter((n) => /notice if/.test(n));
  assert.deepEqual([0, 1, 2].map((n) => breaks(steady(n))), [[], ['This check might not notice if the 1 case that always passed broke.'], ['This check would usually notice if 2 of 30 cases that always passed broke.']]);
  assert.deepEqual(breaks(steady(1), steady(2, 1)), ['This check would usually notice if 2 of 30 cases that never needed a human now always needed one, but it might not notice if the 1 case that always passed broke.']);
  assert.deepEqual(breaks({ ...steady(30), seen: 31 }, { ...steady(3, 1), seen: 4 }), ['This check might not notice if the 30 cases that always passed broke, or if the 3 cases that never needed a human now always needed one.']);
  assert.ok(interventions.half_width[0] > pass_rate.half_width[0]);
});

test('errors are no answers: a warning right under the headline, or a quiet line', async () => {
  const [E, id] = [(n) => 'E'.repeat(n), (i) => `case-${String(i).padStart(4, '0')}`];
  const all = await say(three(P(14)), three(E(14)));
  assert.deepEqual(all.got.error_results, { baseline: { errors: 0, results: 42 }, candidate: { errors: 42, results: 42 } });
  assert.deepEqual(compareWarnings(all.got), ['42 of 42 candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.']);
  assert.ok(caseLists(all.got)[0].rows.every(([, what]) => what === ': an error or no result in every candidate run'));
  const before = await say([E(7) + P(7), E(7) + P(7), E(7) + P(7)], three(P(14)));
  assert.equal(before.head[0], 'Better');
  assert.deepEqual(compareWarnings(before.got), ['21 of 42 baseline results are errors and count as failed, so the baseline may look worse than it was. Record it again before you trust this answer.']);
  // One in ten is enough for the warning. Below that, one line stands among the notes.
  const some = async (...runs) => { const { got, notes } = await say(three(P(10)), runs); return [compareWarnings(got), notes.filter((n) => / results /.test(n))]; };
  assert.deepEqual(await some(E(1) + P(9), P(10), E(2) + P(8)), [['3 of 30 candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.'], []]);
  assert.deepEqual(await some(E(1) + P(9), P(10), E(1) + P(9)), [[], ['2 of 30 candidate results are errors and count as failed.']]);
  assert.deepEqual(await some(P(10), P(10), E(1) + P(9)), [[], ['1 of 30 candidate results is an error and counts as failed.']]);
  assert.deepEqual(await some(P(10), P(10), P(10)), [[], []]);
  // A case that is missing has no result, so it is not among them.
  assert.deepEqual(await some(...three(E(1) + 'M'.repeat(9)).slice(0, 2), 'M'.repeat(10)), [['2 of 2 candidate results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.'], []]);
  assert.match((await some(E(1) + 'M'.repeat(9), 'M'.repeat(10), 'M'.repeat(10)))[0][0], /^1 of 1 candidate results is an error: .* there\. It counts as failed\. Check /);
  // Both sides: the candidate first, because its cases are listed below.
  const both = await say(three(E(5) + P(5)), three(E(2) + P(8)));
  assert.deepEqual(compareWarnings(both.got).map((w) => w.split(' results')[0]), ['6 of 30 candidate', '15 of 30 baseline']);
  // A case with nothing but errors is not called broken in the headline, and the lists say what it was.
  const one = await say(five(P(1) + F(1) + P(28)), five(E(1) + P(29)));
  assert.deepEqual([one.head[0], one.got.claims.pass_rate.errored, listed(one.got)[0]],
    ['No clear change overall, but 1 case gave only errors or no result', { broken: 1, count: 1, cases: [id(0)] }, `Cases that passed every baseline run and no candidate run | ${id(0)}: an error or no result in every candidate run`]);
  assert.equal((await say(five(P(2) + F(2) + P(26)), five('EF' + P(28)))).head[0], 'No clear change overall, but 2 cases broke');
  // An error that needed no human is among those that needed one less often, or never now. The lists say there, too, what it was.
  const alone = await say(five(P(30)), five(E(2) + P(28)), { needs: [[0], [0], [0, 1], [0, 1], [0]] }, NOBODY);
  assert.deepEqual(listed(alone.got).slice(-2), [`Cases that needed a human in every baseline run and in no candidate run | ${id(0)}: an error or no result in every candidate run`, `Other case that needed a human less often | ${id(1)}: 2 of 5 runs before, 0 of 5 now (only errors or no result)`]);
  // A side without any result has no share of errors.
  assert.deepEqual(compareWarnings((await say(five('MMMM'), five('EPPP'))).got).map((w) => w.split(' results')[0]), ['5 of 20 candidate']);
  // An error in one run and no result in the others is no answer either. With one that has no result at all, the headline names both.
  const mixed = await say(five(P(2) + F(2) + P(26)), ['EM', ...Array(4).fill('MM')].map((two) => two + P(28)));
  assert.deepEqual([mixed.head[0], mixed.got.claims.pass_rate.errored, mixed.got.claims.pass_rate.no_result, listed(mixed.got)[0]], ['No clear change overall, but 2 cases gave only errors or no result',
    { broken: 1, count: 1, cases: [id(0)] }, { broken: 1, count: 1, cases: [id(1)] },
    `Cases that passed every baseline run and no candidate run | ${id(0)}: an error or no result in every candidate run | ${id(1)}: no result in any candidate run`]);
  // One wrong answer among the errors is an answer. So is one in the baseline, and then nothing is new without one.
  assert.equal((await say(five(P(30)), ['F', 'E', 'E', 'E', 'M'].map((one) => one + P(29)))).got.claims.pass_rate.errored, undefined);
  assert.equal((await say(['E', 'M', 'M', 'M', 'M'].map((one) => one + P(29)), five(E(1) + P(29)))).got.claims.pass_rate.errored, undefined);
  assert.deepEqual((await say(['F', 'M', 'M', 'M', 'E'].map((one) => one + P(29)), five(E(1) + P(29)))).got.claims.pass_rate.errored, { broken: 0, count: 1, cases: [] });
  // It passed sometimes before, so it is in the other list. One that was always an error explains nothing.
  const fell = await say([E(1) + 'F' + P(28), ...Array(4).fill(E(1) + P(29))], five(E(2) + P(28)));
  assert.deepEqual([fell.got.claims.pass_rate.errored, listed(fell.got).filter((l) => l.startsWith('Case that'))], [{ broken: 0, count: 1, cases: [id(1)] }, [`Case that passed less often | ${id(1)}: 4 of 5 runs before, 0 of 5 now (only errors or no result)`]]);
});

test('cases with only errors before did not fail there, and another dataset file is said first', async () => {
  const id = (i) => `case-${String(i).padStart(4, '0')}`;
  const [failed, erred] = ['Cases that passed no baseline run and every candidate run', 'Cases that had an error or no result in every baseline run and passed every candidate run'];
  // The first two were an error in every run, the third in all but one, the fourth has no result, and the fifth is still an error.
  const { got } = await say([`EEEME${P(25)}`, ...Array(4).fill(`EEFME${P(25)}`)], five(`PPPPE${P(25)}`), NOBODY, NOBODY);
  assert.deepEqual(listed(got).slice(1), [`${failed} | ${id(2)}`, `Cases that had no result in any baseline run and passed every candidate run | ${id(3)}`, `${erred} | ${id(0)} | ${id(1)}`,
    `Cases that had no result in any baseline run and needed a human in no candidate run | ${id(3)}`]);
  // For the third claim only when they also needed a human then.
  const people = await say(five(E2 + P(28)), five(P(30)), { needs: [0] }, NOBODY);
  assert.deepEqual(listed(people.got).slice(-1), [`Cases that had an error or no result in every baseline run and needed a human in no candidate run | ${id(0)}`]);
  assert.deepEqual(compareWarnings(people.got), []);
  const other = 'The dataset file that the runs recorded is not the same on both sides. The lock fixes which cases count, not what stands in that file, so an easier question or check there can look like a better version. Look at that change first.';
  assert.deepEqual(compareWarnings({ ...people.got, dataset_changed: true }), [other]);
  assert.deepEqual(compareWarnings({ ...got, dataset_changed: true }).map((w) => w.split(' results ')[0]), ['16 of 145 baseline', other]);
});

test('which cases passed more often, last and for every answer', async () => {
  const [bad, good] = [F(20) + P(20), 'F'.repeat(2) + P(38)];
  const { got, head } = await say([bad, bad, bad, 'P' + bad.slice(1), bad], [good, good, 'P' + good.slice(1), 'P' + good.slice(1), good]);
  assert.equal(head[0], 'Better');
  const rose = caseLists(got).at(-1);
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
  const two = '2 cases are new in the candidate and passed 5 of 6 times. The baseline does not have them, so they were not compared, and the numbers here are those of the other 30 cases.';
  assert.equal(second({ added_cases: 1, added_passed: 0 }), '1 case is new in the candidate and passed 0 of 3 times. The baseline does not have it, so it was not compared, and the numbers here are those of the other 30 cases.');
  assert.equal(second({ added_cases: 2, added_passed: 5 }), two);
  assert.equal(second({ added_cases: 2, added_passed: 5, data_changed: true }), `${two} The test data changed with it. This page cannot see whether the old cases are still the same there.`);
  assert.match(second({ added_cases: 1, added_passed: 1, runs: { baseline: 1, candidate: 1 } }), /passed 1 of 1 time\. The baseline/);
  assert.ok(!compareNotes(got).some((text) => text.includes('new in the candidate')));
});

test('r3.6: the numbers about new cases are those of the gate', async () => {
  let read = 0;
  for (const name of readdirSync(join(VECTORS, 'gate-noise'))) {
    const at = (file) => join(VECTORS, 'gate-noise', name, file);
    const said = existsSync(at('expected.json')) && JSON.parse(readFileSync(at('expected.json'), 'utf8')).reasons.find((r) => r.code === 'cases_added');
    if (!said) continue;
    const [base, cand] = await Promise.all(['baseline', 'candidate'].map((side) => verifyReceiptBytes(new Uint8Array(readFileSync(at(`${side}.tallylock.json`))))));
    assert.equal(compareNotes(compareReceipts(base, cand))[1], said.detail.replace("the candidate's lock", 'the candidate').replace('This check', 'This page'), name);
    read += 1;
  }
  assert.ok(read >= 4, `${read} notes`);
});

test('cost and interventions read in their own direction', async () => {
  const dear = await say(three(P(20)), three(P(20)), { cost: ['0.1', '0.1', '0.1'] }, { cost: ['0.2', '0.2', '0.2'] });
  assert.deepEqual(dear.head, ['Worse', 'state-bad']);
  assert.deepEqual(dear.rows[1], { name: 'Cost per finished task', word: 'Worse.', cls: 'state-bad',
    lines: ['It went from 0.100000 USD to 0.200000 USD.', 'If nothing had changed, that would happen by chance in at most about 0.5% of comparisons.'] });
  const loud = await say(three(P(100)), three(P(100)), { human: 0.1 }, { human: 16 });
  assert.deepEqual([loud.head, loud.rows[1].name, loud.rows[1].lines[0]], [['Worse', 'state-bad'], 'Human intervention rate', 'It rose from 0.010 to 0.160.']);
  const calm = await say(three(P(100)), three(P(100)), { human: 16 }, { human: 0.1 });
  // Cases that now always need a human, while others stopped needing one.
  const people = (runs) => say(three(P(40)), three(P(40)), { needs: runs[0] }, { needs: runs[1] });
  assert.deepEqual((await people([[4, 5, 6], [0, 1, 2]])).head, ['No clear change overall, but 3 cases now always need a human', 'state-warn']);
  assert.deepEqual([calm.head, calm.rows[1].word, calm.rows[1].lines[0]], [['Better', 'state-ok'], 'Better.', 'It fell from 0.160 to 0.010.']);
});

test('copied runs are named, the first 20 one by one', async () => {
  const [a, b] = [Array(30).fill('PPPP'), Array(30).fill('PPPP')];
  const { got, notes } = await say(a, b, { exportText: (i) => `same-${i}`, N: 40 }, { exportText: (i) => `same-${i}`, N: 40 });
  assert.equal(got.copies.length, 30);
  assert.equal(notes.filter((x) => x.startsWith('Candidate attempt ')).length, 20);
  assert.ok(notes.includes('And 10 more attempts like these.'));
});

test('a copied run is named', async () => {
  const { notes } = await say(['PPPP'], ['PPPP'], { exportText: () => 'same' }, { exportText: () => 'same' });
  assert.ok(notes.includes('Candidate attempt 1 holds the same results file as baseline attempt 1, byte for byte. tallylock gate blocks that, because a copied file is no new run.'));
});
