// OpenTimestamps proofs, spec 1B part 3: the byte grammar (3.1), limits (3.2), the framing
// pass and the evaluation pass (3.3), the per-run budget (3.3a) and evaluation (3.4).
// Everything here is synchronous; failures throw ProofError with kind malformed,
// unsupported, digest_mismatch, no_witness or contradicted.

import { ProofError, bad, eq } from './der.js';
import { sha256, sha1, ripemd160, keccak256 } from './ots-hash.js';
import { toHex } from './sha256.js';

const MAGIC = [0, ...new TextEncoder().encode('OpenTimestamps'), 0, 0, ...new TextEncoder().encode('Proof'), 0,
  0xbf, 0x89, 0xe2, 0xe8, 0x84, 0xe8, 0x92, 0x94];
export const OTS_LIMITS = { proof: 16 * 1024 * 1024, depth: 256, items: 100000, arg: 4096, msg: 4096, hexIn: 2048,
  payload: 8192, uri: 1000, height: 2 ** 32 - 1 };
export const OTS_BUDGET = { ops: 1000000, bytes: 64 * 1024 * 1024 };
// 3.3a: a Keccak-256 op (tag 0x67) counts as 6 ops; pure-JS Keccak costs about six SHA-256 ops of the same size.
export const KECCAK_OP_WEIGHT = 6;

const BITCOIN = '0588960d73d71901';
const PENDING = '83dfe30d2ef90c8e';
const HEIGHT_TAGS = [BITCOIN, '06869a0d73d71b45', '30fe8087b5c7ead7'];
const URI = /^[A-Za-z0-9._/:-]*$/;

const OPS = {
  0x02: (m) => sha1(m),
  0x03: (m) => ripemd160(m),
  0x08: (m) => sha256(m),
  0x67: (m) => keccak256(m),
  0xf0: (m, a) => concat(m, a),
  0xf1: (m, a) => concat(a, m),
  0xf2: (m) => m.slice().reverse(),
  0xf3: (m) => new TextEncoder().encode(toHex(m)),
};
const OUT_LEN = { 0x02: () => 20, 0x03: () => 20, 0x08: () => 32, 0x67: () => 32, 0xf0: (n, a) => n + a,
  0xf1: (n, a) => n + a, 0xf2: (n) => n, 0xf3: (n) => 2 * n };

function concat(a, b) {
  const out = new Uint8Array(a.length + b.length);
  out.set(a);
  out.set(b, a.length);
  return out;
}

class Reader {
  constructor(b, p = 0, end = b.length) {
    Object.assign(this, { b, p, end });
  }
  u8() {
    if (this.p >= this.end) bad();
    return this.b[this.p++];
  }
  take(n) {
    if (n > this.end - this.p) bad();
    this.p += n;
    return this.b.subarray(this.p - n, this.p);
  }
  // V1: up to 9 bytes, least significant group first; non-minimal forms are accepted.
  varuint() {
    let v = 0;
    for (let i = 0; i < 9; i++) {
      const x = this.u8();
      v += (x & 0x7f) * 2 ** (7 * i);
      if (!(x & 0x80)) return v;
    }
    return bad();
  }
  varbytes(min, max) {
    const n = this.varuint();
    if (n < min || n > max) bad();
    return this.take(n);
  }
}

// V4: one attestation; returns {tag, payload, height?}.
function attestation(r) {
  const tag = toHex(r.take(8));
  const payload = r.varbytes(0, OTS_LIMITS.payload);
  const p = new Reader(payload);
  // key: equal attestations in upstream's sense (same height, same URI, or same unknown payload).
  const att = { tag, key: tag + toHex(payload) };
  if (HEIGHT_TAGS.includes(tag)) {
    att.height = p.varuint();
    if (att.height > OTS_LIMITS.height) bad();
    att.key = `${tag}:${att.height}`;
  } else if (tag === PENDING) {
    const uri = p.varbytes(0, OTS_LIMITS.uri);
    if (!URI.test(String.fromCharCode(...uri))) bad();
    att.key = `${tag}:${toHex(uri)}`;
  } else return att;
  if (p.p !== p.end) bad();
  return att;
}

// Pass 1 over one node: framing, item and depth limits, message lengths and cost (3.3, 3.3a).
function frame(r, depth, len, st) {
  if (depth > OTS_LIMITS.depth || ++st.items > OTS_LIMITS.items) bad();
  const node = { ops: [], atts: [] };
  const seen = new Set();
  for (;;) {
    let tag = r.u8();
    const more = tag === 0xff;
    if (more) tag = r.u8();
    if (tag === 0x00) {
      if (++st.items > OTS_LIMITS.items) bad();
      node.atts.push(attestation(r));
    } else {
      if (!OPS[tag]) bad();
      const arg = tag === 0xf0 || tag === 0xf1 ? r.varbytes(1, OTS_LIMITS.arg) : new Uint8Array(0);
      const key = `${tag}:${toHex(arg)}`;
      if (seen.has(key)) bad();
      seen.add(key);
      const out = OUT_LEN[tag](len, arg.length);
      if (len > (tag === 0xf3 ? OTS_LIMITS.hexIn : OTS_LIMITS.msg) || len === 0 || out > OTS_LIMITS.msg) bad();
      st.ops += tag === 0x67 ? KECCAK_OP_WEIGHT : 1;
      st.bytes += len + arg.length;
      node.ops.push({ tag, arg, child: frame(r, depth + 1, out, st) });
    }
    if (!more) return node;
  }
}

// Detached header (V5) and pass 1. Returns {tree, ops, bytes, size}.
export function framePass(bytes, expected) {
  if (bytes.length > OTS_LIMITS.proof) bad();
  const r = new Reader(bytes);
  if (!eq(r.take(MAGIC.length), MAGIC)) bad();
  if (r.u8() !== 1) bad('unsupported');
  const fh = r.u8();
  if (fh !== 0x02 && fh !== 0x03 && fh !== 0x08) bad();
  if (fh !== 0x08) bad('unsupported');
  const dg = r.take(32);
  if (!eq(dg, expected)) bad('digest_mismatch');
  const st = { items: 0, ops: 0, bytes: 0 };
  const tree = frame(r, 1, 32, st);
  if (r.p !== r.end) bad();
  return { tree, digest: dg.slice(), ops: st.ops, bytes: st.bytes, size: bytes.length };
}

// Pass 2: evaluate a framed proof. Equal attestations on one node count once (3.4).
export function evaluate(framed) {
  const ev = { pairs: [], heights: [], pending: 0, unsupported: 0 };
  const walk = (node, msg) => {
    const done = new Set();
    for (const a of node.atts) {
      if (done.has(a.key)) continue;
      done.add(a.key);
      if (a.tag === BITCOIN) ev.pairs.push({ msg, height: a.height });
      else if (a.tag === PENDING) ev.pending++;
      else ev.unsupported++;
    }
    for (const op of node.ops) walk(op.child, OPS[op.tag](msg, op.arg));
  };
  walk(framed.tree, framed.digest);
  ev.heights = [...new Set(ev.pairs.map((p) => p.height))].sort((a, b) => a - b);
  return ev;
}

// Per-run budget (3.3a): {ops, bytes} totals; add() is false when the budget ran out.
export const newOtsBudget = () => ({
  ops: 0,
  bytes: 0,
  add(f) {
    this.ops += f.ops;
    this.bytes += f.bytes;
    return this.ops <= OTS_BUDGET.ops && this.bytes <= OTS_BUDGET.bytes;
  },
});

export function inspect(bytes, expected, framed = framePass(bytes, expected), ev = evaluate(framed)) {
  return {
    format: 'prove.ots-inspection.v1',
    sha256: toHex(framed.digest),
    bytes: bytes.length,
    bitcoin_heights: ev.heights,
    pending_count: ev.pending,
    unsupported_attestations: ev.unsupported,
  };
}

// 3.4 verify against a view: Map height -> {height, hash, merkle (32 bytes), time, confirmations}.
export function verifyEvidence(ev, view, minimum = 6) {
  const valid = [];
  let invalid = 0;
  if (view) {
    for (const { msg, height } of ev.pairs) {
      const block = view.get(height);
      if (!block) continue;
      if (msg.length === 32 && eq(msg, block.merkle)) valid.push(block);
      else invalid++;
    }
  }
  const base = { required_heights: ev.heights, ignored_invalid_attestations: 0, unsupported_attestations: ev.unsupported };
  if (valid.length) {
    const q = valid.filter((b) => b.confirmations >= minimum);
    const pick = (q.length ? q : valid).reduce((a, b) => (b.height < a.height ? b : a));
    return {
      state: q.length ? 'anchored' : 'insufficient_confirmations',
      height: pick.height, hash: pick.hash, time: pick.time, confirmations: pick.confirmations,
      ...base, ignored_invalid_attestations: invalid,
    };
  }
  if (invalid) throw new ProofError('contradicted', 'no valid cached Bitcoin witness; a cached header contradicts the proof');
  const none = { height: null, hash: null, time: null, confirmations: null, ...base };
  if (ev.pairs.length) return { state: 'insufficient_chain', ...none };
  if (ev.pending) return { state: 'pending', ...none };
  throw noWitness();
}

export const noWitness = () => new ProofError('no_witness', 'proof contains no supported Bitcoin or pending witness');
export const P_30957806 = true; // see version.js
