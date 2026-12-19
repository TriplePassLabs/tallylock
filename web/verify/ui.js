// Page wiring for the receipt checker. File-derived text reaches the page only
// through textContent, escaped for display; nothing from the file is ever set
// as an attribute, link, style or HTML.

import { verifyReceiptBytes, LIMITS } from './verify.js';
import { timeLines, bitcoinLines, onlinePlan } from './proofs.js';
import { escapeForDisplay } from './text.js';
import { tamperOneByte, tamperText } from './tamper.js';
import { PROFILES } from './imports.js';
import { isSignedLabel } from './label.js';

const $ = (id) => document.getElementById(id);
const SHOW_MAX = 600;
// The only request this page makes: a real board receipt next to the page, and only when
// "Try a sample" is pressed.
const SAMPLE_URL = 'sample.tallylock.json';
// The last file checked, sample or chosen; "Tamper with it" always starts from it.
let original = null;
// The file shown now with its offline result, and the online run in progress (an AbortController).
let shownNow = null;
let running = null;

// File text for display: escaped, and cut short when very long.
function shown(s) {
  const chars = [...String(s)];
  const head = escapeForDisplay(chars.slice(0, SHOW_MAX).join(''));
  return chars.length > SHOW_MAX ? `${head} … (${chars.length - SHOW_MAX} more characters)` : head;
}

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function fact(list, name, value, mono = true) {
  const row = document.createElement('div');
  row.append(el('dt', name), el('dd', value, mono ? 'value' : null));
  list.append(row);
}

const json = (v) => JSON.stringify(v);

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
    dd.append(el('p', `${one ? 'Attempt' : 'Attempts'} ${same.map((x) => x.seq).join(', ')} ${one ? 'has' : 'have'} the same case results as ${one ? 'an earlier attempt' : 'earlier attempts'} (${same.map((x) => `${x.seq} as ${x.same_as}`).join(', ')}). `
      + 'This can mean a fully repeatable system or the same results imported twice; this check cannot tell which.', 'note'));
  }
  // Build note 23: say what the page did not recompute, and how to run that check.
  dd.append(el('p', 'Not re-derived in this page: it does not re-run the importer on the exports in this file to recompute '
    + "each attempt's case results. To check that, run tallylock verify FILE --reimport; that needs the export bytes in the file.", 'note'));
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
  const b = res.proofs ? res.proofs.bitcoin.state : null;
  lines($('row-bitcoin'), bitcoinLines(res.proofs, M), b === 'anchored' ? 'state-ok' : b === 'failed' ? 'state-bad'
    : b === 'unsupported' ? 'state-warn' : null);
  onlineBox(res);
  $('time-note').textContent = res.time_note;
}

// One paragraph per line; later lines are notes.
function lines(dd, list, cls) {
  dd.replaceChildren(...list.map((text, i) => el('p', shown(text), i === 0 ? cls : 'note')));
}

// 4.1: the button, what it sends, and its progress.
function onlineBox(res) {
  const plan = onlinePlan(res.proofs);
  if (plan === null) return;
  const box = el('div', null, 'online');
  box.append(
    el('p', `This asks blockstream.info and mempool.space for Bitcoin block headers at these heights: ${plan.heights.join(', ')}. `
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
    fetch: (url, opts) => fetch(url, opts),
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
    if (!ctrl.signal.aborted) $('status').textContent = `The online check could not run: ${shown(e && e.message ? e.message : String(e))}`;
  }
  running = null;
  if (shownNow !== now) return;
  renderRows(ctrl.signal.aborted || res === null ? now.res : res);
  if (!ctrl.signal.aborted && res !== null) $('status').textContent = `Online check done. Bitcoin: ${res.proofs ? res.proofs.bitcoin.state : 'not checked'}.`;
  if ($('online')) $('online').focus();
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
  fact(facts, 'Model', shown(`${p.model.id} (${p.model.evidence})${p.model.sha256 ? `, sha256 ${p.model.sha256}` : ''}`));
  fact(facts, 'Dataset', shown(`${p.dataset.name}${p.dataset.sha256 ? `, sha256 ${p.dataset.sha256}` : ', no digest'}`));
  for (const [k, v] of Object.entries(p.plan_fields)) fact(facts, shown(k), shown(json(v)));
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
  for (const a of res.attempts) {
    const tr = document.createElement('tr');
    const outcome = a.recovered ? `${a.outcome} (recovered after a crash)` : a.outcome;
    const checked = a.artifacts.filter((x) => x.status === 'checked').length - (a.score === null ? 0 : 1);
    const other = a.artifacts.length - checked - (a.score === null ? 0 : 1);
    const parts = [];
    if (a.score !== null) parts.push('score artifact checked');
    if (checked) parts.push(`${checked} output files checked`);
    if (other) parts.push(`${other} committed, bytes not included`);
    tr.append(el('td', String(a.seq)), el('td', outcome), el('td', a.score ?? 'none'), el('td', parts.join('; ') || 'none'));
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

async function show(bytes, fileLine, done) {
  if (running) running.abort();
  const res = await verifyReceiptBytes(bytes);
  shownNow = { bytes, res };
  $('file-name').textContent = fileLine;
  renderRows(res);
  renderDetails(res);
  $('result').hidden = false;
  $('status').textContent = done(res);
  $('result-title').focus();
}

async function checkOriginal(load, what) {
  const status = $('status');
  original = null;
  $('tamper').disabled = true;
  status.textContent = 'Checking…';
  try {
    const { bytes, name, size } = await load();
    // P-1: a signed label gets one fixed block and nothing from the file.
    $('signed-label').hidden = !isSignedLabel(bytes);
    if (!$('signed-label').hidden) {
      if (running) running.abort();
      shownNow = null;
      $('result').hidden = true;
      status.textContent = '';
      return;
    }
    await show(bytes, `File: ${name} (${size} bytes)`, (res) => `Checked ${what}. Integrity: ${res.integrity}.`);
    original = { bytes, name };
    $('tamper').disabled = false;
  } catch (e) {
    status.textContent = `This page could not check ${what}: ${shown(e && e.message ? e.message : String(e))}`;
  }
}

function check(file) {
  return checkOriginal(async () => {
    // Reading one byte past the limit is enough for the size check.
    const part = file.size > LIMITS.file ? file.slice(0, LIMITS.file + 1) : file;
    return { bytes: new Uint8Array(await part.arrayBuffer()), name: shown(file.name), size: file.size };
  }, 'the file');
}

function trySample() {
  return checkOriginal(async () => {
    const reply = await fetch(SAMPLE_URL, { cache: 'no-store', credentials: 'omit', redirect: 'error' });
    if (!reply.ok) throw new Error(`the server answered ${reply.status}`);
    const bytes = new Uint8Array(await reply.arrayBuffer());
    return { bytes, name: `${SAMPLE_URL}, the sample from this site`, size: bytes.length };
  }, 'the sample');
}

async function tamper() {
  if (original === null) return;
  const t = tamperOneByte(original.bytes);
  if (t === null) {
    $('status').textContent = 'This file has no digit to change, so there is nothing to tamper with.';
    return;
  }
  try {
    await show(t.bytes, `File: ${original.name}, a copy with one byte changed (${t.bytes.length} bytes)`,
      (res) => tamperText(t, res));
  } catch (e) {
    $('status').textContent = `This page could not check the changed copy: ${shown(e && e.message ? e.message : String(e))}`;
  }
}

function setup() {
  const drop = $('drop');
  const input = $('file');
  // Path rules follow Unicode 15.0.0. An engine older than that leaves U+1E08F (class 230, new in
  // 15.0) before U+0316 (class 220), so it could accept a path the reference rejects.
  if ('\u{1E08F}̖'.normalize('NFC') !== '̖\u{1E08F}') {
    for (const type of ['dragover', 'drop']) window.addEventListener(type, (e) => e.preventDefault());
    $('pick').disabled = true;
    $('sample').disabled = true;
    $('status').textContent = "This browser's Unicode data is older than 15.0, so this page cannot check files here. Update the browser, or run tallylock verify FILE.";
    return;
  }
  $('pick').addEventListener('click', () => input.click());
  $('sample').addEventListener('click', trySample);
  $('tamper').addEventListener('click', tamper);
  input.addEventListener('change', () => {
    if (input.files && input.files[0]) check(input.files[0]);
    input.value = '';
  });
  // Stop the browser from opening a file dropped anywhere on the page.
  for (const type of ['dragover', 'drop']) window.addEventListener(type, (e) => e.preventDefault());
  drop.addEventListener('dragover', (e) => {
    e.preventDefault();
    drop.classList.add('over');
  });
  drop.addEventListener('dragleave', () => drop.classList.remove('over'));
  drop.addEventListener('drop', (e) => {
    e.preventDefault();
    drop.classList.remove('over');
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) check(f);
  });
}

setup();
