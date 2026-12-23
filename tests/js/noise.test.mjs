// The noise rule (0.3 Part 1) against brute force: the reference here enumerates every way to deal a
// case's runs to the two sides and knows none of the formulas in noise.js.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { dropTest, leastDrop, brokenTest, runGuard, welch, tValue, frac, PASS, HUMAN } from '../../web/verify/noise.js';
import { tRowFor } from '../../web/verify/claim.js';

// All subsets of 0..n-1 with k members, as lists.
const subsets = (n, k, from = 0) => (k === 0 ? [[]]
  : Array.from({ length: n - from - k + 1 }, (_, i) => from + i).flatMap((i) => subsets(n, k - 1, i + 1).map((s) => [i, ...s])));

// Counts of deals by the candidate's total: every case's m passes sit in the first m of n runs, and
// each deal hands nB of the n runs to the candidate, case by case.
function deals(ms, n, nB) {
  let counts = new Map([[0, 1n]]);
  const hands = subsets(n, nB);
  for (const m of ms) {
    const next = new Map();
    for (const [s, c] of counts) {
      for (const hand of hands) {
        const y = hand.filter((run) => run < m).length;
        next.set(s + y, (next.get(s + y) ?? 0n) + c);
      }
    }
    counts = next;
  }
  return counts;
}
const tailOf = (counts, S) => [...counts].filter(([s]) => s <= S).reduce((a, [, c]) => a + c, 0n);
const sumOf = (counts) => [...counts].reduce((a, [, c]) => a + c, 0n);
const up4 = (n, d) => {
  let q = 0n;
  while (q * d < n * 10000n) q += 1n;
  return (Number(q) / 10000).toFixed(4);
};

// A small fixed generator (mulberry32), so a failure can be repeated.
function rng(seed) {
  let a = seed;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const int = (r, lo, hi) => lo + Math.floor(r() * (hi - lo + 1));

test('test D agrees with enumeration on random small tables', () => {
  const r = rng(1);
  let significant = 0;
  for (let round = 0; round < 1500; round++) {
    const [nA, nB] = [int(r, 1, 4), int(r, 1, 4)];
    const n = nA + nB;
    const K = int(r, 1, 7);
    const tilt = r();
    const x = Array.from({ length: K }, () => (r() < tilt ? nA : int(r, 0, nA)));
    const y = Array.from({ length: K }, () => (r() < tilt ? 0 : int(r, 0, nB)));
    const useful = x.map((v, i) => [v + y[i], y[i]]).filter(([m]) => m !== 0 && m !== n);
    const counts = deals(useful.map(([m]) => m), n, nB);
    const S = useful.reduce((a, [, v]) => a + v, 0);
    const all = sumOf(counts);
    for (const level of [PASS, HUMAN]) {
      const got = dropTest(x, y, nA, nB, level);
      const tail = tailOf(counts, S);
      assert.equal(got.method, 'exact');
      assert.equal(got.informative, useful.length);
      assert.equal(got.observed, S);
      assert.equal(got.significant, tail * level.limit <= all, JSON.stringify({ x, y, nA, nB }));
      assert.equal(got.p, up4(tail, all));
      if (got.significant) significant += 1;
    }
  }
  assert.ok(significant > 100, `${significant} significant tables`);
});

test('test B agrees with enumeration on random small tables', () => {
  const r = rng(2);
  let significant = 0;
  for (let round = 0; round < 800; round++) {
    const [nA, nB] = [int(r, 1, 4), int(r, 1, 4)];
    const K = int(r, 1, 6);
    const x = Array.from({ length: K }, () => (r() < 0.7 ? nA : int(r, 0, nA)));
    const y = Array.from({ length: K }, () => (r() < 0.6 ? 0 : int(r, 0, nB)));
    const J = x.filter((v, i) => v + y[i] === nA).length;
    const b = x.filter((v, i) => v === nA && y[i] === 0).length;
    // Deal nA of n runs to the baseline; the case looks broken when they are exactly its nA passes.
    const hands = subsets(nA + nB, nA).map((h) => h.every((run) => run < nA));
    let counts = new Map([[0, 1n]]);
    for (let k = 0; k < J; k++) {
      const next = new Map();
      for (const [s, c] of counts) for (const hit of hands) next.set(s + (hit ? 1 : 0), (next.get(s + (hit ? 1 : 0)) ?? 0n) + c);
      counts = next;
    }
    const all = sumOf(counts);
    const tail = all - tailOf(counts, b - 1);
    const got = brokenTest(x, y, nA, nB, PASS);
    assert.deepEqual([got.eligible, got.broken], [J, b]);
    assert.equal(got.significant, tail * 100n <= all);
    assert.equal(got.p, up4(tail, all));
    if (got.significant) significant += 1;
  }
  assert.ok(significant > 100, `${significant} significant tables`);
});

test('the limits are inclusive', () => {
  // 3 and 3 runs: a case with 3 passes and one with 1, all on the baseline side: 10 of 400 deals, 1/40.
  assert.deepEqual([dropTest([3, 1], [0, 0], 3, 3, PASS).p, dropTest([3, 1], [0, 0], 3, 3, PASS).significant], ['0.0250', true]);
  assert.equal(dropTest([3, 1], [0, 0], 3, 3, HUMAN).significant, false);
  // Two cases with 3 passes and one with 1: 10 of 8,000 deals; the 0.5% level is 40 of 8,000.
  assert.equal(dropTest([3, 3, 1], [0, 0, 0], 3, 3, HUMAN).significant, true);
  // One case, 99 runs against 1: 1/100.
  assert.deepEqual(brokenTest([99], [0], 99, 1, PASS), { eligible: 1, broken: 1, p: '0.0100', significant: true, seen: null });
  assert.deepEqual(brokenTest([98], [0], 98, 1, PASS), { eligible: 1, broken: 1, p: '0.0102', significant: false, seen: null });
  // 1.4: 0.5% for interventions, inclusive too.
  assert.deepEqual([99, 198, 199].map((n) => brokenTest([n], [0], n, 1, HUMAN).significant), [false, false, true]);
});

test('one run a side is the exact McNemar test', () => {
  // 10 cases flip down and 2 flip up: P(Bin(12, 1/2) <= 2) = 79/4096.
  const x = [...Array(10).fill(1), 0, 0, 1, 1, 0];
  const y = [...Array(10).fill(0), 1, 1, 1, 1, 0];
  const got = dropTest(x, y, 1, 1, PASS);
  assert.deepEqual([got.informative, got.observed, got.p, got.significant], [12, 2, up4(79n, 4096n), true]);
});

test('Q-2: order, idle cases and fewer passes', () => {
  const r = rng(3);
  for (let round = 0; round < 200; round++) {
    const [nA, nB] = [int(r, 1, 5), int(r, 1, 5)];
    const K = int(r, 2, 30);
    const x = Array.from({ length: K }, () => int(r, 0, nA));
    const y = Array.from({ length: K }, () => int(r, 0, nB));
    const d = dropTest(x, y, nA, nB, PASS);
    const b = brokenTest(x, y, nA, nB, PASS);
    assert.deepEqual(dropTest([...x].reverse(), [...y].reverse(), nA, nB, PASS), d);
    assert.deepEqual(brokenTest([...x].reverse(), [...y].reverse(), nA, nB, PASS), b);
    assert.deepEqual(dropTest([...x, 0, nA], [...y, 0, nB], nA, nB, PASS), d);
    assert.deepEqual(brokenTest([...x, 0, nA], [...y, 0, nB], nA, nB, PASS), b);
    // Move one pass from the candidate to the baseline in one case: same m, so p can only fall.
    const i = x.findIndex((v, k) => v < nA && y[k] > 0);
    if (i >= 0) {
      const [x2, y2] = [[...x], [...y]];
      x2[i] += 1;
      y2[i] -= 1;
      assert.ok(Number(dropTest(x2, y2, nA, nB, PASS).p) <= Number(d.p));
    }
  }
});

test('N-4: the normal form takes over past the work bound and agrees with the exact form near it', () => {
  // One run a side: K * 2 bits * (K + 1) passes 2^22 between 1447 and 1448 informative cases.
  const at = (K, down) => dropTest(Array.from({ length: K }, (_, i) => (i < down ? 1 : 0)), Array.from({ length: K }, (_, i) => (i < down ? 0 : 1)), 1, 1, PASS);
  assert.equal(at(1447, 700).method, 'exact');
  assert.equal(at(1448, 700).method, 'normal');
  // Both forms turn significant at the same number of down flips, to within one.
  const turn = (K) => { let d = K >> 1; while (!at(K, d).significant) d += 1; return d; };
  assert.ok(Math.abs(turn(1447) - turn(1448)) <= 1, `${turn(1447)} ${turn(1448)}`);
  assert.equal(at(1448, 1448).p, null, 'the normal form gives no p');
  // By hand for 1448 flips: E = 724, V = 362, so (d - 724.5)^2 >= z^2 * 362 first holds at d = 762.
  assert.equal(turn(1448), 762);
});

test('N-6a: the fewest broken cases test B would notice, against a plain search', () => {
  // P(at least c of N) with chance 1/all each, term by term from the definition.
  const tail = (N, c, all) => {
    let sum = 0n;
    for (let k = c; k <= N; k++) {
      let ways = 1n;
      for (let i = 0; i < k; i++) ways = (ways * BigInt(N - i)) / BigInt(i + 1);
      sum += ways * (all - 1n) ** BigInt(N - k);
    }
    return [sum, all ** BigInt(N)];
  };
  const r = rng(5);
  let found = 0;
  for (let round = 0; round < 300; round++) {
    const [nA, nB] = [int(r, 1, 4), int(r, 1, 4)];
    const K = int(r, 1, 40);
    const steady = r();
    const x = Array.from({ length: K }, () => (r() < steady ? nA : int(r, 0, nA)));
    const y = Array.from({ length: K }, () => (r() < steady ? nB : int(r, 0, nB)));
    const all = BigInt(subsets(nA + nB, nB).length);
    const J0 = x.filter((v, i) => v + y[i] === nA && y[i] !== 0).length;
    for (const [level, limit] of [[PASS, 100n], [HUMAN, 200n]]) {
      let want = null;
      for (let c = 1; c <= K && want === null; c++) {
        const [n, d] = tail(J0 + c, c, all);
        if (n * limit <= d) want = c;
      }
      assert.equal(brokenTest(x, y, nA, nB, level, K).seen, want, JSON.stringify({ x, y, nA, nB }));
      if (want !== null) found += 1;
    }
  }
  assert.ok(found > 100, `${found}`);
  // No case beside them and 3 runs a side: one broken case is 1/20, two are 1/400.
  assert.deepEqual([brokenTest([3, 3], [3, 3], 3, 3, PASS, 10).seen, brokenTest([3, 3], [3, 3], 3, 3, HUMAN, 10).seen], [2, 2]);
  assert.equal(brokenTest([3, 3], [3, 3], 3, 3, PASS, 1).seen, null);
  // Cases already broken are not counted as company for the new ones.
  assert.equal(brokenTest(Array(30).fill(3), Array(30).fill(0), 3, 3, PASS, 30).seen, 2);
});

// P(|T| <= t) for whole degrees of freedom, in closed form (Abramowitz and Stegun 26.7.3 and 26.7.4).
function within(t, v) {
  const a = Math.atan(t / Math.sqrt(v));
  const [s, c] = [Math.sin(a), Math.cos(a)];
  if (v === 1) return (2 * a) / Math.PI;
  let term = v % 2 ? c : 1;
  let sum = term;
  for (let k = v % 2 ? 3 : 2; k <= v - 2; k += 2) sum += term *= (c * c * (k - 1)) / k;
  return v % 2 ? (2 / Math.PI) * (a + s * sum) : s * sum;
}

test('the t tables hold the quantiles they name', () => {
  for (const [level, inside] of [['2.5', 0.95], ['0.5', 0.99]]) {
    for (let df = 1; df <= 130; df++) {
      const row = tRowFor(df)[0];
      const t = Number(tValue(level, df));
      assert.ok(within(t - 2e-7, row) < inside && within(t + 2e-7, row) > inside, `${level}% df ${df}: ${t}`);
    }
  }
});

test('N-5: the run guard', () => {
  assert.deepEqual([runGuard([9], [1]), runGuard([9, 9, 9], [1, 1]), runGuard([9, 9], [1, 1, 1])], Array(3).fill('not_possible'));
  assert.equal(runGuard([9, 9, 9], [8, 8, 8]), 'agrees');
  assert.equal(runGuard([9, 9, 9], [9, 9, 9]), 'disagrees');
  assert.equal(runGuard([8, 8, 8], [9, 9, 9]), 'disagrees');
  // t = 3 / sqrt(1 * 2/3) = 3.674 with 4 df: past 2.776.
  assert.equal(runGuard([11, 12, 13], [8, 9, 10]), 'agrees');
  // One bad run among good ones does not carry the side.
  assert.equal(runGuard([90, 91, 89], [90, 90, 20]), 'disagrees');
  // One very bad run cannot hide a drop the others show: without it, 90 and 70 differ in every run.
  assert.equal(runGuard([90, 91, 89], [70, 71, 5]), 'agrees');
  assert.equal(runGuard([90, 91, 89], [5, 70, 71]), 'agrees', 'wherever it stands');
  // Up to half of the runs, the lowest ones, may be left out: two of five here, and one alone is not enough.
  assert.equal(runGuard([90, 91, 89, 90, 90], [5, 84, 10, 85, 84]), 'agrees');
  assert.equal(runGuard([90, 91, 89, 90, 90], [84, 84, 10, 85, 84]), 'agrees');
  // Never more than half, rounded down: without two of these three, 90 and 80 would differ.
  assert.equal(runGuard([90, 91, 89], [20, 60, 80]), 'disagrees');
  // Good runs stay good without the bad ones, and no run of the baseline is left out.
  assert.equal(runGuard([90, 90, 90], [90, 90, 20, 20]), 'disagrees');
  assert.equal(runGuard([90, 91, 5], [70, 71, 70]), 'disagrees');
});

test('N-5: the run guard against floating point, and with many runs', () => {
  const r = rng(35);
  const said = { agrees: 0, disagrees: 0 };
  for (let i = 0; i < 3000; i++) {
    const side = (low) => Array.from({ length: int(r, 3, 12) }, () => (r() < 0.25 ? int(r, 0, 60) : int(r, low, 100)));
    // Every other pair has a drop.
    const [a, b] = [side(int(r, 85, 98)), side(i % 2 ? int(r, 60, 98) : int(r, 40, 80))];
    const mean = (l) => l.reduce((s, v) => s + v, 0) / l.length;
    const off = (l) => l.reduce((s, v) => s + (v - mean(l)) ** 2, 0);
    // Every choice of j, each from scratch.
    const margins = Array.from({ length: Math.floor(b.length / 2) + 1 }, (_, j) => {
      const left = [...b].sort((p, q) => p - q).slice(j);
      const df = a.length + left.length - 2;
      return mean(a) - mean(left) - Number(tValue('2.5', df)) * Math.sqrt(((off(a) + off(left)) / df) * (1 / a.length + 1 / left.length));
    });
    if (margins.some((m) => Math.abs(m) < 1e-9)) continue;
    const want = margins.some((m) => m > 0) ? 'agrees' : 'disagrees';
    assert.equal(runGuard(a, b), want, JSON.stringify([a, b]));
    said[want] += 1;
  }
  assert.ok(said.agrees > 300 && said.disagrees > 300, JSON.stringify(said));
  // A plan may hold 10,000 runs.
  const many = Array.from({ length: 5000 }, (_, i) => 50 + (i % 40));
  // Its own CPU time, in microseconds, so that a busy machine does not count.
  const start = process.cpuUsage();
  assert.equal(runGuard(many, many), 'disagrees');
  const used = process.cpuUsage(start);
  assert.ok(used.user + used.system < 2e6, 'every j is tried without adding up all runs again');
});

test('N-7: Welch on per-run costs, one-sided, degrees of freedom rounded down', () => {
  const f = (list) => list.map((v) => frac(BigInt(Math.round(v * 1000)), 1000n));
  const sig = (a, b) => welch(f(a), f(b), '0.5').significant;
  assert.deepEqual([sig([1, 1], [2, 2]), sig([1, 1], [1, 1]), sig([2, 2], [1, 1])], [true, false, false]);
  assert.equal(welch(f([1, 1]), f([2, 2]), '0.5').wide([0n, 1n]), false);
  const r = rng(4);
  let yes = 0;
  for (let round = 0; round < 300; round++) {
    const [a, b] = [Array.from({ length: int(r, 2, 8) }, () => int(r, 900, 1100) / 1000), Array.from({ length: int(r, 2, 8) }, () => int(r, 900, 1500) / 1000)];
    const stat = (s) => {
      const m = s.reduce((p, v) => p + v, 0) / s.length;
      return [m, s.reduce((p, v) => p + (v - m) ** 2, 0) / (s.length - 1) / s.length, s.length];
    };
    const [[ma, va, na], [mb, vb, nb]] = [stat(a), stat(b)];
    if (va + vb === 0) continue;
    const df = (va + vb) ** 2 / (va ** 2 / (na - 1) + vb ** 2 / (nb - 1));
    const t = (mb - ma) / Math.sqrt(va + vb);
    if (Math.abs(df - Math.round(df)) < 1e-6) continue;
    const bar = Number(tValue('0.5', Math.floor(df)));
    const want = t >= bar;
    const got = welch(f(a), f(b), '0.5');
    assert.equal(got.significant, want, JSON.stringify({ a, b }));
    const half = bar * Math.sqrt(va + vb);
    assert.deepEqual([got.wide(f([half + 0.002])[0]), got.wide(f([Math.max(0, half - 0.002)])[0])], [false, true]);
    if (want) yes += 1;
  }
  assert.ok(yes > 15 && yes < 280, `${yes}`);
});

// N-17: d more failed runs of the candidate, each in a case of its own, on top of the scatter seen, counted up one by one.
// With `times`, the variance and both sides are so many times as large.
test('the smallest drop that is no noise, against counting up', () => {
  const plain = (q, nA, nB, K, z, times) => {
    const [a, b, n] = [nA, nB, nA + nB].map((v) => v * times);
    const variance = (times * nA * nB * q) / ((nA + nB) ** 2 * (nA + nB - 1));
    for (let d = 1; ; d++) {
      const excess = (d * a) / n - 0.5;
      const edge = excess ** 2 - z ** 2 * (variance + (d * a * b) / n ** 2);
      assert.ok(Math.abs(edge) > 1e-9 || excess < 0, 'too near for plain numbers');
      if (excess > 0 && edge >= 0) return d <= b * K ? d / (b * K) : null;
    }
  };
  const next = rng(1734);
  const upTo = (k) => Math.floor(next() * k);
  for (let i = 0; i < 400; i++) {
    const [nA, nB, K] = [3 + upTo(18), 3 + upTo(18), 1 + upTo(400)];
    let q = 0;
    for (let k = upTo(Math.min(K, 60) + 1); k > 0; k--) {
      const m = 1 + upTo(nA + nB - 1);
      q += m * (nA + nB - m);
    }
    for (const [level, z] of [[PASS, 1.959963984540054], [HUMAN, 2.5758293035489004]]) {
      for (const times of [1, 4]) {
        const want = plain(q, nA, nB, K, z, times);
        assert.deepEqual(leastDrop(BigInt(q), nA, nB, K, level, BigInt(times)), want && [BigInt(Math.ceil(want * 1e6 - 1e-6)), 1000000n], `${q} ${nA} ${nB} ${K} ${times}`);
      }
    }
  }
  // With far more runs on one side, a few failures are fewer than expected. That is no drop.
  for (const [nA, nB] of [[3, 100], [4, 300], [100, 3]]) assert.deepEqual(leastDrop(0n, nA, nB, 40, PASS), [BigInt(Math.ceil(plain(0, nA, nB, 40, 1.959963984540054, 1) * 1e6 - 1e-6)), 1000000n], `${nA} ${nB}`);
  // No case that changes: six single failures in 5 runs of 14 cases, as the exact test says, for 1 in 64 is under 2.5% and 1 in 32 is not.
  assert.deepEqual(leastDrop(0n, 5, 5, 14, PASS), [85715n, 1000000n]);
  assert.equal(dropTest([...Array(6).fill(5)], [...Array(6).fill(4)], 5, 5, PASS).significant, true);
  assert.equal(dropTest([...Array(5).fill(5)], [...Array(5).fill(4)], 5, 5, PASS).significant, false);
  // Three runs of one case are too few to see even a loss of all of them. Six failures in two cases are the least, which is all of it. And there
  // is no number with fewer than three runs on a side.
  assert.deepEqual([leastDrop(0n, 3, 3, 1, PASS), leastDrop(0n, 3, 3, 1, PASS, 4n), leastDrop(0n, 3, 3, 2, PASS)], [null, [500000n, 1000000n], [1000000n, 1000000n]]);
  assert.deepEqual([leastDrop(0n, 2, 5, 14, PASS), leastDrop(0n, 5, 2, 14, PASS)], [null, null]);
});
