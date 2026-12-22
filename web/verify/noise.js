// The noise rule of 0.3 (V0.3_FLAGSHIP.md, Part 1): is the candidate worse than the baseline, or is
// it noise? Everything that decides is an exact integer or an exact fraction [n, d] of BigInt.
// Only the printed p of the normal form uses floating point.

import { atto, tRowFor } from './claim.js';
import { canonicalize } from './canonical.js';

const ATTO = 10n ** 18n;
const LIST_MAX = 50;
const WORK_MAX = 1n << 22n;
// Student t for one-sided 1% and 0.5%, on the rows of the claim table (df 1 to 30, 40, 50, 60, 80, 100, 120).
const T_ROW_DF = [...Array(30).keys()].map((i) => i + 1).concat(40, 50, 60, 80, 100, 120);
const T99 = ('31.8205160 6.9645567 4.5407029 3.7469474 3.3649300 3.1426684 2.9979516 2.8964594 2.8214379 2.7637695 2.7180792 2.6809980 '
  + '2.6503088 2.6244941 2.6024803 2.5834872 2.5669340 2.5523796 2.5394832 2.5279770 2.5176480 2.5083246 2.4998667 2.4921595 2.4851072 '
  + '2.4786298 2.4726599 2.4671401 2.4620214 2.4572615 2.4232568 2.4032719 2.3901195 2.3738683 2.3642174 2.3578246').split(' ');
const T995 = ('63.6567412 9.9248432 5.8409093 4.6040949 4.0321430 3.7074280 3.4994833 3.3553873 3.2498355 3.1692727 3.1058065 3.0545396 '
  + '3.0122758 2.9768427 2.9467129 2.9207816 2.8982305 2.8784405 2.8609346 2.8453397 2.8313596 2.8187561 2.8073357 2.7969395 2.7874358 '
  + '2.7787145 2.7706830 2.7632625 2.7563859 2.7499957 2.7044593 2.6777933 2.6602830 2.6386906 2.6258905 2.6174211').split(' ');
// The table value for the largest row at or below df (df >= 1), as a decimal string.
export const tValue = (level, df) => {
  const row = tRowFor(df);
  return level === '2.5' ? row[1] : (level === '1' ? T99 : T995)[T_ROW_DF.indexOf(row[0])];
};
// The two claims that count case runs (1.3, 1.4): test D's level as p <= 1/limit, as z (times 10^15) and
// as a t column; which case runs went well; and whether test B applies.
export const PASS = { limit: 40n, z: 1959963984540054n, t: '2.5', good: (cr) => cr.verdict.map((v) => v === 'pass'), testB: true };
export const HUMAN = { limit: 100n, z: 2326347874040841n, t: '1', good: (cr) => cr.interventions.map((n) => n === 0), testB: false };
const Z_UNIT = 10n ** 15n;
const BROKEN_LIMIT = 100n;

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
const ZERO = [0n, 1n];
const total = (list) => list.reduce((a, b) => a + b, 0n);
const tolerance = (s) => frac(atto(s), ATTO);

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

// The upper tail of the normal distribution beyond z, by the series below 3 and Lentz's continued fraction above.
export function normalTail(z) {
  if (z < 0) return 1 - normalTail(-z);
  const density = Math.exp(-(z * z) / 2) / Math.sqrt(2 * Math.PI);
  if (z < 3) {
    let term = z;
    let sum = z;
    for (let k = 3; term > sum * 1e-17; k += 2) sum += term *= (z * z) / k;
    return 0.5 - density * sum;
  }
  let f = 0;
  for (let k = 200; k > 0; k--) f = k / (z + f);
  return density / (z + f);
}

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

// Test D (1.3): given the passes m of each case over both sides, is the candidate's share S this low
// by chance? x and y are the passes per case, nA and nB the runs. Returns the evidence, with `least`
// the largest S that would have been significant, or null when none is.
export function dropTest(x, y, nA, nB, level) {
  const n = nA + nB;
  const groups = new Map();
  let S = 0, M = 0, K = 0, size = 0;
  x.forEach((v, i) => {
    const m = v + y[i];
    if (m === 0 || m === n) return;
    groups.set(m, (groups.get(m) ?? 0) + 1);
    S += y[i];
    M += m;
    K += 1;
    size += Math.min(m, nB);
  });
  const out = { informative: K, passes: M, observed: S };
  const all = choose(n, nB);
  if (BigInt(K) * BigInt(all.toString(2).length) * BigInt(size + 1) > WORK_MAX) return { ...out, ...normalForm(groups, S, M, nA, nB, level) };
  let low = 0;
  let dist = [1n];
  for (const [m, count] of groups) {
    const from = Math.max(0, m - nA);
    const p = [];
    for (let k = from; k <= Math.min(m, nB); k++) p.push(choose(m, k) * choose(n - m, nB - k));
    low += from * count;
    dist = product(dist, power(p, count));
  }
  const ways = all ** BigInt(K);
  let tail = 0n;
  let at = 0n;
  let least = null;
  dist.forEach((w, i) => {
    tail += w;
    if (tail * level.limit <= ways) least = low + i;
    if (low + i === S) at = tail;
  });
  return { ...out, method: 'exact', p: pText(at, ways), significant: at * level.limit <= ways, least };
}

// N-4: the normal form with a continuity correction, squared so it stays exact.
function normalForm(groups, S, M, nA, nB, level) {
  const [n, a, b] = [BigInt(nA + nB), BigInt(nA), BigInt(nB)];
  let q = 0n;
  let low = 0;
  for (const [m, count] of groups) {
    q += BigInt(count) * BigInt(m) * (n - BigInt(m));
    low += Math.max(0, m - nA) * count;
  }
  // Twice n times (E - s - 1/2), and V = a b q / (n^2 (n - 1)).
  const gap = (s) => 2n * b * BigInt(M) - 2n * n * BigInt(s) - n;
  const beyond = (s) => gap(s) > 0n && gap(s) ** 2n * (n - 1n) * Z_UNIT ** 2n >= 4n * level.z ** 2n * a * b * q;
  // beyond() holds for every s up to some point: find that point by halving.
  let least = low - 1;
  let high = Number((b * BigInt(M)) / n) + 1;
  while (high - least > 1) {
    const mid = (least + high) >> 1;
    if (beyond(mid)) least = mid;
    else high = mid;
  }
  const z = Number(gap(S)) / (2 * Math.sqrt(Number(a * b * q) / Number(n - 1n)));
  return { method: 'normal', p: pText(BigInt(Math.max(1, Math.ceil(normalTail(z) * 1e15))), 10n ** 15n), significant: beyond(S), least: least < low ? null : least };
}

// Mean and sample variance of fractions; the variance needs two or more.
function moments(list) {
  const n = BigInt(list.length);
  const mean = mul(list.reduce(add, ZERO), [1n, n]);
  const variance = n < 2n ? null : mul(list.reduce((s, v) => add(s, mul(sub(v, mean), sub(v, mean))), ZERO), [1n, n - 1n]);
  return { n, mean, variance };
}

// gap / sqrt(spread) >= t, for gap > 0, squared.
function beyondT(gap, spread, t) {
  if (gap[0] <= 0n) return false;
  const bar = tolerance(t);
  return !above(mul(mul(bar, bar), spread), mul(gap, gap));
}

// N-5: the run totals of the two sides must differ too (one-sided pooled t test).
export function runGuard(a, b, level) {
  if (a.length < 3 || b.length < 3) return 'not_possible';
  const [A, B] = [moments(a.map((v) => [BigInt(v), 1n])), moments(b.map((v) => [BigInt(v), 1n]))];
  const pooled = mul(add(mul(A.variance, [A.n - 1n, 1n]), mul(B.variance, [B.n - 1n, 1n])), [1n, A.n + B.n - 2n]);
  const spread = mul(pooled, add([1n, A.n], [1n, B.n]));
  return beyondT(sub(A.mean, B.mean), spread, tValue(level.t, a.length + b.length - 2)) ? 'agrees' : 'disagrees';
}

// Test B (1.3): of the cases that passed as often as the baseline ran, how many passed only there?
export function brokenTest(x, y, nA, nB) {
  let eligible = 0, broken = 0;
  x.forEach((v, i) => {
    if (v + y[i] === nA) eligible += 1;
    if (v === nA && y[i] === 0) broken += 1;
  });
  const [J, b] = [eligible, broken];
  const miss = choose(nA + nB, nB) - 1n;
  // P(at least b of J) = 1 - P(fewer than b): add up the shorter side.
  let sum = 0n;
  const ways = (miss + 1n) ** BigInt(J);
  if (b <= J - b) {
    let term = miss ** BigInt(J);
    for (let k = 0; k < b; k++) {
      sum += term;
      term = (term * BigInt(J - k)) / (BigInt(k + 1) * miss);
    }
    sum = ways - sum;
  } else {
    let term = 1n;
    for (let k = J; k >= b; k--) {
      sum += term;
      term = (term * BigInt(k) * miss) / BigInt(J - k + 1);
    }
  }
  return { eligible, broken, p: pText(sum, ways), significant: sum * BROKEN_LIMIT <= ways };
}

const rateOf = (passes, runs, K) => frac(BigInt(passes), BigInt(runs) * BigInt(K));
// The drop of the mean when S of the informative passes are the candidate's.
const dropAt = (test, S, nA, nB, K) => (S === null ? null : sub(rateOf(test.passes - S, nA, K), rateOf(S, nB, K)));
const perCase = (rows, K) => rows.reduce((sum, row) => sum.map((v, i) => v + (row[i] ? 1 : 0)), Array(K).fill(0));
const perRun = (rows) => rows.map((row) => row.filter(Boolean).length);

// One counting claim. baseline and candidate are the shares that went well; drop is how far they fell.
function countClaim(a, b, K, tol, level) {
  const [ra, rb] = [a.map(level.good), b.map(level.good)];
  const [nA, nB] = [a.length, b.length];
  const [x, y] = [perCase(ra, K), perCase(rb, K)];
  const [ta, tb] = [perRun(ra), perRun(rb)];
  const base = rateOf(x.reduce((p, v) => p + v, 0), nA, K);
  const cand = rateOf(y.reduce((p, v) => p + v, 0), nB, K);
  const drop = sub(base, cand);
  const beyond = above(drop, tol);
  const d = dropTest(x, y, nA, nB, level);
  const guard = runGuard(ta, tb, level);
  const broken = level.testB ? brokenTest(x, y, nA, nB) : null;
  // N-8: B counts without a drop beyond the tolerance only at tolerance 0, or when the broken cases' share is over it.
  const byD = d.significant && guard !== 'disagrees' && beyond;
  const byB = broken !== null && broken.significant && (beyond || tol[0] === 0n || above(rateOf(broken.broken, 1, K), tol));
  // A-6: the same tests with the sides swapped, for wording only.
  const up = dropTest(y, x, nB, nA, level);
  const better = (up.significant && runGuard(tb, ta, level) !== 'disagrees') || (level.testB && brokenTest(y, x, nB, nA).significant);
  const state = byD || byB ? 'worse' : beyond ? 'unclear' : 'not_worse';
  return {
    state, better: state === 'not_worse' && better, by: [byD ? 'D' : null, byB ? 'B' : null].filter(Boolean),
    baseline: base, candidate: cand, drop, test: d, guard, smallest: dropAt(d, d.least, nA, nB, K), broken,
    per_case: level.testB ? { x, y } : undefined,
  };
}

const money = (cr) => {
  let known = 0n, unknown = 0;
  cr.cost.forEach((c, k) => {
    if (c === null || cr.verdict[k] === 'missing') unknown += 1;
    else known += atto(c);
  });
  return { known, unknown, finished: BigInt(cr.verdict.filter((v) => v === 'pass').length) };
};
const costSide = (crs) => {
  const runs = crs.map(money);
  const finished = total(runs.map((r) => r.finished));
  return {
    per: finished === 0n ? null : frac(total(runs.map((r) => r.known)), finished * ATTO),
    bound: runs.some((r) => r.unknown > 0),
    // A run that finished nothing has no cost per finished task.
    usable: runs.filter((r) => r.finished > 0n && r.unknown === 0).map((r) => frac(r.known, r.finished * ATTO)),
  };
};

// N-7: one-sided Welch test at 0.5% on the per-run costs; the degrees of freedom are rounded down.
export function welch(a, b, level) {
  if (a.length < 2 || b.length < 2) return null;
  const [A, B] = [moments(a), moments(b)];
  const [va, vb] = [mul(A.variance, [1n, A.n]), mul(B.variance, [1n, B.n])];
  const spread = add(va, vb);
  const gap = sub(B.mean, A.mean);
  if (spread[0] === 0n) return gap[0] > 0n;
  const under = add(mul(mul(va, va), [1n, A.n - 1n]), mul(mul(vb, vb), [1n, B.n - 1n]));
  const top = mul(spread, spread);
  return beyondT(gap, spread, tValue(level, Number((top[0] * under[1]) / (top[1] * under[0]))));
}

function costClaim(a, b, tol) {
  const [A, B] = [costSide(a), costSide(b)];
  const out = { baseline: A.per, candidate: B.per, bounds: [A.bound, B.bound], usable: [A.usable.length, B.usable.length], better: false };
  if (A.per === null || A.bound) return { ...out, state: 'unknown' };
  if (B.per === null) return { ...out, state: 'worse' };
  const beyond = above(B.per, mul(A.per, add([1n, 1n], tol)));
  // 0.2: the true cost can only be above a lower bound.
  if (B.bound) return { ...out, state: beyond ? 'worse' : 'unknown' };
  const significant = welch(A.usable, B.usable, '0.5');
  return {
    ...out, significant, state: beyond ? (significant ? 'worse' : 'unclear') : 'not_worse',
    better: above(A.per, B.per) && welch(B.usable, A.usable, '0.5') === true,
  };
}

// A candidate run whose main export file is also a baseline run's is a copy, not a new run (0.2 G-14).
const firstFile = (r) => r.cr.source.files[0].sha256;
const copies = (a, b) => b.flatMap((r) => a.filter((x) => firstFile(x) === firstFile(r)).slice(0, 1).map((x) => ({ seq: r.seq, same_as: x.seq })));

const withoutTolerance = (lock) => canonicalize(Object.fromEntries(Object.entries(lock).filter(([k]) => k !== 'tolerance')));
const valid = (res) => res.integrity === 'intact' && res.proofs.proof_mismatch_kind === null && res.import.state !== 'inconsistent';

// Compare two results of verifyReceiptBytes. {reason, same_plan, runs, claims}: reason null, or the
// first thing that keeps the two files from being compared, with claims null.
export function compareReceipts(base, cand) {
  const out = { reason: null, side: null, same_plan: false, runs: null, cases: null, copies: [], claims: null };
  const stop = (reason, side = null) => ({ ...out, reason, side });
  if (!valid(base)) return stop('not_valid', 'baseline');
  if (!valid(cand)) return stop('not_valid', 'candidate');
  const [A, B] = [base.evidence, cand.evidence];
  if (A.lock === null || B.lock === null) return stop('no_lock', A.lock === null ? 'baseline' : 'candidate');
  if (withoutTolerance(A.lock) !== withoutTolerance(B.lock)) return stop('different_lock');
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
  const [a, b] = [A.runs.map((r) => r.cr), later.map((r) => r.cr)];
  out.runs = { baseline: a.length, candidate: b.length };
  out.cases = K;
  out.copies = copies(A.runs, later);
  const none = a.length === 0 || b.length === 0;
  const claim = (on, fn) => (!on ? null : none ? { state: 'unknown', better: false } : fn());
  const tol = L.tolerance;
  out.claims = {
    pass_rate: claim(true, () => countClaim(a, b, K, tolerance(tol.pass_rate), PASS)),
    cost: claim(L.cost !== null, () => costClaim(a, b, tolerance(tol.cost_per_finished_task))),
    interventions: claim(L.interventions !== null, () => countClaim(a, b, K, tolerance(tol.intervention_rate), HUMAN)),
  };
  const p = out.claims.pass_rate;
  if (!none) {
    const { x, y } = p.per_case;
    delete p.per_case;
    const ids = (hit) => {
      const all = L.set.case_ids.filter((_, i) => hit(x[i], y[i]));
      return { ids: all.slice(0, LIST_MAX), left_out: Math.max(0, all.length - LIST_MAX) };
    };
    p.newly_broken = ids((was, now) => was === a.length && now === 0);
    p.newly_fixed = ids((was, now) => was === 0 && now === b.length);
    // The third claim reads the other way: the share of case runs that needed a human.
    const h = out.claims.interventions;
    if (h !== null) [h.baseline, h.candidate] = [sub([1n, 1n], h.baseline), sub([1n, 1n], h.candidate)];
  }
  return out;
}
