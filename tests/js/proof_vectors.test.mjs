// Shared proof vectors of spec 1B 8.1: tests/vectors/rfc3161, ots and headers. Each family
// passes vacuously while its folder is absent (the Python generators write them).

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { verifyToken, newBudget, pinnedRoots } from '../../web/verify/rfc3161.js';
import { framePass, evaluate, inspect, verifyEvidence } from '../../web/verify/ots.js';
import { observe, OnlineError } from '../../web/verify/headers.js';
import { ProofError } from '../../web/verify/der.js';
import { rootsOverride } from './vectors.test.mjs';
import { fakeNet } from './helpers/fake_net.mjs';

const VEC = join(dirname(fileURLToPath(import.meta.url)), '..', 'vectors');
const cases = (family) => {
  const d = join(VEC, family);
  return existsSync(d) ? readdirSync(d).filter((x) => statSync(join(d, x)).isDirectory()).sort().map((x) => [x, join(d, x)]) : [];
};
const json = (f) => JSON.parse(readFileSync(f, 'utf8'));
const hexBytes = (s) => Uint8Array.from(Buffer.from(s.trim(), 'hex'));
const compare = (got, want, label) => {
  for (const k of Object.keys(want)) assert.deepEqual(got[k] ?? null, want[k], `${label}: ${k}`);
};

for (const [name, dir] of cases('rfc3161')) {
  test(`rfc3161 vector ${name}`, async () => {
    const want = json(join(dir, 'expected.json'));
    const roots = rootsOverride(dir) ?? (await pinnedRoots());
    let got;
    try {
      const r = await verifyToken(new Uint8Array(readFileSync(join(dir, 'reply.tsr'))), hexBytes(readFileSync(join(dir, 'digest.hex'), 'utf8')), roots, newBudget());
      got = { ok: true, kind: null, ...r };
    } catch (e) {
      if (!(e instanceof ProofError)) throw e;
      got = { ok: false, kind: e.kind };
    }
    compare(got, want, name);
  });
}

for (const [name, dir] of cases('ots')) {
  test(`ots vector ${name}`, (t) => {
    const want = json(join(dir, 'expected.json'));
    const bytes = new Uint8Array(readFileSync(join(dir, 'proof.ots')));
    const digest = hexBytes(readFileSync(join(dir, 'digest.hex'), 'utf8'));
    const outcome = (fn) => {
      try {
        return fn();
      } catch (e) {
        if (!(e instanceof ProofError)) throw e;
        return { kind: e.kind, code: { unsupported: 4, no_witness: 4 }[e.kind] ?? 2 };
      }
    };
    compare({ inspect: outcome(() => inspect(bytes, digest)) }, { inspect: want.inspect }, name);
    if (existsSync(join(dir, 'chain.json'))) {
      t.diagnostic(`${name}: chain.json view not mapped yet; verify compared offline only when no chain is given`);
      return;
    }
    const v = outcome(() => {
      const r = verifyEvidence(evaluate(framePass(bytes, digest)), null);
      return { state: r.state, height: r.height, confirmations: r.confirmations };
    });
    if (want.verify && want.verify.kind) compare(v, want.verify, name);
    else if (want.verify) assert.equal(v.state, want.verify.state, name);
  });
}

for (const [name, dir] of cases('headers')) {
  test(`headers vector ${name}`, async () => {
    const want = json(join(dir, 'expected.json'));
    const req = json(join(dir, 'request.json'));
    const net = fakeNet(json(join(dir, 'replies.json')), { now: req.now });
    let got;
    try {
      const r = await observe(req.heights, net.deps, { blocksOnTop: req.blocks_on_top });
      got = { ok: true, kind: null, code: 0, summary: r.summary };
    } catch (e) {
      if (!(e instanceof OnlineError)) throw e;
      got = { ok: false, kind: e.kind, code: e.code, summary: null };
    }
    got.requests = net.requests;
    compare(got, want, name);
  });
}

test('proof vector families summary', (t) => {
  const msg = ['rfc3161', 'ots', 'headers'].map((f) => `${f}: ${cases(f).length}`).join(', ');
  t.diagnostic(`proof vectors found: ${msg}`);
  console.log(`proof vectors found: ${msg}`);
});
