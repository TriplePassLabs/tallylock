// Shared proof vectors of spec 1B 8.1: tests/vectors/rfc3161, ots and headers, in the formats of
// each folder's README.md. Every expected.json field is compared. Each family passes vacuously
// while its folder is absent (the Python generators write them).

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { pinnedRoots } from '../../web/verify/rfc3161.js';
import { observeOnline, check, compactTarget, OnlineError } from '../../web/verify/headers.js';
import { fakeNet } from './helpers/fake_net.mjs';
import { rootsOverride, proofBytes, chainView, hexBytes, tokenResult, proofResult } from './helpers/vector_io.mjs';

const VEC = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors');
const cases = (family) => {
  const d = join(VEC, family);
  return existsSync(d) ? readdirSync(d).filter((x) => statSync(join(d, x)).isDirectory()).sort().map((x) => [x, join(d, x)]) : [];
};
const json = (f) => JSON.parse(readFileSync(f, 'utf8'));
const readHex = (f) => hexBytes(readFileSync(f, 'utf8'));
const compare = (got, want, label) => {
  for (const k of Object.keys(want)) assert.deepEqual(got[k], want[k], `${label}: ${k}`);
};

for (const [name, dir] of cases('rfc3161')) {
  test(`rfc3161 vector ${name}`, async () => {
    const roots = rootsOverride(dir) ?? (await pinnedRoots());
    const got = await tokenResult(new Uint8Array(readFileSync(join(dir, 'reply.tsr'))), readHex(join(dir, 'digest.hex')), roots);
    compare(got, json(join(dir, 'expected.json')), name);
  });
}

for (const [name, dir] of cases('ots')) {
  test(`ots vector ${name}`, () => {
    const view = existsSync(join(dir, 'chain.json')) ? chainView(json(join(dir, 'chain.json'))) : null;
    const got = proofResult(proofBytes(dir), readHex(join(dir, 'digest.hex')), view);
    compare(got, json(join(dir, 'expected.json')), name);
  });
}

// One provider case (headers/README.md): saved evidence checked, or the replies served in order
// through the receipt-level online check; times in seconds as Python reports them.
async function providerResult(req, replies, evidence) {
  const net = fakeNet(replies ?? {}, { now: req.now });
  const opts = {};
  if (req.difficulty) opts.table = req.difficulty;
  if (req.pow_limit_bits !== undefined) opts.powLimit = compactTarget(req.pow_limit_bits);
  let got;
  try {
    const r = evidence ? check(evidence, opts) : await observeOnline(req.heights, net.deps, { ...opts, blocksOnTop: req.blocks_on_top });
    got = { ok: true, kind: null, code: 0, summary: r.summary };
  } catch (e) {
    if (!(e instanceof OnlineError)) throw e;
    got = { ok: false, kind: e.kind, code: e.code, summary: null };
  }
  assert.deepEqual(net.unexpected, [], 'requests with no recorded reply');
  return { ...got, requests: net.requests, sleeps: net.sleeps.map((ms) => ms / 1000) };
}

for (const [name, dir] of cases('headers')) {
  test(`headers vector ${name}`, async () => {
    const want = json(join(dir, 'expected.json'));
    const req = json(join(dir, 'request.json'));
    const evidence = existsSync(join(dir, 'evidence.json')) ? json(join(dir, 'evidence.json')) : null;
    const replies = evidence ? null : json(join(dir, 'replies.json'));
    if (want.without_retry_after) {
      // The page cannot read Retry-After cross-origin (Open question 13): compare the result without it.
      const plain = Object.fromEntries(Object.entries(replies).map(([u, list]) => [u, list.map((r) => ({ ...r, retry_after: null }))]));
      compare(await providerResult(req, plain, null), want.without_retry_after, name);
      return;
    }
    compare(await providerResult(req, replies, evidence), want, name);
  });
}

test('proof vector families summary', (t) => {
  const msg = ['rfc3161', 'ots', 'headers'].map((f) => `${f}: ${cases(f).length}`).join(', ');
  t.diagnostic(`proof vectors found: ${msg}`);
  console.log(`proof vectors found: ${msg}`);
});
