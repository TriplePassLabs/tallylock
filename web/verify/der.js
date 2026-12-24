// The DER subset of spec 1B part 2.2 (rules R1 to R10). The reader is not
// recursive: it reads one element where the structure expects one.
// An element is {t, b, s, c, e}: tag, buffer, start, content start, end.

export class ProofError extends Error {
  constructor(kind, message = kind) {
    super(message);
    this.kind = kind;
  }
}

export const bad = (kind = 'malformed', msg) => {
  throw new ProofError(kind, msg);
};

// R1 to R3: one element header at s, inside [s, end).
export function element(b, s, end) {
  if (end - s < 2) bad();
  const t = b[s];
  if ((t & 0x1f) === 0x1f) bad();
  let len = b[s + 1];
  let c = s + 2;
  if (len >= 0x80) {
    const n = len & 0x7f;
    if (n < 1 || n > 4 || c + n > end || b[c] === 0) bad();
    len = 0;
    for (let i = 0; i < n; i++) len = len * 256 + b[c + i];
    c += n;
    if (len < 128) bad();
  }
  if (len > end - c) bad();
  return { t, b, s, c, e: c + len };
}

export const content = (el) => el.b.subarray(el.c, el.e);
export const whole = (el) => el.b.subarray(el.s, el.e);

// R4: exactly one element with tag t filling [s, end).
export function one(b, t, s = 0, end = b.length) {
  const el = element(b, s, end);
  if (el.t !== t || el.e !== end) bad();
  return el;
}

// Exactly one element with tag t filling the content of el.
export const inner = (el, t) => one(el.b, t, el.c, el.e);

// R5: the items of an element's content.
export function items(el) {
  const out = [];
  for (let p = el.c; p < el.e; ) {
    const x = element(el.b, p, el.e);
    out.push(x);
    p = x.e;
  }
  return out;
}

// R10: reading past the items is malformed.
export const at = (list, i) => list[i] ?? bad();

export const need = (el, t) => (el && el.t === t ? el : bad());

export function seqItems(el, n, exact = false) {
  need(el, 0x30);
  const list = items(el);
  if (exact ? list.length !== n : list.length < n) bad();
  return list;
}

// R6: INTEGER as a BigInt, two's complement.
export function integer(el) {
  need(el, 0x02);
  const v = content(el);
  if (v.length === 0) bad();
  if (v.length > 1 && ((v[0] === 0 && v[1] < 0x80) || (v[0] === 0xff && v[1] >= 0x80))) bad();
  let n = 0n;
  for (const x of v) n = (n << 8n) | BigInt(x);
  if (v[0] & 0x80) n -= 1n << BigInt(8 * v.length);
  return n;
}

// R7: a validated OID's content bytes.
export function oid(el) {
  need(el, 0x06);
  const v = content(el);
  if (v.length === 0 || v[v.length - 1] & 0x80) bad();
  for (let i = 0; i < v.length; i++) if (v[i] === 0x80 && (i === 0 || !(v[i - 1] & 0x80))) bad();
  return v;
}

export function oidText(v) {
  const arcs = [];
  let n = 0n;
  for (const x of v) {
    n = (n << 7n) | BigInt(x & 0x7f);
    if (!(x & 0x80)) {
      arcs.push(n);
      n = 0n;
    }
  }
  const first = arcs[0] / 40n < 2n ? arcs[0] / 40n : 2n;
  return [first, arcs[0] - 40n * first, ...arcs.slice(1)].join('.');
}

// OID content bytes from dotted text (for the known-identifier table).
export function oidBytes(text) {
  const a = text.split('.').map(BigInt);
  const out = [];
  for (const arc of [a[0] * 40n + a[1], ...a.slice(2)]) {
    const g = [Number(arc & 0x7fn)];
    for (let v = arc >> 7n; v > 0n; v >>= 7n) g.unshift(Number(v & 0x7fn) | 0x80);
    out.push(...g);
  }
  return Uint8Array.from(out);
}

export function eq(a, b) {
  if (a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
  return true;
}

// R8: AlgorithmIdentifier. Returns the OID bytes; parameters other than NULL are unsupported.
export function algorithm(el) {
  need(el, 0x30);
  const list = items(el);
  if (list.length < 1 || list.length > 2) bad('unsupported');
  if (list.length === 2 && !eq(whole(list[1]), [5, 0])) bad('unsupported');
  return oid(list[0]);
}

const DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
const UTC = /^([0-9]{12})Z$/;
const GEN = /^([0-9]{14})(?:\.([0-9]{1,6}))?Z$/;

// R9 with r2 resolution 6. mode 'gen' (genTime): GeneralizedTime only, a fraction without
// trailing zero allowed. mode 'cert': UTCTime through 2049, GeneralizedTime from 2050, no fraction.
// Returns {text, key}; key compares as a string in time order.
export function time(el, mode) {
  if (el.t !== 0x17 && el.t !== 0x18) bad();
  if (el.e - el.c > 32) bad(); // longer than any time form; keeps the spread below small
  const s = String.fromCharCode(...content(el));
  let digits, frac = '';
  if (el.t === 0x17) {
    const m = UTC.exec(s);
    if (!m || mode === 'gen') bad();
    const yy = +m[1].slice(0, 2);
    digits = (yy >= 50 ? '19' : '20') + m[1];
  } else {
    const m = GEN.exec(s);
    if (!m) bad();
    digits = m[1];
    frac = m[2] ?? '';
    if (frac && (mode === 'cert' || frac.endsWith('0'))) bad();
    if (mode === 'cert' && +digits.slice(0, 4) < 2050) bad();
  }
  const [y, mo, d, h, mi, se] = [0, 4, 6, 8, 10, 12].map((i, k) => +digits.slice(i, k ? i + 2 : 4));
  const leap = y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0);
  const dim = mo === 2 && leap ? 29 : DAYS[mo - 1];
  if (y < 1 || mo < 1 || mo > 12 || d < 1 || d > dim || h > 23 || mi > 59 || se > 59) bad();
  const micro = frac.padEnd(6, '0');
  const iso = `${digits.slice(0, 4)}-${digits.slice(4, 6)}-${digits.slice(6, 8)}T${digits.slice(8, 10)}:${digits.slice(10, 12)}:${digits.slice(12, 14)}`;
  return { text: `${iso}${frac ? `.${frac}` : ''}Z`, key: digits + micro };
}

// DER length bytes for n.
export function lengthBytes(n) {
  if (n < 128) return [n];
  const out = [];
  for (let v = n; v > 0; v = Math.floor(v / 256)) out.unshift(v % 256);
  return [0x80 | out.length, ...out];
}
export const P_2c7bbc20 = true; // see version.js
