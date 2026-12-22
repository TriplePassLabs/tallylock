// The page's own sentences: the verdict line of one receipt, and the comparison of two (I-4).
// Every function returns plain text built from fixed words and numbers; case IDs stay separate, as data.

import { scaled, formatThousandths, formatMillionths } from './claim.js';

// The first thing a reader sees or hears. [sentence, class]: only a file that earns it gets 'state-ok'.
export function headline(res) {
  if (res.integrity === 'broken') return ['This receipt is broken.', 'state-bad'];
  if (res.integrity === 'unsupported') return ['This page cannot check this file.', 'state-warn'];
  const but = (what, cls = 'state-bad') => [`The file is intact, but ${what}`, cls];
  const p = res.proofs;
  if (res.import.state === 'inconsistent') return but('its import check failed.');
  if (p.proof_mismatch_kind !== null) return but('a timestamp proof in it does not match.');
  if (res.claim === 'mismatch') return but('its claim does not match its data.');
  if (res.claim === 'not_a_claim') return but('its claim is not a TallyLock claim line.');
  if ([p.time.state, p.bitcoin.state].some((s) => s === 'unsupported' || s === 'roots_damaged')) return but('some of its proofs could not be checked.', 'state-warn');
  if (res.claim === 'no_claim') return ['The file is intact. It makes no claim.', 'state-ok'];
  return ['The file is intact and its claim matches its data.', 'state-ok'];
}

const NAMES = { pass_rate: 'pass rate', cost: 'cost per finished task', interventions: 'human intervention rate' };
const list = (a) => (a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} and ${a.at(-1)}`);
const runs = (n) => `${n} ${n === 1 ? 'run' : 'runs'}`;
const cases = (n) => `${n} ${n === 1 ? 'case' : 'cases'}`;
// A fraction of 0 or more, in the spelling of the claim lines.
const rate = ([n, d]) => formatThousandths(scaled(n, d, 1000n));
const usd = ([n, d], bound) => `${bound ? 'at least ' : ''}${formatMillionths(scaled(n, d, 1000000n, bound))} USD`;
// p, already rounded up to 4 places, as a percentage: "0.0126" is "1.26%".
const percent = (p) => `${Number(p.replace('.', '').slice(0, -2))}.${p.slice(-2)}%`.replace(/\.?0*%$/, '%');

const REASONS = {
  not_valid: (side) => `The ${side} did not pass its own check, so nothing was compared with it.`,
  no_lock: (side) => `The ${side} has no locked case list, so there are no cases to compare. This page compares receipts made with a lock.`,
  different_lock: () => 'The two receipts use different locks: the case list or the rules differ. Their numbers do not measure the same thing.',
  forked: () => "Both files are the same plan, but the baseline's ledger is not an earlier copy of the candidate's. Nothing was compared.",
};

// [word, class, claims] of the whole comparison, worst news first.
function verdict(got) {
  if (got.reason !== null) return ['Not compared', 'state-warn', []];
  const on = Object.entries(got.claims).filter(([, c]) => c !== null);
  const names = (test) => on.filter(([, c]) => test(c)).map(([k]) => NAMES[k]);
  const worse = names((c) => c.state === 'worse');
  if (worse.length) return ['Worse', 'state-bad', worse];
  if (got.runs.baseline === 0 || got.runs.candidate === 0 || tooFew(got.claims.pass_rate)) return ['Not enough runs', 'state-warn', []];
  const unknown = names((c) => c.state === 'unknown');
  if (unknown.length) return ['Not known', 'state-warn', unknown];
  const unclear = names((c) => c.state === 'unclear');
  if (unclear.length) return ['No clear change', 'state-warn', []];
  const better = names((c) => c.better);
  return better.length ? ['Better', 'state-ok', better] : ['No clear change', null, []];
}
// A drop, and no drop could have passed the test with these runs.
const tooFew = (c) => c.state === 'unclear' && c.test.least === null;

export function compareHeadline(got) {
  const [word, cls, claims] = verdict(got);
  return [claims.length ? `${word}: ${list(claims)}` : word, cls];
}

const ofChance = (p) => `If nothing had changed, that would happen by chance in at most ${percent(p)} of comparisons.`;
const chanceDrop = (p) => `If nothing had changed, a difference this large could still happen by chance in up to ${percent(p)} of comparisons.`;
const UNEVEN = 'The runs of one side differ too much from each other to blame the change: one odd run can cause this.';

// The sentences under one counting claim. up: the claim reads as a share that should stay low.
function countLines(c, got, up) {
  const moved = c.drop[0] === 0n ? 'stayed at' : (c.drop[0] > 0n) === up ? 'rose from' : 'fell from';
  const out = [c.drop[0] === 0n ? `It stayed at ${rate(c.baseline)}.` : `It ${moved} ${rate(c.baseline)} to ${rate(c.candidate)}.`];
  if (c.by.includes('D')) out.push(ofChance(c.test.p));
  if (c.by.includes('B')) out.push(`${cases(c.broken.broken)} passed every baseline run and no candidate run. ${ofChance(c.broken.p)}`);
  if (c.state === 'unclear') out.push(c.test.significant && c.guard === 'disagrees' ? UNEVEN : chanceDrop(c.test.p));
  return out;
}

function costLines(c) {
  if (c.baseline === null) return ['The baseline finished no task, so there is no cost to compare with.'];
  if (c.bounds[0]) return ['Some costs in the baseline are unknown, so its cost per finished task is not known.'];
  if (c.candidate === null) return ['The candidate finished no task.'];
  if (c.state === 'unknown') return ['Some costs in the candidate are unknown, so its cost per finished task is not known.'];
  const same = c.baseline[0] * c.candidate[1] === c.candidate[0] * c.baseline[1];
  const out = [same ? `It stayed at ${usd(c.baseline)}.` : `It went from ${usd(c.baseline)} to ${usd(c.candidate, c.bounds[1])}.`];
  if (c.state === 'worse' && !c.bounds[1]) out.push('If nothing had changed, that would happen by chance in at most 0.5% of comparisons.');
  if (c.state === 'unclear') {
    out.push(Math.min(...c.usable) < 2 ? 'Fewer than 2 runs on a side finished a task, so chance cannot be ruled out.'
      : 'The cost differs from run to run too much to rule out chance.');
  }
  return out;
}

const WORDS = { worse: ['Worse.', 'state-bad'], unclear: ['No clear change.', 'state-warn'], unknown: ['Not known.', 'state-warn'], not_worse: ['No clear change.', null] };

// One entry per claim the lock turns on: {name, word, cls, lines}.
export function claimRows(got) {
  if (got.claims === null) return [];
  return Object.entries(got.claims).filter(([, c]) => c !== null).map(([key, c]) => {
    const [word, cls] = c.better && c.state === 'not_worse' ? ['Better.', 'state-ok'] : WORDS[c.state];
    const none = got.runs.baseline === 0 ? 'baseline' : 'candidate';
    const lines = got.runs.baseline === 0 || got.runs.candidate === 0
      ? [`The ${none} has no completed run${got.same_plan ? ' after the baseline' : ''} to compare.`]
      : key === 'cost' ? costLines(c) : countLines(c, got, key === 'interventions');
    return { name: NAMES[key][0].toUpperCase() + NAMES[key].slice(1), word, cls, lines };
  });
}

// What stands behind the verdict and what the comparison could have seen (N-17).
export function compareNotes(got) {
  if (got.reason !== null) return [REASONS[got.reason](got.side)];
  const { baseline: a, candidate: b } = got.runs;
  const out = [`Compared ${runs(b)} of the candidate with ${runs(a)} of the baseline, on ${cases(got.cases)} in the locked set.`];
  if (got.same_plan) out.push("Both files are the same plan. Only the runs after the baseline's last run count as the candidate's.");
  for (const c of got.copies) out.push(`Candidate attempt ${c.seq} holds the same results file as baseline attempt ${c.same_as}. It is a copy, not a new run, so this comparison does not show that anything was tested again.`);
  if (a === 0 || b === 0) return out;
  const p = got.claims.pass_rate;
  if (p.smallest !== null) out.push(`The smallest drop in pass rate this comparison could tell from chance is ${rate(p.smallest)}.`);
  else if (p.test.informative > 0) out.push('With these runs, no drop in pass rate could be told from chance.');
  else out.push('Every case gave the same result in every run.');
  if (p.guard === 'not_possible') {
    out.push(`With fewer than 3 runs on a side, this check cannot tell a real change from one odd run. Make 3 to 5 runs on each side for a firmer answer.`);
  }
  out.push('Each comparison has at most a 5% chance to say "worse" when nothing changed.');
  return out;
}
