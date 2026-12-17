// Differential fuzz: JS verifier against the Python reference.
//
//   node tests/js/fuzz_differential.mjs [--n 1000] [--seed 1] [--out DIR] [--keep] [--semantic] [--dump DIR]
//   node tests/js/fuzz_differential.mjs --tokens|--proofs --dump DIR [--n N] [--seed S]
//
// Generates N bounded inputs (random JSON-ish bytes, random receipt-shaped
// objects, and mutated copies of corpus files), writes each to a temp dir,
// runs verifyReceiptBytes on it and, when PY_VERIFY_CMD is set, runs
// `$PY_VERIFY_CMD FILE --json` and compares the shared fields. The same seed
// always gives the same inputs. Without PY_VERIFY_CMD it only checks that the
// JS verifier never throws. Exit status 1 when any disagreement or crash.
//
// --semantic: every input is a valid receipt with one of three kinds of change, and then
// every dependent hash rebuilt so the change reaches the later stages instead of breaking a
// hash first:
// - result: fields inside one result (outcome, reason, inventory, paths, score, resources,
//   tallylock_attempt), its ledger line or the claim; records, result -> receipt_id ->
//   ledger line -> prev_sha256 chain -> claim follow.
// - manifest: plan and tallylock_plan fields (types, values, attempt IDs, max_attempts,
//   extra or missing keys); plan_id, every registration_id, records, results, ledger lines,
//   chain and claim follow, with renamed attempt IDs carried into results and lines.
// - events: one attempt's records events (extra keys, wrong kinds, reordered artifact events,
//   boolean fields, missing, duplicated or dropped events); records root, count, bytes and
//   hash and everything after follow.
//
// --tokens (step 10): RFC 3161 tokens, real and synthetic from tests/vectors/rfc3161 and freshly
// signed by the test forge, with DER-aware mutations (helpers/fuzz_tokens.mjs). --proofs:
// OpenTimestamps proofs from tests/vectors/ots and random trees, with grammar-aware mutations
// (helpers/fuzz_proofs.mjs). Both need --dump: tests/vectors/fuzz_compare.py --tokens or --proofs
// then checks every input in one Python process. Every mode prints the SHA-256 of its corpus file
// list (path and content digest per file), because the corpus is part of what a seed means.

import { mkdtempSync, writeFileSync, readFileSync, readdirSync, existsSync, statSync, mkdirSync, rmSync, appendFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { tmpdir } from 'node:os';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { verifyReceiptBytes, toExpected } from '../../web/verify/verify.js';
import { canonicalize } from '../../web/verify/canonical.js';
import { sha256Hex, merkleRoot, toHex } from '../../web/verify/sha256.js';
import { makeReceipt, toBytes, autoClaim } from './helpers/make_receipt.mjs';
import { createHash } from 'node:crypto';
import { relative } from 'node:path';
import { pinnedRoots } from '../../web/verify/rfc3161.js';
import { tokenResult, proofResult, chainView } from './helpers/vector_io.mjs';
import { tokenCorpus, mutateToken, tokenForge, forgedToken } from './helpers/fuzz_tokens.mjs';
import { proofCorpus, syntheticProof, mutateProof } from './helpers/fuzz_proofs.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const CORPUS = join(here, '..', 'vectors', 'receipt-file');
const COMPARED = ['integrity', 'reason', 'exit_code', 'claim', 'completeness', 'attempts_in_file', 'max_attempts'];

function arg(name, fallback) {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 && i + 1 < process.argv.length ? process.argv[i + 1] : fallback;
}
const N = Number(arg('n', '1000'));
const SEED = Number(arg('seed', '1'));
const KEEP = process.argv.includes('--keep');
// --dump DIR: write each input as DIR/case-NNNNNN.bin plus its JS rows to DIR/js.jsonl, for
// tests/vectors/fuzz_compare.py to check in one Python process (far faster than one per input).
const DUMP = arg('dump', null);
const OUT = arg('out', null);
const SEMANTIC = process.argv.includes('--semantic');
const TOKENS = process.argv.includes('--tokens');
const PROOFS = process.argv.includes('--proofs');
const VECTORS = join(here, '..', 'vectors');
// Every corpus file read, for the corpus list digest.
const corpusFiles = new Set();
const readCorpus = (file) => {
  corpusFiles.add(file);
  return readFileSync(file);
};
function corpusDigest() {
  const lines = [...corpusFiles].map((f) => `${relative(join(here, '..', '..'), f)}\t${createHash('sha256').update(readFileSync(f)).digest('hex')}\n`).sort();
  return { files: lines.length, sha256: createHash('sha256').update(lines.join('')).digest('hex') };
}

// mulberry32: small, seeded, reproducible.
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const rand = rng(SEED);
const int = (n) => Math.floor(rand() * n);
const pick = (xs) => xs[int(xs.length)];
const chance = (p) => rand() < p;
const enc = (s) => new TextEncoder().encode(s);

const NUMBERS = ['0', '1', '-1', '-0', '1.0', '1e2', '1E-2', '01', '9007199254740991', '9007199254740992',
  '-9007199254740991', '-9007199254740992', '123456789012345678901', '2', '64', '65', '10000', '10001'];
const STRINGS = ['', 'a', 'run-1', 'run-0', 'run-01', ' x', 'x ', '\\u2028', '\\u2029', '\\ud800', '\\udc00',
  '\\ud83d\\ude00', '\\u202e', 'javascript:alert(1)', 'https://example.com', '<b>', '\\u0000', 'tallylock.receipt-file.v1',
  'AAAA', 'Zh==', 'AA AA', 'artifacts-v1', 'trace-v1', 'completed', 'failed', '0'.repeat(64), 'f'.repeat(64)];
const KEYS = ['format', 'plan_id', 'plan', 'ledger', 'attempts', 'heads', 'claim', 'label', 'seq', 'ots', 'tsr',
  'title', 'submitted_by', 'links', 'a', 'b', '__proto__', 'x'];

function ws() {
  return chance(0.8) ? '' : pick([' ', '\n', '\t', '\r\n', '  ', ' ', '\f']);
}

// Each generated input gets a node budget so sizes stay bounded.
let budget = 0;

function jsonish(depth) {
  const r = rand();
  budget--;
  if (depth > 70 || budget <= 0 || r < 0.35) {
    if (chance(0.4)) return pick(NUMBERS);
    if (chance(0.6)) return `"${pick(STRINGS)}"`;
    return pick(['true', 'false', 'null', 'nul', 'NaN', '"unterminated', '"\\x"']);
  }
  if (r < 0.65) {
    const n = int(5);
    const items = Array.from({ length: n }, () => ws() + jsonish(depth + 1) + ws());
    return `[${items.join(',')}${chance(0.03) ? ',' : ''}]`;
  }
  const n = int(5);
  const items = [];
  for (let i = 0; i < n; i++) items.push(`${ws()}"${pick(KEYS)}"${ws()}:${jsonish(depth + 1)}`);
  return `{${items.join(',')}}`;
}

function deepNest() {
  const d = 60 + int(10);
  return '['.repeat(d) + (chance(0.5) ? '1' : '') + ']'.repeat(d);
}

function mutate(bytes) {
  const b = Array.from(bytes);
  const ops = 1 + int(3);
  for (let k = 0; k < ops && b.length; k++) {
    const i = int(b.length);
    switch (int(8)) {
      case 0: b[i] = int(256); break; // replace with any byte
      case 1: b[i] ^= 1 << int(8); break; // flip one bit
      case 2: b.splice(i, 1); break; // delete
      case 3: b.splice(i, 0, pick([0x20, 0x22, 0x5c, 0x2c, 0x7b, 0x7d, 0x5b, 0x5d, 0x30, 0x2d, 0xef, 0xbb, 0xbf, 0xc3, 0xed])); break;
      case 4: b.length = i; break; // truncate
      case 5: { // duplicate a slice
        const j = Math.min(b.length, i + 1 + int(40));
        b.splice(j, 0, ...b.slice(i, j));
        break;
      }
      case 6: { // change a digit
        const d = b.findIndex((x, n) => n >= i && x >= 0x30 && x <= 0x39);
        if (d >= 0) b[d] = 0x30 + int(10);
        break;
      }
      default: if (chance(0.5)) b.unshift(0xef, 0xbb, 0xbf);
    }
  }
  return new Uint8Array(b);
}

// Structural mutations of a parsed receipt keep the outer JSON valid so the
// input reaches later stages.
function mutateStructure(bytes) {
  let o;
  try { o = JSON.parse(new TextDecoder().decode(bytes)); } catch { return mutate(bytes); }
  const L = o.ledger, A = o.attempts;
  switch (int(10)) {
    case 0: if (Array.isArray(L) && L.length > 1) { const i = int(L.length - 1); [L[i], L[i + 1]] = [L[i + 1], L[i]]; } break;
    case 1: if (Array.isArray(L) && L.length) L.push(L[int(L.length)]); break;
    case 2: if (Array.isArray(L) && L.length) L.splice(int(L.length), 1); break;
    case 3: if (Array.isArray(A) && A.length) A[int(A.length)].outputs = {}; break;
    case 4: o.heads = [{ seq: int(4), ots: pick([null, 'AAAA', 'Zh==']), tsr: chance(0.5) ? [] : ['AAAA'] }]; break;
    case 5: o.claim = pick([null, '', ' x', 'x'.repeat(1001), (o.claim ?? '') + ' ']); break;
    case 6: o.label = { title: pick(['T', ' T', ' ', '😀'.repeat(201)]), submitted_by: 'S', links: [pick(['https://a.b', 'javascript:x', 'http://<'])] }; break;
    case 7: if (typeof o.plan === 'string') o.plan = o.plan.replace(/"name":"[^"]*"/, '"name":"x"'); break;
    case 8: if (Array.isArray(A) && A.length && typeof A[0].score_artifact === 'string') A[0].score_artifact += pick(['=', ' ', 'A']); break;
    default: o[pick(['extra', 'format', 'plan_id'])] = pick([1, 'x', null]);
  }
  return enc(chance(0.3) ? JSON.stringify(o, null, 2) : JSON.stringify(o));
}

async function bases() {
  const out = [];
  if (existsSync(CORPUS)) {
    for (const d of readdirSync(CORPUS).sort()) {
      const dir = join(CORPUS, d);
      if (!statSync(dir).isDirectory()) continue;
      for (const f of readdirSync(dir).sort()) {
        if (f !== 'expected.json' && statSync(join(dir, f)).isFile()) out.push(new Uint8Array(readCorpus(join(dir, f))));
      }
    }
  }
  // Synthesized receipts keep the fuzz useful before the corpus exists.
  const sc = (numerator, denominator) => ({ numerator, denominator });
  out.push(toBytes(await makeReceipt()));
  out.push(toBytes(await makeReceipt({ N: 4, attempts: [{ score: sc(1, 2) }, { outcome: 'failed', score: null }, { score: null, recovered: true }] }), true));
  out.push(toBytes(await makeReceipt({ attempts: [{ score: sc(0, 1) }, { score: sc(1, 1) }, { score: sc(2, 3) }], heads: [{ seq: 3, ots: 'AAAA', tsr: [] }] })));
  return out;
}

// Semantic mode. Path parts mix case, folding, normalization and rule edges.
const PARTS = ['a', 'A', 'b', 'x.txt', 'X.TXT', 'out', 'OUT', 'stdout.log', 'STDOUT.LOG', 'score.json',
  'straße', 'STRASSE', 'STRAẞE', 'strasse', 'ı', 'I', 'i', 'İ', 'ς', 'σ', 'Σ',
  'ﬅ', 'st', 'é', 'é', 'Å', 'Å', 'Å', 'K', 'k', 'ǰ', 'ǰ', 'Ꭰ',
  'ꭰ', 'ﬀ', 'ff', '\u{10400}', '\u{10428}', '\u{1f600}', 'a:b', 'c:', 'x:', ':', '.', '..', '', ' ', 'x.',
  'x ', ' x', 'a\\b', 'a\u0085', 'a\u007f', 'a ', '\u{16d67}\u{16d67}', 'x'.repeat(255), 'x'.repeat(256),
  'é'.repeat(127), 'é'.repeat(128)];
const ROLES = ['score', 'stdout', 'stderr', 'output', '', 'SCORE'];
const HEX = '0123456789abcdef';
const isObject = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const sha = async (text) => sha256Hex(enc(text));
const clone = (v) => JSON.parse(JSON.stringify(v));
const utf8Order = (a, b) => {
  const x = enc(a), y = enc(b);
  for (let i = 0; i < Math.min(x.length, y.length); i++) if (x[i] !== y[i]) return x[i] - y[i];
  return x.length - y.length;
};

function randomPath(keys) {
  const k = keys.length ? pick(keys) : 'a';
  switch (int(7)) {
    case 0: return `${k}/${pick(PARTS)}`;
    case 1: return chance(0.5) ? k.toUpperCase() : k.toLowerCase();
    case 2: return k.includes('/') ? k.slice(0, k.lastIndexOf('/')) : `${pick(PARTS)}/${k}`;
    case 3: return k.normalize(pick(['NFD', 'NFKC', 'NFC']));
    case 4: return pick(['/', '//', '']) + pick(PARTS);
    case 5: return Array.from({ length: 4 + int(2) }, () => 'x'.repeat(250 + int(10))).join('/');
    default: return Array.from({ length: 1 + int(3) }, () => pick(PARTS)).join('/');
  }
}

function mutateResult(r, item) {
  const inv = isObject(r.inventory) ? r.inventory : null;
  const keys = inv ? Object.keys(inv) : [];
  const entry = () => (keys.length ? { ...inv[pick(keys)] } :
    { sha256: '0'.repeat(64), bytes: 0, media_type: 'text/plain', role: 'output' });
  switch (int(14)) {
    case 0: case 1: if (inv) { const e = entry(); if (chance(0.3)) e.role = pick(ROLES); inv[randomPath(keys)] = e; } break;
    case 2: if (inv && keys.length) { const k = pick(keys); const e = inv[k]; delete inv[k]; inv[randomPath(keys)] = e; } break;
    case 3: if (inv && keys.length) delete inv[pick(keys)]; break;
    case 4: if (inv && keys.length) {
      const e = inv[pick(keys)];
      const f = pick(['role', 'role', 'media_type', 'bytes', 'sha256', 'extra']);
      e[f] = { role: pick(ROLES), media_type: pick(['text/plain', '', 'x']), bytes: pick([0, 1, -1, 2 ** 53]),
        sha256: chance(0.8) ? Array.from({ length: 64 }, () => pick([...HEX])).join('') : 'X', extra: 1 }[f];
    } break;
    case 5: r.outcome = pick(['completed', 'failed', 'aborted', 'budget_exceeded', 'done', null]); break;
    case 6: r.reason = pick([null, '', 'note', 'exit code 1', 0]); break;
    case 7: [r.outcome, r.reason] = pick([['completed', null], ['failed', 'exit code 1'], ['aborted', 'stopped'],
      ['completed', 'note'], ['failed', null], ['budget_exceeded', '']]); break;
    case 8: {
      if (chance(0.25)) { r.score = null; if (chance(0.8)) item.score_artifact = null; break; }
      if (!isObject(r.score)) break;
      const target = keys.length ? pick(keys) : 'score.json';
      switch (int(5)) {
        case 0: r.score.path = target; break;
        case 1: if (inv && inv[target]) { r.score.path = target; inv[target].role = 'score'; r.score.sha256 = inv[target].sha256; r.score.bytes = inv[target].bytes; } break;
        case 2: r.score.profile = pick(['fixture-exact-v1', 'other']); break;
        case 3: r.score.aggregate = pick([null, { numerator: 0, denominator: 1 }, { numerator: 2, denominator: 1 }, { numerator: 1, denominator: 0 }]); break;
        default: if (inv && keys.length) inv[pick(keys)].role = 'score';
      }
      break;
    }
    case 9: if (isObject(r.resources)) r.resources[pick(Object.keys(r.resources))] = pick([0, 1]); break;
    case 10: {
      const ta = isObject(r.metadata) ? r.metadata.tallylock_attempt : null;
      if (!isObject(ta)) break;
      const f = pick(['exit_code', 'duration_ms', 'score', 'argv', 'format']);
      ta[f] = { exit_code: pick([0, 1, -9, true]), duration_ms: pick([0, -1, 5]),
        score: pick([null, { numerator: 1, denominator: 2 }, { numerator: 1, denominator: 0 }]),
        argv: pick([['python3', 'x.py'], [], ['']]), format: 'tallylock.attempt.v0' }[f];
      break;
    }
    case 11: {
      const f = pick(['attempt_id', 'registration_id', 'format', 'profile', 'extra', 'metadata']);
      r[f] = { attempt_id: pick(['run-1', 'run-2', 'run-9']), registration_id: 'c'.repeat(64),
        format: 'prove.result.v2', profile: 'trace-v1', extra: null, metadata: [] }[f];
      break;
    }
    case 12: item.outputs = pick([1, [], 'x', true, {}, null]); break;
    default: return 'records';
  }
  return null;
}

function mutateClaim(claim) {
  switch (int(6)) {
    case 0: return claim.replace(/[0-9]+\.[0-9]{3}/g, (m) => (chance(0.5) ? '0'.repeat(1 + int(3)) + m : m));
    case 1: return claim.replace(/[0-9]+\.[0-9]{3}/, (m) => m.slice(0, -1) + String((Number(m.at(-1)) + 1) % 10));
    case 2: return claim.replace(/± ([0-9]+)\.([0-9]{3})/, (_, a, b) => `± ${a}.${String((Number(b) + 1) % 1000).padStart(3, '0')}`);
    case 3: return claim.replace(/± [0-9]+\.[0-9]{3} \(95% CI/, '(no interval');
    case 4: return claim.replace(' failed)', ' failed, 0 unscored)').replace(' best of ', ' best of 0');
    default: return claim.replace(/unscored best/, '0.000 best');
  }
}

// The records the protocol generates for a result, in the generator's shape.
function generatedEvents(r) {
  const inv = isObject(r.inventory) ? r.inventory : {};
  const paths = Object.keys(inv).sort(utf8Order);
  const head = { format: 'prove.event.v1', registration_id: r.registration_id, attempt_id: r.attempt_id };
  const events = paths.map((p, index) => ({ ...head, index, kind: 'artifact', path: p,
    sha256: inv[p]?.sha256, bytes: inv[p]?.bytes }));
  events.push({ ...head, index: paths.length, kind: 'attempt_end', outcome: r.outcome, reason: r.reason });
  return events;
}

// Write events as the attempt's records text and bind the result's records fields to it.
async function sealRecords(item, r, events) {
  const lines = events.map((e) => canonicalize(e));
  item.records = lines.map((l) => l + '\n').join('');
  if (isObject(r.records)) {
    r.records = { path: 'records.jsonl', sha256: await sha(item.records), bytes: enc(item.records).length,
      count: lines.length, tree_algorithm: 'rfc9162-sha256', root: toHex(await merkleRoot(lines.map(enc))) };
  }
}

// Re-seal results into their attempts, then every ledger line's receipt_id, the prev_sha256
// chain and the claim. edits: Map attempt index -> result object; edit(line, k, r) adjusts lines.
async function finish(o, edits, edit = () => {}) {
  for (const [k, r] of edits) o.attempts[k].result = canonicalize(r);
  const lines = o.ledger.map((l) => JSON.parse(l));
  for (let k = 0; k < lines.length; k++) {
    const line = lines[k];
    if (!isObject(line)) continue;
    if (edits.has(k)) line.receipt_id = await sha(o.attempts[k].result);
    edit(line, k, edits.get(k));
  }
  let prev = null;
  o.ledger = [];
  for (const l of lines) {
    if (isObject(l)) l.prev_sha256 = prev;
    const text = canonicalize(l);
    prev = await sha(text);
    o.ledger.push(text);
  }
  // A mutated plan may have no metadata object for the claim's plan number.
  if (chance(0.85)) { try { o.claim = (await autoClaim(o, o.ledger)) ?? o.claim; } catch { /* keep the claim */ } }
  if (typeof o.claim === 'string' && chance(0.3)) o.claim = mutateClaim(o.claim);
  return toBytes(o, chance(0.2));
}

// Branch 1: one result, its ledger line or the claim.
async function resultInput(o) {
  const k = int(o.attempts.length);
  const item = o.attempts[k];
  let r;
  try { r = JSON.parse(item.result); } catch { return toBytes(o); }
  let recordsEdit = null;
  if (chance(0.9)) for (let n = 1 + int(2); n > 0; n--) recordsEdit = mutateResult(r, item) ?? recordsEdit;
  if (chance(0.95) && isObject(r.inventory)) {
    const events = generatedEvents(r);
    if (chance(0.05)) events[int(events.length)].index += 1;
    await sealRecords(item, r, events);
  }
  if (recordsEdit && isObject(r.records)) {
    const f = pick(['count', 'tree_algorithm', 'path']);
    r.records[f] = { count: r.records.count + pick([-1, 1]), tree_algorithm: 'other', path: 'x.jsonl' }[f];
  }
  return finish(o, new Map([[k, r]]), (line, at) => {
    if (at !== k) return;
    if (chance(0.9) && typeof r.outcome === 'string') line.outcome = r.outcome;
    const ta = isObject(r.metadata) && isObject(r.metadata.tallylock_attempt) ? r.metadata.tallylock_attempt : {};
    if (chance(0.9)) for (const f of ['exit_code', 'duration_ms', 'score', 'argv']) if (f in ta) line[f] = ta[f];
    if (chance(0.03)) line.exit_code = 77;
  });
}

const PLAN_VALUES = [0, 1, 2, 3, 4, 7, 8, -1, 2 ** 53, '3', '', 'x', true, false, null, [], {}, ['a'], { a: 1 }];

// Change plan / tallylock_plan fields and return { old: new } for renamed attempt IDs.
function mutatePlan(plan) {
  const renames = {};
  const tp = isObject(plan.metadata) && isObject(plan.metadata.tallylock_plan) ? plan.metadata.tallylock_plan : null;
  const atts = Array.isArray(plan.attempts) ? plan.attempts : null;
  for (let n = 1 + int(2); n > 0; n--) {
    switch (int(12)) {
      case 0: if (tp) tp.max_attempts = pick([...PLAN_VALUES, (atts?.length ?? 3) - 1, (atts?.length ?? 3) + 1]); break;
      case 1: if (tp) tp.plan_number = pick(PLAN_VALUES); break;
      case 2: if (tp) {
        const f = pick(['format', 'argv', 'head', 'key', 'diff_sha256', 'configs', 'git_head', 'setup', 'extra']);
        tp[f] = pick([...PLAN_VALUES, 'tallylock.plan.v2', 'tallylock.plan.v1', 'a'.repeat(40), 'f'.repeat(64),
          ['python3', 'x.py'], ['python3', 1]]);
      } break;
      case 3: if (tp) delete tp[pick(Object.keys(tp))]; break;
      case 4: if (atts && atts.length) {
        const i = int(atts.length);
        const old = atts[i]?.id;
        const id = pick([`run-${atts.length + 1}`, 'run-1', `run-0${i + 1}`, `Run-${i + 1}`, '', 1, null, `run-${i + 2}`]);
        if (isObject(atts[i])) atts[i].id = id;
        if (typeof old === 'string' && typeof id === 'string' && !Object.values(renames).includes(id)) renames[old] = id;
      } break;
      case 5: if (atts && atts.length > 1) { const i = int(atts.length - 1); [atts[i], atts[i + 1]] = [atts[i + 1], atts[i]]; } break;
      case 6: if (atts) {
        if (chance(0.5) && atts.length) atts.pop();
        else atts.push({ id: `run-${atts.length + 1}`, sample_ids: [] });
        if (tp && chance(0.6)) tp.max_attempts = atts.length;
      } break;
      case 7: if (atts && atts.length) {
        const a = atts[int(atts.length)];
        if (isObject(a)) a[pick(['extra', 'sample_ids', 'id'])] = pick([...PLAN_VALUES, ['s1'], ['s1', 's1']]);
      } break;
      case 8: plan[pick(['extra', 'profile', 'format', 'nonce', 'name', 'description', 'stopping_rule'])] =
        pick([...PLAN_VALUES, 'trace-v1', 'artifacts-v1', 'prove.manifest.v2', '0'.repeat(32), 'Z'.repeat(32)]); break;
      case 9: {
        const f = pick(['dataset', 'model', 'harness', 'generation', 'scorer', 'analysis', 'budget']);
        if (isObject(plan[f]) && chance(0.7)) {
          const keys = Object.keys(plan[f]);
          plan[f][chance(0.3) || !keys.length ? 'extra' : pick(keys)] = pick([...PLAN_VALUES, 'fixture-exact-v1', 'f'.repeat(64)]);
        } else plan[f] = pick(PLAN_VALUES);
      } break;
      case 10: if (isObject(plan.metadata)) {
        if (chance(0.3)) plan.metadata.tallylock_plan = pick(PLAN_VALUES);
        else plan.metadata[pick(['extra', 'tallylock_attempt'])] = pick(PLAN_VALUES);
      } else plan.metadata = pick(PLAN_VALUES); break;
      default: delete plan[pick(Object.keys(plan))];
    }
  }
  return renames;
}

// Branch 2: the plan. Every registration_id, plan_id, result, record, ledger line and the claim follow it.
async function manifestInput(o) {
  let plan;
  try { plan = JSON.parse(o.plan); } catch { return toBytes(o); }
  const renames = mutatePlan(plan);
  try { o.plan = chance(0.97) ? canonicalize(plan) : JSON.stringify(plan, null, 1); } catch { o.plan = JSON.stringify(plan); }
  const planId = await sha(o.plan);
  if (chance(0.97)) o.plan_id = planId;
  const follow = chance(0.8);
  const edits = new Map();
  for (let k = 0; k < o.attempts.length; k++) {
    const item = o.attempts[k];
    let r;
    try { r = JSON.parse(item.result); } catch { continue; }
    if (!isObject(r)) continue;
    if (chance(0.98)) r.registration_id = planId;
    if (follow && typeof r.attempt_id === 'string' && Object.hasOwn(renames, r.attempt_id)) {
      r.attempt_id = renames[r.attempt_id];
      item.attempt_id = r.attempt_id;
    }
    if (isObject(r.inventory)) await sealRecords(item, r, generatedEvents(r));
    edits.set(k, r);
  }
  return finish(o, edits, (line, k, r) => {
    if (chance(0.98)) line.plan_id = planId;
    if (r && follow && typeof line.attempt_id === 'string' && Object.hasOwn(renames, line.attempt_id)) {
      line.attempt_id = renames[line.attempt_id];
    }
  });
}

// Branch 3: the records events of one attempt; records root, count, bytes and hash and everything after follow.
async function eventInput(o) {
  const k = int(o.attempts.length);
  const item = o.attempts[k];
  let r;
  try { r = JSON.parse(item.result); } catch { return toBytes(o); }
  if (!isObject(r)) return toBytes(o);
  const events = generatedEvents(r);
  const artifacts = events.length - 1;
  for (let n = 1 + int(2); n > 0; n--) {
    const e = events[int(events.length)];
    switch (int(10)) {
      case 0: e[pick(['extra', 'note', 'path', 'outcome', 'reason', 'sha256', 'bytes'])] = pick([1, null, 'x', true, '']); break;
      case 1: e.kind = pick(['artifact', 'attempt_end', 'end', 'Artifact', '', 1, null]); break;
      case 2: if (artifacts > 1) {
        const i = int(artifacts - 1);
        [events[i], events[i + 1]] = [events[i + 1], events[i]];
        if (chance(0.5)) { events[i].index = i; events[i + 1].index = i + 1; }
      } break;
      case 3: e[pick(['index', 'bytes', 'sha256', 'outcome', 'reason', 'path'])] = pick([true, false]); break;
      case 4: delete e[pick(Object.keys(e))]; break;
      case 5: events.splice(int(events.length + 1), 0, { ...pick(events) }); break;
      case 6: if (events.length > 1) events.splice(int(events.length), 1); break;
      case 7: e[pick(['registration_id', 'attempt_id', 'format'])] = pick(['c'.repeat(64), 'run-9', 'prove.event.v2', '', null]); break;
      case 8: if (typeof e.path === 'string') e.path = pick([e.path.toUpperCase(), e.path.normalize('NFD'), `${e.path}/x`]); break;
      default: e.index = pick([e.index + 1, e.index - 1, -1, '0', null]);
    }
  }
  try { await sealRecords(item, r, events); } catch { return toBytes(o); }
  if (chance(0.1) && isObject(r.records)) r.records.count = events.length + pick([-1, 1]);
  return finish(o, new Map([[k, r]]));
}

async function semanticInput(base) {
  const o = clone(base);
  const branch = int(10);
  if (branch < 2) return manifestInput(o);
  if (branch < 4) return eventInput(o);
  return resultInput(o);
}

async function semanticBases() {
  const out = [];
  if (existsSync(CORPUS)) {
    for (const d of readdirSync(CORPUS).sort()) {
      const file = join(CORPUS, d, 'receipt.tallylock.json');
      if (d.startsWith('valid-') && existsSync(file)) out.push(JSON.parse(readCorpus(file).toString('utf8')));
    }
  }
  const sc = (numerator, denominator) => ({ numerator, denominator });
  const files = [{ path: 'out/a.txt', content: 'a' }, { path: 'Out2/b.txt', content: 'b' }, { path: 'straße.log', content: 'c' },
    { path: 'éx'.normalize('NFC'), content: 'd' }];
  out.push(await makeReceipt({ attempts: [{ score: sc(3, 4), files }, { outcome: 'failed', score: null, files: files.slice(0, 1) },
    { score: sc(1, 3), files: files.slice(1) }], N: 4 }));
  out.push(await makeReceipt({ attempts: [{ score: null, files }, { score: sc(5, 7) }] }));
  return out;
}

function runPython(cmd, file) {
  const parts = cmd.trim().split(/\s+/);
  const p = spawnSync(parts[0], [...parts.slice(1), file, '--json'], { encoding: 'utf8', timeout: 120000, maxBuffer: 64 * 1024 * 1024 });
  if (p.error) return { error: String(p.error) };
  try {
    return { status: p.status, json: JSON.parse(p.stdout) };
  } catch {
    return { status: p.status, error: `unparseable output: ${p.stdout.slice(0, 200)} ${p.stderr.slice(0, 200)}` };
  }
}

async function main() {
  const py = process.env.PY_VERIFY_CMD || null;
  const dir = mkdtempSync(join(tmpdir(), 'tallylock-fuzz-'));
  const outDir = OUT ?? join(dir, 'report');
  mkdirSync(outDir, { recursive: true });
  if (DUMP) mkdirSync(DUMP, { recursive: true });
  const baseFiles = SEMANTIC ? [] : await bases();
  const semantic = SEMANTIC ? await semanticBases() : [];
  let crashes = 0, disagreements = 0, compared = 0;
  const reasons = {};
  const report = [];
  for (let i = 0; i < N; i++) {
    const kind = int(10);
    let input;
    budget = 1 + int(200);
    if (SEMANTIC) input = await semanticInput(pick(semantic));
    else if (kind < 3) input = enc(ws() + jsonish(0) + ws());
    else if (kind === 3) input = enc(deepNest());
    else if (kind < 6) input = mutate(pick(baseFiles));
    else input = mutateStructure(pick(baseFiles));
    const file = join(dir, `case-${String(i).padStart(6, '0')}.json`);
    writeFileSync(file, input);
    let js;
    try {
      js = toExpected(await verifyReceiptBytes(input));
      const key = js.reason ?? 'intact';
      reasons[key] = (reasons[key] ?? 0) + 1;
    } catch (e) {
      crashes++;
      writeFileSync(join(outDir, `crash-${i}.bin`), input);
      report.push({ case: i, crash: String(e && e.stack ? e.stack : e) });
      continue;
    }
    if (DUMP) {
      const name = `case-${String(i).padStart(6, '0')}.bin`;
      writeFileSync(join(DUMP, name), input);
      const { seq: _s, field: _f, ...rows } = js;
      appendFileSync(join(DUMP, 'js.jsonl'), JSON.stringify({ file: name, ...rows }) + '\n');
    }
    if (py) {
      const res = runPython(py, file);
      compared++;
      const diffs = [];
      if (res.error) diffs.push({ field: 'python', python: res.error });
      else for (const k of COMPARED) {
        if (Object.hasOwn(res.json, k) && JSON.stringify(res.json[k]) !== JSON.stringify(js[k])) {
          diffs.push({ field: k, js: js[k], python: res.json[k] });
        }
      }
      if (diffs.length) {
        disagreements++;
        writeFileSync(join(outDir, `disagree-${i}.bin`), input);
        report.push({ case: i, diffs, python_exit: res.status });
      }
    }
    if (!KEEP) rmSync(file);
  }
  writeFileSync(join(outDir, 'report.json'), JSON.stringify({ seed: SEED, n: N, crashes, compared, disagreements, reasons, cases: report }, null, 2));
  const cd = corpusDigest();
  console.log(`corpus: ${cd.files} files, file list sha256 ${cd.sha256}`);
  console.log(`seed ${SEED}: ${N} inputs, ${crashes} JS crashes, ${py ? `${compared} compared with Python, ${disagreements} disagreements` : 'PY_VERIFY_CMD not set, JS only'}`);
  console.log(`JS results by reason: ${JSON.stringify(reasons)}`);
  console.log(`report: ${join(outDir, 'report.json')}`);
  if (!KEEP && !OUT && crashes === 0 && disagreements === 0) rmSync(dir, { recursive: true, force: true });
  process.exitCode = crashes || disagreements ? 1 : 0;
}

// --tokens and --proofs: one dump per input plus its JS result, for fuzz_compare.py.
async function mainProofs() {
  if (!DUMP) throw new Error('--tokens and --proofs need --dump DIR');
  mkdirSync(join(DUMP, 'roots'), { recursive: true });
  const R = { rand, int, pick, chance };
  const hex = (b) => Buffer.from(b).toString('hex');
  let crashes = 0;
  const kinds = {};
  const rootNames = new Map();
  const rootFiles = (list) => list && list.map((der) => {
    const h = createHash('sha256').update(der).digest('hex').slice(0, 24);
    if (!rootNames.has(h)) {
      writeFileSync(join(DUMP, 'roots', `${h}.der`), der);
      rootNames.set(h, true);
    }
    return `roots/${h}.der`;
  });
  let corpus, forge, pinned, views;
  if (TOKENS) {
    corpus = tokenCorpus(join(VECTORS, 'rfc3161'));
    for (const c of corpus) for (const f of ['reply.tsr', 'digest.hex']) corpusFiles.add(join(VECTORS, 'rfc3161', c.name, f));
    for (const c of corpus) if (c.roots) c.roots.forEach((_, i) => corpusFiles.add(join(VECTORS, 'rfc3161', c.name, 'roots', `${i + 1}.der`)));
    forge = await tokenForge();
    pinned = await pinnedRoots();
  } else {
    corpus = proofCorpus(join(VECTORS, 'ots'));
    views = new Map();
    for (const c of corpus) {
      for (const f of ['proof.ots', 'digest.hex']) corpusFiles.add(join(VECTORS, 'ots', c.name, f));
      if (c.chain) {
        const file = join(VECTORS, 'ots', c.name, 'chain.json');
        views.set(c.name, chainView(JSON.parse(readCorpus(file).toString('utf8'))));
      }
    }
  }
  const chains = [...(views?.keys() ?? [])];
  // Bases that pass framing are picked more often, so mutations reach the later checks.
  const good = [];
  for (const c of corpus) {
    const r = TOKENS ? await tokenResult(c.bytes, c.digest, c.roots ? c.roots.map((der) => ({ name: null, der })) : pinned)
      : proofResult(c.bytes, c.digest, null).inspect;
    if (r.kind !== 'malformed') good.push(c);
  }
  const base0 = () => (chance(0.7) && good.length ? pick(good) : pick(corpus));
  const out = [];
  for (let i = 0; i < N; i++) {
    const name = `case-${String(i).padStart(6, '0')}.bin`;
    let record, bytes;
    try {
      if (TOKENS) {
        let base;
        const forged = chance(0.4);
        if (forged) {
          const digest = Uint8Array.from({ length: 32 }, () => int(256));
          base = { digest, ...(await forgedToken(R, forge, digest)) };
        } else base = base0();
        bytes = chance(forged ? 0.5 : 0.9) ? mutateToken(R, base.bytes) : base.bytes;
        const roots = base.roots;
        const js = await tokenResult(bytes, base.digest, roots ? roots.map((der) => ({ name: null, der })) : pinned);
        record = { file: name, digest: hex(base.digest), roots: rootFiles(roots), js };
        kinds[js.kind ?? 'ok'] = (kinds[js.kind ?? 'ok'] ?? 0) + 1;
      } else {
        let base;
        if (chance(0.3)) base = { ...syntheticProof(R), chain: chance(0.3) && chains.length ? pick(chains) : null };
        else {
          const c = base0();
          base = { ...c, chain: c.chain && chance(0.8) ? c.chain : chance(0.1) && chains.length ? pick(chains) : null };
        }
        bytes = chance(0.9) ? mutateProof(R, base.bytes) : base.bytes;
        const js = proofResult(bytes, base.digest, base.chain ? views.get(base.chain) : null);
        record = { file: name, digest: hex(base.digest), chain: base.chain, js };
        const key = `${js.inspect.kind ?? 'ok'}/${js.verify.kind ?? js.verify.state}`;
        kinds[key] = (kinds[key] ?? 0) + 1;
      }
    } catch (e) {
      crashes++;
      writeFileSync(join(DUMP, `crash-${String(i).padStart(6, '0')}.bin`), bytes ?? new Uint8Array(0));
      console.log(`crash ${i}: ${e && e.stack ? e.stack : e}`);
      continue;
    }
    writeFileSync(join(DUMP, name), bytes);
    out.push(JSON.stringify(record));
    if (out.length >= 1000) {
      appendFileSync(join(DUMP, 'js.jsonl'), out.join('\n') + '\n');
      out.length = 0;
    }
  }
  if (out.length) appendFileSync(join(DUMP, 'js.jsonl'), out.join('\n') + '\n');
  const cd = corpusDigest();
  console.log(`corpus: ${cd.files} files, file list sha256 ${cd.sha256}`);
  console.log(`seed ${SEED} ${TOKENS ? 'tokens' : 'proofs'}: ${N} inputs, ${crashes} JS crashes`);
  console.log(`JS results: ${JSON.stringify(kinds)}`);
  process.exitCode = crashes ? 1 : 0;
}

if (TOKENS || PROOFS) await mainProofs();
else await main();
