// Differential fuzz: JS verifier against the Python reference.
//
//   node tests/js/fuzz_differential.mjs [--n 1000] [--seed 1] [--out DIR] [--keep] [--semantic] [--dump DIR]
//
// Generates N bounded inputs (random JSON-ish bytes, random receipt-shaped
// objects, and mutated copies of corpus files), writes each to a temp dir,
// runs verifyReceiptBytes on it and, when PY_VERIFY_CMD is set, runs
// `$PY_VERIFY_CMD FILE --json` and compares the shared fields. The same seed
// always gives the same inputs. Without PY_VERIFY_CMD it only checks that the
// JS verifier never throws. Exit status 1 when any disagreement or crash.
//
// --semantic: every input is a valid receipt with fields inside one result
// (outcome, reason, inventory, paths, score, resources, tallylock_attempt), its
// ledger line or the claim changed, and then every dependent hash rebuilt
// (records, result -> receipt_id -> ledger line -> prev_sha256 chain -> claim),
// so the change reaches stages 15 to 21 instead of breaking a hash first.

import { mkdtempSync, writeFileSync, readFileSync, readdirSync, existsSync, statSync, mkdirSync, rmSync, appendFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { tmpdir } from 'node:os';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { verifyReceiptBytes, toExpected } from '../../web/verify/verify.js';
import { canonicalize } from '../../web/verify/canonical.js';
import { sha256Hex, merkleRoot, toHex } from '../../web/verify/sha256.js';
import { makeReceipt, toBytes, autoClaim } from './helpers/make_receipt.mjs';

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
        if (f !== 'expected.json' && statSync(join(dir, f)).isFile()) out.push(new Uint8Array(readFileSync(join(dir, f))));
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

async function semanticInput(base) {
  const o = clone(base);
  const k = int(o.attempts.length);
  const item = o.attempts[k];
  let r;
  try { r = JSON.parse(item.result); } catch { return toBytes(o); }
  let recordsEdit = null;
  if (chance(0.9)) for (let n = 1 + int(2); n > 0; n--) recordsEdit = mutateResult(r, item) ?? recordsEdit;
  // Rebuild the records the protocol generates for this result, then every hash after it.
  if (chance(0.95) && isObject(r.inventory)) {
    const paths = Object.keys(r.inventory).sort(utf8Order);
    const head = { format: 'prove.event.v1', registration_id: r.registration_id, attempt_id: r.attempt_id };
    const events = paths.map((p, index) => ({ ...head, index, kind: 'artifact', path: p,
      sha256: r.inventory[p]?.sha256, bytes: r.inventory[p]?.bytes }));
    events.push({ ...head, index: paths.length, kind: 'attempt_end', outcome: r.outcome, reason: r.reason });
    if (chance(0.05)) events[int(events.length)].index += 1;
    const lines = events.map((e) => canonicalize(e));
    item.records = lines.map((l) => l + '\n').join('');
    if (isObject(r.records)) {
      r.records = { path: 'records.jsonl', sha256: await sha(item.records), bytes: enc(item.records).length,
        count: lines.length, tree_algorithm: 'rfc9162-sha256', root: toHex(await merkleRoot(lines.map(enc))) };
    }
  }
  if (recordsEdit && isObject(r.records)) {
    const f = pick(['count', 'tree_algorithm', 'path']);
    r.records[f] = { count: r.records.count + pick([-1, 1]), tree_algorithm: 'other', path: 'x.jsonl' }[f];
  }
  item.result = canonicalize(r);
  const lines = o.ledger.map((l) => JSON.parse(l));
  const line = lines[k];
  if (isObject(line)) {
    line.receipt_id = await sha(item.result);
    if (chance(0.9) && typeof r.outcome === 'string') line.outcome = r.outcome;
    const ta = isObject(r.metadata) && isObject(r.metadata.tallylock_attempt) ? r.metadata.tallylock_attempt : {};
    if (chance(0.9)) for (const f of ['exit_code', 'duration_ms', 'score', 'argv']) if (f in ta) line[f] = ta[f];
    if (chance(0.03)) line.exit_code = 77;
  }
  let prev = null;
  o.ledger = [];
  for (const l of lines) {
    if (isObject(l)) l.prev_sha256 = prev;
    const text = canonicalize(l);
    prev = await sha(text);
    o.ledger.push(text);
  }
  if (chance(0.85)) o.claim = (await autoClaim(o, o.ledger)) ?? o.claim;
  if (typeof o.claim === 'string' && chance(0.3)) o.claim = mutateClaim(o.claim);
  return toBytes(o, chance(0.2));
}

async function semanticBases() {
  const out = [];
  if (existsSync(CORPUS)) {
    for (const d of readdirSync(CORPUS).sort()) {
      const file = join(CORPUS, d, 'receipt.tallylock.json');
      if (d.startsWith('valid-') && existsSync(file)) out.push(JSON.parse(readFileSync(file, 'utf8')));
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
  console.log(`seed ${SEED}: ${N} inputs, ${crashes} JS crashes, ${py ? `${compared} compared with Python, ${disagreements} disagreements` : 'PY_VERIFY_CMD not set, JS only'}`);
  console.log(`JS results by reason: ${JSON.stringify(reasons)}`);
  console.log(`report: ${join(outDir, 'report.json')}`);
  if (!KEEP && !OUT && crashes === 0 && disagreements === 0) rmSync(dir, { recursive: true, force: true });
  process.exitCode = crashes || disagreements ? 1 : 0;
}

await main();
