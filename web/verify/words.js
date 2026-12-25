// The page's own sentences: the verdict line of one receipt, and the comparison of two (I-4).
// Fixed words and numbers: case IDs, and names from a file, come in as data.

import { scaled } from './claim.js';
import { RUNS_MIN } from './noise.js';
import { differs } from './reimport.js';
import { readSetup } from './protocol.js';

// Why a file is broken: its first line, and the reason in words. tallylock verify has the same words, from
// tests/vectors/display/verdict.json.
const [CHANGED, DAMAGED] = ['This file was changed after it was made', 'This file is damaged or not complete'];
const BROKEN = {
  malformed: [DAMAGED, 'it is not in the form of a receipt file'],
  plan_invalid: [CHANGED, 'its plan was changed or is not valid'],
  duplicated: [CHANGED, 'a recorded run is in it twice'],
  removed: [CHANGED, 'a recorded run is missing'],
  reordered: [CHANGED, 'its recorded runs are out of order'],
  edited: [CHANGED, 'a recorded result or entry was changed or is missing'],
  too_many: [CHANGED, 'it holds more runs than its record has room for'],
  receipt_invalid: [CHANGED, 'the record of a run was changed or is not valid'],
  artifact_mismatch: [CHANGED, 'a score file or an output file was changed or is missing'],
  head_invalid: [DAMAGED, 'a timestamp entry is not in the right form, or it belongs to a run that is not in the file'],
  label_invalid: [DAMAGED, 'its label is not in the right form'],
};
// Whatever the reason: a file of a later version gets here with nobody having changed it.
const OTHER_FORMAT = ['This file is damaged, or a later version of TallyLock made it', 'a format name in it is not one that this page knows'];
const otherFormat = ({ field }) => (field ?? '').split('.').pop() === 'format';
const broken = (res) => (otherFormat(res) ? OTHER_FORMAT : BROKEN[res.reason]);

export const whatDoesNotFit = (res) => broken(res)[1];

// The first thing a reader sees or hears, as [sentence, class]. A file that passes has no colour: a stranger took one for a seal.
export function headline(res) {
  if (res.foreign) return ['This is not a receipt file.', 'state-warn'];
  if (res.integrity === 'broken') return [`${broken(res)[0]}.`, 'state-bad'];
  if (res.integrity === 'unsupported') return ['This page cannot check this file.', 'state-warn'];
  return fault(res) ?? [opening(res.attempts_in_file, res.max_attempts, ...checkedTimes(res)).first, null];
}

// What is wrong with an intact file, the worst first, as [sentence, class], or null.
function fault(res) {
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
  return null;
}

// The SHA-256 of nothing: there were no changes that were not committed.
export const NOTHING = 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855';
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const dayOf = (at) => `${Number(at.slice(8, 10))} ${MONTHS[Number(at.slice(5, 7)) - 1]} ${at.slice(0, 4)}`;
const blockDay = (block) => dayOf(new Date(block.time * 1000).toISOString());
// The signature and the Bitcoin block that count, each for the newest run that it covers (seq), or null.
const checkedTimes = ({ proofs: { time, bitcoin } }) => [time.pick ?? null, bitcoin.items?.find((x) => x.seq === bitcoin.seq) ?? null];

// The first line of a file with nothing wrong and those right below it, by name. M of the N runs that the record has room for are
// in the file. A time counts only when it was checked.
export function opening(M, N, signed, block) {
  const these = M === 1 ? 'this run' : 'these runs';
  const here = M < N ? null : M === 1 ? 'The one run of this record is here' : `All ${M} runs of this record are here`;
  const fit = here ?? (M === 1 ? '1 run whose parts fit together' : `${M} runs that fit together`);
  const covered = Math.max(signed?.seq ?? 0, block?.seq ?? 0);
  const named = signed?.seq === covered ? signed : null;
  const since = covered ? `not changed since ${named ? dayOf(named.time) : blockDay(block)}.` : '';
  const lines = {};
  if (covered === 0) {
    lines.first = `${fit}, but with no checked time.`;
    lines.time = 'A file that somebody rewrote from start to end would look the same.';
  } else if (covered < M) {
    lines.first = `${fit}, but the newest has no checked time.`;
    lines.time = `The first ${covered === 1 ? 'run has' : `${covered} runs have`} ${since} If somebody rewrote what came later, it would look the same.`;
  } else {
    lines.first = here ? `${here}, and ${M === 1 ? 'it has' : 'they have'} ${since}` : `${M === 1 ? 'This run has' : `These ${M} runs have`} ${since}`;
    lines.time = named ? `Signed at ${named.time.slice(0, 10)} ${named.time.slice(11, 16)} UTC by ${named.signer}. The date is that service's word.`
      : `The date is that of Bitcoin block ${block.height}, which holds a hash of ${these}.`;
    if (named && block?.seq === M) lines.block = `A Bitcoin block of ${blockDay(block)} holds a hash of ${these} too.`;
  }
  if (M < N) lines.left_out = `This record has room for ${N} runs, and ${M} ${M === 1 ? 'is' : 'are'} in this file. Later runs may have been left out.`;
  lines.limits = 'This file does not show who ran this, what really ran, or how many other tries there were.';
  return lines;
}

// What stands right below the first line, [sentence, class], only what applies.
export function belowHeadline(res) {
  if (res.integrity === 'broken' && !res.foreign) {
    return [[`What does not fit: ${whatDoesNotFit(res)}.`, null], [`Do not use its numbers. ${otherFormat(res) ? 'Reload this page, because a saved copy of it can be older than the file. If that does not help, get' : 'Get'} the file again from where you found it, and check that one.`, null]];
  }
  if (res.integrity !== 'intact') return [];
  const times = checkedTimes(res);
  const { time, block, left_out: left, limits } = opening(res.attempts_in_file, res.max_attempts, ...times);
  const missing = left ? [[left, 'state-warn']] : [];
  // Beside bad news the date has no sentence that it belongs to, and it stands under "Every detail".
  if (fault(res)) return missing;
  // No checked time on the newest run is worse than last runs that were left out.
  const weak = !times.some((x) => x?.seq === res.attempts_in_file);
  return [[block ? `${time} ${block}` : time, weak ? 'state-warn' : null], ...freshBitcoin(res).map((text) => [text, null]), ...missing, [limits, null]];
}

// The place of one file in a comparison: its first line, and the one about runs that may be missing.
export function inShort(res) {
  const left = res.integrity === 'intact' && opening(res.attempts_in_file, res.max_attempts, null, null).left_out;
  return left ? `${headline(res)[0]} ${left}` : headline(res)[0];
}

const count = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

const capital = (text) => text[0].toUpperCase() + text.slice(1);

// Why a run gave no results, as the gate says it. The reason is text of the file, so only what TallyLock writes there counts.
const FAULTS = { unreadable: 'was missing, was older than the run, or could not be read', too_large: 'was larger than TallyLock reads',
  no_rows: 'had no result for any case in the lock', duplicate_export: 'repeated that of another run' };
const REFUSED = /^import import_(unreadable|too_large|no_rows|duplicate_export|malformed_json|wrong_shape|unknown_version|bad_case_id|duplicate_case|bad_value|bad_cost)$/;
function whyNone({ outcome, reason, exit_code: code, import_files: files }) {
  const found = REFUSED.exec(reason);
  const ended = code < 0 ? `signal ${-code} ended the command` : `the command ended with exit code ${code}`;
  // Eval tools end with 1 when a case fails, so beside a results file only another code says something.
  if (found) return `${files === 2 ? 'one of the two results files' : 'the results file'} ${FAULTS[found[1]] ?? `did not pass its check (${reason.slice(7)})`}${code === 0 || code === 1 ? '' : `, and ${ended}`}`;
  if (outcome === 'completed') return 'the command gave no score that TallyLock can read';
  if (reason === `exit code ${code}`) return ended;
  if (/^interrupted by SIG[A-Z0-9]+$/.test(reason)) return 'TallyLock was stopped before the command ended';
  return /^(?:recording failed|outputs refused|TallyLock was stopped before this run could be recorded)$/.test(reason) ? 'TallyLock could not record the result' : 'the reason is not known';
}
// One sentence for each of the three most frequent reasons, and one for the rest. total: all runs there.
function whyNot(runs, total, when = '') {
  const found = new Map();
  for (const why of runs.map(whyNone)) found.set(why, (found.get(why) ?? 0) + 1);
  const all = [...found].sort((a, b) => b[1] - a[1]);
  const rest = all.splice(3).reduce((sum, [, n]) => sum + n, 0);
  return [...all, ...(rest ? [['there were other reasons', rest]] : [])].map(([why, n]) => {
    const which = total > 1 ? `${n === 2 && total === 2 ? 'both' : `${n} of ${total}`} runs` : when && 'the one run';
    return `${capital(`${which && `in ${which}${when}, `}${why}`)}.`;
  });
}
const anyOf = (total, when = '', run = 'run') => `${total === 1 ? `the only ${run}` : `${total === 2 ? 'either' : 'any'} of the ${total} ${run}s`}${when}`;

const RUNS_SHOWN = 10;
// With fewer scored runs, a range mostly says how few they are, as in tallylock score.
const ENOUGH = 5;
// With fewer cases, one of them is more than 3 points.
const FEW_CASES = 30;
// The number of an intact file, or null: {name, value, about, warnings, runs, notes}. The best run does not measure the version.
export function theNumber(res) {
  if (res.integrity !== 'intact' || res.import.state === 'inconsistent' || differs(res.reimport)) return null;
  const { mean, half_width: half, failed, unscored } = res.claim_recomputed;
  const scored = res.attempts.filter((a) => a.outcome === 'completed' && a.score !== null).map((a) => a.score);
  const [n, lock] = [scored.length, res.lock];
  const M = res.attempts_in_file;
  const left = [failed && `${count(failed, 'run')} failed. ${failed === 1 ? 'It is' : 'They are'} not in the ${n === 1 ? 'number' : 'average'}.`,
    ...whyNot(res.attempts.filter((a) => a.outcome !== 'completed'), M),
    unscored && `${count(unscored, 'finished run')} ${unscored === 1 ? 'has' : 'have'} no score.`].filter(Boolean);
  if (n === 0) return { name: null, value: 'No score', about: `No results from ${anyOf(M)}.`, warnings: whyNot(res.attempts, M), runs: '', notes: [] };
  const passed = scored.map((s) => BigInt(s.split('/')[0])).reduce((a, b) => a + b);
  const same = n > 1 && scored.every((s) => s === scored[0]);
  // A plain score that was recorded as counts, such as 107/400, and over the same number in every run.
  const [, of] = scored[0].split('/');
  const counts = !lock && !/^10*$/.test(of) && scored.every((s) => s.endsWith(`/${of}`));
  // An average that only rounds to all or to none is neither.
  const near = decimals([passed, BigInt(n)], 0);
  const every = n === 1 || same;
  const counted = counts && (every || (near !== of && near !== '0')) ? ` (${every ? '' : 'about '}${near} of ${of}${n === 1 ? '' : ' in each'})` : '';
  const share = counts && scored.every((s) => BigInt(s.split('/')[0]) <= BigInt(of)) ? `. That is ${percentOf([passed, BigInt(n) * BigInt(of)])}.` : '';
  const K = lock?.case_count;
  const found = lock?.results ?? {};
  const silent = [found.errors && `${areErrors(found)}: ${NO_ANSWER} ${theyCount(found.errors, true)}.`, found.missing && `${areMissing(found)}.`].filter(Boolean);
  const loud = (found.errors + found.missing) * 10 >= found.all;
  const spread = n > 2 && !same && half !== null ? `± ${lock ? `${decimals([BigInt(half.replace('.', '')), 10n], 1)} points` : half}, ` : '';
  return {
    name: lock ? 'Pass rate' : 'Score',
    value: lock ? percentOf([passed, BigInt(n * lock.case_count)]) : mean,
    about: `${spread}${n === 1 ? 'from 1 run' : same ? `the same in ${n === 2 ? 'both' : `all ${n}`} runs` : `the average of ${n} runs`}${counted}`
      + `${lock ? `${same ? ',' : ''} with ${count(lock.case_count, 'case')}${n === 1 ? '' : ' each'}` : ''}, as the eval reported it${share}`,
    warnings: loud ? silent : [],
    runs: n === 1 ? '' : `Each run: ${scored.slice(0, RUNS_SHOWN).map((s) => (lock ? s : plainScore(s))).join(', ')}${n > RUNS_SHOWN ? ` and ${n - RUNS_SHOWN} more below` : ''}`,
    notes: [...(loud ? [] : silent), ...left, K < FEW_CASES && (K === 1 ? 'With only 1 case, each run can only be 0% or 100%.' : `With only ${K} cases, one case that breaks in every run moves this number by ${decimals([100n, BigInt(K)], 1)} points.`), n === 2 && 'Two runs are too few to tell how far the number moves by itself.', n > 2 && n < ENOUGH && !same && `The range comes from only ${n} runs. ${ENOUGH} or more make it useful.`].filter(Boolean),
  };
}
// A rate as a percentage with one decimal, and with more where 100% or 0% would not be exact.
function percentOf([n, d], places = 1) {
  const said = decimals([n * 100n, d], places);
  return (n < d && /^100\.0*$/.test(said)) || (n > 0n && /^0\.0*$/.test(said)) ? percentOf([n, d], places + 1) : `${said}%`;
}
// A score that was given as a decimal number is stored over a power of ten, and reads better as one.
const plainScore = (s) => (/\/10*$/.test(s) ? decimals(s.split('/').map(BigInt), s.split('/')[1].length - 1) : s);

// What the maker of the file says it is. said: title and submitter, which no hash covers. fixed: model and test set, which the
// plan holds, itself or in its setup, [name, text]. What nobody filled in is not here.
export function saidToBe({ label, plan, lock }) {
  const setup = readSetup(plan.plan_fields.setup);
  const given = (...all) => all.find((x) => x && x !== 'unspecified');
  return {
    title: label.title === `TallyLock plan ${plan.plan_id.slice(0, 8)}` ? null : label.title,
    submitter: label.submitted_by === 'not stated' ? null : label.submitted_by,
    fixed: [['Model', given(plan.model.id, setup?.model?.name)], ['Test set', given(plan.dataset.name, setup?.dataset?.name, lock?.name)]].filter(([, text]) => text),
  };
}

// n: how many quotes there are.
export const aboutQuotes = (n, number) => `${n === 1 ? 'This quote is free text: anyone can change it' : 'Both quotes are free text: anyone can change them'}, and no check would show it.${number?.name ? ` The numbers above do not come from ${n === 1 ? 'it' : 'them'}.` : ''}`;

// The files that the runs wrote. n: how many the runs name, k: how many the file holds.
export function outputLine({ other_count: n, other_checked: k }) {
  const only = (m) => `${m === 1 ? 'is' : 'are'} named only by ${m === 1 ? 'its hash' : 'their hashes'}`;
  if (n === 0) return 'The runs name no output files.';
  if (k === 0) return `This file leaves out what the eval wrote: ${count(n, 'file')} ${only(n)}.`;
  if (k === n) return n === 1 ? 'The file that the eval wrote is in this file and matches its hash.' : `The ${n} files that the eval wrote are in this file and match their hashes.`;
  return `${k} of the ${n} files that the eval wrote ${k === 1 ? 'is in this file and matches its hash' : 'are in this file and match their hashes'}. The other ${n - k} ${only(n - k)}.`;
}

// After an online check: a Bitcoin proof that is not finished yet is no failed one. Never beside bad news.
export function freshBitcoin(res) {
  const b = res.proofs?.bitcoin;
  const newest = b?.items?.find((x) => x.seq === res.attempts_in_file);
  if (b?.checked_against !== 'online' || !['pending', 'insufficient_confirmations'].includes(newest?.state) || fault(res)) return [];
  return ['The Bitcoin proof for the newest run is not finished yet. That is normal for some hours after a run.'];
}

// What this file does not show, {title, first}: the first item, or null. Beside bad news, no line under the date says that.
// shared: a link opened the file, with an owner in its address.
export function notShown(res, shared) {
  if (fault(res)) return { title: 'What this file does not show', first: `Who made it${shared ? ' (its address on GitHub does not show that either)' : ''}, what really ran, and how many other tries there were.` };
  return { title: 'What else this file does not show', first: shared ? 'That the owner of its address on GitHub made it.' : null };
}
export const placeOf = (res) => `This record is number ${res.plan.plan_number} in the folder that it comes from, and a new folder starts at 1.`;

export const WRITES_ONE = 'tallylock export PLAN_ID --format receipt writes one.';

// From here on, the comparison of two receipts, with the numbers of tallylock gate. The baseline is "before", the candidate "now".

const NAMES = { pass_rate: 'pass rate', cost: 'cost per finished task', interventions: 'human intervention rate' };

// With so many places, rounded half to even as in the claim lines. up: no sentence promises more than the test does. down:
// what stands after "at least".
const decimals = ([n, d], places, to = 'even') => {
  const unit = 10n ** BigInt(places);
  const q = to === 'up' ? (n * unit + d - 1n) / d : scaled(n, d, unit, to === 'down');
  return `${q / unit}${places ? `.${(q % unit).toString().padStart(places, '0')}` : ''}`;
};
// The value as it is, without zeros at the end.
function exact([n, d]) {
  let places = 1;
  while ((n * 10n ** BigInt(places)) % d) places += 1;
  return decimals([n, d], places).replace(/\.0$/, '');
}
const equal = (a, b) => a[0] * b[1] === b[0] * a[1];
const under = (a, b) => a[0] * b[1] < b[0] * a[1];
const hundred = ([n, d]) => [n * 100n, d];

// Two costs, with enough places to tell them apart if they differ. least: the second is only a lower bound.
function between(a, b, places, least = false) {
  const said = [decimals(a, places), decimals(b, places, least ? 'down' : 'even')];
  return said[0] === said[1] && places < 9 && !equal(a, b) ? between(a, b, places + 1, least) : said;
}
// Shares in percent with one decimal, or with as many as it takes: two that differ never look the same, and only all or
// nothing reads as 100.0% or 0.0%.
function rates(...shares) {
  const looks = (places) => shares.map((x) => decimals(hundred(x), places));
  const fits = (said) => said.every((text, i) => (shares[i][0] === 0n || equal(shares[i], [1n, 1n]) || !/^(?:100|0)\.0+$/.test(text))
    && said.every((other, k) => text !== other || equal(shares[i], shares[k])));
  let places = 1;
  while (places < 7 && !fits(looks(places))) places += 1;
  return looks(places).map((text) => `${text}%`);
}
// The difference of two rates, never shown as none.
function points(x) {
  let places = 1;
  while (places < 7 && !Number(decimals(hundred(x), places))) places += 1;
  return `${decimals(hundred(x), places)} points`;
}
// p, already rounded up to 4 places, as a count, so that nobody takes it for a rate: "2 times in 10,000".
function chance(p) {
  const all = Number(p.replace('.', ''));
  let base = [100, 1000, 10000].find((b) => (all * b) / 10000 >= 10 || Number.isInteger((all * b) / 10000));
  let n = Math.ceil((all * base) / 10000);
  if (n === 100 && base > 100) [n, base] = [10, base / 10];
  return `${count(n, 'time')} in ${base.toLocaleString('en-US')}`;
}
// A tolerance as it stands in the lock, and what that is in the unit of the claim.
function limitOf({ tolerance, typed }, key) {
  const x = exact(hundred(tolerance));
  return `${typed} (${key === 'cost' ? `${x}% of the cost` : `${x}${x.includes('.') ? '' : '.0'} points`})`;
}

// What to record for a comparison, in the words of the gate. side: the one without a lock, or null when both have one.
const again = (side) => `To compare, record ${side === 'candidate' ? 'the new version again with the lock of the baseline: run it with --lock and --import'
  : 'the old version again with the new eval: keep the new test cases and the new lock, put back only what you are testing (the old prompt, model or code), and run it'}.`;

// Why nothing was compared. What stands between backticks is a command.
const REASONS = {
  not_valid: (side, foreign) => [foreign ? `The ${side} is not a receipt file, so nothing was compared${side === 'baseline' ? ' with it' : ''}. ${WRITES_ONE}`
    : `The ${side} did not pass its own check, so nothing was compared with it.`],
  no_lock: (side) => (side === null ? ['This page compares test cases, and these two receipts hold none. They were recorded without a lock, the fixed list of cases, so they have at most one score for each run.',
    'On a computer, TallyLock compares such scores. Put the two files in the place of NEW and OLD, and write lower when less is better: `tallylock gate NEW --baseline OLD --score-direction higher --no-require-timestamp --human`']
    : [`The ${side} has no lock, the fixed list of test cases, and the other receipt has one, so they do not measure the same thing. ${again(side)}`]),
  different_lock: () => [`The two receipts use different locks: the case list or the rules differ. Their numbers do not measure the same thing. ${again(null)}`],
  forked: () => ["Both files are one record, but the baseline's ledger is not an earlier copy of the candidate's. Nothing was compared."],
};

const tooFew = (c) => c.reason === 'too_few_runs';
const within = (c) => c.state === 'not_worse' && (c.notes ?? []).includes('drop_within_tolerance');
// Whose runs disagree with each other (N-8b, N-8c): 'candidate', 'baseline' or undefined.
const disagree = (c) => c.disagree?.side;
// Cases that broke for sure (test B), whatever the average did.
const broke = (c) => (c && c.broken && c.broken.significant ? c.broken.broken : 0);

// [headline, class] of the whole comparison, worst news first: the words of the gate's own first line, and what speaks against
// them. The rows below say which claim it is.
export function compareHeadline(got) {
  if (got.reason !== null) return ['Not compared', 'state-warn'];
  const [answer, cls] = poorest(got) ? [poorest(got), 'state-warn'] : theAnswer(got);
  const why = [...new Set(speaksAgainst(got).map(([inTitle]) => inTitle))].filter(Boolean).join(' and ');
  if (!why) return [answer, cls];
  return [`${answer}, ${/^(?:Worse|Better|No clear change|A real )/.test(answer) && !answer.includes(' but ') ? 'but' : 'and'} ${why}`, cls ?? 'state-warn'];
}
function theAnswer(got) {
  const { pass_rate: passed, interventions } = got.claims;
  const on = Object.values(got.claims).filter((c) => c !== null);
  if (on.some((c) => c.state === 'worse')) return ['Worse', 'state-bad'];
  if (on.some(tooFew)) return ['Not enough runs', 'state-warn'];
  if (on.some((c) => c.state === 'unknown')) return ['The cost is not known', 'state-warn'];
  if (on.some((c) => disagree(c) === 'candidate')) return ['The runs disagree with each other', 'state-warn'];
  if (on.some(disagree)) return ['The baseline runs disagree with each other', 'state-warn'];
  const real = on.find(within);
  if (real) return [`A real ${real === passed ? 'drop' : 'rise'}, inside the tolerance`, 'state-warn'];
  const unclear = on.some((c) => c.state === 'unclear');
  const [word, cls] = !unclear && on.some((c) => c.better) ? ['Better', null] : ['No clear change', unclear ? 'state-warn' : null];
  const bad = [passed, interventions].find(broke);
  if (!bad) return [word, cls];
  const n = broke(bad);
  // A case without a result now counts as broken, but nobody ran it. One with only errors gave no answer.
  const what = bad.no_result?.broken === n ? `${n === 1 ? 'has' : 'have'} no result` : (bad.no_result?.broken ?? 0) + (bad.errored?.broken ?? 0) === n ? 'gave only errors or no result' : bad === passed ? 'broke' : `now always ${n === 1 ? 'needs' : 'need'} a human`;
  return [`${word} overall, but ${count(n, 'case')} ${what}`, 'state-warn'];
}

// The runs of a side: "the 5 runs before", "the one run now". Beside a failed run, the words say which runs they mean. "Always" and
// "never" say more than anybody knows: only these runs were compared.
const WHEN = { baseline: 'before', candidate: 'now' };
const the = (got, side) => `the ${got.runs[side] === 1 ? 'one' : got.runs[side]} ${got.failed[side] ? 'compared ' : ''}run${got.runs[side] === 1 ? '' : 's'} ${WHEN[side]}`;
const every = (got, side) => the(got, side).replace(/^the (\d+)/, (_, n) => (n === '2' ? 'both' : `all ${n}`));
const none = (got, side, lead = '') => `${got.runs[side] === 1 ? `not ${lead}` : `${lead}none of `}${the(got, side)}`;

// The title when a side leaves too little to compare, else ''. It names one kind of result when there is no other, or when that alone is more than half.
function poor({ runs, lost_runs: lost, results }, side) {
  const [n, failed, { errors, missing, all, mostly }, when] = [runs[side], lost[side].length, results[side], ` ${WHEN[side]}`];
  if (!mostly) return !failed || n >= RUNS_MIN ? '' : n ? `Only ${n} of the ${n + failed} runs${when} gave results` : `No results from ${anyOf(failed, when)}`;
  const both = errors + missing;
  const [what, k] = [['errors', errors], ['missing', missing]].find((x) => x[1] === both || 2 * x[1] > all) ?? ['errors or missing', both];
  if (both < all) return `${2 * k === all ? 'Half of the' : 'Most'} results${when} are ${what} (${k} of ${all})`;
  const run = failed ? 'finished run' : 'run';
  if (missing) return `No case passed or failed in ${anyOf(n, when, run)}`;
  return `Every case ended in an error in ${n > 1 ? `${n > 2 ? `all ${n}` : 'both'} ${run}s${when}` : anyOf(n, when, run)}`;
}
const poorest = (got) => poor(got, 'candidate') || poor(got, 'baseline');
// As in tallylock compare --claims, no claim and no case is shown then.
const notCompared = (got) => got.claims === null || poorest(got);

const FELL = ['passed less often', 'needed a human more often'];
const ROSE = ['passed more often', 'needed a human less often'];
// What a broken case did, for each of the two counting claims.
const whatBroke = (got, up) => (up ? `needed a human ${none(got, 'baseline', 'in ')} and in ${every(got, 'candidate')}` : `passed ${every(got, 'baseline')} and ${none(got, 'candidate')}`);
// How often chance alone gives this. The normal form has only its level.
const often = (test, real, level) => (test.p === null ? `${real ? 'less' : 'more'} than ${chance(level)}` : `${real ? 'at most' : 'as often as'} ${chance(test.p)}`);

const NAMED_MAX = 10;
// N-8c: "run 3", "runs 2 and 4", or the first ten and how many more.
function namedRuns(runs) {
  const more = runs.length - NAMED_MAX;
  const shown = runs.slice(0, NAMED_MAX);
  const last = more > 0 ? `${more} more` : shown.pop();
  return `run${runs.length === 1 ? '' : 's'} ${shown.length ? `${shown.join(', ')} and ` : ''}${last}`;
}

// The sentences under one counting claim. up: the claim reads as a share that should stay low. asks: it is the one that
// says that cases were not run.
function countLines(c, got, up, asks) {
  if (c.drop === undefined) return [];
  const [{ broken }, fell, k, key] = [c.broken, c.fell.count, Number(up), up ? 'interventions' : 'pass_rate'];
  const [noun, level] = up ? ['rise', '0.0050'] : ['drop', '0.0250'];
  const [was, now] = rates(c.baseline, c.candidate);
  const size = c.drop[0] < 0n ? [-c.drop[0], c.drop[1]] : c.drop;
  const went = c.drop[0] === 0n ? `It stayed at ${was}` : `It ${(c.drop[0] > 0n) === up ? 'rose' : 'fell'} from ${was} to ${now}, by ${points(size)}`;
  const out = [`${went}.`];
  const [of, did] = [`of ${count(got.cases, 'case')} `, whatBroke(got, up)];
  if (c.state === 'worse') {
    if (c.tolerance[0] > 0n) out[0] += ` That is beyond the tolerance of ${limitOf(c, key)}.`;
    if (c.by.includes('D')) {
      out.push(`That is more than noise: with nothing changed, a ${noun} this large shows up ${often(c.test, true, level)}.`);
      // All cases behind it: the broken ones alone would look like the only ones.
      if (fell || broken) out.push([fell && `${broken + fell} ${of}${FELL[k]} than before.`, broken && `${broken} ${fell ? 'of them ' : of}${did}.`].filter(Boolean).join(' '));
    } else {
      out.push(`${broken} ${of}${did}, more than chance explains: with nothing changed, that many show up at most ${chance(c.broken.p)}.`);
    }
  }
  if (disagree(c) === 'baseline') {
    const { runs } = c.disagree;
    const [one, named] = [runs.length === 1, namedRuns(runs)];
    out[0] = `${went}, but ${named} of the runs before ${one ? 'pulls' : 'pull'} their average ${up ? 'up' : 'down'}.`;
    out.push(`${capital(named)} of the runs before ${one ? 'is' : 'are'} far ${up ? 'above' : 'below'} the others. Without ${one ? 'it' : 'them'}, this comparison would say that the ${NAMES[key]} got worse. Check ${one ? 'that run' : 'those runs'}, or record that side again.`);
  } else if (disagree(c)) {
    out.push(`The ${noun} is more than case noise explains, but only some of the runs show it. They disagree with each other, even when the worst runs now are left out. Something such as an outage may have hit some of them. Run it again.`);
  } else if (c.state === 'unclear') out.push(`This check cannot tell that from noise: with nothing changed, a ${noun} this large shows up ${often(c.test, false, level)}.`);
  if (c.notes.includes('cases_broken')) {
    out.push(`${broken} ${of}${did}, more than chance explains. The ${NAMES[key]} ${c.drop[0] > 0n ? `${up ? 'rose' : 'fell'} by no more than the tolerance of ${limitOf(c, key)}` : `did not ${up ? 'rise' : 'fall'}, because other cases improved`}. Look at ${broken === 1 ? 'this case' : 'these cases'}.`);
  }
  if (c.notes.includes('drop_within_tolerance')) out.push(`This is a real ${noun}, more than chance explains, but inside the tolerance of ${limitOf(c, key)}.`);
  if (asks) {
    const n = c.no_result.count;
    out.push(`${count(n, 'case')} ${n === 1 ? 'has' : 'have'} no result now. ${n === 1 ? 'Was it' : 'Were they'} taken out of the eval? `
      + 'Then write a new lock, but first check whether anything else got worse: a new lock would hide it.');
  }
  if (tooFew(c) && enoughRuns(got)) {
    out.push(`If ${c.asked} of ${count(got.cases, 'case')} ${up ? 'now always needed a human' : 'broke outright'}, this check might not notice it. That is too coarse to call it fine.`,
      `Record at least ${c.needed} runs of each version to notice that.`);
  }
  return out;
}

function costLines(c, got) {
  if (c.bounds === undefined) return [];
  const no = (side) => `${got.runs[side] === 1 ? `${capital(the(got, side))} finished no` : `None of ${the(got, side)} finished a`} task`;
  if (c.baseline === null) return [`${no('baseline')}, so there is no cost to compare with.`];
  if (c.bounds[0]) return ['The cost before is only a lower bound, because some tasks have no recorded cost.'];
  if (c.candidate === null) return [`${no('candidate')}, so the cost per finished task has no upper limit. The ${got.runs.baseline === 1 ? 'one run' : 'runs'} before finished some.`];
  const [was, now] = between(c.baseline, c.candidate, 6, c.bounds[1]);
  const rose = under(c.baseline, c.candidate);
  const out = [equal(c.baseline, c.candidate) && !c.bounds[1] ? `It stayed at ${was} USD.` : `It ${rose ? 'rose' : c.bounds[1] ? 'went' : 'fell'} from ${was} to ${c.bounds[1] ? 'at least ' : ''}${now} USD.`];
  if (c.state === 'worse') {
    if (c.tolerance[0] > 0n) out[0] += ` That is beyond the tolerance of ${limitOf(c, 'cost')}.`;
    // This test gives no p here, only its level, and that is an estimate.
    out.push(c.flat ? 'Every run on each side gave the same value, so noise does not explain the rise.' : `That is more than noise: with nothing changed, a rise this large shows up less than about ${chance('0.0050')}.`);
  }
  if (c.state === 'unclear') out.push(c.flat ? 'But the average over the runs did not get worse.' : 'This check cannot tell that from noise.');
  if (within(c)) out.push(`This is a real rise, more than chance explains, but inside the tolerance of ${limitOf(c, 'cost')}.`);
  if (tooFew(c) && enoughRuns(got)) out.push(Math.min(...c.usable) < RUNS_MIN ? `Fewer than ${RUNS_MIN} runs of a side finished a task with every cost known. Record more runs.` : 'The cost differs so much from run to run that a real rise could hide in it. Record more runs.');
  else if (c.state === 'unknown' && !tooFew(c)) out.push('The cost now is only a lower bound, because some tasks have no recorded cost.');
  return out;
}

const WORDS = { worse: ['Worse.', 'state-bad'], unclear: ['No clear change.', 'state-warn'], unknown: ['Not known.', 'state-warn'], not_worse: ['No clear change.', null] };
const warned = ([word, cls], c) => [word, cls ?? (broke(c) ? 'state-warn' : null)];
const enoughRuns = ({ runs }) => Math.min(runs.baseline, runs.candidate) >= RUNS_MIN;

// One entry per claim the lock turns on: {name, word, cls, lines}.
export function claimRows(got) {
  if (notCompared(got)) return [];
  // Once, with the first claim that looks worse.
  const asks = Object.values(got.claims).find((c) => c?.no_result && (['worse', 'unclear'].includes(c.state) || c.notes.includes('cases_broken')));
  return Object.entries(got.claims).filter(([, c]) => c !== null).map(([key, c]) => {
    const [word, cls] = tooFew(c) ? ['Not enough runs.', 'state-warn'] : c.better ? ['Better.', broke(c) ? 'state-warn' : null]
      : disagree(c) ? [disagree(c) === 'baseline' ? 'The baseline runs disagree with each other.' : 'The runs disagree with each other.', 'state-warn']
        : within(c) ? [`A real ${key === 'pass_rate' ? 'drop' : 'rise'}, inside the tolerance.`, 'state-warn'] : warned(WORDS[c.state], c);
    return { name: capital(NAMES[key]), word, cls, lines: key === 'cost' ? costLines(c, got) : countLines(c, got, key === 'interventions', c === asks) };
  });
}

// No case broke, and how the cases that passed every baseline run did. One that then failed a candidate run is among
// those that passed less often. When that list was cut, or an attempt gave no results, the page says only what is always true.
function held(got, { broken: { steady }, fell }) {
  const { cases, claims, runs, failed } = got;
  const whole = !fell.left_out && !failed.baseline && !failed.candidate && fell.cases.every((r) => r.baseline < runs.baseline);
  const all = steady > 1 && steady === cases;
  const now = whole ? every(got, 'candidate') : `at least one of ${the(got, 'candidate')}`;
  return `${claims.interventions?.broken?.broken ? '' : 'No case broke. '}${all ? 'All' : `${steady} of`} ${count(cases, 'case')} passed ${every(got, 'baseline')}${whole && all ? ' and' : `, and ${steady === 1 ? 'it' : 'each of them'} passed`} ${now}.`;
}

// Which cases moved, for the two counting claims: {title, note, rows, more}. A row is a case ID, which is text from the
// file, and what follows it.
export function caseLists(got) {
  if (notCompared(got)) return [];
  return ['pass_rate', 'interventions'].flatMap((key, up) => {
    const c = got.claims[key];
    if (!c?.fell) return [];
    const { baseline: a, candidate: b } = got.runs;
    const { broken, steady, significant } = c.broken;
    const [gone, dead] = [c.no_result, c.errored].map((x) => x?.cases ?? []);
    const why = (id) => (gone.includes(id) ? ': no result now' : dead.includes(id) ? ': only errors or no result now' : '');
    // did: what each of these cases did. it, they: its first word.
    const named = (title, all, ids, did) => ({ title: title.replace('(s)', all === 1 ? '' : 's').replace('(need)', all === 1 ? 'needs' : 'need'), note: `${all === 1 ? 'It' : 'They'} ${did}.`, rows: ids.map((id) => [id, why(id)]), more: all - ids.length });
    const nobody = { count: 0, cases: [] };
    const { ids: fixed, left_out: more, no_result: absent = nobody, errored = nobody } = c.newly_fixed;
    const now = (r) => (gone.includes(r.case) ? 'no result now' : `${r.candidate} of ${b} now${dead.includes(r.case) ? ' (only errors or no result)' : ''}`);
    const moved = ({ count: n, cases }, words, others) => ({ title: `${others ? 'Other c' : 'C'}ase${n === 1 ? '' : 's'} that ${words[up]}`,
      note: `${n === 1 ? 'One' : 'The largest moves come first, and one'} case alone can also move by chance.`,
      rows: cases.slice(0, NAMED_MAX).map((r) => [r.case, `: ${r.baseline} of ${count(a, 'run')} before, ${now(r)}`]), more: Math.max(0, n - NAMED_MAX) });
    const done = up ? `needed a human ${none(got, 'candidate', 'in ')}` : `passed ${every(got, 'candidate')}`;
    // So few can also be chance (test B).
    const luck = significant ? '' : ', which chance can do with this many runs';
    const lost = c.never.ids.length + c.never.left_out;
    return [
      up ? named('Case(s) that now always (need) a human', broken, c.newly_broken.ids, `needed one in ${every(got, 'candidate')} and ${none(got, 'baseline', 'in ')}${luck}`)
        : named(`${significant ? 'Broken' : 'Possibly broken'} case(s)`, broken, c.newly_broken.ids, `${whatBroke(got)}${luck}`),
      !up && !broken && steady && enoughRuns(got) && !disagree(c) && { rows: [], note: held(got, c) },
      moved(c.fell, FELL, broken),
      // A case without a result before did not fail there, and one with only errors gave no answer.
      named(up ? 'Case(s) that no longer (need) a human' : 'Fixed case(s)', fixed.length + more - absent.count - errored.count, fixed.filter((id) => ![...absent.cases, ...errored.cases].includes(id)),
        up ? `needed one in ${every(got, 'baseline')} and ${none(got, 'candidate', 'in ')}` : a === 1 ? `failed ${the(got, 'baseline')} and ${done}` : `passed ${none(got, 'baseline')} and ${every(got, 'candidate')}`),
      named(`Case(s) ${up ? 'that (need) no human now, and had no result before' : 'without a result before'}`, absent.count, absent.cases, `had no result in ${a === 1 ? '' : a === 2 ? 'either of ' : 'any of '}${the(got, 'baseline')} and ${done}`),
      named(`Case(s) ${up ? 'that (need) no human now, and had no answer before' : 'without an answer before'}`, errored.count, errored.cases, `had an error or no result in ${every(got, 'baseline')} and ${done}`),
      moved(c.rose, ROSE, fixed.length + more),
      !up && enoughRuns(got) && { title: `Case${lost === 1 ? '' : 's'} that passed none of the runs, before or now`, rows: c.never.ids.slice(0, NAMED_MAX).map((id) => [id, '']), more: Math.max(0, lost - NAMED_MAX) },
    ].filter((list) => list && (list.rows.length || list.more || !list.title));
  });
}

// As in the gate, errors are counted without the missing results, unless half are one or the other. A tenth is many.
const there = (found) => found.all - (found.mostly ? 0 : found.missing);
const many = (found) => found.errors && found.errors * 10 >= there(found);
const areSome = (n, all, side, what) => `${n} of ${all} results ${side ? `${WHEN[side]} ` : ''}${n === 1 ? 'is' : 'are'} ${what}`;
const theyCount = (n, start) => `${start ? (n === 1 ? 'It ' : 'They ') : ''}${n === 1 ? 'counts' : 'count'} as failed`;
const areErrors = (found, side) => areSome(found.errors, there(found), side, found.errors === 1 ? 'an error' : 'errors');
const areMissing = ({ missing, all }, side) => areSome(missing, all, side, `missing and ${theyCount(missing)}`);
const NO_ANSWER = 'the eval got no answer or no score there.';
const CHECK = 'Check the key, the service and its limits';

// The last runs can be cut off where that helps one side. Of one plan, the newer file has what the older one lacks.
function cutOff({ in_file: { baseline: a, candidate: b }, same_plan: one }) {
  const short = [['Before', a, !one], ['Now', b, true]].filter(([, [m, n], counts]) => counts && m < n);
  if (!short.length) return [];
  const each = short.length === 2 && String(a) === String(b) ? [`Both records have room for ${a[1]} runs, and ${a[0]} ${a[0] === 1 ? 'is' : 'are'} in each file.`]
    : short.map(([when, [m, n]]) => `${when}: the record has room for ${n} runs, and ${m} ${m === 1 ? 'is' : 'are'} in the file.`);
  return [`${each.join(' ')} Later runs may have been left out.`];
}

// One file of a comparison, {said, title, signed}: its commit and its date, when that covers the newest run. The maker's title is
// free text and stands apart, or it is null. clock: with the time of day.
function whichFile(res, clock) {
  const [signed, block] = checkedTimes(res);
  const M = res.attempts_in_file;
  const { head, diff_sha256: diff } = res.plan.plan_fields;
  // The plan may hold any text there. Only a commit is shown.
  const commit = typeof head === 'string' && /^([0-9a-f]{40}|[0-9a-f]{64})$/.test(head) ? `commit ${head.slice(0, 8)}${diff && diff !== NOTHING ? ' with changes that were not committed' : ''}` : null;
  const date = signed?.seq === M ? `signed ${dayOf(signed.time)}${clock ? ` at ${signed.time.slice(11, 19)} UTC` : ''}` : block?.seq === M ? `in a Bitcoin block of ${blockDay(block)}` : `no checked time${signed || block ? ' for its newest run' : ''}`;
  return { said: [commit, date].filter(Boolean).join(', '), title: saidToBe(res).title, signed: signed?.seq === M ? signed.time.slice(0, 19) : null };
}
// Both of them, with the time of day when they were signed on one day.
export function whichFiles(...both) {
  const [a, b] = both.map((res) => whichFile(res).signed?.slice(0, 10));
  return both.map((res) => whichFile(res, a === b));
}
// Only a fact: a baseline may well be recorded again. A missing time (null) is neither.
export const signedBefore = (a, b) => (b.signed < a.signed ? 'The file shown as now was signed earlier than the one shown as before.' : null);

// The name of the file with the test cases, as the plan has it, or null.
export const caseFile = (res) => readSetup(res.plan?.plan_fields.setup)?.dataset?.name ?? null;

// What is said of the metrics that are not the same. quoted: how the name of one is written.
const METRICS_SHOWN = 5;
const EASIER = 'An easier metric can look like a better version, and a harder one like a worse version.';
function theMetrics(changes, quoted) {
  const change = ({ name, was, is, cases }) => `${quoted(name)} ${was && is ? `${was} before, ${is} now`
    : was === '' || is === '' ? `marked flaky ${was ? 'now, not before' : 'before, not now'}` : `only ${was ? 'before' : 'now'}`} (${count(cases, 'case')})`;
  const more = changes.length - METRICS_SHOWN;
  return `The ${changes.every(({ was, is, numbers }) => was && is && !numbers) ? 'thresholds of the DeepEval metrics' : 'DeepEval metrics of the cases'} are not the same on both sides: `
    + `${changes.slice(0, METRICS_SHOWN).map(change).join('; ')}${more > 0 ? `; and ${count(more, 'more change')}` : ''}. ${EASIER} Look at that change first.`;
}

// What can make the answer a wrong one, as [words in the title, sentence below]. was, is: the quoted name of each file with
// the test cases, or null.
function speaksAgainst(got, [was, is] = [], quoted = String) {
  const { baseline: a, candidate: b } = got.results;
  const loud = (found) => many(found) && !notCompared(got);
  return [loud(b) && ['many results are errors', `${areErrors(b, 'candidate')}: ${NO_ANSWER} ${theyCount(b.errors, true)}. ${CHECK} before you look at the cases.`],
    loud(a) && ['many results are errors', `${areErrors(a, 'baseline')} and ${theyCount(a.errors)}, so that side may look worse than it was. Record it again before you trust this answer.`],
    got.dataset_changed && ['the file with the test cases differs', `The file with the test cases${was && was === is ? `, ${was},` : ''} is not the same on both sides${was && is && was !== is ? `: ${was} before, ${is} now` : ''}. The lock fixes which cases count, not what stands in that file, so an easier question or check there can look like a better version. Look at that change first.`],
    got.metrics_changed?.length > 0 && ['the DeepEval metrics differ', theMetrics(got.metrics_changed, quoted)],
    got.metrics_unknown && ['the DeepEval metrics are not on record', `The DeepEval metrics of the cases did not fit into the record of these runs, so this cannot show whether they changed. A run holds up to 64 different ones, with names of up to 200 characters, and up to 20,000 for all its cases together. ${EASIER} If one changed, look at that first.`]].filter(Boolean);
}

// Why a side leaves too little to compare, and its runs that failed. They are in none of the numbers.
function lostRuns(got, side) {
  const [n, runs, when, found, now] = [got.runs[side], got.lost_runs[side], ` ${WHEN[side]}`, got.results[side], side === 'candidate'];
  const nothing = `there is nothing to compare${now ? '' : ' with'}.`;
  const said = found.mostly ? [capital(nothing), found.errors && `${areErrors(found, side)}: ${NO_ANSWER}${now ? ` ${CHECK}.` : ''}`,
    found.missing && `${areSome(found.missing, found.all, side, 'missing')}: the results file had no result for these cases.${now ? ' That can be a run that stopped early or ran only some of the cases.' : ''}`]
    : [poor(got, side) ? `${poor(got, side)}, ${n ? `and an answer needs at least ${RUNS_MIN} on each side.` : `so ${nothing}`}`
      : runs.length && `${count(runs.length, 'run')}${when} failed${notCompared(got) ? '' : `, so ${runs.length === 1 ? 'it was not compared, and these numbers do not show it' : 'they were not compared, and these numbers do not show them'}`}.`];
  return [...said, ...whyNot(runs, n + runs.length, when)].filter(Boolean).join(' ');
}
export function compareWarnings(got, names, quoted) {
  if (got.reason !== null) return [];
  const against = speaksAgainst(got, names, quoted).map(([, sentence]) => sentence);
  const [little, rest] = [['candidate', 'baseline'], ['baseline', 'candidate']].map((both, k) => both.filter((side) => !poor(got, side) === Boolean(k)));
  const few = rest.some((side) => got.runs[side] < RUNS_MIN);
  return [...little.map((side) => lostRuns(got, side)), ...against,
    few && `Too few runs to judge: ${count(got.runs.baseline, 'completed run')} before and ${got.runs.candidate} now, and each side needs at least ${RUNS_MIN}. This is not a pass and not a fail. Record 5 runs of each version.`,
    ...rest.map((side) => lostRuns(got, side)), ...cutOff(got)].filter(Boolean);
}

// The loss of this comparison beside the smallest one that is no noise, when it is smaller and no test saw it. It gets more
// places when it would look like none, or like that number.
function here({ test, broken, drop, half_width: least }, limit, word) {
  if (test.significant || broken.significant || drop[0] <= 0n || !under(drop, least)) return '';
  for (let places = 1; places < 8; places++) {
    const shown = decimals(hundred(drop), places);
    if (Number(shown) > 0 && Number(shown) < Number(limit)) return `, and the ${word} here, ${shown} points, is under that`;
  }
  return '';
}
// What the two counting claims could have seen: cases that break, and a loss that is spread over many cases (N-17).
// more: whether the answer is "no clear change" or "not enough runs". Only then is it of use what more runs could see.
function couldSee(got, more) {
  const { claims, runs: { baseline: a, candidate: b } } = got;
  const on = ['pass_rate', 'interventions'].flatMap((key, k) => (claims[key] ? [[claims[key], key, k]] : []));
  // Only cases that were good in every baseline run can break. When there are too few of them, all of them may break unseen.
  const can = on.filter(([c]) => c.seen !== null && c.broken.steady > 0).map(([{ seen, broken: { steady } }, , k]) => {
    const n = Math.min(seen, steady);
    const out = steady > n ? `out of the ${steady}` : `the only one${n === 1 ? '' : 's'}`;
    return [steady < seen, `${count(n, 'case')} ${k ? `needed a human in ${every(got, 'candidate')}, ${out} that needed none in ${the(got, 'baseline')}` : `broke, ${out} that passed ${every(got, 'baseline')}`}`];
  });
  const told = [['would usually', false], ['might not', true]].flatMap(([verb, missed]) => {
    const all = can.filter(([one]) => one === missed).map(([, what]) => what);
    return all.length ? `${verb} notice if ${all.join(', or if ')}` : [];
  });
  const out = told.length ? [`This check ${told.join(', but it ')}.`] : [];
  for (const [c, key, k] of on) {
    const room = k ? [c.baseline[1] - c.baseline[0], c.baseline[1]] : c.baseline;
    if (room[0] <= 0n) continue;
    const [limit, four] = [c.half_width, c.half_width_4x].map((f) => f && decimals(hundred(f), 1, 'up'));
    const [word, runs] = [k ? 'rise' : 'drop', a === b ? `${4 * a} runs of each version` : 'four times as many runs'];
    // The limit is rounded up, by less than one millionth.
    if (c.half_width && under([c.half_width[0] - 1n, c.half_width[1]], room)) {
      out.push(`A ${word} of the ${NAMES[key]} under ${limit} points can look like noise when it is spread over many cases${here(c, limit, word)}.${more ? ` More runs find smaller ${word}s: with ${runs} the limit would be about ${four} points.` : ''}`);
    } else if (c.state !== 'worse') { // Nothing is large enough, or the rate cannot move so far.
      out.push(`Spread over many cases, a ${word} of the ${NAMES[key]} of any size can look like noise.${more && c.half_width_4x && under(c.half_width_4x, room) ? ` More runs help: with ${runs}, only one under about ${four} points could.` : ''}`);
    }
  }
  return out;
}

const COPIES_MAX = 20;
// What stands behind the verdict and what the comparison could have seen (N-17).
export function compareNotes(got) {
  if (got.reason !== null) {
    const [m, n] = got.one_record ?? [];
    const record = m ? `Both files are one record: the one shown as before holds ${count(m, 'run')}, the one shown as now ${n}.`
      : got.one_record && 'Both files began as one record, but their runs differ: a copy of it went on by itself.';
    return [record, ...REASONS[got.reason](got.side, got.foreign)].filter(Boolean);
  }
  const { baseline: a, candidate: b } = got.runs;
  const out = [`${count(a, 'run')}${got.failed.baseline || got.failed.candidate ? ' with results' : ''} before and ${b} now, with ${count(got.cases, 'case')} each.`];
  if (got.same_plan) out.push('Both files are one record, so only its later runs count as now.');
  if (notCompared(got)) return out;
  const n = got.added_cases;
  if (n) {
    out.push(`${count(n, 'case')} ${n === 1 ? 'is' : 'are'} new and passed ${got.added_passed} of ${count(n * b, 'time')} now. `
      + `The baseline does not have ${n === 1 ? 'it, so it was' : 'them, so they were'} not compared, and the numbers here are those of the other ${count(got.cases, 'case')}.`
      + (got.data_changed ? ' The test data changed with it. This page cannot see whether the old cases are still the same there.' : ''));
  }
  if (got.data_known !== 'both') out.push(`${got.data_known === 'one' ? 'Only one side recorded a file with its test cases' : 'No file with the test cases was recorded'}, so this cannot show whether they changed.`);
  for (const c of got.copies.slice(0, COPIES_MAX)) out.push(`Run ${c.seq} of the candidate holds the same results file as run ${c.same_as} of the baseline, byte for byte. tallylock gate blocks that, because a copied file is no new run.`);
  if (got.copies.length > COPIES_MAX) out.push(`And ${count(got.copies.length - COPIES_MAX, 'more run')} like these.`);
  if (!enoughRuns(got)) return out;
  for (const [side, found] of Object.entries(got.results)) if (found.errors && !many(found)) out.push(`${areErrors(found, side)} and ${theyCount(found.errors)}.`);
  out.push(...couldSee(got, /^(?:No clear change|Not enough runs)/.test(theAnswer(got)[0])));
  if (Math.min(a, b) < 5) out.push('Five runs of each version can see smaller changes than three.');
  out.push('When nothing changed, the runs are independent and both sides have equally many, at most 5 comparisons in 100 say "worse". Runs that go bad together, as in an outage, can raise that.');
  return out;
}

// The outcome of one attempt in the list. The next run records an attempt whose TallyLock was killed, with
// exit code -9 because nobody saw the real one, and without files.
export function outcomeText(a) {
  if (!a.recovered) return a.outcome;
  const lost = a.outcome === 'aborted' && a.exit_code === -9 && a.artifacts.length === 0;
  return `${a.outcome} (recovered after a crash)${lost ? ': TallyLock stopped before it could record this run, so its result is not known and no file was kept' : ''}`;
}
export const P_9e97def5 = true; // see version.js
