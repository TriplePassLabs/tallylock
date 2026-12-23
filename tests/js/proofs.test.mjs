// Proof rows of a receipt file (spec 1B parts 1 and 7): the time row, the Bitcoin row offline
// and online, precedence, budgets, the report code and every page sentence.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { toExpected, proofsExpected } from './helpers/expected.mjs';
import { badTokenLines, timeLines, bitcoinLines, onlinePlan, tokenLine, DIFFICULTY_LINE } from '../../web/verify/proofs.js';
import { headline } from '../../web/verify/words.js';
import { encodeBase64 } from '../../web/verify/base64.js';
import { sha256Hex } from '../../web/verify/sha256.js';
import { makeReceipt, toBytes } from './helpers/make_receipt.mjs';
import { seq, int, octet } from './helpers/der_build.mjs';
import { makeToken, makeCert, pki, keyPair, name, caExts, tsaExts, attr, OIDS } from './helpers/forge.mjs';
import { proof, bitcoin, pending, op, TAG, varuint } from './helpers/ots_build.mjs';
import { fakeNet } from './helpers/fake_net.mjs';
import { SAID } from './helpers/verdicts.mjs';

const REPO = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const SAMPLE = new Uint8Array(readFileSync(join(REPO, 'web', 'verify', 'sample.tallylock.json')));
const enc = (s) => new TextEncoder().encode(s);
const b64 = (b) => encodeBase64(b);
const hexBytes = (h) => Uint8Array.from(Buffer.from(h, 'hex'));
const PKI = await pki();

// A receipt with n attempts; heads(digests) returns the heads array, digests[seq] = 32 bytes.
async function receipt(n, heads) {
  const outer = await makeReceipt({ attempts: Array.from({ length: n }, () => ({ score: { numerator: 1, denominator: 2 } })) });
  const digests = {};
  for (let i = 0; i < n; i++) digests[i + 1] = hexBytes(await sha256Hex(enc(outer.ledger[i])));
  outer.heads = await heads(digests);
  return toBytes(outer);
}
const tsr = async (digest, o = {}) => b64(await makeToken({ digest, signer: PKI.signer, signerKey: PKI.signerKey, ...o }));
const run = async (bytes, opts = {}) => verifyReceiptBytes(bytes, { roots: PKI.roots, ...opts });

test('the sample receipt: time checked on head 5 by FreeTSA and DigiCert, Bitcoin names three blocks', async () => {
  const r = await verifyReceiptBytes(SAMPLE);
  const e = toExpected(r).proofs;
  assert.equal(e.code, 0);
  assert.deepEqual([e.time.state, e.time.seq, e.time.tokens.length], ['checked', 5, 10]);
  assert.ok(e.time.tokens.every((t) => t.state === 'verified'));
  assert.deepEqual(e.time.tokens.filter((t) => t.seq === 5).map((t) => [t.time, t.signer]), [
    ['2026-11-08T04:16:21Z', 'www.freetsa.org'], ['2026-11-08T04:16:21Z', 'DigiCert SHA256 RSA4096 Timestamp Responder 2026 1']]);
  assert.deepEqual([e.bitcoin.state, e.bitcoin.checked_against, e.bitcoin.providers], ['insufficient_chain', null, null]);
  assert.equal(e.bitcoin.heads.length, 5);
  assert.equal(r.time_note, 'A timestamp proof on head 5 was checked, so attempts 1 to 5 existed by the time it shows.');
  assert.deepEqual(timeLines(r.proofs, 5).slice(0, 3), ['Attempts 1 to 5 signed at 2026-11-08T04:16:21Z by www.freetsa.org.',
    'Root: FreeTSA Root CA, SHA-256 a6379e7cecc05faa.', 'Revocation is not checked.']);
  assert.deepEqual(bitcoinLines(r.proofs, 5), ['The OpenTimestamps proofs in this file were not checked, and a change in them would not show here.',
    'The proof on head 5 names Bitcoin block 975020, 975023, 975026. This page has not checked those blocks yet.']);
  assert.deepEqual(onlinePlan(r.proofs), { heights: [975020, 975023, 975026], ranges: 1, headers: 107, requests: 115 });
});

test('every timestamp that does not check out gets a sentence, five at most; a damaged one fails the check', async () => {
  const damaged = async (...which) => {
    const outer = JSON.parse(new TextDecoder().decode(SAMPLE));
    for (const [seq, number] of which) {
      const tokens = outer.heads[seq - 1].tsr;
      tokens[number - 1] = `N${tokens[number - 1].slice(1)}`;
    }
    const r = await verifyReceiptBytes(enc(JSON.stringify(outer)));
    assert.equal(r.proofs.code, which.length ? 3 : 0);
    return [r, badTokenLines(r.proofs)];
  };
  const line = (seq, number) => `A timestamp in this file does not check out: timestamp ${number} of attempt ${seq} is not a readable timestamp reply (malformed).`;
  const OTHER = 'The time below comes from another timestamp, and that one checks out.';
  assert.deepEqual((await damaged())[1], []);
  assert.deepEqual((await damaged([3, 1]))[1], [line(3, 1), OTHER]);
  const [older, both] = await damaged([5, 1], [5, 2]);
  assert.deepEqual([older.proofs.time.state, both], ['older_head', [line(5, 1), line(5, 2), OTHER]]);
  const all = [1, 2, 3, 4, 5].flatMap((seq) => [[seq, 1], [seq, 2]]);
  const [none, many] = await damaged(...all);
  assert.deepEqual([none.proofs.time.state, many], ['not_verified', [...all.slice(0, 5).map((at) => line(...at)), '5 more do not check out either.']]);
  assert.deepEqual((await damaged(...all.slice(0, 6)))[1].slice(5), ['1 more does not check out either.', OTHER]);
  assert.deepEqual(badTokenLines(null), []);
});

test('time row states with synthetic roots', async () => {
  const state = async (heads) => {
    const p = proofsExpected(await run(await receipt(3, heads)));
    return [p.code, p.time.state, p.time.seq, p.time.tokens && p.time.tokens.map((t) => t.reason), p.proof_mismatch_kind, p.proof_mismatch_seq];
  };
  assert.deepEqual(await state(async (d) => [{ seq: 3, ots: null, tsr: [await tsr(d[3])] }]), [0, 'checked', 3, [null], null, null]);
  assert.deepEqual(await state(async (d) => [{ seq: 2, ots: null, tsr: [await tsr(d[2])] }]), [0, 'older_head', 2, [null], null, null]);
  const broken = (sig) => { const s = sig.slice(); s[s.length - 1] ^= 1; return s; };
  assert.deepEqual(await state(async (d) => [{ seq: 3, ots: null, tsr: [await tsr(d[3], { sigEdit: broken }), await tsr(d[3])] }]),
    [3, 'checked', 3, ['signature', null], null, null]);
  assert.deepEqual(await state(async (d) => [{ seq: 3, ots: null, tsr: [await tsr(d[3], { sigEdit: broken })] }]),
    [3, 'not_verified', null, ['signature'], null, null]);
  assert.deepEqual(await state(async (d) => [{ seq: 1, ots: null, tsr: [await tsr(d[1])] }, { seq: 3, ots: null, tsr: [await tsr(d[2])] }]),
    [2, 'mismatch', null, [], 'tsr_imprint', 3]);
  // The attempts after the newest good proof: theirs can be missing, not finished yet or bad.
  const later = async (K) => (await run(await receipt(3, async (d) => [{ seq: K, ots: null, tsr: [await tsr(d[K])] }]))).proofs.time.text.replace(/^Attempts 1 to \d signed at \S+Z\. /, '');
  assert.deepEqual([await later(2), await later(1)], ['Attempt 3 has no checked proof in this file.', 'Attempts 2 to 3 have no checked proof in this file.']);
  // The earliest time on head M is chosen by parsed time, not by string (r2 resolution 1).
  const r = await run(await receipt(1, async (d) => [{ seq: 1, ots: null, tsr: [await tsr(d[1], { genTime: '20261107213218.5Z' }), await tsr(d[1], { genTime: '20261107213218Z' })] }]));
  assert.equal(r.proofs.time.text, 'Attempts 1 to 1 signed at 2026-11-07T21:32:18Z by Test TSA.');
});

const NOT_GENUINE = [SAID.timestamp, 'state-bad'];

test('a damaged or forged timestamp fails the check, also beside a good one; one that this check cannot judge does not', async () => {
  const [late, stranger] = [await pki({ signerOpts: { na: '261107213217Z' } }), await pki()];
  const by = ({ signer, signerKey }) => ({ signer, signerKey });
  const flip = (sig) => { const s = sig.slice(); s[s.length - 1] ^= 1; return s; };
  const kinds = {
    malformed: async (d) => b64((await makeToken({ digest: d, ...by(PKI) })).slice(0, -1)),
    rejected: (d) => tsr(d, { status: 2 }),
    digest: (d) => tsr(d, { attrs: (a) => [a[0], attr(OIDS.messageDigest, octet(new Uint8Array(32))), ...a.slice(2)] }),
    binding: (d) => tsr(d, { ess: 'none' }),
    signature: (d) => tsr(d, { sigEdit: flip }),
    expired: (d) => tsr(d, by(late)),
    untrusted: (d) => tsr(d, by(stranger)),
    unsupported: (d) => tsr(d, { tstDer: seq(int(2)) }),
  };
  for (const [reason, make] of Object.entries(kinds)) {
    const fails = !['untrusted', 'unsupported'].includes(reason);
    for (const [state, good] of [['checked', [tsr]], ['not_verified', []]]) {
      const bytes = await receipt(1, async (d) => [{ seq: 1, ots: null, tsr: await Promise.all([make, ...good].map((token) => token(d[1]))) }]);
      const r = await run(bytes, { roots: [...PKI.roots, ...late.roots] });
      assert.deepEqual([r.proofs.time.tokens[0].reason, r.proofs.time.state, r.proofs.code, r.exit_code], [reason, state, fails ? 3 : 0, 0]);
      const fine = state === 'checked' ? ['The one run that this plan allows is here, and it has not changed since 7 November 2026.', 'state-ok']
        : ['The one run that this plan allows is here, but with no checked time.', null];
      assert.deepEqual(headline(r), fails ? NOT_GENUINE : fine, reason);
      assert.equal(badTokenLines(r.proofs).length, 1 + good.length, `${reason}: named in the time row`);
    }
  }
  // A timestamp of another head is still a mismatch, which ends the check with 2.
  const r = await run(await receipt(2, async (d) => [{ seq: 1, ots: null, tsr: [await kinds.signature(d[1])] }, { seq: 2, ots: null, tsr: [await tsr(d[1])] }]));
  assert.deepEqual([r.proofs.code, r.proofs.proof_mismatch_kind, headline(r)], [2, 'tsr_imprint', NOT_GENUINE]);
});

test('Bitcoin row offline: pending, older head, mismatches', async () => {
  const state = async (heads) => {
    const p = proofsExpected(await run(await receipt(3, heads)));
    return [p.code, p.time.state, p.bitcoin.state, p.proof_mismatch_kind, p.proof_mismatch_seq];
  };
  const ots = (d, e) => b64(proof(d, e));
  const one = await run(await receipt(3, async (d) => [{ seq: 3, ots: ots(d[3], [pending('https://a')]), tsr: [] }]));
  assert.equal(bitcoinLines(one.proofs, 3)[0], 'The OpenTimestamps proof in this file was not checked, and a change in it would not show here.');
  assert.deepEqual(await state(async (d) => [{ seq: 3, ots: ots(d[3], [pending('https://a')]), tsr: [] }]), [0, 'no_proof', 'pending', null, null]);
  assert.deepEqual(await state(async (d) => [{ seq: 1, ots: ots(d[1], [pending('https://a')]), tsr: [] }]), [0, 'no_proof', 'not_anchored', null, null]);
  assert.deepEqual(await state(async (d) => [{ seq: 3, ots: ots(d[2], [pending('https://a')]), tsr: [] }]), [2, 'mismatch', 'not_checked', 'ots_digest', 3]);
  assert.deepEqual(await state(async (d) => [{ seq: 2, ots: b64(proof(d[2], [pending('a')]).subarray(0, 70)), tsr: [] }]), [2, 'mismatch', 'not_checked', 'ots_unreadable', 2]);
  assert.deepEqual(await state(async (d) => [{ seq: 3, ots: ots(d[3], [['att', TAG.litecoin, varuint(5)]]), tsr: [] }]), [2, 'mismatch', 'not_checked', 'ots_unreadable', 3]);
  const r = await run(await receipt(3, async (d) => [{ seq: 3, ots: ots(d[3], [['att', TAG.litecoin, varuint(5)]]), tsr: [] }]));
  assert.equal(r.proofs.proof_mismatch, 'the OpenTimestamps proof on head 3 could not be checked: the proof has no Bitcoin or pending attestation');
  assert.deepEqual(timeLines(r.proofs, 3), ['The proof check stopped: the OpenTimestamps proof on head 3 could not be checked: the proof has no Bitcoin or pending attestation.']);
  assert.deepEqual(bitcoinLines(r.proofs, 3), ['Not checked, because a proof does not match (see the time row).']);
  assert.equal(onlinePlan(r.proofs), null);
  // A time-row mismatch stops before the Bitcoin row runs.
  const both = await run(await receipt(2, async (d) => [{ seq: 2, ots: ots(d[2], [pending('a')]), tsr: [await tsr(d[1])] }]));
  assert.deepEqual([both.proofs.proof_mismatch_kind, both.proofs.bitcoin.state], ['tsr_imprint', 'not_checked']);
});

// A stand-in for observe(): a view where every named height's merkle root equals the attested
// message, with the given confirmations. Lets the receipt rows reach anchored without mining.
const fakeObserve = (msgs, confirmations) => async (heights) => ({
  view: new Map(heights.map((h) => [h, { height: h, hash: 'f'.repeat(64), merkle: msgs[h], time: '2026-11-08T05:00:00Z', confirmations }])),
  summary: { observed_at: '2026-12-16T12:00:00Z', tip_heights: [975200, 975200] },
});

test('Bitcoin row online: anchored, older head, fewer confirmations, failure, report code', async () => {
  let msgs = {};
  const bytes = (seqs, M = 3) => receipt(M, async (d) => seqs.map((s) => { msgs[900000 + s] = d[s]; return { seq: s, ots: b64(proof(d[s], [bitcoin(900000 + s)])), tsr: [] }; }));
  const online = (b, conf, extra = {}) => run(b, { online: { fetch: () => { throw new Error('no network in tests'); } }, observe: fakeObserve(msgs, conf), ...extra });
  let r = await online(await bytes([1, 3]), 6);
  assert.deepEqual([r.proofs.code, r.proofs.bitcoin.state, r.proofs.bitcoin.seq, r.proofs.bitcoin.checked_against], [0, 'anchored', 3, 'online']);
  assert.equal(r.time_note, 'A timestamp proof on head 3 was checked, so attempts 1 to 3 existed by the time it shows.');
  assert.deepEqual(bitcoinLines(r.proofs, 3), [
    'Attempts 1 to 3 are in Bitcoin block 900003. Two public servers agreed on this block. That is not the same as checking the chain yourself.',
    'Observed at 2026-12-16T12:00:00Z. Tip heights: 975200 and 975200.', DIFFICULTY_LINE]);
  assert.deepEqual(proofsExpected(r).bitcoin.heads[1], { seq: 3, state: 'anchored', height: 900003, confirmations: 6, time: '2026-11-08T05:00:00Z' });
  msgs = {};
  r = await online(await bytes([1, 2]), 6);
  assert.deepEqual([r.proofs.code, r.proofs.bitcoin.state, r.proofs.bitcoin.seq], [3, 'older_head', 2]);
  assert.equal(bitcoinLines(r.proofs, 3)[0], 'Attempts 1 to 2 are in Bitcoin block 900002. Attempt 3 has no checked proof in this file. Two public servers agreed on this block. That is not the same as checking the chain yourself.');
  msgs = {};
  r = await online(await bytes([1]), 6);
  assert.match(bitcoinLines(r.proofs, 3)[0], /^Attempts 1 to 1 are in Bitcoin block 900001\. Attempts 2 to 3 have no checked proof in this file\. Two public servers /);
  msgs = {};
  r = await online(await bytes([3]), 5);
  assert.deepEqual([r.proofs.code, r.proofs.bitcoin.state], [3, 'insufficient_confirmations']);
  assert.equal(bitcoinLines(r.proofs, 3)[0], 'The proof on head 3 is in Bitcoin block 900003, but fewer than 6 blocks are on top of it yet.');
  // Real observe with fake replies that fail: the row is failed, code at least 3.
  msgs = {};
  const net = fakeNet({ 'https://blockstream.info/api/blocks/tip/height': [{ status: 404, body: '' }] });
  r = await run(await bytes([3]), { online: net.deps });
  assert.deepEqual([r.proofs.code, r.proofs.bitcoin.state, r.proofs.bitcoin.kind], [3, 'failed', 'http_status']);
  assert.deepEqual(bitcoinLines(r.proofs, 3), ['The online check failed: https://blockstream.info/api returned HTTP 404', DIFFICULTY_LINE]);
  assert.deepEqual(net.requests, ['https://blockstream.info/api/blocks/tip/height']);
});

test('online contradiction against real headers is ots_unreadable', async () => {
  const GEN = ['0100000000000000000000000000000000000000000000000000000000000000000000003ba3edfd7a7b12b27ac72c3e67768f617fc81bc3888a51323a9fb8aa4b1e5e4a29ab5f49ffff001d1dac2b7c',
    '010000006fe28c0ab6f1b372c1a6a246ae63f74f931e8365e15a089c68d6190000000000982051fd1e4ba744bbbe680e1fee14677ba1a3c3540bf7b1cdb606e857233e0e61bc6649ffff001d01e36299'];
  const hash = ['000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f', '00000000839a8e6886ab5951d76f411475428afc90947ee320161bbf18eb6048'];
  const B = 'https://blockstream.info/api', M = 'https://mempool.space/api';
  const ok = (body) => [{ status: 200, body }];
  const replies = {
    [`${B}/blocks/tip/height`]: ok('1'), [`${B}/blocks/tip/hash`]: ok(hash[1]), [`${M}/blocks/tip/height`]: ok('1'), [`${M}/blocks/tip/hash`]: ok(hash[1]),
    [`${B}/block-height/0`]: ok(hash[0]), [`${B}/block-height/1`]: ok(hash[1]), [`${M}/block-height/0`]: ok(hash[0]), [`${M}/block-height/1`]: ok(hash[1]),
    [`${B}/block/${hash[1]}/header`]: ok(GEN[1]), [`${B}/block/${hash[0]}/header`]: ok(GEN[0]),
  };
  const net = fakeNet(replies);
  const r = await run(await receipt(1, async (d) => [{ seq: 1, ots: b64(proof(d[1], [bitcoin(0)])), tsr: [] }]), { online: net.deps, blocksOnTop: 1 });
  assert.deepEqual([r.proofs.code, r.proofs.proof_mismatch_kind, r.proofs.proof_mismatch_seq], [2, 'ots_unreadable', 1]);
  assert.equal(net.requests.length, 10);
});

test('online limits: 17 heights and headers too far apart send nothing', async () => {
  const many = (hs) => receipt(1, async (d) => [{ seq: 1, ots: b64(proof(d[1], hs.map((h) => bitcoin(h)))), tsr: [] }]);
  for (const [hs, kind] of [[Array.from({ length: 17 }, (_, i) => i * 1000), 'too_many_heights'], [[1, 200, 400, 600], 'too_many_headers']]) {
    const net = fakeNet({});
    const r = await run(await many(hs), { online: net.deps });
    assert.deepEqual([r.proofs.code, r.proofs.bitcoin.state, r.proofs.bitcoin.kind, net.requests.length], [3, 'failed', kind, 0]);
  }
  const net = fakeNet({});
  const r = await run(await many([1, 200, 400]), { online: net.deps });
  assert.equal(r.proofs.bitcoin.kind, 'still_failing');
});

// Receipts whose proofs name blocks[seq - 1], or none yet, checked online against headers that hold the messages of `roots`,
// or the digest of the run that named the block last. entries(d, seq) replaces the attestations of one run.
async function taken(blocks, { roots = () => ({}), entries = () => null, confirmations = 6, ...opts } = {}) {
  let msgs;
  const bytes = await receipt(blocks.length, async (d) => {
    msgs = { ...Object.fromEntries(blocks.flatMap((hs, i) => hs.map((h) => [h, d[i + 1]]))), ...roots(d) };
    return blocks.map((hs, i) => ({ seq: i + 1, ots: b64(proof(d[i + 1], entries(d, i + 1) ?? (hs.length ? hs.map((h) => bitcoin(h)) : [pending('https://a')]))), tsr: [] }));
  });
  let asked = null;
  const observe = (heights) => { asked = heights; return fakeObserve(msgs, confirmations)(heights); };
  const { proofs } = await run(bytes, { online: {}, observe, ...opts });
  const offline = (await run(bytes)).proofs;
  const states = (p) => p.bitcoin.heads?.map((h) => h.state);
  return { proofs, asked, states: states(proofs), offline: states(offline), lines: bitcoinLines(proofs, blocks.length), plan: onlinePlan(offline) };
}
const from = (first, n) => Array.from({ length: n }, (_, i) => first + i);
const LEFT = (n) => `${n} older ${n === 1 ? 'proof was' : 'proofs were'} not checked, because one check can ask only for a limited number of blocks.`;

test('one online check takes the newest proofs that fit, and says how many it left out', async () => {
  // One block each: 16 of 18 fit, and the button asks for the same ones.
  let r = await taken(from(900001, 18).map((h) => [h]));
  assert.deepEqual([r.proofs.code, r.proofs.bitcoin.state, r.proofs.bitcoin.seq, r.asked], [0, 'anchored', 18, from(900003, 16)]);
  assert.deepEqual(r.states, ['skipped', 'skipped', ...Array(16).fill('anchored')]);
  assert.deepEqual(proofsExpected(r).bitcoin.heads[0], { seq: 1, state: 'skipped', height: null, confirmations: null, time: null });
  assert.deepEqual(r.lines.slice(0, 2), ['Attempts 1 to 18 are in Bitcoin block 900018. Two public servers agreed on this block. That is not the same as checking the chain yourself.',
    `${LEFT(2)} The newest proof covers every run.`]);
  assert.deepEqual([r.plan.heights, r.plan.requests], [from(900003, 16), 124]);
  // Before the button nothing is left out.
  assert.deepEqual(r.offline, Array(18).fill('insufficient_chain'));
  // All 16 fit: nothing is left out and nothing is said.
  r = await taken(from(900001, 16).map((h) => [h]));
  assert.deepEqual([r.asked.length, r.states.includes('skipped'), r.lines[1].startsWith('Observed at')], [16, false, true]);
  // Blocks too far apart: the newest three need 303 headers, and one block more would make it 304.
  r = await taken([[1000], [1001], [1200], [1400]]);
  assert.deepEqual([r.asked, r.states], [[1001, 1200, 1400], ['skipped', 'anchored', 'anchored', 'anchored']]);
});

test('after a proof that does not fit, an older one that shares a block is still taken', async () => {
  const root = (d) => createHash('sha256').update(Buffer.concat([d[1], d[3]])).digest();
  const sha = [op(0x08, null, [bitcoin(900016)])];
  const r = await taken([[900016], [900100], from(900001, 16)], {
    roots: (d) => ({ 900016: new Uint8Array(root(d)) }),
    entries: (d, seq) => ({ 1: [op(0xf0, d[3], sha)], 3: [...from(900001, 15).map((h) => bitcoin(h)), op(0xf1, d[1], sha)] })[seq],
  });
  assert.deepEqual([r.proofs.code, r.asked, r.states], [0, from(900001, 16), ['anchored', 'skipped', 'anchored']]);
  assert.equal(r.lines[1], `${LEFT(1)} The newest proof covers every run.`);
});

test('a proof that was left out is not compared with the headers, but it must be readable', async () => {
  // Block 900016 was fetched for run 2. It contradicts the proof of run 1, which this check did not take.
  let r = await taken([[900016, 900200], from(900001, 16)]);
  assert.deepEqual([r.proofs.code, r.states], [0, ['skipped', 'anchored']]);
  // A proof on another digest is a mismatch, as before.
  r = await taken([[900200], from(900001, 16)], { entries: (d, seq) => (seq === 1 ? [['att', TAG.litecoin, varuint(5)]] : null) });
  assert.deepEqual([r.proofs.code, r.proofs.proof_mismatch_kind, r.proofs.proof_mismatch_seq, r.asked], [2, 'ots_unreadable', 1, null]);
});

test('a proof without a block takes no room, and the newest that names one must fit alone', async () => {
  // Run 3 waits for its block, so no proof covers every run.
  let r = await taken([[900100], from(900001, 16), []]);
  assert.deepEqual([r.proofs.code, r.proofs.bitcoin.state, r.states], [3, 'older_head', ['skipped', 'anchored', 'pending']]);
  assert.equal(r.lines[1], LEFT(1));
  // The last run's proof is in a block that is still too new, so it does not cover anything yet.
  r = await taken([[900100], from(900001, 16)], { confirmations: 5 });
  assert.deepEqual([r.proofs.bitcoin.state, r.states, r.lines[1]], ['insufficient_confirmations', ['skipped', 'insufficient_confirmations'], LEFT(1)]);
  for (const [big, kind] of [[from(900001, 17), 'too_many_heights'], [[1, 200, 400, 600], 'too_many_headers']]) {
    const net = fakeNet({});
    r = await taken([[900100], big, []], { online: net.deps, observe: undefined });
    assert.deepEqual([r.proofs.code, r.proofs.bitcoin.state, r.proofs.bitcoin.kind, net.requests.length], [3, 'failed', kind, 0]);
    assert.equal(r.lines[0].startsWith('The online check failed: '), true);
  }
});

// 2.8a at receipt level: 17 heads, tokens that cost 32 counted checks each.
async function budgetReceipt(tokens, otsFor) {
  const caName = name('Budget CA');
  const caKey = await keyPair();
  const cas = [];
  for (let i = 0; i < 31; i++) {
    const k = await keyPair();
    cas.push(await makeCert({ serial: 1000 + i, issuer: caName, subject: caName, key: k, signer: k, exts: caExts() }));
  }
  const tsaKey = await keyPair();
  return receipt(17, async (d) => {
    const heads = [];
    let left = tokens;
    for (let seq = 1; seq <= 17; seq++) {
      const n = Math.min(8, left);
      left -= n;
      const list = [];
      for (let i = 0; i < n; i++) {
        const signer = await makeCert({ serial: 5000 + seq * 10 + i, issuer: caName, subject: name('Budget TSA'), key: tsaKey, signer: caKey, exts: tsaExts() });
        list.push(b64(await makeToken({ digest: d[seq], signer, signerKey: tsaKey, pool: [signer, ...cas] })));
      }
      const ots = otsFor ? otsFor(seq, d) : null;
      if (list.length || ots) heads.push({ seq, ots, tsr: list });
    }
    return heads;
  });
}

test('signature budget at receipt level: exceeded, at limit, with a later OTS mismatch, with a valid Bitcoin row', async () => {
  const over = await budgetReceipt(130);
  let p = proofsExpected(await run(over));
  assert.deepEqual([p.code, p.time.state, p.time.tokens.length], [4, 'unsupported', 125]);
  // A damaged token before the stop: 4 still wins, and the headline says what was found.
  const outer = JSON.parse(new TextDecoder().decode(over));
  outer.heads[0].tsr[0] = 'AAAA';
  const both = await run(toBytes(outer));
  assert.deepEqual([both.proofs.code, both.proofs.time.state, both.proofs.time.tokens[0].reason, headline(both)], [4, 'unsupported', 'malformed', NOT_GENUINE]);
  p = proofsExpected(await run(await budgetReceipt(125)));
  assert.deepEqual([p.code, p.time.state, p.time.tokens.length], [0, 'not_verified', 125]);
  p = proofsExpected(await run(await budgetReceipt(130, (seq, d) => (seq === 17 ? b64(proof(d[16], [pending('a')])) : null))));
  assert.deepEqual([p.code, p.time.state, p.proof_mismatch_kind, p.proof_mismatch_seq], [2, 'mismatch', 'ots_digest', 17]);
  const r = await run(await budgetReceipt(130, (seq, d) => (seq === 17 ? b64(proof(d[17], [pending('a')])) : null)));
  p = proofsExpected(r);
  assert.deepEqual([p.code, p.time.state, p.bitcoin.state], [4, 'unsupported', 'pending']);
  assert.equal(timeLines(r.proofs, 17)[0], 'Not checked: this file needs more than 4,000 signature checks, more than any real receipt. Tokens checked before the limit are listed.');
  assert.equal(r.time_note.startsWith('No timestamp proof was checked here.'), true);
});

// 3.3a at receipt level.
function opsProof(d) {
  // 390 branches, each a chain of 255 reverse ops ending in a pending attestation: 99,450 ops.
  const branches = [];
  for (let i = 0; i < 390; i++) {
    let e = [pending('a')];
    for (let k = 0; k < 254; k++) e = [op(0xf2, null, e)];
    branches.push(op(0xf0, varuint(i + 1000), e));
  }
  return b64(proof(d, branches));
}
function bytesProof(d, n) {
  // n branches: append 4064 bytes, then 254 reverses of the 4096-byte message.
  const branches = [];
  for (let i = 0; i < n; i++) {
    let e = [pending('a')];
    for (let k = 0; k < 254; k++) e = [op(0xf2, null, e)];
    branches.push(op(0xf0, new Uint8Array(4064).fill(i + 1), e));
  }
  return b64(proof(d, branches));
}

test('OpenTimestamps budget at receipt level: ops and bytes, over and under', async () => {
  const st = async (M, f) => {
    const p = proofsExpected(await run(await receipt(M, async (d) => Array.from({ length: M }, (_, i) => ({ seq: i + 1, ots: f(d[i + 1]), tsr: [] })))));
    return [p.code, p.bitcoin.state, p.bitcoin.heads ? p.bitcoin.heads.length : null];
  };
  assert.deepEqual(await st(11, opsProof), [4, 'unsupported', 0]);
  assert.deepEqual(await st(10, opsProof), [0, 'pending', 10]);
  assert.deepEqual(await st(1, (d) => bytesProof(d, 67)), [4, 'unsupported', 0]);
  assert.deepEqual(await st(1, (d) => bytesProof(d, 64)), [0, 'pending', 1]);
  // Online, a budget stop sends nothing.
  const net = fakeNet({});
  const r = await run(await receipt(11, async (d) => Array.from({ length: 11 }, (_, i) => ({ seq: i + 1, ots: opsProof(d[i + 1]), tsr: [] }))), { online: net.deps });
  assert.deepEqual([r.proofs.code, r.proofs.bitcoin.state, net.requests.length], [4, 'unsupported', 0]);
  assert.equal(bitcoinLines(r.proofs, 11)[0], 'Not checked: proof too large to evaluate. The OpenTimestamps proofs in this file need more than 1,000,000 operations or 64 MiB of hashing.');
  assert.equal(onlinePlan(r.proofs), null);
});

test('page sentences for every row state (7.3, 7.4, 2.10)', () => {
  const tok = (seq, reason) => ({ seq, state: 'rejected', reason });
  const T = (time) => ({ time, bitcoin: { state: 'no_proof', text: 'No OpenTimestamps proof in this file.' } });
  assert.deepEqual(timeLines(null, 3), ['Not checked, because the integrity check did not pass.']);
  assert.deepEqual(bitcoinLines(null, 3), ['Not checked, because the integrity check did not pass.']);
  assert.deepEqual(timeLines(T({ state: 'no_proof', text: 'No RFC 3161 timestamp in this file.', tokens: [] }), 3), ['No RFC 3161 timestamp in this file.']);
  assert.deepEqual(timeLines(T({ state: 'roots_damaged', text: "The page's pinned roots are damaged. Reload the page.", tokens: [] }), 3),
    ["The page's pinned roots are damaged. Reload the page."]);
  const kinds = ['malformed', 'rejected', 'unsupported', 'digest', 'untrusted', 'binding', 'signature', 'expired'];
  assert.deepEqual(kinds.map((k) => tokenLine(tok(2, k))), [
    'Head 2: this timestamp is not a readable timestamp reply (malformed).', 'Head 2: this timestamp holds a refusal, not a timestamp (rejected).',
    'Head 2: this timestamp uses an algorithm, a key or a version that this check does not accept (unsupported).', 'Head 2: this timestamp was changed after it was signed (digest).',
    'Head 2: this timestamp is not signed by a service that this check trusts (untrusted).',
    'Head 2: this timestamp does not name its signing certificate correctly (binding).', 'Head 2: this timestamp has a signature that is not valid (signature).',
    'Head 2: this timestamp was signed with a certificate that was not valid at that time (expired).']);
  assert.equal(tokenLine({ seq: 5, state: 'verified', time: '2026-11-07T21:32:18Z', signer: 'www.freetsa.org', root_name: 'FreeTSA Root CA', root_sha256: 'a6379e7cecc05faa3cbf' }),
    'Head 5: signed at 2026-11-07T21:32:18Z by www.freetsa.org, root FreeTSA Root CA (a6379e7cecc05faa).');
  assert.deepEqual(timeLines(T({ state: 'not_verified', text: 'No timestamp token in this file passed its check.', tokens: [tok(1, 'expired')] }), 3),
    ['No timestamp token in this file passed its check.', 'Head 1: this timestamp was signed with a certificate that was not valid at that time (expired).']);
  assert.deepEqual(timeLines(T({ state: 'older_head', text: 'Attempts 1 to 2 signed at T. Attempt 3 has no checked proof in this file.', tokens: [] }), 3),
    ['Attempts 1 to 2 signed at T. Attempt 3 has no checked proof in this file.', 'Revocation is not checked.']);
  const B = (b) => ({ time: { state: 'no_proof' }, bitcoin: { checked_against: null, ...b } });
  assert.deepEqual(bitcoinLines(B({ state: 'no_proof', text: 'No OpenTimestamps proof in this file.' }), 3), ['No OpenTimestamps proof in this file.']);
  // Offline a changed byte in a proof can stay unseen, so the first line never sounds like a result.
  const text = 'The OpenTimestamps proof in this file was not checked, and a change in it would not show here.';
  assert.deepEqual(bitcoinLines(B({ state: 'pending', text, items: [] }), 3), [text, 'The proof on head 3 is waiting for a Bitcoin block. A newer copy of this file may include it.']);
  assert.deepEqual(bitcoinLines(B({ state: 'not_anchored', text, items: [] }), 3), [text, 'Head 3 has no Bitcoin proof.']);
  assert.deepEqual(bitcoinLines(B({ state: 'insufficient_chain', checked_against: 'online', items: [{ seq: 3 }] }), 3),
    ['The proof on head 3 names a block the servers do not have yet.', DIFFICULTY_LINE]);
  assert.deepEqual(bitcoinLines(B({ state: 'pending', checked_against: 'online', items: [], summary: { observed_at: 'X', tip_heights: [1, 2] } }), 3),
    ['The proof on head 3 is waiting for a Bitcoin block. A newer copy of this file may include it.', 'Observed at X. Tip heights: 1 and 2.', DIFFICULTY_LINE]);
  assert.equal(DIFFICULTY_LINE, 'Difficulty table: built 2026-11-07T21:57:45Z, up to height 971712, file SHA-256 f1befb1f8be1dda7.');
});
