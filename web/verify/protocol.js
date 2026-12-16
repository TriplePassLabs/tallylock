// Protocol v1 checks used by the receipt-file verifier: the manifest and
// result closed schemas, the inventory path rules and the records binding.
// Each check returns null when it passes or a short field name when it fails.

import { isObj, isInt, isStr, hasExactKeys, parseCanonicalCore } from './canonical.js';
import { utf8Encode } from './strict-json.js';
import { sha256Hex, merkleRoot, toHex } from './sha256.js';

export const DIGEST = /^[0-9a-f]{64}$/;
const NONCE = /^[0-9a-f]{32}$/;
const ID = /^[a-z0-9][a-z0-9_-]{0,63}$/;
const EVENT_LIMIT = 1024 * 1024;

const isDigest = (v) => isStr(v) && DIGEST.test(v);
const isNullableDigest = (v) => v === null || isDigest(v);
const isCounter = (v) => isInt(v) && v >= 0;
const isNullableCounter = (v) => v === null || isCounter(v);
const isId = (v) => isStr(v) && ID.test(v);
const cpLength = (s) => { let n = 0; for (const _ of s) n++; return n; };

export const OUTCOMES = ['completed', 'failed', 'aborted', 'budget_exceeded'];
const PROFILES = ['artifacts-v1', 'trace-v1'];
const SCORERS = ['recorded-only-v1', 'fixture-exact-v1'];
const EVIDENCE = ['self_declared', 'provider_metadata_recorded', 'weight_digest_recorded'];

const MANIFEST_KEYS = ['format', 'nonce', 'name', 'description', 'profile', 'attempts', 'dataset', 'model',
  'harness', 'generation', 'scorer', 'analysis', 'budget', 'stopping_rule', 'metadata'];

export function validateManifest(m) {
  if (!isObj(m) || !hasExactKeys(m, MANIFEST_KEYS)) return 'manifest';
  if (m.format !== 'prove.manifest.v1') return 'format';
  if (!isStr(m.nonce) || !NONCE.test(m.nonce)) return 'nonce';
  if (!isStr(m.name) || cpLength(m.name) < 1 || cpLength(m.name) > 200) return 'name';
  if (!isStr(m.description) || cpLength(m.description) > 4000) return 'description';
  if (!PROFILES.includes(m.profile)) return 'profile';
  if (!Array.isArray(m.attempts) || m.attempts.length < 1) return 'attempts';
  const ids = new Set();
  for (const a of m.attempts) {
    if (!isObj(a) || !hasExactKeys(a, ['id', 'sample_ids']) || !isId(a.id)) return 'attempts';
    if (!Array.isArray(a.sample_ids)) return 'attempts';
    const samples = new Set();
    for (const sid of a.sample_ids) {
      if (!isId(sid) || samples.has(sid)) return 'attempts';
      samples.add(sid);
    }
    if (ids.has(a.id)) return 'attempts';
    ids.add(a.id);
  }
  const d = m.dataset;
  if (!isObj(d) || !hasExactKeys(d, ['name', 'sha256']) || !isStr(d.name) || !isNullableDigest(d.sha256)) return 'dataset';
  const mo = m.model;
  if (!isObj(mo) || !hasExactKeys(mo, ['id', 'evidence', 'sha256']) || !isStr(mo.id) ||
      !EVIDENCE.includes(mo.evidence) || !isNullableDigest(mo.sha256)) return 'model';
  if (mo.evidence === 'weight_digest_recorded' && mo.sha256 === null) return 'model';
  const h = m.harness;
  if (!isObj(h) || !hasExactKeys(h, ['name', 'revision', 'config']) || !isStr(h.name) ||
      !isStr(h.revision) || !isObj(h.config)) return 'harness';
  const g = m.generation;
  if (!isObj(g) || !hasExactKeys(g, ['prompt_sha256', 'parameters']) || !isNullableDigest(g.prompt_sha256) ||
      !isObj(g.parameters)) return 'generation';
  const s = m.scorer;
  if (!isObj(s) || !hasExactKeys(s, ['profile', 'revision']) || !SCORERS.includes(s.profile) || !isStr(s.revision)) return 'scorer';
  const an = m.analysis;
  if (!isObj(an) || !hasExactKeys(an, ['revision', 'plan_sha256']) || !isStr(an.revision) ||
      !isNullableDigest(an.plan_sha256)) return 'analysis';
  const b = m.budget;
  if (!isObj(b) || !hasExactKeys(b, ['max_calls', 'max_input_tokens', 'max_output_tokens']) ||
      !isNullableCounter(b.max_calls) || !isNullableCounter(b.max_input_tokens) ||
      !isNullableCounter(b.max_output_tokens)) return 'budget';
  if (!isStr(m.stopping_rule)) return 'stopping_rule';
  if (!isObj(m.metadata)) return 'metadata';
  // Protocol constraints beyond the JSON schema.
  for (const a of m.attempts) {
    if (m.profile === 'artifacts-v1' && a.sample_ids.length !== 0) return 'attempts';
    if (m.profile === 'trace-v1' && a.sample_ids.length === 0) return 'attempts';
  }
  if (s.profile === 'fixture-exact-v1' && (m.profile !== 'trace-v1' || d.sha256 === null)) return 'scorer';
  if (m.profile === 'artifacts-v1' && s.profile !== 'recorded-only-v1') return 'scorer';
  return null;
}

// Python str.casefold is not available in JS; upper-then-lower case covers
// the common full foldings (for example U+00DF to "ss").
const fold = (s) => s.normalize('NFC').toUpperCase().toLowerCase().normalize('NFC');
const hasControl = (s) => /[\u0000-\u001f\u007f-\u009f]/.test(s);

export function validInventoryPath(p) {
  if (!isStr(p) || p.length === 0) return false;
  if (p.normalize('NFC') !== p) return false;
  if (utf8Encode(p).length > 1024) return false;
  if (p.includes('\\') || hasControl(p)) return false;
  const parts = p.split('/');
  for (const c of parts) {
    if (c === '' || c === '.' || c === '..') return false;
    if (utf8Encode(c).length > 255) return false;
    if (c.endsWith('.') || c.endsWith(' ')) return false;
    if (/^[A-Za-z]:/.test(c)) return false;
  }
  return true;
}

// Reject case-fold or NFC collisions between paths and their directory prefixes.
function inventoryCollision(paths) {
  const seen = new Map();
  for (const p of paths) {
    const parts = p.split('/');
    for (let i = 1; i <= parts.length; i++) {
      const prefix = parts.slice(0, i).join('/');
      const key = fold(prefix);
      const prior = seen.get(key);
      if (prior === undefined) seen.set(key, prefix);
      else if (prior !== prefix) return true;
    }
  }
  return false;
}

const RESULT_KEYS = ['format', 'registration_id', 'attempt_id', 'profile', 'outcome', 'reason', 'inventory',
  'records', 'resources', 'score', 'metadata'];
const RECORD_KEYS = ['path', 'sha256', 'bytes', 'count', 'tree_algorithm', 'root'];
const RESOURCE_KEYS = ['calls', 'input_tokens', 'output_tokens', 'reasoning_tokens', 'cached_tokens', 'duration_ms'];

export const isAggregate = (a) =>
  isObj(a) && hasExactKeys(a, ['numerator', 'denominator']) && isCounter(a.numerator) &&
  isInt(a.denominator) && a.denominator >= 1;

// Protocol v1 result validation against its manifest (records binding is separate).
export function validateResult(r, manifest, planId) {
  if (!isObj(r) || !hasExactKeys(r, RESULT_KEYS)) return 'result';
  if (r.format !== 'prove.result.v1') return 'format';
  if (!isDigest(r.registration_id) || r.registration_id !== planId) return 'registration_id';
  if (!isId(r.attempt_id) || !manifest.attempts.some((a) => a.id === r.attempt_id)) return 'attempt_id';
  if (!PROFILES.includes(r.profile) || r.profile !== manifest.profile) return 'profile';
  if (!OUTCOMES.includes(r.outcome)) return 'outcome';
  if (r.reason !== null && !isStr(r.reason)) return 'reason';
  if (!isObj(r.inventory)) return 'inventory';
  const paths = Object.keys(r.inventory);
  for (const p of paths) {
    const e = r.inventory[p];
    if (!validInventoryPath(p)) return 'inventory';
    if (!isObj(e) || !hasExactKeys(e, ['sha256', 'bytes', 'media_type', 'role']) || !isDigest(e.sha256) ||
        !isCounter(e.bytes) || !isStr(e.media_type) || !isStr(e.role)) return 'inventory';
  }
  if (inventoryCollision(paths)) return 'inventory';
  const rec = r.records;
  if (!isObj(rec) || !hasExactKeys(rec, RECORD_KEYS) || rec.path !== 'records.jsonl' || !isDigest(rec.sha256) ||
      !isCounter(rec.bytes) || !isCounter(rec.count) || rec.tree_algorithm !== 'rfc9162-sha256' ||
      !isDigest(rec.root)) return 'records';
  const res = r.resources;
  if (!isObj(res) || !hasExactKeys(res, RESOURCE_KEYS)) return 'resources';
  for (const k of RESOURCE_KEYS) if (!isNullableCounter(res[k])) return 'resources';
  if (r.profile === 'trace-v1' && !isCounter(res.calls)) return 'resources';
  if (r.profile === 'artifacts-v1') for (const k of RESOURCE_KEYS) if (res[k] !== null) return 'resources';
  const sc = r.score;
  if (sc !== null) {
    if (!isObj(sc) || !hasExactKeys(sc, ['path', 'sha256', 'bytes', 'profile', 'aggregate']) ||
        !isStr(sc.path) || sc.path.length === 0 || !isDigest(sc.sha256) || !isCounter(sc.bytes) ||
        !SCORERS.includes(sc.profile) || !(sc.aggregate === null || isAggregate(sc.aggregate))) return 'score';
    if (!Object.hasOwn(r.inventory, sc.path)) return 'score';
    const entry = r.inventory[sc.path];
    if (entry.role !== 'score' || entry.sha256 !== sc.sha256 || entry.bytes !== sc.bytes) return 'score';
    if (sc.profile !== manifest.scorer.profile) return 'score';
  }
  if (!isObj(r.metadata)) return 'metadata';
  if (r.profile === 'artifacts-v1') {
    if (r.outcome === 'completed' && paths.length === 0) return 'inventory';
    if (r.outcome !== 'completed' && paths.length === 0 && !(isStr(r.reason) && r.reason.length > 0)) return 'reason';
  }
  return null;
}

const utf8Compare = (a, b) => {
  const x = utf8Encode(a), y = utf8Encode(b);
  const n = Math.min(x.length, y.length);
  for (let i = 0; i < n; i++) if (x[i] !== y[i]) return x[i] - y[i];
  return x.length - y.length;
};

const EVENT_BASE = ['format', 'registration_id', 'attempt_id', 'index', 'kind'];

// Records bind to an artifacts-v1 result: raw SHA256, byte count, record
// count, the RFC 9162 root over canonical leaves, and the generated events.
export async function bindRecords(text, r, planId) {
  const bytes = utf8Encode(text);
  if ((await sha256Hex(bytes)) !== r.records.sha256) return 'records.sha256';
  if (bytes.length !== r.records.bytes) return 'records.bytes';
  const lines = [];
  if (text.length > 0) {
    if (!text.endsWith('\n')) return 'records.text';
    const parts = text.slice(0, -1).split('\n');
    for (const p of parts) lines.push(p);
  }
  if (lines.length !== r.records.count) return 'records.count';
  const leaves = [];
  const events = [];
  for (const line of lines) {
    if (line.length === 0) return 'records.text';
    const core = parseCanonicalCore(line, EVENT_LIMIT);
    if (!core.ok) return 'records.event';
    leaves.push(core.bytes);
    events.push(core.value);
  }
  if (toHex(await merkleRoot(leaves)) !== r.records.root) return 'records.root';
  const paths = Object.keys(r.inventory).sort(utf8Compare);
  if (events.length !== paths.length + 1) return 'records.count';
  for (let i = 0; i < events.length; i++) {
    const ev = events[i];
    if (!isObj(ev) || ev.format !== 'prove.event.v1' || ev.registration_id !== planId ||
        ev.attempt_id !== r.attempt_id || ev.index !== i) return 'records.event';
    if (i < paths.length) {
      const entry = r.inventory[paths[i]];
      if (!hasExactKeys(ev, [...EVENT_BASE, 'path', 'sha256', 'bytes']) || ev.kind !== 'artifact' ||
          ev.path !== paths[i] || ev.sha256 !== entry.sha256 || ev.bytes !== entry.bytes) return 'records.event';
    } else {
      if (!hasExactKeys(ev, [...EVENT_BASE, 'outcome', 'reason']) || ev.kind !== 'attempt_end' ||
          ev.outcome !== r.outcome || ev.reason !== r.reason) return 'records.event';
    }
  }
  return null;
}
