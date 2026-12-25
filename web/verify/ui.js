// Page wiring for the receipt checker. File-derived text reaches the page only
// through textContent, escaped for display; nothing from the file is ever set
// as an attribute, link, style or HTML.

import { verifyReceiptBytes, LIMITS } from './verify.js';
import { badTokenLines, timeLines, bitcoinLines, onlinePlan } from './proofs.js';
import { escapeForDisplay, insideQuotes } from './text.js';
import { tamperOneByte, tamperText } from './tamper.js';
import { PROFILES } from './imports.js';
import { runJob, startWorker } from './check.js';
import { isZip, receiptInZip } from './zip.js';
import { parseShare, parsePasted, loadShared, sourceLine, fileLine } from './share.js';
import { headline, belowHeadline, inShort, theNumber, saidToBe, aboutQuotes, notShown, placeOf, outputLine, freshBitcoin, whichFiles, signedBefore, caseFile, compareHeadline, compareWarnings, claimRows, caseLists, compareNotes, outcomeText, WRITES_ONE, NOTHING } from './words.js';
import { readSetup } from './protocol.js';
import { P_9e97def5 as PAGE } from './version.js';

const $ = (id) => document.getElementById(id);
const SHOW_MAX = 600;
const LINK_SECONDS = 120;
// The maker's own title is a quote, so it stays short. All of it stands under "Every detail".
const QUOTE_MAX = 160;
const TITLE_MAX = 80;
// The browser's fetch, handed to headers.js for "Check Bitcoin online" and to share.js for a share link.
const NET = {
  fetch: (url, opts) => fetch(url, opts),
};
// The page's own requests go to its own site: the sample, and a receipt of the Receipts Board.
const SAMPLE_URL = 'sample.tallylock.json';
// The last file checked, sample or chosen, as {file, res, hash}; "Tamper with it" always starts from it.
let original = null;
// The file shown now with the result on show and its offline one, and the online run in progress (an AbortController).
let shownNow = null;
let running = null;
// The two files of a comparison, as {bytes, res}, or null.
const slots = { base: null, cand: null };
// The downloads of share links that run now; "Stop" ends them.
const links = new Set();
// The newest run of each part of the page. An older one that ends later shows nothing.
const newest = {};
function begin(part) {
  if (newest[part]) newest[part].abort();
  $('wrong').hidden = true;
  const ctrl = new AbortController();
  newest[part] = ctrl;
  return { signal: ctrl.signal, abort: () => ctrl.abort(), current: () => newest[part] === ctrl };
}

// File text for display: escaped, cut short when very long, and between two marks for put(). escapeForDisplay
// leaves neither mark in the text itself.
const shown = (value, max = SHOW_MAX) => `\u2068${cut(value, max)}\u2069`;
function cut(value, max) {
  const s = String(value);
  // A character is one or two units, so the start of a long text is enough.
  const head = [...s.slice(0, 2 * max)].slice(0, max).join('');
  if (head.length === s.length) return escapeForDisplay(s);
  let left = 0;
  for (const _ of s.slice(head.length)) left += 1;
  return `${escapeForDisplay(head)} … (${left} more characters)`;
}

// A browser stands still over very many rows: the first ones are shown, with the number of the rest.
const ROWS_MAX = 200;
const some = (list, max = 50) => list.slice(0, max).join(', ') + (list.length > max ? ` and ${list.length - max} more` : '');

// Sets a node's text. File text goes into a <bdi>, so that letters written from right to left cannot move
// the digits and words beside it; the marks themselves never reach the page or a copied text.
function put(node, text) {
  node.replaceChildren(...String(text).split(/\u2068([^\u2069]*)\u2069/).flatMap((part, i) => {
    if (i % 2 === 0) return part === '' ? [] : [part];
    const own = document.createElement('bdi');
    own.textContent = part;
    return [own];
  }));
}

const say = (text) => put($('status'), text);
// The answer to a wrong link stands right below the field.
function wrongLink(text) {
  say('');
  put($('wrong'), text);
  $('wrong').hidden = false;
  // In the middle: a phone's keyboard covers the lower half.
  $('wrong').scrollIntoView({ block: 'center' });
}

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) put(node, text);
  if (cls) node.className = cls;
  return node;
}

function fact(list, name, value, mono = true, cls = null) {
  const [row, dd] = [el('div', null, cls), el('dd', value, mono ? 'value' : null)];
  row.append(el('dt', name), dd);
  list.append(row);
  return dd;
}

function plain(items) {
  const ul = el('ul', null, 'plain');
  ul.append(...items);
  return ul;
}

const json = (v) => JSON.stringify(v);
const errorText = (e) => shown(e?.message || String(e));

// How far the work is, from 0 to 1; null hides the bar and undefined shows it without an end.
function progress(part) {
  const bar = $('progress');
  bar.hidden = part === null;
  if (part === undefined) bar.removeAttribute('value');
  else if (part !== null) bar.value = part;
}

const CLAIM_WORDS = {
  match: 'receipt fields match',
  mismatch: 'do not match',
  not_a_claim: 'not a TallyLock claim line',
  no_claim: 'no claim',
  not_checked: 'not checked, because the import row is inconsistent',
};
const SEGMENTS = { classic: 'Classic line', pass_rate: 'Pass rate', cost: 'Cost per finished task', intervention: 'Human intervention rate' };
const toolOf = (res) => (res.lock ? PROFILES[res.lock.profile][0] : 'the tool named in the lock');

// 5.1 and 5.4: the import row with the trust statement, above the claim rows, for import plans only.
function renderImport(res) {
  const imp = res.import;
  const dd = $('row-import');
  dd.replaceChildren();
  $('import-row').hidden = imp === null || imp.state === 'not an import plan';
  if ($('import-row').hidden) return;
  const where = [imp.seq !== null ? `seq ${imp.seq}` : null, imp.field].filter((x) => x !== null).join(', ');
  dd.append(imp.state === 'consistent' ? el('p', 'consistent', 'state-ok') : el('p', `inconsistent: ${imp.reason} at ${where}`, 'state-bad'));
  // Build note 16: sentence 1 says what was checked, so an inconsistent row says the check failed instead.
  for (const text of [
    imp.state === 'consistent'
      ? `These numbers come from exports in the format of ${toolOf(res)}. TallyLock checked that each export was committed with its attempt and that the claim math is right.`
      : 'The import row failed its check, so TallyLock did not check the claims built on these exports.',
    "It did not check that the tool's scores, costs or human-intervention records are true.",
    'Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.',
    res.completeness,
  ]) dd.append(el('p', text, 'note'));
  const same = res.identical_case_results;
  if (same.length) {
    // Build note 15: one attempt gets the singular sentence.
    const one = same.length === 1;
    dd.append(el('p', `${one ? 'Attempt' : 'Attempts'} ${some(same.map((x) => x.seq))} ${one ? 'has' : 'have'} the same case results as ${one ? 'an earlier attempt' : 'earlier attempts'} (${some(same.map((x) => `${x.seq} as ${x.same_as}`))}). `
      + 'This can mean a fully repeatable system or the same results imported twice; this check cannot tell which.', 'note'));
  }
  dd.append(...reimportLines(res.reimport).map(([text, cls]) => el('p', text, cls)));
}

// Build note 23: say what the page did not recompute, and how to run that check. 0.3 P-5: or what it did.
function reimportLines(all) {
  if (all === null) {
    return [['Not re-derived in this page: it does not re-run the importer on the exports in this file to recompute '
      + "each attempt's case results. To check that, run tallylock verify FILE --reimport; that needs the export bytes in the file.", 'note']];
  }
  const of = (state) => all.filter((r) => r.state === state);
  const bad = of('differs').map((r) => [`The export of attempt ${r.seq} does not give the case results in this file.${r.reason === null ? '' : ` Reading it fails: ${r.reason}.`}`, 'state-bad']);
  if (bad.length) return bad.slice(0, 10);
  const [done, left] = [of('matches').length, of('not_re_derived').length];
  if (done === 0) return [['Not re-derived: this file does not hold the bytes of its exports, only their hashes.', 'note']];
  return [[`Re-derived: this page read the export of ${done === 1 ? '1 attempt' : `${done} attempts`} itself and got the same case results.${left ? ' The other exports are not in this file, only their hashes.' : ''}`, 'state-ok']];
}

function heading(part, [text, cls]) {
  $(`${part}-title`).textContent = text;
  $(`${part}-title`).className = cls ?? '';
}

// Somebody else's words in a sentence of this page. No mark in them looks like the end of the quote, and verify.css slants them.
const quote = (text, max = QUOTE_MAX) => `“${shown(insideQuotes(text), max)}”`;

// The answer, in the order of a person who was given the file. All the rest stands under "Every detail".
function renderAnswer(res, shared) {
  heading('result', headline(res));
  $('lines').replaceChildren(...belowHeadline(res).map(([text, cls]) => el('p', shown(text), cls)));
  const n = theNumber(res);
  $('number').hidden = n === null;
  if (n !== null) $('number').replaceChildren(...(n.name ? [el('p', n.name, 'note')] : []), el('b', n.value), el('p', n.about), ...n.warnings.map((text) => el('p', text, 'state-warn')), ...[n.runs, ...n.notes].filter(Boolean).map((text) => el('p', text, 'note')));
  $('about').hidden = $('limits').hidden = res.integrity !== 'intact';
  if ($('about').hidden) return;
  const { title, submitter, fixed } = saidToBe(res);
  const said = title && submitter ? `The maker says: ${quote(title)}, submitted by ${quote(submitter)}.` : title ? `The maker says: ${quote(title)}.` : submitter ? `The maker says that ${quote(submitter)} submitted it.` : null;
  $('said').replaceChildren(...(said ? [el('p', said), el('p', aboutQuotes([title, submitter].filter(Boolean).length, n), 'note')] : []));
  $('named').replaceChildren();
  for (const [name, text] of fixed) fact($('named'), name, shown(text), false, 'row');
  $('named-note').textContent = fixed.length ? `${fixed.map(([name]) => name).join(' and ').replace(' and T', ' and t')}: the maker's words too, but fixed together with the runs.` : '';
  $('place').textContent = placeOf(res);
  const list = notShown(res, shared);
  $('limits-title').textContent = list.title;
  $('who').hidden = list.first === null;
  $('who').textContent = list.first ?? '';
}

// The color of a row, by what its check found. Any other state has none.
const COLORS = { intact: 'state-ok', match: 'state-ok', checked: 'state-ok', anchored: 'state-ok',
  broken: 'state-bad', mismatch: 'state-bad', failed: 'state-bad', unsupported: 'state-warn', roots_damaged: 'state-warn' };

function renderRows(res) {
  const integ = $('row-integrity');
  integ.replaceChildren(el('span', res.integrity_text, res.foreign ? 'state-warn' : COLORS[res.integrity]));
  if (res.detail) integ.append(el('p', shown(res.detail), 'note'));
  if (res.foreign) integ.append(el('p', WRITES_ONE, 'note'));

  $('row-completeness').textContent = res.completeness ?? 'Not known, because the integrity check did not pass.';
  renderImport(res);

  const claim = $('row-claim');
  claim.replaceChildren();
  if (res.claim === null) {
    claim.append(el('p', 'Not checked, because the integrity check did not pass.'));
  } else {
    let words = CLAIM_WORDS[res.claim];
    if (res.claim === 'mismatch') words += ` (${res.claim_fields.join(', ')})`;
    claim.append(el('p', words, COLORS[res.claim]));
    // One result line per segment of a claim set; values from an export are named by its format.
    const segs = res.claim_segments;
    if (segs.length > 1 || (segs.length && segs[0].type !== 'classic')) {
      for (const s of segs) {
        let text = `${SEGMENTS[s.type]}: ${s.fields.length ? `${CLAIM_WORDS.mismatch} (${s.fields.join(', ')})` : CLAIM_WORDS[s.state]}.`;
        if (s.type !== 'classic' && res.lock) text += ` Values recorded in the ${toolOf(res)} export format (via ${res.lock.profile}).`;
        claim.append(el('p', text, COLORS[s.state]));
      }
    }
    if (res.claim_text !== null) claim.append(el('p', shown(res.claim_text), 'value'));
  }
  claim.append(el('p', res.claim_plans_line, 'note'));
  renderLabel(res.label);

  const M = res.attempts_in_file;
  $('bitcoin').replaceChildren();
  lines($('row-time'), timeLines(res.proofs, M), COLORS[res.proofs?.time.state]);
  $('row-time').prepend(...badTokenLines(res.proofs).map((text) => el('p', shown(text), 'state-warn')));
  const [bitcoin, ...more] = bitcoinLines(res.proofs, M);
  lines($('row-bitcoin'), [bitcoin, ...freshBitcoin(res), ...more], COLORS[res.proofs?.bitcoin.state]);
  onlineBox(res);
  $('time-note').textContent = res.time_note;
}

// Nothing checks the label, so its row says that right under the claim. null: the file is not intact.
function renderLabel(label) {
  $('label-row').hidden = label === null;
  $('row-label').replaceChildren();
  if (label === null) return;
  const links = label.links.map((l) => el('li', shown(l), 'value'));
  $('row-label').append(
    el('p', `Title: ${shown(label.title)}`), el('p', `Submitted by: ${shown(label.submitted_by)}`),
    el('p', 'Title and submitter are the words of whoever made the file, and a change in them would not show here.', 'note'),
    el('p', `Links (shown as text):${links.length ? '' : ' none'}`), ...(links.length ? [plain(links)] : []),
  );
}

// One paragraph per line; later lines are notes.
function lines(dd, list, cls) {
  const more = list.length - ROWS_MAX;
  dd.replaceChildren(...[...list.slice(0, ROWS_MAX), ...(more > 0 ? [`And ${more} more lines, not shown here.`] : [])].map((text, i) => el('p', shown(text), i === 0 ? cls : 'note')));
}

// 4.1: the button, what it sends, and its progress. It is gone once the servers gave an answer.
function onlineBox(res) {
  const plan = onlinePlan(res.proofs);
  const asked = res.proofs?.bitcoin;
  if (plan === null || (asked.checked_against === 'online' && asked.state !== 'failed')) return;
  const box = el('div', null, 'online');
  box.append(
    el('p', `They are blockstream.info and mempool.space, and this page asks them for the block headers at these heights: ${some(plan.heights)}. `
      + 'It sends no part of your file. These servers see your IP address and the heights. '
      + `This makes at most ${plan.requests} requests.`, 'note'),
  );
  const button = el('button', running ? 'Stop' : 'Check Bitcoin online');
  button.type = 'button';
  button.id = 'online';
  button.addEventListener('click', checkOnline);
  box.append(button, el('p', '', 'note progress'));
  $('bitcoin').append(el('p', `This file also holds Bitcoin proofs, and this page has not checked them. The button checks the date ${res.proofs.time.pick ? 'another way, ' : ''}through Bitcoin. It asks two public block services.`), box);
}

const sleep = (ms, signal) => new Promise((resolve, reject) => {
  const t = setTimeout(resolve, ms);
  signal.addEventListener('abort', () => {
    clearTimeout(t);
    reject(signal.reason);
  }, { once: true });
});

async function checkOnline() {
  if (running) {
    running.abort();
    return;
  }
  if (shownNow === null) return;
  const ctrl = new AbortController();
  running = ctrl;
  const now = shownNow;
  $('online').textContent = 'Stop';
  const progress = $('bitcoin').querySelector('.progress');
  progress.textContent = 'Checking: 0 requests so far.';
  const deps = {
    ...NET,
    sleep: (ms) => sleep(ms, ctrl.signal),
    clock: () => performance.now(),
    now: () => new Date().toISOString().replace(/\.[0-9]{3}Z$/, 'Z'),
    signal: ctrl.signal,
    onRequest: (n) => { progress.textContent = `Checking: ${n} requests so far.`; },
  };
  let res = null;
  try {
    res = await verifyReceiptBytes(now.bytes, { online: deps });
  } catch (e) {
    if (!ctrl.signal.aborted) say(`The online check could not run: ${errorText(e)}`);
  }
  running = null;
  if (shownNow !== now) return;
  if (ctrl.signal.aborted || res === null) {
    shownNow = { ...now, res: now.offline };
    verdict(now.offline);
  } else {
    shownNow = { ...now, res };
    if (original?.file.bytes === now.bytes) original.res = res;
    verdict(res);
    const line = bitcoinLines(res.proofs, res.attempts_in_file)[0];
    const against = res.proofs.proof_mismatch_kind !== null;
    say(res.proofs.bitcoin.state === 'failed' ? line : `Online check done. ${against ? headline(res)[0] : line}`);
    if (against) contradicted(now.bytes, res);
  }
  ($('online') ?? $('result-title')).focus();
}

// A comparison checks its files without a network, so one that a server's answer contradicts leaves it.
function contradicted(bytes, res) {
  usable(false);
  for (const side of ['base', 'cand']) if (slots[side]?.bytes === bytes) empty(side, headline(res)[0]);
}

// The parts of a plan that TallyLock writes itself, in words.
const PLAN_WORDS = { configs: 'Files named with --config', diff_sha256: 'Changes that were not committed', head: 'Commit', key: 'Key of command, commit and files' };
function planField(name, value) {
  if (name === 'diff_sha256') return value === NOTHING ? 'none, everything was committed' : shown(`SHA-256 ${value}`);
  if (name === 'configs' && isEmpty(value)) return 'none';
  return shown(typeof value === 'string' && Object.hasOwn(PLAN_WORDS, name) ? value : json(value));
}
const isEmpty = (v) => v !== null && typeof v === 'object' && Object.keys(v).length === 0;
const SETUP_WORDS = { dataset: 'Dataset', harness: 'Harness', model: 'Model', name: '', version: ' version', sha256: ' SHA-256', revision: ' revision' };
const setupRows = (setup) => Object.entries(setup).filter(([k]) => k !== 'format').flatMap(([k, v]) => (k === 'prompt_template_sha256' ? [['Prompt template SHA-256', v]] : k === 'notes' ? [['Notes', v]]
  : k === 'decoding' ? Object.entries(v).map(([name, x]) => [`Decoding: ${name}`, x]) : Object.entries(v).map(([part, x]) => [SETUP_WORDS[k] + SETUP_WORDS[part], x])));

function renderDetails(res) {
  $('details').hidden = res.integrity !== 'intact';
  if ($('details').hidden) return;
  const p = res.plan;
  const facts = $('facts');
  facts.replaceChildren();
  fact(facts, 'Plan name', shown(p.name), false);
  fact(facts, 'Plan ID', p.plan_id);
  fact(facts, 'Plan number', String(p.plan_number));
  fact(facts, 'Runs allowed', String(p.max_attempts));
  fact(facts, 'Command', shown(json(p.argv)));
  const sum = (hex) => (hex ? `, SHA-256 ${shown(hex)}` : '');
  if (p.model.id !== 'unspecified' || p.model.sha256) fact(facts, 'Model', `${shown(p.model.id)} (${shown(p.model.evidence)})${sum(p.model.sha256)}`);
  if (p.dataset.name !== 'unspecified' || p.dataset.sha256) fact(facts, 'Dataset', `${shown(p.dataset.name)}${sum(p.dataset.sha256)}`);
  // A setup in the known form is shown whole, one row for each part: its format limits its length.
  const setup = readSetup(p.plan_fields.setup);
  if (setup) for (const [name, value] of setupRows(setup)) fact(facts, shown(name), shown(value, Infinity));
  const fields = Object.entries(p.plan_fields).filter(([k]) => !(setup && k === 'setup'));
  for (const [k, v] of fields.slice(0, ROWS_MAX)) fact(facts, shown(Object.hasOwn(PLAN_WORDS, k) ? PLAN_WORDS[k] : k), planField(k, v));
  if (fields.length > ROWS_MAX) fact(facts, 'More fields', `and ${fields.length - ROWS_MAX} more, not shown here`, false);
  const l = res.lock;
  if (l) {
    fact(facts, 'Locked set', shown(l.name), false);
    fact(facts, 'Locked cases', String(l.case_count));
    fact(facts, 'Lock', l.lock8);
    fact(facts, 'Import format', l.profile);
    fact(facts, 'Tool reference', l.tool_ref === null ? 'none' : `${shown(l.tool_ref)} (declared)`, false);
    fact(facts, 'Dataset digest', l.content_sha256 === null ? 'none' : `${l.content_sha256} (declared)`);
  }

  $('output-line').textContent = outputLine(res.artifacts);
  const body = $('attempts').tBodies[0];
  body.replaceChildren();
  for (const a of res.attempts.slice(0, ROWS_MAX)) {
    const tr = el('tr');
    const own = a.score === null ? 0 : 1;
    const checked = a.artifacts.filter((x) => x.status === 'checked').length - own;
    const other = a.artifacts.length - checked - own;
    const parts = [];
    if (a.score !== null) parts.push('score file checked');
    if (checked) parts.push(`${checked} more checked`);
    if (other) parts.push(`${other} named only by ${other === 1 ? 'its hash' : 'their hashes'}`);
    tr.append(el('td', String(a.seq)), el('td', outcomeText(a)), el('td', a.score ?? 'none'), el('td', parts.join('; ') || 'none'));
    body.append(tr);
  }
  if (res.attempts.length > ROWS_MAX) {
    const [tr, td] = [el('tr'), el('td', `and ${res.attempts.length - ROWS_MAX} more attempts, not shown here`, 'note')];
    td.colSpan = 4;
    tr.append(td);
    body.append(tr);
  }
}

function verdict(res) {
  renderAnswer(res, shownNow.shared);
  renderRows(res);
}

// "Use the receipt above" is there while the file above is one a reader gave the page.
function usable(on) {
  for (const id of ['use-base', 'use-cand']) $(id).disabled = !on;
}

function show(res, { bytes, line, note = '', from = note, shared = false }, done) {
  if (running) running.abort();
  shownNow = { bytes, res, offline: res, shared };
  put($('file-name'), line);
  put($('source-note'), note);
  // Where it came from stands with what it is too, outside of the fold.
  if (typeof from === 'string') put($('from'), from);
  else $('from').replaceChildren(...from);
  $('source-note').hidden = $('from').hidden = note === '';
  verdict(res);
  renderDetails(res);
  $('every').open = false;
  $('result').hidden = false;
  say(done);
  lead('result');
}

// The first line of an answer takes the focus, and stands at the top of the screen unless it is near there already.
function lead(part) {
  const title = $(`${part}-title`);
  title.focus({ preventScroll: true });
  const { top } = title.getBoundingClientRect();
  if (top < 0 || top > window.innerHeight / 4) $(part).scrollIntoView();
}

// A page that a link opened shows the answer first, and the form below it. two: the link compares two files.
let linked = false;
function answerFirst(two) {
  linked = true;
  document.querySelector('header').after($('work'), $('signed-label'), $('result'), ...(two ? [$('comparison'), $('compare')] : []));
  if (two) return;
  $('compare').append($('comparison'));
  document.querySelector('main').append($('compare'));
}

// The page's address names the file on show: a share link while its file is, else nothing.
// Browsers refuse many changes in a few seconds, so an equal one is left alone.
function address(hash) {
  if (location.hash !== hash) history.replaceState(null, '', hash === '' ? location.pathname : hash);
}

// Nothing of an earlier file stays on show while the next one loads.
function clearResult() {
  if (running) running.abort();
  original = null;
  shownNow = null;
  $('tamper').disabled = true;
  usable(false);
  $('result').hidden = true;
  $('signed-label').hidden = true;
}

// load(run): {bytes, line, name, note}. what: the file in the page's own words. fail: says why there is no answer.
async function checkOriginal(load, what, hash = '', fail = say) {
  const run = begin('file');
  clearResult();
  address(hash);
  say('Checking…');
  progress(undefined);
  try {
    const file = await load(run);
    const res = await runJob('check', [file.bytes], (x) => { if (run.current()) progress(x); });
    if (!run.current()) return;
    // P-1: a signed label gets one fixed block and nothing from the file.
    if (res.signed_label) {
      $('signed-label').hidden = false;
      $('result').hidden = true;
      say('');
      return;
    }
    progress(null);
    // Where the answer stands first, it says itself that the check is done.
    show(res, file, linked ? '' : `Checked ${what}.`);
    original = { file, res, hash };
    $('tamper').disabled = res.integrity !== 'intact';
    usable(true);
  } catch (e) {
    if (run.current()) fail(`This page could not check ${what}: ${errorText(e)}`);
  } finally {
    if (run.current()) progress(null);
  }
}

const sized = (name, size) => `File: ${name} (${size} bytes)`;

async function readFile(file) {
  // Reading one byte past the limit is enough for the size check.
  const part = file.size > LIMITS.file ? file.slice(0, LIMITS.file + 1) : file;
  const bytes = new Uint8Array(await part.arrayBuffer());
  if (!isZip(bytes)) return { bytes, name: shown(file.name), line: sized(shown(file.name), file.size) };
  if (file.size > LIMITS.file) throw new Error(`the .zip is larger than ${LIMITS.file / 1048576} MB. Unpack it, and choose the receipt.`);
  const one = await receiptInZip(bytes, LIMITS.file);
  const beside = one.others ? `, which holds ${one.others === 1 ? '1 other file that was' : `${one.others} other files that were`} not opened` : '';
  return { bytes: one.bytes, name: shown(one.name), line: sized(shown(one.name), one.bytes.length), note: `Unpacked from ${shown(file.name)}${beside}.` };
}

const check = (file) => checkOriginal(() => readFile(file), 'the file');

// The one address that the page makes. Its parts passed the grammar in share.js.
function fromGitHub({ owner, repo, commit, path }) {
  const a = el('a', `${owner}/${repo}`, 'jump');
  a.href = `https://github.com/${owner}/${repo}/blob/${commit}/${path}`;
  return ['Opened from the address ', a, ' on GitHub.'];
}

// S-3: the one file a share link names, from GitHub. line: the run that the status line belongs to.
async function readShared(ref, run, line = run) {
  const wait = (text) => { if (run.current() && line.current()) say(text); };
  const late = setTimeout(run.abort, LINK_SECONDS * 1000);
  links.add(run);
  $('stop').hidden = false;
  try {
    const bytes = await loadShared(ref, LIMITS.file, { ...NET, signal: run.signal,
      sleep: async (ms) => { await sleep(ms, run.signal); wait('Asking GitHub again…'); },
      onWait: (ms) => wait(`GitHub did not give the file yet. This page asks again in ${ms / 1000} seconds…`) });
    return { bytes, name: ref.path, line: fileLine(ref, bytes.length), note: sourceLine(ref), from: fromGitHub(ref), shared: true };
  } catch (e) {
    throw run.stopped ? new Error('you stopped the download.') : e;
  } finally {
    clearTimeout(late);
    links.delete(run);
    $('stop').hidden = links.size === 0;
  }
}

function stopLinks() {
  for (const run of links) {
    run.stopped = true;
    run.abort();
  }
  // The button goes away, so the focus moves to the first way to go on.
  $('pick').focus();
}

const hashOf = ({ owner, repo, commit, path }) => `${owner}/${repo}/${commit}/${path}`;

async function openShare({ file, base }, fail) {
  if (base === null) {
    await checkOriginal((run) => readShared(file, run), 'the linked file', `#gh=${hashOf(file)}`, fail);
    return;
  }
  const run = begin('file');
  clearResult();
  address(`#gh=${hashOf(file)}&base=${hashOf(base)}`);
  progress(null);
  say('This link compares two receipts. Loading them…');
  await Promise.all([fill('base', (side) => readShared(base, side, run)), fill('cand', (side) => readShared(file, side, run))]);
  // The sides say what became of their files.
  if (run.current()) say('');
}

// The page's address when it opens, and when a reader changes it.
function openAddress() {
  if (location.hash === '') return;
  const link = parseShare(location.hash);
  answerFirst(link !== null && link.base !== null);
  if (link !== null) {
    openShare(link);
    return;
  }
  begin('file');
  clearResult();
  for (const side of ['base', 'cand']) empty(side, 'No file yet.');
  progress(null);
  say('This is not a valid share link, so nothing was loaded. Ask for the link again, or choose the file here.');
}

function openText(text) {
  const link = parsePasted(text);
  if (link?.says) return wrongLink(link.says);
  if (link?.board) return checkOriginal(() => ownFile(link.board, `receipt ${link.board.split('/').pop()} of the Receipts Board`), 'the receipt from the board', '', wrongLink);
  if (link !== null) return openShare(link, wrongLink);
  if (!/^\s*\{/.test(text)) {
    return wrongLink('That is no link to a receipt, and not the text of one.');
  }
  return checkOriginal(async () => {
    const bytes = new TextEncoder().encode(text);
    return { bytes, name: 'pasted text', line: `Pasted text (${bytes.length} bytes)` };
  }, 'the pasted text');
}

// A pasted file or receipt never enters the text field, which would be slow on a phone.
function paste(e) {
  const data = e.clipboardData;
  if (!data) return;
  const text = data.getData('text');
  if (data.files?.[0]) check(data.files[0]);
  else if (/^\s*\{/.test(text) || parsePasted(text) !== null) openText(text);
  else return;
  e.preventDefault();
}

// Takes one file out of the comparison, and so the comparison off the page.
function empty(side, words) {
  begin(side);
  begin('compare');
  slots[side] = null;
  $('comparison').hidden = true;
  $('compare-status').textContent = '';
  $(`state-${side}`).textContent = words;
}

// I-4: one side of the comparison. With both sides there, the comparison runs.
async function fill(side, load) {
  empty(side, 'Checking…');
  const run = begin(side);
  const state = $(`state-${side}`);
  try {
    const { bytes, line, note = '' } = await load(run);
    const res = await runJob('check', [bytes], () => {});
    if (!run.current()) return;
    put(state, `${res.signed_label ? 'This is a signed label, not a receipt.' : inShort(res)} ${line} ${note}`.trim());
    if (!res.signed_label) slots[side] = { bytes, res };
  } catch (e) {
    if (run.current()) put(state, `This page could not check the file: ${errorText(e)}`);
  }
  if (run.current() && slots.base !== null && slots.cand !== null) await compare();
}

function theFiles() {
  const both = [slots.base.res, slots.cand.res];
  if (both.some((res) => res.integrity !== 'intact')) return [];
  const [a, b] = whichFiles(...both);
  const swapped = signedBefore(a, b);
  return [...[['Before', a], ['Now', b]].map(([when, { said, title }]) => el('p', `${when}: ${said}.${title ? ` The maker calls it ${quote(title, TITLE_MAX)}.` : ''}`)), ...(swapped ? [el('p', swapped, 'state-warn')] : [])];
}

async function compare() {
  const run = begin('compare');
  const state = $('compare-status');
  state.textContent = 'Comparing…';
  let got;
  try {
    got = await runJob('compare', [slots.base.bytes, slots.cand.bytes], () => {});
  } catch (e) {
    if (run.current()) put(state, `This browser could not finish the comparison (${errorText(e)}). Run tallylock compare BASELINE CANDIDATE --claims instead.`);
    return;
  }
  if (!run.current()) return;
  heading('comparison', compareHeadline(got));
  $('comparison-files').replaceChildren(...theFiles());
  const names = [slots.base.res, slots.cand.res].map((res) => { const name = caseFile(res); return name && quote(name, TITLE_MAX); });
  $('comparison-warnings').replaceChildren(...compareWarnings(got, names, (name) => quote(name, TITLE_MAX)).map((text) => el('p', text, 'state-warn')));
  $('claims').replaceChildren();
  for (const { name, word, cls, lines: text } of claimRows(got)) lines(fact($('claims'), name, null, false, 'row'), [word, ...text], cls);
  $('moved').replaceChildren(...caseLists(got).flatMap(caseList));
  $('comparison-notes').replaceChildren(...compareNotes(got).map((text) => {
    const li = el('li');
    // A command stands between backticks. No text of a file is in these sentences.
    li.append(...text.split('`').map((part, i) => (i % 2 ? el('code', part) : part)));
    return li;
  }));
  state.textContent = '';
  $('comparison').hidden = false;
  if (linked) say('');
  lead('comparison');
}

// Case IDs come from the files: shown as text, escaped.
function caseList({ title, note, rows, more }) {
  return [title && el('h3', `${title}: ${rows.length + more}`), note && el('p', note, title && 'note'),
    rows.length > 0 && plain(rows.map(([id, what]) => el('li', shown(id) + what))), more && el('p', `And ${more} more.`, 'note')].filter(Boolean);
}

async function ownFile(url, name) {
  const reply = await fetch(url, { cache: 'no-store', credentials: 'omit', redirect: 'error' });
  if (!reply.ok) throw new Error(`the server answered ${reply.status}`);
  const bytes = new Uint8Array(await reply.arrayBuffer());
  return { bytes, name, line: sized(name, bytes.length) };
}

const trySample = () => checkOriginal(() => ownFile(SAMPLE_URL, `${SAMPLE_URL}, the sample from this site`), 'the sample');

function showOriginal() {
  begin('file');
  const { file, res, hash } = original;
  address(hash);
  show(res, file, '');
  usable(res.proofs.proof_mismatch_kind === null);
}

async function tamper() {
  if (original === null) return;
  const t = tamperOneByte(original.file.bytes);
  const run = begin('file');
  progress(0);
  try {
    const res = await runJob('check', [t.bytes], (x) => { if (run.current()) progress(x); });
    if (!run.current()) return;
    // The changed copy is not the file of a share link, and not one to compare.
    address('');
    usable(false);
    progress(null);
    show(res, { bytes: t.bytes, line: sized(`${original.file.name}, a copy with one byte changed`, t.bytes.length) }, '');
    const [title, ...rest] = tamperText(t, res, original.res);
    heading('result', [title, null]);
    const back = el('button', 'Show the original again', 'secondary');
    back.type = 'button';
    back.id = 'back';
    back.addEventListener('click', showOriginal);
    $('lines').replaceChildren(...rest.map((text) => el('p', text)), back);
  } catch (e) {
    if (run.current()) say(`This page could not check the changed copy: ${errorText(e)}`);
  } finally {
    if (run.current()) progress(null);
  }
}

// A file input with its button, and a drop target around them.
function fileInput(target, button, input, take) {
  button.addEventListener('click', () => input.click());
  input.addEventListener('change', () => {
    if (input.files?.[0]) take(input.files[0]);
    input.value = '';
  });
  target.addEventListener('dragover', (e) => {
    e.preventDefault();
    target.classList.add('over');
  });
  target.addEventListener('dragleave', () => target.classList.remove('over'));
  target.addEventListener('drop', (e) => {
    e.preventDefault();
    target.classList.remove('over');
    const f = e.dataTransfer?.files?.[0];
    if (f) take(f);
  });
}

// I-5: with no network, sw.js serves the saved copy of this page under saved/VERSION/.
function offline() {
  const saved = /\/saved\/([0-9a-f]{12})/.exec(location.pathname);
  if (saved === null) {
    if (navigator.serviceWorker) navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).catch(() => {});
    return;
  }
  $('offline').textContent = `You are offline. This is the saved copy of this page, version ${saved[1]}. A newer version may fix a fault in this one. Reload the page when you are online again. The sample, share links and the Bitcoin check need a network.`;
  $('offline').hidden = false;
}

// index.html has all of these off, so that none looks alive before this code runs. What needs a file on show stays off.
function controls(on) {
  for (const id of ['pick', 'sample', 'link', 'open', 'pick-base', 'pick-cand']) $(id).disabled = !on;
  for (const id of ['tamper', 'use-base', 'use-cand']) $(id).disabled = true;
}

// Where this page cannot check anything, it says why, at the top too, and its buttons are off.
function refuse(why) {
  say(why);
  $('offline').textContent = why;
  $('offline').hidden = false;
  controls(false);
}

function setup() {
  $('late')?.remove();
  // Stop the browser from opening a file dropped anywhere on the page.
  for (const type of ['dragover', 'drop']) window.addEventListener(type, (e) => e.preventDefault());
  // The modules are of one version, or none of them would run (version.js). index.html can still be of another one.
  if (document.documentElement.dataset.page !== PAGE) return refuse('This page got files from two versions, so it checks nothing. Reload the page.');
  // Path rules follow Unicode 15.0.0. An engine older than that leaves U+1E08F (class 230, new in
  // 15.0) before U+0316 (class 220), so it could accept a path the reference rejects.
  if ('\u{1E08F}̖'.normalize('NFC') !== '̖\u{1E08F}') {
    return refuse("This browser's Unicode data is older than 15.0, so this page cannot check files here. Update the browser, or run tallylock verify FILE.");
  }
  offline();
  startWorker(PAGE);
  say('');
  $('sample').addEventListener('click', trySample);
  $('tamper').addEventListener('click', tamper);
  $('stop').addEventListener('click', stopLinks);
  $('to-compare').addEventListener('click', () => {
    $('compare').scrollIntoView();
    $('compare-title').focus({ preventScroll: true });
  });
  fileInput($('drop'), $('pick'), $('file'), check);
  for (const side of ['base', 'cand']) {
    // A file chosen by hand ends what a comparison link in the address says.
    const take = (load) => {
      if (location.hash.includes('&base=')) address('');
      return fill(side, load);
    };
    fileInput($(`slot-${side}`), $(`pick-${side}`), $(`file-${side}`), (file) => take(() => readFile(file)));
    $(`use-${side}`).addEventListener('click', () => {
      const { bytes, name } = original.file;
      return take(async () => ({ bytes, line: sized(name, bytes.length) }));
    });
  }
  const link = $('link');
  $('open').addEventListener('click', () => openText(link.value));
  link.addEventListener('keydown', (e) => { if (e.key === 'Enter') openText(link.value); });
  document.addEventListener('paste', paste);
  window.addEventListener('hashchange', openAddress);
  controls(true);
  openAddress();
}

setup();
