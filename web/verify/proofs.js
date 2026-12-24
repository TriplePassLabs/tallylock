// Proof rows of spec 1B part 1: the time row (RFC 3161) and the Bitcoin row
// (OpenTimestamps, offline or online), their precedence, the report code and the page
// sentences of part 7. checkProofs runs only after integrity passed.

import { ProofError } from './der.js';
import { verifyToken, newBudget, BudgetStop, pinnedRoots } from './rfc3161.js';
import { framePass, evaluate, verifyEvidence, newOtsBudget, noWitness } from './ots.js';
import { observeOnline, requestPlan, takeHeads, OnlineError } from './headers.js';
import { DIFFICULTY } from './difficulty.js';
import { decodeCanonicalBase64 } from './base64.js';

export const CONSISTENCY = (M) => `A timestamp proof on head ${M} was checked, so attempts 1 to ${M} existed by the time it shows.`;
export const ONLINE_NOTE = ' Two public servers agreed on this block. That is not the same as checking the chain yourself.';
export const DIFFICULTY_LINE = `Difficulty table: built ${DIFFICULTY.built_at}, up to height ${DIFFICULTY.last_height}, file SHA-256 ${DIFFICULTY.source_sha256.slice(0, 16)}.`;
const OTS_PHRASE = {
  malformed: 'the proof is not a readable OpenTimestamps file, or it breaks a size limit',
  unsupported: 'the proof uses a version or file hash this page does not accept',
  no_witness: 'the proof has no Bitcoin or pending attestation',
  contradicted: 'a checked Bitcoin header contradicts the proof',
};

const hexBytes = (s) => Uint8Array.from(s.match(/../g), (x) => parseInt(x, 16));

class Mismatch {
  constructor(kind, seq, message) {
    Object.assign(this, { kind, seq, message });
  }
}

function otsMismatch(e, seq) {
  if (!(e instanceof ProofError)) throw e;
  if (e.kind === 'digest_mismatch') {
    return new Mismatch('ots_digest', seq, `the OpenTimestamps proof on head ${seq} does not match the ledger`);
  }
  return new Mismatch('ots_unreadable', seq, `the OpenTimestamps proof on head ${seq} could not be checked: ${OTS_PHRASE[e.kind] ?? e.kind}`);
}

// The attempts after head K, the newest one whose proof counts (receipt._later). Theirs can be missing, unfinished or bad.
const later = (K, M) => `${K + 1 === M ? `Attempt ${M} has` : `Attempts ${K + 1} to ${M} have`} no checked proof in this file.`;

// Part 1, time row.
async function timeRow(heads, digests, roots, M) {
  if (roots === null) return { state: 'roots_damaged', seq: null, tokens: [], text: "The page's pinned roots are damaged. Reload the page." };
  const budget = newBudget();
  const tokens = [];
  for (const h of heads) {
    for (const t of h.tsr) {
      let r;
      try {
        r = await verifyToken(decodeCanonicalBase64(t), digests.get(h.seq), roots, budget);
      } catch (e) {
        if (e instanceof BudgetStop) {
          return { state: 'unsupported', reason: 'signature_budget', seq: null, tokens, text: 'Not checked: this file needs more than 4,000 signature checks, more than any real receipt. Tokens checked before the limit are listed.' };
        }
        if (!(e instanceof ProofError)) throw e;
        if (e.kind === 'imprint') throw new Mismatch('tsr_imprint', h.seq, `the timestamp token on head ${h.seq} does not match the ledger`);
        tokens.push({ seq: h.seq, state: 'rejected', time: null, signer: null, root_sha256: null, reason: e.kind });
        continue;
      }
      tokens.push({ seq: h.seq, state: 'verified', time: r.time, signer: r.tsa, root_sha256: r.root_sha256, reason: null, key: r.time_key, root_name: r.root_name });
    }
  }
  const ok = tokens.filter((t) => t.state === 'verified');
  const first = (seq) => ok.filter((t) => t.seq === seq).reduce((a, b) => (b.key < a.key ? b : a));
  if (ok.some((t) => t.seq === M)) {
    const t = first(M);
    return { state: 'checked', seq: M, tokens, pick: t, text: `Attempts 1 to ${M} signed at ${t.time} by ${t.signer}.` };
  }
  if (ok.length) {
    const K = Math.max(...ok.map((t) => t.seq));
    const t = first(K);
    return { state: 'older_head', seq: K, tokens, pick: t, text: `Attempts 1 to ${K} signed at ${t.time}. ${later(K, M)}` };
  }
  if (tokens.length) return { state: 'not_verified', seq: null, tokens, text: 'No timestamp token in this file passed its check.' };
  return { state: 'no_proof', seq: null, tokens, text: 'No RFC 3161 timestamp in this file.' };
}

const SKIPPED = { state: 'skipped', height: null, confirmations: null, time: null };

// Part 1, Bitcoin row, with the 3.3a budget and the online check of part 4. As in Python
// (receipt.py _bitcoin_row), every proof is framed, budgeted and evaluated in seq order first,
// in every mode, and a proof with no Bitcoin or pending witness fails there (r2 resolution 18);
// then, online, the heights of the proofs that one check takes are observed; then each of those is verified. A proof
// that was left out is not compared with the headers, also when one of its blocks was fetched for another.
async function bitcoinRow(heads, digests, M, opts) {
  const online = opts.online ?? null;
  const base = { checked_against: online ? 'online' : null, providers: null, summary: null };
  const proofs = heads.filter((h) => h.ots !== null);
  if (!proofs.length) return { state: 'no_proof', seq: null, ...base, heads: [], heights: [], items: [], text: 'No OpenTimestamps proof in this file.' };
  const budget = newOtsBudget();
  const evaluated = [];
  for (const p of proofs) {
    let ev;
    try {
      const framed = framePass(decodeCanonicalBase64(p.ots), digests.get(p.seq));
      if (!budget.add(framed)) {
        return { state: 'unsupported', reason: 'ots_budget', seq: null, ...base, heads: [], heights: [], items: [],
          text: 'Not checked: proof too large to evaluate. The OpenTimestamps proofs in this file need more than 1,000,000 operations or 64 MiB of hashing.' };
      }
      ev = evaluate(framed);
      if (!ev.pairs.length && !ev.pending) throw noWitness();
    } catch (e) {
      throw otsMismatch(e, p.seq);
    }
    evaluated.push([p, ev]);
  }
  const { heights, skipped } = takeHeads(evaluated.map(([p, ev]) => ({ seq: p.seq, heights: ev.heights })), opts.blocksOnTop);
  let view = null;
  let summary = null;
  if (online && heights.length) {
    try {
      ({ view, summary } = await (opts.observe ?? observeOnline)(heights, online, { blocksOnTop: opts.blocksOnTop, table: opts.table }));
    } catch (e) {
      if (!(e instanceof OnlineError)) throw e;
      return { state: 'failed', kind: e.kind, seq: null, ...base, heads: [], heights, items: [], text: `The online check failed: ${e.message}` };
    }
  }
  const items = [];
  for (const [p, ev] of evaluated) {
    let v;
    try {
      v = online && skipped.has(p.seq) ? SKIPPED : verifyEvidence(ev, view);
    } catch (e) {
      throw otsMismatch(e, p.seq);
    }
    items.push({ seq: p.seq, state: v.state, height: v.height, confirmations: v.confirmations, time: v.time, heights: ev.heights });
  }
  const row = { ...base, providers: summary, summary, heads: items.map(({ heights: _, ...x }) => x), heights, items };
  const last = items.find((x) => x.seq === M);
  const note = online ? ONLINE_NOTE : '';
  if (last && last.state === 'anchored') return { ...row, state: 'anchored', seq: M, height: last.height, text: `Attempts 1 to ${M} are in Bitcoin block ${last.height}.${note}` };
  const anchored = items.filter((x) => x.state === 'anchored');
  if (anchored.length) {
    const k = anchored[anchored.length - 1];
    return { ...row, state: 'older_head', seq: k.seq, height: k.height, text: `Attempts 1 to ${k.seq} are in Bitcoin block ${k.height}. ${later(k.seq, M)}${note}` };
  }
  // The words of `tallylock verify`: offline, a changed byte in a proof can stay unseen.
  const [proof, it] = items.length === 1 ? ['proof in this file was', 'it'] : ['proofs in this file were', 'them'];
  if (!online) return { ...row, state: last ? last.state : 'not_anchored', seq: null, text: `The OpenTimestamps ${proof} not checked, and a change in ${it} would not show here.` };
  if (last) return { ...row, state: last.state, seq: null, text: `The proof on head ${M} is not anchored yet (${last.state}).` };
  return { ...row, state: 'not_anchored', seq: null, text: `Head ${M} has no Bitcoin proof.` };
}

// Part 1 steps 2 to 7 and the precedence rules. st: {heads, lineHashes, M}; baseCode: the 1A exit code.
// opts: {roots?, online?, blocksOnTop?, table?, observe?}; all but online exist for tests and vectors.
export async function checkProofs(st, baseCode, opts = {}) {
  const M = st.M;
  const heads = st.heads.slice().sort((a, b) => a.seq - b.seq);
  const digests = new Map(heads.map((h) => [h.seq, hexBytes(st.lineHashes[h.seq - 1])]));
  const roots = opts.roots ?? (await pinnedRoots());
  const out = { code: baseCode, proof_mismatch: null, proof_mismatch_kind: null, proof_mismatch_seq: null, consistency: null };
  let time, bitcoin;
  try {
    time = await timeRow(heads, digests, roots, M);
    bitcoin = await bitcoinRow(heads, digests, M, opts);
  } catch (e) {
    if (!(e instanceof Mismatch)) throw e;
    return {
      ...out, code: 2, proof_mismatch: e.message, proof_mismatch_kind: e.kind, proof_mismatch_seq: e.seq,
      time: { state: 'mismatch', text: e.message }, bitcoin: { state: 'not_checked' },
    };
  }
  let code = baseCode;
  if (['unsupported', 'roots_damaged'].includes(time.state) || bitcoin.state === 'unsupported') code = Math.max(code, 4);
  else {
    if (time.state === 'checked' || bitcoin.state === 'anchored') out.consistency = CONSISTENCY(M);
    if (bitcoin.checked_against && bitcoin.state !== 'anchored') code = Math.max(code, 3);
  }
  // A damaged or forged token fails the check, also beside a good one. These two kinds cannot be judged here.
  const damaged = time.tokens.some((t) => ![null, 'untrusted', 'unsupported'].includes(t.reason));
  return { ...out, code: damaged ? Math.max(code, 3) : code, damaged, time, bitcoin };
}

// The heights the button would ask for, and its request count (4.1), or null for no button.
export function onlinePlan(proofs) {
  const b = proofs && proofs.bitcoin;
  if (!b || !b.heights || !b.heights.length || ['unsupported', 'not_checked'].includes(b.state)) return null;
  return { heights: b.heights, ...requestPlan(b.heights) };
}

const first16 = (h) => h.slice(0, 16);

// Why a token failed, in the same words as the terminal: _TOKEN_WORDS in src/tallylock/render.py.
const TOKEN_WORDS = {
  malformed: 'is not a readable timestamp reply',
  rejected: 'holds a refusal, not a timestamp',
  unsupported: 'uses an algorithm, a key or a version that this check does not accept',
  digest: 'was changed after it was signed',
  untrusted: 'is not signed by a service that this check trusts',
  binding: 'does not name its signing certificate correctly',
  signature: 'has a signature that is not valid',
  expired: 'was signed with a certificate that was not valid at that time',
};
const why = (t) => `${TOKEN_WORDS[t.reason] ?? 'failed its check'} (${t.reason}).`;

// 2.10: one line per token.
export function tokenLine(t) {
  if (t.state === 'verified') return `Head ${t.seq}: signed at ${t.time} by ${t.signer}, root ${t.root_name ?? 'from the test roots'} (${first16(t.root_sha256)}).`;
  return `Head ${t.seq}: this timestamp ${why(t)}`;
}

const SHOWN_TOKENS = 5;

// A reader must see every timestamp that failed, also when another one is good and the file is intact.
export function badTokenLines(proofs) {
  const time = proofs ? proofs.time : {};
  const seen = new Map();
  const bad = [];
  for (const t of time.tokens ?? []) {
    seen.set(t.seq, (seen.get(t.seq) ?? 0) + 1);
    if (t.state === 'verified') continue;
    bad.push(`A timestamp in this file does not check out: timestamp ${seen.get(t.seq)} of attempt ${t.seq} ${why(t)}`);
  }
  if (bad.length > SHOWN_TOKENS) bad.splice(SHOWN_TOKENS, bad.length, `${bad.length - SHOWN_TOKENS} more ${bad.length === SHOWN_TOKENS + 1 ? 'does' : 'do'} not check out either.`);
  if (bad.length && ['checked', 'older_head'].includes(time.state)) bad.push('The time below comes from another timestamp, and that one checks out.');
  return bad;
}

// 7.3: the time row on the page, as lines of text.
export function timeLines(proofs, M) {
  const t = proofs ? proofs.time : { state: 'not_checked' };
  const list = (t.tokens ?? []).map(tokenLine);
  switch (t.state) {
    case 'not_checked': return ['Not checked, because the integrity check did not pass.'];
    case 'checked': return [t.text, `Root: ${t.pick.root_name ?? 'a test root'}, SHA-256 ${first16(t.pick.root_sha256)}.`, 'Revocation is not checked.', ...list];
    case 'older_head': return [t.text, 'Revocation is not checked.', ...list];
    case 'mismatch': return [`The proof check stopped: ${t.text}.`];
    default: return [t.text, ...list];
  }
}

// How many proofs the online check left out (receipt.py _bitcoin_row). When the last run's own proof is in a block, that is no loss.
const leftOut = (n, covered) => `${n} older ${n === 1 ? 'proof was' : 'proofs were'} not checked, because one check can ask only for a limited number of blocks.${covered ? ' The newest proof covers every run.' : ''}`;

// 7.4: the Bitcoin row on the page.
export function bitcoinLines(proofs, M) {
  if (!proofs) return ['Not checked, because the integrity check did not pass.'];
  const b = proofs.bitcoin;
  const online = b.checked_against === 'online';
  const skipped = (b.items ?? []).filter((x) => x.state === 'skipped').length;
  const tail = skipped ? [leftOut(skipped, b.state === 'anchored')] : [];
  if (online) {
    if (b.summary) tail.push(`Observed at ${b.summary.observed_at}. Tip heights: ${b.summary.tip_heights.join(' and ')}.`);
    tail.push(DIFFICULTY_LINE);
  }
  const last = (b.items ?? []).find((x) => x.seq === M);
  let line;
  switch (b.state) {
    case 'not_checked': line = 'Not checked, because a proof does not match (see the time row).'; break;
    case 'no_proof': case 'failed': case 'unsupported': case 'anchored': case 'older_head': line = b.text; break;
    case 'insufficient_confirmations': line = `The proof on head ${M} is in Bitcoin block ${last.height}, but fewer than 6 blocks are on top of it yet.`; break;
    case 'insufficient_chain': line = online ? `The proof on head ${M} names a block the servers do not have yet.`
      : `The proof on head ${M} names Bitcoin block ${last.heights.join(', ')}. This page has not checked those blocks yet.`; break;
    case 'pending': line = `The proof on head ${M} is waiting for a Bitcoin block. A newer copy of this file may include it.`; break;
    default: line = `Head ${M} has no Bitcoin proof.`;
  }
  return [...(b.checked_against === null && b.text !== line ? [b.text] : []), line, ...tail];
}
export const P_c687c003 = true; // see version.js
