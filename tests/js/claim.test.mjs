import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  roundRational, decSqrt, decDiv, decMul, ceilThousandths, roundHalfEvenThousandths, formatThousandths,
  tRowFor, tally, parseClaimSet, compareClaimSet, decimalFromString,
} from '../../web/verify/claim.js';

const line = (outcome, score) => ({ outcome, score });
const sc = (numerator, denominator) => ({ numerator, denominator });

test('roundRational gives 40 significant digits, half to even', () => {
  assert.deepEqual(roundRational(1n, 3n), { c: 3333333333333333333333333333333333333333n, e: -40 });
  assert.deepEqual(roundRational(2n, 3n), { c: 6666666666666666666666666666666666666667n, e: -40 });
  assert.deepEqual(roundRational(5n, 1n), { c: 5n * 10n ** 39n, e: -39 });
  // Exact ties on the 41st digit.
  assert.deepEqual(roundRational(12345678901234567890123456789012345678905n, 1n),
    { c: 1234567890123456789012345678901234567890n, e: 1 });
  assert.deepEqual(roundRational(12345678901234567890123456789012345678895n, 1n),
    { c: 1234567890123456789012345678901234567890n, e: 1 });
  // Carry into a new digit.
  assert.deepEqual(roundRational(99999999999999999999999999999999999999995n, 1n), { c: 10n ** 39n, e: 2 });
});

test('square root is correctly rounded to 40 digits', () => {
  assert.deepEqual(decSqrt({ c: 2n, e: 0 }), { c: 1414213562373095048801688724209698078570n, e: -39 });
  assert.deepEqual(decSqrt({ c: 25n, e: -2 }), { c: 5n * 10n ** 39n, e: -40 }); // 0.5
  // Exact midpoints resolve half to even.
  const x1 = 10n ** 40n + 5n; // 1.0000...0005 with 41 digits
  assert.deepEqual(decSqrt({ c: x1 * x1, e: -80 }), { c: 10n ** 39n, e: -39 });
  const x2 = 10n ** 40n + 15n; // ...0015 rounds to ...002
  assert.deepEqual(decSqrt({ c: x2 * x2, e: -80 }), { c: 10n ** 39n + 2n, e: -39 });
  assert.deepEqual(decSqrt({ c: 0n, e: 0 }), { c: 0n, e: 0 });
});

test('division and multiplication round once', () => {
  const v = decDiv({ c: 1n, e: 0 }, { c: 3n, e: 0 });
  assert.deepEqual(v, { c: 3333333333333333333333333333333333333333n, e: -40 });
  const m = decMul(decimalFromString('12.7062047'), decimalFromString('0.5'));
  assert.equal(ceilThousandths(m), 6354n);
});

test('display rounding is half-even on the exact fraction (.0005 boundaries)', () => {
  assert.equal(formatThousandths(roundHalfEvenThousandths(1n, 2000n)), '0.000');
  assert.equal(formatThousandths(roundHalfEvenThousandths(3n, 2000n)), '0.002');
  assert.equal(formatThousandths(roundHalfEvenThousandths(5n, 2000n)), '0.002');
  assert.equal(formatThousandths(roundHalfEvenThousandths(7n, 2000n)), '0.004');
  assert.equal(formatThousandths(roundHalfEvenThousandths(2001n, 2000n)), '1.000');
  assert.equal(formatThousandths(roundHalfEvenThousandths(2003n, 2000n)), '1.002');
  assert.equal(formatThousandths(roundHalfEvenThousandths(1n, 3n)), '0.333');
  assert.equal(formatThousandths(roundHalfEvenThousandths(12345n, 1n)), '12345.000');
  assert.equal(formatThousandths(null), 'unscored');
});

test('t table row selection at every row edge', () => {
  const expect = [[1, 1], [2, 2], [29, 29], [30, 30], [31, 30], [39, 30], [40, 40], [49, 40], [50, 50],
    [59, 50], [60, 60], [79, 60], [80, 80], [99, 80], [100, 100], [119, 100], [120, 120], [500, 120], [100000, 120]];
  for (const [df, row] of expect) assert.equal(tRowFor(df)[0], row, `df ${df}`);
  assert.equal(tRowFor(0), null);
});

// Exact ceiling of t / n in thousandths, used as an independent check when one
// score is 1/1 and the rest are 0/1: variance 1/n, so h = t * sqrt(1/n^2) = t/n.
const T = { 1: 127062047n, 2: 43026527n, 30: 20422725n, 40: 20210754n, 50: 20085591n, 60: 20002978n,
  80: 19900634n, 100: 19839715n, 120: 19799304n };
for (const [df, row] of [[1, 1], [2, 2], [30, 30], [31, 30], [39, 30], [40, 40], [49, 40], [50, 50], [59, 50], [60, 60],
  [79, 60], [80, 80], [99, 80], [100, 100], [119, 100], [120, 120], [500, 120]]) {
  test(`half width at df ${df} uses the df ${row} row`, () => {
    const n = df + 1;
    const lines = [line('completed', sc(1, 1))];
    for (let i = 1; i < n; i++) lines.push(line('completed', sc(0, 1)));
    const t = tally(lines);
    const num = T[row] * 1000n, den = 10n ** 7n * BigInt(n);
    const exact = (num + den - 1n) / den;
    // Guard: the exact value must not sit within 1e-20 of a thousandth.
    const frac = (num % den) * 10n ** 20n / den;
    assert.ok(frac > 0n && frac < 10n ** 20n - 1n);
    assert.equal(t.half, exact);
    assert.equal(t.runs, n);
    assert.equal(t.mean, roundHalfEvenThousandths(1n, BigInt(n)));
  });
}

test('two scores 0 and 1: h = 12.7062047 * 0.5 rounded up', () => {
  const t = tally([line('completed', sc(0, 1)), line('completed', sc(1, 1))]);
  assert.equal(formatThousandths(t.half), '6.354');
  assert.equal(formatThousandths(t.best), '1.000');
  assert.equal(formatThousandths(t.mean), '0.500');
});

test('equal scores give a zero half width', () => {
  const t = tally([line('completed', sc(1, 2)), line('completed', sc(2, 4))]);
  assert.equal(formatThousandths(t.half), '0.000');
});

test('one scored attempt has no interval', () => {
  const t = tally([line('completed', sc(3, 4)), line('failed', sc(1, 1)), line('completed', null)]);
  assert.equal(t.half, null);
  assert.equal(formatThousandths(t.best), '0.750');
  assert.equal(t.completed, 2);
  assert.equal(t.failed, 1);
  assert.equal(t.unscored, 1);
  assert.equal(t.runs, 3);
});

test('failed attempts with a score are not eligible; no eligible means unscored', () => {
  const t = tally([line('failed', sc(1, 1)), line('aborted', null), line('completed', null)]);
  assert.equal(t.best, null);
  assert.equal(t.mean, null);
  assert.equal(t.half, null);
  assert.equal(t.unscored, 1);
});

test('three scores 0, 0, 1 at df 2', () => {
  const t = tally([line('completed', sc(0, 1)), line('completed', sc(0, 1)), line('completed', sc(1, 1))]);
  // h = 4.3026527 / 3 = 1.43421756... -> 1.435
  assert.equal(formatThousandths(t.half), '1.435');
  assert.equal(formatThousandths(t.mean), '0.333');
});

test('large fractions stay exact', () => {
  const big = 9007199254740991;
  const t = tally([line('completed', sc(big, big)), line('completed', sc(big - 1, big))]);
  assert.equal(formatThousandths(t.best), '1.000');
  assert.equal(formatThousandths(t.mean), '1.000');
  assert.equal(formatThousandths(t.half), '0.001');
});

const PLAN = 'abcdef0123456789'.repeat(4);
const HEAD = '0123456789abcdef'.repeat(4);
const claimFor = (body) => `${body}; plan abcdef01 (3 of 9 in repo); ledger 01234567; tallylock check`;

const parseClaim = (text) => parseClaimSet(text)?.[0].g ?? null;

test('claim grammar: interval, no interval, optional unscored group', () => {
  assert.ok(parseClaim(claimFor('1.000 best of 2 runs; adjusted 0.500 ± 6.354 (95% CI, 2 completed, 0 failed)')));
  assert.ok(parseClaim(claimFor('0.750 best of 1 runs; adjusted 0.750 (no interval, 1 completed, 0 failed)')));
  const g = parseClaim(claimFor('unscored best of 1 runs; adjusted unscored (no interval, 1 completed, 0 failed, 1 unscored)'));
  assert.equal(g.unscored, '1');
  assert.equal(parseClaim(' ' + claimFor('0.750 best of 1 runs; adjusted 0.750 (no interval, 1 completed, 0 failed)')), null);
  assert.equal(parseClaim(claimFor('0.75 best of 1 runs; adjusted 0.750 (no interval, 1 completed, 0 failed)')), null);
  assert.equal(parseClaim(claimFor('0.750 best of 1 runs; adjusted 0.750 (no interval, 1 completed, 0 failed)') + '\n'), null);
});

// One classic line, as the page compares it.
const compareClaim = (claim, computed, planId, headHex, planNumber) => {
  const { status, fields } = compareClaimSet(claim, { computed, lock: null, planId, headHex, planNumber });
  return { status, fields };
};

test('a classic claim line: each mismatching field has its name', () => {
  const computed = tally([line('completed', sc(0, 1)), line('completed', sc(1, 1))]);
  const good = claimFor('1.000 best of 2 runs; adjusted 0.500 ± 6.354 (95% CI, 2 completed, 0 failed)');
  assert.deepEqual(compareClaim(good, computed, PLAN, HEAD, 3), { status: 'match', fields: [] });
  // Leading zeros compare as integers, and a zero unscored group equals absent.
  const padded = claimFor('01.000 best of 002 runs; adjusted 0.500 ± 6.354 (95% CI, 2 completed, 0 failed, 0 unscored)');
  assert.equal(compareClaim(padded, computed, PLAN, HEAD, 3).status, 'match');
  const bad = claimFor('0.900 best of 3 runs; adjusted 0.400 ± 6.353 (95% CI, 1 completed, 1 failed, 2 unscored)');
  assert.deepEqual(compareClaim(bad, computed, PLAN, HEAD, 3).fields,
    ['best', 'runs', 'mean', 'half', 'completed', 'failed', 'unscored']);
  const ids = '1.000 best of 2 runs; adjusted 0.500 ± 6.354 (95% CI, 2 completed, 0 failed); plan ffffffff (4 of 9 in repo); ledger ffffffff; tallylock check';
  assert.deepEqual(compareClaim(ids, computed, PLAN, HEAD, 3).fields, ['plan', 'plan_number', 'ledger']);
  const noInterval = claimFor('1.000 best of 2 runs; adjusted 0.500 (no interval, 2 completed, 0 failed)');
  assert.deepEqual(compareClaim(noInterval, computed, PLAN, HEAD, 3).fields, ['half']);
  assert.equal(compareClaim(null, computed, PLAN, HEAD, 3).status, 'no_claim');
  assert.equal(compareClaim('hello', computed, PLAN, HEAD, 3).status, 'not_a_claim');
  // The plans-in-repo count is never compared.
  const plans = claimFor('1.000 best of 2 runs; adjusted 0.500 ± 6.354 (95% CI, 2 completed, 0 failed)').replace('3 of 9', '3 of 1');
  assert.equal(compareClaim(plans, computed, PLAN, HEAD, 3).status, 'match');
});
