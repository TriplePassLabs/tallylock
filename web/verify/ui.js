// Page wiring for the receipt checker. File-derived text reaches the page only
// through textContent, escaped for display; nothing from the file is ever set
// as an attribute, link, style or HTML.

import { verifyReceiptBytes, LIMITS } from './verify.js';
import { badTokenLines, timeLines, bitcoinLines, onlinePlan } from './proofs.js';
import { escapeForDisplay } from './text.js';
import { tamperOneByte, tamperText } from './tamper.js';
import { PROFILES } from './imports.js';
import { runJob, startWorker } from './check.js';
import { parseShare, parsePasted, loadShared, sourceLine, fileLine } from './share.js';
import { headline, compareHeadline, claimRows, compareNotes, outcomeText } from './words.js';

const $ = (id) => document.getElementById(id);
const SHOW_MAX = 600;
const LINK_SECONDS = 120;
// The browser's fetch, handed to headers.js for "Check Bitcoin online" and to share.js for a share link.
const NET = {
  fetch: (url, opts) => fetch(url, opts),
};
// The page's one request of its own: a real board receipt next to the page, and only when
// "Try a sample" is pressed.
const SAMPLE_URL = 'sample.tallylock.json';
// The last file checked, sample or chosen; "Tamper with it" always starts from it.
let original = null;
// The file shown now with the result on show and its offline one, and the online run in progress (an AbortController).
let shownNow = null;
let running = null;
// The two files of a comparison, as {bytes, name}, or null.
const slots = { base: null, cand: null };
// The downloads of share links that run now; "Stop" ends them.
const links = new Set();
// The newest run of each part of the page. An older one that ends later shows nothing.
const newest = {};
function begin(part) {
  if (newest[part]) newest[part].abort();
  const ctrl = new AbortController();
  newest[part] = ctrl;
  return { signal: ctrl.signal, abort: () => ctrl.abort(), current: () => newest[part] === ctrl };
}

// File text for display: escaped, cut short when very long, and between two marks for put(). escapeForDisplay
// leaves neither mark in the text itself.
const shown = (value) => `\u2068${cut(value)}\u2069`;
function cut(value) {
  const s = String(value);
  // A character is one or two units, so the start of a long text is enough.
  const head = [...s.slice(0, 2 * SHOW_MAX)].slice(0, SHOW_MAX).join('');
  if (head.length === s.length) return escapeForDisplay(s);
  let left = 0;
  for (const _ of s.slice(head.length)) left += 1;
  return `${escapeForDisplay(head)} … (${left} more characters)`;
}

// A file decides how long its lists are, and a browser stands still over very many rows: the first ones
// are shown, with the number of the rest.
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

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) put(node, text);
  if (cls) node.className = cls;
  return node;
}

function fact(list, name, value, mono = true) {
  const row = document.createElement('div');
  row.append(el('dt', name), el('dd', value, mono ? 'value' : null));
  list.append(row);
}

const json = (v) => JSON.stringify(v);
const errorText = (e) => shown(e && e.message ? e.message : String(e));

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

function renderRows(res) {
  const integ = $('row-integrity');
  integ.replaceChildren(el('span', res.integrity_text,
    res.integrity === 'intact' ? 'state-ok' : res.integrity === 'unsupported' ? 'state-warn' : 'state-bad'));
  if (res.detail) integ.append(el('p', shown(res.detail), 'note'));

  $('row-completeness').textContent = res.completeness ?? 'Not known, because the integrity check did not pass.';
  renderImport(res);

  const claim = $('row-claim');
  claim.replaceChildren();
  if (res.claim === null) {
    claim.append(el('p', 'Not checked, because the integrity check did not pass.'));
  } else {
    let words = CLAIM_WORDS[res.claim];
    if (res.claim === 'mismatch') words += ` (${res.claim_fields.join(', ')})`;
    claim.append(el('p', words, res.claim === 'match' ? 'state-ok' : res.claim === 'mismatch' ? 'state-bad' : null));
    // One result line per segment of a claim set; values from an export are named by its format.
    const segs = res.claim_segments;
    if (segs.length > 1 || (segs.length && segs[0].type !== 'classic')) {
      for (const s of segs) {
        let text = `${SEGMENTS[s.type]}: ${s.fields.length ? `${CLAIM_WORDS.mismatch} (${s.fields.join(', ')})` : CLAIM_WORDS[s.state]}.`;
        if (s.type !== 'classic' && res.lock) text += ` Values recorded in the ${toolOf(res)} export format (via ${res.lock.profile}).`;
        claim.append(el('p', text, s.state === 'match' ? 'state-ok' : s.state === 'mismatch' ? 'state-bad' : null));
      }
    }
    if (res.claim_text !== null) claim.append(el('p', shown(res.claim_text), 'value'));
  }
  claim.append(el('p', res.claim_plans_line, 'note'));

  const M = res.attempts_in_file;
  const t = res.proofs ? res.proofs.time.state : null;
  lines($('row-time'), timeLines(res.proofs, M), t === 'checked' ? 'state-ok' : t === 'mismatch' ? 'state-bad'
    : ['unsupported', 'roots_damaged'].includes(t) ? 'state-warn' : null);
  $('row-time').prepend(...badTokenLines(res.proofs).map((text) => el('p', shown(text), 'state-warn')));
  const b = res.proofs ? res.proofs.bitcoin.state : null;
  lines($('row-bitcoin'), bitcoinLines(res.proofs, M), b === 'anchored' ? 'state-ok' : b === 'failed' ? 'state-bad'
    : b === 'unsupported' ? 'state-warn' : null);
  onlineBox(res);
  $('time-note').textContent = res.time_note;
}

// One paragraph per line; later lines are notes.
function lines(dd, list, cls) {
  const more = list.length - ROWS_MAX;
  dd.replaceChildren(...[...list.slice(0, ROWS_MAX), ...(more > 0 ? [`And ${more} more lines, not shown here.`] : [])].map((text, i) => el('p', shown(text), i === 0 ? cls : 'note')));
}

// 4.1: the button, what it sends, and its progress.
function onlineBox(res) {
  const plan = onlinePlan(res.proofs);
  if (plan === null) return;
  const box = el('div', null, 'online');
  box.append(
    el('p', `This asks blockstream.info and mempool.space for Bitcoin block headers at these heights: ${some(plan.heights)}. `
      + 'It sends no part of your file. These servers see your IP address and the heights. '
      + `This makes at most ${plan.requests} requests.`, 'note'),
  );
  const button = el('button', running ? 'Stop' : 'Check Bitcoin online');
  button.type = 'button';
  button.id = 'online';
  button.addEventListener('click', checkOnline);
  box.append(button, el('p', '', 'note progress'));
  $('row-bitcoin').append(box);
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
  const progress = $('row-bitcoin').querySelector('.progress');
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
    if (!ctrl.signal.aborted) put($('status'), `The online check could not run: ${errorText(e)}`);
  }
  running = null;
  if (shownNow !== now) return;
  if (ctrl.signal.aborted || res === null) {
    shownNow = { ...now, res: now.offline };
    verdict(now.offline);
  } else {
    shownNow = { ...now, res };
    verdict(res);
    const line = bitcoinLines(res.proofs, res.attempts_in_file)[0];
    const against = res.proofs.proof_mismatch_kind !== null;
    $('status').textContent = res.proofs.bitcoin.state === 'failed' ? line : `Online check done. ${against ? headline(res)[0] : line}`;
    if (against) contradicted(now.bytes, res);
  }
  ($('online') ?? $('result-title')).focus();
}

// A comparison checks its files without a network, so one that a server's answer contradicts leaves it.
function contradicted(bytes, res) {
  usable(false);
  for (const side of ['base', 'cand']) if (slots[side] === bytes) empty(side, headline(res)[0]);
}

function renderDetails(res) {
  const details = $('details');
  if (res.integrity !== 'intact') {
    details.hidden = true;
    return;
  }
  const p = res.plan;
  const facts = $('facts');
  facts.replaceChildren();
  fact(facts, 'Plan name', shown(p.name), false);
  fact(facts, 'Plan ID', p.plan_id);
  fact(facts, 'Plan number', String(p.plan_number));
  fact(facts, 'Attempts allowed', String(p.max_attempts));
  fact(facts, 'Command (argv)', shown(json(p.argv)));
  fact(facts, 'Model', `${shown(p.model.id)} (${shown(p.model.evidence)})${p.model.sha256 ? `, sha256 ${shown(p.model.sha256)}` : ''}`);
  fact(facts, 'Dataset', `${shown(p.dataset.name)}${p.dataset.sha256 ? `, sha256 ${shown(p.dataset.sha256)}` : ', no digest'}`);
  const fields = Object.entries(p.plan_fields);
  for (const [k, v] of fields.slice(0, ROWS_MAX)) fact(facts, shown(k), shown(json(v)));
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

  $('output-line').textContent = res.output_line;
  const body = $('attempts').tBodies[0];
  body.replaceChildren();
  for (const a of res.attempts.slice(0, ROWS_MAX)) {
    const tr = document.createElement('tr');
    const checked = a.artifacts.filter((x) => x.status === 'checked').length - (a.score === null ? 0 : 1);
    const other = a.artifacts.length - checked - (a.score === null ? 0 : 1);
    const parts = [];
    if (a.score !== null) parts.push('score artifact checked');
    if (checked) parts.push(`${checked} output files checked`);
    if (other) parts.push(`${other} committed, bytes not included`);
    tr.append(el('td', String(a.seq)), el('td', outcomeText(a)), el('td', a.score ?? 'none'), el('td', parts.join('; ') || 'none'));
    body.append(tr);
  }
  if (res.attempts.length > ROWS_MAX) {
    const [tr, td] = [document.createElement('tr'), el('td', `and ${res.attempts.length - ROWS_MAX} more attempts, not shown here`, 'note')];
    td.colSpan = 4;
    tr.append(td);
    body.append(tr);
  }

  const label = $('label');
  label.replaceChildren();
  fact(label, 'Title', shown(res.label.title), false);
  fact(label, 'Submitted by', shown(res.label.submitted_by), false);
  const links = document.createElement('ul');
  links.className = 'plain';
  for (const l of res.label.links) links.append(el('li', shown(l), 'value'));
  const row = document.createElement('div');
  const dd = el('dd', res.label.links.length ? null : 'none');
  if (res.label.links.length) dd.append(links);
  row.append(el('dt', 'Links (shown as text)'), dd);
  label.append(row);
  details.hidden = false;
}

// The heading and the rows always come from the same result.
function verdict(res) {
  [$('result-title').textContent, $('result-title').className] = headline(res);
  renderRows(res);
}

// "Use the receipt above" is there while the file above is one a reader gave the page.
function usable(on) {
  for (const id of ['use-base', 'use-cand']) $(id).disabled = !on;
}

// The verdict comes first and takes the focus, so a screen reader starts there.
function show(res, bytes, line, note, done) {
  if (running) running.abort();
  shownNow = { bytes, res, offline: res };
  put($('file-name'), line);
  $('source-note').textContent = note;
  $('source-note').hidden = note === '';
  verdict(res);
  renderDetails(res);
  $('result').hidden = false;
  $('status').textContent = done(res);
  $('result-title').focus();
}

// The page's address names the file on show: a share link while its file is, else nothing.
// Browsers refuse to change the address again after 100 or 200 times in a few seconds, so an equal one is left alone.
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

// load(run): {bytes, line, name, note}. what: the file in the page's own words.
async function checkOriginal(load, what, hash = '') {
  const run = begin('file');
  const status = $('status');
  clearResult();
  address(hash);
  status.textContent = 'Checking…';
  progress(undefined);
  try {
    const { bytes, line, name, note = '' } = await load(run);
    const res = await runJob('check', [bytes], (x) => { if (run.current()) progress(x); });
    if (!run.current()) return;
    // P-1: a signed label gets one fixed block and nothing from the file.
    if (res.signed_label) {
      $('signed-label').hidden = false;
      $('result').hidden = true;
      status.textContent = '';
      return;
    }
    show(res, bytes, line, note, () => `Checked ${what}. Integrity: ${res.integrity}.`);
    original = { bytes, name };
    $('tamper').disabled = false;
    usable(true);
  } catch (e) {
    if (run.current()) put(status, `This page could not check ${what}: ${errorText(e)}`);
  } finally {
    if (run.current()) progress(null);
  }
}

const sized = (name, size) => `File: ${name} (${size} bytes)`;

async function readFile(file) {
  // Reading one byte past the limit is enough for the size check.
  const part = file.size > LIMITS.file ? file.slice(0, LIMITS.file + 1) : file;
  return { bytes: new Uint8Array(await part.arrayBuffer()), name: shown(file.name), line: sized(shown(file.name), file.size) };
}

const check = (file) => checkOriginal(() => readFile(file), 'the file');

// S-3: the one file a share link names, from GitHub.
async function readShared(ref, run) {
  const late = setTimeout(run.abort, LINK_SECONDS * 1000);
  links.add(run);
  $('stop').hidden = false;
  try {
    const bytes = await loadShared(ref, LIMITS.file, { ...NET, signal: run.signal });
    return { bytes, name: ref.path, line: fileLine(ref, bytes.length), note: sourceLine(ref) };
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

async function openShare({ file, base }) {
  if (base === null) {
    await checkOriginal((run) => readShared(file, run), 'the linked file', `#gh=${hashOf(file)}`);
    return;
  }
  begin('file');
  clearResult();
  address(`#gh=${hashOf(file)}&base=${hashOf(base)}`);
  progress(null);
  $('status').textContent = 'This link compares two receipts. The result is below.';
  await Promise.all([fill('base', (run) => readShared(base, run)), fill('cand', (run) => readShared(file, run))]);
}

// The page's address when it opens, and when a reader changes it.
function openAddress() {
  if (location.hash === '') return;
  const link = parseShare(location.hash);
  if (link !== null) {
    openShare(link);
    return;
  }
  begin('file');
  clearResult();
  for (const side of ['base', 'cand']) empty(side, 'No file yet.');
  progress(null);
  $('status').textContent = 'This is not a valid share link, so nothing was loaded. Ask for the link again, or choose the file here.';
}

function openText(text) {
  const link = parsePasted(text);
  if (link !== null) return openShare(link);
  if (!/^\s*\{/.test(text)) {
    $('status').textContent = 'That is not a share link of this page, and not the text of a receipt.';
    return undefined;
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
  if (data.files && data.files[0]) check(data.files[0]);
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
    put(state, `${res.signed_label ? 'This is a signed label, not a receipt.' : headline(res)[0]} ${line} ${note}`.trim());
    if (!res.signed_label) slots[side] = bytes;
  } catch (e) {
    if (run.current()) put(state, `This page could not check the file: ${errorText(e)}`);
  }
  if (run.current() && slots.base !== null && slots.cand !== null) await compare();
}

async function compare() {
  const run = begin('compare');
  const title = $('comparison-title');
  const state = $('compare-status');
  state.textContent = 'Comparing…';
  let got;
  try {
    got = await runJob('compare', [slots.base, slots.cand], () => {});
  } catch (e) {
    if (run.current()) put(state, `This browser could not finish the comparison (${errorText(e)}). Run tallylock compare BASELINE CANDIDATE --claims instead.`);
    return;
  }
  if (!run.current()) return;
  [title.textContent, title.className] = compareHeadline(got);
  $('claims').replaceChildren(...claimRows(got).map(({ name, word, cls, lines: text }) => {
    const row = el('div', null, 'row');
    const dd = el('dd', null);
    lines(dd, [word, ...text], cls);
    row.append(el('dt', name), dd);
    return row;
  }));
  const { pass_rate: p, interventions: h } = got.claims ?? {};
  // So few can also be chance (test B).
  const maybe = (c) => (c.broken.significant ? '' : 'Possibly broken. ');
  $('moved').replaceChildren(...(p && p.newly_broken ? [
    ...caseList(`${maybe(p)}Cases that passed every baseline run and no candidate run`, p.newly_broken),
    ...caseList('Cases that passed no baseline run and every candidate run', p.newly_fixed),
  ] : []), ...(h && h.newly_broken ? [
    ...caseList(`${maybe(h)}Cases that needed a human in every candidate run and in no baseline run`, h.newly_broken),
    ...caseList('Cases that needed a human in no candidate run and in every baseline run', h.newly_fixed),
  ] : []));
  $('comparison-notes').replaceChildren(...compareNotes(got).map((text) => el('li', text)));
  state.textContent = '';
  $('comparison').hidden = false;
  title.focus();
}

// Case IDs come from the files: shown as text, escaped.
function caseList(title, { ids, left_out: more }) {
  if (!ids.length) return [];
  const ul = el('ul', null, 'plain');
  ul.append(...ids.map((id) => el('li', shown(id), 'value')));
  return [el('h3', `${title}: ${ids.length + more}`), ul, ...(more ? [el('p', `And ${more} more.`, 'note')] : [])];
}

function trySample() {
  return checkOriginal(async () => {
    const reply = await fetch(SAMPLE_URL, { cache: 'no-store', credentials: 'omit', redirect: 'error' });
    if (!reply.ok) throw new Error(`the server answered ${reply.status}`);
    const bytes = new Uint8Array(await reply.arrayBuffer());
    const name = `${SAMPLE_URL}, the sample from this site`;
    return { bytes, name, line: sized(name, bytes.length) };
  }, 'the sample');
}

async function tamper() {
  if (original === null) return;
  const t = tamperOneByte(original.bytes);
  if (t === null) {
    $('status').textContent = 'This file has no digit to change, so there is nothing to tamper with.';
    return;
  }
  const run = begin('file');
  const { name } = original;
  progress(0);
  try {
    const res = await runJob('check', [t.bytes], (x) => { if (run.current()) progress(x); });
    if (!run.current()) return;
    // The changed copy is not the file of a share link, and not one to compare.
    address('');
    usable(false);
    show(res, t.bytes, sized(`${name}, a copy with one byte changed`, t.bytes.length), '', () => tamperText(t, res));
  } catch (e) {
    if (run.current()) put($('status'), `This page could not check the changed copy: ${errorText(e)}`);
  } finally {
    if (run.current()) progress(null);
  }
}

// A file input with its button, and a drop target around them.
function fileInput(target, button, input, take) {
  button.addEventListener('click', () => input.click());
  input.addEventListener('change', () => {
    if (input.files && input.files[0]) take(input.files[0]);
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
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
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

function setup() {
  // Path rules follow Unicode 15.0.0. An engine older than that leaves U+1E08F (class 230, new in
  // 15.0) before U+0316 (class 220), so it could accept a path the reference rejects.
  if ('\u{1E08F}̖'.normalize('NFC') !== '̖\u{1E08F}') {
    for (const type of ['dragover', 'drop']) window.addEventListener(type, (e) => e.preventDefault());
    for (const id of ['pick', 'sample', 'link', 'open', 'pick-base', 'pick-cand']) $(id).disabled = true;
    $('status').textContent = "This browser's Unicode data is older than 15.0, so this page cannot check files here. Update the browser, or run tallylock verify FILE.";
    return;
  }
  offline();
  startWorker();
  $('status').textContent = '';
  $('sample').addEventListener('click', trySample);
  $('tamper').addEventListener('click', tamper);
  $('stop').addEventListener('click', stopLinks);
  fileInput($('drop'), $('pick'), $('file'), check);
  for (const side of ['base', 'cand']) {
    // A file chosen by hand ends what a comparison link in the address says.
    const take = (load) => {
      if (location.hash.includes('&base=')) address('');
      return fill(side, load);
    };
    fileInput($(`slot-${side}`), $(`pick-${side}`), $(`file-${side}`), (file) => take(() => readFile(file)));
    $(`use-${side}`).addEventListener('click', () => {
      const { bytes, name } = original;
      return take(async () => ({ bytes, line: sized(name, bytes.length) }));
    });
  }
  const link = $('link');
  $('open').addEventListener('click', () => openText(link.value));
  link.addEventListener('keydown', (e) => { if (e.key === 'Enter') openText(link.value); });
  document.addEventListener('paste', paste);
  window.addEventListener('hashchange', openAddress);
  // Stop the browser from opening a file dropped anywhere on the page.
  for (const type of ['dragover', 'drop']) window.addEventListener(type, (e) => e.preventDefault());
  openAddress();
}

setup();
