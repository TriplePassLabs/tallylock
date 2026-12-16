// Differential fuzz: JS verifier against the Python reference.
//
//   node tests/js/fuzz_differential.mjs [--n 1000] [--seed 1] [--out DIR] [--keep]
//
// Generates N bounded inputs (random JSON-ish bytes, random receipt-shaped
// objects, and mutated copies of corpus files), writes each to a temp dir,
// runs verifyReceiptBytes on it and, when PY_VERIFY_CMD is set, runs
// `$PY_VERIFY_CMD FILE --json` and compares the shared fields. The same seed
// always gives the same inputs. Without PY_VERIFY_CMD it only checks that the
// JS verifier never throws. Exit status 1 when any disagreement or crash.

import { mkdtempSync, writeFileSync, readFileSync, readdirSync, existsSync, statSync, mkdirSync, rmSync, appendFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { tmpdir } from 'node:os';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { verifyReceiptBytes, toExpected } from '../../web/verify/verify.js';
import { makeReceipt, toBytes } from './helpers/make_receipt.mjs';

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
  const baseFiles = await bases();
  let crashes = 0, disagreements = 0, compared = 0;
  const reasons = {};
  const report = [];
  for (let i = 0; i < N; i++) {
    const kind = int(10);
    let input;
    budget = 1 + int(200);
    if (kind < 3) input = enc(ws() + jsonish(0) + ws());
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
