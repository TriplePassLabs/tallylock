import { test } from 'node:test';
import assert from 'node:assert/strict';
import { verifyReceiptBytes, completenessText } from '../../web/verify/verify.js';
import { toExpected } from './helpers/expected.mjs';
import { encodeBase64 } from '../../web/verify/base64.js';
import { fold, nfc, validInventoryPath } from '../../web/verify/protocol.js';
import { makeReceipt, toBytes, rechain, ARGV } from './helpers/make_receipt.mjs';

const enc = (s) => new TextEncoder().encode(s);
const run = (outer, pretty = false) => verifyReceiptBytes(toBytes(outer, pretty));
const expectFail = async (outer, stage, reason, field) => {
  const r = await run(outer);
  assert.equal(r.reason, reason, `reason (got ${r.reason} at stage ${r.stage}, field ${r.field}, ${r.detail})`);
  assert.equal(r.stage, stage, `stage (field ${r.field}, ${r.detail})`);
  if (field !== undefined) assert.equal(r.field, field);
  assert.equal(r.exit_code, reason === 'unsupported' || reason === 'too_large' ? 4 : 2);
  assert.equal(r.claim, null);
  return r;
};
const sc = (numerator, denominator) => ({ numerator, denominator });

// ---- valid files ----

test('valid: one attempt', async () => {
  const r = await run(await makeReceipt());
  const { proofs, ...rest } = toExpected(r);
  assert.deepEqual(rest, {
    integrity: 'intact', reason: null, stage: null, exit_code: 0, claim: 'match', claim_fields: [],
    completeness: completenessText(1, 1), attempts_in_file: 1, max_attempts: 1, recovered: [], seq: null, field: null,
    import: 'not_an_import_plan', import_reason: null, import_seq: null, import_field: null, claim_segments: [{ segment: 1, type: 'classic', state: 'match', fields: [] }],
    identical_case_results: [],
  });
  assert.deepEqual(proofs, {
    code: 0,
    time: { state: 'no_proof', seq: null, tokens: [] },
    bitcoin: { state: 'no_proof', seq: null, checked_against: null, providers: null, heads: [] },
    proof_mismatch_kind: null,
    proof_mismatch_seq: null,
    artifacts: { score: 'checked', other: 'committed, bytes not included', other_count: 1, other_checked: 0 },
  });
  assert.equal(r.completeness, 'This file holds all 1 attempts this plan allows. Runs made outside TallyLock can never be ruled out.');
  assert.equal(r.plan.name, 'demo plan');
  assert.equal(r.plan.plan_fields.git_head, 'a'.repeat(40));
  assert.deepEqual(r.attempts[0].artifacts.map((a) => a.status).sort(), ['checked', 'committed, bytes not included']);
});

test('valid: twenty attempts with mixed outcomes', async () => {
  const attempts = Array.from({ length: 20 }, (_, i) => ({
    outcome: i % 7 === 3 ? 'failed' : 'completed',
    score: i % 5 === 4 ? null : sc(i, 20),
  }));
  const r = await run(await makeReceipt({ attempts }));
  assert.equal(r.integrity, 'intact');
  assert.equal(r.claim, 'match');
  assert.equal(r.attempts_in_file, 20);
});

test('valid: truncated prefix reports M of N', async () => {
  const r = await run(await makeReceipt({ N: 5, attempts: [{ outcome: 'completed', score: sc(1, 2) }, { outcome: 'failed', score: null }] }));
  assert.equal(r.integrity, 'intact');
  assert.equal(r.completeness, 'This file holds 2 of the 5 attempts this plan allows. It cannot rule out later attempts left out of the file.');
  assert.equal(r.attempts_in_file, 2);
  assert.equal(r.max_attempts, 5);
});

test('valid: pretty-printed outer file', async () => {
  const r = await run(await makeReceipt(), true);
  assert.equal(r.integrity, 'intact');
});

test('valid: normal, recovered, normal chain', async () => {
  const r = await run(await makeReceipt({ attempts: [
    { outcome: 'completed', score: sc(1, 1) }, { outcome: 'completed', score: sc(0, 1), recovered: true },
    { outcome: 'completed', score: sc(1, 2) }] }));
  assert.equal(r.integrity, 'intact');
  assert.deepEqual(r.recovered, [2]);
});

test('valid: failed attempt with a score, completed-unscored, all unscored', async () => {
  let r = await run(await makeReceipt({ attempts: [{ outcome: 'failed', score: sc(1, 1) }] }));
  assert.equal(r.integrity, 'intact');
  assert.equal(r.claim_recomputed.best, 'unscored');
  r = await run(await makeReceipt({ attempts: [{ outcome: 'completed', score: null }, { outcome: 'completed', score: sc(1, 3) }] }));
  assert.equal(r.integrity, 'intact');
  assert.equal(r.claim_recomputed.unscored, 1);
  assert.equal(r.claim, 'match');
  r = await run(await makeReceipt({ attempts: [{ outcome: 'completed', score: null }, { outcome: 'aborted', score: null }] }));
  assert.equal(r.integrity, 'intact');
  assert.equal(r.claim, 'match');
});

test('valid: result score present with a null aggregate', async () => {
  const r = await run(await makeReceipt({ attempts: [{ outcome: 'completed', score: null, scoreFileWithoutAggregate: true }] }));
  assert.equal(r.integrity, 'intact', `${r.reason} ${r.field}`);
});

test('valid: heads none, older only, latest', async () => {
  const two = [{ outcome: 'completed', score: sc(1, 1) }, { outcome: 'completed', score: sc(1, 2) }];
  for (const heads of [[], [{ seq: 1, ots: 'AAAA', tsr: [] }], [{ seq: 2, ots: null, tsr: ['AAAA', 'AQID'] }, { seq: 1, ots: 'AAAA', tsr: [] }]]) {
    const r = await run(await makeReceipt({ attempts: two, heads }));
    assert.equal(r.integrity, 'intact');
  }
});

test('valid: U+2028 and U+2029 in plan setup notes round-trip', async () => {
  const r = await run(await makeReceipt({ editPlan: (p) => { p.metadata.tallylock_plan.setup.notes = 'line sep para'; } }));
  assert.equal(r.integrity, 'intact');
});

test('valid: keys whose UTF-16 and code-point orders differ', async () => {
  const r = await run(await makeReceipt({ editPlan: (p) => { p.metadata.extra = { '｡': 1, '😀': 2 }; } }));
  assert.equal(r.integrity, 'intact');
});

// ---- stage 1 and 2 ----

test('stage 1: raw file over 16 MiB is too_large (exit 4)', async () => {
  const big = new Uint8Array(16 * 1024 * 1024 + 1).fill(0x20);
  const r = await verifyReceiptBytes(big);
  assert.equal(r.reason, 'too_large');
  assert.equal(r.exit_code, 4);
  assert.equal(r.integrity, 'unsupported');
  const edge = await verifyReceiptBytes(new Uint8Array(16 * 1024 * 1024).fill(0x20));
  assert.equal(edge.reason, 'malformed');
});

test('stage 2: strict JSON failures', async () => {
  const good = toBytes(await makeReceipt());
  const withBom = new Uint8Array(good.length + 3);
  withBom.set([0xef, 0xbb, 0xbf]);
  withBom.set(good, 3);
  for (const bad of [withBom, enc('{"format":1.0}'), enc('{"a":1e2}'), enc('{"a":-0}'), enc('{"a":9007199254740993}'),
    new Uint8Array([0x7b, 0x22, 0xff, 0x22, 0x3a, 0x31, 0x7d]), enc('{"a":"\\udc00"}'), enc('{"a":1,"a":2}')]) {
    const r = await verifyReceiptBytes(bad);
    assert.equal(r.reason, 'malformed');
    assert.equal(r.stage, 2);
  }
  // Duplicate key at depth 5, inside an otherwise good file.
  const text = JSON.stringify(await makeReceipt()).replace('"label":{', '"label":{"x":{"y":{"z":{"w":{"k":1,"k":2}}}},');
  const r = await verifyReceiptBytes(enc(text));
  assert.equal(r.stage, 2);
});

test('stage 2 vs 3: depth 64 passes the lexer, depth 65 does not', async () => {
  const outer = await makeReceipt();
  const base = JSON.stringify(outer).slice(0, -1);
  // The extra field sits at depth 1; 63 more arrays put the innermost at depth 64.
  const ok = await verifyReceiptBytes(enc(base + ',"x":' + '['.repeat(64) + ']'.repeat(64) + '}'));
  assert.equal(ok.stage, 3);
  const deep = await verifyReceiptBytes(enc(base + ',"x":' + '['.repeat(65) + ']'.repeat(65) + '}'));
  assert.equal(deep.stage, 2);
});

// ---- stage 3 and 4 ----

test('stage 3: top-level shape', async () => {
  await expectFail(await makeReceipt({ editOuter: (o) => { o.extra = 1; } }), 3, 'malformed');
  await expectFail(await makeReceipt({ editOuter: (o) => { delete o.heads; } }), 3, 'malformed');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.ledger = {}; } }), 3, 'malformed', 'ledger');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.claim = 5; } }), 3, 'malformed', 'claim');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.label = null; } }), 3, 'malformed', 'label');
  const r = await verifyReceiptBytes(enc('[]'));
  assert.equal(r.stage, 3);
});

test('stage 4: format and plan_id', async () => {
  await expectFail(await makeReceipt({ editOuter: (o) => { o.format = 'tallylock.receipt-file.v2'; } }), 4, 'malformed', 'format');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.plan_id = o.plan_id.toUpperCase(); } }), 4, 'malformed', 'plan_id');
});

// ---- stage 5 to 7: the plan ----

test('stage 5: plan changed, not canonical, missing or bad tallylock_plan', async () => {
  await expectFail(await makeReceipt({ editOuter: (o) => { o.plan = o.plan.replace('demo plan', 'demo plam'); } }), 5, 'plan_invalid', 'plan_id');
  const pretty = await makeReceipt({ planText: JSON.stringify(JSON.parse((await makeReceipt()).plan), null, 1) });
  await expectFail(pretty, 5, 'plan_invalid', 'plan');
  await expectFail(await makeReceipt({ editPlan: (p) => { delete p.metadata.tallylock_plan; } }), 5, 'plan_invalid', 'tallylock_plan');
  await expectFail(await makeReceipt({ editPlan: (p) => { p.metadata.tallylock_plan.plan_number = true; } }), 5, 'plan_invalid', 'tallylock_plan.plan_number');
  await expectFail(await makeReceipt({ editPlan: (p) => { p.metadata.tallylock_plan.max_attempts = false; } }), 5, 'plan_invalid');
  await expectFail(await makeReceipt({ editPlan: (p) => { p.metadata.tallylock_plan.max_attempts = 10001; } }), 5, 'plan_invalid');
  await expectFail(await makeReceipt({ editPlan: (p) => { p.metadata.tallylock_plan.argv = []; } }), 5, 'plan_invalid');
  await expectFail(await makeReceipt({ editPlan: (p) => { p.unknown = 1; } }), 5, 'plan_invalid', 'plan.manifest');
  await expectFail(await makeReceipt({ editPlan: (p) => { p.name = ''; } }), 5, 'plan_invalid', 'plan.name');
  await expectFail(await makeReceipt({ editPlan: (p) => { p.attempts[0].sample_ids = ['s1']; } }), 5, 'plan_invalid', 'plan.attempts');
});

test('stage 5: plan over 8 MiB', async () => {
  const outer = await makeReceipt({ editPlan: (p) => { p.metadata.tallylock_plan.setup.notes = 'x'.repeat(8 * 1024 * 1024); } });
  await expectFail(outer, 5, 'plan_invalid', 'plan');
});

test('stage 6: trace-v1 and fixture-exact plans are unsupported (exit 4)', async () => {
  const trace = (p) => { p.profile = 'trace-v1'; for (const a of p.attempts) a.sample_ids = ['s1']; };
  let r = await expectFail(await makeReceipt({ editPlan: trace }), 6, 'unsupported');
  assert.equal(r.integrity, 'unsupported');
  r = await expectFail(await makeReceipt({ editPlan: (p) => { trace(p); p.scorer.profile = 'fixture-exact-v1'; p.dataset.sha256 = 'b'.repeat(64); } }), 6, 'unsupported');
  // Stage 6 runs before the stage 7 attempt checks.
  await expectFail(await makeReceipt({ editPlan: (p) => { trace(p); p.metadata.tallylock_plan.max_attempts = 7; } }), 6, 'unsupported');
});

test('stage 7: attempt array and max_attempts', async () => {
  await expectFail(await makeReceipt({ N: 3, attempts: [{ score: null }], editPlan: (p) => { p.attempts[1].id = 'run-3'; p.attempts[2].id = 'run-2'; } }), 7, 'plan_invalid', 'plan.attempts');
  await expectFail(await makeReceipt({ editPlan: (p) => { p.metadata.tallylock_plan.max_attempts = 2; } }), 7, 'plan_invalid', 'tallylock_plan.max_attempts');
});

// ---- stage 8 to 13: the ledger ----

test('stage 8: ledger strings and line types', async () => {
  await expectFail(await makeReceipt({ editOuter: (o) => { o.ledger = []; o.attempts = []; } }), 8, 'malformed', 'ledger');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.ledger[0] = o.ledger[0].replace('{', '{ '); } }), 8, 'malformed', 'ledger');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.ledger[0] = 5; } }), 8, 'malformed', 'ledger');
  await expectFail(await makeReceipt({ editLine: (l) => { l.seq = true; } }), 8, 'malformed', 'ledger.seq');
  await expectFail(await makeReceipt({ editLine: (l) => { l.duration_ms = true; } }), 8, 'malformed', 'ledger.duration_ms');
  await expectFail(await makeReceipt({ editLine: (l) => { l.exit_code = false; } }), 8, 'malformed', 'ledger.exit_code');
  await expectFail(await makeReceipt({ editLine: (l) => { l.extra = 1; } }), 8, 'malformed', 'ledger.line');
  await expectFail(await makeReceipt({ editLine: (l) => { l.attempt_id = 'run-01'; } }), 8, 'malformed', 'ledger.attempt_id');
  await expectFail(await makeReceipt({ editLine: (l) => { l.plan_id = 'c'.repeat(64); } }), 8, 'malformed', 'ledger.plan_id');
  await expectFail(await makeReceipt({ editLine: (l) => { l.score = { numerator: 1, denominator: 0 }; } }), 8, 'malformed', 'ledger.score');
  await expectFail(await makeReceipt({ editLine: (l) => { l.format = 'tallylock.ledger-entry.v2'; } }), 8, 'malformed', 'ledger.format');
});

test('stage 8 wins over stage 12 (type error after a chain break)', async () => {
  const outer = await makeReceipt({
    attempts: [{ score: sc(1, 1) }, { score: sc(1, 2) }],
    editLine: (l, i) => { if (i === 0) l.prev_sha256 = 'a'.repeat(64); if (i === 1) l.seq = 'two'; },
  });
  const r = await expectFail(outer, 8, 'malformed', 'ledger.seq');
  assert.equal(r.seq, 2);
});

test('stages 9 to 12: duplicated, removed, reordered, edited', async () => {
  const three = [{ score: sc(1, 1) }, { score: sc(1, 2) }, { score: sc(1, 3) }];
  let o = await makeReceipt({ attempts: three });
  await rechain(o, (ls) => { ls[1].seq = 1; ls[2].seq = 1; });
  let r = await expectFail(o, 9, 'duplicated', 'seq');
  assert.equal(r.seq, 1);
  o = await makeReceipt({ attempts: three });
  await rechain(o, (ls) => { ls[2].seq = 4; ls[2].attempt_id = 'run-4'; });
  r = await expectFail(o, 10, 'removed', 'seq');
  assert.equal(r.seq, 3);
  o = await makeReceipt({ attempts: three });
  o.ledger.reverse();
  r = await expectFail(o, 11, 'reordered', 'seq');
  assert.equal(r.seq, 3);
  o = await makeReceipt({ attempts: three, editLine: (l, i) => { if (i === 2) l.prev_sha256 = 'a'.repeat(64); } });
  r = await expectFail(o, 12, 'edited', 'prev_sha256');
  assert.equal(r.seq, 3);
  o = await makeReceipt({ attempts: three, editLine: (l, i) => { if (i === 0) l.prev_sha256 = 'a'.repeat(64); } });
  await expectFail(o, 12, 'edited', 'prev_sha256');
  o = await makeReceipt({ attempts: three });
  await rechain(o, (ls) => { ls[1].attempt_id = 'run-7'; });
  await expectFail(o, 12, 'edited', 'attempt_id');
  // A ledger line edited in place, chain not repaired.
  o = await makeReceipt({ attempts: three });
  o.ledger[0] = o.ledger[0].replace('"exit_code":0', '"exit_code":1');
  r = await expectFail(o, 12, 'edited', 'prev_sha256');
  assert.equal(r.seq, 2);
});

test('stage 13: more lines than the plan allows', async () => {
  await expectFail(await makeReceipt({ N: 2, attempts: [{ score: null }, { score: null }, { score: null }] }), 13, 'too_many');
});

// ---- stage 14 to 18: attempts ----

test('stage 14: attempts[] shape', async () => {
  const two = [{ score: sc(1, 1) }, { score: sc(1, 2) }];
  await expectFail(await makeReceipt({ attempts: two, editOuter: (o) => { o.attempts.pop(); } }), 14, 'malformed', 'attempts');
  await expectFail(await makeReceipt({ editOuter: (o) => { delete o.attempts[0].outputs; } }), 14, 'malformed', 'attempts');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.attempts[0].extra = null; } }), 14, 'malformed', 'attempts');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.attempts[0].records = 7; } }), 14, 'malformed', 'attempts.records');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.attempts[0].score_artifact = []; } }), 14, 'malformed', 'attempts.score_artifact');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.attempts[0] = 'run-1'; } }), 14, 'malformed', 'attempts');
  await expectFail(await makeReceipt({ attempts: two, editOuter: (o) => { o.attempts[1].attempt_id = 'run-1'; } }), 14, 'malformed', 'attempts.attempt_id');
});

test('stage 15: result validity, records binding, tallylock_attempt', async () => {
  await expectFail(await makeReceipt({ editOuter: (o) => { o.attempts[0].result = o.attempts[0].result.replace('{', '{ '); } }), 15, 'receipt_invalid', 'result');
  await expectFail(await makeReceipt({ editResult: (r) => { r.registration_id = 'd'.repeat(64); } }), 15, 'receipt_invalid', 'result.registration_id');
  await expectFail(await makeReceipt({ editResult: (r) => { r.attempt_id = 'run-9'; } }), 15, 'receipt_invalid', 'result.attempt_id');
  await expectFail(await makeReceipt({ editResult: (r) => { r.records.root = '0'.repeat(64); } }), 15, 'receipt_invalid', 'records.root');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.attempts[0].records = o.attempts[0].records.replace('"index":0', '"index":5'); } }), 15, 'receipt_invalid', 'records.sha256');
  await expectFail(await makeReceipt({ editResult: (r) => { r.resources.calls = 1; } }), 15, 'receipt_invalid', 'result.resources');
  await expectFail(await makeReceipt({ editResult: (r) => { r.inventory['../x'] = r.inventory['score.json']; } }), 15, 'receipt_invalid', 'result.inventory');
  await expectFail(await makeReceipt({ editResult: (r) => { r.score.profile = 'fixture-exact-v1'; } }), 15, 'receipt_invalid', 'result.score');
  await expectFail(await makeReceipt({ editResult: (r) => { delete r.metadata.tallylock_attempt; } }), 15, 'receipt_invalid', 'tallylock_attempt');
  await expectFail(await makeReceipt({ editResult: (r) => { r.metadata.tallylock_attempt.exit_code = true; } }), 15, 'receipt_invalid', 'tallylock_attempt.exit_code');
  await expectFail(await makeReceipt({ editResult: (r) => { r.metadata.tallylock_attempt.format = 'x'; } }), 15, 'receipt_invalid', 'tallylock_attempt.format');
  await expectFail(await makeReceipt({ attempts: [{ score: null, files: [] }] }), 15, 'receipt_invalid', 'result.inventory');
});

test('stage 15: case-fold collisions in the inventory', async () => {
  await expectFail(await makeReceipt({ attempts: [{ score: null, files: [{ path: 'A/x.txt', content: 'a' }, { path: 'a/y.txt', content: 'b' }] }] }), 15, 'receipt_invalid', 'result.inventory');
  const ok = await run(await makeReceipt({ attempts: [{ score: null, files: [{ path: 'A/x.txt', content: 'a' }, { path: 'A/é y.txt', content: 'b' }] }] }));
  assert.equal(ok.integrity, 'intact');
});

test('stage 15: paths fold and normalize as Python 3.12 does', () => {
  assert.equal(fold('STRA\u1e9eE'), 'strasse');
  assert.equal(fold('stra\u00dfe'), 'strasse');
  assert.equal(fold('\u0131'), '\u0131');
  assert.equal(fold('I'), 'i');
  // U+01F0 folds to j and U+030C, which NFC composes back.
  assert.equal(fold('\u01f0'), '\u01f0');
  // Unassigned in Unicode 15.0, so never composed, whatever the runtime's Unicode version.
  assert.equal(nfc('\u{16d67}\u{16d67}'), '\u{16d67}\u{16d67}');
  assert.equal(nfc('e\u0301'), '\u00e9');
  assert.equal(validInventoryPath('logs/a:b'), false);
  assert.equal(validInventoryPath('e\u0301.log'), false);
});

test('stage 15 wins over stage 16', async () => {
  const outer = await makeReceipt({
    editResult: (r) => { r.records.root = '0'.repeat(64); },
    editLine: (l) => { l.receipt_id = 'f'.repeat(64); },
  });
  await expectFail(outer, 15, 'receipt_invalid');
});

test('stage 16: each binding field, one case each', async () => {
  const cases = [
    [{ editLine: (l) => { l.receipt_id = 'f'.repeat(64); } }, 'receipt_id'],
    [{ editLine: (l) => { l.outcome = 'failed'; } }, 'outcome'],
    [{ editLine: (l) => { l.exit_code = 3; } }, 'tallylock_attempt.exit_code'],
    [{ editLine: (l) => { l.duration_ms = 1; } }, 'tallylock_attempt.duration_ms'],
    [{ editLine: (l) => { l.score = sc(1, 1); } }, 'tallylock_attempt.score'],
    [{ editLine: (l) => { l.argv = ['other']; } }, 'tallylock_attempt.argv'],
    [{ editResult: (r) => { r.score.aggregate = sc(1, 1); } }, 'score.aggregate'],
    [{ editResult: (r) => { r.metadata.tallylock_attempt.argv = ['x']; }, editLine: (l) => { l.argv = ['x']; } }, 'argv'],
  ];
  for (const [opts, field] of cases) {
    // Re-hash the line receipt_id unless the case edits it on purpose.
    const outer = await makeReceipt({ attempts: [{ score: sc(3, 4) }], ...opts });
    await expectFail(outer, 16, 'edited', field);
  }
});

test('stage 16: result attempt_id differs from the line', async () => {
  const outer = await makeReceipt({ N: 2, attempts: [{ score: sc(1, 1) }, { score: sc(1, 2), resultAttemptId: 'run-1' }] });
  const r = await expectFail(outer, 16, 'edited', 'attempt_id');
  assert.equal(r.seq, 2);
});

test('stage 17: score artifact checks in order', async () => {
  const one = { attempts: [{ score: sc(3, 4) }] };
  await expectFail(await makeReceipt({ ...one, editOuter: (o) => { o.attempts[0].score_artifact = null; } }), 17, 'artifact_mismatch');
  await expectFail(await makeReceipt({ attempts: [{ score: null }], editOuter: (o) => { o.attempts[0].score_artifact = 'AAAA'; } }), 17, 'artifact_mismatch');
  let r = await expectFail(await makeReceipt({ ...one, editOuter: (o) => { o.attempts[0].score_artifact = 'Zh=='; } }), 17, 'artifact_mismatch');
  assert.equal(r.detail, 'not canonical base64');
  r = await expectFail(await makeReceipt({ ...one, editOuter: (o) => { o.attempts[0].score_artifact += ' '; } }), 17, 'artifact_mismatch');
  assert.equal(r.detail, 'not canonical base64');
  r = await expectFail(await makeReceipt({ ...one, editOuter: (o) => { o.attempts[0].score_artifact = 'AAB='; } }), 17, 'artifact_mismatch');
  assert.equal(r.detail, 'not canonical base64');
  r = await expectFail(await makeReceipt({ ...one, editOuter: (o) => { o.attempts[0].score_artifact = encodeBase64(enc('{"score":2}')); } }), 17, 'artifact_mismatch');
  assert.equal(r.detail, 'sha256');
  // Oversize and non-canonical together: base64 is reported first.
  r = await expectFail(await makeReceipt({ ...one, editOuter: (o) => { o.attempts[0].score_artifact = 'A'.repeat(1400000) + '='; } }), 17, 'artifact_mismatch');
  assert.equal(r.detail, 'not canonical base64');
  r = await expectFail(await makeReceipt({ ...one, editOuter: (o) => { o.attempts[0].score_artifact = 'A'.repeat(1400000); } }), 17, 'artifact_mismatch');
  assert.equal(r.detail, 'over 1 MiB');
});

test('stage 17: digest matches but length does not', async () => {
  const r = await expectFail(await makeReceipt({ attempts: [{ score: sc(1, 2), scoreBytesDelta: 1 }] }), 17, 'artifact_mismatch');
  assert.equal(r.detail, 'bytes');
});

test('stage 18: outputs missing a path is artifact_mismatch (1B; was unsupported in 1A)', async () => {
  await expectFail(await makeReceipt({ editOuter: (o) => { o.attempts[0].outputs = {}; } }), 18, 'artifact_mismatch', 'outputs');
});

// ---- stage 19 to 21 ----

test('stage 19: heads', async () => {
  const two = [{ score: sc(1, 1) }, { score: sc(1, 2) }];
  const cases = [
    [[{ seq: 1, ots: 'AAAA', tsr: [] }, { seq: 1, ots: 'AAAA', tsr: [] }], 'heads.seq'],
    [[{ seq: 0, ots: 'AAAA', tsr: [] }], 'heads.seq'],
    [[{ seq: 3, ots: 'AAAA', tsr: [] }], 'heads.seq'],
    [[{ seq: true, ots: 'AAAA', tsr: [] }], 'heads.seq'],
    [[{ seq: 1, ots: null, tsr: [] }], 'heads.head'],
    [[{ seq: 1, ots: 'AAAA', tsr: [], x: 1 }], 'heads.head'],
    [[{ seq: 1, ots: 'AA AA', tsr: [] }], 'heads.ots'],
    [[{ seq: 1, ots: null, tsr: ['A'.repeat(4 * 43691 + 4)] }], 'heads.tsr'],
    [[{ seq: 1, ots: null, tsr: Array(9).fill('AAAA') }], 'heads.tsr'],
    [[{ seq: 1, ots: null, tsr: ['AAA'] }], 'heads.tsr'],
    [['x'], 'heads.head'],
  ];
  for (const [heads, field] of cases) {
    await expectFail(await makeReceipt({ attempts: two, heads }), 19, 'head_invalid', field);
  }
  const atLimit = await run(await makeReceipt({ attempts: two, heads: [{ seq: 2, ots: null, tsr: ['A'.repeat(4 * 43690) + 'AA=='] }] }));
  assert.equal(atLimit.integrity, 'intact'); // 131071 bytes
  const exact = await run(await makeReceipt({ attempts: two, heads: [{ seq: 2, ots: null, tsr: ['A'.repeat(4 * 43690) + 'AAA='] }] }));
  assert.equal(exact.integrity, 'intact'); // 131072 bytes
});

test('stage 20: claim field row; claim row not reached', async () => {
  const lead = await makeReceipt({ editOuter: (o) => { o.claim = ' ' + o.claim; } });
  await expectFail(lead, 20, 'malformed', 'claim');
  await expectFail(await makeReceipt({ editOuter: (o) => { o.claim = o.claim + ' '; } }), 20, 'malformed', 'claim');
  await expectFail(await makeReceipt({ claim: 'a b' }), 20, 'malformed', 'claim');
  await expectFail(await makeReceipt({ claim: 'a b' }), 20, 'malformed', 'claim');
  await expectFail(await makeReceipt({ claim: '' }), 20, 'malformed', 'claim');
  await expectFail(await makeReceipt({ claim: 'x'.repeat(1001) }), 20, 'malformed', 'claim');
  const r = await run(await makeReceipt({ claim: 'x'.repeat(1000) }));
  assert.equal(r.claim, 'not_a_claim');
});

test('stage 21: label', async () => {
  const L = (label) => makeReceipt({ label });
  const base = { title: 'T', submitted_by: 'S', links: [] };
  assert.equal((await run(await L(base))).integrity, 'intact');
  await expectFail(await L({ ...base, extra: 1 }), 21, 'label_invalid', 'label.label');
  await expectFail(await L({ title: 'T', links: [] }), 21, 'label_invalid', 'label.label');
  await expectFail(await L({ ...base, title: 'a b' }), 21, 'label_invalid', 'label.title');
  await expectFail(await L({ ...base, submitted_by: 'a b' }), 21, 'label_invalid', 'label.submitted_by');
  await expectFail(await L({ ...base, title: '😀'.repeat(201) }), 21, 'label_invalid', 'label.title');
  assert.equal((await run(await L({ ...base, title: '😀'.repeat(200) }))).integrity, 'intact');
  await expectFail(await L({ ...base, submitted_by: 'x'.repeat(101) }), 21, 'label_invalid', 'label.submitted_by');
  await expectFail(await L({ ...base, title: 'a‮b' }), 21, 'label_invalid', 'label.title');
  await expectFail(await L({ ...base, links: ['javascript:alert(1)'] }), 21, 'label_invalid', 'label.links');
  await expectFail(await L({ ...base, links: ['https://x.example/<script>'] }), 21, 'label_invalid', 'label.links');
  await expectFail(await L({ ...base, links: ["https://x.example/'"] }), 21, 'label_invalid', 'label.links');
  await expectFail(await L({ ...base, links: ['https://'] }), 21, 'label_invalid', 'label.links');
  await expectFail(await L({ ...base, links: ['https://é.example'] }), 21, 'label_invalid', 'label.links');
  await expectFail(await L({ ...base, links: ['https://' + 'a'.repeat(501)] }), 21, 'label_invalid', 'label.links');
  assert.equal((await run(await L({ ...base, links: ['https://' + 'a'.repeat(500)] }))).integrity, 'intact');
  await expectFail(await L({ ...base, links: Array(11).fill('https://a.example') }), 21, 'label_invalid', 'label.links');
  await expectFail(await L({ ...base, links: [5] }), 21, 'label_invalid', 'label.links');
  await expectFail(await L({ ...base, links: 'https://a.example' }), 21, 'label_invalid', 'label.links');
});

// ---- precedence and the claim row ----

test('precedence: three corruptions report the first in the fixed order', async () => {
  const outer = await makeReceipt({
    attempts: [{ score: sc(1, 1) }, { score: sc(1, 2) }],
    label: { title: ' bad', submitted_by: 'S', links: [] },
    editLine: (l, i) => { if (i === 1) l.prev_sha256 = 'e'.repeat(64); },
    editOuter: (o) => { o.attempts[0].score_artifact = encodeBase64(enc('{"score":9}')); },
  });
  await expectFail(outer, 12, 'edited', 'prev_sha256');
});

test('claim row: exported claim differs from the recomputed one', async () => {
  const outer = await makeReceipt({ attempts: [{ score: sc(1, 2) }, { score: sc(1, 4) }] });
  outer.claim = outer.claim.replace(/^0\.500/, '0.900');
  const r = await run(outer);
  assert.equal(r.integrity, 'intact');
  assert.equal(r.claim, 'mismatch');
  assert.deepEqual(r.claim_fields, ['best']);
  const none = await run(await makeReceipt({ claim: null }));
  assert.equal(none.claim, 'no_claim');
  const grammar = await run(await makeReceipt({ claim: 'best of everything' }));
  assert.equal(grammar.claim, 'not_a_claim');
  assert.equal(grammar.integrity, 'intact');
});

test('claim row: plans-in-repo count is never compared', async () => {
  const outer = await makeReceipt();
  outer.claim = outer.claim.replace(/of 7 in repo/, 'of 123 in repo');
  assert.equal((await run(outer)).claim, 'match');
});

test('verifier never throws on arbitrary prefixes of a valid file', async () => {
  const b = toBytes(await makeReceipt({ attempts: [{ score: sc(1, 1) }, { score: null }] }));
  for (let n = 0; n < b.length; n += 97) {
    const r = await verifyReceiptBytes(b.subarray(0, n));
    assert.equal(r.integrity, 'broken');
  }
  assert.ok(ARGV.length > 0);
});
