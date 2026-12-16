// Page wiring for the receipt checker. File-derived text reaches the page only
// through textContent, escaped for display; nothing from the file is ever set
// as an attribute, link, style or HTML.

import { verifyReceiptBytes, LIMITS } from './verify.js';
import { escapeForDisplay } from './text.js';

const $ = (id) => document.getElementById(id);
const SHOW_MAX = 600;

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
};

function renderRows(res) {
  const integ = $('row-integrity');
  integ.replaceChildren(el('span', res.integrity_text,
    res.integrity === 'intact' ? 'state-ok' : res.integrity === 'unsupported' ? 'state-warn' : 'state-bad'));
  if (res.detail) integ.append(el('p', shown(res.detail), 'note'));

  $('row-completeness').textContent = res.completeness ?? 'Not known, because the integrity check did not pass.';

  const claim = $('row-claim');
  claim.replaceChildren();
  if (res.claim === null) {
    claim.append(el('p', 'Not checked, because the integrity check did not pass.'));
  } else {
    let words = CLAIM_WORDS[res.claim];
    if (res.claim === 'mismatch') words += ` (${res.claim_fields.join(', ')})`;
    claim.append(el('p', words, res.claim === 'match' ? 'state-ok' : res.claim === 'mismatch' ? 'state-bad' : null));
    if (res.claim_text !== null) claim.append(el('p', shown(res.claim_text), 'value'));
  }
  claim.append(el('p', res.claim_plans_line, 'note'));

  $('row-time').textContent = res.proofs.time;
  $('row-bitcoin').textContent = res.proofs.bitcoin;
  if (res.heads.length) {
    const seqs = res.heads.map((h) => h.seq).join(', ');
    $('row-time').append(el('p', `The file includes proof data for head ${seqs}. It is not checked here.`, 'note'));
  }
  $('time-note').textContent = res.time_note;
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

  const body = $('attempts').tBodies[0];
  body.replaceChildren();
  for (const a of res.attempts) {
    const tr = document.createElement('tr');
    const outcome = a.recovered ? `${a.outcome} (recovered after a crash)` : a.outcome;
    const checked = a.artifacts.filter((x) => x.status === 'checked').length;
    const other = a.artifacts.length - checked;
    const parts = [];
    if (checked) parts.push('score artifact checked');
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

async function check(file) {
  const status = $('status');
  status.textContent = 'Checking…';
  try {
    // Reading one byte past the limit is enough for the size check.
    const part = file.size > LIMITS.file ? file.slice(0, LIMITS.file + 1) : file;
    const bytes = new Uint8Array(await part.arrayBuffer());
    const res = await verifyReceiptBytes(bytes);
    $('file-name').textContent = `File: ${shown(file.name)} (${file.size} bytes)`;
    renderRows(res);
    renderDetails(res);
    $('result').hidden = false;
    status.textContent = `Checked. Integrity: ${res.integrity}.`;
    $('result-title').focus();
  } catch (e) {
    status.textContent = `This page could not check the file: ${shown(e && e.message ? e.message : String(e))}`;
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
    $('status').textContent = "This browser's Unicode data is older than 15.0, so this page cannot check files here. Update the browser, or run tallylock verify FILE.";
    return;
  }
  $('pick').addEventListener('click', () => input.click());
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
