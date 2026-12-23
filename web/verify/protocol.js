// Protocol v1 checks used by the receipt-file verifier: the manifest and
// result closed schemas, the inventory path rules and the records binding.
// Each check returns null when it passes or a short field name when it fails.

import { isObj, isInt, isStr, hasExactKeys, parseCanonicalCore } from './canonical.js';
import { utf8Encode } from './strict-json.js';
import { sha256Hex, merkleRoot, toHex } from './sha256.js';
import { FOLD, UNASSIGNED } from './casefold.js';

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

// The setup that a plan recorded (tallylock.setup.v1), or null. A receipt passes its checks with any setup, so one that breaks the
// rules of that format counts as none.
const SETUP = { dataset: ['name', 'version', 'sha256'], harness: ['name', 'version'], model: ['name', 'revision'] };
export function readSetup(setup) {
  if (!isObj(setup)) return null;
  const text = (v, max) => isStr(v) && v !== '' && cpLength(v) <= max;
  const setting = ([k, v]) => text(k, 64) && (isInt(v) || typeof v === 'boolean' || v === '' || text(v, 256));
  const good = Object.entries(setup).every(([key, v]) => {
    if (key === 'format') return v === 'tallylock.setup.v1';
    if (key === 'prompt_template_sha256') return isDigest(v);
    if (key === 'notes') return text(v, 4096);
    if (key === 'decoding') return isObj(v) && Object.keys(v).length <= 64 && Object.entries(v).every(setting);
    return Object.hasOwn(SETUP, key) && isObj(v) && Object.entries(v).every(([k, x]) => SETUP[key].includes(k) && (k === 'sha256' ? isDigest(x) : text(x, 256)));
  });
  return good ? setup : null;
}
// The digest of the dataset file in it, or null.
export const recordedDataset = (setup) => readSetup(setup)?.dataset?.sha256 ?? null;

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

// Protocol v1 paths follow Python's Unicode data (casefold.js names the version).
// A code point unassigned there never composes or reorders, so NFC runs on the
// assigned stretches between them; that keeps a newer JS Unicode version from
// normalizing characters Python leaves alone.
const isUnassigned = (cp) => {
  let lo = 0, hi = UNASSIGNED.length / 2 - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (cp < UNASSIGNED[2 * mid]) hi = mid - 1;
    else if (cp > UNASSIGNED[2 * mid + 1]) lo = mid + 1;
    else return true;
  }
  return false;
};

export function nfc(s) {
  let out = '', run = '';
  for (const ch of s) {
    if (ch.codePointAt(0) >= 0x378 && isUnassigned(ch.codePointAt(0))) {
      out += run.normalize('NFC') + ch;
      run = '';
    } else run += ch;
  }
  return out + run.normalize('NFC');
}

// unicodedata.normalize("NFC", s.casefold()), with Python's full case folding.
export function fold(s) {
  let out = '';
  for (const ch of s) out += FOLD.get(ch.codePointAt(0)) ?? ch;
  return nfc(out);
}

const hasControl = (s) => /[\u0000-\u001f\u007f-\u009f]/.test(s);

// paths.validate_path: nonempty NFC string of at most 1024 UTF-8 bytes, no leading
// slash, backslash or control; components not empty, ".", "..", ending in "." or
// " ", holding ":", or over 255 bytes.
export function validInventoryPath(p) {
  if (!isStr(p) || p.length === 0) return false;
  if (nfc(p) !== p) return false;
  if (utf8Encode(p).length > 1024) return false;
  if (p.includes('\\') || hasControl(p)) return false;
  const parts = p.split('/');
  for (const c of parts) {
    if (c === '' || c === '.' || c === '..') return false;
    if (utf8Encode(c).length > 255) return false;
    if (c.endsWith('.') || c.endsWith(' ')) return false;
    if (c.includes(':')) return false;
  }
  return true;
}

// paths.validate_paths: every path and directory prefix, folded, may repeat only
// with the same spelling and only as a directory, never where a file ends.
function inventoryCollision(paths) {
  const seen = new Map();
  for (const p of paths) {
    const parts = p.split('/');
    for (let i = 1; i <= parts.length; i++) {
      const prefix = parts.slice(0, i).join('/');
      const isFile = i === parts.length;
      const key = fold(prefix);
      const prior = seen.get(key);
      if (prior === undefined) seen.set(key, { prefix, isFile });
      else if (prior.prefix !== prefix || prior.isFile || isFile) return true;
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
  // schema._outcome: completed has a null reason; any other outcome a nonempty one.
  if (r.outcome === 'completed' ? r.reason !== null : !(isStr(r.reason) && r.reason.length > 0)) return 'reason';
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
  if (r.profile === 'artifacts-v1' && rec.count !== paths.length + 1) return 'records';
  if (r.outcome === 'completed' && rec.count === 0) return 'records';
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
    if (paths.filter((p) => r.inventory[p].role === 'score').length !== 1) return 'score';
    if (sc.profile !== manifest.scorer.profile) return 'score';
  }
  if (!isObj(r.metadata)) return 'metadata';
  if (r.profile === 'artifacts-v1' && r.outcome === 'completed' && paths.length === 0) return 'inventory';
  return null;
}

export const utf8Compare = (a, b) => {
  const x = utf8Encode(a), y = utf8Encode(b);
  const n = Math.min(x.length, y.length);
  for (let i = 0; i < n; i++) if (x[i] !== y[i]) return x[i] - y[i];
  return x.length - y.length;
};

const EVENT_BASE = ['format', 'registration_id', 'attempt_id', 'index', 'kind'];

// Records bind to an artifacts-v1 result: raw SHA256, byte count, record
// count, the RFC 9162 root over canonical leaves, and the generated events.
// Every check that needs no hashing runs before the per-line Merkle digests.
export async function bindRecords(text, r, planId) {
  const bytes = utf8Encode(text);
  if (bytes.length !== r.records.bytes) return 'records.bytes';
  if ((await sha256Hex(bytes)) !== r.records.sha256) return 'records.sha256';
  if (text.length > 0 && !text.endsWith('\n')) return 'records.text';
  // Count the lines and apply the inventory cap before splitting, so a records text of many
  // short lines never becomes a large array.
  const paths = Object.keys(r.inventory).sort(utf8Compare);
  let count = 0;
  for (let at = text.indexOf('\n'); at !== -1; at = text.indexOf('\n', at + 1)) {
    if (++count > paths.length + 1) return 'records.count';
  }
  if (count !== r.records.count || count !== paths.length + 1) return 'records.count';
  const lines = text.length > 0 ? text.slice(0, -1).split('\n') : [];
  const leaves = [];
  for (let i = 0; i < lines.length; i++) {
    if (lines[i].length === 0) return 'records.text';
    const core = parseCanonicalCore(lines[i], EVENT_LIMIT);
    if (!core.ok) return 'records.event';
    const ev = core.value;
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
    leaves.push(core.bytes);
  }
  if (toHex(await merkleRoot(leaves)) !== r.records.root) return 'records.root';
  return null;
}
export const P_8331d93c = true; // see version.js
