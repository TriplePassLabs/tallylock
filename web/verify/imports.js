// Step 2 import row (5.1): the lock table (1.3), the case-results shape (1.4), checks I1 to I8
// in seq order, and identical_case_results (5.3). Imported values are recorded, never checked.

import { parseCanonicalCore, canonicalize, isObj, isInt, isStr, hasExactKeys } from './canonical.js';
import { decodeUtf8Strict, utf8Encode, JsonError } from './strict-json.js';
import { passesTextRule, scalarLength } from './text.js';
import { DIGEST, utf8Compare } from './protocol.js';
import { sha256Hex } from './sha256.js';

// Profile: [tool, sources, label conditions, matcher fields, cost.basis, cost.scope] (1.3 summary).
export const PROFILES = {
  'phoenix-experiment-v1': ['Phoenix', 'any human automated', 1, 'span_name attribute event_name', 'tool_docs lock_declared', 'task task_and_eval'],
  'langsmith-runs-v1': ['LangSmith', 'any human automated', 1, 'span_name tag metadata', 'tool_docs lock_declared', 'task'],
  'braintrust-events-v1': ['Braintrust', 'any human automated', 0, 'span_name span_type tag metadata', 'tool_docs lock_declared', 'task task_and_eval'],
  'deepeval-test-run-v1': ['DeepEval', 'any automated', 0, 'tag metadata', 'lock_declared', 'task task_and_eval'],
  'otlp-json-v1': ['OpenTelemetry', 'any', 1, 'span_name attribute event_name', 'lock_declared', 'task'],
  // 0.3 (V0.3_IMPORT_PROFILES.md, 1.1)
  'cases-jsonl-v1': ['cases JSONL', 'any', 0, 'event_name tag metadata', 'tool_docs lock_declared', 'task task_and_eval'],
  'inspect-log-v1': ['Inspect AI', 'any human automated', 1, 'event_name attribute metadata', 'tool_docs lock_declared', 'task_and_eval'],
  'promptfoo-results-v1': ['promptfoo', 'any human automated', 0, 'metadata', 'tool_docs lock_declared', 'task'],
  // 0.3.6 (PROTOCOL.md, "The profile deepeval-test-run-v2")
  'deepeval-test-run-v2': ['DeepEval', 'any automated', 0, 'tag metadata', 'lock_declared', 'task task_and_eval'],
};
// I8: the tools that give each run its own ID, so one run_ref twice is one run twice.
const RUN_IDS = ['langsmith-runs-v1', 'braintrust-events-v1', 'inspect-log-v1', 'promptfoo-results-v1'];
const isProfile = (v) => isStr(v) && Object.hasOwn(PROFILES, v);
const oneOf = (list, v) => isStr(v) && list.split(' ').includes(v);
const keys = (o, k) => isObj(o) && hasExactKeys(o, k.split(' '));
// Text (1A): the text rule and no leading or trailing space (Build note 7).
const text = (v, max) => isStr(v) && scalarLength(v) >= 1 && scalarLength(v) <= max && passesTextRule(v) && v[0] !== ' ' && !v.endsWith(' ');
const str = (v) => isStr(v) && scalarLength(v) >= 1 && scalarLength(v) <= 200;
export const nText = (v, max) => v === null || text(v, max);
const between = (a, lo, hi, ok) => Array.isArray(a) && a.length >= lo && a.length <= hi && a.every(ok);
const byteLen = (v, lo, hi) => isStr(v) && utf8Encode(v).length >= lo && utf8Encode(v).length <= hi;
const DEC = /^-?(0|[1-9][0-9]{0,15})(\.[0-9]{0,17}[1-9])?$/;
const COST = /^(0|[1-9][0-9]{0,8})(\.[0-9]{0,17}[1-9])?$/;
const isDec = (v, signed) => isStr(v) && DEC.test(v) && (signed ? v !== '-0' : v[0] !== '-');
// An unsigned decimal string at most k (a BigInt); a fraction part is never zero.
const atMost = (v, k) => isDec(v) && (BigInt(v.split('.')[0]) < k || v === String(k));
export const isCaseId = (v) => byteLen(v, 1, 128) && text(v, 128);

// I1: the closed lock table with its profile's Supports line. Returns the failing field or null.
export function lockError(L) {
  if (!keys(L, 'format profile set pass_rule cost interventions options tolerance')) return 'lock';
  if (L.format !== 'tallylock.lock.v1') return 'format';
  if (!isProfile(L.profile)) return 'profile';
  const [, sources, labels, matchers, bases, scopes] = PROFILES[L.profile];
  const s = L.set;
  if (!keys(s, 'name tool_ref content_sha256 case_count case_ids')) return 'set';
  if (!text(s.name, 200)) return 'set.name';
  if (!nText(s.tool_ref, 256)) return 'set.tool_ref';
  if (!(s.content_sha256 === null || (isStr(s.content_sha256) && DIGEST.test(s.content_sha256)))) return 'set.content_sha256';
  if (!isInt(s.case_count) || s.case_count < 1 || s.case_count > 10000) return 'set.case_count';
  if (!between(s.case_ids, s.case_count, s.case_count, (id, i, a) => isCaseId(id) && (i === 0 || utf8Compare(a[i - 1], id) < 0))) return 'set.case_ids';
  // Build note 17: the deepest object member on the failing path, named by the array for anything inside one.
  const conds = L.pass_rule;
  if (!keys(conds, 'conditions')) return 'pass_rule';
  if (!between(conds.conditions, 1, 16, (c) => {
    const label = isObj(c) && Object.hasOwn(c, 'label_in');
    if (!keys(c, label ? 'name source label_in' : 'name source test value') || !text(c.name, 200) || !oneOf(sources, c.source)) return false;
    return label ? labels && between(c.label_in, 1, 32, (x, i, a) => str(x) && a.indexOf(x) === i)
      : oneOf('>= > <= < ==', c.test) && isDec(c.value, true);
  })) return 'pass_rule.conditions';
  const c = L.cost;
  if (c !== null) {
    if (!keys(c, 'currency basis scope')) return 'cost';
    if (c.currency !== 'USD') return 'cost.currency';
    if (!oneOf(bases, c.basis)) return 'cost.basis';
    if (!oneOf(scopes, c.scope)) return 'cost.scope';
  }
  const v = L.interventions;
  if (v !== null && !keys(v, 'matchers')) return 'interventions';
  if (v !== null && !between(v.matchers, 1, 16, (m) => isObj(m) && oneOf(matchers, m.field)
    && keys(m, ['attribute', 'metadata'].includes(m.field) ? 'field key equals' : 'field equals')
    && str(m.equals) && (m.field === 'attribute' || m.field === 'metadata' ? str(m.key) : true))) return 'interventions.matchers';
  const o = L.options;
  if (L.profile === 'otlp-json-v1') {
    if (!keys(o, 'case_id_attribute cost_attribute')) return 'options';
    if (!byteLen(o.case_id_attribute, 1, 255)) return 'options.case_id_attribute';
    if (!(o.cost_attribute === null || byteLen(o.cost_attribute, 1, 255))) return 'options.cost_attribute';
  } else if (!isObj(o) || Object.keys(o).length !== 0) return 'options';
  const t = L.tolerance;
  if (!keys(t, 'pass_rate cost_per_finished_task intervention_rate')) return 'tolerance';
  if (!atMost(t.pass_rate, 1n)) return 'tolerance.pass_rate';
  if (!atMost(t.cost_per_finished_task, 1000n)) return 'tolerance.cost_per_finished_task';
  if (!atMost(t.intervention_rate, 1n)) return 'tolerance.intervention_rate';
  return null;
}

const CR_KEYS = 'format lock_sha256 profile importer source verdict error human cost interventions extra_rows tool_disagreements aggregate';
const CODES = 'task_error score_missing score_ambiguous metric_error score_not_numeric label_missing';
const count = (v) => isInt(v) && v >= 0;

// The most that the case results hold of DeepEval's metrics: different ones, characters of a name and of a threshold, and
// entries over all cases. Then the order of the metrics.
export const [METRICS_MAX, NAME_MAX, LIMIT_MAX, ENTRIES_MAX] = [64, 200, 40, 20000];
export const metricOrder = (a, b) => utf8Compare(a.name, b.name) || utf8Compare(a.threshold ?? '', b.threshold ?? '') || a.flaky - b.flaky;

// The part that only deepeval-test-run-v2 has: DeepEval's own verdict on each case, and its metrics.
function toolError({ tool: t, verdict, tool_disagreements: disagree }) {
  const K = verdict.length;
  if (!keys(t, 'success metrics case_metrics')) return 'tool';
  if (!between(t.success, K, K, (x, i) => x === null || (typeof x === 'boolean' && verdict[i] !== 'missing'))) return 'tool.success';
  if (disagree !== t.success.filter((x, i) => x !== null && x !== (verdict[i] === 'pass')).length) return 'tool_disagreements';
  if (t.metrics === null && t.case_metrics === null) return null;
  if (!between(t.metrics, 0, METRICS_MAX, (m, i, a) => keys(m, 'name threshold flaky') && isStr(m.name) && scalarLength(m.name) <= NAME_MAX
    && (m.threshold === null || (isStr(m.threshold) && m.threshold.length <= LIMIT_MAX && /^-?(0|[1-9][0-9]*)(\.[0-9]*[1-9])?$/.test(m.threshold)))
    && typeof m.flaky === 'boolean' && (i === 0 || metricOrder(a[i - 1], m) < 0))) return 'tool.metrics';
  if (!between(t.case_metrics, K, K, (own, k) => (verdict[k] === 'missing' ? own === null
    : between(own, 0, METRICS_MAX, (x, i) => count(x) && x < t.metrics.length && (i === 0 || own[i - 1] < x))))) return 'tool.case_metrics';
  return null;
}

// I3: the closed case-results shape for lock L. Returns the failing field or null.
function shapeError(cr, L) {
  const K = L.set.case_count;
  const col = (a, ok) => between(a, K, K, ok);
  const own = L.profile === 'deepeval-test-run-v2';
  if (!keys(cr, own ? `${CR_KEYS} tool` : CR_KEYS)) return 'case_results';
  if (cr.format !== 'tallylock.case-results.v1') return 'format';
  if (!isStr(cr.lock_sha256) || !DIGEST.test(cr.lock_sha256)) return 'lock_sha256';
  if (!isProfile(cr.profile)) return 'profile';
  if (!text(cr.importer, 200)) return 'importer';
  const s = cr.source;
  if (!keys(s, 'files declared ignored_keys')) return 'source';
  if (!between(s.files, 1, 2, (f) => keys(f, 'path sha256 bytes')
    && isStr(f.path) && f.path !== '' && isStr(f.sha256) && DIGEST.test(f.sha256) && count(f.bytes))) return 'source.files';
  const d = s.declared;
  if (!keys(d, 'tool_version run_ref dataset_ref') || ![d.tool_version, d.run_ref, d.dataset_ref].every((x) => nText(x, 256))) return 'source.declared';
  if (!between(s.ignored_keys, 0, 64, (x, i, a) => isStr(x) && (i === 0 || utf8Compare(a[i - 1], x) < 0))) return 'source.ignored_keys';
  if (!col(cr.verdict, (x) => oneOf('pass fail error missing', x))) return 'verdict';
  if (!col(cr.error, (x, i) => (cr.verdict[i] === 'error' ? oneOf(CODES, x) : x === null))) return 'error';
  if (!col(cr.human, (x) => x === true || x === false)) return 'human';
  if (L.cost === null ? cr.cost !== null : !col(cr.cost, (x) => x === null || isStr(x))) return 'cost';
  if (L.interventions === null ? cr.interventions !== null : !col(cr.interventions, (x) => x === null || (count(x) && x <= 1000000))) return 'interventions';
  if (!count(cr.extra_rows)) return 'extra_rows';
  if (!count(cr.tool_disagreements)) return 'tool_disagreements';
  if (!keys(cr.aggregate, 'numerator denominator') || !count(cr.aggregate.numerator) || !count(cr.aggregate.denominator)) return 'aggregate';
  return own ? toolError(cr) : null;
}

export const digestOf = async (v) => sha256Hex(utf8Encode(canonicalize(v)));

// 5.1 for an intact file. st: the verifier state, with st.artifacts the decoded score artifacts.
// Returns {state, reason, seq, field, lock, lock8, results: [{seq, cr}], identical}.
export async function importRow(st) {
  const row = { state: 'not an import plan', reason: null, seq: null, field: null, lock: null, lock8: null, rule8: null, results: [], identical: [] };
  const tp = st.manifest.metadata.tallylock_plan;
  if (!Object.hasOwn(tp, 'lock')) return row;
  const bad = (reason, seq, field) => ({ ...row, state: 'inconsistent', reason, seq, field, results: [] });
  const L = tp.lock;
  const lErr = lockError(L);
  if (lErr) return bad('lock_invalid', null, lErr === 'lock' ? 'lock' : `lock.${lErr}`);
  row.lock = L;
  const lockHex = await digestOf(L);
  row.lock8 = lockHex.slice(0, 8);
  row.rule8 = (await digestOf(L.interventions)).slice(0, 8);
  const K = L.set.case_count;
  const done = [];
  for (let i = 0; i < st.M; i++) {
    const seq = i + 1;
    const a = st.artifacts[i];
    if (st.lines[i].outcome !== 'completed') {
      if (a !== null) return bad('case_results_unexpected', seq, 'score_artifact');
      continue;
    }
    if (a === null) return bad('case_results_missing', seq, 'score_artifact');
    let core = { ok: false };
    try {
      core = parseCanonicalCore(decodeUtf8Strict(a));
    } catch (e) {
      if (!(e instanceof JsonError)) throw e;
    }
    const f = core.ok ? shapeError(core.value, L) : 'case_results';
    if (f) return bad('case_results_malformed', seq, f);
    const cr = core.value;
    if (cr.lock_sha256 !== lockHex) return bad('case_results_lock', seq, 'lock_sha256');
    if (cr.profile !== L.profile) return bad('case_results_lock', seq, 'profile');
    if (cr.aggregate.numerator !== cr.verdict.filter((x) => x === 'pass').length || cr.aggregate.denominator !== K) {
      return bad('case_results_aggregate', seq, 'aggregate');
    }
    if (cr.cost !== null && !cr.cost.every((x) => x === null || COST.test(x))) return bad('case_results_malformed', seq, 'cost');
    if (cr.interventions !== null && !cr.interventions.every((x, k) => (x === null) === (cr.verdict[k] === 'missing'))) {
      return bad('case_results_malformed', seq, 'interventions');
    }
    // I8: source.files equal the import-source inventory entries, in UTF-8 path order; no replayed export.
    const inv = Object.keys(st.results[i].inventory).filter((p) => st.results[i].inventory[p].role === 'import-source').sort(utf8Compare);
    const files = cr.source.files;
    if (inv.length !== files.length || files.some((x, k) => x.path !== inv[k]
      || x.sha256 !== st.results[i].inventory[inv[k]].sha256 || x.bytes !== st.results[i].inventory[inv[k]].bytes)) {
      return bad('case_results_source', seq, 'source.files');
    }
    const ref = RUN_IDS.includes(L.profile) ? cr.source.declared.run_ref : null;
    if (done.some((x) => x.cr.source.files[0].sha256 === files[0].sha256)) return bad('case_results_duplicate_source', seq, 'source.files');
    if (ref !== null && done.some((x) => x.ref === ref)) return bad('case_results_duplicate_source', seq, 'source.declared.run_ref');
    done.push({ seq, cr, ref, cols: canonicalize([cr.verdict, cr.cost, cr.interventions]) });
  }
  row.state = 'consistent';
  row.results = done.map(({ seq, cr }) => ({ seq, cr }));
  for (const x of done) {
    const first = done.find((y) => y.cols === x.cols);
    if (first !== x) row.identical.push({ seq: x.seq, same_as: first.seq });
  }
  return row;
}
export const P_20135108 = true; // see version.js
