// RFC 3161 timestamp token check, spec 1B part 2: certificate parsing (2.4), signature
// checks through WebCrypto (2.5), the checklist in order (2.6), binding (2.7), chain (2.8)
// and the per-file signature budget with its memo (2.8a).

import {
  ProofError, bad, content, whole, one, inner, items, at, need, seqItems, integer, oid, oidText,
  oidBytes, eq, algorithm, time, lengthBytes,
} from './der.js';
import { toHex } from './sha256.js';
import { decodeCanonicalBase64 } from './base64.js';
import { TSA_ROOTS } from './tsa-roots.js';

const subtle = () => globalThis.crypto.subtle;

const O = {};
for (const [k, v] of Object.entries({
  sha256: '2.16.840.1.101.3.4.2.1', sha384: '2.16.840.1.101.3.4.2.2', sha512: '2.16.840.1.101.3.4.2.3',
  rsa: '1.2.840.113549.1.1.1', rsa256: '1.2.840.113549.1.1.11', rsa384: '1.2.840.113549.1.1.12',
  rsa512: '1.2.840.113549.1.1.13', ec256: '1.2.840.10045.4.3.2', ec384: '1.2.840.10045.4.3.3',
  ec512: '1.2.840.10045.4.3.4', signedData: '1.2.840.113549.1.7.2', tstInfo: '1.2.840.113549.1.9.16.1.4',
  contentType: '1.2.840.113549.1.9.3', messageDigest: '1.2.840.113549.1.9.4',
  scv1: '1.2.840.113549.1.9.16.2.12', scv2: '1.2.840.113549.1.9.16.2.47', timeStamping: '1.3.6.1.5.5.7.3.8',
  bc: '2.5.29.19', ku: '2.5.29.15', eku: '2.5.29.37', ski: '2.5.29.14', cn: '2.5.4.3',
  ecKey: '1.2.840.10045.2.1', p256: '1.2.840.10045.3.1.7', p384: '1.3.132.0.34',
})) O[k] = oidBytes(v);

const is = (v, name) => eq(v, O[name]);
const hexOf = (v) => toHex(v);
const HASH = [['sha256', 'SHA-256'], ['sha384', 'SHA-384'], ['sha512', 'SHA-512']];
const hashOf = (v) => (HASH.find(([n]) => is(v, n)) ?? [])[1] ?? null;
const SIG = [['rsa256', 'RSA', 'SHA-256'], ['rsa384', 'RSA', 'SHA-384'], ['rsa512', 'RSA', 'SHA-512'],
  ['ec256', 'EC', 'SHA-256'], ['ec384', 'EC', 'SHA-384'], ['ec512', 'EC', 'SHA-512']];
const CURVES = [['p256', 'P-256', 32, 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551n],
  ['p384', 'P-384', 48, 0xffffffffffffffffffffffffffffffffffffffffffffffffc7634d81f4372ddf581a0db248b0a77aecec196accc52973n]];

export const SIGNATURE_BUDGET = 4000;
export const MAX_TOKEN = 128 * 1024;
const MAX_POOL = 32;
const MAX_ROUNDS = 8;

// The time row stops when the file budget of 2.8a runs out.
export class BudgetStop extends Error {}

export async function digest(name, bytes) {
  return new Uint8Array(await subtle().digest(name, bytes));
}

const big = (v) => (v.length ? BigInt(`0x${hexOf(v)}`) : 0n);

// 2.4 C1 to C4, with r2 resolutions 2 and 3.
export function parseCert(el) {
  const [tbs, alg, sig] = seqItems(el, 3, true);
  need(tbs, 0x30);
  need(alg, 0x30);
  const sv = content(need(sig, 0x03));
  if (sv.length === 0 || sv[0] !== 0) bad();
  let f = items(tbs);
  if (!f.length || f[0].t !== 0xa0 || integer(inner(f[0], 0x02)) !== 2n) bad();
  f = f.slice(1);
  if (f.length < 6) bad();
  const serial = integer(f[0]);
  if (!eq(whole(need(f[1], 0x30)), whole(alg))) bad();
  const validity = seqItems(f[3], 2, true);
  const nb = time(validity[0], 'cert');
  const na = time(validity[1], 'cert');
  for (const i of [2, 4, 5]) need(f[i], 0x30);
  const ext = new Map();
  for (const x of f.slice(6)) {
    if (x.t !== 0xa3) continue;
    for (const e of items(inner(x, 0x30))) {
      const p = items(need(e, 0x30));
      if (p.length < 2 || p.length > 3) bad();
      const name = hexOf(oid(p[0]));
      if (p.length === 3 && (need(p[1], 0x01) && !eq(content(p[1]), [0xff]))) bad();
      const value = content(need(p[p.length - 1], 0x04));
      if (ext.has(name)) bad();
      ext.set(name, { critical: p.length === 3, value });
    }
  }
  return {
    raw: whole(el), tbs: whole(tbs), alg, sig: sv.subarray(1), serial, issuer: whole(f[2]), subject: f[4],
    spki: whole(f[5]), nb, na, ext,
  };
}

export const parseCertBytes = (der) => parseCert(one(der, 0x30));

const extOf = (c, name) => c.ext.get(hexOf(O[name]));

// 2.4 C5.
function isCa(c) {
  const bc = extOf(c, 'bc');
  if (!bc) return false;
  const f = items(one(bc.value, 0x30));
  if (!f.length || f[0].t !== 0x01 || !eq(content(f[0]), [0xff])) return false;
  const ku = extOf(c, 'ku');
  if (ku) {
    const b = content(one(ku.value, 0x03));
    if (b.length < 2 || !(b[1] & 0x04)) return false;
  }
  return true;
}

// 2.4 C6.
function canStamp(c) {
  const eku = extOf(c, 'eku');
  if (!eku) return false;
  // The value is read even when the extension is not critical, as rfc3161.py can_stamp does.
  const usages = items(one(eku.value, 0x30)).map(oid);
  return eku.critical && usages.some((v) => is(v, 'timeStamping'));
}

// 2.4 C7.
const KNOWN_EXT = ['bc', 'ku', 'eku'].map((n) => hexOf(O[n]));
const unknownCritical = (c) => [...c.ext].some(([n, e]) => e.critical && !KNOWN_EXT.includes(n));

// 2.4 C8 with r2 resolution 7: the first CN, decoded by its string type.
const utf8 = new TextDecoder('utf-8', { fatal: false, ignoreBOM: true });
export const UNNAMED = 'an unnamed signer';

export function signerName(c) {
  let cn = null;
  for (const set of items(need(c.subject, 0x30))) {
    for (const atv of items(need(set, 0x31))) {
      const [type, value] = seqItems(atv, 2, true);
      if (is(oid(type), 'cn') && cn === null) cn = value;
    }
  }
  if (cn === null) return UNNAMED;
  const v = content(cn);
  let s;
  // UTF8String as UTF-8 with replacement; PrintableString and IA5String one byte each, U+FFFD
  // above 0x7f; BMPString as UTF-16BE; any other type with each byte outside 0x20 to 0x7e, and
  // the backslash, written \\xHH (rfc3161/README.md, as rfc3161.py _string does).
  const hex = (x) => `\\x${x.toString(16).padStart(2, '0')}`;
  if (cn.t === 0x0c) s = utf8.decode(v);
  else if (cn.t === 0x13 || cn.t === 0x16) s = [...v].map((x) => (x < 0x80 ? String.fromCharCode(x) : '\ufffd')).join('');
  else if (cn.t === 0x1e) s = new TextDecoder('utf-16be', { fatal: false, ignoreBOM: true }).decode(v);
  else s = [...v].map((x) => (x >= 0x20 && x <= 0x7e && x !== 0x5c ? String.fromCharCode(x) : hex(x))).join('');
  return s === '' ? UNNAMED : s;
}

// 2.5 S0: the SubjectPublicKeyInfo grammar. Returns null when the grammar fails.
function parseSpki(spki) {
  try {
    const [ai, bits] = seqItems(one(spki, 0x30), 2, true);
    const kb = content(need(bits, 0x03));
    if (kb.length === 0 || kb[0] !== 0) return null;
    const key = kb.subarray(1);
    const a = items(need(ai, 0x30));
    const kOid = oid(at(a, 0));
    if (is(kOid, 'rsa')) {
      const [n, e] = seqItems(one(key, 0x30), 2, true).map(integer);
      if (n <= 0n || e <= 0n) return null;
      return { type: 'rsa', n, e, nullParams: a.length === 2 && eq(whole(a[1]), [5, 0]) };
    }
    if (is(kOid, 'ecKey')) {
      if (a.length !== 2) return null;
      return { type: 'ec', curve: oid(a[1]), key };
    }
    return { type: 'other' };
  } catch (e) {
    if (e instanceof ProofError) return null;
    throw e;
  }
}

// ECDSA DER signature to raw r || s (2.5 S3 step 3), or null.
function rawEcdsa(sig, size, order) {
  try {
    const [r, s] = seqItems(one(sig, 0x30), 2, true);
    const out = new Uint8Array(2 * size);
    for (const [i, x] of [r, s].entries()) {
      const v = integer(x);
      if (v <= 0n || v >= order) return null;
      let c = content(x);
      if (c[0] === 0) c = c.subarray(1);
      out.set(c, i * size + size - c.length);
    }
    return out;
  } catch (e) {
    if (e instanceof ProofError) return null;
    throw e;
  }
}

async function tryImport(spki, alg) {
  try {
    return await subtle().importKey('spki', spki, alg, false, ['verify']);
  } catch {
    return null;
  }
}

// 2.5 check_signature, without the budget.
async function checkRaw(spki, algOid, message, signature, dig) {
  let fam, hash;
  if (is(algOid, 'rsa') && dig) [fam, hash] = ['RSA', dig];
  else {
    const s = SIG.find(([n]) => is(algOid, n));
    if (!s) bad('unsupported');
    [, fam, hash] = s;
  }
  const k = parseSpki(spki);
  if (fam === 'RSA') {
    if (!k || k.type !== 'rsa') return false;
    if (!k.nullParams) bad('unsupported');
    const bits = k.n.toString(2).length;
    if (bits < 2048 || bits > 4096 || !(k.e & 1n) || k.e < 3n || k.e > 2n ** 17n - 1n) bad('unsupported');
    const key = await tryImport(spki, { name: 'RSASSA-PKCS1-v1_5', hash });
    if (!key) return false;
    if (signature.length !== Math.ceil(bits / 8) || big(signature) >= k.n) return false;
    return subtle().verify('RSASSA-PKCS1-v1_5', key, signature, message);
  }
  if (!k || k.type !== 'ec') return false;
  const curve = CURVES.find(([n]) => is(k.curve, n));
  if (!curve) bad('unsupported');
  const [, namedCurve, size, order] = curve;
  if (k.key.length !== 1 + 2 * size || k.key[0] !== 4) return false;
  const key = await tryImport(spki, { name: 'ECDSA', namedCurve });
  if (!key) return false;
  const raw = rawEcdsa(signature, size, order);
  if (!raw) return false;
  return subtle().verify({ name: 'ECDSA', hash }, key, raw, message);
}

function lp(...parts) {
  let n = 0;
  for (const p of parts) n += 4 + p.length;
  const out = new Uint8Array(n);
  let o = 0;
  for (const p of parts) {
    new DataView(out.buffer).setUint32(o, p.length);
    out.set(p, o + 4);
    o += 4 + p.length;
  }
  return out;
}

// One signature budget per file (2.8a): {count, memo}.
export const newBudget = () => ({ count: 0, memo: new Map() });

export async function checkSignature(budget, spki, algOid, message, signature, dig) {
  const key = hexOf(await digest('SHA-256', lp(spki, algOid, message, signature, new TextEncoder().encode(dig ?? ''))));
  if (budget.memo.has(key)) {
    const r = budget.memo.get(key);
    if (r instanceof ProofError) throw r;
    return r;
  }
  if (budget.count >= SIGNATURE_BUDGET) throw new BudgetStop();
  budget.count++;
  let r;
  try {
    r = await checkRaw(spki, algOid, message, signature, dig);
  } catch (e) {
    if (e instanceof ProofError) budget.memo.set(key, e);
    throw e;
  }
  budget.memo.set(key, r);
  return r;
}

// 2.8 signed_by: the name comparison first, then the outer algorithm under R8.
async function signedBy(budget, child, issuer) {
  if (!eq(child.issuer, whole(issuer.subject))) return false;
  return checkSignature(budget, issuer.spki, algorithm(child.alg), child.tbs, child.sig, null);
}

const outside = (t, c) => t.key < c.nb.key || t.key > c.na.key;

// 2.8 chain building. Returns the root that ended the chain.
async function chain(budget, signer, pool, roots, gen) {
  if (!canStamp(signer)) bad('untrusted');
  let cur = signer;
  const seen = [signer.raw];
  for (let round = 0; round < MAX_ROUNDS; round++) {
    if (unknownCritical(cur)) bad('untrusted');
    if (outside(gen, cur)) bad('expired');
    for (const root of roots) {
      if (await signedBy(budget, cur, root)) {
        if (outside(gen, root)) bad('expired');
        return root;
      }
    }
    let step = null;
    for (const c of pool) {
      if (seen.some((x) => eq(x, c.raw)) || !isCa(c)) continue;
      if (await signedBy(budget, cur, c)) {
        step = c;
        break;
      }
    }
    if (!step) bad('untrusted');
    cur = step;
    seen.push(step.raw);
  }
  bad('untrusted', 'the timestamp chain is too long');
}

// 2.7 binding with B5 and B6.
async function binding(attrs, signer) {
  let vals = attrs.get(hexOf(O.scv2));
  let hash = 'SHA-256';
  const v2 = !!vals;
  if (!vals) {
    vals = attrs.get(hexOf(O.scv1));
    hash = 'SHA-1';
  }
  if (!vals) bad('binding');
  if (vals.length !== 1) bad();
  const certs = need(at(items(need(vals[0], 0x30)), 0), 0x30);
  let parts = items(need(at(items(certs), 0), 0x30));
  if (v2 && parts[0] && parts[0].t === 0x30) {
    hash = hashOf(algorithm(parts[0])) ?? bad('unsupported');
    parts = parts.slice(1);
  }
  if (!eq(content(need(at(parts, 0), 0x04)), await digest(hash, signer.raw))) bad('binding');
  if (parts.length > 2) bad();
  if (parts.length === 2) {
    const [gns, serial] = seqItems(parts[1], 2, true);
    const [dn] = seqItems(gns, 1, true);
    if (dn.t !== 0xa4) bad();
    const names = items(dn);
    if (names.length !== 1) bad();
    if (!eq(whole(names[0]), signer.issuer)) bad('binding');
    if (integer(serial) !== signer.serial) bad('binding');
  }
}

// The 2.6 checklist. roots: [{der, name}] in pinned order. budget: newBudget() shared by a file.
// Returns {time, time_key, tsa, hash, policy, serial, root_sha256, root}; throws ProofError(kind)
// or BudgetStop.
export async function verifyToken(tok, expected, roots, budget, nonce = null) {
  if (tok.length > MAX_TOKEN) bad();
  const resp = items(one(tok, 0x30));
  const status = integer(at(seqItems(at(resp, 0), 1), 0));
  if (status !== 0n && status !== 1n) bad('rejected');
  if (resp.length !== 2) bad();
  const ci = seqItems(resp[1], 2, true);
  if (!is(oid(ci[0]), 'signedData') || ci[1].t !== 0xa0) bad();
  const signed = items(inner(ci[1], 0x30));
  const eci = items(need(at(signed, 2), 0x30));
  if (!is(oid(at(eci, 0)), 'tstInfo') || at(eci, 1).t !== 0xa0) bad();
  const tst = content(inner(eci[1], 0x04));
  const fields = items(one(tst, 0x30));
  if (integer(at(fields, 0)) !== 1n) bad('unsupported');
  const policy = oidText(oid(at(fields, 1)));
  const mi = seqItems(at(fields, 2), 1);
  if (!is(algorithm(mi[0]), 'sha256')) bad('imprint');
  if (!eq(content(need(at(mi, 1), 0x04)), expected)) bad('imprint');
  const serial = integer(at(fields, 3));
  const gen = time(at(fields, 4), 'gen');
  const nonceEl = fields.slice(5).find((x) => x.t === 0x02);
  const stamped = nonceEl ? integer(nonceEl) : null;
  if (nonce !== null && stamped !== nonce) bad('nonce');

  let i = 3;
  let pool = [];
  if (signed[i] && signed[i].t === 0xa0) {
    const certs = items(signed[i]);
    if (certs.length > MAX_POOL) bad();
    pool = certs.map(parseCert);
    i++;
  }
  if (signed[i] && signed[i].t === 0xa1) i++;
  if (signed.length - i !== 1 || signed[i].t !== 0x31) bad();
  const infos = items(signed[i]);
  if (infos.length !== 1) bad('unsupported');
  const [version, sid, dAlg, sAttrs, sAlg, sigEl] = seqItems(infos[0], 6);
  const dOid = algorithm(need(dAlg, 0x30));
  const dh = hashOf(dOid) ?? bad('unsupported');

  // r2 resolution 11: SignedData version 1 or 3, digestAlgorithms lists the SignerInfo digest.
  const sdv = integer(signed[0]);
  if (sdv !== 1n && sdv !== 3n) bad('unsupported');
  // Every listed identifier is read before the search (rfc3161.py reads them into a set).
  const listed = items(need(signed[1], 0x31)).map((a) => oid(at(items(need(a, 0x30)), 0)));
  if (!listed.some((x) => eq(x, dOid))) bad();

  need(sAttrs, 0xa0);
  const attrs = new Map();
  for (const a of items(sAttrs)) {
    const [type, set] = seqItems(a, 2, true);
    const name = hexOf(oid(type));
    if (attrs.has(name)) bad();
    attrs.set(name, items(need(set, 0x31)));
  }
  const ct = attrs.get(hexOf(O.contentType));
  const md = attrs.get(hexOf(O.messageDigest));
  if (!ct || ct.length !== 1 || !is(oid(ct[0]), 'tstInfo') || !md || md.length !== 1) bad();
  if (!eq(content(need(md[0], 0x04)), await digest(dh, tst))) bad('digest');

  const v = integer(version);
  let signer;
  if (v === 3n && sid.t === 0x80) {
    const want = Uint8Array.from([0x04, ...lengthBytes(sid.e - sid.c), ...content(sid)]);
    signer = pool.find((c) => {
      const s = extOf(c, 'ski');
      return s && eq(s.value, want);
    });
  } else {
    const [iss, ser] = seqItems(sid, 2, true);
    const sn = integer(ser);
    signer = pool.find((c) => eq(c.issuer, whole(iss)) && c.serial === sn);
  }
  if (!signer) bad('untrusted');
  await binding(attrs, signer);

  const sOid = algorithm(need(sAlg, 0x30));
  const signature = content(need(sigEl, 0x04));
  const message = whole(sAttrs).slice();
  message[0] = 0x31;
  // r2 resolution 11: the signature hash is the SignerInfo digest.
  const named = SIG.find(([n]) => is(sOid, n));
  if (named && named[2] !== dh) bad('unsupported');
  if (!(await checkSignature(budget, signer.spki, sOid, message, signature, dh))) bad('signature');

  const parsedRoots = roots.map((r) => ({ ...r, cert: parseCertBytes(r.der) }));
  const root = await chain(budget, signer, pool, parsedRoots.map((r) => r.cert), gen);
  const tsa = signerName(signer);
  const used = parsedRoots.find((r) => r.cert === root);
  return {
    time: gen.text,
    time_key: gen.key,
    tsa,
    hash: 'sha256',
    policy,
    serial: serial.toString(16),
    root_sha256: hexOf(await digest('SHA-256', root.raw)),
    root_name: used.name ?? null,
  };
}

// 2.9: pinned roots decoded once and checked against their digests; null when damaged.
let pinned = null;
export function pinnedRoots(table = TSA_ROOTS) {
  const load = async () => {
    const out = [];
    for (const r of table) {
      const der = decodeCanonicalBase64(r.der);
      if (der === null || hexOf(await digest('SHA-256', der)) !== r.sha256) return null;
      out.push({ name: r.name, der });
    }
    return out;
  };
  if (table !== TSA_ROOTS) return load();
  if (pinned === null) pinned = load();
  return pinned;
}
export const P_9e97def5 = true; // see version.js
