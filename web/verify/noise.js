// The noise rule of 0.3 (V0.3_FLAGSHIP.md, Part 1): is the candidate worse than the baseline, or is
// it noise? Everything here is an exact integer or an exact fraction [n, d] of BigInt.

import { atto, tRowFor } from './claim.js';
import { canonicalize } from './canonical.js';
import { utf8Compare } from './protocol.js';
import { differs } from './reimport.js';

const ATTO = 10n ** 18n;
const MILLION = 10n ** 6n;
const LIST_MAX = 50;
const WORK_MAX = 1n << 22n;
export const RUNS_MIN = 3;
// Student t for one-sided 0.5%, on the rows of the claim table (df 1 to 30, 40, 50, 60, 80, 100, 120).
const T_ROW_DF = [...Array(30).keys()].map((i) => i + 1).concat(40, 50, 60, 80, 100, 120);
const T995 = ('63.6567412 9.9248432 5.8409093 4.6040949 4.0321430 3.7074280 3.4994833 3.3553873 3.2498355 3.1692727 3.1058065 3.0545396 '
  + '3.0122758 2.9768427 2.9467129 2.9207816 2.8982305 2.8784405 2.8609346 2.8453397 2.8313596 2.8187561 2.8073357 2.7969395 2.7874358 '
  + '2.7787145 2.7706830 2.7632625 2.7563859 2.7499957 2.7044593 2.6777933 2.6602830 2.6386906 2.6258905 2.6174211').split(' ');
// The table value for the largest row at or below df (df >= 1), as a decimal string. The claim table cuts
// its value for 17 where this rule rounds it.
export const tValue = (level, df) => {
  const row = tRowFor(df);
  return level === '2.5' ? (row[0] === 17 ? '2.1098156' : row[1]) : T995[T_ROW_DF.indexOf(row[0])];
};
// The two claims that count case runs (1.3, 1.4): test D's level as p <= 1/limit and as z (times 10^18),
// test B's level, and which case runs went well.
export const PASS = { limit: 40n, z: atto('1.959963984540054'), broken: 100n, good: (cr) => cr.verdict.map((v) => v === 'pass') };
export const HUMAN = { limit: 200n, z: atto('2.5758293035489004'), broken: 200n, good: (cr) => cr.interventions.map((n) => n === 0) };
const GUARD_LEVEL = '2.5';
const APART = HUMAN; // N-8c: test D at 0.5%, the level of the interventions
const APART_LEVEL = '0.5';
const COST_LEVEL = '0.5';

const gcd = (a, b) => {
  a = a < 0n ? -a : a;
  while (b) [a, b] = [b, a % b];
  return a;
};
// Fractions: d > 0, in lowest terms.
export const frac = (n, d = 1n) => {
  const g = gcd(n, d);
  return [n / g, d / g];
};
const add = (a, b) => frac(a[0] * b[1] + b[0] * a[1], a[1] * b[1]);
const sub = (a, b) => frac(a[0] * b[1] - b[0] * a[1], a[1] * b[1]);
const mul = (a, b) => frac(a[0] * b[0], a[1] * b[1]);
const above = (a, b) => a[0] * b[1] > b[0] * a[1];
const most = (a, b) => (above(a, b) ? a : b);
const ZERO = [0n, 1n];
const decimal = (s) => frac(atto(s), ATTO);
// N-8a: the largest loss the comparison may miss (--min-detectable), and the same bound for costs.
export const MIN_DETECTABLE = [1n, 10n];
const COST_DETECTABLE = [1n, 4n];

// A loss of at least this share of K cases is a loss of at least this many cases.
const wholeCases = (K, [n, d]) => (BigInt(K) * n + d - 1n) / d;

export function choose(n, k) {
  if (k < 0 || k > n) return 0n;
  let c = 1n;
  for (let i = 1; i <= Math.min(k, n - k); i++) c = (c * BigInt(n - i + 1)) / BigInt(i);
  return c;
}

// p = n/d as a decimal string, rounded up to 4 places.
const pText = (n, d) => {
  const q = (n * 10000n + d - 1n) / d;
  return `${q / 10000n}.${(q % 10000n).toString().padStart(4, '0')}`;
};

// (p[0] + p[1] x + ...)^times, by the recurrence P Q' = times P' Q. p[0] is not 0.
function power(p, times) {
  const d = p.length - 1;
  const q = [p[0] ** BigInt(times)];
  for (let k = 1; k <= d * times; k++) {
    let s = 0n;
    for (let j = 1; j <= Math.min(d, k); j++) s += BigInt((times + 1) * j - k) * p[j] * q[k - j];
    q.push(s / (BigInt(k) * p[0]));
  }
  return q;
}

function product(a, b) {
  const out = Array(a.length + b.length - 1).fill(0n);
  a.forEach((x, i) => b.forEach((y, j) => { out[i + j] += x * y; }));
  return out;
}

const first = (m, nA) => Math.max(0, m - nA);
// The ways to give y = first, first + 1, ... of a case's m passes to the candidate.
const waysOf = (m, nA, nB) => Array.from({ length: Math.min(m, nB) - first(m, nA) + 1 }, (_, i) => choose(m, first(m, nA) + i) * choose(nA + nB - m, nB - first(m, nA) - i));

// N-4: does a table of K cases, with `size` the sum of min(m, nB), stay in the work bound?
const small = (K, size, all) => BigInt(K) * BigInt(all.toString(2).length) * BigInt(size + 1) <= WORK_MAX;
// N-4: the normal form with a continuity correction, for a candidate total S. M is the sum of m and
// q the sum of m (n - m), so E = nB M / n and V = nA nB q / (n^2 (n - 1)); squared to stay exact.
function normalBeyond(S, M, q, nA, nB, level) {
  const [n, a, b] = [BigInt(nA + nB), BigInt(nA), BigInt(nB)];
  const gap = 2n * b * BigInt(M) - 2n * n * BigInt(S) - n;
  return gap > 0n && gap ** 2n * (n - 1n) * ATTO ** 2n >= 4n * level.z ** 2n * a * b * q;
}

// How small a drop can look like noise, as a share of the candidate's case runs in whole millionths, rounded up. null with too
// few runs, or when no loss is large enough. The least visible one is d more failed runs, each in a case that passed
// everywhere else. Each adds nA/n to the excess and nA nB/n^2 to the variance of the table with this q. The smallest d that
// the normal form calls worse counts. times: for so many times the runs, when the cases scatter as they did.
export function leastDrop(q, nA, nB, K, level, times = 1n) {
  if (Math.min(nA, nB) < RUNS_MIN) return null;
  const [n, a, b] = [BigInt(nA + nB), BigInt(nA), BigInt(nB)];
  const noticed = (d) => {
    const gap = 2n * a * d - n;
    return gap > 0n && gap ** 2n * (n - 1n) * ATTO ** 2n >= 4n * level.z ** 2n * a * b * (times * q + d * (n - 1n));
  };
  let [low, high] = [0n, 1n];
  while (!noticed(high)) [low, high] = [high, 2n * high];
  while (high - low > 1n) {
    const mid = (low + high) / 2n;
    if (noticed(mid)) high = mid;
    else low = mid;
  }
  const slots = times * b * BigInt(K);
  return high <= slots ? [(high * MILLION + slots - 1n) / slots, MILLION] : null;
}

// Test D (1.3): given the passes m of each case over both sides, is the candidate's share S this low by
// chance? x and y are the passes per case, nA and nB the runs.
export function dropTest(x, y, nA, nB, level) {
  const n = nA + nB;
  const groups = new Map();
  let S = 0, M = 0, K = 0, size = 0, q = 0n;
  x.forEach((v, i) => {
    const m = v + y[i];
    if (m === 0 || m === n) return;
    groups.set(m, (groups.get(m) ?? 0) + 1);
    S += y[i];
    M += m;
    K += 1;
    size += Math.min(m, nB);
    q += BigInt(m * (n - m));
  });
  const all = choose(n, nB);
  const exact = small(K, size, all);
  const out = { method: exact ? 'exact' : 'normal', informative: K, observed: S, p: null, significant: false };
  if (!exact) return { ...out, significant: normalBeyond(S, M, q, nA, nB, level) };
  let low = 0;
  let dist = [1n];
  for (const [m, count] of groups) {
    low += first(m, nA) * count;
    dist = product(dist, power(waysOf(m, nA, nB), count));
  }
  const ways = all ** BigInt(K);
  const tail = dist.slice(0, S - low + 1).reduce((a, b) => a + b, 0n);
  return { ...out, p: pText(tail, ways), significant: tail * level.limit <= ways };
}

// Count, mean and sum of squared distances from the mean.
function moments(list) {
  const n = BigInt(list.length);
  const mean = mul(list.reduce(add, ZERO), [1n, n]);
  return { n, mean, squares: list.reduce((s, v) => add(s, mul(sub(v, mean), sub(v, mean))), ZERO) };
}

// gap >= t * sqrt(spread), for gap > 0, squared.
function beyondT(gap, spread, t) {
  const bar = decimal(t);
  return gap[0] > 0n && !above(mul(mul(bar, bar), spread), mul(gap, gap));
}

// One-sided pooled t test on run totals, given as count, sum and sum of squares: is B below A?
function fell(A, B) {
  const df = A.n + B.n - 2n;
  const pooled = mul(add(...[A, B].map((s) => frac(s.n * s.squares - s.sum * s.sum, s.n))), [1n, df]);
  const spread = mul(pooled, add([1n, A.n], [1n, B.n]));
  return beyondT(sub(frac(A.sum, A.n), frac(B.sum, B.n)), spread, tValue(GUARD_LEVEL, Number(df)));
}

const sums = (list) => list.reduce((s, v) => ({ n: s.n + 1n, sum: s.sum + BigInt(v), squares: s.squares + BigInt(v * v) }), { n: 0n, sum: 0n, squares: 0n });
const without = (s, v) => ({ n: s.n - 1n, sum: s.sum - BigInt(v), squares: s.squares - BigInt(v * v) });

// N-5: the run totals of the two sides must differ too, with all runs or without up to half of the
// candidate's, the lowest ones.
function guardAgrees(a, b) {
  const A = sums(a);
  let B = sums(b);
  if (fell(A, B)) return true;
  for (const v of [...b].sort((p, q) => p - q).slice(0, Math.floor(b.length / 2))) {
    B = without(B, v);
    if (fell(A, B)) return true;
  }
  return false;
}
export function runGuard(a, b) {
  if (Math.min(a.length, b.length) < RUNS_MIN) return 'not_possible';
  return guardAgrees(a, b) ? 'agrees' : 'disagrees';
}

// P(at least `broken` of J cases by chance), as [n, d] that are not reduced: chance breaks a case once in `all`.
function brokenTail(J, broken, all) {
  const miss = all - 1n;
  // 1 - P(fewer): add up the shorter side.
  let sum = 0n;
  const ways = all ** BigInt(J);
  if (broken <= J - broken) {
    let term = miss ** BigInt(J);
    for (let k = 0; k < broken; k++) {
      sum += term;
      term = (term * BigInt(J - k)) / (BigInt(k + 1) * miss);
    }
    sum = ways - sum;
  } else {
    let term = 1n;
    for (let k = J; k >= broken; k--) {
      sum += term;
      term = (term * BigInt(k) * miss) / BigInt(J - k + 1);
    }
  }
  return [sum, ways];
}

// Would test B notice c broken cases beside `settled` others?
function notices(settled, c, all, level) {
  const [sum, ways] = brokenTail(settled + c, c, all);
  return sum * level.broken <= ways;
}

// Build note 23: the smallest equal number of runs a side with which test B would notice `most` broken cases.
export function runsNeeded(settled, most, level) {
  let n = RUNS_MIN;
  while (!notices(settled, most, choose(2 * n, n), level)) n += 1;
  return n;
}

// Test B (1.3): of the cases that passed as often as the baseline ran, how many passed only there?
// With `cases`, also N-6a: the fewest broken cases, of `cases`, it would notice beside the rest, or null.
export function brokenTest(x, y, nA, nB, level, cases = 0) {
  let J = 0, broken = 0;
  x.forEach((v, i) => {
    if (v + y[i] === nA) J += 1;
    if (v === nA && y[i] === 0) broken += 1;
  });
  const all = choose(nA + nB, nB);
  const [sum, ways] = brokenTail(J, broken, all);
  const seenBy = (c) => notices(J - broken, c, all, level);
  // One more broken case can only lower the tail, so halving finds the smallest.
  let [low, high] = [0, 1];
  while (high < cases && !seenBy(high)) [low, high] = [high, Math.min(2 * high, cases)];
  while (high - low > 1) {
    const mid = (low + high) >> 1;
    if (seenBy(mid)) high = mid;
    else low = mid;
  }
  const seen = cases > 0 && seenBy(high) ? high : null;
  return { eligible: J, broken, p: pText(sum, ways), significant: sum * level.broken <= ways, seen };
}

const rateOf = (passes, runs, K) => frac(BigInt(passes), BigInt(runs) * BigInt(K));
const perCase = (rows, K) => rows.reduce((sum, row) => sum.map((v, i) => v + (row[i] ? 1 : 0)), Array(K).fill(0));
const perRun = (rows) => rows.map((row) => row.filter(Boolean).length);
const sum = (list) => list.reduce((a, b) => a + b, 0);

// N-8c: is one run total below the others by more than their spread explains? Two have no spread worth the name.
function farBelow(total, rest) {
  if (rest.n < BigInt(RUNS_MIN)) return true;
  const variance = mul(frac(rest.n * rest.squares - rest.sum * rest.sum, rest.n), [1n, rest.n - 1n]);
  return beyondT(sub(frac(rest.sum, rest.n), [BigInt(total), 1n]), mul(variance, frac(rest.n + 1n, rest.n)), tValue(APART_LEVEL, Number(rest.n) - 1));
}

// N-8c: the places of the lowest baseline runs that stand apart from those above them and without which the
// candidate would be worse, as few as will do, or none. Equal totals stay in the order of the plan.
function hidingRuns(ra, rb, K, tol, level) {
  const [ta, tb, y] = [perRun(ra), perRun(rb), perCase(rb, K)];
  const order = ta.map((_, i) => i).sort((i, j) => ta[i] - ta[j] || i - j);
  let left = sums(ta);
  for (let j = 1; j <= Math.floor(ta.length / 2); j++) {
    const low = order[j - 1];
    left = without(left, ta[low]);
    if (!farBelow(ta[low], left)) continue;
    const rest = order.slice(j);
    const x = perCase(rest.map((i) => ra[i]), K);
    if (!dropTest(x, perCase([ra[low]], K), rest.length, 1, APART).significant) continue;
    if (!above(sub(rateOf(sum(x), rest.length, K), rateOf(sum(y), rb.length, K)), tol)) continue;
    if (brokenTest(x, y, rest.length, rb.length, level).significant
      || (dropTest(x, y, rest.length, rb.length, level).significant && guardAgrees(rest.map((i) => ta[i]), tb))) return order.slice(0, j).sort((p, q) => p - q);
  }
  return [];
}

// One counting claim. baseline and candidate are the shares that went well; drop is how far they fell.
function countClaim(a, b, K, tol, level) {
  const [ra, rb] = [a.map(level.good), b.map(level.good)];
  const [nA, nB] = [a.length, b.length];
  const [x, y] = [perCase(ra, K), perCase(rb, K)];
  const [ta, tb] = [perRun(ra), perRun(rb)];
  const [base, cand] = [rateOf(sum(x), nA, K), rateOf(sum(y), nB, K)];
  const drop = sub(base, cand);
  const beyond = above(drop, tol);
  const d = dropTest(x, y, nA, nB, level);
  const guard = runGuard(ta, tb);
  const byD = d.significant && guard === 'agrees';
  const broken = brokenTest(x, y, nA, nB, level, K);
  const { significant: byB, seen } = broken;
  const scatter = x.reduce((s, v, i) => s + BigInt((v + y[i]) * (nA + nB - v - y[i])), 0n);
  const out = {
    state: 'not_worse', reason: null, better: false, by: [byD ? 'D' : null, byB ? 'B' : null].filter(Boolean), notes: [], disagree: null,
    baseline: base, candidate: cand, drop, tolerance: tol, test: d, guard, broken, seen, half_width: leastDrop(scatter, nA, nB, K, level), half_width_4x: leastDrop(scatter, nA, nB, K, level, 4n), per_case: { x, y },
  };
  // A-6: the mean rose, and a test with the sides swapped is significant.
  out.better = drop[0] < 0n && ((dropTest(y, x, nB, nA, level).significant && runGuard(tb, ta) === 'agrees')
    || brokenTest(y, x, nB, nA, level).significant);
  // N-8 to N-10. A loss the test could not have noticed is not a pass, unless the claim is better (N-8a).
  if (byB && !beyond) out.notes.push('cases_broken');
  if (byD && !beyond) out.notes.push('drop_within_tolerance');
  if ((byD || byB) && beyond) out.state = 'worse';
  else if (out.better) out.state = 'not_worse';
  else if (seen === null || BigInt(seen) > wholeCases(K, most(MIN_DETECTABLE, tol))) {
    // Build note 23: any other case that was not the same in every run can be one that counts next time.
    const loss = Number(wholeCases(K, most(MIN_DETECTABLE, tol)));
    return { ...out, state: 'unknown', reason: 'too_few_runs', asked: loss, needed: runsNeeded(Math.min(d.informative - broken.broken, K - loss), loss, level) };
  } else if (beyond) {
    out.state = 'unclear';
    // N-8b: more than case noise, but not in every run.
    if (d.significant && guard === 'disagrees') out.disagree = { side: 'candidate', runs: [] };
  }
  const hiding = out.state === 'worse' || Math.min(nA, nB) < RUNS_MIN ? [] : hidingRuns(ra, rb, K, tol, level);
  if (hiding.length) {
    Object.assign(out, { state: 'unclear', better: false, disagree: { side: 'baseline', runs: hiding }, notes: out.notes.filter((n) => n !== 'drop_within_tolerance') });
  }
  if (out.disagree) out.notes.push('runs_disagree');
  return out;
}

const passes = (cr) => cr.verdict.filter((v) => v === 'pass').length;
const money = (cr) => {
  let known = 0n, unknown = 0;
  cr.cost.forEach((c, k) => {
    if (c === null || cr.verdict[k] === 'missing') unknown += 1;
    else known += atto(c);
  });
  return { known, unknown, finished: BigInt(passes(cr)) };
};
const perTask = (runs) => runs.filter((r) => r.finished > 0n).map((r) => frac(r.known, r.finished * ATTO));
const costSide = (crs) => {
  const runs = crs.map(money);
  const finished = runs.reduce((s, r) => s + r.finished, 0n);
  return {
    per: finished === 0n ? null : frac(runs.reduce((s, r) => s + r.known, 0n), finished * ATTO),
    bound: runs.some((r) => r.unknown > 0),
    // N-7: a run is usable when it finished a task and has no unknown cost. known: usable or not.
    usable: perTask(runs.filter((r) => r.unknown === 0)),
    known: perTask(runs),
  };
};

// N-7: one-sided Welch test that b is above a, with the degrees of freedom rounded down. {significant,
// wide}: wide(bound) is true when the half width of the interval is over the bound.
export function welch(a, b, level) {
  const [A, B] = [moments(a), moments(b)];
  const [va, vb] = [A, B].map((s) => mul(s.squares, [1n, s.n * (s.n - 1n)]));
  const spread = add(va, vb);
  const gap = sub(B.mean, A.mean);
  if (spread[0] === 0n) return { significant: gap[0] > 0n, wide: () => false, flat: true };
  const under = add(mul(mul(va, va), [1n, A.n - 1n]), mul(mul(vb, vb), [1n, B.n - 1n]));
  const top = mul(spread, spread);
  const t = tValue(level, Number((top[0] * under[1]) / (top[1] * under[0])));
  const half = mul(mul(decimal(t), decimal(t)), spread);
  return { significant: beyondT(gap, spread, t), wide: (bound) => above(half, mul(bound, bound)) };
}

function costClaim(a, b, tol) {
  const [A, B] = [costSide(a), costSide(b)];
  const out = {
    state: 'not_worse', reason: null, better: false, notes: [], baseline: A.per, candidate: B.per, tolerance: tol,
    // usable: the runs the test looks at. For a bound that is every run with a known cost per task.
    bounds: [A.bound, B.bound], usable: [A.usable.length, (B.bound ? B.known : B.usable).length],
  };
  const lacking = { ...out, state: 'unknown', reason: 'cost_unknown' };
  if (A.per === null || A.bound) return lacking;
  if (B.per === null) return { ...out, state: 'worse' };
  const beyond = above(B.per, mul(A.per, add([1n, 1n], tol)));
  const few = { ...out, state: 'unknown', reason: 'too_few_runs' };
  if (A.usable.length < RUNS_MIN) return few;
  // A true cost can only be above its lower bound, so known costs that are worse are enough.
  if (B.bound) {
    const { significant, flat } = welch(A.usable, B.known, COST_LEVEL);
    return beyond && B.known.length >= RUNS_MIN && significant ? { ...out, state: 'worse', flat } : lacking;
  }
  if (B.usable.length < RUNS_MIN) return few;
  const test = welch(A.usable, B.usable, COST_LEVEL);
  // Every run of a side cost the same, on both sides.
  out.flat = test.flat;
  if (beyond && test.significant) return { ...out, state: 'worse' };
  if (test.significant && above(B.per, A.per)) out.notes.push('drop_within_tolerance');
  if (above(A.per, B.per) && welch(B.usable, A.usable, COST_LEVEL).significant) return { ...out, better: true };
  // N-8a. A baseline that cost nothing has no share to measure.
  if (A.per[0] > 0n && test.wide(mul(A.per, most(COST_DETECTABLE, tol)))) return few;
  return { ...out, state: beyond ? 'unclear' : 'not_worse' };
}

// A candidate run whose main export file is also a baseline run's is a copy, not a new run (0.2 G-14).
const firstFile = (r) => r.cr.source.files[0].sha256;
const copies = (a, b) => {
  const first = new Map();
  for (const r of a) if (!first.has(firstFile(r))) first.set(firstFile(r), r.seq);
  return b.filter((r) => first.has(firstFile(r))).map((r) => ({ seq: r.seq, same_as: first.get(firstFile(r)) }));
};

// The attempts of a whole file that gave no results.
const lost = ({ line_hashes: all, runs }) => all.length - runs.length;

// r3.6: where the baseline's cases stand in the candidate's lock, or null when the two locks do not fit.
// The candidate may have more cases. Any other difference but the tolerance keeps them apart.
function places(a, b) {
  const where = new Map(b.set.case_ids.map((id, i) => [id, i]));
  const at = a.set.case_ids.map((id) => where.get(id));
  const grown = where.size > at.length && !at.includes(undefined);
  const rest = (lock) => canonicalize(Object.fromEntries(Object.entries(lock).filter(([k]) => k !== 'tolerance' && !(grown && k === 'set'))));
  return rest(a) === rest(b) ? at : null;
}
const valid = (res) => res.integrity === 'intact' && res.proofs.proof_mismatch_kind === null && res.import.state !== 'inconsistent'
  && !differs(res.reimport);

// What decides about each case of a deepeval-test-run-v2 lock over all runs of a side: in how many runs it passed or failed, and
// its metrics by name, each with its thresholds and in how many of these runs that one decided. One that was always marked flaky
// has no threshold here. A case that something else decided has no metric. One with only errors and no metric is not here.
function yardsticks(lock, runs) {
  const found = new Map();
  for (const { cr: { tool, verdict } } of runs) {
    tool.case_metrics.forEach((own, k) => {
      const decided = ['pass', 'fail'].includes(verdict[k]) ? 1 : 0;
      if (!own?.length && !decided) return;
      const id = lock.set.case_ids[k];
      if (!found.has(id)) found.set(id, { runs: 0, metrics: new Map() });
      const mine = found.get(id);
      mine.runs += decided;
      for (const { name, threshold, flaky } of own.map((i) => tool.metrics[i])) {
        if (!mine.metrics.has(name)) mine.metrics.set(name, new Map());
        const limits = mine.metrics.get(name);
        if (!flaky) limits.set(threshold, (limits.get(threshold) ?? 0) + decided);
      }
    });
  }
  return found;
}
const inOrder = (limits) => [...limits.keys()].sort((a, b) => (a === null) - (b === null) || a - b || utf8Compare(a, b));
const inWords = (limits) => limits.map((limit) => limit ?? 'no threshold').join(' and ');
const inNumbers = (limits, limit, words, a, runs, noun, b, others) => [`${limits.size > 1 ? `${inWords([limit])} ` : ''}${words} ${a} of ${runs} ${noun}${
  runs === 1 ? '' : 's'}`, `in ${b} of ${others}`, true];

// How a metric decided before and how it decides now, and whether these are numbers, where one case alone shows a change. Another
// threshold always counts. A metric that is gone or new counts when it decided in every run of one side, and in half of the runs of
// the other or fewer: the metrics of an agent's tools come and go.
function inOneCase([runs, old], [others, now]) {
  const always = (all, limits) => limits?.size > 0 && [...limits.values()].includes(all);
  const [was, is] = [old, now].map((limits) => (limits ? inWords(inOrder(limits)) : null));
  if ((was && is && was !== is) || (!is && always(runs, old)) || (!was && always(others, now))) return [[was, is, false]];
  if (!was || !is || !runs || !others) return [];
  return inOrder(old).map((limit) => [limit, old.get(limit), now.get(limit)]).filter(([, a, b]) => (a === runs && 2 * b <= others) || (b === others && 2 * a <= runs))
    .map(([limit, a, b]) => inNumbers(old, limit, 'in', a, runs, 'run', b, others));
}

// The same for the results of many cases together, where no case alone shows a change, and in how many cases. Each threshold counts
// over the cases that have it in some run of one side or the other. It is named when its share of their results differs by a fifth or
// more, and by 5 or more on the side with more results.
function inAll(cases) {
  const limits = new Map(cases.flat().flatMap(([, own]) => [...own?.keys() ?? []]).map((limit) => [limit]));
  return inOrder(limits).flatMap((limit) => {
    const mine = cases.filter((sides) => sides.some(([, own]) => own?.has(limit)));
    const [[runs, a], [others, b]] = [0, 1].map((k) => mine.reduce(([n, ran], sides) => [n + sides[k][0], ran + (sides[k][1]?.get(limit) ?? 0)], [0, 0]));
    const apart = Math.abs(a * others - b * runs);
    return 5 * apart >= runs * others && apart >= 5 * Math.min(runs, others) ? [[...inNumbers(limits, limit, 'decided in', a, runs, 'result', b, others), mine.length]] : [];
  });
}

// metrics_changed: what does not decide in the same way about the cases that both sides have, the most cases first: the name of the
// metric, how it decided before and now (null: it is not there, '': it never decides), whether these are numbers, and in how many
// cases. metrics_unknown: those of a run are not in its case results, because they are more than those hold.
export function otherMetrics(A, B, later) {
  const metrics = [A.runs, later].map((side) => side.map(({ cr }) => cr.tool?.metrics));
  const [before, now] = metrics.flat().every(Boolean) ? [yardsticks(A.lock, A.runs), yardsticks(B.lock, later)] : [new Map(), new Map()];
  const both = A.lock.set.case_ids.filter((id) => before.has(id) && now.has(id)).map((id) => [before.get(id), now.get(id)]);
  const found = [];
  for (const name of [...new Set(both.flat().flatMap((side) => [...side.metrics.keys()]))].sort(utf8Compare)) {
    const [alone, rest] = [new Map(), []];
    for (const sides of both.map((pair) => pair.map((side) => [side.runs, side.metrics.get(name)]))) {
      const changes = inOneCase(...sides);
      for (const change of changes) {
        const key = JSON.stringify(change);
        alone.set(key, [...change, (alone.get(key)?.[3] ?? 0) + 1]);
      }
      if (!changes.length && sides[0][0] && sides[1][0]) rest.push(sides);
    }
    for (const [was, is, numbers, cases] of [...inAll(rest), ...alone.values()]) found.push({ name, was, is, numbers, cases });
  }
  return { metrics_changed: found.sort((a, b) => b.cases - a.cases), metrics_unknown: metrics.every((side) => side.length) && metrics.flat().includes(null) };
}

// Compare two results of verifyReceiptBytes. reason: null, or the first thing that keeps the two files from being
// compared, with claims null. data_changed: both sets carry a digest of their test data, and the two differ. dataset_changed:
// the same for the dataset files that the plans recorded. metrics_changed, metrics_unknown: see otherMetrics.
export function compareReceipts(base, cand) {
  const out = { reason: null, side: null, same_plan: false, runs: null, failed: null, lost_runs: null, in_file: null, cases: null, added_cases: 0, added_passed: 0, data_changed: false, dataset_changed: false, metrics_changed: [], metrics_unknown: false, data_known: 'none', copies: [], claims: null };
  // foreign: that side is no receipt file at all.
  const stop = (reason, side = null, foreign = false) => ({ ...out, reason, side, foreign });
  if (!valid(base)) return stop('not_valid', 'baseline', base.foreign);
  if (!valid(cand)) return stop('not_valid', 'candidate', cand.foreign);
  const [A, B] = [base.evidence, cand.evidence];
  if (A.lock === null && B.lock === null) {
    // one_record: the runs in each file of one plan, or [] when neither is the other with more runs.
    const last = Math.min(A.line_hashes.length, B.line_hashes.length) - 1;
    const both = A.line_hashes[last] === B.line_hashes[last] ? [base.attempts_in_file, cand.attempts_in_file] : [];
    return { ...stop('no_lock'), one_record: A.plan_id === B.plan_id ? both : null };
  }
  if (A.lock === null || B.lock === null) return stop('no_lock', A.lock === null ? 'baseline' : 'candidate');
  const at = places(A.lock, B.lock);
  if (at === null) return stop('different_lock');
  let later = B.runs;
  if (A.plan_id === B.plan_id) {
    // N-1: the candidate must continue the baseline's ledger, and only its later runs are new.
    out.same_plan = true;
    const M = A.line_hashes.length;
    if (B.line_hashes[M - 1] !== A.line_hashes[M - 1]) return stop('forked');
    later = B.runs.filter((r) => r.seq > M);
  }
  const L = A.lock;
  const K = L.set.case_count;
  const own = (column) => column && at.map((i) => column[i]);
  const [a, b] = [A.runs.map((r) => r.cr), later.map(({ cr }) => ({ verdict: own(cr.verdict), cost: own(cr.cost), interventions: own(cr.interventions) }))];
  const [nA, nB] = [a.length, b.length];
  out.runs = { baseline: nA, candidate: nB };
  out.failed = { baseline: lost(A), candidate: lost(B) };
  // For their reasons. The earlier runs of one record are not the candidate's.
  const failedIn = (res, from) => res.attempts.filter((run) => run.outcome !== 'completed' && run.seq > from);
  out.lost_runs = { baseline: failedIn(base, 0), candidate: failedIn(cand, out.same_plan ? A.line_hashes.length : 0) };
  // How many runs a file holds, and how many its plan allows.
  out.in_file = { baseline: [base.attempts_in_file, base.max_attempts], candidate: [cand.attempts_in_file, cand.max_attempts] };
  out.cases = K;
  out.added_cases = B.lock.set.case_count - K;
  out.added_passed = sum(later.map((r) => passes(r.cr))) - sum(b.map(passes));
  const changed = (was, is) => Boolean(was && is) && was !== is;
  out.data_changed = changed(L.set.content_sha256, B.lock.set.content_sha256);
  out.dataset_changed = changed(A.dataset, B.dataset);
  Object.assign(out, otherMetrics(A, B, later));
  // Did both sides, one or none record what the cases ask: the digest of a dataset file, or the one in the lock.
  const pairs = [[A.dataset, B.dataset], [L.set.content_sha256, B.lock.set.content_sha256]];
  out.data_known = pairs.some(([x, y]) => x && y) ? 'both' : pairs.flat().some(Boolean) ? 'one' : 'none';
  out.copies = copies(A.runs, later);
  const few = { state: 'unknown', reason: 'too_few_runs', better: false };
  // N-2: with fewer than 3 runs on a side the tests are shown but decide nothing.
  const claim = (on, typed, fn) => {
    if (!on) return null;
    if (!nA || !nB) return { ...few };
    return { ...fn(decimal(typed)), typed, ...(Math.min(nA, nB) < RUNS_MIN ? few : {}) };
  };
  const tol = L.tolerance;
  out.claims = {
    pass_rate: claim(true, tol.pass_rate, (limit) => countClaim(a, b, K, limit, PASS)),
    cost: claim(L.cost !== null, tol.cost_per_finished_task, (limit) => costClaim(a, b, limit)),
    interventions: claim(L.interventions !== null, tol.intervention_rate, (limit) => countClaim(a, b, K, limit, HUMAN)),
  };
  // An error is no answer, but it counts as failed. A case that is missing has no result.
  const howMany = (runs, hit) => sum(runs.map((cr) => cr.verdict.filter(hit).length));
  const errors = (runs) => ({ errors: howMany(runs, (v) => v === 'error'), results: howMany(runs, (v) => v !== 'missing') });
  const found = { baseline: errors(a), candidate: errors(b) };
  if (found.baseline.errors || found.candidate.errors) out.error_results = found;
  // The cases that no run of a side has a result for. They count as failed there, but nobody ran them. gone: only those
  // that the baseline did run. dead: no run gave an answer, and at least one gave an error, while the baseline had an answer.
  const always = (runs, ...what) => new Set([...Array(K).keys()].filter((i) => runs.length > 0 && runs.every((cr) => what.includes(cr.verdict[i]))));
  const without = (all, others) => [...all].filter((i) => !others.has(i));
  const [never, notNow] = [a, b].map((runs) => always(runs, 'missing'));
  const [silent, silentNow] = [a, b].map((runs) => always(runs, 'missing', 'error'));
  const gone = without(notNow, never);
  const dead = without(silentNow, notNow).filter((i) => !silent.has(i));
  for (const [key, c] of Object.entries(out.claims)) {
    if (!c || !c.per_case) continue;
    const { x, y } = c.per_case;
    // Case IDs are in lock order, which is UTF-8 byte order.
    const some = (name, all) => ({ [name]: all.slice(0, LIST_MAX), left_out: Math.max(0, all.length - LIST_MAX) });
    const ids = (hit) => some('ids', L.set.case_ids.filter((_, i) => hit(x[i], y[i])));
    c.newly_broken = ids((was, now) => was === nA && now === 0);
    c.newly_fixed = ids((was, now) => was === 0 && now === nB);
    c.broken.steady = x.filter((v) => v === nA).length;
    // How far a case moved, in steps of one run in nA times nB. The broken and the fixed ones have their own lists. The
    // third claim counts the runs that needed a human.
    const runs = (n, went) => (key === 'interventions' ? n - went : went);
    const moved = (by) => {
      const all = x.map((was, i) => ({ i, by: Math.abs(was * nB - y[i] * nA) === nA * nB ? 0 : by * (was * nB - y[i] * nA) })).filter((f) => f.by > 0).sort((f, g) => g.by - f.by || f.i - g.i);
      return { count: all.length, ...some('cases', all.map(({ i }) => ({ case: L.set.case_ids[i], baseline: runs(nA, x[i]), candidate: runs(nB, y[i]) }))) };
    };
    c.fell = moved(1);
    c.rose = moved(-1);
    // How many they are, and which of them the lists above name.
    const notRun = (all, named) => ({ count: all.length, cases: all.map((i) => L.set.case_ids[i]).filter((id) => named.has(id)) });
    const listed = new Set([...c.newly_broken.ids, ...c.newly_fixed.ids, ...[...c.fell.cases, ...c.rose.cases].map((r) => r.case)]);
    for (const [name, places] of [['no_result', gone], ['errored', dead]]) if (places.length) c[name] = { broken: places.filter((i) => x[i] === nA && y[i] === 0).length, ...notRun(places, listed) };
    for (const [name, places] of [['no_result', [...never]], ['errored', without(silent, never)]]) {
      const fixed = places.filter((i) => x[i] === 0 && y[i] === nB);
      if (fixed.length) c.newly_fixed[name] = notRun(fixed, new Set(c.newly_fixed.ids));
    }
    delete c.per_case;
    // N-8c: under the numbers of the attempts, which a failed attempt moves on.
    if (c.disagree) c.disagree.runs = c.disagree.runs.map((i) => A.runs[i].seq);
    // The third claim reads the other way: the share of case runs that needed a human.
    if (key === 'interventions') [c.baseline, c.candidate] = [sub([1n, 1n], c.baseline), sub([1n, 1n], c.candidate)];
  }
  return out;
}
export const P_15d439f1 = true; // see version.js
