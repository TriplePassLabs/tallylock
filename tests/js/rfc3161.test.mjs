// RFC 3161 in the page (spec 1B part 2): the real FreeTSA and DigiCert replies, the DER
// rules, mutations of the real tokens, and synthetic tokens from the test forge.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { element, one, integer, oid, oidText, oidBytes, time, ProofError } from '../../web/verify/der.js';
import { verifyToken, newBudget, BudgetStop, checkSignature, SIGNATURE_BUDGET, pinnedRoots } from '../../web/verify/rfc3161.js';
import { TSA_ROOTS } from '../../web/verify/tsa-roots.js';
import { render as renderRoots, OUT as ROOTS_OUT } from './gen/make_tsa_roots.mjs';
import { bare } from './gen/make_sw.mjs';
import { tlv, seq, set, ctx, oid as oidEl, octet, bits, int, alg, utf8, gtime, utime, tree, build, tok, cat, bool, NULL } from './helpers/der_build.mjs';
import { keyPair, makeCert, makeToken, pki, name, ext, caExts, tsaExts, OIDS, attr, sign, ecdsaDer } from './helpers/forge.mjs';

const REPO = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const fixture = (n) => new Uint8Array(readFileSync(join(REPO, 'tests', 'fixtures', 'tsa', `${n}.tsr`)));
const hex = (s) => Uint8Array.from(Buffer.from(s, 'hex'));
// SHA-256 of `TallyLock RFC 3161 fixture\n` (tests/fixtures/tsa/README.md).
const FIXTURE_DIGEST = hex('3a4230a4dee322d76b3fa58b94e9cd4baa912c77d19bb044e78c95993d965740');
const DIGEST = new Uint8Array(32).fill(7);
const ROOTS = await pinnedRoots();
const FREETSA = fixture('freetsa');
const DIGICERT = fixture('digicert');

async function kind(promise) {
  try {
    await promise;
  } catch (e) {
    if (e instanceof ProofError) return e.kind;
    if (e instanceof BudgetStop) return 'budget';
    throw e;
  }
  return 'ok';
}

const check = (bytes, roots = ROOTS, digest = FIXTURE_DIGEST, budget = newBudget()) => verifyToken(bytes, digest, roots, budget);
const expectKind = async (bytes, k, roots, digest) => assert.equal(await kind(check(bytes, roots, digest)), k);

const findAttr = (r, o) => tok.attrs(r).kids.find((a) => Buffer.from(build(a.kids[0])).equals(Buffer.from(oidEl(o))));

// Edit a parsed copy of a real token.
function edit(bytes, fn) {
  const r = tree(bytes);
  fn(r);
  return build(r);
}

// ---- real tokens and pinned roots ----

test('real FreeTSA token verifies (ECDSA P-384, SHA-512, ESS v1)', async () => {
  const b = newBudget();
  const r = await check(FREETSA, ROOTS, FIXTURE_DIGEST, b);
  assert.equal(r.time, '2026-11-07T21:32:18Z');
  assert.equal(r.tsa, 'www.freetsa.org');
  assert.equal(r.policy, '1.2.3.4.1');
  assert.equal(r.hash, 'sha256');
  assert.equal(r.root_sha256, 'a6379e7cecc05faa3cbf076013d745e327bbbaa38c0b9af22469d4701d18aabc');
  assert.equal(r.root_name, 'FreeTSA Root CA');
  assert.equal(b.count, 2);
});

test('real DigiCert token verifies (RSA 4096, one intermediate, ESS v1 and v2)', async () => {
  const b = newBudget();
  const r = await check(DIGICERT, ROOTS, FIXTURE_DIGEST, b);
  assert.equal(r.time, '2026-11-07T21:32:18Z');
  assert.equal(r.tsa, 'DigiCert SHA256 RSA4096 Timestamp Responder 2026 1');
  assert.equal(r.policy, '2.16.840.1.114412.7.1');
  assert.equal(r.serial, '4d474fae414fe6a10e9b7dac61bf87ac');
  assert.equal(r.root_sha256, '552f7bdcf1a7af9e6ce672017f4f12abf77240c78e761ac203d1d9d20ac89988');
  assert.equal(b.count, 3);
});

test('memo: the same token twice in one file costs its checks once', async () => {
  const b = newBudget();
  await check(DIGICERT, ROOTS, FIXTURE_DIGEST, b);
  await check(DIGICERT, ROOTS, FIXTURE_DIGEST, b);
  assert.equal(b.count, 3);
});

test('tsa-roots.js regenerates byte for byte and matches the spec table', async () => {
  assert.equal(bare(readFileSync(ROOTS_OUT, 'utf8')), renderRoots());
  assert.deepEqual(TSA_ROOTS.map((r) => [r.name, r.sha256]), [
    ['DigiCert Trusted Root G4', '552f7bdcf1a7af9e6ce672017f4f12abf77240c78e761ac203d1d9d20ac89988'],
    ['FreeTSA Root CA', 'a6379e7cecc05faa3cbf076013d745e327bbbaa38c0b9af22469d4701d18aabc'],
  ]);
  assert.deepEqual(ROOTS.map((r) => r.der.length), [1428, 2051]);
  const damaged = TSA_ROOTS.map((r, i) => (i ? { ...r, der: `${r.der.slice(0, 40)}A${r.der.slice(41)}` } : r));
  assert.equal(await pinnedRoots(damaged), null);
});

test('real tokens against the wrong roots, or none, are untrusted', async () => {
  await expectKind(FREETSA, 'untrusted', [ROOTS[0]]);
  await expectKind(DIGICERT, 'untrusted', [ROOTS[1]]);
  await expectKind(DIGICERT, 'untrusted', []);
});

test('real token with a different digest is imprint', async () => {
  await expectKind(FREETSA, 'imprint', ROOTS, DIGEST);
});

// ---- DER rules R1 to R10 ----

test('DER element rules', () => {
  const bad = (bytes) => assert.throws(() => element(Uint8Array.from(bytes), 0, bytes.length), ProofError);
  bad([0x1f, 0x01, 0x00]); // high-tag form
  bad([0x30, 0x80, 0x00, 0x00]); // indefinite
  bad([0x04, 0x81, 0x05, 1, 2, 3, 4, 5]); // long form for a short length
  bad([0x04, 0x82, 0x00, 0x80, ...new Array(128).fill(0)]); // leading zero length byte
  bad([0x04, 0x85, 0, 0, 0, 0, 1]); // 5 length bytes
  bad([0x04, 0x03, 1, 2]); // past the end
  bad([0x04]); // too short
  bad([]);
  assert.equal(element(Uint8Array.from([0x04, 0x81, 0x80, ...new Array(128).fill(0)]), 0, 131).e, 131);
  assert.throws(() => one(Uint8Array.from([0x04, 0x01, 0x00, 0x00]), 0x04), ProofError); // trailing byte
  assert.throws(() => one(Uint8Array.from([0x24, 0x01, 0x00]), 0x04), ProofError); // whole-byte tag compare
});

test('DER INTEGER, OID and time rules', () => {
  const I = (b) => integer(one(Uint8Array.from([0x02, b.length, ...b]), 0x02));
  assert.equal(I([0x00, 0x80]), 128n);
  assert.equal(I([0xff, 0x7f]), -129n);
  assert.equal(I([0x80]), -128n);
  for (const b of [[], [0x00, 0x7f], [0xff, 0x80]]) assert.throws(() => I(b), ProofError);
  const O = (b) => oid(one(Uint8Array.from([0x06, b.length, ...b]), 0x06));
  assert.equal(oidText(O([0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d])), '1.2.840.113549');
  assert.equal(oidText(oidBytes('2.999.3')), '2.999.3');
  assert.equal(oidText(O([0x88, 0x37])), '2.999');
  for (const b of [[], [0x2a, 0x86], [0x2a, 0x80, 0x01], [0x80, 0x01]]) assert.throws(() => O(b), ProofError);
  const T = (t, s, mode) => time(one(tlv(t, new TextEncoder().encode(s)), t), mode);
  assert.equal(T(0x18, '20261107213218Z', 'gen').text, '2026-11-07T21:32:18Z');
  assert.equal(T(0x18, '20261107213218.5Z', 'gen').text, '2026-11-07T21:32:18.5Z');
  assert.equal(T(0x18, '20240229000000Z', 'gen').text, '2024-02-29T00:00:00Z');
  assert.equal(T(0x17, '491231235959Z', 'cert').text, '2049-12-31T23:59:59Z');
  assert.equal(T(0x17, '500101000000Z', 'cert').text, '1950-01-01T00:00:00Z');
  assert.equal(T(0x18, '20500101000000Z', 'cert').text, '2050-01-01T00:00:00Z');
  for (const [t, s, mode] of [[0x17, '261107213218Z', 'gen'], [0x18, '20261107213218.50Z', 'gen'], [0x18, '20261107213260Z', 'gen'],
    [0x18, '20230229000000Z', 'gen'], [0x18, '00000101000000Z', 'gen'], [0x18, '20261107213218', 'gen'], [0x18, '2026110721321Z', 'gen'],
    [0x18, '20491231235959Z', 'cert'], [0x18, '20500101000000.5Z', 'cert'], [0x04, '20261107213218Z', 'gen'], [0x18, '20261307213218Z', 'gen']]) {
    assert.throws(() => T(t, s, mode), ProofError, s);
  }
  assert.ok(T(0x18, '20261107213218.5Z', 'gen').key > T(0x18, '20261107213218Z', 'gen').key);
});

// ---- mutations of the real tokens (8.2 negatives) ----

test('framing mutations of a real token are malformed', async () => {
  await expectKind(FREETSA.subarray(0, FREETSA.length - 1), 'malformed');
  await expectKind(cat(FREETSA, [0]), 'malformed');
  await expectKind(new Uint8Array(0), 'malformed');
  await expectKind(new Uint8Array(128 * 1024 + 1), 'malformed');
  await expectKind(edit(FREETSA, (r) => r.kids.push(r.kids[0])), 'malformed');
  await expectKind(edit(FREETSA, (r) => { r.kids[1].kids[0] = tree(oidEl('1.2.840.113549.1.7.1')); }), 'malformed');
  await expectKind(edit(FREETSA, (r) => { tok.eci(r).kids[0] = tree(oidEl('1.2.840.113549.1.7.1')); }), 'malformed');
});

test('status 2 is rejected', async () => {
  await expectKind(edit(FREETSA, (r) => { tok.status(r).kids[0] = tree(int(2)); }), 'rejected');
});

test('TSTInfo field mutations', async () => {
  const tstEdit = (fn) => edit(FREETSA, (r) => { const t = tok.tst(r); fn(t); tok.setTst(r, t); });
  await expectKind(tstEdit((t) => { t.kids[0] = tree(int(2)); }), 'unsupported');
  await expectKind(tstEdit((t) => { t.kids[2].kids[0] = tree(alg(OIDS.sha384)); }), 'imprint');
  await expectKind(tstEdit((t) => { t.kids[2].kids[0] = tree(seq(oidEl(OIDS.sha256), int(0))); }), 'unsupported');
  await expectKind(tstEdit((t) => { t.kids[3] = tree(tlv(0x02, [0x00, 0x01])); }), 'malformed');
  await expectKind(tstEdit((t) => { t.kids[3] = tree(tlv(0x02, [0xff, 0xff])); }), 'malformed');
  await expectKind(tstEdit((t) => { t.kids[3] = tree(tlv(0x02, [])); }), 'malformed');
  await expectKind(tstEdit((t) => { t.kids[4] = tree(gtime('20261107213260Z')); }), 'malformed');
  await expectKind(tstEdit((t) => { t.kids[4] = tree(utime('261107213218Z')); }), 'malformed');
  await expectKind(tstEdit((t) => { t.kids[4] = tree(gtime('20261107213218.50Z')); }), 'malformed');
  await expectKind(tstEdit((t) => { t.kids[1] = tree(tlv(0x06, [0x2a, 0x86])); }), 'malformed');
  // A changed TSTInfo byte that keeps it well formed: the messageDigest no longer matches.
  await expectKind(tstEdit((t) => { t.kids[1] = tree(oidEl('1.2.3.4.2')); }), 'digest');
});

test('SignerInfo and attribute mutations', async () => {
  await expectKind(edit(FREETSA, (r) => { const s = tok.signed(r); s.kids[s.kids.length - 1].kids.push(tok.signerInfo(r)); }), 'unsupported');
  await expectKind(edit(FREETSA, (r) => { tok.signerInfo(r).kids.splice(3, 1); }), 'malformed');
  await expectKind(edit(FREETSA, (r) => { tok.attrs(r).kids.push(tok.attrs(r).kids[0]); }), 'malformed');
  await expectKind(edit(FREETSA, (r) => {
    const ct = findAttr(r, OIDS.contentType);
    ct.kids[1].kids.push(ct.kids[1].kids[0]);
  }), 'malformed');
  await expectKind(edit(FREETSA, (r) => { const s = tok.signerInfo(r).kids[5]; s.v[s.v.length - 1] ^= 1; }), 'signature');
  await expectKind(edit(DIGICERT, (r) => { const s = tok.signerInfo(r).kids[5]; s.v[s.v.length - 1] ^= 1; }), 'signature');
  await expectKind(edit(FREETSA, (r) => { tok.signerInfo(r).kids[4] = tree(alg(OIDS.pss)); }), 'unsupported');
  await expectKind(edit(FREETSA, (r) => { tok.signerInfo(r).kids[4] = tree(seq(oidEl('1.2.3.4'))); }), 'unsupported');
});

test('signer and binding mutations of the real tokens', async () => {
  await expectKind(edit(FREETSA, (r) => { const s = tok.signed(r); s.kids.splice(s.kids.indexOf(tok.certs(r)), 1); }), 'untrusted');
  const essAttr = findAttr;
  // ESS v1 hash of another certificate.
  await expectKind(edit(FREETSA, (r) => { const h = essAttr(r, OIDS.scv1).kids[1].kids[0].kids[0].kids[0].kids[0]; h.v[0] ^= 1; }), 'binding');
  // Both signing-certificate attributes removed: binding.
  const noEss = edit(DIGICERT, (r) => {
    const a = tok.attrs(r);
    a.kids = a.kids.filter((x) => x !== essAttr(r, OIDS.scv1) && x !== essAttr(r, OIDS.scv2));
  });
  await expectKind(noEss, 'binding');
  // Only v2 removed: v1 still binds, so the signature (over the changed attributes) is what fails.
  await expectKind(edit(DIGICERT, (r) => { const a = tok.attrs(r); a.kids = a.kids.filter((x) => x !== essAttr(r, OIDS.scv2)); }), 'signature');
  await expectKind(edit(DIGICERT, (r) => { const a = essAttr(r, OIDS.scv2); a.kids[1].kids.push(a.kids[1].kids[0]); }), 'malformed');
});

test('a pool of 33 certificates is malformed', async () => {
  await expectKind(edit(FREETSA, (r) => { const c = tok.certs(r); while (c.kids.length < 33) c.kids.push(c.kids[0]); }), 'malformed');
});

// ---- synthetic tokens ----

const P256 = await pki();
const tokenFor = (p, o = {}) => makeToken({ digest: DIGEST, signer: p.signer, signerKey: p.signerKey, pool: [p.signer, ...p.chain], ...o });
const syn = async (p, o = {}, roots = p.roots) => check(await tokenFor(p, o), roots, DIGEST);
const synKind = async (p, o, k, roots = p.roots) => assert.equal(await kind(syn(p, o, roots)), k);

test('synthetic P-256 token verifies', async () => {
  const r = await syn(P256);
  assert.equal(r.tsa, 'Test TSA');
  assert.equal(r.time, '2026-11-07T21:32:18Z');
  assert.equal(r.root_name, 'Test root');
});

test('synthetic RSA 2048 token with one intermediate verifies', async () => {
  const p = await pki({ kind: 'rsa2048', intermediates: 1 });
  assert.equal((await syn(p)).tsa, 'Test TSA');
});

test('synthetic fraction genTime, SKI signer and issuerSerial', async () => {
  assert.equal((await syn(P256, { genTime: '20261107213218.5Z' })).time, '2026-11-07T21:32:18.5Z');
  const k = await keyPair();
  const signer = await makeCert({ serial: 9, issuer: P256.issuerName, subject: name('SKI TSA'), key: k, signer: P256.rootKey,
    exts: [...tsaExts(), ext(OIDS.ski, null, octet([1, 2, 3, 4]))] });
  const p = { ...P256, signer, signerKey: k };
  assert.equal((await syn(p, { sid: 'ski', ski: [1, 2, 3, 4] })).tsa, 'SKI TSA');
  await synKind(p, { sid: 'ski', ski: [1, 2, 3, 5] }, 'untrusted');
  const issuerSerial = (issuer, serial) => seq(seq(ctx(4, issuer)), int(serial));
  assert.equal((await syn(P256, { essExtra: [issuerSerial(P256.issuerName, 7)] })).tsa, 'Test TSA');
  await synKind(P256, { essExtra: [issuerSerial(P256.issuerName, 8)] }, 'binding');
  await synKind(P256, { essExtra: [issuerSerial(name('Other'), 7)] }, 'binding');
  await synKind(P256, { essExtra: [seq(seq(ctx(4, P256.issuerName), ctx(4, P256.issuerName)), int(7))] }, 'malformed');
  await synKind(P256, { essExtra: [seq(seq(ctx(1, P256.issuerName)), int(7))] }, 'malformed');
  await synKind(P256, { essExtra: [seq(seq(ctx(4, P256.issuerName)), int(7), bits([1]))] }, 'malformed');
  await synKind(P256, { essExtra: [issuerSerial(P256.issuerName, 7), seq()] }, 'malformed');
});

test('ESS variants: v1 only, unknown v2 hash, none', async () => {
  assert.equal((await syn(P256, { ess: 'v1' })).tsa, 'Test TSA');
  await synKind(P256, { ess: 'none' }, 'binding');
  const h = await crypto.subtle.digest('SHA-256', P256.signer);
  await synKind(P256, { ess: 'none', attrs: (a) => [...a, attr(OIDS.scv2, seq(seq(seq(alg('1.2.3.4'), octet(new Uint8Array(h))))))] }, 'unsupported');
  await synKind(P256, { ess: 'none', attrs: (a) => [...a, attr(OIDS.scv2, seq(seq(seq(alg(OIDS.sha256), octet(new Uint8Array(h))))))] }, 'ok');
});

test('chain lengths: seven intermediates pass, eight are too long', async () => {
  assert.equal((await syn(await pki({ intermediates: 7 }))).tsa, 'Test TSA');
  await synKind(await pki({ intermediates: 8 }), {}, 'untrusted');
});

test('pool of exactly 32 certificates passes', async () => {
  const extra = Array(31).fill(P256.root);
  assert.equal((await syn(P256, { pool: [P256.signer, ...extra] })).tsa, 'Test TSA');
});

test('chain rules: EKU, critical extensions, validity, CA flag', async () => {
  await synKind(await pki({ signerOpts: { exts: tsaExts(false) } }), {}, 'untrusted');
  await synKind(await pki({ signerOpts: { exts: [] } }), {}, 'untrusted');
  await synKind(await pki({ signerOpts: { exts: [...tsaExts(), ext('1.2.3.4.5', true, seq())] } }), {}, 'untrusted');
  assert.equal(await kind(syn(await pki({ signerOpts: { exts: [...tsaExts(), ext('1.2.3.4.5', null, seq())] } }))), 'ok');
  await synKind(await pki({ signerOpts: { na: '261107213217Z' } }), {}, 'expired');
  assert.equal(await kind(syn(await pki({ signerOpts: { na: '261107213218Z' } }))), 'ok');
  await synKind(await pki({ rootOpts: { nb: '261107213219Z' } }), {}, 'expired');
  // An intermediate without basicConstraints cA.
  const root = await keyPair();
  const mid = await keyPair();
  const tsa = await keyPair();
  const rn = name('R'), mn = name('M');
  const rootCert = await makeCert({ issuer: rn, subject: rn, key: root, signer: root, exts: caExts() });
  for (const [exts, want] of [[[ext(OIDS.ku, true, bits([0x06]))], 'untrusted'], [[ext(OIDS.bc, true, seq()), ext(OIDS.ku, true, bits([0x06]))], 'untrusted'],
    [[ext(OIDS.bc, true, seq(bool(true))), ext(OIDS.ku, true, bits([0x80]))], 'untrusted'], [caExts(), 'ok']]) {
    const midCert = await makeCert({ serial: 2, issuer: rn, subject: mn, key: mid, signer: root, exts });
    const signer = await makeCert({ serial: 3, issuer: mn, subject: name('T'), key: tsa, signer: mid, exts: tsaExts() });
    const t = await makeToken({ digest: DIGEST, signer, signerKey: tsa, pool: [signer, midCert] });
    assert.equal(await kind(check(t, [{ name: 'R', der: rootCert }], DIGEST)), want);
  }
});

test('certificate parsing: version, critical flag, inner algorithm', async () => {
  const k = await keyPair();
  const make = (o) => makeCert({ serial: 5, issuer: P256.issuerName, subject: name('X'), key: k, signer: P256.rootKey, exts: tsaExts(), ...o });
  const tryCert = async (o) => kind(check(await makeToken({ digest: DIGEST, signer: await make(o), signerKey: k }), P256.roots, DIGEST));
  assert.equal(await tryCert({}), 'ok');
  assert.equal(await tryCert({ version: false }), 'malformed');
  assert.equal(await tryCert({ version: 1 }), 'malformed');
  assert.equal(await tryCert({ innerAlgDer: alg(OIDS.ec384, false) }), 'malformed');
  assert.equal(await tryCert({ exts: [seq(oidEl(OIDS.eku), tlv(0x01, [0x01]), octet(seq(oidEl(OIDS.timeStamping))))] }), 'malformed');
  assert.equal(await tryCert({ exts: [seq(oidEl(OIDS.eku), bool(true), octet(seq(oidEl(OIDS.timeStamping))), NULL)] }), 'malformed');
  assert.equal(await tryCert({ exts: [...tsaExts(), ...tsaExts()] }), 'malformed');
  assert.equal(await tryCert({ nbDer: gtime('20250101000000Z') }), 'malformed');
  // A bad extension value fails only when the chain reads it (step 30).
  assert.equal(await tryCert({ exts: [ext(OIDS.eku, true, int(1))] }), 'malformed');
});

test('SignedData version and digestAlgorithms (r2 resolution 11)', async () => {
  await synKind(P256, { sdVersion: 2 }, 'unsupported');
  assert.equal(await kind(syn(P256, { sdVersion: 1 })), 'ok');
  await synKind(P256, { digestAlgs: set(alg(OIDS.sha384)) }, 'malformed');
  await synKind(P256, { dh: 'SHA-384' }, 'unsupported');
});

test('signer name rules (r2 resolution 7)', async () => {
  const k = await keyPair();
  const withSubject = async (subject) => {
    const signer = await makeCert({ serial: 5, issuer: P256.issuerName, subject, key: k, signer: P256.rootKey, exts: tsaExts() });
    return (await check(await makeToken({ digest: DIGEST, signer, signerKey: k }), P256.roots, DIGEST)).tsa;
  };
  const rdn = (t, v) => set(seq(oidEl(OIDS.cn), tlv(t, v)));
  assert.equal(await withSubject(seq(set(seq(oidEl(OIDS.o), utf8('Org'))))), 'an unnamed signer');
  assert.equal(await withSubject(seq(rdn(0x0c, new TextEncoder().encode('First')), rdn(0x0c, new TextEncoder().encode('Second')))), 'First');
  assert.equal(await withSubject(seq(rdn(0x1e, [0, 0x41, 0x04, 0x10]))), 'AА');
  assert.equal(await withSubject(seq(rdn(0x14, [0x41, 0x5c, 0x1f, 0xff]))), 'A\\x5c\\x1f\\xff');
  assert.equal(await withSubject(seq(rdn(0x13, [0x41, 0xc3, 0xa9]))), 'A\ufffd\ufffd');
  assert.equal(await withSubject(seq(rdn(0x0c, [0x41, 0xff]))), 'A�');
  assert.equal(await withSubject(seq(rdn(0x0c, []))), 'an unnamed signer');
});

test('signature algorithms and keys (2.5)', async () => {
  // P-384 signer with SHA-512, as FreeTSA uses.
  const p384 = await pki({ kind: 'p384' });
  assert.equal(await kind(syn(p384, { sigAlg: 'ec512', dh: 'SHA-512' })), 'ok');
  // RSA 1024 signer, P-521 signer: unsupported.
  await synKind(await pki({ signerKind: 'rsa1024' }), {}, 'unsupported');
  await synKind(await pki({ signerKind: 'p521' }), {}, 'unsupported');
  // ECDSA signatures with r = 0, r = n and a non-minimal INTEGER.
  const n = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551n;
  const reS = (fn) => (der) => { const t = tree(der); fn(t); return build(t); };
  await synKind(P256, { sigEdit: reS((t) => { t.kids[0] = tree(int(0)); }) }, 'signature');
  await synKind(P256, { sigEdit: reS((t) => { t.kids[0] = tree(int(n)); }) }, 'signature');
  await synKind(P256, { sigEdit: reS((t) => { t.kids[0].v = cat([0], t.kids[0].v[0] & 0x80 ? [0] : [], t.kids[0].v); }) }, 'signature');
  // Compressed point and a whole certificate in the signer's SPKI slot.
  const k = await keyPair();
  const spkiTree = tree(k.spki);
  const point = spkiTree.kids[1].v.subarray(1);
  const compressed = seq(build(spkiTree.kids[0]), bits(cat([2 + (point[64] & 1)], point.subarray(1, 33))));
  for (const spki of [compressed, P256.root]) {
    const signer = await makeCert({ serial: 6, issuer: P256.issuerName, subject: name('K'), key: k, spki, signer: P256.rootKey, exts: tsaExts() });
    assert.equal(await kind(check(await makeToken({ digest: DIGEST, signer, signerKey: k }), P256.roots, DIGEST)), 'signature');
  }
});

test('RSA key ranges and the DigestInfo NULL rule', async () => {
  const b = newBudget();
  const rsaSpki = (n, e) => seq(alg(OIDS.rsa), bits(seq(int(n), int(e))));
  const msg = new Uint8Array([1, 2, 3]);
  const sigAlg = oidBytes(OIDS.rsa256);
  const call = (spki) => kind(checkSignature(b, spki, sigAlg, msg, new Uint8Array(256), null));
  const n2048 = (1n << 2047n) + 1n;
  assert.equal(await call(rsaSpki(n2048, 65536)), 'unsupported');
  assert.equal(await call(rsaSpki(n2048, 1n << 17n)), 'unsupported');
  assert.equal(await call(rsaSpki(n2048, (1n << 17n) + 1n)), 'unsupported');
  assert.equal(await call(rsaSpki((1n << 4096n) + 1n, 65537)), 'unsupported');
  assert.equal(await call(rsaSpki((1n << 8191n) + 1n, 65537)), 'unsupported');
  assert.equal(await call(rsaSpki((1n << 2046n) + 1n, 65537)), 'unsupported');
  // Plain rsaEncryption without a digest (a certificate signed that way) is unsupported.
  assert.equal(await kind(checkSignature(b, rsaSpki(n2048, 65537), oidBytes(OIDS.rsa), msg, new Uint8Array(256), null)), 'unsupported');
  // DigestInfo without NULL parameters: raw RSA with the private exponent.
  const key = await keyPair('rsa2048');
  const jwk = await crypto.subtle.exportKey('jwk', key.privateKey);
  const big = (s) => BigInt(`0x${Buffer.from(s, 'base64url').toString('hex')}`);
  const [N, D] = [big(jwk.n), big(jwk.d)];
  const H = new Uint8Array(await crypto.subtle.digest('SHA-256', msg));
  const rawSign = (T) => {
    const em = cat([0, 1], new Array(256 - T.length - 3).fill(0xff), [0], T);
    let m = BigInt(`0x${Buffer.from(em).toString('hex')}`), r = 1n, d = D;
    for (; d > 0n; d >>= 1n, m = (m * m) % N) if (d & 1n) r = (r * m) % N;
    return Uint8Array.from(Buffer.from(r.toString(16).padStart(512, '0'), 'hex'));
  };
  const withNull = cat(seq(alg(OIDS.sha256), octet(H)));
  const without = cat(seq(alg(OIDS.sha256, false), octet(H)));
  assert.equal(await checkSignature(b, key.spki, sigAlg, msg, rawSign(withNull), null), true);
  assert.equal(await checkSignature(b, key.spki, sigAlg, msg, rawSign(without), null), false);
  assert.equal(await checkSignature(b, key.spki, sigAlg, msg, rawSign(withNull).subarray(1), null), false);
});

test('certificate signed with plain rsaEncryption is unsupported in the chain', async () => {
  const root = await keyPair('rsa2048');
  const rn = name('RSA root');
  const rootCert = await makeCert({ issuer: rn, subject: rn, key: root, signer: root, exts: caExts() });
  const tsa = await keyPair();
  const signer = await makeCert({ serial: 3, issuer: rn, subject: name('T'), key: tsa, signer: root, algDer: alg(OIDS.rsa), exts: tsaExts() });
  const t = await makeToken({ digest: DIGEST, signer, signerKey: tsa });
  assert.equal(await kind(check(t, [{ name: 'R', der: rootCert }], DIGEST)), 'unsupported');
});

test('signature budget: 125 tokens of 32 checks fit, the 126th stops (2.8a)', async () => {
  // Each token: a fresh signer certificate (so no memo hits) plus 31 CA certificates with fresh
  // keys and the signer's issuer name, none of which signed it: step 28 and 31 failed signed_by.
  const caName = name('Budget CA');
  const caKey = await keyPair();
  const cas = [];
  for (let i = 0; i < 31; i++) {
    const k = await keyPair();
    cas.push(await makeCert({ serial: 1000 + i, issuer: caName, subject: caName, key: k, signer: k, exts: caExts() }));
  }
  const tsaKey = await keyPair();
  const budget = newBudget();
  const kinds = [];
  for (let i = 0; i < 126; i++) {
    const signer = await makeCert({ serial: 5000 + i, issuer: caName, subject: name('Budget TSA'), key: tsaKey, signer: caKey, exts: tsaExts() });
    const t = await makeToken({ digest: DIGEST, signer, signerKey: tsaKey, pool: [signer, ...cas] });
    kinds.push(await kind(check(t, P256.roots, DIGEST, budget)));
    if (i === 124) assert.equal(budget.count, SIGNATURE_BUDGET);
  }
  assert.deepEqual([...new Set(kinds.slice(0, 125))], ['untrusted']);
  assert.equal(kinds[125], 'budget');
  assert.equal(budget.count, SIGNATURE_BUDGET);
});
