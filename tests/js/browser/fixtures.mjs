// Receipts for the browser tests, made the same way every time: a baseline and candidates for the
// comparison, hostile case names, one large receipt, and one with a forged timestamp. Written to .worker/made/.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { makeImportReceipt, baseLock } from '../helpers/make_import.mjs';
import { toBytes } from '../helpers/make_receipt.mjs';
import { badTokenLines, timeLines } from '../../../web/verify/proofs.js';
import { headline } from '../../../web/verify/words.js';
import { ROOT } from './server.mjs';

export const MADE = join(ROOT, '.worker', 'made');
export const HOSTILE = ['<img src=x onerror=alert(1)>', '"><script>alert(1)</script>', '[a](javascript:alert(1))', '</li><b>bold</b>', `long-${'x'.repeat(120)}`];

// The heading and the start of the time row for bad-token.json.
export const NOT_GENUINE = 'The recorded runs are intact, but a timestamp in this file is damaged or not genuine.';
export const BAD_TOKEN = ['A timestamp in this file does not check out: timestamp 1 of attempt 5 was changed after it was signed (digest).',
  'The time below comes from another timestamp, and that one checks out.',
  'Attempts 1 to 5 signed at 2026-11-08T04:16:21Z by DigiCert SHA256 RSA4096 Timestamp Responder 2026 1.'];

// The sample with only the two timestamps of its newest attempt, and another year written into the first.
function badToken() {
  const sample = JSON.parse(readFileSync(join(ROOT, 'web', 'verify', 'sample.tallylock.json'), 'utf8'));
  const head = sample.heads.at(-1);
  const token = Buffer.from(head.tsr[0], 'base64');
  token.write('2025', token.indexOf('20261108041621Z'));
  head.tsr[0] = token.toString('base64');
  return Buffer.from(JSON.stringify({ ...sample, heads: [head] }));
}

// What the page shows for a checked receipt: its heading, its integrity and its time row.
export function onShow(res) {
  const lines = timeLines(res.proofs, res.attempts_in_file);
  const more = lines.length - 200;
  return [headline(res)[0], res.integrity_text, [...badTokenLines(res.proofs), ...lines.slice(0, 200), ...(more > 0 ? [`And ${more} more lines, not shown here.`] : [])]];
}

// runs: strings of P (pass) and F (fail) per run; the first cases carry the hostile names.
async function side(tag, runs, more = {}) {
  const K = runs[0].length;
  const lock = baseLock(K, (l) => {
    l.set.case_ids = [...HOSTILE.slice(0, more.plain ? 0 : 5), ...l.set.case_ids].slice(0, K).sort((a, b) => Buffer.compare(Buffer.from(a), Buffer.from(b)));
    l.tolerance = { pass_rate: '0', cost_per_finished_task: '0', intervention_rate: '0' };
  });
  return toBytes(await makeImportReceipt({ lock, N: Math.max(20, runs.length), editPlan: (p) => { p.description = tag; if (more.plan) more.plan(p.metadata.tallylock_plan); },
    attempts: runs.map((text, i) => ({ verdict: [...text].map((c) => (c === 'P' ? 'pass' : 'fail')), exportText: `{"${tag}":${i}}`, cost: [...text].map(() => more.cost ?? '0.01') })) }));
}

export async function makeFixtures() {
  mkdirSync(MADE, { recursive: true });
  const three = (text) => [text, text, text];
  const good = 'P'.repeat(24);
  const files = {
    'baseline.json': await side('baseline', three(good)),
    'worse.json': await side('worse', three(`${'F'.repeat(6)}${'P'.repeat(18)}`), { cost: '0.02' }),
    'same.json': await side('same', three(good)),
    'one-run.json': await side('one', [`FF${'P'.repeat(22)}`]),
    // Two new cases, case-0019 and case-0020. They sort before the last old one and always fail.
    'grown.json': await side('grown', three(`${'P'.repeat(23)}FFP`)),
    'bad-token.json': badToken(),
    // About 5 MB: 100 runs of 1,300 cases.
    // A hostile one of about 7 MB: 100,000 fields in the plan, 1,000 attempts and one very long value.
    'crowd.json': await side('crowd', Array(1000).fill(good), { plain: true, plan: (tp) => {
      for (let i = 0; i < 100000; i++) tp[`field-${i}`] = i;
      tp.long = '\u05d0'.repeat(300000);
      Object.defineProperty(tp, '__proto__', { value: 'seen', enumerable: true });
    } }),
    'large.json': await side('large', Array.from({ length: 100 }, (_, i) => Array.from({ length: 1300 }, (_, k) => ((i * 7 + k * 13) % 11 === 0 ? 'F' : 'P')).join('')), { plain: true }),
  };
  for (const [name, bytes] of Object.entries(files)) writeFileSync(join(MADE, name), bytes);
  writeFileSync(join(MADE, 'wrong-online.json'), readFileSync(join(ROOT, 'tests', 'vectors', 'receipt-file', 'proofs-ots-wrong-recorded-header-online', 'receipt.tallylock.json')));
  writeFileSync(join(MADE, 'over.json'), Buffer.concat([Buffer.from('{"format":"'), Buffer.alloc(16 * 1024 * 1024, 0x61), Buffer.from('"}')]));
  return Object.fromEntries(Object.entries(files).map(([k, v]) => [k, v.length]));
}
