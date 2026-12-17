// Readers for the shared proof vector files (tests/vectors/*/README.md), used by the vector
// tests and the differential fuzz.

import { readFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';
import { verifyToken, newBudget } from '../../../web/verify/rfc3161.js';
import { framePass, evaluate, inspect, verifyEvidence } from '../../../web/verify/ots.js';
import { ProofError } from '../../../web/verify/der.js';

export const hexBytes = (s) => Uint8Array.from(Buffer.from(s.trim(), 'hex'));

// roots/ROOTS holds the count N, the roots are roots/1.der to roots/N.der in that order. No
// roots/ folder: undefined, meaning the pinned roots.
export function rootsOverride(dir) {
  const d = join(dir, 'roots');
  if (!existsSync(d)) return undefined;
  const n = Number(readFileSync(join(d, 'ROOTS'), 'utf8').trim());
  return Array.from({ length: n }, (_, i) => ({ name: null, der: new Uint8Array(readFileSync(join(d, `${i + 1}.der`))) }));
}

// proof.ots, or proof.recipe.json {prefix, unit, count, suffix} for proofs too large to commit.
export function proofBytes(dir) {
  if (existsSync(join(dir, 'proof.ots'))) return new Uint8Array(readFileSync(join(dir, 'proof.ots')));
  const r = JSON.parse(readFileSync(join(dir, 'proof.recipe.json'), 'utf8'));
  const [prefix, unit, suffix] = [r.prefix, r.unit, r.suffix].map(hexBytes);
  const out = new Uint8Array(prefix.length + unit.length * r.count + suffix.length);
  out.set(prefix);
  for (let i = 0; i < r.count; i++) out.set(unit, prefix.length + i * unit.length);
  out.set(suffix, prefix.length + unit.length * r.count);
  return out;
}

// A prove.chain.v1 header cache as the view ots.verifyEvidence takes (chain.prepare in Python):
// height -> {height, hash, header, confirmations, time (nTime), merkle}.
export function chainView(cache) {
  const view = new Map();
  for (const [h, b] of Object.entries(cache.blocks)) {
    const header = hexBytes(b.header);
    const time = new DataView(header.buffer, header.byteOffset, 80).getUint32(68, true);
    view.set(Number(h), { height: Number(h), hash: b.hash, header, confirmations: b.confirmations, time, merkle: header.slice(36, 68) });
  }
  return view;
}

// One token as rfc3161/README.md's expected.json shows it, with a fresh signature budget.
export async function tokenResult(bytes, digest, roots) {
  try {
    const r = await verifyToken(bytes, digest, roots, newBudget());
    return { ok: true, kind: null, time: r.time, tsa: r.tsa, policy: r.policy, serial: r.serial, root_sha256: r.root_sha256 };
  } catch (e) {
    if (!(e instanceof ProofError)) throw e;
    return { ok: false, kind: e.kind, time: null, tsa: null, policy: null, serial: null, root_sha256: null };
  }
}

// One proof as ots/README.md's expected.json shows it: inspect, and verify against view or nothing.
export function proofResult(bytes, digest, view = null) {
  const outcome = (fn) => {
    try {
      return fn();
    } catch (e) {
      if (!(e instanceof ProofError)) throw e;
      return { kind: e.kind, code: { unsupported: 4, no_witness: 4 }[e.kind] ?? 2 };
    }
  };
  return {
    inspect: outcome(() => inspect(bytes, digest)),
    verify: outcome(() => verifyEvidence(evaluate(framePass(bytes, digest)), view)),
  };
}
