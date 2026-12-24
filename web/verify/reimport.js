// Re-derives an attempt's case results from the export bytes in the file, for the three profiles of 0.3
// (V0.3_IMPORT_PROFILES.md; section numbers below are its own) and deepeval-test-run-v2. Written from the
// documents and their vectors, apart from the Python importer, so the two check each other.

import { decodeUtf8Strict, parseStrictText, utf8Encode, JsonError } from './strict-json.js';
import { canonicalize } from './canonical.js';
import { decodeCanonicalBase64 } from './base64.js';
import { sha256Hex, toHex } from './sha256.js';
import { sha256 } from './ots-hash.js';
import { utf8Compare } from './protocol.js';
import { digestOf, isCaseId, nText, metricOrder, METRICS_MAX, NAME_MAX, LIMIT_MAX, ENTRIES_MAX } from './imports.js';
import { scalarLength } from './text.js';

const EXPORT = 'import/1-export.json';
const FILE_MAX = 64 * 1024 * 1024;
const ITEMS_MAX = 1000000;
const STRING_MAX = 1024 * 1024;
const VALUES_MAX = 10000000;
const E18 = 10n ** 18n;
const COST_MAX = 10n ** 27n;

class Refused {
  constructor(reason) {
    this.reason = reason;
  }
}
const refuse = (reason) => { throw new Refused(reason); };
const need = (ok, reason = 'import_wrong_shape') => { if (!ok) refuse(reason); };

// A decimal string without trailing zeros after the point.
const spell = (whole, part) => {
  const kept = part.replace(/0+$/, '');
  return kept === '' ? whole : `${whole}.${kept}`;
};

// 1.4: a number is its exact decimal value, digits * 10^exp, never a binary float.
class Num {
  constructor(token) {
    const [, sign, whole, part = '', e = '0'] = /^(-?)([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?$/.exec(token);
    this.integer = !/[.eE]/.test(token);
    this.digits = BigInt(sign + whole + part);
    this.exp = Number(e) - part.length;
    // The exponent with one digit before the point; for a zero, the token's own minus its decimals.
    this.size = this.digits === 0n ? this.exp : this.exp + (whole + part).replace(/^0+/, '').length - 1;
  }

  // The value times 10^18, rounded half to even.
  get atto() {
    const k = this.exp + 18;
    if (k >= 0) return this.digits * 10n ** BigInt(k);
    const d = 10n ** BigInt(-k);
    const n = this.digits < 0n ? -this.digits : this.digits;
    const twice = 2n * (n % d);
    const q = n / d + (twice > d || (twice === d && (n / d) % 2n === 1n) ? 1n : 0n);
    return this.digits < 0n ? -q : q;
  }

  // The sign of this value minus a decimal string of the lock.
  compare(text) {
    const other = new Num(text);
    const e = Math.min(this.exp, other.exp);
    const [a, b] = [this, other].map((x) => x.digits * 10n ** BigInt(x.exp - e));
    return a < b ? -1 : a > b ? 1 : 0;
  }

  // The one decimal spelling of the value (step 2, 1.3), without its length limits.
  get text() {
    if (this.digits === 0n) return '0';
    const places = Math.max(0, -this.exp);
    const all = (this.digits < 0n ? -this.digits : this.digits).toString().padStart(places + 1, '0') + '0'.repeat(Math.max(0, this.exp));
    return (this.digits < 0n ? '-' : '') + spell(all.slice(0, all.length - places), all.slice(all.length - places));
  }
}

const readNumber = (token) => {
  if (token.length > 400) return null;
  const n = new Num(token);
  return n.size >= -60 && n.size <= 60 ? n : null;
};
// Inspect's NaN and infinities: not numbers, not strings, not null.
class Word {}
const NAN = new Word();
const BIG = new Word();
const PLAIN = { depth: 128, number: readNumber, words: {} };
const WITH_WORDS = { ...PLAIN, words: { NaN: NAN, Infinity: BIG, '-Infinity': BIG } };

const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v) && !(v instanceof Num) && !(v instanceof Word);
const isStr = (v) => typeof v === 'string';
const isInteger = (v) => v instanceof Num && v.integer;
const has = (o, k) => Object.hasOwn(o, k);
// "Absent" is a missing key or null.
const get = (o, k) => (has(o, k) ? o[k] : null);
const filled = (v) => isStr(v) && v !== '';
// The value at a path; null when a container on the way is absent or not an object.
const at = (o, ...path) => path.reduce((v, k) => (isObj(v) ? get(v, k) : null), o);
const optional = (v, ok) => need(v === null || ok(v));

// 1.4.3: the normalized form of a value. Keys sort by UTF-16 units, as in RFC 8785.
function normal(v) {
  if (v instanceof Num) return v.text;
  if (Array.isArray(v)) return `[${v.map(normal).join(',')}]`;
  if (isObj(v)) return `{${Object.keys(v).sort().map((k) => `${JSON.stringify(k)}:${normal(v[k])}`).join(',')}}`;
  return JSON.stringify(v);
}

// 1.4.2: a file with one record a line, as {run, rows}: the header line's run or null, and the other values.
function readLines(bytes) {
  let start = 0;
  let count = 0;
  while (start <= bytes.length) {
    const found = bytes.indexOf(0x0a, start);
    const end = found < 0 ? bytes.length : found;
    need(end - start <= STRING_MAX, 'import_too_large');
    if (bytes.subarray(start, end).some((b) => b !== 0x20 && b !== 0x09 && b !== 0x0d)) count += 1;
    start = end + 1;
  }
  need(count <= ITEMS_MAX, 'import_too_large');
  const text = decodeUtf8Strict(bytes);
  const top = text.search(/[^ \t\r\n]/);
  const below = text.indexOf('\n', top);
  const header = oneValue(text.slice(Math.max(top, 0), below < 0 ? undefined : below));
  const run = isObj(header) && Object.keys(header).length === 1 && filled(get(header, 'run')) ? header.run : null;
  const rest = run === null ? text : below < 0 ? '' : text.slice(below + 1);
  const lines = rest.split('\n').filter((l) => /[^ \t\r]/.test(l));
  // One record may be printed over several lines, up to 1 MiB in all.
  const whole = lines.length > 1 && rest.length <= STRING_MAX && utf8Encode(rest).length <= STRING_MAX ? oneValue(rest) : undefined;
  if (whole !== undefined) return { run, rows: [whole] };
  return { run, rows: (lines.length > 1 ? lines : [rest]).map((l) => parseStrictText(l, PLAIN)) };
}

// The one JSON value of a text, or undefined.
function oneValue(text) {
  try {
    return parseStrictText(text, PLAIN);
  } catch (e) {
    if (e instanceof JsonError) return undefined;
    throw e;
  }
}

const valueText = (v) => (isStr(v) ? v : v instanceof Num ? v.text : typeof v === 'boolean' ? String(v) : null);
const metadataMatch = (matchers, meta) => matchers.some((m) => m.field === 'metadata' && isObj(meta) && valueText(get(meta, m.key)) === m.equals);

// 1.5: checks each present cost and gives their sum; `unknown` leaves the case without a cost.
function costOf(values, unknown = false) {
  let sum = 0n;
  for (const v of values) {
    need(v instanceof Num && v.compare('0') >= 0 && v.compare('1000000000') < 0, 'import_bad_cost');
    sum += v.atto;
  }
  if (unknown) return null;
  need(sum < COST_MAX, 'import_bad_cost');
  return spell(`${sum / E18}`, (sum % E18).toString().padStart(18, '0'));
}

// The metrics of a DeepEval test case, those of the parts of its trace behind its own. DeepEval does not run the metrics of a
// part that raised, and what the file holds for them is of another case.
const PARTS = ['baseSpans', 'agentSpans', 'llmSpans', 'retrieverSpans', 'toolSpans'];
const ran = (c, all) => [c, ...PARTS.flatMap((k) => get(get(c, 'trace') ?? {}, k) ?? []).filter((p) => all || get(p, 'status') !== 'ERRORED')].flatMap((p) => get(p, 'metricsData') ?? []);
const expected = (c) => (get(c, 'expectationsData') === null ? [] : [c.expectationsData]);

// Each profile: read(bytes) the document; rows(doc) its rows after the shape and version checks; ids(rows)
// their case IDs; then what a row means.
const PROFILES = {
  'cases-jsonl-v1': {
    read: readLines,
    known: 'case pass scores error cost_usd human tags metadata run',
    rows({ rows }) {
      for (const r of rows) {
        need(isObj(r));
        need(isStr(get(r, 'case')) || isInteger(get(r, 'case')));
        optional(get(r, 'pass'), (v) => typeof v === 'boolean');
        for (const k of ['scores', 'metadata']) optional(get(r, k), isObj);
        for (const k of ['error', 'run']) optional(get(r, k), isStr);
        optional(get(r, 'tags'), Array.isArray);
        optional(get(r, 'human'), (v) => typeof v === 'boolean' || (isInteger(v) && v.digits >= 0n));
        need(['pass', 'scores', 'error'].some((k) => get(r, k) !== null));
      }
      return rows;
    },
    ids: (rows) => rows.map((r) => (isStr(r.case) ? r.case : r.case.text)),
    items: (rows) => rows.length,
    // A line is under the limit, and so are its strings.
    strings: () => [],
    // 2.3: one run per file, named in the header, on rows or not at all.
    runs: ({ run, rows }) => [...new Set([run, ...rows.map((r) => get(r, 'run'))].filter(filled))],
    check(doc) { need(this.runs(doc).length <= 1, 'import_bad_value'); },
    declared(doc) { return { tool_version: null, run_ref: this.runs(doc)[0] ?? null, dataset_ref: null }; },
    taskError: (r) => filled(get(r, 'error')),
    scores(r, name) {
      const s = get(r, 'scores');
      return [...(s !== null && has(s, name) ? [{ value: s[name] }] : []), ...(name === 'pass' ? [{ value: get(r, 'pass') }] : [])];
    },
    flag: (r) => get(r, 'pass'),
    cost: (r) => (get(r, 'cost_usd') === null ? null : costOf([r.cost_usd])),
    interventions(r, matchers) {
      const human = get(r, 'human');
      const times = !matchers.some((m) => m.field === 'event_name' && m.equals === 'human') || human === null ? 0 : Number(typeof human === 'boolean' ? human : human.digits);
      const tags = get(r, 'tags') ?? [];
      return times + (matchers.some((m) => m.field === 'tag' && tags.includes(m.equals)) || metadataMatch(matchers, get(r, 'metadata')) ? 1 : 0);
    },
  },

  'inspect-log-v1': {
    read: (bytes) => parseStrictText(decodeUtf8Strict(bytes), WITH_WORDS),
    known: 'id epoch input choices target description sandbox files setup messages output scores metadata store events timelines model_usage role_usage '
      + 'model_fallbacks sentinel_stats started_at completed_at total_time working_time uuid invalidation error error_retries attachments events_data limit '
      + 'turn_count token_limit token_limit_type token_limit_usage message_limit time_limit',
    rows(doc) {
      need(isObj(doc) && isInteger(get(doc, 'version')));
      need(doc.version.compare('2') === 0, 'import_unknown_version');
      need(isObj(get(doc, 'eval')) && isStr(get(doc, 'status')) && Array.isArray(get(doc, 'samples')));
      for (const s of doc.samples) {
        need(isObj(s) && (isStr(get(s, 'id')) || isInteger(get(s, 'id'))) && isInteger(get(s, 'epoch')));
        for (const k of ['scores', 'metadata', 'model_usage']) optional(get(s, k), isObj);
        for (const k of ['events', 'error_retries']) optional(get(s, k), Array.isArray);
        need([...Object.values(get(s, 'scores') ?? {}), ...Object.values(get(s, 'model_usage') ?? {}), ...(get(s, 'events') ?? [])].every(isObj));
        for (const score of Object.values(get(s, 'scores') ?? {})) optional(get(score, 'history'), Array.isArray);
      }
      // 3.2.4: one epoch.
      const epochs = at(doc, 'eval', 'config', 'epochs');
      need(!(epochs instanceof Num) || epochs.compare('1') === 0);
      need(doc.samples.every((s) => s.epoch.compare('1') === 0));
      return doc.samples;
    },
    ids: (rows) => rows.map((s) => (isStr(s.id) ? s.id : s.id.text)),
    items: (rows) => rows.reduce((n, s) => n + 1 + (get(s, 'events') ?? []).length, 0),
    strings: (s) => Object.keys(get(s, 'scores') ?? {}),
    check: (doc) => need(doc.status !== 'started', 'import_bad_value'),
    declared: (doc) => ({ tool_version: at(doc, 'eval', 'packages', 'inspect_ai'), run_ref: at(doc, 'eval', 'eval_id'), dataset_ref: at(doc, 'eval', 'dataset', 'name') }),
    taskError: (s) => get(s, 'error') !== null || get(s, 'invalidation') !== null,
    scores(s, name) {
      const out = [];
      for (const [key, score] of Object.entries(get(s, 'scores') ?? {})) {
        const [value, human] = [get(score, 'value'), (get(score, 'history') ?? []).length > 0];
        const found = key === name ? [value] : [];
        if (isObj(value)) for (const [k, v] of Object.entries(value)) if (`${key}/${k}` === name) found.push(v);
        out.push(...found.map((v) => ({ value: v, human, failed: v === NAN })));
      }
      return out;
    },
    letters: { C: '1', I: '0', P: '0.5', N: '0' },
    flag: () => null,
    cost(s) {
      const usage = get(s, 'model_usage');
      const entries = Object.values(usage ?? {});
      const costs = entries.map((u) => get(u, 'total_cost'));
      const calls = (get(s, 'events') ?? []).some((e) => get(e, 'event') === 'model');
      const unknown = (get(s, 'error_retries') ?? []).length > 0 || usage === null || (entries.length === 0 && calls) || costs.includes(null);
      return costOf(costs.filter((c) => c !== null), unknown);
    },
    interventions(s, matchers) {
      const hits = (get(s, 'events') ?? []).filter((e) => matchers.some((m) => (m.field === 'event_name' && get(e, 'event') === m.equals)
        || (m.field === 'attribute' && valueText(get(e, m.key)) === m.equals)));
      return hits.length + (metadataMatch(matchers, get(s, 'metadata')) ? 1 : 0);
    },
  },

  'promptfoo-results-v1': {
    read: (bytes) => parseStrictText(decodeUtf8Strict(bytes), PLAIN),
    known: 'id description promptIdx testIdx testCase promptId provider prompt vars response error failureReason success score latencyMs gradingResult '
      + 'namedScores cost incurredCost metadata tokenUsage evaluationId traceId repeatIndex repeatGroupId',
    rows(doc) {
      need(isObj(doc) && isObj(get(doc, 'results')) && isInteger(get(doc.results, 'version')));
      need(doc.results.version.compare('3') === 0, 'import_unknown_version');
      const rows = get(doc.results, 'results');
      need(Array.isArray(rows));
      const parts = (g) => {
        const list = get(g, 'componentResults');
        optional(list, (l) => Array.isArray(l) && l.every(isObj));
        for (const c of list ?? []) parts(c);
      };
      for (const r of rows) {
        need(isObj(r) && typeof get(r, 'success') === 'boolean');
        need(isInteger(get(r, 'failureReason')) && r.failureReason.digits >= 0n && r.failureReason.digits <= 2n);
        need(isObj(get(r, 'testCase')) && isObj(get(r, 'provider')) && isObj(get(r, 'prompt')));
        optional(get(r.testCase, 'description'), isStr);
        optional(get(r.testCase, 'vars'), isObj);
        need(isStr(get(r.provider, 'id')) && isStr(get(r.prompt, 'label')));
        optional(get(r.provider, 'label'), isStr);
        for (const k of ['namedScores', 'gradingResult', 'response', 'metadata']) optional(get(r, k), isObj);
        if (get(r, 'gradingResult') !== null) parts(r.gradingResult);
      }
      // 4.2.3: one run of each test.
      need(rows.every((r) => !(isInteger(get(r, 'repeatIndex')) && r.repeatIndex.digits > 0n)));
      return rows;
    },
    // 4.3: the test's description or variables, and the provider and prompt when the file holds more than one.
    ids(rows) {
      const by = (r) => (filled(get(r.provider, 'label')) ? r.provider.label : r.provider.id);
      const [providers, prompts] = [new Set(rows.map(by)).size > 1, new Set(rows.map((r) => r.prompt.label)).size > 1];
      return rows.map((r) => {
        const named = filled(get(r.testCase, 'description'));
        const part = named ? r.testCase.description : get(r.testCase, 'vars') ?? {};
        const text = !providers && !prompts ? (named ? part : normal(part)) : normal([part, providers ? by(r) : null, prompts ? r.prompt.label : null]);
        return isCaseId(text) ? text : `sha256-${toHex(sha256(utf8Encode(text))).slice(0, 32)}`;
      });
    },
    items: (rows) => rows.length,
    strings: (r) => Object.keys(get(r, 'namedScores') ?? {}),
    check: (doc) => need(doc.results.results.every((r) => at(r, 'response', 'cached') !== true), 'import_bad_value'),
    declared: (doc) => ({ tool_version: at(doc, 'metadata', 'promptfooVersion'), run_ref: get(doc, 'evalId'), dataset_ref: null }),
    taskError: (r) => r.failureReason.digits === 2n,
    scores(r, name) {
      const top = get(r, 'gradingResult');
      const parts = [];
      const walk = (g) => { for (const c of get(g, 'componentResults') ?? []) { parts.push(c); walk(c); } };
      if (top !== null) walk(top);
      const broke = (g) => at(g, 'metadata', 'graderError') === true;
      const whole = { human: parts.some((c) => at(c, 'assertion', 'type') === 'human'), failed: (top !== null && broke(top)) || parts.some(broke) };
      const named = get(r, 'namedScores');
      return [
        ...(name === 'success' || name === 'score' ? [{ value: get(r, name), ...whole }] : []),
        ...(named !== null && has(named, name) ? [{ value: named[name], failed: parts.some((c) => broke(c) && at(c, 'assertion', 'metric') === name) }] : []),
      ];
    },
    flag: (r) => r.success,
    cost: (r) => (at(r, 'response', 'cost') === null ? null : costOf([r.response.cost])),
    interventions: (r, matchers) => (metadataMatch(matchers, get(r, 'metadata')) ? 1 : 0),
  },

  // PROTOCOL.md, "The profile deepeval-test-run-v2".
  'deepeval-test-run-v2': {
    read: (bytes) => parseStrictText(decodeUtf8Strict(bytes), PLAIN),
    known: 'expectationsData name input actualOutput expectedOutput context retrievalContext toolsCalled expectedTools tokenCost inputTokenCount '
      + 'outputTokenCount completionTime tags flaky imagesMapping success metricsData classifications runDuration evaluationCost order metadata comments trace '
      + 'turns scenario expectedOutcome userDescription',
    rows(doc) {
      need(isObj(doc) && !has(doc, 'testRunData'));
      const lists = ['testCases', 'conversationalTestCases'].filter((k) => has(doc, k)).map((k) => doc[k]);
      const cases = lists.filter(Array.isArray).flat();
      const snake = ['test_cases', 'conversational_test_cases', 'metrics_data', 'metrics_scores', 'test_passed'];
      need(!snake.some((k) => has(doc, k)) && !cases.some((c) => isObj(c) && has(c, 'metrics_data')), 'import_unknown_version');
      need(lists.length > 0 && lists.every(Array.isArray));
      const objects = (o, k) => { optional(get(o, k), (l) => Array.isArray(l) && l.every(isObj)); return get(o, k) ?? []; };
      for (const c of cases) {
        need(isObj(c) && isStr(get(c, 'name')));
        for (const k of ['trace', 'expectationsData']) optional(get(c, k), isObj);
        const metrics = [c, ...PARTS.flatMap((k) => objects(get(c, 'trace') ?? {}, k))].flatMap((p) => objects(p, 'metricsData'));
        const named = [...metrics, ...objects(c, 'classifications')];
        need(named.every((m) => isStr(get(m, 'name'))) && metrics.every((m) => get(m, 'threshold') === null || m.threshold instanceof Num));
        for (const x of [c, get(c, 'expectationsData') ?? {}, ...named]) {
          for (const k of ['success', 'flaky']) optional(get(x, k), (v) => typeof v === 'boolean');
          optional(get(x, 'error'), isStr);
        }
      }
      return cases;
    },
    ids: (rows) => rows.map((c) => c.name),
    items: (rows) => rows.length,
    strings: (c) => ran(c, true).map((m) => m.name),
    check: () => {},
    declared(doc) {
      const data = [get(doc, 'datasetAlias'), get(doc, 'datasetVersion')];
      need(data.every((v) => v === null || isStr(v)), 'import_bad_value');
      return { tool_version: null, run_ref: get(doc, 'identifier'), dataset_ref: data.some(filled) ? data.map((v) => v ?? '').join('@') : null };
    },
    taskError: () => false,
    scores(c, name) {
      const failed = (m) => filled(get(m, 'error')) || get(m, 'score') === null;
      if (name !== 'success') return (get(c, 'metricsData') ?? []).filter((m) => m.name === name).map((m) => ({ value: get(m, 'score'), failed: failed(m) }));
      // DeepEval writes true before any metric runs, so without a result that decides it says nothing.
      const decides = (m) => get(m, 'flaky') !== true && (get(m, 'threshold') !== null || get(m, 'success') !== null);
      const [judged, labels] = [[...ran(c), ...expected(c)], get(c, 'classifications') ?? []].map((list) => list.filter(decides));
      return [{ value: judged.length + labels.length ? get(c, 'success') : null, failed: judged.some(failed) || labels.some((l) => filled(get(l, 'error'))) }];
    },
    flag: (c) => get(c, 'success'),
    cost(c, scope) {
      const labels = get(c, 'classifications') ?? [];
      // Only the first label of a classifier has its cost.
      const judges = scope === 'task' ? [] : [...ran(c), ...labels.filter((l, i) => labels.findIndex((x) => x.name === l.name) === i), ...expected(c)];
      const costs = [get(c, 'tokenCost'), ...judges.map((m) => get(m, 'evaluationCost'))];
      return costOf(costs.filter((v) => v !== null), costs.includes(null));
    },
    interventions(c, matchers) {
      const tags = get(c, 'tags');
      return matchers.some((m) => m.field === 'tag' && Array.isArray(tags) && tags.includes(m.equals)) || metadataMatch(matchers, get(c, 'metadata')) ? 1 : 0;
    },
    // What the case results hold of DeepEval itself: its verdict on each case, the different metrics, and which of them each case had.
    tool(cases) {
      const found = new Map();
      const own = cases.map((c) => c && new Set(ran(c).map((m) => {
        const one = { name: m.name, threshold: get(m, 'threshold')?.text ?? null, flaky: get(m, 'flaky') === true };
        const key = JSON.stringify(one);
        found.set(key, one);
        return key;
      })));
      const kept = found.size <= METRICS_MAX && own.reduce((n, keys) => n + (keys?.size ?? 0), 0) <= ENTRIES_MAX
        && [...found.values()].every((m) => scalarLength(m.name) <= NAME_MAX && (m.threshold ?? '').length <= LIMIT_MAX);
      const order = kept ? [...found.keys()].sort((a, b) => metricOrder(found.get(a), found.get(b))) : [];
      return { success: cases.map((c) => c && get(c, 'success')), metrics: kept ? order.map((key) => found.get(key)) : null,
        case_metrics: kept ? own.map((keys) => keys && order.flatMap((key, i) => (keys.has(key) ? [i] : []))) : null };
    },
  },
};
export const canRederive = (profile) => Object.hasOwn(PROFILES, profile);

const HOLDS = { '>=': (c) => c >= 0, '>': (c) => c > 0, '<=': (c) => c <= 0, '<': (c) => c < 0, '==': (c) => c === 0 };

// Step 2, 1.5: the verdict of one row. {verdict, error, human}.
function judge(P, row, conditions) {
  const error = (code) => ({ verdict: 'error', error: code, human });
  let human = false;
  let pass = true;
  if (P.taskError(row)) return error('task_error');
  for (const c of conditions) {
    if (c.source === 'human') human = true;
    const items = P.scores(row, c.name).filter((i) => c.source === 'any' || (c.source === 'human') === Boolean(i.human));
    if (!items.length) return error('score_missing');
    if (items.some((i) => i.failed)) return error('metric_error');
    const left = items.filter((i) => i.value !== null);
    if (!left.length) return error('score_missing');
    if (left.length > 1) return error('score_ambiguous');
    const [{ value }] = left;
    if (left[0].human) human = true;
    if (Object.hasOwn(c, 'label_in')) {
      if (!isStr(value)) return error('label_missing');
      if (!c.label_in.includes(value)) pass = false;
      continue;
    }
    const letter = P.letters && isStr(value) && Object.hasOwn(P.letters, value) ? P.letters[value] : null;
    const n = letter !== null ? new Num(letter) : typeof value === 'boolean' ? new Num(value ? '1' : '0') : value;
    if (!(n instanceof Num)) return error('score_not_numeric');
    if (!HOLDS[c.test](n.compare(c.value))) pass = false;
  }
  return { verdict: pass ? 'pass' : 'fail', error: null, human };
}

// 1.4.5: every value but the first has a comma or a bracket before it, so they are counted before parsing.
function tooManyValues(bytes) {
  if (bytes.length <= VALUES_MAX) return false;
  let [count, inString] = [0, false];
  for (let i = 0; i < bytes.length; i++) {
    const b = bytes[i];
    if (b === 0x22) inString = !inString;
    else if (inString) i += b === 0x5c ? 1 : 0;
    else if (b === 0x2c || b === 0x5b || b === 0x7b) count += 1;
  }
  return count > VALUES_MAX;
}

// The case results a file gives under a lock, as {results} without format, lock and importer fields, or
// {reason} with the first check of 1.3 that fails. Checks 1, 3 and 12 need the plan's other attempts.
export function importCases(lock, bytes) {
  const P = PROFILES[lock.profile];
  try {
    need(bytes.length <= FILE_MAX && !tooManyValues(bytes), 'import_too_large');
    let doc;
    try {
      doc = P.read(bytes);
    } catch (e) {
      if (e instanceof JsonError) refuse('import_malformed_json');
      throw e;
    }
    const rows = P.rows(doc);
    const ids = P.ids(rows);
    need(P.items(rows) <= ITEMS_MAX, 'import_too_large');
    rows.forEach((r, i) => {
      for (const s of [ids[i], ...P.strings(r)]) need(s === null || s.length * 3 <= STRING_MAX || utf8Encode(s).length <= STRING_MAX, 'import_too_large');
    });
    need(ids.every(isCaseId), 'import_bad_case_id');
    const byId = new Map();
    ids.forEach((id, i) => {
      need(!byId.has(id), 'import_duplicate_case');
      byId.set(id, rows[i]);
    });
    P.check(doc);
    const declared = P.declared(doc);
    for (const k of Object.keys(declared)) {
      if (declared[k] === '') declared[k] = null;
      need(nText(declared[k], 256), 'import_bad_value');
    }
    const cases = lock.set.case_ids.map((id) => byId.get(id) ?? null);
    const cost = lock.cost === null ? null : cases.map((r) => (r === null ? null : P.cost(r, lock.cost.scope)));
    const interventions = lock.interventions === null ? null : cases.map((r) => (r === null ? null : P.interventions(r, lock.interventions.matchers)));
    need(interventions === null || interventions.every((n) => n === null || n <= ITEMS_MAX), 'import_too_large');
    const found = cases.filter((r) => r !== null).length;
    need(found > 0, 'import_no_rows');
    const judged = cases.map((r) => (r === null ? { verdict: 'missing', error: null, human: false } : judge(P, r, lock.pass_rule.conditions)));
    const known = P.known.split(' ');
    const ignored = new Set(rows.flatMap((r) => Object.keys(r)));
    known.forEach((k) => ignored.delete(k));
    return {
      results: {
        source: { declared, ignored_keys: [...ignored].sort(utf8Compare).slice(0, 64) },
        verdict: judged.map((j) => j.verdict), error: judged.map((j) => j.error), human: judged.map((j) => j.human), cost, interventions,
        extra_rows: rows.length - found,
        tool_disagreements: cases.filter((r, i) => r !== null && P.flag(r) !== null && P.flag(r) !== (judged[i].verdict === 'pass')).length,
        aggregate: { numerator: judged.filter((j) => j.verdict === 'pass').length, denominator: cases.length },
        ...(P.tool ? { tool: P.tool(cases) } : {}),
      },
    };
  } catch (e) {
    if (e instanceof Refused) return { reason: e.reason };
    throw e;
  }
}

// The whole case-results object, with the importer named by the committed one (step 2, build note 19).
export async function caseResults(lock, bytes, importer) {
  const got = importCases(lock, bytes);
  if (got.reason !== undefined) return got;
  const { source, ...rest } = got.results;
  return { results: {
    format: 'tallylock.case-results.v1', lock_sha256: await digestOf(lock), profile: lock.profile, importer,
    source: { ...source, files: [{ path: EXPORT, sha256: await sha256Hex(bytes), bytes: bytes.length }] }, ...rest,
  } };
}

// Each completed attempt, derived again from the export in the file and compared byte for byte with its
// committed case results: [{seq, state, reason}], state 'matches', 'differs' or 'not_re_derived' (the file
// does not hold the bytes). reason says why the export cannot be read, else null.
export async function rederive(lock, completed) {
  const out = [];
  for (const { seq, cr, outputs } of completed) {
    if (outputs === null || !Object.hasOwn(outputs, EXPORT)) {
      out.push({ seq, state: 'not_re_derived', reason: null });
      continue;
    }
    const got = await caseResults(lock, decodeCanonicalBase64(outputs[EXPORT]), cr.importer);
    const equal = got.reason === undefined && canonicalize(got.results) === canonicalize(cr);
    out.push({ seq, state: equal ? 'matches' : 'differs', reason: got.reason ?? null });
  }
  return out;
}
// Does an attempt's export say something else than its case results? list: from rederive, or null.
export const differs = (list) => list !== null && list.some((r) => r.state === 'differs');
export const P_2c7bbc20 = true; // see version.js
