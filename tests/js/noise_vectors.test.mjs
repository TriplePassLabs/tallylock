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
import { compareHeadline, claimRows, caseLists } from '../../web/verify/words.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors');
const read = (...p) => JSON.parse(readFileSync(join(ROOT, ...p), 'utf8'));
const ran = {};

const text = (f) => (f === null ? null : f[1] === 1n ? `${f[0]}` : `${f[0]}/${f[1]}`);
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
  out.test = { level: LEVELS[key][0], p: c.test.p, significant: c.test.significant, method: c.test.method, informative_cases: c.test.informative, run_guard: c.guard, would_notice: c.seen };
  out.causes = c.state === 'worse' ? c.by.map((x) => ({ D: 'drop', B: 'broken_cases' })[x]) : [];
  out.broken = { level: LEVELS[key][1], p: c.broken.p, significant: c.broken.significant, eligible: c.broken.eligible, count: c.broken.broken, steady: c.broken.steady, cases: c.newly_broken.ids, left_out: c.newly_broken.left_out };
  out.fell = c.fell;
  const { ids, left_out, ...more } = c.newly_fixed;
  out.fixed = { count: ids.length + left_out, cases: ids, left_out, ...more };
  if (c.no_result) out.no_result = c.no_result;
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
    integrity: 'intact', proofs: { proof_mismatch_kind: null }, import: { state: 'consistent' }, reimport: null,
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
    const got = { state: c.state, better: c.better, p: c.test.p, run_guard: c.guard, would_notice: c.seen, broken: c.broken.broken, runs_disagree: c.disagree };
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
  .filter((name) => existsSync(join(ROOT, family, name, 'expected.json'))).map((name) => [family, name]));
ran.files = { 'compare-noise': 0, 'gate-noise': 0, 'without a lock': 0, 'with new cases': 0 };
for (const [family, name] of FILES) {
  test(`comparison vector ${family}/${name}`, async () => {
    const file = (side) => verifyReceiptBytes(new Uint8Array(readFileSync(join(ROOT, family, name, `${side}.tallylock.json`))));
    const expected = read(family, name, 'expected.json');
    const want = family === 'gate-noise' ? expected.compare : expected;
    const [a, b] = [await file('baseline'), await file('candidate')];
    const got = compareReceipts(a, b);
    // Plain scores: the gate compares them, the page says that it does not.
    if (a.evidence?.lock === null && b.evidence?.lock === null) {
      assert.equal(got.reason, 'no_lock');
      ran.files['without a lock'] += 1;
      return;
    }
    // A gate that refuses two files of one plan before it compares them reports no comparison.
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

// One comparison has one headline: the first line of the gate's comment holds the words. Left out are the
// options the page does not have: an anchor, waived claims, another floor, and plain scores.
ran.headlines = 0;
for (const [family, name] of FILES.filter(([f, n]) => f === 'gate-noise' && existsSync(join(ROOT, f, n, 'expected-comment.md')))) {
  const args = read(family, name, 'args.json');
  if (['--anchor', '--allow-unknown', '--min-detectable', '--score-direction'].some((a) => args.includes(a))) continue;
  test(`the gate's headline of ${name}`, async () => {
    const [a, b] = await Promise.all(['baseline', 'candidate'].map((side) => verifyReceiptBytes(new Uint8Array(readFileSync(join(ROOT, family, name, `${side}.tallylock.json`))))));
    if (a.evidence?.lock === null && b.evidence?.lock === null) return;
    const [, words] = /^### TallyLock \([^)]*\): (.*), (?:check passed|check blocked|nothing blocked)$/m.exec(readFileSync(join(ROOT, family, name, 'expected-comment.md'), 'utf8'));
    const [said, cls] = compareHeadline(compareReceipts(a, b));
    assert.equal(said, words[0].toUpperCase() + words.slice(1));
    // Broken cases are never good news, whatever the rest did.
    if (/broke|human/.test(said)) assert.equal(cls, 'state-warn');
    ran.headlines += 1;
  });
}

// Which cases got worse: the page gives the lines of the gate's summary, in the same order, but at most ten cases a list.
// Left out are the vectors with a second comparison (an anchor) and those without case lists (plain scores).
const LISTS = /^(?:(?:No case broke\. )?(?:All \d+|\d+ of \d+) cases? passed every (?:(?:completed )?baseline run, and .*|run on both sides\.)|(?:Other c|C)ases? that (?:passed less|needed a human more) often \(\d+\)\. .*:(?:\n- .*)*)$/gm;
const asGate = ({ title, note, rows, more }) => [...(title ? [`${title} (${rows.length + more}). ${note.slice(0, -1)}:`] : [note]),
  ...rows.map(([id, what]) => `- \`${id}\`${what}`), ...(more ? [`- and ${more} more`] : [])].join('\n');
const firstTen = (text) => {
  const [head, ...rows] = text.split('\n');
  const all = Number(/\((\d+)\)/.exec(head)?.[1]);
  return [head, ...(all > 10 ? [...rows.slice(0, 10), `- and ${all - 10} more`] : rows)].join('\n');
};
// The broken and the fixed cases, in the words of the gate. The page heads each list with one form for one case and for many,
// and says "passed no baseline run" where the gate says "failed every baseline run".
const MOVED = /^(?:(?:Broken|Possibly broken) cases? \(\d+\)\. |Cases? that now always needs? a human \(\d+\)\. |\d+ cases? (?:failed|needed a human in|had no result in) ).*:(?:\n- .*)*$/gm;
const NOT_RUN = / (\d+ cases? ha(?:s|ve) no result in any candidate run\. .*)$/;
// A name that holds backticks gets a longer fence in the gate's Markdown.
const span = (id) => {
  const fence = '`'.repeat(Math.max(0, ...(id.match(/`+/g) ?? []).map((run) => run.length)) + 1);
  const pad = /^[` ]|[` ]$/.test(id) ? ' ' : '';
  return `${fence}${pad}${id}${pad}${fence}`;
};
const asMoved = ({ title, rows, more }) => {
  const [n, what] = [rows.length + more, title.replace(/^(?:Possibly broken\. )?Cases that /, '')];
  const [s, they] = n === 1 ? ['', 'It'] : ['s', 'They'];
  const chance = title.startsWith('Possibly') ? ', which chance can do with this many runs:' : ':';
  const head = what.startsWith('passed every') ? `${title.startsWith('Possibly') ? 'Possibly broken' : 'Broken'} case${s} (${n}). ${they} ${what}${chance}`
    : what.startsWith('needed a human in no') ? `Case${s} that now always need${s ? '' : 's'} a human (${n}). ${they} needed one in no baseline run and in every candidate run${chance}`
      : `${n} case${s} ${what.replace('passed no baseline run and every', 'failed every baseline run and passed every')}:`;
  return [head, ...rows.map(([id, mark]) => `- ${span(id)}${mark}`), ...(more ? [`- and ${more} more`] : [])].join('\n');
};
ran.behind = 0;
ran.sentences = 0;
ran.lists = 0;
ran.moved = 0;
ran['not run'] = 0;
let quiet = 0;
for (const [family, name] of FILES.filter(([f, n]) => f === 'gate-noise' && existsSync(join(ROOT, f, n, 'expected-summary.md')))) {
  if (['--anchor', '--score-direction'].some((a) => read(family, name, 'args.json').includes(a))) continue;
  test(`which cases got worse in ${name}`, async () => {
    const [a, b] = await Promise.all(['baseline', 'candidate'].map((side) => verifyReceiptBytes(new Uint8Array(readFileSync(join(ROOT, family, name, `${side}.tallylock.json`))))));
    const got = compareReceipts(a, b);
    const { compare } = read(family, name, 'expected.json');
    if (got.failed) assert.deepEqual(got.failed, { baseline: compare.baseline.failed, candidate: compare.candidate.failed });
    // The page shows the falling cases of a claim that held, too, as `tallylock compare --claims` does. The gate does not.
    const held = ({ title }) => title && got.claims[title.includes('human') ? 'interventions' : 'pass_rate'].state === 'not_worse';
    const mine = caseLists(got).filter(({ title }) => !title || title.endsWith(' often'));
    quiet += mine.filter(held).length;
    const said = mine.filter((list) => !held(list)).map(asGate);
    assert.deepEqual(said, (readFileSync(join(ROOT, family, name, 'expected-summary.md'), 'utf8').match(LISTS) ?? []).map(firstTen));
    for (const text of said) ran[text.includes(' often (') ? 'lists' : 'sentences'] += 1;
    const moved = caseLists(got).filter(({ title }) => title && !title.endsWith(' often')).map(asMoved);
    assert.deepEqual(moved, readFileSync(join(ROOT, family, name, 'expected-summary.md'), 'utf8').match(MOVED) ?? []);
    ran.moved += moved.length;
    // That cases were not run is said once, with the same claim as in the gate's reasons.
    const NAMES = { pass_rate: 'Pass rate', interventions: 'Human intervention rate' };
    const told = read(family, name, 'expected.json').reasons.filter((r) => NOT_RUN.test(r.detail)).map((r) => [NAMES[r.claim], NOT_RUN.exec(r.detail)[1]]);
    assert.deepEqual(claimRows(got).flatMap((row) => row.lines.filter((line) => NOT_RUN.test(` ${line}`)).map((line) => [row.name, line])), told);
    ran['not run'] += told.length;
    // How many cases are behind a claim that got worse, as the gate's reason says it.
    for (const { code, claim, detail } of read(family, name, 'expected.json').reasons) {
      const behind = code === 'claim_worse' && claim !== 'cost' && / (\d+ of \d+ cases? (?:passed|needed) [^.,]*(?:\. \d+ of them [^.]*)?)/.exec(detail);
      if (!behind) continue;
      const { lines } = claimRows(got).find((row) => row.name === { pass_rate: 'Pass rate', interventions: 'Human intervention rate' }[claim]);
      assert.ok(lines.some((line) => line.startsWith(behind[1])), `${behind[1]} in ${JSON.stringify(lines)}`);
      ran.behind += 1;
    }
  });
}
test('both kinds were there, and so were the falling cases of a claim that held', () => assert.ok(ran.sentences >= 15 && ran.lists >= 12 && ran.moved >= 20 && ran['not run'] >= 3 && ran.behind >= 9 && quiet >= 2, JSON.stringify([ran, quiet])));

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
