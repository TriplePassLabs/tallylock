// The online Bitcoin header check, spec 1B part 4: requests (4.2), ranges (4.3) and
// acceptance (4.4) against the bundled difficulty table (4.5). The fetch, sleep, clock and
// now functions are injected, so tests run with no network and no real waiting.

import { sha256 } from './ots-hash.js';
import { toHex } from './sha256.js';
import { DIFFICULTY } from './difficulty.js';

export const PROVIDERS = ['https://blockstream.info/api', 'https://mempool.space/api'];
export const ONLINE = { blocksOnTop: 100, deadline: 120000, timeout: 10000, reply: 256, maxHeights: 16, maxHeaders: 303 };

const TIP = /^(0|[1-9][0-9]{0,15})$/;
const HASH = /^[0-9a-f]{64}$/;
const HEADER = /^[0-9a-f]{160}$/;
const SPACE = /^[ \t\n\v\f\r]+|[ \t\n\v\f\r]+$/g;

export class OnlineError extends Error {
  constructor(kind, code, message) {
    super(message);
    Object.assign(this, { kind, code });
  }
}

const fail = (kind, code, message) => {
  throw new OnlineError(kind, code, message);
};

// 4.3: ranges over the sorted unique heights at or below tip.
export function ranges(heights, blocksOnTop, tip) {
  const out = [];
  for (const h of [...new Set(heights)].sort((a, b) => a - b)) {
    if (h > tip) continue;
    const top = Math.min(h + blocksOnTop, tip);
    const prev = out[out.length - 1];
    if (prev && h <= prev.top + 1) prev.top = Math.max(prev.top, top);
    else out.push({ start: h, top });
  }
  return out;
}

// 4.1: header count and request count before sending, with no tip.
export function requestPlan(heights, blocksOnTop = ONLINE.blocksOnTop) {
  const rs = ranges(heights, blocksOnTop, Infinity);
  const headers = rs.reduce((n, r) => n + r.top - r.start + 1, 0);
  return { ranges: rs.length, headers, requests: 2 * PROVIDERS.length * (1 + rs.length) + headers };
}

const hexBytes = (s) => Uint8Array.from(s.match(/../g), (x) => parseInt(x, 16));
const reversedHex = (b) => toHex(b.slice().reverse());
const dsha = (b) => sha256(sha256(b));
const leInt = (b) => BigInt(`0x${reversedHex(b) || '0'}`);

export function compactTarget(bits) {
  const size = bits >>> 24;
  const word = BigInt(bits & 0x007fffff);
  if (bits & 0x00800000 && word !== 0n) return 0n;
  return size <= 3 ? word >> BigInt(8 * (3 - size)) : word << BigInt(8 * (size - 3));
}

async function readBody(res, provider) {
  const unreadable = () => fail('unreadable', 5, `${provider} sent a reply that could not be read`);
  const cl = res.headers && res.headers.get ? res.headers.get('content-length') : null;
  if (cl !== null && /^\s*[0-9]+\s*$/.test(cl) && Number(cl) > ONLINE.reply) unreadable();
  const got = [];
  if (res.body && res.body.getReader) {
    const reader = res.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      for (const x of value) got.push(x);
      if (got.length > ONLINE.reply) {
        reader.cancel().catch(() => {});
        unreadable();
      }
    }
  } else got.push(...new Uint8Array(await res.arrayBuffer()));
  if (got.length > ONLINE.reply) unreadable();
  return String.fromCharCode(...got);
}

function retryAfter(res, now) {
  const v = res && res.headers && res.headers.get ? res.headers.get('retry-after') : null;
  if (v === null || v === undefined) return 0;
  if (/^\s*[0-9]+\s*$/.test(v)) return Number(v) * 1000;
  const t = Date.parse(v);
  return Number.isNaN(t) ? 0 : t - now;
}

// One request (4.2), with up to three attempts.
async function request(ctx, provider, path, pattern) {
  const url = `${provider}${path}`;
  const { deps } = ctx;
  for (let attempt = 1; ; attempt++) {
    if (deps.signal) deps.signal.throwIfAborted();
    if (deps.clock() >= ctx.deadline) fail('deadline', 5, 'provider requests passed the 120 second limit');
    const ctrl = new AbortController();
    const stop = () => ctrl.abort();
    if (deps.signal) deps.signal.addEventListener('abort', stop);
    const timer = setTimeout(stop, Math.min(ONLINE.timeout, ctx.deadline - deps.clock()));
    let res = null;
    let body = null;
    try {
      ctx.count++;
      if (deps.onRequest) deps.onRequest(ctx.count, url);
      res = await deps.fetch(url, {
        method: 'GET', mode: 'cors', credentials: 'omit', cache: 'no-store', redirect: 'manual',
        referrerPolicy: 'no-referrer', headers: { Accept: 'text/plain' }, signal: ctrl.signal,
      });
      if (res.type === 'opaqueredirect') fail('http_status', 5, `${provider} returned a redirect`);
      if (res.status === 200) body = await readBody(res, provider);
    } catch (e) {
      if (e instanceof OnlineError) throw e;
      if (deps.signal && deps.signal.aborted) throw e;
      res = null;
    } finally {
      clearTimeout(timer);
      if (deps.signal) deps.signal.removeEventListener('abort', stop);
    }
    if (body !== null) {
      const text = body.replace(SPACE, '');
      if (!pattern.test(text)) fail('malformed_reply', 5, `${provider} sent a malformed reply`);
      return text;
    }
    if (res && !(res.status === 403 || res.status === 429 || (res.status >= 500 && res.status <= 599))) {
      fail('http_status', 5, `${provider} returned HTTP ${res.status}`);
    }
    if (attempt === 3) fail('still_failing', 5, res?.status === 429 ? `${provider} limits how often you may ask, and refused. Try again later.` : `${provider} is still failing after 3 attempts`);
    const delay = Math.max(attempt === 1 ? 1000 : 2000, retryAfter(res, deps.wall ? deps.wall() : Date.now()));
    if (deps.clock() + delay >= ctx.deadline) fail('wait_too_long', 5, `${provider} asked to wait past the 120 second limit`);
    await deps.sleep(delay);
  }
}

// 4.4 difficulty rule.
export function difficulty(height, bits, known, table) {
  const period = Math.floor(height / 2016);
  const last = table.length - 1;
  const why = (s) => fail('difficulty', 2, `header at height ${height} ${s}`);
  if (period <= last) {
    if (bits !== table[period]) why('does not use the known difficulty for its period');
    return;
  }
  if (period - last > 26) fail('table_too_old', 4, 'difficulty table too old, update TallyLock');
  if (known.has(period)) {
    if (bits !== known.get(period)) why('changes difficulty inside a retarget period');
    return;
  }
  const below = [...known.keys()].filter((p) => p < period);
  const base = below.length ? Math.max(...below) : last;
  const steps = BigInt(period - base);
  const old = compactTarget(known.has(base) ? known.get(base) : table[last]);
  const neu = compactTarget(bits);
  const f = 4n ** steps;
  if (!(neu <= old * f && neu * f * 2n ** 15n >= old * (2n ** 15n - steps))) why('changes difficulty by more than the consensus limit');
  if (neu > compactTarget(table[last]) * 4n) why('is too easy compared with the known difficulty');
  known.set(period, bits);
}


// 4.2: fetch the evidence object Python builds (headers.py:205-209), then check it (4.4).
// deps: {fetch, sleep, clock, now, wall?, signal?, onRequest?}. Returns {summary, view, count, evidence}.
export async function observe(heights, deps, { blocksOnTop = ONLINE.blocksOnTop, table = DIFFICULTY.bits, powLimit } = {}) {
  const ctx = { deps, deadline: deps.clock() + ONLINE.deadline, count: 0 };
  const sorted = [...new Set(heights)].sort((a, b) => a - b);
  const observedAt = deps.now();
  const tips = [];
  for (const provider of PROVIDERS) {
    const height = await request(ctx, provider, '/blocks/tip/height', TIP);
    // A1, checked as soon as the height is read, before its hash is asked for (headers.py:190).
    if (BigInt(height) > BigInt(Number.MAX_SAFE_INTEGER)) fail('invalid_tip', 2, 'provider evidence has an invalid tip observation');
    tips.push({ provider, height: Number(height), hash: await request(ctx, provider, '/blocks/tip/hash', HASH) });
  }
  const rs = ranges(sorted, blocksOnTop, Math.min(...tips.map((t) => t.height)));
  const answers = {};
  for (const provider of PROVIDERS) {
    answers[provider] = {};
    for (const r of rs) {
      for (const h of [r.start, r.top]) answers[provider][h] = await request(ctx, provider, `/block-height/${h}`, HASH);
    }
  }
  const primary = PROVIDERS[0];
  const segments = [];
  for (const r of rs) {
    let name = answers[primary][r.top];
    const kept = [];
    for (let k = r.top; k >= r.start; k--) {
      const text = await request(ctx, primary, `/block/${name}/header`, HEADER);
      const header = hexBytes(text);
      if (reversedHex(dsha(header)) !== name) fail('header_mismatch', 2, `${primary} returned a header that does not match the requested block`);
      kept.push(text);
      name = reversedHex(header.subarray(4, 36));
    }
    segments.push({ start: r.start, headers: kept.reverse() });
  }
  const evidence = { observed_at: observedAt, providers: PROVIDERS.slice(), heights: sorted, blocks_on_top: blocksOnTop, tips, segments, answers };
  return { ...check(evidence, { table, powLimit }), count: ctx.count, evidence };
}

const POW_LIMIT = 2n ** 224n - 1n;

// 4.4 A1 to A6 over an evidence object (headers.py:240-282). opts.table and opts.powLimit exist
// for vectors only. Returns {summary, view}.
export function check(evidence, { table = DIFFICULTY.bits, powLimit = POW_LIMIT } = {}) {
  const { heights, tips, segments, answers } = evidence;
  const onTopCount = evidence.blocks_on_top;
  if (tips.some((t) => !Number.isSafeInteger(t.height) || t.height < 0)) fail('invalid_tip', 2, 'provider evidence has an invalid tip observation');
  const tip = Math.min(...tips.map((t) => t.height));
  const rs = ranges(heights, onTopCount, tip);
  if (rs.length !== segments.length || rs.some((r, i) => r.start !== segments[i].start
    || r.top - r.start + 1 !== segments[i].headers.length)) fail(null, 2, 'provider evidence segments do not match its heights, blocks on top and tip');
  const known = new Map();
  const view = new Map();
  for (const seg of segments) {
    let below = null;
    seg.headers.forEach((text, k) => {
      const header = hexBytes(text);
      const height = seg.start + k;
      const dv = new DataView(header.buffer, header.byteOffset, 80);
      const bits = dv.getUint32(72, true);
      difficulty(height, bits, known, table);
      const target = compactTarget(bits);
      const hash = dsha(header);
      if (target <= 0n || target > powLimit || leInt(hash) > target) {
        fail('work', 2, `header at height ${height} does not meet its proof-of-work target`);
      }
      if (below !== null && toHex(header.subarray(4, 36)) !== toHex(below)) fail('link', 2, `header at height ${height} does not link to the previous header`);
      below = hash;
      view.set(height, {
        height, hash: reversedHex(hash), header, confirmations: tip - height + 1,
        time: dv.getUint32(68, true), merkle: header.slice(36, 68),
      });
    });
  }
  const expected = new Set(rs.flatMap((r) => [String(r.start), String(r.top)]));
  for (const provider of evidence.providers) {
    const table2 = answers[provider];
    const keys = Object.keys(table2);
    if (keys.length !== expected.size || keys.some((k) => !expected.has(k))) fail(null, 2, `provider evidence lacks answers from ${provider}`);
    for (const h of keys.map(Number).sort((x, y) => x - y)) {
      if (!view.has(h) || view.get(h).hash !== table2[h]) fail('disagree', 3, `providers disagree on the block at height ${h}`);
    }
  }
  const all = tips.map((t) => t.height);
  if (Math.max(...all) - tip > 1) fail('tips_apart', 3, 'provider tips differ by more than one block');
  const low = tips.find((t) => t.height === tip);
  const onTop = {};
  for (const h of heights) if (h <= tip) onTop[h] = Math.min(h + onTopCount, tip) - h;
  return {
    view,
    summary: {
      state: 'checked', providers: evidence.providers.slice(), observed_at: evidence.observed_at, tip: { height: tip, hash: low.hash },
      tip_heights: all, headers_checked: view.size, proof_of_work: 'checked',
      links: 'checked', blocks_on_top: onTop, providers_agreed: true, consensus: 'full consensus not validated',
    },
  };
}

const separate = (heights) => [...new Set(heights)].sort((a, b) => a - b);

// The limit of one check that these separate heights pass, as its kind and words, or null: 16 heights, and
// the 303 headers of 4.1 (ranges with no tip).
const pastLimit = (heights, blocksOnTop) => (heights.length > ONLINE.maxHeights ? ['too_many_heights', 'too many separate blocks to check at once']
  : requestPlan(heights, blocksOnTop).headers > ONLINE.maxHeaders ? ['too_many_headers', TOO_MANY_HEADERS] : null);

// The proofs that one check takes (receipt.py _bitcoin_row): from the newest to the oldest, each whose blocks fit beside
// those already taken. The first that names a block is always taken; if it does not fit alone, observeOnline fails.
// heads: [{seq, heights}] in seq order. Returns the heights to ask for and the seqs left out.
export function takeHeads(heads, blocksOnTop = ONLINE.blocksOnTop) {
  let heights = [];
  const skipped = new Set();
  for (const h of heads.slice().reverse()) {
    const both = separate([...heights, ...h.heights]);
    if (heights.length && pastLimit(both, blocksOnTop)) skipped.add(h.seq);
    else heights = both;
  }
  return { heights, skipped };
}

// The online check of a receipt file (receipt.py observe_online): the limits, then observe. Nothing is sent past a limit.
export async function observeOnline(heights, deps, opts = {}) {
  const sorted = separate(heights);
  const blocksOnTop = opts.blocksOnTop ?? ONLINE.blocksOnTop;
  const past = pastLimit(sorted, blocksOnTop);
  if (past) fail(past[0], 3, past[1]);
  return observe(sorted, deps, { ...opts, blocksOnTop });
}

export const TOO_MANY_HEADERS = 'the proofs name blocks too far apart to check in one run. Check them with `tallylock verify FILE --chain-cache CACHE` (the command does not take `--online` and `--chain-cache` together), or one head at a time.';
export const P_69e684f8 = true; // see version.js
