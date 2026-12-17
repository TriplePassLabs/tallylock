// A test forge for RFC 3161 tokens: keys from WebCrypto, certificates and TimeStampResp
// built with der_build. Everything here is synthetic and signed by test keys.

import { cat, tlv, seq, set, ctx, oid, octet, bits, bool, utf8, gtime, utime, int, alg, tree, build } from './der_build.mjs';

const subtle = globalThis.crypto.subtle;
export const OIDS = {
  sha256: '2.16.840.1.101.3.4.2.1', sha384: '2.16.840.1.101.3.4.2.2', sha512: '2.16.840.1.101.3.4.2.3',
  rsa: '1.2.840.113549.1.1.1', rsa256: '1.2.840.113549.1.1.11', pss: '1.2.840.113549.1.1.10',
  ec256: '1.2.840.10045.4.3.2', ec384: '1.2.840.10045.4.3.3', ec512: '1.2.840.10045.4.3.4',
  signedData: '1.2.840.113549.1.7.2', tstInfo: '1.2.840.113549.1.9.16.1.4', contentType: '1.2.840.113549.1.9.3',
  messageDigest: '1.2.840.113549.1.9.4', scv1: '1.2.840.113549.1.9.16.2.12', scv2: '1.2.840.113549.1.9.16.2.47',
  timeStamping: '1.3.6.1.5.5.7.3.8', bc: '2.5.29.19', ku: '2.5.29.15', eku: '2.5.29.37', ski: '2.5.29.14',
  cn: '2.5.4.3', o: '2.5.4.10',
};

const HASH = { ec256: 'SHA-256', ec384: 'SHA-384', ec512: 'SHA-512', rsa256: 'SHA-256' };

export async function keyPair(kind = 'p256') {
  if (kind.startsWith('rsa')) {
    const k = await subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: Number(kind.slice(3)), publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
    return { ...k, kind, alg: 'rsa256', spki: new Uint8Array(await subtle.exportKey('spki', k.publicKey)) };
  }
  const namedCurve = { p256: 'P-256', p384: 'P-384', p521: 'P-521' }[kind];
  const k = await subtle.generateKey({ name: 'ECDSA', namedCurve }, true, ['sign', 'verify']);
  return { ...k, kind, alg: 'ec256', spki: new Uint8Array(await subtle.exportKey('spki', k.publicKey)) };
}

// Raw r || s to DER.
export function ecdsaDer(raw) {
  const h = raw.length / 2;
  return seq(int(BigInt(`0x${Buffer.from(raw.slice(0, h)).toString('hex')}`)), int(BigInt(`0x${Buffer.from(raw.slice(h)).toString('hex')}`)));
}

export async function sign(key, algName, msg) {
  const hash = HASH[algName];
  if (algName.startsWith('rsa')) return new Uint8Array(await subtle.sign('RSASSA-PKCS1-v1_5', key.privateKey, msg));
  return ecdsaDer(new Uint8Array(await subtle.sign({ name: 'ECDSA', hash }, key.privateKey, msg)));
}

export const name = (cn, extra = []) => seq(...extra, set(seq(oid(OIDS.cn), utf8(cn))));
export const ext = (o, critical, value) => (critical === null ? seq(oid(o), octet(value)) : seq(oid(o), bool(critical), octet(value)));
export const caExts = () => [ext(OIDS.bc, true, seq(bool(true))), ext(OIDS.ku, true, bits([0x06]))];
// A non-critical extension leaves the BOOLEAN out, as DER requires (r2 resolution 2).
export const tsaExts = (critical = true) => [ext(OIDS.eku, critical ? true : null, seq(oid(OIDS.timeStamping)))];

// opts: {serial, issuer, subject, spki, signer (key pair), algDer, innerAlgDer, nb, na, exts, version, sigEdit}
export async function makeCert(o) {
  const signer = o.signer;
  const algDer = o.algDer ?? alg(OIDS[signer.alg], signer.alg.startsWith('rsa'));
  const validity = seq(o.nbDer ?? utime(o.nb ?? '250101000000Z'), o.naDer ?? utime(o.na ?? '350101000000Z'));
  const exts = o.exts ?? [];
  const tbs = seq(
    ...(o.version === false ? [] : [ctx(0, int(o.version ?? 2))]),
    int(o.serial ?? 1), o.innerAlgDer ?? algDer, o.issuer, validity, o.subject, o.spki ?? o.key.spki,
    ...(exts.length ? [ctx(3, seq(...exts))] : []),
  );
  let sig = await sign(signer, signer.alg, tbs);
  if (o.sigEdit) sig = o.sigEdit(sig);
  return seq(tbs, algDer, bits(sig));
}

// A root CA, an optional chain of intermediates and a TSA signer.
export async function pki({ kind = 'p256', intermediates = 0, signerKind = kind, rootOpts = {}, signerOpts = {} } = {}) {
  const rootKey = await keyPair(kind);
  const rootName = name('Test Root');
  const root = await makeCert({ serial: 100, issuer: rootName, subject: rootName, key: rootKey, signer: rootKey, exts: caExts(), ...rootOpts });
  let issuerKey = rootKey;
  let issuerName = rootName;
  const chain = [];
  for (let i = 0; i < intermediates; i++) {
    const k = await keyPair(kind);
    const n = name(`Test Intermediate ${i + 1}`);
    chain.unshift(await makeCert({ serial: 200 + i, issuer: issuerName, subject: n, key: k, signer: issuerKey, exts: caExts() }));
    issuerKey = k;
    issuerName = n;
  }
  const signerKey = await keyPair(signerKind);
  const signerName = name('Test TSA');
  const signer = await makeCert({ serial: 7, issuer: issuerName, subject: signerName, key: signerKey, signer: issuerKey, exts: tsaExts(), ...signerOpts });
  return { root, rootKey, chain, signer, signerKey, signerName, issuerName, issuerKey, roots: [{ name: 'Test root', der: root }] };
}

const sha = async (h, b) => new Uint8Array(await subtle.digest(h, b));
export const attr = (o, ...values) => seq(oid(o), set(...values));

// opts: {digest, signer, signerKey, pool, genTime, policy, serial, status, sid ('issuerSerial'|'ski'), ski,
//   ess ('v2'|'v1'|'none'|'both'), essExtra, attrs(list), dh ('SHA-256'...), sigAlg, sigEdit, sd edits}
export async function makeToken(o) {
  const dhName = o.dh ?? 'SHA-256';
  const dhOid = { 'SHA-256': OIDS.sha256, 'SHA-384': OIDS.sha384, 'SHA-512': OIDS.sha512 }[dhName];
  const tst = o.tstDer ?? seq(int(1), oid(o.policy ?? '1.2.3.4'), seq(alg(OIDS.sha256), octet(o.digest)), int(o.serial ?? 1),
    gtime(o.genTime ?? '20261107213218Z'), ...(o.tstExtra ?? []));
  const signerHash = await sha('SHA-256', o.signer);
  const v2 = attr(OIDS.scv2, seq(seq(seq(octet(signerHash), ...(o.essExtra ?? [])))));
  const v1 = attr(OIDS.scv1, seq(seq(seq(octet(await sha('SHA-1', o.signer))))));
  const ess = { v2: [v2], v1: [v1], none: [], both: [v1, v2] }[o.ess ?? 'v2'];
  let attrs = [attr(OIDS.contentType, oid(OIDS.tstInfo)), attr(OIDS.messageDigest, octet(await sha(dhName, tst))), ...ess];
  if (o.attrs) attrs = o.attrs(attrs);
  const sigAlgName = o.sigAlg ?? o.signerKey.alg;
  let sig = await sign(o.signerKey, sigAlgName, set(...attrs));
  if (o.sigEdit) sig = o.sigEdit(sig);
  const t = tree(o.signer);
  const issuer = build(t.kids[0].kids[3]);
  const serial = build(t.kids[0].kids[1]);
  const sid = o.sid === 'ski' ? tlv(0x80, o.ski) : seq(issuer, serial);
  const sigAlgDer = o.sigAlgDer ?? alg(OIDS[sigAlgName], sigAlgName.startsWith('rsa'));
  const si = seq(int(o.sid === 'ski' ? 3 : 1), sid, alg(dhOid), ctx(0, ...attrs), sigAlgDer, octet(sig));
  const pool = o.pool ?? [o.signer];
  const sd = seq(int(o.sdVersion ?? 3), o.digestAlgs ?? set(alg(dhOid)), seq(oid(OIDS.tstInfo), ctx(0, octet(tst))),
    ...(pool === null ? [] : [ctx(0, ...pool)]), set(si));
  return seq(seq(int(o.status ?? 0)), seq(oid(OIDS.signedData), ctx(0, sd)));
}

export { cat };
