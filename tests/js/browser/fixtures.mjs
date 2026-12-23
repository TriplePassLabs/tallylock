// Receipts for the browser tests, made the same way every time: a baseline and candidates for the
// comparison, hostile case names, one large receipt, and one with a forged timestamp. Written to .worker/made/.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { makeImportReceipt, baseLock } from '../helpers/make_import.mjs';
import { toBytes } from '../helpers/make_receipt.mjs';
import { zipOf } from '../helpers/make_zip.mjs';
import { badTokenLines, timeLines } from '../../../web/verify/proofs.js';
import { headline } from '../../../web/verify/words.js';
import { ROOT } from './server.mjs';

export const MADE = join(ROOT, '.worker', 'made');
export const HOSTILE = ['<img src=x onerror=alert(1)>', '"><script>alert(1)</script>', '[a](javascript:alert(1))', '</li><b>bold</b>', `long-${'x'.repeat(120)}`];

// The lists for worse.json beside baseline.json: six broken cases, then ten of the twelve that passed less often.
const id = (i) => `case-${String(i).padStart(4, '0')}`;
export const MOVED = [HOSTILE[1], HOSTILE[3], ...[0, 1, 2, 3].map(id), `${HOSTILE[4]}: 3 of 3 runs before, 1 of 3 now`,
  ...[HOSTILE[0], HOSTILE[2], ...[4, 5, 6, 7, 8, 9, 10].map(id)].map((name) => `${name}: 3 of 3 runs before, 2 of 3 now`)];

// The same for gone.json, where one case failed and three have no result: the broken ones, and those that now always need a
// human. And with the two files the other way round.
const NOT_RUN = [HOSTILE[1], id(0), HOSTILE[4]];
const marked = NOT_RUN.map((name) => `${name}: no result now`);
export const GONE = [marked[0], marked[1], id(1), marked[2], ...marked];
export const BACK = ['Fixed case: 1', id(1), 'Cases without a result before: 3', ...NOT_RUN, 'Cases that need no human now, and had no result before: 3', ...NOT_RUN];

// The warning for errors.json, where nine cases were an error in every run and three in one.
export const ERRORS = '30 of 72 results now are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits before you look at the cases.';
// The warning for easy.json beside strict.json. One name of a metric looks like markup and turns the writing direction, and one has
// no place to break and is too long to show.
const [TONE, REFUND] = ['<b>Tone</b>\u202e [GEval]', `Refund_${'policy'.repeat(32)}`];
export const METRICS = `The DeepEval metrics of the cases are not the same on both sides: “<b>Tone</b>\\u{202E} [GEval]” 0.7 before, 0.5 now (24 cases); “${REFUND.slice(0, 80)} … (119 more characters)” marked flaky now, not before (24 cases); “Contains” only now (12 cases). An easier metric can look like a better version, and a harder one like a worse version. Look at that change first.`;
// The line after it, and the one about the sample in its own place: these records have room for more runs than the files hold.
export const CUT = 'Both records have room for 20 runs, and 3 are in each file. Later runs may have been left out.';
export const SAMPLE_CUT = 'This record has room for 100 runs, and 5 are in this file. Later runs may have been left out.';

// The first line for the sample, and for a receipt of so many runs that has all of them and no timestamp.
export const SAMPLE_SAYS = 'These 5 runs have not changed since 8 November 2026.';
export const allOf = (n) => `All ${n} runs of this record are here, but with no checked time.`;

// The start of the time row for bad-token.json. Its heading is SAID.timestamp.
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

// runs: strings of P (pass), F (fail), E (error) and M (no result) per run; the first cases carry the hostile names.
async function side(tag, runs, more = {}) {
  const K = runs[0].length;
  const lock = baseLock(K, (l) => {
    l.set.case_ids = [...HOSTILE.slice(0, more.plain ? 0 : 5), ...l.set.case_ids].slice(0, K).sort((a, b) => Buffer.compare(Buffer.from(a), Buffer.from(b)));
    l.tolerance = { pass_rate: '0', cost_per_finished_task: '0', intervention_rate: '0' };
    if (more.metrics) Object.assign(l, { profile: 'deepeval-test-run-v2', cost: null, interventions: null, pass_rule: { conditions: [{ name: 'success', source: 'any', test: '==', value: '1' }] } });
  });
  // metrics: [name, threshold, flaky, the first so many cases that have it].
  const editCr = more.metrics && ((cr) => {
    const metrics = more.metrics.map(([name, threshold, flaky]) => ({ name, threshold, flaky }));
    cr.tool = { success: cr.verdict.map((v) => v === 'pass'), metrics, case_metrics: cr.verdict.map((_, k) => more.metrics.flatMap(([, , , cases], i) => (k < cases ? [i] : []))) };
  });
  const [verdicts, missing] = [{ P: 'pass', F: 'fail', E: 'error', M: 'missing' }, (c, value) => (c === 'M' ? null : value)];
  return toBytes(await makeImportReceipt({ lock, N: Math.max(20, runs.length), editPlan: (p) => { p.description = tag; if (more.plan) more.plan(p.metadata.tallylock_plan); },
    attempts: runs.map((text, i) => ({ verdict: [...text].map((c) => verdicts[c]), exportText: `{"${tag}":${i}}`, cost: [...text].map((c) => missing(c, more.cost ?? '0.01')), editCr })) }));
}

export async function makeFixtures() {
  mkdirSync(MADE, { recursive: true });
  const three = (text) => [text, text, text];
  const good = 'P'.repeat(24);
  const files = {
    'baseline.json': await side('baseline', three(good)),
    'worse.json': await side('worse', [`${'F'.repeat(17)}${'P'.repeat(6)}F`, `FFPPFFFF${'P'.repeat(15)}F`, `FFPPFFFF${'P'.repeat(16)}`], { cost: '0.02' }),
    'same.json': await side('same', three(good)),
    'gone.json': await side('gone', three(`MPPPMF${'P'.repeat(17)}M`)),
    'errors.json': await side('errors', [`${'E'.repeat(9)}EPPE${'P'.repeat(11)}`, `${'E'.repeat(9)}PEPP${'P'.repeat(11)}`, `${'E'.repeat(9)}PPPP${'P'.repeat(11)}`]),
    'strict.json': await side('strict', three(`${'F'.repeat(6)}${'P'.repeat(18)}`), { metrics: [[TONE, '0.7', false, 24], [REFUND, '0.5', false, 24]] }),
    'easy.json': await side('easy', three(good), { metrics: [[TONE, '0.5', false, 24], ['Contains', '1', false, 12], [REFUND, '0.5', true, 24]] }),
    'one-run.json': await side('one', [`FF${'P'.repeat(22)}`]),
    // Two new cases, case-0019 and case-0020. They sort before the last old one and always fail.
    'grown.json': await side('grown', three(`${'P'.repeat(23)}FFP`)),
    'bad-token.json': badToken(),
    // As GitHub hands out the files of a check: compressed, with the sizes behind the data.
    'from-github.zip': zipOf([['tallylock-release-gate.json', Buffer.from('{}')], ['tallylock-release-de3de50a.tallylock.json', readFileSync(join(ROOT, 'web', 'verify', 'sample.tallylock.json'))]]
      .map(([name, data]) => ({ name, data, deflate: true, behind: true }))),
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
