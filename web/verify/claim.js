// Claim math from the spec appendix, in exact BigInt rational and decimal
// arithmetic. No JS floating point is used anywhere in this module.
//
// Decimal values are { c, e } meaning c * 10^e with c a nonnegative BigInt.
// Every decimal step reproduces Context(prec=40, rounding=ROUND_HALF_EVEN):
// the exact result is rounded once to 40 significant digits, half to even.
// Square root is correctly rounded half-even, as Python's Decimal.sqrt is.

const PREC = 40;
const TEN = 10n;
const LOW = TEN ** BigInt(PREC - 1);
const HIGH = TEN ** BigInt(PREC);

const pow10 = (k) => TEN ** BigInt(k);
const digitsOf = (x) => x.toString().length;

// T table, two-sided 95%, keyed by degrees of freedom; values are exact decimals.
const T_ROWS = [
  [1, '12.7062047'], [2, '4.3026527'], [3, '3.1824463'], [4, '2.7764451'], [5, '2.5705818'],
  [6, '2.4469119'], [7, '2.3646243'], [8, '2.3060041'], [9, '2.2621572'], [10, '2.2281389'],
  [11, '2.2009852'], [12, '2.1788128'], [13, '2.1603687'], [14, '2.1447867'], [15, '2.1314495'],
  [16, '2.1199053'], [17, '2.1098155'], [18, '2.1009220'], [19, '2.0930241'], [20, '2.0859634'],
  [21, '2.0796138'], [22, '2.0738731'], [23, '2.0686576'], [24, '2.0638986'], [25, '2.0595386'],
  [26, '2.0555294'], [27, '2.0518305'], [28, '2.0484071'], [29, '2.0452296'], [30, '2.0422725'],
  [40, '2.0210754'], [50, '2.0085591'], [60, '2.0002978'], [80, '1.9900634'], [100, '1.9839715'],
  [120, '1.9799304'],
];

export function decimalFromString(s) {
  const dot = s.indexOf('.');
  if (dot < 0) return { c: BigInt(s), e: 0 };
  return { c: BigInt(s.slice(0, dot) + s.slice(dot + 1)), e: -(s.length - dot - 1) };
}

// The t value for the largest table row at or below df (df >= 1).
export function tRowFor(df) {
  let row = null;
  for (const r of T_ROWS) if (r[0] <= df) row = r;
  return row;
}

const asRational = (d) => (d.e >= 0 ? [d.c * pow10(d.e), 1n] : [d.c, pow10(-d.e)]);

// Round the exact rational n/d (n >= 0, d > 0) to 40 significant digits.
export function roundRational(n, d) {
  if (n === 0n) return { c: 0n, e: 0 };
  let e = digitsOf(n) - digitsOf(d) - PREC;
  for (;;) {
    let num = n, den = d;
    if (e < 0) num *= pow10(-e);
    else den *= pow10(e);
    let q = num / den;
    const r = num % den;
    if (q >= HIGH) { e += 1; continue; }
    if (q < LOW) { e -= 1; continue; }
    const twice = 2n * r;
    if (twice > den || (twice === den && (q & 1n) === 1n)) q += 1n;
    if (q === HIGH) { q = LOW; e += 1; }
    return { c: q, e };
  }
}

export function decDiv(a, b) {
  const [an, ad] = asRational(a);
  const [bn, bd] = asRational(b);
  return roundRational(an * bd, ad * bn);
}

export function decMul(a, b) {
  const [an, ad] = asRational(a);
  const [bn, bd] = asRational(b);
  return roundRational(an * bn, ad * bd);
}

function isqrt(n) {
  if (n < 2n) return n;
  let x = 1n << BigInt(Math.ceil(n.toString(2).length / 2));
  for (;;) {
    const y = (x + n / x) >> 1n;
    if (y >= x) return x;
    x = y;
  }
}

// Correctly rounded (half-even) square root to 40 significant digits.
export function decSqrt(a) {
  if (a.c === 0n) return { c: 0n, e: 0 };
  const dc = digitsOf(a.c);
  // Scale so the integer square root has at least 42 digits and e + 2k >= 0.
  let k = Math.ceil((84 - dc - a.e) / 2);
  if (a.e + 2 * k < 0) k = Math.ceil(-a.e / 2);
  const S = a.c * pow10(a.e + 2 * k);
  const r = isqrt(S);
  const drop = digitsOf(r) - PREC;
  const unit = pow10(drop);
  let q = r / unit;
  // Compare sqrt(S) with the midpoint (q + 1/2) * 10^drop exactly.
  const mid = (2n * q + 1n) * unit;
  const lhs = 4n * S;
  const rhs = mid * mid;
  if (lhs > rhs || (lhs === rhs && (q & 1n) === 1n)) q += 1n;
  let exp = drop - k;
  if (q === HIGH) { q = LOW; exp += 1; }
  return { c: q, e: exp };
}

// ceil(value * 1000) as a BigInt count of thousandths (value >= 0).
export function ceilThousandths(d) {
  const e = d.e + 3;
  if (e >= 0) return d.c * pow10(e);
  const den = pow10(-e);
  return (d.c + den - 1n) / den;
}

// round(n/d * 1000) half to even, as a BigInt count of thousandths.
export function roundHalfEvenThousandths(n, d) {
  const num = n * 1000n;
  let q = num / d;
  const r = num % d;
  const twice = 2n * r;
  if (twice > d || (twice === d && (q & 1n) === 1n)) q += 1n;
  return q;
}

export function formatThousandths(k) {
  if (k === null) return 'unscored';
  const s = (k % 1000n).toString().padStart(3, '0');
  return `${k / 1000n}.${s}`;
}

const gcd = (a, b) => {
  a = a < 0n ? -a : a;
  while (b) [a, b] = [b, a % b];
  return a;
};

// Half width from eligible fractions [num, den] (BigInt) with n >= 2.
export function halfWidthThousandths(scores) {
  const n = BigInt(scores.length);
  // Exact sums: sum x and sum x^2 as rationals.
  let sN = 0n, sD = 1n, qN = 0n, qD = 1n;
  for (const [a, b] of scores) {
    sN = sN * b + a * sD; sD *= b;
    let g = gcd(sN, sD); sN /= g; sD /= g;
    qN = qN * b * b + a * a * qD; qD *= b * b;
    g = gcd(qN, qD); qN /= g; qD /= g;
  }
  // variance = (n * sum x^2 - (sum x)^2) / (n (n - 1))
  const vNum = n * qN * sD * sD - sN * sN * qD;
  const vDen = qD * sD * sD * n * (n - 1n);
  const v = roundRational(vNum, vDen);
  const w = decDiv(v, { c: n, e: 0 });
  const s = decSqrt(w);
  const t = decimalFromString(tRowFor(scores.length - 1)[1]);
  const h = decMul(t, s);
  return ceilThousandths(h);
}

// Recompute the claim fields from the ledger lines (parsed objects).
export function tally(lines) {
  const runs = lines.length;
  let completed = 0, unscored = 0;
  const eligible = [];
  for (const line of lines) {
    if (line.outcome !== 'completed') continue;
    completed++;
    if (line.score === null) unscored++;
    else eligible.push([BigInt(line.score.numerator), BigInt(line.score.denominator)]);
  }
  let best = null, mean = null, half = null;
  if (eligible.length > 0) {
    let [bn, bd] = eligible[0];
    for (const [a, b] of eligible) if (a * bd > bn * b) { bn = a; bd = b; }
    best = roundHalfEvenThousandths(bn, bd);
    let sN = 0n, sD = 1n;
    for (const [a, b] of eligible) {
      sN = sN * b + a * sD; sD *= b;
      const g = gcd(sN, sD); sN /= g; sD /= g;
    }
    mean = roundHalfEvenThousandths(sN, sD * BigInt(eligible.length));
  }
  if (eligible.length >= 2) half = halfWidthThousandths(eligible);
  return { best, runs, mean, half, completed, failed: runs - completed, unscored, eligible: eligible.length };
}

const CLAIM_RE = /^(?<best>unscored|[0-9]{1,16}\.[0-9]{3}) best of (?<runs>[0-9]{1,16}) runs; adjusted (?<mean>unscored|[0-9]{1,16}\.[0-9]{3}) (?:± (?<half>[0-9]{1,16}\.[0-9]{3}) \(95% CI|\(no interval), (?<completed>[0-9]{1,16}) completed, (?<failed>[0-9]{1,16}) failed(?:, (?<unscored>[0-9]{1,16}) unscored)?\); plan (?<plan>[0-9a-f]{8}) \((?<plan_number>[0-9]{1,16}) of (?<plans>[0-9]{1,16}) in repo\); ledger (?<ledger>[0-9a-f]{8}); tallylock check$/;

export function parseClaim(text) {
  const m = CLAIM_RE.exec(text);
  return m ? m.groups : null;
}

const thousandthsOf = (s) => (s === 'unscored' ? null : BigInt(s.replace('.', '')));

// Compare a claim line with the recomputed fields.
// Returns { status: 'no_claim' | 'not_claim_line' | 'match' | 'mismatch', fields }.
export function compareClaim(claim, computed, planId, ledgerHeadHex, planNumber) {
  if (claim === null) return { status: 'no_claim', fields: [] };
  const g = parseClaim(claim);
  if (!g) return { status: 'not_claim_line', fields: [] };
  const bad = [];
  const sameScore = (text, value) => {
    const k = thousandthsOf(text);
    return k === null ? value === null : value !== null && k === value;
  };
  if (!sameScore(g.best, computed.best)) bad.push('best');
  if (BigInt(g.runs) !== BigInt(computed.runs)) bad.push('runs');
  if (!sameScore(g.mean, computed.mean)) bad.push('mean');
  const claimHalf = g.half === undefined ? null : BigInt(g.half.replace('.', ''));
  if (claimHalf === null ? computed.half !== null : computed.half === null || claimHalf !== computed.half) bad.push('half_width');
  if (BigInt(g.completed) !== BigInt(computed.completed)) bad.push('completed');
  if (BigInt(g.failed) !== BigInt(computed.failed)) bad.push('failed');
  const claimUnscored = g.unscored === undefined ? 0n : BigInt(g.unscored);
  if (claimUnscored !== BigInt(computed.unscored)) bad.push('unscored');
  if (g.plan !== planId.slice(0, 8)) bad.push('plan');
  if (BigInt(g.plan_number) !== BigInt(planNumber)) bad.push('plan_number');
  if (g.ledger !== ledgerHeadHex.slice(0, 8)) bad.push('ledger');
  return { status: bad.length ? 'mismatch' : 'match', fields: bad };
}
