// Builds step 2 import receipts for tests: a plan with a lock, completed attempts with a
// case-results score artifact and an import-source export, and the claim tail fields.

import { makeReceipt, toBytes } from './make_receipt.mjs';
import { canonicalize } from '../../../web/verify/canonical.js';
import { sha256Hex } from '../../../web/verify/sha256.js';
import { utf8Encode } from '../../../web/verify/strict-json.js';
import { verifyReceiptBytes } from '../../../web/verify/verify.js';
import { toExpected } from './expected.mjs';

const enc = (s) => utf8Encode(s);
const digest = async (v) => sha256Hex(enc(canonicalize(v)));

export const caseIds = (K) => Array.from({ length: K }, (_, i) => `case-${String(i).padStart(4, '0')}`);

export function baseLock(K = 4, edit) {
  const lock = {
    format: 'tallylock.lock.v1',
    profile: 'phoenix-experiment-v1',
    set: { name: 'regression set', tool_ref: 'dataset v3', content_sha256: null, case_count: K, case_ids: caseIds(K) },
    pass_rule: { conditions: [{ name: 'correct', source: 'any', test: '>=', value: '1' }] },
    cost: { currency: 'USD', basis: 'tool_docs', scope: 'task' },
    interventions: { matchers: [{ field: 'span_name', equals: 'human_approval' }] },
    options: {},
    tolerance: { pass_rate: '0.02', cost_per_finished_task: '0.05', intervention_rate: '0.01' },
  };
  if (edit) edit(lock);
  return lock;
}

// One attempt's case results. a: {verdict, cost, interventions, runRef, exportText, editCr}.
async function caseResults(lock, lockHex, a, files) {
  const v = a.verdict;
  const cr = {
    format: 'tallylock.case-results.v1',
    lock_sha256: lockHex,
    profile: lock.profile,
    importer: '0.2.0b1',
    source: { files, declared: { tool_version: null, run_ref: a.runRef ?? null, dataset_ref: null }, ignored_keys: [] },
    verdict: v,
    error: v.map((x) => (x === 'error' ? 'task_error' : null)),
    human: v.map(() => false),
    cost: lock.cost === null ? null : a.cost ?? v.map((x) => (x === 'missing' ? null : '0')),
    interventions: lock.interventions === null ? null : a.interventions ?? v.map((x) => (x === 'missing' ? null : 0)),
    extra_rows: 0,
    tool_disagreements: 0,
    aggregate: { numerator: v.filter((x) => x === 'pass').length, denominator: v.length },
  };
  if (a.editCr) a.editCr(cr);
  return cr;
}

// attempts: [{outcome, reason, exitCode, verdict, cost, interventions, runRef, exportText, editCr, scoreText, noScore, editResult}].
// lock: null for a plan without a lock (then every attempt is a plain 1A attempt).
export async function makeImportReceipt({ lock, attempts, N, editPlan }) {
  const lockHex = lock ? await digest(lock) : null;
  const specs = [];
  for (let i = 0; i < attempts.length; i++) {
    const a = attempts[i];
    // A run whose TallyLock was killed, as the next run records it.
    if (a.killed) {
      specs.push({ outcome: 'aborted', recovered: true, exitCode: -9, files: [], score: null });
      continue;
    }
    const outcome = a.outcome ?? 'completed';
    const exportText = a.exportText ?? `{"export":${i + 1}}`;
    const files = [{ path: 'import/1-export.json', content: exportText }];
    const spec = { outcome, files, score: null, reason: a.reason, exitCode: a.exitCode };
    if (outcome === 'completed' && !a.noScore && lock) {
      const src = [{ path: 'import/1-export.json', sha256: await sha256Hex(enc(exportText)), bytes: enc(exportText).length }];
      const cr = await caseResults(lock, lockHex, a, src);
      spec.scoreContent = a.scoreText ?? canonicalize(cr);
      spec.score = a.aggregate ?? { numerator: a.verdict.filter((x) => x === 'pass').length, denominator: a.verdict.length };
    } else if (a.scoreText) {
      spec.scoreContent = a.scoreText;
      spec.score = { numerator: 0, denominator: 1 };
    }
    specs.push(spec);
  }
  return makeReceipt({
    N,
    attempts: specs,
    claim: null,
    editPlan: (p) => {
      if (lock) p.metadata.tallylock_plan.lock = lock;
      if (editPlan) editPlan(p);
    },
    editResult: (r, i) => {
      for (const [p, e] of Object.entries(r.inventory)) if (p.startsWith('import/')) e.role = 'import-source';
      if (attempts[i].editResult) attempts[i].editResult(r);
    },
  });
}

// The shared end of every import segment, from "via" on, as the file holds it.
export async function tailOf(outer) {
  const lock = JSON.parse(outer.plan).metadata.tallylock_plan.lock;
  const head = await sha256Hex(enc(outer.ledger[outer.ledger.length - 1]));
  return `via ${lock.profile}; lock ${(await digest(lock)).slice(0, 8)} (${lock.set.case_count} cases); `
    + `plan ${outer.plan_id.slice(0, 8)} (3 of 7 in repo); ledger ${head.slice(0, 8)}; tallylock check`;
}

export const ruleOf = async (outer) => (await digest(JSON.parse(outer.plan).metadata.tallylock_plan.lock.interventions)).slice(0, 8);

export async function check(outer, claim) {
  if (claim !== undefined) outer.claim = claim;
  return toExpected(await verifyReceiptBytes(toBytes(outer)));
}

export async function checkFull(outer, claim) {
  if (claim !== undefined) outer.claim = claim;
  return verifyReceiptBytes(toBytes(outer));
}

// Verdict arrays: counts of each verdict in the order pass, fail, error, missing.
export const verdicts = ({ pass = 0, fail = 0, error = 0, missing = 0 }) => [
  ...Array(pass).fill('pass'), ...Array(fail).fill('fail'), ...Array(error).fill('error'), ...Array(missing).fill('missing'),
];
