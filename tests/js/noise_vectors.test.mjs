// tests/vectors/noise/ (the rule alone) and tests/vectors/compare-noise/ (receipt files), both written
// by the Python side: this page's own rule must reach the same claims. The page has no --min-detectable,
// compares no plain scores, and shows neither the worst run nor the p of a cost, so those stay out.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { compareReceipts, tValue, welch, PASS, HUMAN, RUNS_MIN } from '../../web/verify/noise.js';
import { atto, tRowFor } from '../../web/verify/claim.js';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { compareHeadline, compareWarnings, compareNotes, claimRows, caseLists } from '../../web/verify/words.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors');
const read = (...p) => JSON.parse(readFileSync(join(ROOT, ...p), 'utf8'));
const ran = {};

const text = (f) => (f === null ? null : f[1] === 1n ? `${f[0]}` : `${f[0]}/${f[1]}`);
// A share with 6 places, rounded up.
const six = (f) => {
  if (f === null) return null;
  const n = (f[0] * 10n ** 6n + f[1] - 1n) / f[1];
  return `${n / 10n ** 6n}.${(n % 10n ** 6n).toString().padStart(6, '0')}`;
};
const LEVELS = { pass_rate: ['0.025', '0.01'], interventions: ['0.005', '0.005'] };

// One claim of the page in the words of the vectors; `usable` are the per-run costs for the Welch numbers.
function claimOf(key, c, got, tolerance) {
  const out = { state: c.state, reason: c.reason, better: c.better, tolerance, runs: got.runs };
  if (key === 'cost') {
    if (c.usable === undefined) return out;
    const by = c.baseline === null || c.candidate === null ? null : text(sub(c.candidate, c.baseline));
    return { ...out, compared_runs: { baseline: c.usable[0], candidate: c.usable[1] }, observed: { baseline: text(c.baseline), candidate: text(c.candidate), worse_by: by },
      at_least: { baseline: c.bounds[0], candidate: c.bounds[1] } };
  }
  out.cases = got.cases;
  if (c.drop === undefined) return out;
  out.observed = { baseline: text(c.baseline), candidate: text(c.candidate), worse_by: text(c.drop) };
  out.test = { level: LEVELS[key][0], p: c.test.p, significant: c.test.significant, method: c.test.method, informative_cases: c.test.informative, run_guard: c.guard, would_notice: c.seen,
    half_width: six(c.half_width), half_width_4x: six(c.half_width_4x) };
  out.causes = c.state === 'worse' ? c.by.map((x) => ({ D: 'drop', B: 'broken_cases' })[x]) : [];
  out.broken = { level: LEVELS[key][1], p: c.broken.p, significant: c.broken.significant, eligible: c.broken.eligible, count: c.broken.broken, steady: c.broken.steady, cases: c.newly_broken.ids, left_out: c.newly_broken.left_out };
  Object.assign(out, { fell: c.fell, rose: c.rose });
  const { ids, left_out, ...more } = c.newly_fixed;
  out.fixed = { count: ids.length + left_out, cases: ids, left_out, ...more };
  for (const cause of ['no_result', 'errored']) if (c[cause]) out[cause] = c[cause];
  out.runs_disagree = c.disagree;
  return out;
}
function sub(a, b) {
  const [n, d] = [a[0] * b[1] - b[0] * a[1], a[1] * b[1]];
  const gcd = (x, y) => (y ? gcd(y, x % y) : x < 0n ? -x : x);
  return [n / gcd(n, d), d / gcd(n, d)];
}
// Every key the page has must be equal; `shown` says which keys of the vector it leaves out.
function same(mine, want, name, shown) {
  const left = Object.keys(want).filter((k) => !(k in mine));
  assert.deepEqual(left.filter((k) => !shown.includes(k)), [], `${name}: keys the page lacks`);
  for (const k of Object.keys(mine)) assert.deepEqual(mine[k], want[k], `${name}: ${k}`);
}

// N-8b follows from three other fields, and N-8c names the baseline; the page's note stands for both.
function disagree(c, want) {
  const { test: d, runs_disagree: whose } = want;
  assert.equal((c.notes ?? []).includes('runs_disagree'), Boolean(whose));
  if (whose?.side !== 'baseline') assert.equal(Boolean(whose), want.state === 'unclear' && Boolean(d.run_guard === 'disagrees' && d.significant));
}

// Two results of the page's own check, built from the per-run results of one vector.
function results(key, v) {
  const n = key === 'pass_rate' ? v.case_ids.length : key === 'interventions' ? v.cases
    : Math.max(1, ...[...v.baseline, ...v.candidate].map((run) => Math.max(1, run.finished) + run.unknown));
  const tolerance = { pass_rate: '0', cost_per_finished_task: '0', intervention_rate: '0' };
  tolerance[{ pass_rate: 'pass_rate', interventions: 'intervention_rate', cost: 'cost_per_finished_task' }[key]] = v.tolerance;
  // A lock holds its case IDs in UTF-8 byte order; the vectors may not, so the columns move with them.
  const order = [...Array(n).keys()];
  if (v.case_ids) order.sort((i, j) => Buffer.compare(Buffer.from(v.case_ids[i]), Buffer.from(v.case_ids[j])));
  const case_ids = order.map((i) => (v.case_ids ? v.case_ids[i] : `c${i}`));
  const lock = { set: { case_count: Math.max(n, 1), case_ids }, cost: key === 'cost' ? {} : null, interventions: key === 'interventions' ? {} : null, tolerance };
  const crOf = (run) => {
    if (key === 'pass_rate') return { verdict: order.map((i) => (run[i] === '1' ? 'pass' : 'fail')) };
    if (key === 'interventions') return { verdict: [...run].map(() => 'pass'), interventions: order.map((i) => Number(run[i])) };
    // The first case holds the whole known cost; a run that finished nothing still has that case. Cases that
    // fail for free fill the column up to the length of the lock.
    const cost = [run.cost_usd, ...Array(Math.max(0, run.finished - 1)).fill('0'), ...Array(run.unknown).fill(null)];
    while (cost.length < n) cost.push('0');
    return { verdict: cost.map((_, i) => (i < run.finished ? 'pass' : 'fail')), cost };
  };
  const side = (runs, id) => ({
    integrity: 'intact', proofs: { proof_mismatch_kind: null }, import: { state: 'consistent' }, reimport: null, attempts: runs.map((_, i) => ({ seq: i + 1, outcome: 'completed' })),
    evidence: { plan_id: id, lock, line_hashes: runs.map((_, i) => `${id}${i}`), runs: runs.map((r, i) => ({ seq: i + 1, cr: { ...crOf(r), source: { files: [{ sha256: `${id}${i}` }] } } })) },
  });
  return [side(v.baseline, 'a'), side(v.candidate, 'b')];
}

for (const [key, leaves] of [['pass_rate', ['worst']], ['interventions', ['worst']], ['cost', ['worst', 'test']]]) {
  const all = existsSync(join(ROOT, 'noise')) ? read('noise', `${key}.json`) : [];
  ran[key] = 0;
  for (const v of all) {
    // The page always uses the default floor of 10%.
    if (v.min_detectable !== undefined && v.min_detectable !== '0.10') continue;
    test(`noise vector ${key}/${v.name}`, () => {
      const [a, b] = results(key, v);
      const got = compareReceipts(a, b);
      const c = got.claims[key];
      // With no run on one side there is nothing to show; the verdict is still the vector's.
      const bare = v.baseline.length === 0 || v.candidate.length === 0;
      same(claimOf(key, c, got, v.tolerance), v.expected, v.name, bare ? Object.keys(v.expected) : leaves);
      disagree(c, v.expected);
      if (key === 'cost' && v.expected.test !== null) costTest(v);
      ran[key] += 1;
    });
  }
}

// random.json: tables drawn at random, many with bad baseline runs, and the answers that decide.
test('the random tables give the same answers', () => {
  const seen = {};
  for (const [i, v] of read('noise', 'random.json').entries()) {
    const { min_detectable: floor, ...given } = v;
    assert.equal(floor, '0.10');
    const [a, b] = results(v.claim, { ...given, cases: v.baseline[0].length, case_ids: undefined, ...(v.claim === 'pass_rate' ? { case_ids: [...v.baseline[0]].map((_, k) => `c${String(k).padStart(4, '0')}`) } : {}) });
    const c = compareReceipts(a, b).claims[v.claim];
    const got = { state: c.state, better: c.better, p: c.test.p, run_guard: c.guard, half_width: six(c.half_width), half_width_4x: six(c.half_width_4x), would_notice: c.seen, broken: c.broken.broken, runs_disagree: c.disagree };
    assert.deepEqual(got, v.expected, `random table ${i}`);
    const key = c.disagree?.side ?? c.state;
    seen[key] = (seen[key] ?? 0) + 1;
  }
  for (const key of ['worse', 'unknown', 'unclear', 'not_worse', 'candidate', 'baseline']) assert.ok(seen[key] >= 5, `${key}: ${seen[key]}`);
});

// The Welch test of a cost, on the runs the rule uses: every run with a known cost when the candidate's is a bound.
function costTest(v) {
  const perTask = (runs) => runs.filter((r) => r.finished > 0).map((r) => [atto(r.cost_usd), BigInt(r.finished) * 10n ** 18n]);
  const { test: want } = v.expected;
  const got = welch(perTask(v.baseline.filter((r) => r.unknown === 0)), perTask(v.candidate), '0.5');
  assert.equal(got.significant, want.significant, `${v.name}: significant`);
  // half_width is rounded up to 6 places: the exact one is at most that and over the step below it.
  const half = atto(want.half_width);
  assert.equal(got.wide([half, 10n ** 18n]), false, `${v.name}: half width is at most ${want.half_width}`);
  if (half > 0n) assert.equal(got.wide([half - 10n ** 12n, 10n ** 18n]), true, `${v.name}: half width is over the step below ${want.half_width}`);
}

// gate-noise/ holds the reports of `tallylock gate`; its `compare` part is the same comparison.
const FILES = ['compare-noise', 'gate-noise'].flatMap((family) => (existsSync(join(ROOT, family)) ? readdirSync(join(ROOT, family)) : [])
  .filter((name) => ['expected.json', 'baseline.tallylock.json'].every((f) => existsSync(join(ROOT, family, name, f)))).map((name) => [family, name]));
ran.files = { 'compare-noise': 0, 'gate-noise': 0, 'without a lock': 0, 'with new cases': 0 };
ran.again = 0;
ran.datasets = 0;
ran.stopped = 0;
// The gate compares nothing when one side has no results or mostly errors. The page still does, as tallylock compare --claims, and its
// title says it.
const STOPS = ['no_results', 'mostly_errors', 'baseline_no_results', 'baseline_mostly_errors'];
for (const [family, name] of FILES) {
  test(`comparison vector ${family}/${name}`, async () => {
    const file = (side) => verifyReceiptBytes(new Uint8Array(readFileSync(join(ROOT, family, name, `${side}.tallylock.json`))));
    const expected = read(family, name, 'expected.json');
    const want = family === 'gate-noise' ? expected.compare : expected;
    const [a, b] = [await file('baseline'), await file('candidate')];
    const got = compareReceipts(a, b);
    // What to record when the locks differ, or when only one side has one. In a pull request the gate names other ways.
    const again = (expected.reasons ?? []).flatMap((r) => /To compare, record .*? run it(?: with --lock and --import)?\./.exec(r.detail) ?? []);
    if (again.length) {
      assert.deepEqual(compareNotes(got).flatMap((n) => /To compare, record .*/.exec(n) ?? []), again);
      ran.again += 1;
    }
    // Plain scores: the gate compares them, the page says that it does not.
    if (a.evidence?.lock === null && b.evidence?.lock === null) {
      assert.equal(got.reason, 'no_lock');
      ran.files['without a lock'] += 1;
      return;
    }
    // A gate that refuses two files of one plan before it compares them reports no comparison.
    if (want === null && expected.reasons.some((r) => STOPS.includes(r.code))) {
      assert.equal(got.reason, null);
      ran.stopped += 1;
      return;
    }
    if (want === null) {
      assert.deepEqual([name, got.reason], ['same-plan-forked', 'forked']);
      ran.files[family] += 1;
      return;
    }
    if (want.min_detectable !== undefined && want.min_detectable !== '0.10') return;
    assert.equal(got.reason === 'forked' ? 'forked_ledger' : got.reason, want.reason);
    assert.equal(got.added_cases, want.added_cases);
    if (got.added_cases) ran.files['with new cases'] += 1;
    if (want.same_plan !== undefined && got.reason === null) assert.equal(got.same_plan, want.same_plan);
    // The report has them only when there are errors, and counts them without the missing ones.
    const [was, is] = ['baseline', 'candidate'].map((side) => got.results && { errors: got.results[side].errors, results: got.results[side].all - got.results[side].missing });
    assert.deepEqual(was?.errors || is?.errors ? { baseline: was, candidate: is } : undefined, want.error_results);
    assert.equal(got.dataset_changed, want.dataset_changed ?? false);
    ran.datasets += Number(got.dataset_changed);
    if (got.reason === null) {
      const lock = a.evidence.lock;
      const tol = { pass_rate: lock.tolerance.pass_rate, cost: lock.tolerance.cost_per_finished_task, interventions: lock.tolerance.intervention_rate };
      for (const key of ['pass_rate', 'cost', 'interventions']) {
        const c = got.claims[key];
        if (want[key] === null) assert.equal(c, null, `${name}: ${key}`);
        else same(claimOf(key, c, got, tol[key]), want[key], `${name}/${key}`, Math.min(got.runs.baseline, got.runs.candidate) === 0 ? Object.keys(want[key]) : ['worst', ...(key === 'cost' ? ['test'] : [])]);
      }
    }
    ran.files[family] += 1;
  });
}

// One comparison has one headline: the first line of the gate's summary holds the words. Left out are the options the page does
// not have: an anchor, waived claims, another floor, and plain scores.
ran.headlines = 0;
ran.against = 0;
ran.lacks = 0;
const LACKS = /^(?:no results from|only \d+ of the \d+|every case ended|no case passed|most (?:candidate|baseline) results are (?:errors|missing))/;
const withSides = (text) => text.replace(/candidate (runs?|results)/g, '$1 now').replace(/baseline (runs?|results)/g, '$1 before');
for (const [family, name] of FILES.filter(([f, n]) => f === 'gate-noise' && existsSync(join(ROOT, f, n, 'expected-summary.md')))) {
  const args = read(family, name, 'args.json');
  if (['--anchor', '--allow-unknown', '--min-detectable', '--score-direction'].some((a) => args.includes(a))) continue;
  test(`the gate's headline of ${name}`, async () => {
    const [a, b] = await Promise.all(['baseline', 'candidate'].map((side) => verifyReceiptBytes(new Uint8Array(readFileSync(join(ROOT, family, name, `${side}.tallylock.json`))))));
    if (a.evidence?.lock === null && b.evidence?.lock === null) return;
    const words = /^## TallyLock release check(?: \([^)]*\))?: (?:passed|blocked|recorded), (.*)\.$/m.exec(readFileSync(join(ROOT, family, name, 'expected-summary.md'), 'utf8'))?.[1] ?? 'not compared';
    const [title, cls] = compareHeadline(compareReceipts(a, b));
    // What speaks against the answer stands in the page's title, and in the gate's first reasons.
    const { reasons } = read(family, name, 'expected.json');
    const why = [['errors', 'many results are errors'], ['dataset_changed', 'the file with the test cases differs'], ['metrics_changed', 'the DeepEval metrics differ'], ['metrics_unknown', 'the DeepEval metrics are not on record']].filter(([code]) => reasons.some((r) => r.code === code)).map(([, what]) => what).join(' and ');
    const said = why && title !== 'Not compared' ? title.replace(new RegExp(`, (?:but|and) ${why}$`), '') : title;
    if (why && title !== 'Not compared') assert.notEqual(said, title);
    ran.against += Number(said !== title);
    // The reader of the page is not always the person who set the tolerance. What a side lacks stands there with "now" and "before".
    const sides = LACKS.test(words) ? withSides : (text) => text;
    assert.equal(sides(words[0].toUpperCase() + words.slice(1)).replace('your tolerance', 'the tolerance'), said);
    if (LACKS.test(words)) assert.equal(cls, 'state-warn');
    ran.lacks += Number(LACKS.test(words));
    // Broken cases are never good news, whatever the rest did.
    if (/broke|human/.test(said)) assert.equal(cls, 'state-warn');
    ran.headlines += 1;
  });
}

// The gate's own sentences say "baseline" and "candidate", for somebody who typed those words. The page says "before" and "now".
// The names of metrics are text of a file, so they stand in no reason of the gate.
const withoutMetrics = (text) => text.replace(/(?<=^The .*DeepEval metrics .*are not the same on both sides): .*(?=\. An easier metric can look like )/, '');
const asPage = (text) => [
  [/ no result in any candidate run\. /, ' no result now. '], [/(\d+ of \d+) candidate results /, '$1 results now '], [/(\d+ of \d+) baseline results /, '$1 results before '], [/ so the baseline may look worse /, ' so that side may look worse '],
  // The page cannot know where somebody makes the runs again, so it does not say how they begin anew. Nor does it know who reads it:
  // only the person whose eval it is can undo a change of its metrics.
  [/ These runs stay in the stored record when the workflow runs again, so make a new commit\./, ''],
  [/(?<= Look at that change first\.) Is that change meant\? To see what it does to the numbers, undo it and run the check again\.$/, ''],
  [/^The dataset file that the runs recorded is /, 'The file with the test cases is '], [/^The thresholds of your DeepEval metrics /, 'The thresholds of the DeepEval metrics '], [/^The DeepEval metrics of your cases /, 'The DeepEval metrics of the cases '],
].reduce((said, [from, to]) => said.replace(from, to), text);
// The page also counts the runs, as the comment does, so that nobody takes "every run before" for all runs that ever were.
const inRuns = (text, { runs, failed }) => {
  const [was, now] = [['baseline', 'before'], ['candidate', 'now']].map(([side, when]) => `${runs[side]} ${failed[side] ? 'compared ' : ''}runs ${when}`);
  return [
    [/ passed every run on both sides\./, ` passed all ${was} and all ${now}.`], [/ passed every (?:completed )?baseline run, and /, ` passed all ${was}, and `],
    [/ passed every candidate run too\./, ` passed all ${now}.`], [/ passed at least one candidate run\./, ` passed at least one of the ${now}.`],
    [/ passed every baseline run and no candidate run/, ` passed all ${was} and none of the ${now}`], [/ needed a human in no baseline run and in every candidate run/, ` needed a human in none of the ${was} and in all ${now}`],
    [/ that passed every baseline run/, ` that passed all ${was}`], [/ needed a human in every candidate run, /, ` needed a human in all ${now}, `], [/ that needed none in any baseline run/, ` that needed none in the ${was}`],
  ].reduce((said, [from, to]) => said.replace(from, to), text);
};

// Which cases got worse: the page gives the lines of the gate's summary, in the same order, but at most ten cases a list.
// Left out are the vectors with a second comparison (an anchor) and those without case lists (plain scores).
const LISTS = /^(?:(?:No case broke\. )?(?:All \d+|\d+ of \d+) cases? passed every (?:(?:completed )?baseline run, and .*|run on both sides\.)|(?:Other c|C)ases? that (?:passed|needed a human) (?:less|more) often \(\d+\)\. .*:(?:\n- .*)*)$/gm;
const asGate = ({ title, note, rows, more }) => [...(title ? [`${title} (${rows.length + more}). ${note.slice(0, -1)}:`] : [note]),
  ...rows.map(([id, what]) => `- ${span(id)}${what}`), ...(more ? [`- and ${more} more`] : [])].join('\n');
const firstTen = (text) => {
  const [head, ...rows] = text.split('\n');
  const all = Number(/\((\d+)\)/.exec(head)?.[1]);
  return [head, ...(all > 10 ? [...rows.slice(0, 10), `- and ${all - 10} more`] : rows)].join('\n');
};
// The broken and the fixed cases. The page heads each list with a short title, and says below it what they did.
const MOVED = /^(?:(?:Broken|Possibly broken) cases? \(\d+\)\. |Cases? that now always needs? a human \(\d+\)\. |\d+ cases? (?:failed|needed a human in|had no result in|had an error or no result in) ).*:(?:\n- .*)*$/gm;
const NOT_RUN = / (\d+ cases? ha(?:s|ve) no result in any candidate run\. .*)$/;
// A name that holds backticks gets a longer fence in the gate's Markdown.
const span = (id) => {
  const fence = '`'.repeat(Math.max(0, ...(id.match(/`+/g) ?? []).map((run) => run.length)) + 1);
  const pad = /^[` ]|[` ]$/.test(id) ? ' ' : '';
  return `${fence}${pad}${id}${pad}${fence}`;
};
const KINDS = [
  [/^(?:Broken|Possibly broken) cases?$/, (n, they, title) => `${title} (${n}). ${they} passed every baseline run and no candidate run`],
  [/^Cases? that now always needs? a human$/, (n, they, title) => `${title} (${n}). ${they} needed one in no baseline run and in every candidate run`],
  [/^Fixed cases?$/, 'failed every baseline run and passed every candidate run'], [/^Cases? that no longer needs? a human$/, 'needed a human in every baseline run and in no candidate run'],
  [/^Cases? without a result before$/, 'had no result in any baseline run and passed every candidate run'], [/^Cases? that needs? no human now, and had no result before$/, 'had no result in any baseline run and needed a human in no candidate run'],
  [/^Cases? without an answer before$/, 'had an error or no result in every baseline run and passed every candidate run'], [/^Cases? that needs? no human now, and had no answer before$/, 'had an error or no result in every baseline run and needed a human in no candidate run'],
];
const MARKS = { '': '', ': no result now': ': no result in any candidate run', ': only errors or no result now': ': an error or no result in every candidate run' };
const asMoved = ({ title, note, rows, more }) => {
  const n = rows.length + more;
  const [, what] = KINDS.find(([re]) => re.test(title));
  const luck = ', which chance can do with this many runs';
  const head = typeof what === 'string' ? `${n} case${n === 1 ? '' : 's'} ${what}` : `${what(n, n === 1 ? 'It' : 'They', title)}${note.endsWith(`${luck}.`) ? luck : ''}`;
  return [`${head}:`, ...rows.map(([id, mark]) => `- ${span(id)}${MARKS[mark]}`), ...(more ? [`- and ${more} more`] : [])].join('\n');
};
const NAMES = { pass_rate: 'Pass rate', cost: 'Cost per finished task', interventions: 'Human intervention rate' };
// "Always", "never" and "every run before" speak of all that ever happened. "Now always needs a human" speaks of now.
const PAST = /(?<!now )\b(?:never|always) (?:pass|need)|\b(?:every|no|any)(?: compared| completed)? runs? before/i;
for (const key of ['behind', 'sentences', 'lists', 'moved', 'not run', 'weak', 'values', 'chances', 'sees', 'errors', 'few', 'short', 'silent', 'lost', 'cut', 'never', 'titles']) ran[key] = 0;
for (const [family, name] of FILES.filter(([f, n]) => f === 'gate-noise' && existsSync(join(ROOT, f, n, 'expected-summary.md')))) {
  const args = read(family, name, 'args.json');
  if (['--anchor', '--score-direction'].some((a) => args.includes(a))) continue;
  test(`the words about ${name}`, async () => {
    const [a, b] = await Promise.all(['baseline', 'candidate'].map((side) => verifyReceiptBytes(new Uint8Array(readFileSync(join(ROOT, family, name, `${side}.tallylock.json`))))));
    const got = compareReceipts(a, b);
    const { compare, reasons } = read(family, name, 'expected.json');
    // What a side lacks, with the reasons on record: the gate's own sentences.
    const lacks = (text) => /^(?:No results from|Only \d+ of the) /.test(text);
    const gate = [...new Set(reasons.map((r) => withSides(r.detail).replace(/^None of (.*?) gave results/, 'No results from any of $1')).filter(lacks))].join(' ');
    assert.equal(compareWarnings(got).filter(lacks).join(' '), gate);
    ran.short += Number(gate !== '');
    // The same for a side of which most results are errors or missing. The gate names more causes, and the page says what to look at.
    for (const { detail } of reasons.filter((r) => r.code.endsWith('mostly_errors'))) {
      const [, many, which, what, end, why] = /^(\d+ of \d+) (candidate|baseline) results are (errors|missing), so (there is nothing to compare(?: with)?): (.*?\.)/.exec(detail);
      const said = `${end[0].toUpperCase()}${end.slice(1)}. ${many} results ${which === 'candidate' ? 'now' : 'before'} are ${what}: ${why}`;
      assert.ok(compareWarnings(got).some((w) => w.startsWith(said)), said);
      ran.silent += 1;
    }
    if (compare === null && reasons.some((r) => STOPS.includes(r.code))) {
      assert.deepEqual([claimRows(got), caseLists(got)], [[], []]);
      return;
    }
    if (got.failed) assert.deepEqual(got.failed, { baseline: compare.baseline.failed, candidate: compare.candidate.failed });
    // The page always shows the cases that moved. The summary names those that got worse when the claim is worse or unclear,
    // and those that got better when the claim did.
    const inSummary = ({ title }) => {
      const up = title.includes('human');
      const c = got.claims[up ? 'interventions' : 'pass_rate'];
      return title.includes(up ? 'less' : 'more') ? c.better : ['worse', 'unclear'].includes(c.state);
    };
    const said = caseLists(got).filter((list) => !list.title || (list.title.endsWith(' often') && inSummary(list))).map(asGate);
    const summary = readFileSync(join(ROOT, family, name, 'expected-summary.md'), 'utf8');
    assert.deepEqual(said, (summary.match(LISTS) ?? []).map((text) => inRuns(firstTen(text), got)));
    for (const text of said) ran[text.includes(' often (') ? 'lists' : 'sentences'] += 1;
    const everything = [compareHeadline(got)[0], ...claimRows(got).flatMap((row) => [row.word, ...row.lines]), ...caseLists(got).flatMap((list) => [list.title, list.note]), ...compareNotes(got), ...compareWarnings(got)];
    assert.deepEqual(everything.filter((text) => PAST.test(text)), []);
    const moved = caseLists(got).filter(({ title }) => title && !/ often$|passed none of the runs/.test(title)).map(asMoved);
    assert.deepEqual(moved, summary.match(MOVED) ?? []);
    ran.moved += moved.length;
    // The cases that passed in no run: the same number and the same first ten names as in the gate's report. Its comment counts the same
    // runs, and with more than five cases it has the same title. Without a comparison the key is about the candidate alone.
    const silent = got.reason === null ? read(family, name, 'expected.json').never_passed : undefined;
    const never = caseLists(got).find(({ title }) => /passed none of the runs/.test(title));
    assert.deepEqual(never && [never.rows.length + never.more, never.rows.map(([id]) => id)], silent && [silent.count, silent.cases.slice(0, 10)]);
    if (never) {
      const none = (side, when) => `none of the ${got.runs[side]} ${got.failed[side] ? 'compared ' : ''}runs ${when}`;
      const words = `assed ${none('baseline', 'before')} and ${none('candidate', 'now')}`;
      const told = readFileSync(join(ROOT, family, name, 'expected-comment.md'), 'utf8');
      const many = silent.count > 5;
      for (const said of many ? [`\n${silent.count} cases p${words}.`, `\n${never.title} (${silent.count}):\n`] : [`P${words}: `]) assert.ok(told.includes(said), said);
      ran.never += 1;
      ran.titles += Number(many);
    }
    // That cases were not run is said once, with the same claim as in the gate's reasons.
    const told = reasons.filter((r) => NOT_RUN.test(r.detail)).map((r) => [NAMES[r.claim], asPage(` ${NOT_RUN.exec(r.detail)[1]}`).trim()]);
    assert.deepEqual(claimRows(got).flatMap((row) => row.lines.filter((line) => /^\d+ cases? ha(?:s|ve) no result now\. /.test(line)).map((line) => [row.name, line])), told);
    ran['not run'] += told.length;
    // Errors, right under the answer or as a quiet line, and too few runs. What the check could have seen, but the page says
    // nothing about the spread of a cost.
    const few = /^Too few runs to judge: /;
    const lost = compareWarnings(got).filter((w) => / failed, so (?:it was|they were) not /.test(w));
    // Too few runs that gave results have a sentence of their own, see above.
    const { baseline: was, candidate: is, same_plan: one } = compare ?? {};
    assert.equal(lost.reduce((n, w) => n + Number.parseInt(w, 10), 0), got.failed ? (was.completed < RUNS_MIN ? 0 : was.failed) + (is.compared < RUNS_MIN ? 0 : is.failed - (one ? was.failed : 0)) : 0);
    // The pull request comment has the name of the results file, too.
    const comment = lost.length ? readFileSync(join(ROOT, family, name, 'expected-comment.md'), 'utf8').replace(/ results file `[^`]*` /g, ' results file ') : '';
    for (const w of lost) assert.ok(comment.includes(w), w);
    ran.lost += lost.length;
    // Runs that somebody may have left out. The gate counts them in its table, and the files say how many there may be.
    const cut = compareWarnings(got).filter((w) => w.endsWith(' Later runs may have been left out.'));
    const room = ['baseline', 'candidate'].filter((side) => !(compare?.same_plan && side === 'baseline')).map((side) => {
      const file = read(family, name, `${side}.tallylock.json`);
      return JSON.parse(file.plan).metadata.tallylock_plan.max_attempts - file.attempts.length;
    });
    assert.equal(cut.length, got.reason === null && room.some((n) => n > 0) ? 1 : 0);
    ran.cut += cut.length;
    assert.deepEqual(compareWarnings(got).filter((w) => !few.test(w) && !lacks(w) && !lost.includes(w) && !cut.includes(w)).map(withoutMetrics),
      ['errors', 'dataset_changed', 'metrics_changed', 'metrics_unknown'].flatMap((code) => reasons.filter((r) => r.code === code)).map((r) => asPage(r.detail)));
    const numbers = (text) => (text ?? '').match(/\d+/g);
    const short = reasons.find((r) => /^Too few runs to judge: the baseline has \d+ completed/.test(r.detail));
    assert.deepEqual(numbers(compareWarnings(got).find((w) => few.test(w))), numbers(short?.detail));
    ran.few += short ? 1 : 0;
    const notes = compareNotes(got);
    assert.deepEqual(notes.filter((n) => /^\d+ of \d+ results /.test(n)), (summary.match(/^\d+ of \d+ \w+ results .* as failed\.$/gm) ?? []).map(asPage));
    const sees = (/^What this check could see: (.*)$/m.exec(summary)?.[1] ?? '').replace(/(?:, and )?a rise of the cost per finished task under [\d.]+ USD would look like noise/, '').replace(/^\. ?/, '');
    const hidden = notes.filter((n) => /usually notice if|might not notice if| look like noise/.test(n)).join(' ').replace('This check', 'it');
    // What more runs could see stands beside an answer that is open. The page has no --allow-unknown, so there its answer can be another one.
    const bare = (text) => (args.includes('--allow-unknown') ? text.replace(/ More runs (?:find smaller \w+|help): .*? points(?: could)?\./g, '') : text);
    assert.equal(bare(hidden), sees && bare(inRuns(sees, got)));
    if (!/^(?:No clear change|Not enough runs)/.test(compareHeadline(got)[0])) assert.ok(!hidden.includes('More runs'), name);
    else ran.more = (ran.more ?? 0) + (hidden.includes('More runs') ? 1 : 0);
    if (sees) ran.sees += 1;
    ran.errors += compareWarnings(got).length - cut.length;
    // A check that is too weak: how many cases could break unseen, and how many runs would show it. The page has the default policy.
    if (!args.includes('--min-detectable')) {
      const weak = reasons.flatMap((r) => { const m = /If (\d+ of \d+ cases? .*), it might not notice, and the policy asks it to\. Record at least (\d+) runs/.exec(r.detail); return m ? [[NAMES[r.claim], m[1], m[2]]] : []; });
      assert.deepEqual(claimRows(got).flatMap(({ name: claim, lines }) => { const m = /If (.*), this check might not notice it\..* Record at least (\d+) runs of each version to notice that\.$/.exec(lines.join(' ')); return m ? [[claim, m[1], m[2]]] : []; }), weak);
      ran.weak += weak.length;
    }
    // The two values, the tolerance, how often chance alone does it, and whether other cases improved, all as the gate's reasons say it.
    // A side with too few results has no rows here, as in tallylock compare --claims.
    const rows = claimRows(got);
    if (got.reason === null) assert.equal(rows.length === 0, gate !== '');
    for (const { code, claim, detail } of rows.length ? reasons.filter((r) => r.claim) : []) {
      const { lines } = rows.find((row) => row.name === NAMES[claim]);
      const text = lines.join(' ');
      const [, values] = /^The [a-z ]+ (?:from (.*?(?:%| USD))(?=[.,]))/.exec(detail) ?? [];
      if (values) assert.ok(lines[0].includes(` from ${values}`), `${detail} ${lines[0]}`);
      const [, limit] = /tolerance of (\S+ \([^)]*\))/.exec(detail) ?? [];
      if (limit) assert.ok(text.includes(`tolerance of ${limit}`), `${limit} in ${text}`);
      assert.equal(text.includes('because other cases improved'), detail.includes('because other cases improved'), detail);
      ran.values += Number(Boolean(values)) + Number(Boolean(limit));
      const [, odds] = / shows? up ((?:at most|as often as|less than|more than) \d+ times? in [\d,]+)\./.exec(detail) ?? [];
      if (odds && claim !== 'cost') assert.ok(text.includes(` up ${odds}.`), `${odds} in ${text}`);
      ran.chances += Number(Boolean(odds));
      // How many cases are behind a claim that got worse.
      const [, behind] = (code === 'claim_worse' && claim !== 'cost' && / (\d+ of \d+ cases? (?:passed|needed) [^.,]*(?:\. \d+ of them [^.]*)?)\./.exec(detail)) || [];
      if (!behind || !/ than before/.test(behind)) continue;
      assert.ok(text.includes(inRuns(` ${behind}`, got).trim()), `${behind} in ${text}`);
      ran.behind += 1;
    }
  });
}
test('the words of the past are found where they stand', () => assert.ok(['Cases that never passed, before or now', '1 of 30 cases that always passed broke', 'had no result in any run before', 'passed every compared run before'].every((text) => PAST.test(text)) && !PAST.test('Case that now always needs a human')));
test('every kind was there', () => assert.ok(ran.headlines >= 50 && ran.against >= 4 && ran.sentences >= 15 && ran.lists >= 12 && ran.moved >= 20 && ran['not run'] >= 3 && ran.behind >= 9 && ran.errors >= 4 && ran.few >= 3 && ran.short >= 4 && ran.silent >= 5 && ran.never >= 10 && ran.titles >= 3 && ran.lacks >= 6 && ran.stopped >= 5 && ran.lost >= 3 && ran.cut >= 2 && ran.again >= 4 && ran.weak >= 4 && ran.values >= 30 && ran.chances >= 25 && ran.sees >= 50 && ran.more >= 20, JSON.stringify(ran)));

test('the fixed numbers of the rule', { skip: !existsSync(join(ROOT, 'noise')) }, () => {
  const c = read('noise', 'constants.json');
  assert.deepEqual([c.levels.pass_rate, c.levels.interventions, c.z['0.025'], c.z['0.005'], c.fewest_runs].map(String),
    [PASS, HUMAN].map((l) => ({ 40: '0.025', 200: '0.005' })[l.limit]).concat([PASS, HUMAN].map((l) => `${l.z / 10n ** 18n}.${(l.z % 10n ** 18n).toString().padStart(18, '0')}`.replace(/0+$/, '')), String(RUNS_MIN)));
  const off = [];
  for (const [df, row] of Object.entries(c.t)) {
    assert.equal(tRowFor(Number(df))[0], Number(df));
    const columns = { 2.5: row[1], 0.5: row[3] };
    for (const [level, want] of Object.entries(columns)) if (tValue(level, Number(df)) !== want) off.push([Number(df), level, tValue(level, Number(df)), want]);
  }
  assert.equal(Object.keys(c.t).length, 36);
  assert.deepEqual(off, [], 'rows that differ');
});

test('noise vector summary', () => {
  console.log(`noise vectors: ${JSON.stringify(ran)}`);
  // Where their generator is, the vectors must be too.
  const { files, ...rules } = ran;
  if (existsSync(join(ROOT, 'make_noise_vectors.py'))) assert.ok(Object.values({ ...rules, ...files }).every((n) => n > 0));
});
