// --proofs mode of tests/js/fuzz_differential.mjs: OpenTimestamps proofs from the vector corpus
// and random synthetic trees, then grammar-aware mutations of ops, varuints, attestation tags,
// payloads, depth and the detached header. Drawn from the caller's seeded random source.

import { readdirSync, readFileSync, existsSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { cat } from './der_build.mjs';
import { MAGIC, TAG } from './ots_build.mjs';
import { hexBytes } from './vector_io.mjs';

// The corpus: every tests/vectors/ots case committed as proof.ots (the 16 MiB recipes are left
// out), with its chain.json case name when it has one.
export function proofCorpus(dir) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).filter((d) => statSync(join(dir, d)).isDirectory() && existsSync(join(dir, d, 'proof.ots'))).sort().map((d) => ({
    name: d,
    bytes: new Uint8Array(readFileSync(join(dir, d, 'proof.ots'))),
    digest: hexBytes(readFileSync(join(dir, d, 'digest.hex'), 'utf8')),
    chain: existsSync(join(dir, d, 'chain.json')) ? d : null,
  }));
}

const BINARY = [0xf0, 0xf1];
const UNARY = [0x02, 0x03, 0x08, 0x67, 0xf2, 0xf3];
const ATT_TAGS = [TAG.bitcoin, TAG.pending, TAG.litecoin, TAG.unknown, '30fe8087b5c7ead7', '0588960d73d71900', '0000000000000000'];

function varuint(n, mode) {
  const out = [];
  let v = BigInt(n);
  do {
    let b = Number(v & 0x7fn);
    v >>= 7n;
    if (v > 0n) b |= 0x80;
    out.push(b);
  } while (v > 0n);
  if (mode === 'nonmin') { out[out.length - 1] |= 0x80; out.push(0); }
  if (mode === 'ten') { while (out.length < 10) { out[out.length - 1] |= 0x80; out.push(0); } }
  return Uint8Array.from(out);
}

// A lenient reader of the grammar of spec 1B 3.1 with no limits; null when it does not parse.
function reader(b) {
  let p = 0;
  const u8 = () => { if (p >= b.length) throw new RangeError('end'); return b[p++]; };
  const take = (n) => { if (n > b.length - p) throw new RangeError('end'); p += n; return b.slice(p - n, p); };
  const vu = () => { let v = 0; for (let i = 0; i < 10; i++) { const x = u8(); v += (x & 0x7f) * 2 ** (7 * i); if (!(x & 0x80)) return v; } throw new RangeError('varuint'); };
  const entry = (tag, depth) => {
    if (tag === 0) return { k: 'att', tag: take(8), payload: take(vu()) };
    if (BINARY.includes(tag)) return { k: 'op', tag, arg: take(vu()), child: nodeAt(depth + 1) };
    if (UNARY.includes(tag)) return { k: 'op', tag, arg: null, child: nodeAt(depth + 1) };
    throw new RangeError('tag');
  };
  const nodeAt = (depth) => {
    if (depth > 400) throw new RangeError('depth');
    const entries = [];
    let tag = u8();
    while (tag === 0xff) { entries.push(entry(u8(), depth)); tag = u8(); }
    entries.push(entry(tag, depth));
    return { entries };
  };
  return { u8, take, nodeAt, done: () => p === b.length };
}

export function parseProof(bytes) {
  try {
    const r = reader(bytes);
    const magic = r.take(MAGIC.length);
    const major = r.u8();
    const fh = r.u8();
    const digest = r.take(fh === 0x02 || fh === 0x03 ? 20 : 32);
    const root = r.nodeAt(1);
    return r.done() ? { magic, major, fh, digest, root } : null;
  } catch (e) {
    if (e instanceof RangeError) return null;
    throw e;
  }
}

function encodeNode(n) {
  return cat(...n.entries.map((e, i) => cat(i < n.entries.length - 1 ? [0xff] : [], encodeEntry(e))));
}
function encodeEntry(e) {
  if (e.k === 'att') return cat([0], e.tag, varuint(e.payload.length, e.enc), e.payload);
  return cat([e.tag], e.arg ? cat(varuint(e.arg.length, e.enc), e.arg) : [], encodeNode(e.child));
}
export const encodeProof = (p) => cat(p.magic, [p.major, p.fh], p.digest, encodeNode(p.root));

function entries(n, out = [], depth = 1) {
  n.entries.forEach((e, i) => {
    out.push({ node: n, i, e, depth });
    if (e.k === 'op') entries(e.child, out, depth + 1);
  });
  return out;
}

const enc = (s) => new TextEncoder().encode(s);
const bytesOf = (R, n) => Uint8Array.from({ length: n }, () => R.int(256));

function payloadFor(R, tag) {
  const hex = Buffer.from(tag).toString('hex');
  if ([TAG.bitcoin, TAG.litecoin, '30fe8087b5c7ead7'].includes(hex)) {
    const h = R.pick([0, 1, 3, 5, 358391, 840000, 975020, 2 ** 32 - 1, 2 ** 32, 2 ** 53 - 1]);
    const v = varuint(h, R.pick([undefined, undefined, undefined, undefined, 'nonmin', 'ten']));
    return R.chance(0.05) ? cat(v, [0]) : v;
  }
  if (hex === TAG.pending) {
    const uri = R.pick(['https://a.pool.opentimestamps.org', 'https://x', '', 'a'.repeat(1000), 'a'.repeat(1001),
      'https://bad uri', 'https://x/é', 'http://a.b/c?d=e', 'https://a-b_c.d:443/e']);
    const u = enc(uri);
    return cat(varuint(u.length, R.pick([undefined, undefined, 'nonmin'])), u, R.chance(0.05) ? [0] : []);
  }
  return bytesOf(R, R.pick([0, 1, 8, 8, 100, 100, 8192, 8193]));
}

function newAtt(R) {
  const tag = hexBytes(R.pick(ATT_TAGS));
  return { k: 'att', tag, payload: payloadFor(R, tag) };
}

function randomNode(R, depth) {
  const n = { entries: [] };
  for (let k = 1 + R.int(3); k > 0; k--) {
    if (depth > 5 || R.chance(0.4)) n.entries.push(newAtt(R));
    else {
      const tag = R.pick([...UNARY, ...BINARY]);
      n.entries.push({ k: 'op', tag, arg: BINARY.includes(tag) ? bytesOf(R, 1 + R.int(40)) : null, child: randomNode(R, depth + 1) });
    }
  }
  return n;
}

export function syntheticProof(R) {
  const digest = bytesOf(R, 32);
  return { bytes: encodeProof({ magic: MAGIC, major: 1, fh: 0x08, digest, root: randomNode(R, 1) }), digest };
}

function chainOf(tag, arg, k, leaf) {
  let child = leaf;
  for (let i = 0; i < k; i++) child = { entries: [{ k: 'op', tag, arg, child }] };
  return child;
}

function mutateParsed(R, p) {
  const all = entries(p.root);
  const at = R.pick(all);
  const { node, i, e } = at;
  // Weighted so that about half the inputs still frame and reach evaluation.
  switch (R.pick([0, 1, 2, 3, 3, 4, 4, 5, 5, 6, 6, 6, 6, 7, 8, 9, 9, 9, 10, 11, 12])) {
    case 0: if (e.k === 'op') {
      e.tag = R.chance(0.8) ? R.pick([...UNARY, ...BINARY]) : R.pick([0x00, 0x01, 0xfe, 0xf4, 0x04, 0xff]);
      if (BINARY.includes(e.tag) && !e.arg) e.arg = bytesOf(R, 4);
      else if (!BINARY.includes(e.tag) && R.chance(0.8)) e.arg = null;
    } break;
    case 1: if (e.k === 'op') e.arg = bytesOf(R, R.pick([0, 1, 1, 32, 32, 4064, 4096, 4097, 1 + R.int(64), 1 + R.int(64)])); break;
    case 2: node.entries.splice(i + 1, 0, structuredClone(e)); break;
    case 3: if (node.entries.length > 1) node.entries.splice(i, 1); break;
    case 4: if (node.entries.length > 1) { const j = R.int(node.entries.length); [node.entries[i], node.entries[j]] = [node.entries[j], node.entries[i]]; } break;
    case 5: if (e.k === 'att') e.tag = R.chance(0.8) ? hexBytes(R.pick(ATT_TAGS)) : bytesOf(R, 8); break;
    case 6: if (e.k === 'att') e.payload = payloadFor(R, e.tag); break;
    case 7: { // depth: a chain of ops in front of this entry
      const k = R.pick([1, 2, 5, 20, 250, 253, 254, 255, 256, 257]) - (R.chance(0.5) ? at.depth - 1 : 0);
      node.entries[i] = { k: 'op', tag: 0xf2, arg: null, child: chainOf(0xf2, null, Math.max(0, k - 1), { entries: [e] }) };
      break;
    }
    case 8: e.enc = R.pick(['nonmin', 'nonmin', 'ten', undefined]); break;
    case 9: node.entries.splice(i, 0, R.chance(0.5) ? newAtt(R) : { k: 'op', tag: R.pick(UNARY), arg: null, child: { entries: [newAtt(R)] } }); break;
    case 10: { // message lengths near the limits
      const leaf = { entries: [newAtt(R)] };
      node.entries[i] = R.chance(0.5)
        ? { k: 'op', tag: 0xf0, arg: bytesOf(R, R.pick([4064, 4065, 2016, 2017])), child: R.chance(0.5) ? leaf : { entries: [{ k: 'op', tag: 0xf3, arg: null, child: leaf }] } }
        : chainOf(0xf3, null, R.pick([5, 6, 7]), leaf).entries[0];
      break;
    }
    case 11: { // the detached header
      const k = R.int(4);
      if (k === 0) p.major = R.pick([0, 1, 2, 255]);
      else if (k === 1) p.fh = R.pick([0x02, 0x03, 0x08, 0x67, 0xf0, 0x00]);
      else if (k === 2) { p.digest = p.digest.slice(); p.digest[R.int(p.digest.length)] ^= 1; }
      else { p.magic = p.magic.slice(); p.magic[R.int(p.magic.length)] ^= 1; }
      break;
    }
    default: if (e.k === 'op' && e.child.entries.length) e.child.entries.length = R.int(e.child.entries.length);
  }
}

// 1 to 3 grammar-aware mutations; raw byte edits when the proof does not parse, and now and then.
export function mutateProof(R, bytes) {
  const p = parseProof(bytes);
  let out = bytes;
  if (p && R.chance(0.92)) {
    for (let k = 1 + R.int(3); k > 0; k--) mutateParsed(R, p);
    out = encodeProof(p);
  }
  if (out === bytes || R.chance(0.05)) {
    const b = Array.from(out);
    const i = R.int(b.length || 1);
    switch (R.int(4)) {
      case 0: if (b.length) b[i] ^= 1 << R.int(8); break;
      case 1: b.length = i; break;
      case 2: b.push(R.int(256)); break;
      default: b.splice(i, 0, R.pick([0x00, 0xff, 0x08, 0xf0, 0x80]));
    }
    out = Uint8Array.from(b);
  }
  return out;
}
