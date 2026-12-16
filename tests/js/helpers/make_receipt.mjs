// Builds valid TallyLock receipt files for tests, with hooks to edit any part
// before or after hashing. It uses the verifier's own canonical encoder and
// hashing, so it checks predicates and stage order, not those primitives;
// the shared corpus checks the primitives against the Python reference.

import { canonicalize } from '../../../web/verify/canonical.js';
import { sha256Hex, merkleRoot, toHex } from '../../../web/verify/sha256.js';
import { encodeBase64 } from '../../../web/verify/base64.js';
import { utf8Encode } from '../../../web/verify/strict-json.js';
import { tally, formatThousandths } from '../../../web/verify/claim.js';

const enc = (s) => utf8Encode(s);
const utf8Compare = (a, b) => {
  const x = enc(a), y = enc(b);
  const n = Math.min(x.length, y.length);
  for (let i = 0; i < n; i++) if (x[i] !== y[i]) return x[i] - y[i];
  return x.length - y.length;
};

export const ARGV = ['python', 'eval.py', '--seed', '1'];

export function basePlan(N, edit) {
  const plan = {
    format: 'prove.manifest.v1',
    nonce: '0123456789abcdef0123456789abcdef',
    name: 'demo plan',
    description: 'test plan',
    profile: 'artifacts-v1',
    attempts: Array.from({ length: N }, (_, i) => ({ id: `run-${i + 1}`, sample_ids: [] })),
    dataset: { name: 'demo-data', sha256: null },
    model: { id: 'demo-model', evidence: 'self_declared', sha256: null },
    harness: { name: 'demo', revision: '1', config: {} },
    generation: { prompt_sha256: null, parameters: {} },
    scorer: { profile: 'recorded-only-v1', revision: '1' },
    analysis: { revision: '1', plan_sha256: null },
    budget: { max_calls: null, max_input_tokens: null, max_output_tokens: null },
    stopping_rule: 'run all attempts',
    metadata: {
      tallylock_plan: {
        format: 'tallylock.plan.v1',
        plan_number: 3,
        max_attempts: N,
        argv: ARGV.slice(),
        git_head: 'a'.repeat(40),
        setup: { notes: 'setup notes' },
      },
    },
  };
  if (edit) edit(plan);
  return plan;
}

// attempts: [{ outcome, score: {numerator, denominator} | null, recovered, files }]
export async function makeReceipt(opts = {}) {
  const specs = opts.attempts ?? [{ outcome: 'completed', score: { numerator: 3, denominator: 4 } }];
  const N = opts.N ?? specs.length;
  const plan = basePlan(N, opts.editPlan);
  const planText = opts.planText ?? canonicalize(plan);
  const planId = opts.planId ?? (await sha256Hex(enc(planText)));
  const ledger = [];
  const attempts = [];
  let prev = null;
  for (let i = 0; i < specs.length; i++) {
    const sp = specs[i];
    const seq = i + 1;
    const attemptId = `run-${seq}`;
    const resultAttemptId = sp.resultAttemptId ?? attemptId;
    const files = sp.files ?? [{ path: `out/answer-${seq}.txt`, content: `answer ${seq}` }];
    const inventory = {};
    for (const f of files) {
      inventory[f.path] = { sha256: await sha256Hex(enc(f.content)), bytes: enc(f.content).length, media_type: 'text/plain', role: 'output' };
    }
    let score = null;
    let scoreBytes = null;
    const aggScore = sp.score === undefined ? null : sp.score;
    const hasScoreFile = aggScore !== null || sp.scoreFileWithoutAggregate;
    if (hasScoreFile) {
      scoreBytes = enc(sp.scoreContent ?? `{"score":${seq}}`);
      const digest = await sha256Hex(scoreBytes);
      const declared = scoreBytes.length + (sp.scoreBytesDelta ?? 0);
      inventory['score.json'] = { sha256: digest, bytes: declared, media_type: 'application/json', role: 'score' };
      score = { path: 'score.json', sha256: digest, bytes: declared, profile: 'recorded-only-v1', aggregate: aggScore };
    }
    const outcome = sp.outcome ?? 'completed';
    const reason = outcome === 'completed' ? null : 'stopped early';
    const paths = Object.keys(inventory).sort(utf8Compare);
    const events = paths.map((p, k) => ({
      format: 'prove.event.v1', registration_id: planId, attempt_id: resultAttemptId, index: k, kind: 'artifact',
      path: p, sha256: inventory[p].sha256, bytes: inventory[p].bytes,
    }));
    events.push({ format: 'prove.event.v1', registration_id: planId, attempt_id: resultAttemptId, index: paths.length, kind: 'attempt_end', outcome, reason });
    const eventLines = events.map((e) => canonicalize(e));
    let records = eventLines.map((l) => l + '\n').join('');
    const argv = sp.argv ?? ARGV.slice();
    const lineScore = aggScore;
    const result = {
      format: 'prove.result.v1', registration_id: planId, attempt_id: resultAttemptId, profile: 'artifacts-v1',
      outcome, reason, inventory,
      records: {
        path: 'records.jsonl', sha256: await sha256Hex(enc(records)), bytes: enc(records).length,
        count: events.length, tree_algorithm: 'rfc9162-sha256', root: toHex(await merkleRoot(eventLines.map(enc))),
      },
      resources: { calls: null, input_tokens: null, output_tokens: null, reasoning_tokens: null, cached_tokens: null, duration_ms: null },
      score,
      metadata: {
        tallylock_attempt: { format: 'tallylock.attempt.v1', exit_code: sp.exitCode ?? 0, duration_ms: 1000 + seq, score: lineScore, argv },
      },
    };
    if (opts.editResult) opts.editResult(result, i);
    const resultText = canonicalize(result);
    const line = {
      format: sp.recovered ? 'tallylock.ledger-recovered-entry.v1' : 'tallylock.ledger-entry.v1',
      plan_id: planId, seq, attempt_id: attemptId, receipt_id: await sha256Hex(enc(resultText)),
      outcome, exit_code: sp.exitCode ?? 0, duration_ms: 1000 + seq, score: lineScore, argv, prev_sha256: prev,
    };
    if (opts.editLine) opts.editLine(line, i);
    const lineText = canonicalize(line);
    prev = await sha256Hex(enc(lineText));
    ledger.push(lineText);
    attempts.push({
      attempt_id: attemptId, result: resultText, records,
      score_artifact: scoreBytes === null ? null : encodeBase64(scoreBytes), outputs: null,
    });
  }
  const outer = {
    format: 'tallylock.receipt-file.v1', plan_id: planId, plan: planText, ledger, attempts,
    heads: opts.heads ?? [], claim: null,
    label: opts.label ?? { title: 'Demo receipt', submitted_by: 'tester', links: ['https://example.com/x'] },
  };
  if (opts.claim === 'auto' || opts.claim === undefined) {
    outer.claim = await autoClaim(outer, ledger);
  } else {
    outer.claim = opts.claim;
  }
  if (opts.editOuter) await opts.editOuter(outer);
  return outer;
}

export async function autoClaim(outer, ledger) {
  const lines = ledger.map((l) => JSON.parse(l));
  // Deliberately broken test files may hold scores the tally cannot use.
  let t;
  try { t = tally(lines); } catch { return null; }
  const head = await sha256Hex(enc(ledger[ledger.length - 1]));
  const tp = JSON.parse(outer.plan).metadata.tallylock_plan ?? { plan_number: 1 };
  const interval = t.half === null ? '(no interval' : `± ${formatThousandths(t.half)} (95% CI`;
  const unscored = t.unscored > 0 ? `, ${t.unscored} unscored` : '';
  return `${formatThousandths(t.best)} best of ${t.runs} runs; adjusted ${formatThousandths(t.mean)} ${interval}, ` +
    `${t.completed} completed, ${t.failed} failed${unscored}); plan ${outer.plan_id.slice(0, 8)} ` +
    `(${tp.plan_number} of 7 in repo); ledger ${head.slice(0, 8)}; tallylock check`;
}

export const toBytes = (outer, pretty = false) => enc(pretty ? JSON.stringify(outer, null, 2) : JSON.stringify(outer));

// Re-chain ledger lines after editing them as objects (keeps hashes consistent).
export async function rechain(outer, editLines) {
  const lines = outer.ledger.map((l) => JSON.parse(l));
  editLines(lines);
  let prev = null;
  outer.ledger = [];
  for (const l of lines) {
    if (l && typeof l === 'object' && 'prev_sha256' in l) l.prev_sha256 = prev;
    const text = canonicalize(l);
    prev = await sha256Hex(enc(text));
    outer.ledger.push(text);
  }
}
