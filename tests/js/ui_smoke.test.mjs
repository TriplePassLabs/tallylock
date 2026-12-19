// Runs ui.js against a tiny stand-in DOM (no browser here): the sample loads, the proof rows
// render, the online button lists what it sends, a failed online run renders, Stop
// returns the row to its offline state, and an import receipt shows its rows and wording. Real browser runs happen elsewhere.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { makeImportReceipt, baseLock, tailOf, verdicts } from './helpers/make_import.mjs';
import { toBytes } from './helpers/make_receipt.mjs';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'web', 'verify');
const SAMPLE = readFileSync(join(WEB, 'sample.tallylock.json'));

class Node {
  constructor(tag) {
    Object.assign(this, { tag, children: [], text: '', className: '', hidden: false, disabled: false, handlers: {}, id: '' });
  }
  set textContent(v) { this.children = []; this.text = String(v); }
  get textContent() { return this.text + this.children.map((c) => c.textContent).join(' '); }
  append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this.children = c; this.text = ''; }
  addEventListener(type, fn) { (this.handlers[type] ??= []).push(fn); }
  click() { return Promise.all((this.handlers.click ?? []).map((fn) => fn({ preventDefault() {} }))); }
  focus() { doc.focused = this; }
  get classList() { return { add() {}, remove() {} }; }
  all() { return [this, ...this.children.flatMap((c) => c.all())]; }
  querySelector(sel) { return this.all().find((n) => n !== this && n.className.split(' ').includes(sel.slice(1))) ?? null; }
}

const ids = ['drop', 'file', 'pick', 'sample', 'tamper', 'status', 'result', 'file-name', 'row-integrity', 'row-completeness', 'import-row', 'row-import', 'row-claim',
  'row-time', 'row-bitcoin', 'time-note', 'details', 'facts', 'attempts', 'output-line', 'label', 'result-title', 'signed-label'];
const nodes = Object.fromEntries(ids.map((id) => [id, Object.assign(new Node('div'), { id })]));
nodes.attempts.tBodies = [new Node('tbody')];
const doc = {
  focused: null,
  createElement: (tag) => new Node(tag),
  getElementById: (id) => nodes[id] ?? ids.map((i) => nodes[i]).flatMap((n) => n.all()).find((n) => n.id === id) ?? null,
};
globalThis.document = doc;
globalThis.window = { addEventListener() {} };
let providerFetch = null;
const fetches = [];
globalThis.fetch = async (url, opts) => {
  fetches.push(url);
  if (url === 'sample.tallylock.json') return new Response(SAMPLE, { status: 200 });
  return providerFetch(url, opts);
};

async function until(fn) {
  for (let i = 0; i < 400 && !fn(); i++) await new Promise((r) => setTimeout(r, 10));
  assert.ok(fn(), 'condition not reached');
}

test('ui.js: sample, rows, button, online failure, Stop', async () => {
  await import('../../web/verify/ui.js');
  await nodes.sample.click();
  await until(() => nodes.status.textContent.startsWith('Checked the sample'));
  assert.deepEqual(fetches, ['sample.tallylock.json']);
  assert.match(nodes['row-time'].textContent, /^Attempts 1 to 5 signed at 2026-11-08T04:16:21Z by www\.freetsa\.org\./);
  assert.match(nodes['row-bitcoin'].textContent, /names Bitcoin block 975020, 975023, 975026/);
  assert.match(nodes['row-bitcoin'].textContent, /This asks blockstream\.info and mempool\.space for Bitcoin block headers at these heights: 975020, 975023, 975026\. It sends no part of your file\. These servers see your IP address and the heights\. This makes at most 115 requests\./);
  assert.equal(nodes['time-note'].textContent, 'A timestamp proof on head 5 was checked, so attempts 1 to 5 existed by the time it shows.');
  assert.equal(nodes['output-line'].textContent, 'Output bytes: 0 of 20 output files are in this file and match their hashes.');

  // An online run whose first reply is a 404: the row fails, one request was sent.
  providerFetch = async () => new Response('', { status: 404 });
  await doc.getElementById('online').click();
  await until(() => nodes.status.textContent.startsWith('Online check done'));
  assert.match(nodes['row-bitcoin'].textContent, /The online check failed: https:\/\/blockstream\.info\/api returned HTTP 404/);
  assert.match(nodes['row-bitcoin'].textContent, /Difficulty table: built 2026-11-07T21:57:45Z/);
  assert.deepEqual(fetches.slice(1), ['https://blockstream.info/api/blocks/tip/height']);
  assert.equal(doc.focused, doc.getElementById('online'));

  // Stop: a request that never answers is aborted and the offline row comes back.
  let aborted = false;
  providerFetch = (url, opts) => new Promise((_, reject) => opts.signal.addEventListener('abort', () => {
    aborted = true;
    reject(new DOMException('aborted', 'AbortError'));
  }));
  const run = doc.getElementById('online').click();
  assert.equal(doc.getElementById('online').textContent, 'Stop');
  await until(() => /Checking: 1 requests so far\./.test(nodes['row-bitcoin'].textContent));
  await doc.getElementById('online').click();
  await run;
  assert.equal(aborted, true);
  assert.match(nodes['row-bitcoin'].textContent, /This page has not checked those blocks yet\./);
  assert.equal(doc.getElementById('online').textContent, 'Check Bitcoin online');
});

test('ui.js: an import receipt shows the import row, the trust statement and one line per claim segment', async () => {
  const v = verdicts({ pass: 3, fail: 1 });
  const outer = await makeImportReceipt({ lock: baseLock(4), attempts: [{ verdict: v }, { verdict: v }] });
  outer.claim = `pass rate 0.750 mean ± 0.000 (95% CI), worst 0.750; 6 of 8 case runs passed, 0 errors, 0 missing; 2 runs, 2 completed, 0 failed; ${await tailOf(outer)}`;
  const pick = (bytes) => {
    nodes.file.files = [new File([bytes], 'import.tallylock.json')];
    return Promise.all(nodes.file.handlers.change.map((fn) => fn()));
  };
  await pick(toBytes(outer));
  await until(() => nodes.status.textContent.startsWith('Checked the file'));
  assert.equal(nodes['import-row'].hidden, false);
  const imp = nodes['row-import'].textContent;
  assert.match(imp, /^consistent These numbers come from exports in the format of Phoenix\. TallyLock checked that each export was committed with its attempt and that the claim math is right\. /);
  assert.ok(imp.includes("It did not check that the tool's scores, costs or human-intervention records are true."));
  assert.ok(imp.includes('Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.'));
  assert.ok(imp.includes('This file holds all 2 attempts this plan allows.'));
  assert.ok(imp.includes('Attempt 2 has the same case results as an earlier attempt (2 as 1). This can mean a fully repeatable system or the same results imported twice; this check cannot tell which.'));
  assert.ok(imp.includes("Not re-derived in this page: it does not re-run the importer on the exports in this file to recompute each attempt's case results. To check that, run tallylock verify FILE --reimport; that needs the export bytes in the file."));
  assert.match(nodes['row-claim'].textContent, /^receipt fields match Pass rate: receipt fields match\. Values recorded in the Phoenix export format \(via phoenix-experiment-v1\)\. pass rate 0\.750/);
  const facts = nodes.facts.textContent;
  for (const want of ['Locked set regression set', 'Locked cases 4', 'Import format phoenix-experiment-v1', 'Tool reference dataset v3 (declared)', 'Dataset digest none']) {
    assert.ok(facts.includes(want), want);
  }
  assert.ok(!facts.includes('case_ids'), 'the lock is shown as facts, not as raw plan JSON');
  // A broken case-results artifact: the import row says where, the claim row is not checked.
  const bad = await makeImportReceipt({ lock: baseLock(4), attempts: [{ verdict: v, editCr: (cr) => { cr.extra_rows = -1; } }] });
  bad.claim = outer.claim;
  await pick(toBytes(bad));
  await until(() => nodes['row-import'].textContent.startsWith('inconsistent'));
  assert.match(nodes['row-import'].textContent, /^inconsistent: case_results_malformed at seq 1, extra_rows /);
  assert.match(nodes['row-claim'].textContent, /^not checked, because the import row is inconsistent Pass rate: not checked, because the import row is inconsistent\./);
  // Build note 16: an inconsistent row never says the exports and the claim math were checked.
  const failed = 'The import row failed its check, so TallyLock did not check the claims built on these exports.';
  assert.ok(nodes['row-import'].textContent.includes(failed));
  assert.ok(!nodes['row-import'].textContent.includes('TallyLock checked that'));
  await pick(readFileSync(join(WEB, '..', '..', 'tests', 'vectors', 'claims', 'import-i8-same-export-in-attempts-2-and-4', 'receipt.tallylock.json')));
  await until(() => nodes['row-import'].textContent.startsWith('inconsistent: case_results_duplicate_source'));
  assert.ok(nodes['row-import'].textContent.includes(failed));
  assert.ok(!nodes['row-import'].textContent.includes('TallyLock checked that'));
  // A 1A file hides the import row again.
  await nodes.sample.click();
  await until(() => nodes.status.textContent.startsWith('Checked the sample'));
  assert.equal(nodes['import-row'].hidden, true);
});

test('ui.js: a signed label shows only the fixed block (step 5, P-1 and P-2), and a receipt after it hides the block', async () => {
  const pick = (bytes, name) => {
    nodes.file.files = [new File([bytes], name)];
    return Promise.all(nodes.file.handlers.change.map((fn) => fn()));
  };
  const asked = fetches.length;
  nodes['signed-label'].hidden = true;
  await pick(readFileSync(join(WEB, '..', '..', 'tests', 'vectors', 'label', 'prod-github-builder', 'label.sigstore.json')),
    'receipt.tallylock.label.sigstore.json');
  await until(() => nodes['signed-label'].hidden === false);
  assert.equal(nodes.result.hidden, true);
  assert.equal(nodes.status.textContent, '');
  assert.equal(nodes.tamper.disabled, true);
  assert.equal(fetches.length, asked);
  await nodes.sample.click();
  await until(() => nodes.status.textContent.startsWith('Checked the sample'));
  assert.equal(nodes['signed-label'].hidden, true);
  assert.equal(nodes.result.hidden, false);
});
