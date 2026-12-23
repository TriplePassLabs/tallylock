// The page's own sentences: the verdict line of one receipt, and the comparison of two (I-4).
// Every function returns plain text built from fixed words and numbers; case IDs stay separate, as data.

import { scaled, formatThousandths, formatMillionths } from './claim.js';
import { RUNS_MIN } from './noise.js';
import { differs } from './reimport.js';

// The first thing a reader sees or hears. [sentence, class]: only a file that earns it gets 'state-ok'.
export function headline(res) {
  if (res.foreign) return ['This is not a receipt file.', 'state-warn'];
  if (res.integrity === 'broken') return ['This receipt is broken.', 'state-bad'];
  if (res.integrity === 'unsupported') return ['This page cannot check this file.', 'state-warn'];
  const but = (what, cls = 'state-bad') => [`The recorded runs are intact, but ${what}`, cls];
  const time = 'a timestamp in this file is damaged or not genuine.';
  const p = res.proofs;
  if (res.import.state === 'inconsistent') return but('the import check of this file failed.');
  if (differs(res.reimport)) return but('the case results do not follow from the export in this file.');
  if (p.proof_mismatch_kind !== null) return but(time);
  if (res.claim === 'mismatch') return but('the claim in this file does not match them.');
  if (res.claim === 'not_a_claim') return but('the claim in this file is not a TallyLock claim line.');
  if (p.damaged) return but(time);
  if ([p.time.state, p.bitcoin.state].some((s) => s === 'unsupported' || s === 'roots_damaged')) return but('some of the proofs in this file could not be checked.', 'state-warn');
  if (res.claim === 'no_claim') return ['The recorded runs are intact. This file makes no claim.', 'state-ok'];
  return ['The recorded runs are intact, and the claim in this file matches them.', 'state-ok'];
}

// After an online check: a Bitcoin proof that is not finished yet is no failed one. Never beside bad news.
export function freshBitcoin(res) {
  const b = res.proofs?.bitcoin;
  const newest = b?.items?.find((x) => x.seq === res.attempts_in_file);
  if (b?.checked_against !== 'online' || !['pending', 'insufficient_confirmations'].includes(newest?.state) || headline(res)[1] !== 'state-ok') return [];
  return ['The Bitcoin proof for the newest run is not finished yet. That is normal for some hours after a run.'];
}

export const WRITES_ONE = 'tallylock export PLAN_ID --format receipt writes one.';

const NAMES = { pass_rate: 'pass rate', cost: 'cost per finished task', interventions: 'human intervention rate' };

const count = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
// A fraction of 0 or more, in the spelling of the claim lines.
const rate = ([n, d]) => formatThousandths(scaled(n, d, 1000n));
const usd = ([n, d], bound) => `${bound ? 'at least ' : ''}${formatMillionths(scaled(n, d, 1000000n, bound))} USD`;
// p, already rounded up to 4 places, as a percentage: "0.0126" is "1.26%".
const percent = (p) => `${Number(p.replace('.', '').slice(0, -2))}.${p.slice(-2)}%`.replace(/\.?0*%$/, '%');

const REASONS = {
  not_valid: (side, foreign) => (foreign ? `The ${side} is not a receipt file, so nothing was compared${side === 'baseline' ? ' with it' : ''}. ${WRITES_ONE}`
    : `The ${side} did not pass its own check, so nothing was compared with it.`),
  no_lock: (side) => (side === null ? 'This page does not compare plain scores, which is all that receipts without a locked case list hold; '
    + 'tallylock gate CANDIDATE --baseline BASELINE --score-direction higher --no-require-timestamp --human does (use lower when less is better).'
    : `The ${side} has no locked case list and the other receipt has one, so they do not measure the same thing.`),
  different_lock: () => 'The two receipts use different locks: the case list or the rules differ. Their numbers do not measure the same thing.',
  forked: () => "Both files are the same plan, but the baseline's ledger is not an earlier copy of the candidate's. Nothing was compared.",
};

const tooFew = (c) => c.reason === 'too_few_runs';
const within = (c) => c.state === 'not_worse' && (c.notes ?? []).includes('drop_within_tolerance');
// Whose runs disagree with each other (N-8b, N-8c): 'candidate', 'baseline' or undefined.
const disagree = (c) => c.disagree?.side;
// Cases that broke for sure (test B), whatever the average did.
const broke = (c) => (c && c.broken && c.broken.significant ? c.broken.broken : 0);

// [headline, class] of the whole comparison, worst news first. The words are those of the pull request
// comment, so a reader finds the same line in both places; the rows below say which claim it is.
export function compareHeadline(got) {
  if (got.reason !== null) return ['Not compared', 'state-warn'];
  const { pass_rate: passed, interventions } = got.claims;
  const on = Object.values(got.claims).filter((c) => c !== null);
  if (on.some((c) => c.state === 'worse')) return ['Worse', 'state-bad'];
  if (on.some(tooFew)) return ['Not enough runs', 'state-warn'];
  if (on.some((c) => c.state === 'unknown')) return ['The cost is not known', 'state-warn'];
  if (on.some((c) => disagree(c) === 'candidate')) return ['The runs disagree with each other', 'state-warn'];
  if (on.some(disagree)) return ['The baseline runs disagree with each other', 'state-warn'];
  const real = on.find(within);
  if (real) return [`A real ${real === passed ? 'drop' : 'rise'}, inside your tolerance`, 'state-warn'];
  const unclear = on.some((c) => c.state === 'unclear');
  const [word, cls] = !unclear && on.some((c) => c.better) ? ['Better', 'state-ok'] : ['No clear change', unclear ? 'state-warn' : null];
  const bad = [passed, interventions].find(broke);
  if (!bad) return [word, cls];
  const n = broke(bad);
  // A case without a result in any candidate run counts as broken, but nobody ran it.
  const what = bad.no_result?.broken === n ? `${n === 1 ? 'has' : 'have'} no result` : bad === passed ? 'broke' : `now always ${n === 1 ? 'needs' : 'need'} a human`;
  return [`${word} overall, but ${count(n, 'case')} ${what}`, 'state-warn'];
}

const RARE = 'If nothing had changed, that would happen by chance';
const CANNOT_TELL = 'This check cannot tell that change from noise.';
// The normal form gives no p, only its level.
const chance = (test, level) => (test.p === null ? `${RARE} in at most ${level} of comparisons.` : `${RARE} in at most ${percent(test.p)} of comparisons.`);
// What a broken case is, for each of the two counting claims, a fixed one, and one that got worse.
const BROKE = ['passed every baseline run and no candidate run', 'needed a human in no baseline run and in every candidate run'];
const FIXED = ['passed no baseline run and every candidate run', 'needed a human in every baseline run and in no candidate run'];
const NEVER_RAN = ['had no result in any baseline run and passed every candidate run', 'had no result in any baseline run and needed a human in no candidate run'];
const FELL = ['passed less often', 'needed a human more often'];

const NAMED_MAX = 10;
// N-8c, in the words of the gate: which baseline runs hide what, and what to do.
function lookAt({ runs }, up) {
  const one = runs.length === 1;
  const more = runs.length - NAMED_MAX;
  const shown = runs.slice(0, NAMED_MAX);
  const last = more > 0 ? `${more} more` : shown.pop();
  return `Run${one ? '' : 's'} ${shown.length ? `${shown.join(', ')} and ` : ''}${last} of the baseline ${one ? 'is' : 'are'} far ${up ? 'above' : 'below'} its other runs. `
    + `Without ${one ? 'it' : 'them'}, this comparison would say that the ${NAMES[up ? 'interventions' : 'pass_rate']} got worse. Check ${one ? 'that run' : 'those runs'}, or record the baseline again.`;
}

// The sentences under one counting claim. up: the claim reads as a share that should stay low. asks: it is the one that
// says that cases were not run.
function countLines(c, cases, up, asks) {
  if (c.drop === undefined) return [];
  const flat = c.drop[0] === 0n;
  const [{ broken }, fell, k] = [c.broken, c.fell.count, Number(up)];
  const out = [flat ? `It stayed at ${rate(c.baseline)}.` : `It ${(c.drop[0] > 0n) === up ? 'rose' : 'fell'} from ${rate(c.baseline)} to ${rate(c.candidate)}.`];
  if (c.state === 'worse') {
    if (c.by.includes('D')) out.push(chance(c.test, up ? '0.5%' : '2.5%'));
    // All cases behind it: the broken ones alone would look like the only ones.
    const of = `of ${count(cases, 'case')} `;
    out.push([fell && `${broken + fell} ${of}${FELL[k]} than before.`, broken && `${broken} ${fell ? 'of them ' : of}${BROKE[k]}.`, c.by.includes('B') && chance(c.broken)].filter(Boolean).join(' '));
  }
  if (disagree(c) === 'baseline') out.push(lookAt(c.disagree, up));
  else if (disagree(c)) out.push(`The ${up ? 'rise' : 'drop'} is more than case noise explains, but the runs disagree with each other. Something such as an outage may have hit some of them. Run it again.`);
  else if (c.state === 'unclear') out.push(CANNOT_TELL);
  if (c.notes.includes('cases_broken')) out.push(`Look at the list below: ${count(broken, 'case')} ${BROKE[k]}. That is more than chance explains, though other cases improved.`);
  if (asks) {
    const n = c.no_result.count;
    out.push(`${count(n, 'case')} ${n === 1 ? 'has' : 'have'} no result in any candidate run. ${n === 1 ? 'Was it' : 'Were they'} taken out of the eval? `
      + 'Then write a new lock, but first check whether anything else got worse: a new lock would hide it.');
  }
  if (c.notes.includes('drop_within_tolerance')) out.push(`This is a real ${up ? 'rise' : 'drop'}, more than chance explains. It is inside the tolerance of ${rate(c.tolerance)} set in the lock.`);
  if (tooFew(c) && c.enough) {
    out.push(c.seen === null ? `This check could miss a loss even if every one of the ${cases} cases broke.`
      : `This check would usually notice a loss only if ${c.seen} of ${cases} cases that always ${up ? 'went without a human' : 'passed'} broke. That is too coarse to call it fine.`, `Record at least ${c.needed} runs a side: for cases like these that should be enough.`);
  }
  return out;
}

function costLines(c) {
  if (c.bounds === undefined) return [];
  if (c.baseline === null) return ['The baseline finished no task, so there is no cost to compare with.'];
  if (c.bounds[0]) return ['Some costs in the baseline are unknown, so its cost per finished task is not known.'];
  if (c.candidate === null) return ['The candidate finished no task.'];
  const same = c.baseline[0] * c.candidate[1] === c.candidate[0] * c.baseline[1];
  const out = [same ? `It stayed at ${usd(c.baseline)}.` : `It went from ${usd(c.baseline)} to ${usd(c.candidate, c.bounds[1])}.`];
  if (c.state === 'worse') out.push(`${RARE} in about 0.5% of comparisons.`);
  if (c.state === 'unclear') out.push(CANNOT_TELL);
  if (within(c)) out.push(`This is a real rise, more than chance explains. It is inside the tolerance of ${rate([c.tolerance[0] * 100n, c.tolerance[1]])}% set in the lock.`);
  if (tooFew(c) && c.enough) out.push(Math.min(...c.usable) < RUNS_MIN ? `Fewer than ${RUNS_MIN} runs on a side finished a task.` : 'The cost differs from run to run so much that a real rise could hide in it. Use more runs.');
  else if (c.state === 'unknown') out.push('Some costs in the candidate are unknown.');
  return out;
}

const WORDS = { worse: ['Worse.', 'state-bad'], unclear: ['No clear change.', 'state-warn'], unknown: ['Not known.', 'state-warn'], not_worse: ['No clear change.', null] };
const warned = ([word, cls], c) => [word, cls ?? (broke(c) ? 'state-warn' : null)];
const enoughRuns = ({ runs }) => Math.min(runs.baseline, runs.candidate) >= RUNS_MIN;

// One entry per claim the lock turns on: {name, word, cls, lines}.
export function claimRows(got) {
  if (got.claims === null) return [];
  // Once, with the first claim that looks worse.
  const asks = Object.values(got.claims).find((c) => c?.no_result && (['worse', 'unclear'].includes(c.state) || c.notes.includes('cases_broken')));
  return Object.entries(got.claims).filter(([, c]) => c !== null).map(([key, found]) => {
    const c = { ...found, enough: enoughRuns(got) };
    const [word, cls] = tooFew(c) ? ['Not enough runs.', 'state-warn'] : c.better ? ['Better.', broke(c) ? 'state-warn' : 'state-ok']
      : disagree(c) ? [disagree(c) === 'baseline' ? 'The baseline runs disagree with each other.' : 'The runs disagree with each other.', 'state-warn']
        : within(c) ? [`A real ${key === 'pass_rate' ? 'drop' : 'rise'}, inside your tolerance.`, 'state-warn'] : warned(WORDS[c.state], c);
    return { name: NAMES[key][0].toUpperCase() + NAMES[key].slice(1), word, cls, lines: key === 'cost' ? costLines(c) : countLines(c, got.cases, key === 'interventions', found === asks) };
  });
}

// No case broke, and how the cases that passed every baseline run did. One that then failed a candidate run is among
// those that passed less often. When that list was cut, or an attempt gave no results, the page says only what is always true.
function held({ cases, claims, runs, failed }, { broken: { steady }, fell }) {
  const every = !fell.left_out && !failed.baseline && !failed.candidate && fell.cases.every((r) => r.baseline < runs.baseline);
  const all = steady > 1 && steady === cases;
  const start = claims.interventions?.broken?.broken ? '' : 'No case broke. ';
  if (every && all) return `${start}All ${cases} cases passed every run on both sides.`;
  return `${start}${all ? 'All' : `${steady} of`} ${count(cases, 'case')} passed every ${failed.baseline ? 'completed ' : ''}baseline run, and ${steady === 1 ? 'it' : 'each of them'} passed ${every ? 'every candidate run too' : 'at least one candidate run'}.`;
}

// Which cases moved, for the two counting claims, in the words of `tallylock compare --claims`: {title, note, rows,
// more}. A row is a case ID, which is text from the file, and what follows it.
export function caseLists(got) {
  return ['pass_rate', 'interventions'].flatMap((key, up) => {
    const c = got.claims?.[key];
    if (!c?.fell) return [];
    const { baseline: a, candidate: b } = got.runs;
    const { broken, steady, significant } = c.broken;
    const n = c.fell.count;
    const gone = c.no_result?.cases ?? [];
    const named = (title, all, ids) => ({ title, rows: ids.map((id) => [id, gone.includes(id) ? ': no result in any candidate run' : '']), more: all - ids.length });
    const { ids: fixed, left_out: more, no_result: never = { count: 0, cases: [] } } = c.newly_fixed;
    return [
      // So few can also be chance (test B).
      named(`${significant ? '' : 'Possibly broken. '}Cases that ${BROKE[up]}`, broken, c.newly_broken.ids),
      !up && !broken && steady && enoughRuns(got) && !disagree(c) && { rows: [], note: held(got, c) },
      c.state !== 'unknown' && { title: `${broken ? 'Other c' : 'C'}ase${n === 1 ? '' : 's'} that ${FELL[up]}`,
        note: `${n === 1 ? 'One' : 'The largest moves come first, and one'} case alone can also move by chance.`,
        rows: c.fell.cases.slice(0, NAMED_MAX).map((r) => [r.case, `: ${r.baseline} of ${count(a, 'run')} before, ${gone.includes(r.case) ? 'no result now' : `${r.candidate} of ${b} now`}`]), more: Math.max(0, n - NAMED_MAX) },
      // A case that no baseline run has a result for did not fail there.
      named(`Cases that ${FIXED[up]}`, fixed.length + more - never.count, fixed.filter((id) => !never.cases.includes(id))),
      named(`Cases that ${NEVER_RAN[up]}`, never.count, never.cases),
    ].filter((list) => list && (list.rows.length || list.more || !list.title));
  });
}

const COPIES_MAX = 20;
// What stands behind the verdict and what the comparison could have seen (N-17).
export function compareNotes(got) {
  if (got.reason !== null) return [REASONS[got.reason](got.side, got.foreign)];
  const { baseline: a, candidate: b } = got.runs;
  const out = [`Compared ${count(b, 'run')} of the candidate with ${count(a, 'run')} of the baseline, on ${count(got.cases, 'case')} in the locked set.`];
  const n = got.added_cases;
  if (n) {
    out.push(`${count(n, 'case')} ${n === 1 ? 'is' : 'are'} new in the candidate and passed ${got.added_passed} of ${count(n * b, 'time')}. `
      + `The baseline does not have ${n === 1 ? 'it, so it was' : 'them, so they were'} not compared, and the numbers here are those of the other ${count(got.cases, 'case')}.`
      + (got.data_changed ? ' The test data changed with it. This page cannot see whether the old cases are still the same there.' : ''));
  }
  if (got.same_plan) out.push("Both files are the same plan. Only the runs after the baseline's last run count as the candidate's.");
  for (const c of got.copies.slice(0, COPIES_MAX)) out.push(`Candidate attempt ${c.seq} holds the same results file as baseline attempt ${c.same_as}. It is a copy, not a new run, so nothing was tested again.`);
  if (got.copies.length > COPIES_MAX) out.push(`And ${got.copies.length - COPIES_MAX} more copies like these.`);
  if (!enoughRuns(got)) {
    out.push(`Each side needs at least ${RUNS_MIN} completed runs, and 5 is better. Fewer runs cannot tell a bad day from a bad version, so this is not a pass and not a fail.`);
    return out;
  }
  const { seen } = got.claims.pass_rate;
  if (seen !== null) out.push(`This check would usually notice if ${seen} of ${count(got.cases, 'case')} that always passed broke.`);
  if (Math.min(a, b) < 5) out.push('With 5 runs on each side it would notice smaller losses.');
  out.push('When nothing changed, the runs are independent and both sides have equally many, at most 5% of comparisons say "worse". Runs that go bad together, as in an outage, can raise that.');
  return out;
}

// The outcome of one attempt in the list. The next run records an attempt whose TallyLock was killed, with
// exit code -9 because nobody saw the real one, and without files.
export function outcomeText(a) {
  if (!a.recovered) return a.outcome;
  const lost = a.outcome === 'aborted' && a.exit_code === -9 && a.artifacts.length === 0;
  return `${a.outcome} (recovered after a crash)${lost ? ': TallyLock stopped before it could record this run, so its result is not known and no file was kept' : ''}`;
}
export const P_54cac57d = true; // see version.js
