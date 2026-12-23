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

// The classic segment's mismatched fields, in grammar order.
function classicFields(g, computed, planId, ledgerHeadHex, planNumber) {
  const bad = [];
  const sameScore = (text, value) => {
    const k = thousandthsOf(text);
    return k === null ? value === null : value !== null && k === value;
  };
  if (!sameScore(g.best, computed.best)) bad.push('best');
  if (BigInt(g.runs) !== BigInt(computed.runs)) bad.push('runs');
  if (!sameScore(g.mean, computed.mean)) bad.push('mean');
  const claimHalf = g.half === undefined ? null : BigInt(g.half.replace('.', ''));
  if (claimHalf === null ? computed.half !== null : computed.half === null || claimHalf !== computed.half) bad.push('half');
  if (BigInt(g.completed) !== BigInt(computed.completed)) bad.push('completed');
  if (BigInt(g.failed) !== BigInt(computed.failed)) bad.push('failed');
  const claimUnscored = g.unscored === undefined ? 0n : BigInt(g.unscored);
  if (claimUnscored !== BigInt(computed.unscored)) bad.push('unscored');
  if (g.plan !== planId.slice(0, 8)) bad.push('plan');
  if (BigInt(g.plan_number) !== BigInt(planNumber)) bad.push('plan_number');
  if (g.ledger !== ledgerHeadHex.slice(0, 8)) bad.push('ledger');
  return bad;
}

// Compare a classic claim line with the recomputed fields.
// Returns { status: 'no_claim' | 'not_a_claim' | 'match' | 'mismatch', fields }.
export function compareClaim(claim, computed, planId, ledgerHeadHex, planNumber) {
  if (claim === null) return { status: 'no_claim', fields: [] };
  const g = parseClaim(claim);
  if (!g) return { status: 'not_a_claim', fields: [] };
  const bad = classicFields(g, computed, planId, ledgerHeadHex, planNumber);
  return { status: bad.length ? 'mismatch' : 'match', fields: bad };
}

// Step 2, 3.1 to 3.5: the three import claim grammars, the claim set and their exact math.
const N = (g) => `(?<${g}>[0-9]{1,16})`;
const RATE = '[0-9]\\.[0-9]{3}';
const USD = '[0-9]{1,18}\\.[0-9]{6}';
const CUR = (g) => `(?<${g}>USD|USD as declared)`;
const TAIL = `; ${N('runs')} runs, ${N('completed')} completed, ${N('failed')} failed; via (?<profile>phoenix-experiment-v1|`
  + `langsmith-runs-v1|braintrust-events-v1|deepeval-test-run-v1|otlp-json-v1|cases-jsonl-v1|inspect-log-v1|promptfoo-results-v1); lock (?<lock>[0-9a-f]{8}) \\(${N('cases')} cases\\); `
  + `plan (?<plan>[0-9a-f]{8}) \\(${N('plan_number')} of ${N('plans')} in repo\\); ledger (?<ledger>[0-9a-f]{8}); tallylock check$`;
const re = (head) => new RegExp(`^${head}${TAIL}`);
export const CLAIM_TYPES = [
  ['classic', CLAIM_RE],
  ['pass_rate', re(`pass rate (?<mean>none|${RATE}) mean (?:± (?<half>${RATE}) \\(95% CI\\)|\\(no interval\\)), worst (?<worst>none|${RATE}); `
    + `${N('passed')} of ${N('slots')} case runs passed, ${N('errors')} errors, ${N('missing')} missing`)],
  ['cost', re(`cost per finished task (?:(?<pbound>at least )?(?<per>${USD})|(?<pernone>none)) ${CUR('currency')}, worst `
    + `(?:(?<wbound>at least )?(?<worst>${USD})|(?<wnone>none|unbounded)) ${CUR('currency3')}; total (?<tbound>at least )?(?<total>${USD}) `
    + `${CUR('currency2')}, ${N('finished')} finished of ${N('slots')} case runs, ${N('unknown')} with unknown cost; scope (?<scope>task|task and eval)`)],
  ['intervention', re(`human intervention rate (?<rate>none|${RATE}) \\(${N('needed')} of ${N('slots')} case runs, ${N('missing')} of them missing, `
    + `${N('events')} interventions\\), worst (?<worst>none|${RATE}); rule (?<rule>[0-9a-f]{8})`)],
];

// 3.4: 1 to 4 segments joined by ' | ', in the fixed order, each type at most once. Null if not a claim set.
export function parseClaimSet(text) {
  const out = [];
  let at = 0;
  for (const seg of text.split(' | ')) {
    let m = null;
    while (at < CLAIM_TYPES.length && !(m = CLAIM_TYPES[at][1].exec(seg))) at++;
    if (!m) return null;
    out.push({ type: CLAIM_TYPES[at][0], g: m.groups });
    at++;
  }
  return out;
}

// round(n/d * unit), half to even, or rounded down for a lower bound; n >= 0, d > 0.
export function scaled(n, d, unit, down = false) {
  let q = (n * unit) / d;
  const twice = 2n * ((n * unit) % d);
  if (!down && (twice > d || (twice === d && (q & 1n) === 1n))) q += 1n;
  return q;
}
const ATTO = 10n ** 18n;
const MILLION = 10n ** 6n;
export const formatMillionths = (q) => `${q / MILLION}.${(q % MILLION).toString().padStart(6, '0')}`;
const usd = (n, d, down) => formatMillionths(scaled(n, d * ATTO, MILLION, down));
const rate = (n, d) => formatThousandths(scaled(n, d, 1000n));
// A cost string as an integer count of 10^-18 USD.
export const atto = (s) => BigInt(s.split('.')[0] + (s.split('.')[1] ?? '').padEnd(18, '0'));
const sum = (a) => a.reduce((x, y) => x + y, 0n);
const tally3 = (cr, v) => BigInt(cr.verdict.filter((x) => x === v).length);

// The fields every import segment ends with. x: {lock, lock8, rule8, crs, computed, planId, headHex, planNumber}.
const tail = (x) => ({
  runs: `${x.computed.runs}`, completed: `${x.computed.completed}`, failed: `${x.computed.failed}`, profile: x.lock.profile,
  lock: x.lock8, cases: `${x.lock.set.case_count}`, plan: x.planId.slice(0, 8), plan_number: `${x.planNumber}`, ledger: x.headHex.slice(0, 8),
});

// 3.1: r_i = pass_i / K per completed attempt; mean, worst and the 1A interval over the r_i.
export function passRateFields(x) {
  const K = BigInt(x.lock.set.case_count);
  const C = BigInt(x.crs.length);
  const pass = x.crs.map((cr) => BigInt(cr.aggregate.numerator));
  const least = pass.reduce((a, b) => (b < a ? b : a), pass[0]);
  return {
    mean: C ? rate(sum(pass), K * C) : 'none',
    half: C >= 2n ? formatThousandths(halfWidthThousandths(pass.map((p) => [p, K]))) : undefined,
    worst: C ? rate(least, K) : 'none',
    passed: `${sum(pass)}`, slots: `${K * C}`,
    errors: `${sum(x.crs.map((cr) => tally3(cr, 'error')))}`, missing: `${sum(x.crs.map((cr) => tally3(cr, 'missing')))}`,
    ...tail(x),
  };
}

// 3.2: exact integer sums in 10^-18 USD; a missing case or a null cost is unknown.
export function costFields(x) {
  const C = x.crs.length;
  const per = x.crs.map((cr) => {
    let total = 0n, unknown = 0n;
    cr.cost.forEach((c, k) => {
      if (c === null || cr.verdict[k] === 'missing') unknown++;
      else total += atto(c);
    });
    return { total, unknown, finished: tally3(cr, 'pass') };
  });
  const total = sum(per.map((a) => a.total));
  const unknown = sum(per.map((a) => a.unknown));
  const finished = sum(per.map((a) => a.finished));
  const bound = unknown > 0n ? 'at least ' : undefined;
  let worst = C === 0 ? 'none' : per.some((a) => a.finished === 0n) ? 'unbounded' : null;
  let wbound;
  if (worst === null) {
    const top = per.reduce((a, b) => (b.total * a.finished > a.total * b.finished ? b : a));
    wbound = per.some((a) => a.unknown > 0n) ? 'at least ' : undefined;
    worst = usd(top.total, top.finished, wbound !== undefined);
  }
  const currency = x.lock.cost.basis === 'tool_docs' ? 'USD' : 'USD as declared';
  return {
    pbound: finished > 0n ? bound : undefined, per: finished > 0n ? usd(total, finished, bound !== undefined) : undefined,
    pernone: finished > 0n ? undefined : 'none', currency,
    wbound, worst: ['none', 'unbounded'].includes(worst) ? undefined : worst,
    wnone: ['none', 'unbounded'].includes(worst) ? worst : undefined, currency3: currency,
    tbound: bound, total: usd(total, 1n, bound !== undefined), currency2: currency,
    finished: `${finished}`, slots: `${BigInt(x.lock.set.case_count) * BigInt(C)}`, unknown: `${unknown}`,
    scope: x.lock.cost.scope === 'task' ? 'task' : 'task and eval',
    ...tail(x),
  };
}

// 3.3: a case run needed a human when its count is 1 or more or the case is missing (null count).
export function interventionFields(x) {
  const K = BigInt(x.lock.set.case_count);
  const needed = x.crs.map((cr) => BigInt(cr.interventions.filter((n) => n === null || n >= 1).length));
  const slots = K * BigInt(x.crs.length);
  const most = needed.reduce((a, b) => (b > a ? b : a), 0n);
  return {
    rate: slots ? rate(sum(needed), slots) : 'none',
    needed: `${sum(needed)}`, slots: `${slots}`, missing: `${sum(x.crs.map((cr) => tally3(cr, 'missing')))}`,
    events: `${sum(x.crs.flatMap((cr) => cr.interventions.map((n) => BigInt(n ?? 0))))}`,
    worst: x.crs.length ? rate(most, K) : 'none', rule: x.rule8,
    ...tail(x),
  };
}

const MATH = { pass_rate: passRateFields, cost: costFields, intervention: interventionFields };
// A type the lock leaves null differs in one grammar group: currency for cost, rule for intervention.
const NEEDS = { cost: ['cost', 'currency'], intervention: ['interventions', 'rule'] };
const NUM = /^[0-9]+(\.[0-9]+)?$/;
// 3.5: integers, thousandths and millionths compare as integers, so leading zeros never matter.
const same = (a, b) => a === b
  || (a !== undefined && b !== undefined && NUM.test(a) && NUM.test(b) && BigInt(a.replace('.', '')) === BigInt(b.replace('.', '')));

// 3.5: compare a claim set. x as for tail, with computed the classic tally, lock null for a plan
// without a lock and inconsistent true when the import row is inconsistent. Returns { status, fields,
// segments: [{segment, type, state, fields}] }; with two or more segments each field is named
// "<segment>.<field>". One classic line is checked as in 1A; any other set on an inconsistent
// import row is not_checked (Build note 4).
export function compareClaimSet(claim, x) {
  if (claim === null) return { status: 'no_claim', fields: [], segments: [] };
  const segs = parseClaimSet(claim);
  if (!segs) return { status: 'not_a_claim', fields: [], segments: [] };
  const single = segs.length === 1 && segs[0].type === 'classic';
  if (x.inconsistent && !single) {
    return { status: 'not_checked', fields: [], segments: segs.map(({ type }, i) => ({ segment: i + 1, type, state: 'not_checked', fields: [] })) };
  }
  const segments = segs.map(({ type, g }, i) => {
    let fields;
    if (type === 'classic') fields = classicFields(g, x.computed, x.planId, x.headHex, x.planNumber);
    else if (x.lock === null) fields = ['lock'];
    else if (NEEDS[type] && x.lock[NEEDS[type][0]] === null) fields = [NEEDS[type][1]];
    else {
      const want = MATH[type](x);
      fields = Object.keys(g).filter((k) => k !== 'plans' && !same(g[k], want[k]));
    }
    return { segment: i + 1, type, state: fields.length ? 'mismatch' : 'match', fields };
  });
  const fields = segments.length === 1 ? segments[0].fields : segments.flatMap((s, i) => s.fields.map((f) => `${i + 1}.${f}`));
  return { status: fields.length ? 'mismatch' : 'match', fields, segments };
}
export const P_9d5efd0c = true; // see version.js
