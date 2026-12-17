// --tokens mode of tests/js/fuzz_differential.mjs: RFC 3161 tokens from the vector corpus
// (real FreeTSA and DigiCert replies and synthetic ones) and tokens signed here by the test forge,
// then DER-aware mutations: lengths, tags, OIDs, times, integers, extension flags, ESS values,
// certificate counts, signatures and element order. Everything is drawn from the caller's seeded
// random source, so a seed always gives the same inputs.

import { readdirSync, readFileSync, existsSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { cat, tlv, seq, set, ctx, oid, octet, int, utime, gtime, alg, NULL, tree, build } from './der_build.mjs';
import { OIDS, keyPair, makeCert, makeToken, pki, name, ext, caExts, tsaExts } from './forge.mjs';
import { rootsOverride, hexBytes } from './vector_io.mjs';
import { oidBytes } from '../../../web/verify/der.js';

// The corpus: every tests/vectors/rfc3161 case, with its own roots or the pinned ones (null).
export function tokenCorpus(dir) {
  if (!existsSync(dir)) return [];
  return readdirSync(dir).filter((d) => statSync(join(dir, d)).isDirectory()).sort().map((d) => ({
    name: d,
    bytes: new Uint8Array(readFileSync(join(dir, d, 'reply.tsr'))),
    digest: hexBytes(readFileSync(join(dir, d, 'digest.hex'), 'utf8')),
    roots: (rootsOverride(join(dir, d)) ?? null)?.map((r) => r.der) ?? null,
  }));
}

// A lenient DER tree: constructed elements and OCTET or BIT STRINGs that hold exactly one
// SEQUENCE get kids; anything that does not parse stays a primitive with its raw content.
function parseList(b, s, end) {
  const out = [];
  while (s < end) {
    if (end - s < 2) return null;
    const t = b[s];
    let len = b[s + 1];
    let c = s + 2;
    if (len & 0x80) {
      const n = len & 0x7f;
      if (n < 1 || n > 4 || c + n > end) return null;
      len = 0;
      for (let i = 0; i < n; i++) len = len * 256 + b[c + i];
      c += n;
    }
    if (c + len > end) return null;
    out.push(node(t, b.slice(c, c + len)));
    s = c + len;
  }
  return out;
}

function node(t, v) {
  if (t & 0x20) {
    const kids = parseList(v, 0, v.length);
    if (kids) return { t, kids };
  }
  if (t === 0x04 && v.length && v[0] === 0x30) {
    const kids = parseList(v, 0, v.length);
    if (kids && kids.length === 1) return { t, wrap: [], kids };
  }
  if (t === 0x03 && v.length > 1 && v[0] === 0 && v[1] === 0x30) {
    const kids = parseList(v, 1, v.length);
    if (kids && kids.length === 1) return { t, wrap: [0], kids };
  }
  return { t, v };
}

function lengthOf(n, mode) {
  const minimal = n < 128 ? [n] : (() => {
    const o = [];
    for (let v = n; v > 0; v = Math.floor(v / 256)) o.unshift(v % 256);
    return [0x80 | o.length, ...o];
  })();
  switch (mode) {
    case 'long': { // long form, possibly for a short length
      const o = [];
      for (let v = n; v > 0; v = Math.floor(v / 256)) o.unshift(v % 256);
      if (!o.length) o.push(0);
      return [0x80 | o.length, ...o];
    }
    case 'zero': { const m = minimal.length === 1 ? [0x81, n] : minimal; return [0x80 | (m.length), 0, ...m.slice(1)]; }
    case 'five': return [0x85, 0, ...[3, 2, 1, 0].map((k) => Math.floor(n / 256 ** k) % 256)];
    case 'plus': return lengthOf(n + 1);
    case 'minus': return lengthOf(Math.max(0, n - 1));
    default: return minimal;
  }
}

function encode(n) {
  const body = n.kids ? cat(n.wrap ?? [], ...n.kids.map(encode)) : n.v;
  if (n.len === 'indef') return cat([n.t, 0x80], body, [0, 0]);
  return cat([n.t], lengthOf(body.length, n.len), body);
}

function walk(n, parent, index, out) {
  out.push({ n, parent, index });
  if (n.kids) n.kids.forEach((k, i) => walk(k, n, i, out));
  return out;
}

const KNOWN_OIDS = ['2.16.840.1.101.3.4.2.1', '2.16.840.1.101.3.4.2.2', '2.16.840.1.101.3.4.2.3', '1.3.14.3.2.26',
  '1.2.840.113549.1.1.1', '1.2.840.113549.1.1.11', '1.2.840.113549.1.1.12', '1.2.840.113549.1.1.13', '1.2.840.113549.1.1.10',
  '1.2.840.113549.1.1.5', '1.2.840.10045.4.3.2', '1.2.840.10045.4.3.3', '1.2.840.10045.4.3.4', '1.2.840.10045.2.1',
  '1.2.840.10045.3.1.7', '1.3.132.0.34', '1.3.132.0.35', '1.3.101.112', '1.2.840.113549.1.7.2', '1.2.840.113549.1.7.1',
  '1.2.840.113549.1.9.16.1.4', '1.2.840.113549.1.9.3', '1.2.840.113549.1.9.4', '1.2.840.113549.1.9.16.2.12',
  '1.2.840.113549.1.9.16.2.47', '1.3.6.1.5.5.7.3.8', '1.3.6.1.5.5.7.3.1', '2.5.29.19', '2.5.29.15', '2.5.29.37',
  '2.5.29.14', '2.5.29.32', '2.5.4.3', '2.5.4.10', '2.999.1', '0.0', '2.40.1'];
const TIMES = ['20261107120000Z', '20261107120000.5Z', '20261107120000.50Z', '20261107120000.123456Z', '20261107120000.1234567Z',
  '20261107120060Z', '20261307120000Z', '20260230120000Z', '20240229120000Z', '20250229120000Z', '261107120000Z', '491231235959Z',
  '500101000000Z', '20500101000000Z', '20491231235959Z', '20500101000000.5Z', '00001107120000Z', '2026110712000Z',
  '20261107120000', '20261107120000+0100', '99991231235959Z', '20210101000000Z', '19700101000000Z', '20391231235959Z',
  '20381231235959Z', '20200101000000Z', '200101000000Z', '391231235959Z', '20261107240000Z', '20261107125900Z', '2026110712000.Z'];
const TAGS = [0x30, 0x31, 0x02, 0x04, 0x06, 0x05, 0x01, 0x03, 0x17, 0x18, 0x0c, 0x13, 0x16, 0x1e, 0x14, 0xa0, 0xa1, 0xa3,
  0xa4, 0x80, 0x81, 0x24, 0x1f, 0x00, 0x10];
const INTS = [[0], [1], [2], [3], [0x7f], [0x80], [0x00, 0x80], [0x00, 0x01], [0xff], [0xff, 0x80], [0xff, 0x7f], [], [0x01, 0x00, 0x01],
  [0x00, 0xff, 0xff], [0x40, 0, 0, 0, 0, 0, 0, 0, 0]];

function mutateNode(R, all, root) {
  const { n, parent, index } = R.pick(all);
  const enc8 = (s) => new TextEncoder().encode(s);
  // Weighted toward edits that keep the DER readable, so more inputs reach the later steps.
  switch (R.pick([0, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 7, 8, 9, 9, 10, 10, 11, 11])) {
    case 0: n.len = R.pick(['long', 'zero', 'five', 'plus', 'minus', 'indef']); break;
    case 1: n.t = R.chance(0.5) ? n.t ^ 0x20 : R.pick(TAGS); break;
    case 2: { // OIDs
      if (n.t !== 0x06) { Object.assign(n, { t: 0x06, kids: undefined, wrap: undefined, v: oidBytes(R.pick(KNOWN_OIDS)) }); break; }
      const v = Array.from(n.v ?? []);
      switch (R.int(5)) {
        case 0: n.v = oidBytes(R.pick(KNOWN_OIDS)); break;
        case 1: n.v = Uint8Array.from([...v, 0x80]); break;
        case 2: n.v = Uint8Array.from([0x80, ...v]); break;
        case 3: if (v.length) { v[R.int(v.length)] ^= 1 << R.int(8); n.v = Uint8Array.from(v); } break;
        default: n.v = new Uint8Array(0);
      }
      break;
    }
    case 3: // times
      if (n.t === 0x17 || n.t === 0x18 || R.chance(0.2)) {
        const text = R.pick(TIMES);
        Object.assign(n, { t: R.chance(0.85) ? (text.length <= 13 ? 0x17 : 0x18) : (text.length <= 13 ? 0x18 : 0x17), kids: undefined, v: enc8(text) });
      }
      break;
    case 4: // integers
      if (n.t === 0x02 || R.chance(0.2)) Object.assign(n, { t: 0x02, kids: undefined, wrap: undefined, v: Uint8Array.from(R.pick(INTS)) });
      break;
    case 5: // booleans and critical flags
      if (n.t === 0x01) n.v = Uint8Array.from(R.pick([[0xff], [0x01], [0x00], [], [0xff, 0xff]]));
      else if (n.kids && n.t === 0x30) n.kids.splice(Math.min(1, n.kids.length), 0, { t: 0x01, v: Uint8Array.from(R.pick([[0xff], [0x01], [0x00]])) });
      break;
    case 6: if (parent) parent.kids.splice(index, 1); break;
    case 7: if (parent) parent.kids.splice(index + 1, 0, structuredClone(n)); break;
    case 8: if (parent && parent.kids.length > 1) {
      const j = R.int(parent.kids.length);
      [parent.kids[index], parent.kids[j]] = [parent.kids[j], parent.kids[index]];
    } break;
    case 9: // a primitive's bytes: flip (signatures), cut or extend
      if (n.v) {
        const v = Array.from(n.v);
        const k = R.int(3);
        if (k === 0 && v.length) v[R.int(v.length)] ^= 1 << R.int(8);
        else if (k === 1) v.length = R.int(v.length + 1);
        else v.push(R.int(256));
        n.v = Uint8Array.from(v);
      } else if (n.kids) n.kids.push(R.pick([{ t: 0x05, v: new Uint8Array(0) }, { t: 0x02, v: Uint8Array.from([0]) }, { t: 0x06, v: oidBytes('2.999.1') }]));
      break;
    case 10: { // certificate counts and repeated values: the [0] certificate pool, attribute SETs
      const pools = all.filter((x) => x.n.t === 0xa0 && x.n.kids && x.n.kids.length && x.n.kids.every((k) => k.t === 0x30));
      const sets = all.filter((x) => x.n.t === 0x31 && x.n.kids && x.n.kids.length);
      const target = R.chance(0.5) && pools.length ? R.pick(pools).n : sets.length ? R.pick(sets).n : null;
      if (!target) break;
      const r = R.int(4);
      if (r === 0) while (target.kids.length < 33) target.kids.push(structuredClone(R.pick(target.kids)));
      else if (r === 1) target.kids.push(structuredClone(R.pick(target.kids)));
      else if (r === 2) target.kids.splice(R.int(target.kids.length), 1);
      else target.kids.reverse();
      break;
    }
    default: { // ESS: an IssuerSerial or extra item after a certHash
      const ids = all.filter((x) => x.n.t === 0x30 && x.n.kids && x.n.kids[0] && x.n.kids[0].t === 0x04 && x.n.kids[0].v && [20, 32, 48, 64].includes(x.n.kids[0].v.length));
      if (!ids.length) break;
      const id = R.pick(ids).n;
      const issuer = all.find((x) => x.n.t === 0x30 && x.n.kids && x.n.kids.length >= 6 && x.n.kids[0].t === 0xa0);
      const iss = issuer ? issuer.n.kids[3] : { t: 0x30, kids: [] };
      const serial = issuer ? issuer.n.kids[1] : { t: 0x02, v: Uint8Array.from([1]) };
      const gn = R.chance(0.8) ? { t: 0xa4, kids: [structuredClone(iss)] } : { t: R.pick([0x86, 0xa1]), v: enc8('x') };
      const is = { t: 0x30, kids: [{ t: 0x30, kids: R.chance(0.9) ? [gn] : [gn, gn] }, structuredClone(serial)] };
      if (R.chance(0.1)) is.kids.push({ t: 0x03, v: Uint8Array.from([0, 1]) });
      id.kids.splice(1, id.kids.length - 1, is, ...(R.chance(0.1) ? [{ t: 0x05, v: new Uint8Array(0) }] : []));
    }
  }
  return root;
}

// 1 to 3 DER-aware mutations; a raw byte edit now and then.
export function mutateToken(R, bytes) {
  const top = parseList(bytes, 0, bytes.length);
  let out = bytes;
  if (top && top.length === 1 && R.chance(0.92)) {
    const root = top[0];
    for (let k = 1 + R.int(3); k > 0; k--) mutateNode(R, walk(root, null, 0, []), root);
    out = encode(root);
  }
  if (out === bytes || R.chance(0.05)) {
    const b = Array.from(out);
    const i = R.int(b.length || 1);
    switch (R.int(4)) {
      case 0: if (b.length) b[i] ^= 1 << R.int(8); break;
      case 1: b.length = i; break;
      case 2: b.push(R.int(256)); break;
      default: b.splice(i, 0, R.int(256));
    }
    out = Uint8Array.from(b);
  }
  return out;
}

// Signed synthetic tokens: a few PKIs built once, then tokens whose options and certificates
// change before signing, so the change reaches the late steps (binding, signature, chain).
export async function tokenForge() {
  const kinds = [['p256', 0], ['p384', 1], ['rsa2048', 2], ['p256', 1]];
  const pkis = [];
  for (const [kind, intermediates] of kinds) pkis.push({ kind, ...(await pki({ kind, intermediates })) });
  const spare = await keyPair('p256');
  return { pkis, spare };
}

const GEN = ['20261107213218Z', '20261107213218.5Z', '20261107213218.123Z', '20361107213218Z', '20241107213218Z',
  '19991231235959Z', '20261107213218.50Z', '261107213218Z'];

export async function forgedToken(R, F, digest) {
  const P = R.pick(F.pkis);
  const o = { digest, signer: P.signer, signerKey: P.signerKey, pool: [P.signer, ...P.chain] };
  let roots = [P.root];
  if (R.chance(0.3)) o.genTime = R.pick(GEN);
  if (R.chance(0.2)) o.dh = R.pick(['SHA-256', 'SHA-384', 'SHA-512']);
  if (R.chance(0.15) && !P.signerKey.alg.startsWith('rsa')) o.sigAlg = R.pick(['ec256', 'ec384', 'ec512']);
  if (R.chance(0.2)) o.ess = R.pick(['v1', 'both', 'none', 'v2']);
  if (R.chance(0.1)) o.sdVersion = R.pick([1, 2, 3, 4]);
  if (R.chance(0.1)) o.digestAlgs = R.pick([set(alg(OIDS.sha256), alg(OIDS.sha384)), set(), set(alg(OIDS.sha512)), set(seq(oid(OIDS.sha256)))]);
  if (R.chance(0.1)) o.status = R.pick([0, 1, 2]);
  if (R.chance(0.1)) o.tstExtra = [R.pick([int(42), seq(int(1)), ctx(0, int(1)), octet([1])])];
  if (R.chance(0.15)) {
    const tr = tree(P.signer);
    const issuer = build(tr.kids[0].kids[3]);
    const serial = R.chance(0.8) ? build(tr.kids[0].kids[1]) : int(99);
    o.essExtra = [seq(seq(ctx(4, R.chance(0.8) ? issuer : name('Other'))), serial)];
  }
  if (R.chance(0.15)) {
    const pool = o.pool.slice();
    switch (R.int(4)) {
      case 0: pool.reverse(); break;
      case 1: pool.push(P.root); break;
      case 2: pool.splice(1); break;
      default: while (pool.length < 32 + R.int(2)) pool.push(P.root);
    }
    o.pool = pool;
  }
  if (R.chance(0.25)) {
    // A re-issued signer certificate: validity, extensions, version or the key, signed by its issuer.
    const exts = R.pick([tsaExts(), tsaExts(false), [...tsaExts(), ext('2.5.29.32', true, seq())], [], caExts(),
      [...tsaExts(), ext(OIDS.eku, true, seq(oid(OIDS.timeStamping)))], [ext(OIDS.eku, true, seq(oid('1.3.6.1.5.5.7.3.1'), oid(OIDS.timeStamping)))]]);
    const validity = R.pick([{}, { na: '261107000000Z' }, { nb: '270101000000Z' }, { naDer: gtime('20500101000000Z') }, { nbDer: gtime('20200101000000Z') }]);
    const subject = R.pick([P.signerName, name(''), seq(), seq(set(seq(oid(OIDS.cn), tlv(0x13, [0x41, 0xe9])))),
      seq(set(seq(oid(OIDS.cn), tlv(0x1e, [0, 0x41, 0xd8, 0x00])))), seq(set(seq(oid(OIDS.cn), tlv(0x14, [0x41, 0x5c]))))]);
    const signerKey = R.chance(0.1) ? F.spare : P.signerKey;
    o.signer = await makeCert({ serial: R.pick([7, 8]), issuer: P.issuerName, subject, key: signerKey, signer: P.issuerKey, exts,
      version: R.pick([2, 2, 2, false, 0]), ...validity });
    o.signerKey = signerKey;
    o.pool = [o.signer, ...P.chain];
  }
  if (R.chance(0.05)) roots = [];
  if (R.chance(0.05)) roots = [F.pkis[(F.pkis.indexOf(P) + 1) % F.pkis.length].root, P.root];
  return { bytes: await makeToken(o), roots };
}

export { cat, tlv, NULL, utime };
