// TallyLock receipt file v1 verifier: integrity stages 1 to 21 in the fixed spec order
// (stage 18 checks outputs since 1B), completeness wording, the import row (step 2), the claim row and the proof rows.
// verifyReceiptBytes(Uint8Array, opts) -> Promise<result> works in Node 22 and browsers.

import { parseStrict, JsonError } from './strict-json.js';
import { parseCanonicalCore, isObj, isInt, isStr, hasExactKeys } from './canonical.js';
import { canonicalBase64Length, decodeCanonicalBase64 } from './base64.js';
import { sha256Hex } from './sha256.js';
import { isTextField } from './text.js';
import { validateManifest, validateResult, bindRecords, isAggregate, OUTCOMES, DIGEST, utf8Compare } from './protocol.js';
import { tally, compareClaimSet, formatThousandths } from './claim.js';
import { importRow } from './imports.js';
import { canRederive, rederive, differs } from './reimport.js';
import { checkProofs } from './proofs.js';

const MiB = 1024 * 1024;
export const LIMITS = {
  file: 16 * MiB,
  core: 8 * MiB,
  scoreArtifact: MiB,
  ots: 16 * MiB,
  tsr: 128 * 1024,
  tsrCount: 8,
};

export const CLAIM_PLANS_LINE = 'Number of plans in the repository: not checkable from one file.';
export const TIME_NOTE =
  'No timestamp proof was checked here. A file whose hashes agree does not show when it was made, ' +
  'or that it was not rebuilt from scratch. That needs a timestamp proof on the latest head, or a digest you got earlier.';

const TOP_KEYS = ['format', 'plan_id', 'plan', 'ledger', 'attempts', 'heads', 'claim', 'label'];
const LINE_KEYS = ['format', 'plan_id', 'seq', 'attempt_id', 'receipt_id', 'outcome', 'exit_code', 'duration_ms',
  'score', 'argv', 'prev_sha256'];
const ITEM_KEYS = ['attempt_id', 'result', 'records', 'score_artifact', 'outputs'];
const LINE_FORMATS = ['tallylock.ledger-entry.v1', 'tallylock.ledger-recovered-entry.v1'];
const RECOVERED = 'tallylock.ledger-recovered-entry.v1';
const RUN_ID = /^run-[1-9][0-9]{0,4}$/;
const HEX64 = DIGEST;
const LINK = /^https?:\/\/[\x21\x23-\x26\x28-\x3b\x3d\x3f-\x7e]{1,500}$/;

class Fail {
  constructor(stage, reason, field = null, seq = null, detail = null) {
    Object.assign(this, { stage, reason, field, seq, detail });
  }
}

const fail = (stage, reason, field = null, seq = null, detail = null) => {
  throw new Fail(stage, reason, field, seq, detail);
};

export const exitCodeFor = (reason) => (reason === null ? 0 : reason === 'unsupported' || reason === 'too_large' ? 4 : 2);

const isArgv = (v) => Array.isArray(v) && v.length > 0 && v.every((x) => isStr(x) && x.length > 0);
const sameArgv = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
const sameScore = (a, b) =>
  a === null || b === null ? a === b : a.numerator === b.numerator && a.denominator === b.denominator;
const isNonNegInt = (v) => isInt(v) && v >= 0;

// Ledger-line field table. attempt_id is checked by pattern only here.
function lineTypeError(line, planId) {
  if (!isObj(line) || !hasExactKeys(line, LINE_KEYS)) return 'line';
  if (!LINE_FORMATS.includes(line.format)) return 'format';
  if (line.plan_id !== planId) return 'plan_id';
  if (!isInt(line.seq) || line.seq < 1) return 'seq';
  if (!isStr(line.attempt_id) || !RUN_ID.test(line.attempt_id)) return 'attempt_id';
  if (!isStr(line.receipt_id) || !HEX64.test(line.receipt_id)) return 'receipt_id';
  if (!OUTCOMES.includes(line.outcome)) return 'outcome';
  if (!isInt(line.exit_code)) return 'exit_code';
  if (!isNonNegInt(line.duration_ms)) return 'duration_ms';
  if (!(line.score === null || isAggregate(line.score))) return 'score';
  if (!isArgv(line.argv)) return 'argv';
  if (!(line.prev_sha256 === null || (isStr(line.prev_sha256) && HEX64.test(line.prev_sha256)))) return 'prev_sha256';
  return null;
}

function planTableError(manifest) {
  const tp = manifest.metadata.tallylock_plan;
  if (!isObj(tp)) return 'tallylock_plan';
  if (tp.format !== 'tallylock.plan.v1') return 'tallylock_plan.format';
  if (!isInt(tp.plan_number) || tp.plan_number < 1) return 'tallylock_plan.plan_number';
  if (!isInt(tp.max_attempts) || tp.max_attempts < 1 || tp.max_attempts > 10000) return 'tallylock_plan.max_attempts';
  if (!isArgv(tp.argv)) return 'tallylock_plan.argv';
  return null;
}

function attemptTableError(result) {
  const ta = result.metadata.tallylock_attempt;
  if (!isObj(ta)) return 'tallylock_attempt';
  if (ta.format !== 'tallylock.attempt.v1') return 'tallylock_attempt.format';
  if (!isInt(ta.exit_code)) return 'tallylock_attempt.exit_code';
  if (!isNonNegInt(ta.duration_ms)) return 'tallylock_attempt.duration_ms';
  if (!(ta.score === null || isAggregate(ta.score))) return 'tallylock_attempt.score';
  if (!isArgv(ta.argv)) return 'tallylock_attempt.argv';
  return null;
}

function headError(h, M, seen) {
  if (!isObj(h) || !hasExactKeys(h, ['seq', 'ots', 'tsr'])) return 'head';
  if (!isInt(h.seq) || h.seq < 1 || h.seq > M) return 'seq';
  if (seen.has(h.seq)) return 'seq';
  seen.add(h.seq);
  if (h.ots !== null) {
    if (!isStr(h.ots)) return 'ots';
    const n = canonicalBase64Length(h.ots);
    if (n < 0) return 'ots';
    if (n > LIMITS.ots) return 'ots';
  }
  if (!Array.isArray(h.tsr) || h.tsr.length > LIMITS.tsrCount) return 'tsr';
  for (const t of h.tsr) {
    if (!isStr(t)) return 'tsr';
    const n = canonicalBase64Length(t);
    if (n < 0) return 'tsr';
    if (n > LIMITS.tsr) return 'tsr';
  }
  if (h.ots === null && h.tsr.length === 0) return 'head';
  return null;
}

function labelError(label) {
  if (!hasExactKeys(label, ['title', 'submitted_by', 'links'])) return 'label';
  if (!isTextField(label.title, 1, 200)) return 'title';
  if (!isTextField(label.submitted_by, 1, 100)) return 'submitted_by';
  if (!Array.isArray(label.links) || label.links.length > 10) return 'links';
  for (const l of label.links) if (!isStr(l) || !LINK.test(l)) return 'links';
  return null;
}

// progress(part): how much of the check is done, from 0 to 1, for the page.
async function checkIntegrity(bytes, st, progress) {
  // Stage 1: raw size only.
  if (bytes.length > LIMITS.file) fail(1, 'too_large', 'file', null, `${bytes.length} bytes`);

  // Stage 2: strict JSON.
  let top;
  try {
    top = parseStrict(bytes);
  } catch (e) {
    if (e instanceof JsonError) fail(2, 'malformed', 'file', null, e.message);
    throw e;
  }

  // Stage 3: shallow top-level shape.
  if (!isObj(top)) fail(3, 'malformed', 'file');
  if (!hasExactKeys(top, TOP_KEYS)) fail(3, 'malformed', 'file', null, 'top-level fields');
  const kinds = {
    format: isStr, plan_id: isStr, plan: isStr, ledger: Array.isArray, attempts: Array.isArray,
    heads: Array.isArray, claim: (v) => v === null || isStr(v), label: isObj,
  };
  for (const k of TOP_KEYS) if (!kinds[k](top[k])) fail(3, 'malformed', k);

  // Stage 4.
  if (top.format !== 'tallylock.receipt-file.v1') fail(4, 'malformed', 'format');
  if (!HEX64.test(top.plan_id)) fail(4, 'malformed', 'plan_id');
  const planId = top.plan_id;
  st.planId = planId;

  // Stage 5: the plan core.
  const planCore = parseCanonicalCore(top.plan, LIMITS.core);
  if (!planCore.ok) fail(5, 'plan_invalid', 'plan', null, planCore.error);
  if ((await sha256Hex(planCore.bytes)) !== planId) fail(5, 'plan_invalid', 'plan_id', null, 'sha256(plan) differs');
  const manifest = planCore.value;
  const mErr = validateManifest(manifest);
  if (mErr) fail(5, 'plan_invalid', `plan.${mErr}`);
  const tErr = planTableError(manifest);
  if (tErr) fail(5, 'plan_invalid', tErr);
  st.manifest = manifest;
  const tp = manifest.metadata.tallylock_plan;

  // Stage 6: scope.
  if (manifest.profile !== 'artifacts-v1' || manifest.scorer.profile !== 'recorded-only-v1') {
    fail(6, 'unsupported', 'plan.profile', null, `${manifest.profile} with ${manifest.scorer.profile}`);
  }

  // Stage 7: the attempt array is the authority.
  const N = manifest.attempts.length;
  for (let i = 0; i < N; i++) {
    if (manifest.attempts[i].id !== `run-${i + 1}`) fail(7, 'plan_invalid', 'plan.attempts', null, manifest.attempts[i].id);
  }
  if (tp.max_attempts !== N) fail(7, 'plan_invalid', 'tallylock_plan.max_attempts');
  st.N = N;

  // Stage 8: ledger strings, canonical form and line types.
  const ledger = top.ledger;
  if (ledger.length === 0) fail(8, 'malformed', 'ledger', null, 'empty');
  const lines = [];
  for (let i = 0; i < ledger.length; i++) {
    const text = ledger[i];
    if (!isStr(text)) fail(8, 'malformed', 'ledger', i + 1, 'not a string');
    const core = parseCanonicalCore(text);
    if (!core.ok) fail(8, 'malformed', 'ledger', i + 1, core.error);
    const err = lineTypeError(core.value, planId);
    if (err) fail(8, 'malformed', `ledger.${err}`, i + 1);
    lines.push({ value: core.value, bytes: core.bytes });
  }
  const M = lines.length;

  // Stage 9: duplicated seq.
  const seen = new Set();
  for (const l of lines) {
    if (seen.has(l.value.seq)) fail(9, 'duplicated', 'seq', l.value.seq);
    seen.add(l.value.seq);
  }
  // Stage 10: the seq set is exactly 1..M.
  for (let k = 1; k <= M; k++) if (!seen.has(k)) fail(10, 'removed', 'seq', k);
  // Stage 11: ascending order.
  for (let i = 0; i < M; i++) if (lines[i].value.seq !== i + 1) fail(11, 'reordered', 'seq', lines[i].value.seq);
  // Stage 12: chain and attempt IDs.
  const lineHash = [];
  for (let i = 0; i < M; i++) {
    const v = lines[i].value;
    const expectPrev = i === 0 ? null : lineHash[i - 1];
    if (v.prev_sha256 !== expectPrev) fail(12, 'edited', 'prev_sha256', v.seq);
    if (v.attempt_id !== `run-${v.seq}`) fail(12, 'edited', 'attempt_id', v.seq);
    lineHash.push(await sha256Hex(lines[i].bytes));
  }
  // Stage 13.
  if (M > N) fail(13, 'too_many', 'ledger', null, `${M} lines for ${N} attempts`);
  st.M = M;
  st.lines = lines.map((l) => l.value);
  st.headHex = lineHash[M - 1];
  st.lineHashes = lineHash;
  progress(0.2);

  // Stage 14: attempts[] shape.
  const items = top.attempts;
  if (items.length !== M) fail(14, 'malformed', 'attempts', null, `${items.length} items for ${M} lines`);
  const itemKinds = {
    attempt_id: isStr, result: isStr, records: isStr,
    score_artifact: (v) => v === null || isStr(v), outputs: (v) => v === null || isObj(v),
  };
  for (let i = 0; i < M; i++) {
    const it = items[i];
    if (!isObj(it) || !hasExactKeys(it, ITEM_KEYS)) fail(14, 'malformed', 'attempts', i + 1);
    for (const k of ITEM_KEYS) if (!itemKinds[k](it[k])) fail(14, 'malformed', `attempts.${k}`, i + 1);
    if (it.attempt_id !== st.lines[i].attempt_id) fail(14, 'malformed', 'attempts.attempt_id', i + 1);
  }

  // Stage 15: results, records binding and the tallylock_attempt table.
  const results = [];
  for (let i = 0; i < M; i++) {
    const seq = i + 1;
    const core = parseCanonicalCore(items[i].result, LIMITS.core);
    if (!core.ok) fail(15, 'receipt_invalid', 'result', seq, core.error);
    const r = core.value;
    const rErr = validateResult(r, manifest, planId);
    if (rErr) fail(15, 'receipt_invalid', `result.${rErr}`, seq);
    const bErr = await bindRecords(items[i].records, r, planId);
    if (bErr) fail(15, 'receipt_invalid', bErr, seq);
    const aErr = attemptTableError(r);
    if (aErr) fail(15, 'receipt_invalid', aErr, seq);
    results.push({ value: r, bytes: core.bytes });
    progress(0.2 + (0.3 * seq) / M);
  }
  st.results = results.map((r) => r.value);

  // Stage 16: comparisons protocol validation does not do.
  for (let i = 0; i < M; i++) {
    const seq = i + 1;
    const line = st.lines[i];
    const r = results[i].value;
    const ta = r.metadata.tallylock_attempt;
    if ((await sha256Hex(results[i].bytes)) !== line.receipt_id) fail(16, 'edited', 'receipt_id', seq);
    if (r.attempt_id !== line.attempt_id) fail(16, 'edited', 'attempt_id', seq);
    if (r.outcome !== line.outcome) fail(16, 'edited', 'outcome', seq);
    if (ta.exit_code !== line.exit_code) fail(16, 'edited', 'tallylock_attempt.exit_code', seq);
    if (ta.duration_ms !== line.duration_ms) fail(16, 'edited', 'tallylock_attempt.duration_ms', seq);
    if (!sameScore(ta.score, line.score)) fail(16, 'edited', 'tallylock_attempt.score', seq);
    if (!sameArgv(ta.argv, line.argv)) fail(16, 'edited', 'tallylock_attempt.argv', seq);
    const agg = r.score === null ? null : r.score.aggregate;
    if (!sameScore(agg, line.score)) fail(16, 'edited', 'score.aggregate', seq);
    if (!sameArgv(line.argv, tp.argv)) fail(16, 'edited', 'argv', seq, 'differs from the plan argv');
  }

  // Stage 17: score artifacts.
  st.artifacts = [];
  for (let i = 0; i < M; i++) {
    const seq = i + 1;
    const sa = items[i].score_artifact;
    const score = results[i].value.score;
    let decoded = null;
    if (sa !== null) {
      const n = canonicalBase64Length(sa);
      if (n < 0) fail(17, 'artifact_mismatch', 'score_artifact', seq, 'not canonical base64');
      if (n > LIMITS.scoreArtifact) fail(17, 'artifact_mismatch', 'score_artifact', seq, 'over 1 MiB');
      decoded = decodeCanonicalBase64(sa);
    }
    if ((sa === null) !== (score === null)) fail(17, 'artifact_mismatch', 'score_artifact', seq, 'null does not match result.score');
    if (decoded !== null) {
      if ((await sha256Hex(decoded)) !== score.sha256) fail(17, 'artifact_mismatch', 'score_artifact', seq, 'sha256');
      if (decoded.length !== score.bytes) fail(17, 'artifact_mismatch', 'score_artifact', seq, 'bytes');
    }
    st.artifacts.push(decoded);
    progress(0.5 + (0.1 * seq) / M);
  }

  // Stage 18: outputs, when present, hold exactly the non-score inventory paths with matching bytes.
  for (let i = 0; i < M; i++) {
    const seq = i + 1;
    const o = items[i].outputs;
    if (o === null) continue;
    const r = results[i].value;
    const expected = outputPaths(r);
    if (Object.keys(o).length !== expected.length || !expected.every((p) => Object.hasOwn(o, p))) {
      fail(18, 'artifact_mismatch', 'outputs', seq, 'the output paths differ from the inventory');
    }
    for (const p of expected) {
      const bytes = isStr(o[p]) ? decodeCanonicalBase64(o[p]) : null;
      if (bytes === null) fail(18, 'artifact_mismatch', 'outputs', seq, `${p}: not canonical base64`);
      if (bytes.length !== r.inventory[p].bytes) fail(18, 'artifact_mismatch', 'outputs', seq, `${p}: bytes`);
      if ((await sha256Hex(bytes)) !== r.inventory[p].sha256) fail(18, 'artifact_mismatch', 'outputs', seq, `${p}: sha256`);
    }
    progress(0.6 + (0.1 * seq) / M);
  }
  st.outputs = items.map((it) => it.outputs !== null);
  st.outputFiles = items.map((it) => it.outputs);

  // Stage 19: heads, structural only.
  const headSeqs = new Set();
  for (const h of top.heads) {
    const err = headError(h, M, headSeqs);
    if (err) fail(19, 'head_invalid', `heads.${err}`, isObj(h) && isInt(h.seq) ? h.seq : null);
  }
  st.heads = top.heads;

  // Stage 20: claim field row only.
  if (top.claim !== null && !isTextField(top.claim, 1, 1000)) fail(20, 'malformed', 'claim');
  st.claim = top.claim;

  // Stage 21: label.
  const lErr = labelError(top.label);
  if (lErr) fail(21, 'label_invalid', `label.${lErr}`);
  st.label = top.label;
}

// 5.1: the output paths of one result, in UTF-8 byte order.
const outputPaths = (r) => Object.keys(r.inventory).filter((p) => r.score === null || p !== r.score.path).sort(utf8Compare);

export function completenessText(M, N) {
  return M < N
    ? `This file holds ${M} of the ${N} attempts this plan allows. It cannot rule out later attempts left out of the file.`
    : `This file holds all ${N} attempts this plan allows. Runs made outside TallyLock can never be ruled out.`;
}

function integrityText(f) {
  if (f === null) return 'intact';
  const where = [f.seq !== null ? `seq ${f.seq}` : null, f.field].filter((x) => x !== null).join(', ');
  const word = exitCodeFor(f.reason) === 4 ? 'unsupported' : 'broken';
  return `${word}: ${f.reason}${where ? ` at ${where}` : ''}`;
}

function buildResult(st, f, row = null) {
  const out = {
    integrity: f === null ? 'intact' : exitCodeFor(f.reason) === 4 ? 'unsupported' : 'broken',
    reason: f === null ? null : f.reason,
    exit_code: exitCodeFor(f === null ? null : f.reason),
    stage: f === null ? null : f.stage,
    seq: f === null ? null : f.seq,
    field: f === null ? null : f.field,
    detail: f === null ? null : f.detail,
    integrity_text: integrityText(f),
    claim: null,
    claim_fields: [],
    claim_segments: [],
    claim_recomputed: null,
    claim_text: null,
    claim_plans_line: CLAIM_PLANS_LINE,
    completeness: null,
    attempts_in_file: null,
    max_attempts: null,
    recovered: [],
    attempts: [],
    plan: null,
    heads: [],
    label: null,
    proofs: null,
    artifacts: null,
    output_line: null,
    time_note: TIME_NOTE,
    import: null,
    lock: null,
    identical_case_results: [],
    evidence: null,
    reimport: null,
  };
  if (f !== null) return out;

  const { manifest, lines, results, M, N, planId } = st;
  const tp = manifest.metadata.tallylock_plan;
  out.attempts_in_file = M;
  out.max_attempts = N;
  out.completeness = completenessText(M, N);
  out.recovered = lines.filter((l) => l.format === RECOVERED).map((l) => l.seq);
  out.attempts = lines.map((l, i) => {
    const r = results[i];
    const scorePath = r.score === null ? null : r.score.path;
    return {
      seq: l.seq,
      attempt_id: l.attempt_id,
      outcome: l.outcome,
      exit_code: l.exit_code,
      duration_ms: l.duration_ms,
      score: l.score === null ? null : `${l.score.numerator}/${l.score.denominator}`,
      recovered: l.format === RECOVERED,
      artifacts: Object.keys(r.inventory).map((p) => ({
        path: p,
        status: p === scorePath || st.outputs[i] ? 'checked' : 'committed, bytes not included',
      })),
    };
  });
  // Without a prototype, a field named __proto__ is a field like any other.
  const extra = Object.create(null);
  for (const k of Object.keys(tp)) {
    if (!['format', 'plan_number', 'max_attempts', 'argv'].includes(k) && !(k === 'lock' && row.lock)) extra[k] = tp[k];
  }
  out.plan = {
    name: manifest.name,
    plan_id: planId,
    plan_number: tp.plan_number,
    max_attempts: tp.max_attempts,
    argv: tp.argv.slice(),
    model: { id: manifest.model.id, evidence: manifest.model.evidence, sha256: manifest.model.sha256 },
    dataset: { name: manifest.dataset.name, sha256: manifest.dataset.sha256 },
    plan_fields: extra,
  };
  const other = results.map((r) => outputPaths(r).length);
  const n = other.reduce((a, b) => a + b, 0);
  const k = other.reduce((a, b, i) => a + (st.outputs[i] ? b : 0), 0);
  out.artifacts = {
    score: 'checked',
    other: k === n ? 'checked' : k === 0 ? 'committed, bytes not included' : `${k} of ${n} checked; the rest committed, bytes not included`,
    other_count: n,
    other_checked: k,
  };
  out.output_line = `Output bytes: ${k} of ${n} output files are in this file and match their hashes.`;
  out.heads = st.heads.map((h) => ({ seq: h.seq, ots: h.ots !== null, tsr: h.tsr.length }));
  out.label = { title: st.label.title, submitted_by: st.label.submitted_by, links: st.label.links.slice() };

  const computed = tally(lines);
  out.claim_recomputed = {
    best: formatThousandths(computed.best),
    runs: computed.runs,
    mean: formatThousandths(computed.mean),
    half_width: computed.half === null ? null : formatThousandths(computed.half),
    completed: computed.completed,
    failed: computed.failed,
    unscored: computed.unscored,
    plan: planId.slice(0, 8),
    plan_number: tp.plan_number,
    ledger: st.headHex.slice(0, 8),
  };
  out.claim_text = st.claim;
  out.import = { state: row.state, reason: row.reason, seq: row.seq, field: row.field };
  out.identical_case_results = row.identical;
  const L = row.lock;
  // For the comparison of two receipts (noise.js): never shown and never part of a report.
  out.evidence = { plan_id: planId, lock: L, runs: row.results, line_hashes: st.lineHashes };
  if (L) {
    out.lock = { name: L.set.name, case_count: L.set.case_count, tool_ref: L.set.tool_ref, content_sha256: L.set.content_sha256, lock8: row.lock8, profile: L.profile };
  }
  const cmp = compareClaimSet(st.claim, {
    computed, lock: L, lock8: row.lock8, rule8: row.rule8, crs: row.results.map((x) => x.cr),
    planId, headHex: st.headHex, planNumber: tp.plan_number, inconsistent: row.state === 'inconsistent',
  });
  out.claim = cmp.status;
  out.claim_fields = cmp.fields;
  out.claim_segments = cmp.segments;
  // Same as `tallylock check`: an intact file whose claim is wrong or not a claim line exits 3.
  if (cmp.status === 'mismatch' || cmp.status === 'not_a_claim') out.exit_code = 3;
  // 5.3: an inconsistent import row exits 2, before the claim row.
  if (row.state === 'inconsistent') out.exit_code = 2;
  return out;
}

// opts: {roots, online, blocksOnTop, table} for the proof rows (see proofs.js). The page passes
// only `online`, after the button is pressed, and `progress`.
export async function verifyReceiptBytes(input, opts = {}) {
  const bytes = input instanceof Uint8Array ? input : new Uint8Array(input);
  const st = {};
  const progress = opts.progress ?? (() => {});
  try {
    await checkIntegrity(bytes, st, progress);
  } catch (e) {
    if (e instanceof Fail) return buildResult(st, e);
    throw e;
  }
  progress(0.7);
  const row = await importRow(st);
  const out = buildResult(st, null, row);
  // 0.3 P-5: derived again here for the profiles this page can read; it never changes the exit code,
  // which is that of `tallylock verify` without --reimport.
  if (row.state === 'consistent' && canRederive(row.lock.profile)) {
    out.reimport = await rederive(row.lock, row.results.map((r) => ({ ...r, outputs: st.outputFiles[r.seq - 1] })));
  }
  progress(0.8);
  out.proofs = await checkProofs(st, out.exit_code, opts);
  // 5.3 precedence: an inconsistent import row (2) comes before the Bitcoin and budget rows.
  if (out.import.state === 'inconsistent') out.proofs.code = 2;
  if (out.proofs.consistency) out.time_note = out.proofs.consistency;
  return out;
}

const pick = (o, keys) => Object.fromEntries(keys.map((k) => [k, o[k] ?? null]));

// Part 8.1: the proof fields vectors compare, in the shape of expected.json `proofs`. A row that
// was not reached (integrity failed, or a mismatch ended the check) has no tokens or heads.
export function proofsExpected(result) {
  const p = result.proofs ?? { code: result.exit_code, time: { state: 'not_checked' }, bitcoin: { state: 'not_checked' } };
  const tokens = (p.time.tokens ?? []).map((t) => pick(t, ['seq', 'state', 'time', 'signer', 'root_sha256', 'reason']));
  const heads = (p.bitcoin.heads ?? []).map((h) => pick(h, ['seq', 'state', 'height', 'confirmations', 'time']));
  return {
    code: p.code,
    time: { ...pick(p.time, ['state', 'seq']), tokens },
    bitcoin: { ...pick(p.bitcoin, ['state', 'seq', 'checked_against']), heads, providers: p.bitcoin.providers ?? null },
    proof_mismatch_kind: p.proof_mismatch_kind ?? null,
    proof_mismatch_seq: p.proof_mismatch_seq ?? null,
    artifacts: result.artifacts,
  };
}

// The single place that maps a result to the corpus expected.json names.
export function toExpected(result) {
  return {
    integrity: result.integrity,
    reason: result.reason,
    stage: result.stage,
    exit_code: result.exit_code,
    claim: result.claim,
    // One classic line keeps the 1A field names; any other claim lists {segment, field} objects.
    claim_fields: result.claim_segments.length === 1 && result.claim_segments[0].type === 'classic' ? result.claim_fields
      : result.claim_segments.flatMap((s) => s.fields.map((field) => ({ segment: s.segment, field }))),
    completeness: result.completeness,
    attempts_in_file: result.attempts_in_file,
    max_attempts: result.max_attempts,
    recovered: result.recovered,
    seq: result.seq,
    field: result.field,
    proofs: proofsExpected(result),
    import: result.import === null ? null : result.import.state.replaceAll(' ', '_'),
    import_reason: result.import === null ? null : result.import.reason,
    import_seq: result.import === null ? null : result.import.seq,
    import_field: result.import === null ? null : result.import.field,
    claim_segments: result.claim_segments,
    identical_case_results: result.identical_case_results,
    // `tallylock verify --reimport`, for the profiles this page derives again.
    ...(result.reimport === null ? {} : {
      reimport: result.reimport.map(({ seq, state }) => ({ seq, state })),
      reimport_exit_code: differs(result.reimport) ? 2 : result.exit_code,
    }),
  };
}
