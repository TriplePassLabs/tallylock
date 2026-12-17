// OpenTimestamps in the page (spec 1B part 3): the pure-JS hashes, the grammar and limits,
// the two passes, the budget totals and evaluation against a view.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { sha256, sha1, ripemd160, keccak256, keccak } from '../../web/verify/ots-hash.js';
import { framePass, evaluate, inspect, verifyEvidence, newOtsBudget, OTS_BUDGET } from '../../web/verify/ots.js';
import { ProofError } from '../../web/verify/der.js';
import { cat } from './helpers/der_build.mjs';
import { MAGIC, TAG, varuint, varbytes, bitcoin, pending, op, proof } from './helpers/ots_build.mjs';

const enc = (s) => new TextEncoder().encode(s);
const hx = (b) => Buffer.from(b).toString('hex');
const D = new Uint8Array(32).map((_, i) => i + 1);

function kindOf(fn) {
  try {
    fn();
  } catch (e) {
    if (e instanceof ProofError) return e.kind;
    throw e;
  }
  return 'ok';
}
const frameKind = (bytes, d = D) => kindOf(() => framePass(bytes, d));
const run = (bytes, view = null, d = D) => verifyEvidence(evaluate(framePass(bytes, d)), view);

// ---- hashes ----

test('ots-hash: standard test vectors', () => {
  const long = enc('abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq');
  assert.equal(hx(sha256(enc('abc'))), 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
  assert.equal(hx(sha256(new Uint8Array(0))), 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855');
  assert.equal(hx(sha1(enc('abc'))), 'a9993e364706816aba3e25717850c26c9cd0d89d');
  assert.equal(hx(sha1(new Uint8Array(0))), 'da39a3ee5e6b4b0d3255bfef95601890afd80709');
  assert.equal(hx(ripemd160(new Uint8Array(0))), '9c1185a5c5e9fc54612808977ee8f548b2258d31');
  assert.equal(hx(ripemd160(enc('abc'))), '8eb208f7e05d987a9b044a8e98c6b087f15a0bfc');
  assert.equal(hx(ripemd160(enc('message digest'))), '5d0689ef49d2fae572b881b123a85ffa21595f36');
  assert.equal(hx(ripemd160(long)), '12a053384a9c0c88e405a06c27dcf49ada62eb2b');
  assert.equal(hx(ripemd160(new Uint8Array(1000000).fill(0x61))), '52783243c1697bdbe16d37f97f68f08325dc1528');
  assert.equal(hx(keccak256(new Uint8Array(0))), 'c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470');
  assert.equal(hx(keccak256(enc('abc'))), '4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45');
  assert.equal(hx(keccak256(enc('The quick brown fox jumps over the lazy dog'))), '4d741b6f1eb29cb2a9b9911c82f56fa8d73b04959d3d9d222895df6c0b28aa15');
});

test('ots-hash: SHA-256 and SHA-1 agree with WebCrypto, the Keccak core with SHA3-256, at every length to 300', async () => {
  for (let n = 0; n <= 300; n++) {
    const m = new Uint8Array(n).map((_, i) => (i * 31 + n) & 0xff);
    assert.equal(hx(sha256(m)), hx(await crypto.subtle.digest('SHA-256', m)), `sha256 ${n}`);
    assert.equal(hx(sha1(m)), hx(await crypto.subtle.digest('SHA-1', m)), `sha1 ${n}`);
    assert.equal(hx(keccak(m, 0x06)), createHash('sha3-256').update(m).digest('hex'), `keccak core ${n}`);
  }
});

// ---- grammar and framing ----

test('pending only and Bitcoin attestations, offline', () => {
  assert.equal(run(proof(D, [pending('https://a.pool.opentimestamps.org')])).state, 'pending');
  const ev = evaluate(framePass(proof(D, [bitcoin(358391), pending('https://x'), bitcoin(10)]), D));
  assert.deepEqual(ev.heights, [10, 358391]);
  assert.equal(verifyEvidence(ev, null).state, 'insufficient_chain');
  assert.deepEqual(inspect(proof(D, [bitcoin(5), pending('u'), ['att', TAG.litecoin, varuint(3)], ['att', TAG.unknown, enc('x')]]), D), {
    format: 'prove.ots-inspection.v1',
    sha256: hx(D), // the expected digest, as anchors.inspect reports it
    bytes: proof(D, [bitcoin(5), pending('u'), ['att', TAG.litecoin, varuint(3)], ['att', TAG.unknown, enc('x')]]).length,
    bitcoin_heights: [5], pending_count: 1, unsupported_attestations: 2,
  });
  // Equal attestations on one node count once.
  assert.equal(evaluate(framePass(proof(D, [pending('u'), pending('u')]), D)).pending, 1);
});

test('the standard operations evaluate as upstream defines them', () => {
  const A = enc('tail'), P = enc('head');
  const msgOf = (entries) => evaluate(framePass(proof(D, entries), D)).pairs[0].msg;
  assert.equal(hx(msgOf([op(0xf0, A, [op(0x08, null, [bitcoin(1)])])])), createHash('sha256').update(cat(D, A)).digest('hex'));
  assert.equal(hx(msgOf([op(0xf1, P, [bitcoin(1)])])), hx(cat(P, D)));
  assert.equal(hx(msgOf([op(0xf2, null, [bitcoin(1)])])), hx(D.slice().reverse()));
  assert.equal(hx(msgOf([op(0xf3, null, [bitcoin(1)])])), hx(enc(hx(D))));
  assert.equal(hx(msgOf([op(0x02, null, [op(0x03, null, [op(0x08, null, [bitcoin(1)])])])])), hx(sha256(ripemd160(sha1(D)))));
  assert.equal(hx(msgOf([op(0x67, null, [bitcoin(1)])])), hx(keccak256(D)));
});

test('header rules (V5): magic, major, file hash, digest', () => {
  assert.equal(frameKind(new Uint8Array(0)), 'malformed');
  assert.equal(frameKind(cat([1], proof(D, [bitcoin(1)]).subarray(1))), 'malformed');
  assert.equal(frameKind(proof(D, [bitcoin(1)], { major: 2 })), 'unsupported');
  assert.equal(frameKind(proof(D, [bitcoin(1)], { fileHash: 0x02 })), 'unsupported');
  assert.equal(frameKind(proof(D, [bitcoin(1)], { fileHash: 0x03 })), 'unsupported');
  assert.equal(frameKind(proof(D, [bitcoin(1)], { fileHash: 0x67 })), 'malformed');
  assert.equal(frameKind(proof(D, [bitcoin(1)]), new Uint8Array(32)), 'digest_mismatch');
});

test('framing cases are malformed', () => {
  const good = proof(D, [pending('https://a')]);
  for (let n = 0; n < good.length; n++) assert.equal(frameKind(good.subarray(0, n)), 'malformed', `prefix ${n}`);
  assert.equal(frameKind(cat(good, [0])), 'malformed');
  const raw = (body) => cat(MAGIC, [1, 8], D, body);
  assert.equal(frameKind(raw([0xfe])), 'malformed'); // unknown op
  assert.equal(frameKind(raw([0xff, 0xff, 0x08, 0x00])), 'malformed'); // ff right after ff
  assert.equal(frameKind(raw([0xf0, 0x00, 0x00, ...Buffer.from(TAG.bitcoin, 'hex'), 1, 1])), 'malformed'); // empty append
  assert.equal(frameKind(raw([0x00, ...Buffer.from(TAG.unknown, 'hex'), ...new Array(9).fill(0x80), 0]))
    , 'malformed'); // 10-byte varuint
  assert.equal(frameKind(proof(D, [['att', TAG.unknown, new Uint8Array(8193)]])), 'malformed');
  assert.equal(frameKind(proof(D, [['att', TAG.unknown, new Uint8Array(8192)]])), 'ok');
  assert.equal(frameKind(proof(D, [bitcoin(2 ** 32)])), 'malformed');
  assert.equal(frameKind(proof(D, [bitcoin(2 ** 32 - 1)])), 'ok');
  assert.equal(frameKind(proof(D, [['att', TAG.bitcoin, cat(varuint(1), [0])]])), 'malformed');
  assert.equal(frameKind(proof(D, [pending('a'.repeat(1000))])), 'ok');
  assert.equal(frameKind(proof(D, [pending('a'.repeat(1001))])), 'malformed');
  assert.equal(frameKind(proof(D, [pending('https://a b')])), 'malformed');
  assert.equal(frameKind(proof(D, [op(0xf0, enc('x'), [bitcoin(1)]), op(0xf0, enc('x'), [bitcoin(2)])])), 'malformed');
  assert.equal(frameKind(proof(D, [op(0xf0, enc('x'), [bitcoin(1)]), op(0xf0, enc('y'), [bitcoin(2)])])), 'ok');
  assert.equal(frameKind(proof(D, [op(0xf0, new Uint8Array(4096), [bitcoin(1)])])), 'malformed');
  assert.equal(frameKind(proof(D, [op(0xf0, new Uint8Array(4064), [bitcoin(1)])])), 'ok');
  assert.equal(frameKind(proof(D, [op(0xf0, new Uint8Array(2017), [op(0xf3, null, [bitcoin(1)])])])), 'malformed');
  assert.equal(frameKind(proof(D, [op(0xf0, new Uint8Array(2016), [op(0xf3, null, [bitcoin(1)])])])), 'ok');
  assert.equal(frameKind(proof(D, [op(0xf0, new Uint8Array(4097), [bitcoin(1)])])), 'malformed');
  // Non-minimal varuint 80 00 is accepted.
  assert.equal(frameKind(proof(D, [['att', TAG.bitcoin, Uint8Array.from([0x80, 0x00])]])), 'ok');
});

test('depth 256 is accepted and 257 is not', () => {
  const chain = (ops) => {
    let e = [bitcoin(1)];
    for (let i = 0; i < ops; i++) e = [op(0xf2, null, e)];
    return proof(D, e);
  };
  assert.equal(frameKind(chain(255)), 'ok');
  assert.equal(frameKind(chain(256)), 'malformed');
});

test('100000 items are accepted and 100001 are not', () => {
  const k = 49999;
  const entries = [];
  for (let i = 0; i < k; i++) entries.push(op(0xf0, varuint(i + 1000000), [bitcoin(1)]));
  entries.push(pending('a'));
  assert.equal(frameKind(proof(D, entries)), 'ok');
  entries.push(pending('b'));
  assert.equal(frameKind(proof(D, entries)), 'malformed');
});

test('exactly 16 MiB is accepted and one byte more is not', () => {
  const S = 16 * 1024 * 1024;
  const per = 1 + 1 + 8 + 2 + 8192;
  const n = Math.ceil((S - 65 + 1) / per);
  const entries = Array.from({ length: n }, () => ['att', TAG.unknown, new Uint8Array(8192)]);
  const over = 65 + n * per - 1 - S;
  entries[n - 1] = ['att', TAG.unknown, new Uint8Array(8192 - over)];
  const big = proof(D, entries);
  assert.equal(big.length, S);
  assert.equal(frameKind(big), 'ok');
  assert.equal(frameKind(cat(big, [0])), 'malformed');
});

test('pass 1 computes ops and bytes (3.3a) and the budget totals', () => {
  const f = framePass(proof(D, [op(0xf0, enc('abcd'), [op(0x08, null, [bitcoin(1)])]), op(0xf3, null, [pending('u')])]), D);
  assert.equal(f.ops, 3);
  assert.equal(f.bytes, (32 + 4) + 36 + 32);
  const b = newOtsBudget();
  assert.equal(b.add({ ops: OTS_BUDGET.ops, bytes: OTS_BUDGET.bytes }), true);
  assert.equal(b.add({ ops: 0, bytes: 0 }), true);
  assert.equal(b.add({ ops: 1, bytes: 0 }), false);
  const c = newOtsBudget();
  c.add({ ops: 0, bytes: OTS_BUDGET.bytes });
  assert.equal(c.add({ ops: 0, bytes: 1 }), false);
});

test('a Keccak-256 op counts as 6 ops in pass 1 (3.3a)', () => {
  const chain = (tags) => tags.reduceRight((inner, tag) => [op(tag, tag === 0xf0 ? enc('a') : null, inner)], [bitcoin(1)]);
  assert.equal(framePass(proof(D, chain([0x67, 0x67, 0x67])), D).ops, 18);
  assert.equal(framePass(proof(D, chain([0x08, 0x67, 0xf2, 0x67])), D).ops, 14);
  assert.equal(framePass(proof(D, chain([0xf0, 0x67])), D).ops, 7);
});

test('verify against a view: confirmations, extra witnesses, contradictions', () => {
  const block = (height, confirmations, merkle = D) => ({ height, hash: 'h'.repeat(64), merkle, time: '2015-05-28T15:00:00Z', confirmations });
  const view = (...bs) => new Map(bs.map((b) => [b.height, b]));
  const p = proof(D, [bitcoin(100)]);
  assert.equal(run(p, view(block(100, 5))).state, 'insufficient_confirmations');
  assert.equal(run(p, view(block(100, 6))).state, 'anchored');
  assert.deepEqual(run(p, view(block(100, 7))), { state: 'anchored', height: 100, hash: 'h'.repeat(64), time: '2015-05-28T15:00:00Z', confirmations: 7,
    required_heights: [100], ignored_invalid_attestations: 0, unsupported_attestations: 0 });
  assert.equal(run(p, new Map()).state, 'insufficient_chain');
  // An invalid extra witness is ignored when a valid one exists.
  assert.equal(run(proof(D, [bitcoin(100), bitcoin(101)]), view(block(100, 6), block(101, 5, new Uint8Array(32)))).state, 'anchored');
  // The lowest qualifying height wins.
  assert.equal(run(proof(D, [bitcoin(100), bitcoin(99)]), view(block(100, 6), block(99, 7))).height, 99);
  assert.equal(kindOf(() => run(p, view(block(100, 6, new Uint8Array(32))))), 'contradicted');
  // A SHA-1 message attested as Bitcoin is 20 bytes: contradicted.
  assert.equal(kindOf(() => run(proof(D, [op(0x02, null, [bitcoin(100)])]), view(block(100, 6)))), 'contradicted');
  assert.equal(kindOf(() => run(proof(D, [['att', TAG.litecoin, varuint(3)]]))), 'no_witness');
});
