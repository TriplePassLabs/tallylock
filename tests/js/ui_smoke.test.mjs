// Runs ui.js against a tiny stand-in DOM (no browser here): the sample loads, the proof rows
// render, the online button lists what it sends, a failed online run renders, and Stop
// returns the row to its offline state. Real browser runs happen elsewhere.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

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

const ids = ['drop', 'file', 'pick', 'sample', 'tamper', 'status', 'result', 'file-name', 'row-integrity', 'row-completeness', 'row-claim',
  'row-time', 'row-bitcoin', 'time-note', 'details', 'facts', 'attempts', 'output-line', 'label', 'result-title'];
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
