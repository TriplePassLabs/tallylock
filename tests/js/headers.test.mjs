// The online Bitcoin check (spec 1B part 4) with injected fetch, sleep and clock: no network.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { observe, ranges, requestPlan, compactTarget, difficulty, PROVIDERS, OnlineError } from '../../web/verify/headers.js';
import { DIFFICULTY } from '../../web/verify/difficulty.js';
import { render as renderDifficulty, OUT as DIFF_OUT, SRC as DIFF_SRC } from './gen/make_difficulty.mjs';
import { bare } from './gen/make_sw.mjs';
import { sha256 } from '../../web/verify/ots-hash.js';
import { fakeNet } from './helpers/fake_net.mjs';

const [B, M] = PROVIDERS;
// Bitcoin mainnet headers 0 to 3, checked against their well-known block hashes below.
const REAL = [
  '0100000000000000000000000000000000000000000000000000000000000000000000003ba3edfd7a7b12b27ac72c3e67768f617fc81bc3888a51323a9fb8aa4b1e5e4a29ab5f49ffff001d1dac2b7c',
  '010000006fe28c0ab6f1b372c1a6a246ae63f74f931e8365e15a089c68d6190000000000982051fd1e4ba744bbbe680e1fee14677ba1a3c3540bf7b1cdb606e857233e0e61bc6649ffff001d01e36299',
  '010000004860eb18bf1b1620e37e9490fc8a427514416fd75159ab86688e9a8300000000d5fdcc541e25de1c7a5addedf24858b8bb665c9f36ef744ee42c316022c90f9bb0bc6649ffff001d08d2bd61',
  '01000000bddd99ccfda39da1b108ce1a5d70038d0a967bacb68b6b63065f626a0000000044f672226090d85db9a9f2fbfe5f0f9609b387af7be5b7fbb7a1767c831c9e995dbe6649ffff001d05e0ed6d',
];
const blockHash = (hex) => Buffer.from(sha256(sha256(Uint8Array.from(Buffer.from(hex, 'hex'))))).reverse().toString('hex');
const HASHES = REAL.map(blockHash);

// Replies for heights over the real headers 0..3. edit(replies) may change any list.
function scenario({ heights = [0], bot = 2, tips = [3, 3], headers = REAL, edit } = {}) {
  const hashes = headers.map(blockHash);
  const r = {};
  const add = (url, reply) => { (r[url] ??= []).push(reply); };
  const tip = Math.min(...tips);
  const rs = ranges(heights, bot, tip);
  PROVIDERS.forEach((p, i) => {
    add(`${p}/blocks/tip/height`, { status: 200, body: String(tips[i]) });
    add(`${p}/blocks/tip/hash`, { status: 200, body: (i ? 'b' : 'a').repeat(64) });
  });
  for (const p of PROVIDERS) for (const x of rs) for (const h of [x.start, x.top]) add(`${p}/block-height/${h}`, { status: 200, body: hashes[h] });
  for (const x of rs) for (let h = x.top; h >= x.start; h--) add(`${B}/block/${hashes[h]}/header`, { status: 200, body: headers[h] });
  if (edit) edit(r, hashes);
  return r;
}

async function run(replies, heights = [0], bot = 2, extra = {}) {
  const net = fakeNet(replies);
  try {
    const out = await observe(heights, net.deps, { blocksOnTop: bot, ...extra });
    return { ok: true, ...out, net };
  } catch (e) {
    if (!(e instanceof OnlineError)) throw e;
    return { ok: false, kind: e.kind, code: e.code, message: e.message, net };
  }
}

test('the four real headers hash to the known mainnet block hashes', () => {
  assert.deepEqual(HASHES, [
    '000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f',
    '00000000839a8e6886ab5951d76f411475428afc90947ee320161bbf18eb6048',
    '000000006a625f06636b8bb6ac7b960a8d03705d1ace08b1a19da3fdcc99ddbd',
    '0000000082b5015589a3fdf2d4baff403e6f0be035a5d9742c1cae6295464449',
  ]);
});

test('difficulty.js regenerates byte for byte and matches the JSON table', () => {
  assert.equal(bare(readFileSync(DIFF_OUT, 'utf8')), renderDifficulty());
  const raw = readFileSync(DIFF_SRC);
  assert.deepEqual(DIFFICULTY.bits, JSON.parse(raw).bits);
  assert.equal(DIFFICULTY.source_sha256, createHash('sha256').update(raw).digest('hex'));
  assert.equal(DIFFICULTY.source_sha256, 'f1befb1f8be1dda7beaeb52c0338bf17f54d0e7245a4779471a2a1da1eeb5d51');
  assert.equal(raw.length, 5300);
  assert.equal(DIFFICULTY.bits.length, 483);
  assert.equal(DIFFICULTY.last_height, 971712);
  assert.equal(DIFFICULTY.built_at, '2026-11-07T21:57:45Z');
});

test('accepted: exact request sequence, fetch options and summary', async () => {
  const r = await run(scenario());
  assert.equal(r.ok, true);
  assert.deepEqual(r.net.requests, [
    `${B}/blocks/tip/height`, `${B}/blocks/tip/hash`, `${M}/blocks/tip/height`, `${M}/blocks/tip/hash`,
    `${B}/block-height/0`, `${B}/block-height/2`, `${M}/block-height/0`, `${M}/block-height/2`,
    `${B}/block/${HASHES[2]}/header`, `${B}/block/${HASHES[1]}/header`, `${B}/block/${HASHES[0]}/header`,
  ]);
  const o = r.net.lastOptions;
  assert.deepEqual({ ...o, signal: undefined }, {
    method: 'GET', mode: 'cors', credentials: 'omit', cache: 'no-store', redirect: 'manual',
    referrerPolicy: 'no-referrer', headers: { Accept: 'text/plain' }, signal: undefined,
  });
  assert.ok(o.signal instanceof AbortSignal);
  assert.deepEqual(r.summary, {
    state: 'checked', providers: PROVIDERS, observed_at: '2026-12-16T12:00:00Z', tip: { height: 3, hash: 'a'.repeat(64) },
    tip_heights: [3, 3], headers_checked: 3, proof_of_work: 'checked', links: 'checked', blocks_on_top: { 0: 2 },
    providers_agreed: true, consensus: 'full consensus not validated',
  });
  const g = r.view.get(0);
  assert.equal(g.hash, HASHES[0]);
  assert.equal(g.confirmations, 4);
  assert.equal(g.time, 1231006505); // the header nTime, as Python's CachedBlock.time
  assert.equal(Buffer.from(g.merkle).toString('hex'), '3ba3edfd7a7b12b27ac72c3e67768f617fc81bc3888a51323a9fb8aa4b1e5e4a');
  assert.equal(r.count, 11);
});

test('start equal to top sends the boundary request twice; tips one apart are accepted', async () => {
  const r = await run(scenario({ heights: [3], bot: 2, tips: [3, 4] }), [3], 2);
  assert.equal(r.ok, true);
  assert.deepEqual(r.net.requests.slice(4, 8), [`${B}/block-height/3`, `${B}/block-height/3`, `${M}/block-height/3`, `${M}/block-height/3`]);
  assert.equal(r.view.get(3).confirmations, 1);
  assert.deepEqual(r.summary.blocks_on_top, { 3: 0 });
  // A height above the lower tip makes no request.
  const above = await run(scenario({ heights: [0, 9], tips: [3, 3] }), [0, 9]);
  assert.equal(above.ok, true);
  assert.equal(above.view.has(9), false);
});

test('rejections: tips apart, disagreement, header mismatch', async () => {
  const kindOf = async (opts, heights = opts.heights ?? [0]) => {
    const r = await run(scenario(opts), heights);
    return [r.kind, r.code];
  };
  assert.deepEqual(await kindOf({ tips: [3, 5] }), ['tips_apart', 3]);
  assert.deepEqual(await kindOf({ edit: (r) => { r[`${M}/block-height/2`][0].body = 'c'.repeat(64); } }), ['disagree', 3]);
  assert.deepEqual(await kindOf({ edit: (r) => { r[`${B}/block-height/0`][0].body = 'c'.repeat(64); } }), ['disagree', 3]);
  assert.deepEqual(await kindOf({ edit: (r, h) => {
    const x = r[`${B}/block/${h[1]}/header`][0];
    x.body = x.body.slice(0, 152) + '00000000';
  } }), ['header_mismatch', 2]);
});

test('work, difficulty and the table rules', async () => {
  // A forged chain: links hold, the table difficulty is used, the work does not.
  const forge = (bitsHex) => {
    const out = [];
    let prev = '00'.repeat(32);
    for (let i = 0; i < 3; i++) {
      const h = `01000000${prev}${'11'.repeat(32)}29ab5f49${bitsHex}${(i + 7).toString(16).padStart(8, '0')}`;
      out.push(h);
      prev = Buffer.from(blockHash(h), 'hex').reverse().toString('hex');
    }
    return out;
  };
  const work = await run(scenario({ headers: forge('ffff001d') }));
  assert.deepEqual([work.kind, work.code, work.message], ['work', 2, 'header at height 0 does not meet its proof-of-work target']);
  const diff = await run(scenario({ headers: forge('ffff0f1d') }));
  assert.deepEqual([diff.kind, diff.code], ['difficulty', 2]);
  // The rule itself, with a test-only table of one period.
  const table = [0x1d00ffff];
  const why = (fn) => { try { fn(); } catch (e) { return [e.kind, e.code, e.message]; } return 'ok'; };
  assert.deepEqual(why(() => difficulty(2016 * 27, 0x1d00ffff, new Map(), table)), ['table_too_old', 4, 'difficulty table too old, update TallyLock']);
  assert.equal(why(() => difficulty(2016 * 26, 0x1d00ffff, new Map(), table)), 'ok');
  const known = new Map();
  assert.equal(why(() => difficulty(2016, 0x1c3fffc0, known, table)), 'ok'); // four times harder: allowed
  assert.equal(known.get(1), 0x1c3fffc0);
  assert.deepEqual(why(() => difficulty(2017, 0x1c7fff80, known, table))[0], 'difficulty'); // mid-period change
  assert.equal(why(() => difficulty(2018, 0x1c3fffc0, known, table)), 'ok');
  assert.match(why(() => difficulty(2016, 0x1c3fff00, new Map(), table))[2], /more than the consensus limit/);
  assert.match(why(() => difficulty(2016, 0x1e00ffff, new Map(), table))[2], /more than the consensus limit|too easy/);
  assert.match(why(() => difficulty(2016 * 2, 0x1d0ffff0, new Map(), [0x1d00ffff]))[2], /too easy/);
  assert.match(why(() => difficulty(0, 0x1d00fffe, new Map(), table))[2], /does not use the known difficulty for its period/);
  assert.equal(compactTarget(0x1d00ffff), 0xffffn << 208n);
  assert.equal(compactTarget(0x01003456), 0n);
  assert.equal(compactTarget(0x04923456), 0n);
  assert.equal(compactTarget(0x05009234), 0x92340000n);
});

test('reply handling: statuses, retries, sizes, patterns, deadline', async () => {
  const tipUrl = `${B}/blocks/tip/height`;
  const first = (replies) => scenario({ edit: (r) => { r[tipUrl] = replies; } });
  const k = async (replies) => {
    const r = await run(first(replies));
    return r.ok ? ['ok', r.net.sleeps] : [r.kind, r.code, r.message];
  };
  assert.deepEqual(await k([{ status: 404, body: '' }]), ['http_status', 5, `${B} returned HTTP 404`]);
  assert.deepEqual(await k([{ status: 301, body: '' }]), ['http_status', 5, `${B} returned HTTP 301`]);
  assert.deepEqual(await k([{ type: 'opaqueredirect' }]), ['http_status', 5, `${B} returned a redirect`]);
  assert.deepEqual(await k([{ status: 429, body: '' }, { status: 429, body: '' }, { status: 200, body: '3' }]), ['ok', [1000, 2000]]);
  assert.deepEqual(await k([{ status: 500 }, { status: 503 }, { status: 500 }]), ['still_failing', 5, `${B} is still failing after 3 attempts`]);
  assert.deepEqual(await k(['network_error', 'network_error', 'network_error']), ['still_failing', 5, `${B} is still failing after 3 attempts`]);
  // The last answer decides the words. The kind stays.
  const [busy, down] = [{ status: 429, body: '' }, { status: 500 }];
  assert.deepEqual(await k([busy, busy, busy]), ['still_failing', 5, `${B} limits how often you may ask, and refused. Try again later.`]);
  assert.deepEqual(await k([down, 'network_error', busy]), ['still_failing', 5, `${B} limits how often you may ask, and refused. Try again later.`]);
  for (const last of [down, { status: 403 }, 'network_error']) assert.deepEqual(await k([busy, busy, last]), ['still_failing', 5, `${B} is still failing after 3 attempts`]);
  assert.deepEqual(await k([{ status: 200, body: '1'.repeat(257) }]), ['unreadable', 5, `${B} sent a reply that could not be read`]);
  assert.deepEqual(await k([{ status: 200, body: `3${' '.repeat(255)}` }]), ['ok', []]);
  assert.deepEqual(await k([{ status: 200, body: 'abc' }]), ['malformed_reply', 5, `${B} sent a malformed reply`]);
  assert.deepEqual(await k([{ status: 200, body: '03' }]), ['malformed_reply', 5, `${B} sent a malformed reply`]);
  assert.deepEqual(await k([{ status: 200, body: ' \t\n3\r\n' }]), ['ok', []]);
  assert.deepEqual(await k([{ status: 429, body: '', retry_after: 200 }]), ['wait_too_long', 5, `${B} asked to wait past the 120 second limit`]);
  assert.deepEqual(await k([{ status: 429, body: '', retry_after: 5 }, { status: 200, body: '3' }]), ['ok', [5000]]);
  assert.deepEqual(await k([{ status: 200, body: '3', delay_ms: 121000 }]), ['deadline', 5, 'provider requests passed the 120 second limit']);
  const tooBig = await run(first([{ status: 200, body: '3' }]), [0], 2);
  assert.equal(tooBig.ok, true);
  assert.deepEqual(await k([{ status: 200, body: '99999999999999999' }]), ['malformed_reply', 5, `${B} sent a malformed reply`]);
});

test('a tip above 2^53 - 1 is invalid_tip', async () => {
  const r = await run(scenario({ tips: [3, 3], edit: (x) => { x[`${M}/blocks/tip/height`][0].body = '9999999999999999'; } }));
  assert.deepEqual([r.kind, r.code], ['invalid_tip', 2]);
});

test('Stop aborts the pending request', async () => {
  const ctrl = new AbortController();
  const deps = {
    clock: () => 0, now: () => 'x', sleep: async () => {}, signal: ctrl.signal,
    fetch: (url, opts) => new Promise((_, reject) => opts.signal.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))),
  };
  const p = observe([0], deps);
  ctrl.abort();
  await assert.rejects(p, (e) => e.name === 'AbortError');
});

test('ranges and the request plan (4.1, 4.3)', () => {
  assert.deepEqual(ranges([5, 1, 1, 3], 2, 100), [{ start: 1, top: 7 }]);
  assert.deepEqual(ranges([1, 10], 2, 100), [{ start: 1, top: 3 }, { start: 10, top: 12 }]);
  assert.deepEqual(ranges([1, 4], 2, 100), [{ start: 1, top: 6 }]);
  assert.deepEqual(ranges([1, 50], 2, 40), [{ start: 1, top: 3 }]);
  assert.deepEqual(requestPlan([975020, 975023, 975026]), { ranges: 1, headers: 107, requests: 115 });
  assert.deepEqual(requestPlan([1, 200, 400]), { ranges: 3, headers: 303, requests: 319 });
  assert.equal(requestPlan([1, 200, 400, 600]).headers, 404);
});
