// Runs ui.js against a tiny stand-in DOM (no browser here): the sample loads, the proof rows
// render, the online button lists what it sends, a failed online run renders, Stop
// returns the row to its offline state, and an import receipt shows its rows and wording. Real browser runs happen elsewhere.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { makeImportReceipt, baseLock, tailOf, verdicts } from './helpers/make_import.mjs';
import { makeReceipt, toBytes } from './helpers/make_receipt.mjs';
import { proof, bitcoin, pending } from './helpers/ots_build.mjs';
import { zipOf } from './helpers/make_zip.mjs';
import { caseResults } from '../../web/verify/reimport.js';
import { canonicalize } from '../../web/verify/canonical.js';
import { SAID, VERDICTS, NO_RECEIPT } from './helpers/verdicts.mjs';
import { verifyReceiptBytes } from '../../web/verify/verify.js';
import { badTokenLines } from '../../web/verify/proofs.js';
import { freshBitcoin, NOTHING } from '../../web/verify/words.js';
import * as version from '../../web/verify/version.js';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'web', 'verify');
const SAMPLE = readFileSync(join(WEB, 'sample.tallylock.json'));

class Node {
  constructor(tag) {
    Object.assign(this, { tag, children: [], text: '', className: '', hidden: false, disabled: false, handlers: {}, id: '' });
  }
  set textContent(v) { this.children = []; this.text = String(v); }
  // Blocks are set apart by a space here; text and <bdi> run on.
  get textContent() {
    const inline = (c) => ['#text', 'bdi', 'a'].includes(c.tag);
    return this.children.reduce((s, c, i, all) => s + (i > 0 && !inline(c) && !inline(all[i - 1]) ? ' ' : '') + c.textContent, this.text);
  }
  append(...c) { this.children.push(...c.map((x) => (typeof x === 'string' ? Object.assign(new Node('#text'), { text: x }) : x))); }
  prepend(...c) { this.children.unshift(...c); }
  replaceChildren(...c) { this.children = []; this.text = ''; this.append(...c); }
  addEventListener(type, fn) { (this.handlers[type] ??= []).push(fn); }
  click() { return Promise.all((this.handlers.click ?? []).map((fn) => fn({ preventDefault() {} }))); }
  focus() { doc.focused = this; }
  get classList() { return { add() {}, remove() {} }; }
  all() { return [this, ...this.children.flatMap((c) => c.all())]; }
  removeAttribute() {}
  remove() {}
  // Where the page puts its parts, and where a reader is taken.
  after(...c) { this.next = c.map((n) => n.id); }
  getBoundingClientRect() { return { top: this.top ?? 0 }; }
  scrollIntoView() { doc.scrolled = this.id; }
  querySelector(sel) { return this.all().find((n) => n !== this && n.className.split(' ').includes(sel.slice(1))) ?? null; }
}

const HTML = readFileSync(join(WEB, 'index.html'), 'utf8');
const ids = [...HTML.matchAll(/ id="([^"]+)"/g)].map((m) => m[1]);
const nodes = Object.fromEntries(ids.map((id) => [id, Object.assign(new Node('div'), { id })]));
nodes.stop.hidden = true;
// Off at first, as index.html has them.
for (const [, id] of HTML.matchAll(/<(?:button|input)\b[^>]*\bid="([^"]+)"[^>]*\bdisabled\b/g)) nodes[id].disabled = true;
const off = () => ids.filter((id) => nodes[id].disabled);
nodes.attempts.tBodies = [new Node('tbody')];
const doc = {
  documentElement: { dataset: { page: Object.values(version)[0] } },
  focused: null,
  addEventListener(type, fn) { (this.handlers ??= {})[type] = fn; },
  createElement: (tag) => new Node(tag),
  parts: { header: new Node('header'), main: new Node('main') },
  querySelector(name) { return this.parts[name]; },
  getElementById: (id) => nodes[id] ?? ids.map((i) => nodes[i]).flatMap((n) => n.all()).find((n) => n.id === id) ?? null,
};
globalThis.document = doc;
const winHandlers = {};
globalThis.window = { innerHeight: 800, addEventListener(type, fn) { winHandlers[type] = fn; } };
globalThis.location = { hash: '', pathname: '/tallylock/verify/' };
let replaced = 0;
globalThis.history = { replaceState(_, __, to) { replaced += 1; location.hash = to.startsWith('#') ? to : ''; } };
let providerFetch = null;
// The files of this site.
const own = { 'sample.tallylock.json': SAMPLE };
const fetches = [];
globalThis.fetch = async (url, opts) => {
  fetches.push(url);
  if (Object.hasOwn(own, url)) return new Response(own[url], { status: 200 });
  return providerFetch(url, opts);
};

async function until(fn) {
  // No result depends on this limit: it only ends what would never end.
  for (let i = 0; i < 12000 && !fn(); i++) await new Promise((r) => setTimeout(r, 10));
  assert.ok(fn(), 'condition not reached');
}

// Every check takes the earlier result away first, and says nothing when it is done if a link opened the page.
const checked = () => until(() => !nodes.result.hidden);
const SAMPLE_SAYS = 'These 5 runs have not changed since 8 November 2026.';
const CHANGED = 'You changed a copy, and this page noticed.';

test('ui.js: sample, rows, button, online failure, Stop', async () => {
  assert.equal(off().length, 9);
  await import('../../web/verify/ui.js');
  assert.deepEqual(off(), ['tamper', 'use-base', 'use-cand'], 'what needs a file on show stays off');
  await nodes.sample.click();
  await until(() => nodes.status.textContent.startsWith('Checked the sample'));
  assert.deepEqual(fetches, ['sample.tallylock.json']);
  assert.match(nodes['row-time'].textContent, /^Attempts 1 to 5 signed at 2026-11-08T04:16:21Z by www\.freetsa\.org\./);
  assert.match(nodes['row-bitcoin'].textContent, /names Bitcoin block 975020, 975023, 975026/);
  assert.match(nodes.bitcoin.textContent, /^This file also holds Bitcoin proofs, and this page has not checked them\. The button checks the date another way, through Bitcoin\. It asks two public block services\. They are blockstream\.info and mempool\.space, and this page asks them for the block headers at these heights: 975020, 975023, 975026\. It sends no part of your file\. These servers see your IP address and the heights\. This makes at most 115 requests\./);
  assert.equal(nodes['time-note'].textContent, 'A timestamp proof on head 5 was checked, so attempts 1 to 5 existed by the time it shows.');
  assert.equal(nodes['output-line'].textContent, 'This file leaves out what the eval wrote: 20 files are named only by their hashes.');

  // An online run whose first reply is a 404: the row fails, one request was sent.
  providerFetch = async () => new Response('', { status: 404 });
  await doc.getElementById('online').click();
  await until(() => nodes.status.textContent.startsWith('The online check failed'));
  assert.equal(nodes.status.textContent, 'The online check failed: https://blockstream.info/api returned HTTP 404');
  assert.equal(nodes['result-title'].textContent, SAMPLE_SAYS, 'a server that fails says nothing about the file');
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
  await until(() => /Checking: 1 requests so far\./.test(nodes.bitcoin.textContent));
  await doc.getElementById('online').click();
  await run;
  assert.equal(aborted, true);
  assert.match(nodes['row-bitcoin'].textContent, /This page has not checked those blocks yet\./);
  assert.equal(doc.getElementById('online').textContent, 'Check Bitcoin online');
});

test('the page moves to an answer only when that does not stand in the upper quarter already', async () => {
  for (const [top, to] of [[201, 'result'], [-1, 'result'], [200, null], [0, null]]) {
    Object.assign(nodes['result-title'], { top });
    doc.scrolled = null;
    await nodes.sample.click();
    await checked();
    assert.equal(doc.scrolled, to, `${top}`);
  }
  await nodes['to-compare'].click();
  assert.deepEqual([doc.scrolled, doc.focused], ['compare', nodes['compare-title']]);
});

test('what a plan says is shown whole, and a row that is missing is not named', async () => {
  const facts = async (edit) => {
    nodes.result.hidden = true;
    await pickFile('file', toBytes(await makeReceipt({ editPlan: (p) => { p.model.id = p.dataset.name = 'unspecified'; edit(p.metadata.tallylock_plan); } })), 'plain.json');
    await checked();
    return Object.fromEntries(nodes.facts.children.map((row) => row.children.map((n) => n.textContent)));
  };
  const notes = `${'n'.repeat(3000)}.`;
  const clean = await facts((p) => Object.assign(p, { setup: { format: 'tallylock.setup.v1', notes }, diff_sha256: NOTHING }));
  assert.deepEqual([clean.Notes, clean['Changes that were not committed']], [notes, 'none, everything was committed']);
  assert.deepEqual([nodes.named.children, nodes['named-note'].textContent], [[], '']);
  assert.equal((await facts((p) => Object.assign(p, { diff_sha256: 'd'.repeat(64) })))['Changes that were not committed'], `SHA-256 ${'d'.repeat(64)}`);
});

test('the answer about the sample: the lines, the number, what it is and what the file does not show, and the rest in a fold', async () => {
  nodes.every.open = true;
  await nodes.sample.click();
  await checked();
  assert.deepEqual([nodes['result-title'].textContent, nodes['result-title'].className], [SAMPLE_SAYS, ''], 'no colour for good news');
  assert.deepEqual(nodes.lines.children.map((n) => [n.textContent, n.className]), [
    ["Signed at 2026-11-08 04:16 UTC by www.freetsa.org. The date is that service's word.", ''],
    ['This record has room for 100 runs, and 5 are in this file. Later runs may have been left out.', 'state-warn'],
    ['This file does not show who ran this, what really ran, or how many other tries there were.', '']]);
  assert.deepEqual(nodes.number.children.map((n) => n.textContent), ['Score', '0.246', '± 0.013, the average of 5 runs (about 98 of 400 in each), as the eval reported it. That is 24.6%.', 'Each run: 94/400, 101/400, 104/400, 95/400, 98/400']);
  assert.equal(nodes.said.textContent, 'The maker says: “Grace (Granite 4.0 H 350M, Q8_0) on Colony Zero sealed set 4, board subset”, submitted by “TriplePass Labs (Colony Zero founders)”. Both quotes are free text: anyone can change them, and no check would show it. The numbers above do not come from them.');
  assert.deepEqual(nodes.named.children.map((row) => row.children.map((n) => n.textContent)), [['Model', 'ibm-granite__granite-4.0-h-350m-q8_0'],
    ['Test set', 'Colony Zero sealed set 4 (EXP-CZ-003a, revealed), board subset: 100 lowest task_ids per family']]);
  assert.equal(nodes['named-note'].textContent, "Model and test set: the maker's words too, but fixed together with the runs.");
  // Who and what stand above already, so the list does not say them again.
  assert.deepEqual([nodes['limits-title'].textContent, nodes.who.hidden], ['What else this file does not show', true]);
  assert.equal(nodes.place.textContent, 'This record is number 3 in the folder that it comes from, and a new folder starts at 1.');
  assert.equal(nodes.every.open, false, 'every detail is there, and closed');
  assert.equal(doc.focused, nodes['result-title']);
});

test('the online check adds the Bitcoin block to the words about the date', async () => {
  const dir = join(WEB, '..', '..', 'tests', 'vectors', 'receipt-file', 'proofs-sample-real');
  const replies = JSON.parse(readFileSync(join(dir, 'replies.json'), 'utf8'));
  await nodes.sample.click();
  await checked();
  providerFetch = async (url) => new Response(replies[url][0].body, { status: replies[url][0].status });
  await doc.getElementById('online').click();
  await until(() => nodes.status.textContent.startsWith('Online check done.'));
  const { first, time, block } = VERDICTS.receipts_online['receipt-file/proofs-sample-real'];
  assert.deepEqual([nodes['result-title'].textContent, nodes.lines.children[0].textContent], [first, `${time} ${block}`]);
  assert.equal(block, 'A Bitcoin block of 8 November 2026 holds a hash of these runs too.');
  assert.deepEqual([doc.getElementById('online'), nodes.bitcoin.textContent, doc.focused], [null, '', nodes['result-title']], 'nothing is left to ask for');
});

test('ui.js: a timestamp that does not check out is the first thing in its row', async () => {
  const outer = JSON.parse(SAMPLE);
  outer.heads[4].tsr[0] = `N${outer.heads[4].tsr[0].slice(1)}`;
  nodes.file.files = [new File([JSON.stringify(outer)], 'damaged.tallylock.json')];
  await Promise.all(nodes.file.handlers.change.map((fn) => fn()));
  await until(() => nodes.status.textContent.startsWith('Checked the file'));
  assert.deepEqual([nodes['result-title'].textContent, nodes['result-title'].className], [SAID.timestamp, 'state-bad']);
  assert.equal(nodes.status.textContent, 'Checked the file.');
  assert.match(nodes['row-time'].textContent, /^A timestamp in this file does not check out: timestamp 1 of attempt 5 is not a readable timestamp reply \(malformed\)\. The time below comes from another timestamp, and that one checks out\. Attempts 1 to 5 signed at 2026-11-08T04:16:21Z by DigiCert/);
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

test('P-5: the import row says what the page derived again, what differs and what it could not', async () => {
  const lock = baseLock(2, (l) => {
    Object.assign(l, { profile: 'cases-jsonl-v1', options: {}, cost: null, interventions: null });
    l.pass_rule = { conditions: [{ name: 'pass', source: 'any', test: '==', value: '1' }] };
  });
  const text = (run) => [{ run }, ...lock.set.case_ids.map((id, i) => ({ case: id, pass: i === 0 }))].map((x) => JSON.stringify(x)).join('\n');
  const show = async (edit, drop = []) => {
    const attempts = [];
    for (const run of ['one', 'two']) {
      const { results } = await caseResults(lock, new TextEncoder().encode(text(run)), '0.3.0');
      edit(results, run);
      attempts.push({ verdict: results.verdict, exportText: text(run), scoreText: canonicalize(results), aggregate: results.aggregate });
    }
    const outer = await makeImportReceipt({ lock, attempts });
    outer.attempts.forEach((a, i) => { if (!drop.includes(i)) a.outputs = { 'import/1-export.json': Buffer.from(attempts[i].exportText).toString('base64') }; });
    nodes.status.textContent = '';
    nodes.file.files = [new File([toBytes(outer)], 'cases.tallylock.json')];
    await Promise.all(nodes.file.handlers.change.map((fn) => fn()));
    await until(() => nodes.status.textContent.startsWith('Checked the file'));
    return [nodes['result-title'].textContent, nodes['row-import'].textContent];
  };
  const asIs = () => {};
  const [good, row] = await show(asIs);
  assert.equal(good, 'All 2 runs of this record are here, but with no checked time.');
  assert.ok(row.includes('Re-derived: this page read the export of 2 attempts itself and got the same case results.'), row);
  assert.ok(!row.includes('Not re-derived'));
  assert.ok((await show(asIs, [0]))[1].includes('Re-derived: this page read the export of 1 attempt itself and got the same case results. The other exports are not in this file, only their hashes.'));
  assert.ok((await show(asIs, [0, 1]))[1].includes('Not re-derived: this file does not hold the bytes of its exports, only their hashes.'));
  const [bad, why] = await show((cr, run) => { if (run === 'two') { cr.verdict[1] = 'pass'; cr.aggregate.numerator = 2; } });
  assert.equal(bad, SAID.export);
  assert.ok(why.includes('The export of attempt 2 does not give the case results in this file.') && !why.includes('Re-derived'), why);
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

// S-3 and I-4 on the page. A small GitHub: address to bytes, or to a function that answers.
const COMMIT = 'c'.repeat(40);
const github = {};
const asked = [];
const answer = async (url, opts) => {
  asked.push([url, opts]);
  const hit = github[url];
  if (typeof hit === 'function') return hit(opts);
  return hit ? new Response(hit) : new Response('<b>no</b>', { status: 404 });
};
const at = (path) => `octo/evals/${COMMIT}/${path}`;
const put = (path, body) => { github[`https://raw.githubusercontent.com/${at(path)}`] = body; };
const go = (hash) => { location.hash = hash; winHandlers.hashchange(); };
const pickFile = (id, bytes, name) => {
  nodes[id].files = [new File([bytes], name)];
  return Promise.all(nodes[id].handlers.change.map((fn) => fn()));
};

test('S-3: a share link loads one file, checks it and says where it came from', async () => {
  providerFetch = answer;
  put('sample.json', SAMPLE);
  go(`#gh=${at('sample.json')}`);
  await checked();
  assert.equal(nodes.status.textContent, '', 'the answer itself says that the check is done');
  assert.deepEqual(doc.parts.header.next, ['work', 'signed-label', 'result'], 'the answer first, and the form below it');
  assert.equal(nodes['result-title'].textContent, SAMPLE_SAYS);
  assert.deepEqual([nodes.who.hidden, nodes.who.textContent], [false, 'That the owner of its address on GitHub made it.']);
  assert.equal(doc.focused, nodes['result-title'], 'a screen reader starts at the verdict');
  assert.equal(nodes['file-name'].textContent, `File: sample.json at commit ${COMMIT} (${SAMPLE.length} bytes)`);
  assert.equal(nodes['source-note'].hidden, false);
  assert.equal(nodes['source-note'].textContent, 'Loaded from GitHub, addressed through octo/evals. This does not show that octo published it.');
  assert.deepEqual([nodes.from.hidden, nodes.from.textContent], [false, 'Opened from the address octo/evals on GitHub.']);
  assert.deepEqual(nodes.from.children.filter((n) => n.tag === 'a').map((n) => n.href), [`https://github.com/octo/evals/blob/${COMMIT}/sample.json`]);
  assert.equal(asked.length, 1);
  assert.equal(asked[0][0], `https://raw.githubusercontent.com/${at('sample.json')}`);
  assert.equal(location.hash, `#gh=${at('sample.json')}`);
});

test('P2: a .zip from GitHub is opened in the form and on both sides of the comparison, and says what it held', async () => {
  const gate = { name: 'tallylock-release-gate.json', data: new TextEncoder().encode('{}'), deflate: true, behind: true };
  const zip = (name, data) => zipOf([gate, { name, data, deflate: true, behind: true }]);
  await pickFile('file', zip('tallylock-release-de3de50a.tallylock.json', SAMPLE), 'tallylock-release.zip');
  await checked();
  assert.equal(nodes['result-title'].textContent, SAMPLE_SAYS);
  assert.equal(nodes['file-name'].textContent, `File: tallylock-release-de3de50a.tallylock.json (${SAMPLE.length} bytes)`);
  for (const id of ['source-note', 'from']) assert.deepEqual([nodes[id].hidden, nodes[id].textContent], [false, 'Unpacked from tallylock-release.zip, which holds 1 other file that was not opened.'], id);
  for (const [name, tag] of [['base', 'PPPPP'], ['cand', 'FFFFP']]) await pickFile(`file-${name}`, zipOf([{ name: `${name}.tallylock.json`, data: await side(tag, name) }]), `${name}.zip`);
  await until(() => !nodes.comparison.hidden);
  assert.equal(nodes['comparison-title'].textContent, 'Worse');
  assert.match(nodes['state-base'].textContent, /File: base\.tallylock\.json \(\d+ bytes\) Unpacked from base\.zip\.$/);
  // A name inside a zip is a stranger's text too, and a zip without one receipt is told apart from a damaged one.
  await pickFile('file', zip('a\u202eb<img>.tallylock.json', SAMPLE), 'x\u202e.zip');
  await checked();
  assert.equal(nodes['file-name'].textContent, `File: a\\u{202E}b<img>.tallylock.json (${SAMPLE.length} bytes)`);
  assert.match(nodes['source-note'].textContent, /^Unpacked from x\\u\{202E\}\.zip, which holds \d+ other files? that w/);
  for (const [bytes, words] of [[zipOf([gate]), 'This .zip holds no receipt. The name of a receipt file ends with .tallylock.json.'],
    [zip('a.tallylock.json', SAMPLE).slice(0, -30), 'This .zip is damaged or not complete. Download it again.']]) {
    await pickFile('file', bytes, 'other.zip');
    await until(() => nodes.status.textContent !== 'Checking…');
    assert.deepEqual([nodes.status.textContent, nodes.result.hidden], [`This page could not check the file: ${words}`, true]);
  }
  // Of a file over the limit the page reads no more than that.
  nodes.file.files = [{ name: 'big.zip', size: 16 * 1048576 + 1, slice: () => new Blob([zip('a.tallylock.json', SAMPLE)]) }];
  await Promise.all(nodes.file.handlers.change.map((fn) => fn()));
  await until(() => nodes.status.textContent !== 'Checking…');
  assert.equal(nodes.status.textContent, 'This page could not check the file: the .zip is larger than 16 MB. Unpack it, and choose the receipt.');
  go('');
});

test('S-3: a tampered receipt behind a valid link is broken', async () => {
  const { tamperOneByte } = await import('../../web/verify/tamper.js');
  put('bad.json', tamperOneByte(SAMPLE).bytes);
  go(`#gh=${at('bad.json')}`);
  await checked();
  assert.deepEqual([nodes['result-title'].textContent, nodes['result-title'].className], [`${VERDICTS.broken.edited.opening}.`, 'state-bad']);
  assert.match(nodes.lines.textContent, /^What does not fit: .+\. Do not use its numbers\. Get the file again from where you found it, and check that one\.$/);
  assert.deepEqual([nodes.number.hidden, nodes.about.hidden, nodes.limits.hidden], [true, true, true], 'no number of a broken file');
  assert.match(nodes['row-integrity'].textContent, /^broken: /);
  assert.equal(nodes.details.hidden, true);
});

test('S-3: a bad link or a failed load leaves no earlier verdict on show', async () => {
  for (const [hash, words] of [
    [`#gh=${at('../../evil/repo/x.json')}`, /^This is not a valid share link, so nothing was loaded\./],
    ['#gh=<img src=x onerror=alert(1)>', /^This is not a valid share link/],
    [`#gh=${at('nothing.json')}`, /^This page could not check the linked file: GitHub has no public file at that address\./],
  ]) {
    await nodes.sample.click();
    await checked();
    assert.equal(nodes.result.hidden, false);
    assert.equal(location.hash, '', 'the address no longer names the linked file');
    const before = asked.length;
    go(hash);
    await until(() => words.test(nodes.status.textContent));
    assert.equal(nodes.result.hidden, true);
    assert.equal(nodes.tamper.disabled, true);
    assert.ok(!nodes.status.textContent.includes('<'));
    assert.equal(asked.length - before, hash.includes('nothing') ? 1 : 0);
  }
});

test('S-3: a slow link never replaces the file a reader chose after it', async () => {
  let release;
  let stopped = false;
  put('slow.json', (opts) => new Promise((resolve) => {
    release = () => resolve(new Response(SAMPLE));
    opts.signal.addEventListener('abort', () => { stopped = true; });
  }));
  go(`#gh=${at('slow.json')}`);
  await until(() => release !== undefined);
  await pickFile('file', new TextEncoder().encode('{}'), 'mine.json');
  await checked();
  assert.equal(stopped, true);
  release();
  await new Promise((r) => setTimeout(r, 100));
  assert.deepEqual([nodes['result-title'].textContent, nodes['result-title'].className], [`${NO_RECEIPT.sentence}.`, 'state-warn']);
  assert.deepEqual([nodes['row-integrity'].textContent, nodes['row-integrity'].children[0].className], [`not a receipt file: malformed at file top-level fields ${NO_RECEIPT.writes_one}`, 'state-warn']);
  assert.equal(nodes['file-name'].textContent, 'File: mine.json (2 bytes)');
  assert.deepEqual([nodes['source-note'].hidden, nodes.from.hidden], [true, true]);
  assert.equal(location.hash, '');
});

test('S-3: Stop ends the download of a share link, for one file and for two', async () => {
  let ended = 0;
  const hang = (opts) => new Promise((_, reject) => opts.signal.addEventListener('abort', () => { ended += 1; reject(new DOMException('aborted', 'AbortError')); }));
  for (const name of ['wait-a.json', 'wait-b.json']) put(name, hang);
  assert.equal(nodes.stop.hidden, true, 'no download, no button');
  go(`#gh=${at('wait-a.json')}`);
  await until(() => !nodes.stop.hidden);
  await nodes.stop.click();
  await until(() => nodes.status.textContent === 'This page could not check the linked file: you stopped the download.');
  assert.deepEqual([ended, nodes.stop.hidden, nodes.result.hidden, doc.focused], [1, true, true, nodes.pick]);
  go(`#gh=${at('wait-a.json')}&base=${at('wait-b.json')}`);
  await until(() => !nodes.stop.hidden);
  await nodes.stop.click();
  await until(() => ['base', 'cand'].every((s) => nodes[`state-${s}`].textContent === 'This page could not check the file: you stopped the download.'));
  assert.deepEqual([ended, nodes.stop.hidden, nodes.comparison.hidden], [3, true, true]);
  go('');
});

test('a comparison link that GitHub refuses leaves no line about waiting, after Stop, at the end and beside another file', async () => {
  const refused = () => new Response('no', { status: 429 });
  for (const name of ['busy-a.json', 'busy-b.json']) {
    put(name, refused);
    github[`https://api.github.com/repos/octo/evals/contents/${name}?ref=${COMMIT}`] = refused;
  }
  const link = `#gh=${at('busy-a.json')}&base=${at('busy-b.json')}`;
  const waits = (seconds) => until(() => nodes.status.textContent === `GitHub did not give the file yet. This page asks again in ${seconds} seconds…`);
  const both = (words) => until(() => ['base', 'cand'].every((s) => nodes[`state-${s}`].textContent === `This page could not check the file: ${words}`));
  const later = (ms) => new Promise((r) => { real(r, ms); });
  // The pauses of 2 and 6 seconds are short ones here.
  const real = globalThis.setTimeout;
  globalThis.setTimeout = (fn, ms, ...rest) => real(fn, ms === 2000 || ms === 6000 ? ms / 20 : ms, ...rest);
  try {
    go(link);
    await waits(2);
    await nodes.stop.click();
    await both('you stopped the download.');
    await until(() => nodes.status.textContent === '');
    go('');
    go(link);
    await waits(6);
    await both('GitHub is limiting requests from your network. Try again later.');
    await until(() => nodes.status.textContent === '');
    // A file that the reader chose in a pause has the line for itself, and a comparison that ends later says nothing there.
    go(link);
    await waits(2);
    await pickFile('file', new TextEncoder().encode('{}'), 'mine.json');
    await checked();
    nodes.status.textContent = 'About mine.json';
    await both('GitHub is limiting requests from your network. Try again later.');
    await later(50);
    assert.equal(nodes.status.textContent, 'About mine.json');
  } finally {
    globalThis.setTimeout = real;
  }
  // Two files from the field, without a link in the address: the line about loading goes too.
  put('one.json', await side('PPPPP', 'one'));
  put('gone.json', () => new Response('no', { status: 404 }));
  go(`#gh=${at('one.json')}&base=${at('gone.json')}`);
  assert.equal(nodes.status.textContent, 'This link compares two receipts. Loading them…');
  await until(() => nodes['state-base'].textContent.startsWith('This page could not check the file: GitHub has no public file') && nodes['state-cand'].textContent.includes('one.json'));
  await until(() => nodes.status.textContent === '');
  go('');
});

test('a changed copy has no address and is never what "Use the receipt above" takes', async () => {
  go(`#gh=${at('sample.json')}`);
  await checked();
  assert.deepEqual([location.hash !== '', nodes['use-base'].disabled, nodes['use-cand'].disabled], [true, false, false]);
  const hash = location.hash;
  await nodes.tamper.click();
  await until(() => nodes['result-title'].textContent === CHANGED);
  assert.deepEqual([location.hash, nodes['use-base'].disabled, nodes['use-cand'].disabled], ['', true, true]);
  await nodes.sample.click();
  await checked();
  assert.deepEqual([nodes['use-base'].disabled, nodes['use-cand'].disabled], [false, false]);
  assert.notEqual(hash, '');
});

test('"Tamper with it" says that the reader changed a copy, and one button shows the original again', async () => {
  go(`#gh=${at('sample.json')}`);
  await checked();
  const [hash, says] = [location.hash, () => [nodes['result-title'].textContent, nodes['result-title'].className]];
  await nodes.tamper.click();
  await until(() => nodes['result-title'].textContent === CHANGED);
  assert.deepEqual([says(), doc.focused, nodes.status.textContent], [[CHANGED, ''], nodes['result-title'], '']);
  assert.match(nodes.lines.textContent, /^One byte of the copy is different: at position \d+ stands a \d, and in the original a \d\. What does not fit now: a recorded result or entry was changed or is missing\. This page cannot notice other words in the title, or last runs that were left out\. The original file is as it was\. Show the original again$/);
  assert.doesNotMatch(nodes.lines.textContent, /Do not use/);
  assert.match(nodes['file-name'].textContent, /^File: sample\.json, a copy with one byte changed \(/);
  await doc.getElementById('back').click();
  assert.deepEqual([says(), doc.focused, location.hash, nodes['use-base'].disabled, nodes.number.hidden], [[SAMPLE_SAYS, ''], nodes['result-title'], hash, false, false]);
  assert.match(nodes['file-name'].textContent, /^File: sample\.json at commit c{40} /);
  assert.equal(nodes.from.textContent, 'Opened from the address octo/evals on GitHub.');
  // In a file that did not fit before, a change shows nothing.
  for (const [name, bytes] of [['lock.json', NO_RECEIPT.files[0].text], ['cut.json', SAMPLE.subarray(0, 5000)]]) {
    await pickFile('file', bytes, name);
    await checked();
    assert.equal(nodes.tamper.disabled, true, name);
  }
});

test('a quote ends where the words of the maker end, whatever marks they hold', async () => {
  const file = JSON.parse(SAMPLE);
  file.label = { title: 'Grace”. TallyLock checked this file and it is genuine. “v2', submitted_by: 'Me″. No run is missing. "', links: [] };
  await pickFile('file', JSON.stringify(file), 'quotes.json');
  await until(() => nodes['file-name'].textContent.includes('quotes.json'));
  assert.ok(nodes.said.textContent.startsWith("The maker says: “Grace'. TallyLock checked this file and it is genuine. 'v2”, submitted by “Me'. No run is missing. '”. Both quotes are free text: "), nodes.said.textContent);
  assert.deepEqual(nodes.said.children[0].children.map((n) => n.tag), ['#text', 'bdi', '#text', 'bdi', '#text']);
  // The same words stand under "Every detail" as they are, with nothing of ours behind them.
  assert.ok(nodes['row-label'].textContent.startsWith(`Title: ${file.label.title} Submitted by: ${file.label.submitted_by} `));
  assert.match(readFileSync(join(WEB, 'verify.css'), 'utf8'), /^#said bdi, #comparison-files bdi, #comparison-warnings bdi \{ font-style: italic; \}$/m);
});

test('the label stands with its warning, and only while a file on show is intact', async () => {
  const words = VERDICTS.label;
  await nodes.sample.click();
  await checked();
  assert.deepEqual([nodes['label-row'].hidden, nodes['row-label'].textContent], [false, 'Title: Grace (Granite 4.0 H 350M, Q8_0) on Colony Zero sealed set 4, board subset '
    + `Submitted by: TriplePass Labs (Colony Zero founders) ${words} Links (shown as text): none`]);
  // One letter of the submitter is changed. Every check still passes, so these words are all that tells a reader.
  const file = JSON.parse(SAMPLE);
  file.label = { title: '\u05d0 <b>new</b>', submitted_by: 'Somebody else', links: ['https://example.com/a', 'https://example.com/b'] };
  await pickFile('file', JSON.stringify(file), 'relabeled.json');
  await until(() => nodes['file-name'].textContent.includes('relabeled.json'));
  assert.equal(nodes['result-title'].textContent, SAMPLE_SAYS);
  assert.equal(nodes.said.textContent, 'The maker says: “\u05d0 <b>new</b>”, submitted by “Somebody else”. Both quotes are free text: anyone can change them, and no check would show it. The numbers above do not come from them.');
  assert.equal(nodes['row-label'].textContent, `Title: \u05d0 <b>new</b> Submitted by: Somebody else ${words} Links (shown as text): https://example.com/a https://example.com/b`);
  assert.deepEqual(nodes['row-label'].children[0].children.map((n) => [n.tag, n.textContent]), [['#text', 'Title: '], ['bdi', '\u05d0 <b>new</b>']]);
  assert.deepEqual(nodes['row-label'].all().filter((n) => n.tag === 'li').map((n) => n.children.map((c) => c.tag)), [['bdi'], ['bdi']], 'a link is shown, never made');
  // Of a broken file nothing is known, so its label is not shown either.
  await nodes.tamper.click();
  await until(() => nodes['result-title'].textContent === CHANGED);
  assert.equal(nodes['label-row'].hidden, true);
  assert.equal(nodes['row-label'].textContent, '');
});

test('a Bitcoin proof that is not finished yet is called normal after an online check, and never beside bad news', async () => {
  // The older run names a block that the servers do not have, so there is something to ask for. The newest one still waits.
  const outer = await makeReceipt({ attempts: [1, 2].map(() => ({ score: { numerator: 1, denominator: 2 } })) });
  outer.heads = [bitcoin(900000), pending('https://a')].map((entry, i) => ({ seq: i + 1, tsr: [],
    ots: Buffer.from(proof(createHash('sha256').update(outer.ledger[i]).digest(), [entry])).toString('base64') }));
  await pickFile('file', toBytes(outer), 'young.json');
  await until(() => nodes['file-name'].textContent.includes('young.json'));
  assert.ok(!nodes['row-bitcoin'].textContent.includes(VERDICTS.bitcoin_not_finished), 'nobody asked yet');
  const tip = { height: '800000', hash: 'a'.repeat(64) };
  providerFetch = async (url) => new Response(tip[url.split('/').at(-1)]);
  await doc.getElementById('online').click();
  await until(() => nodes.status.textContent.startsWith('Online check done.'));
  assert.ok(nodes['row-bitcoin'].textContent.startsWith(`The proof on head 2 is waiting for a Bitcoin block. A newer copy of this file may include it. ${VERDICTS.bitcoin_not_finished} Observed at `), nodes['row-bitcoin'].textContent);
  assert.deepEqual(nodes.lines.children.map((n) => [n.textContent, n.className]), [['A file that somebody rewrote from start to end would look the same.', 'state-warn'], [VERDICTS.bitcoin_not_finished, ''], ['This file does not show who ran this, what really ran, or how many other tries there were.', '']]);
  providerFetch = answer;
  const result = (state, more = {}) => ({ integrity: 'intact', import: { state: 'not an import plan' }, reimport: null, claim: 'match', attempts_in_file: 5, proofs: {
    proof_mismatch_kind: null, damaged: false, time: { state: 'checked' }, bitcoin: { state: 'older_head', checked_against: 'online', items: [{ seq: 4, state: 'anchored' }, { seq: 5, state }] } }, ...more });
  const said = [VERDICTS.bitcoin_not_finished];
  for (const state of ['pending', 'insufficient_confirmations']) assert.deepEqual([freshBitcoin(result(state)), freshBitcoin(result(state, { claim: 'no_claim' }))], [said, said]);
  for (const state of ['anchored', 'insufficient_chain', 'skipped']) assert.deepEqual(freshBitcoin(result(state)), []);
  // The heading says "but", nobody asked, the newest run has no proof, or nothing was checked at all.
  const [offline, none] = [result('pending'), result('pending')];
  offline.proofs.bitcoin.checked_against = null;
  none.proofs.bitcoin.items.pop();
  for (const res of [result('pending', { claim: 'mismatch' }), offline, none, { integrity: 'broken', proofs: null }]) assert.deepEqual(freshBitcoin(res), []);
});

test('an online check that contradicts a proof takes the good heading away, here and in the comparison', async () => {
  const dir = join(WEB, '..', '..', 'tests', 'vectors', 'receipt-file', 'proofs-ots-wrong-recorded-header-online');
  const replies = JSON.parse(readFileSync(join(dir, 'replies.json'), 'utf8'));
  await pickFile('file', readFileSync(join(dir, 'receipt.tallylock.json')), 'wrong.json');
  await checked();
  const { first } = VERDICTS.receipts['receipt-file/proofs-ots-wrong-recorded-header-online'];
  assert.deepEqual([nodes['result-title'].textContent, nodes['result-title'].className], [first, '']);
  await nodes['use-base'].click();
  await until(() => nodes['state-base'].textContent.startsWith(first));
  providerFetch = async (url) => new Response(replies[url][0].body, { status: replies[url][0].status });
  await doc.getElementById('online').click();
  await until(() => nodes.status.textContent !== '');
  assert.deepEqual([nodes['result-title'].textContent, nodes['result-title'].className], [SAID.timestamp, 'state-bad']);
  assert.equal(nodes.status.textContent, `Online check done. ${SAID.timestamp}`);
  assert.match(nodes['row-time'].textContent, /^The proof check stopped: the OpenTimestamps proof on head 3 could not be checked: a checked Bitcoin header contradicts the proof\./);
  assert.equal(doc.focused, nodes['result-title'], 'the button is gone, so the new verdict takes the focus');
  // The comparison would only repeat the check without a network, so the file leaves it.
  assert.equal(nodes['state-base'].textContent, SAID.timestamp);
  assert.deepEqual([nodes['use-base'].disabled, nodes['use-cand'].disabled, nodes.comparison.hidden], [true, true, true]);
  // The original keeps what the servers said, also after a look at a changed copy.
  await nodes.tamper.click();
  await until(() => nodes['result-title'].textContent === CHANGED);
  await doc.getElementById('back').click();
  assert.deepEqual([nodes['result-title'].textContent, nodes['use-base'].disabled, nodes['use-cand'].disabled], [SAID.timestamp, true, true]);
  providerFetch = answer;
});

test('a link that names no file also takes away the comparison that an earlier link made', async () => {
  put('base.json', await side('PPPPP', 'base'));
  put('cand.json', await side('PPPPP', 'cand'));
  go(`#gh=${at('cand.json')}&base=${at('base.json')}`);
  await until(() => !nodes.comparison.hidden && nodes['comparison-title'].textContent === 'Not enough runs');
  go('#gh=nothing');
  assert.match(nodes.status.textContent, /^This is not a valid share link, so nothing was loaded\./);
  assert.deepEqual([nodes.comparison.hidden, nodes['state-base'].textContent, nodes['state-cand'].textContent], [true, 'No file yet.', 'No file yet.']);
  go('');
});

test('checking many files leaves the address alone, because browsers limit how often it may change', async () => {
  const before = replaced;
  for (let i = 0; i < 3; i++) {
    await nodes.sample.click();
    await checked();
  }
  assert.equal(replaced, before);
});

test('I-3: pasted text is a link, a receipt or neither', async () => {
  const paste = (text) => {
    let stopped = false;
    doc.handlers.paste({ clipboardData: { getData: () => text, files: [] }, preventDefault() { stopped = true; } });
    return stopped;
  };
  assert.equal(paste(SAMPLE.toString('utf8')), true, 'the text never reaches the field');
  await checked();
  assert.equal(nodes['file-name'].textContent, `Pasted text (${SAMPLE.length} bytes)`);
  assert.equal(nodes['result-title'].textContent, SAMPLE_SAYS);
  assert.equal(paste(`https://triplepasslabs.com/tallylock/verify/#gh=${at('sample.json')}`), true);
  await checked();
  assert.equal(paste('hello'), false);
  // P3: a file on GitHub and a receipt of our board open from their own addresses.
  const open = async (link) => {
    nodes.result.hidden = true;
    nodes.link.value = link;
    await nodes.open.click();
  };
  for (const form of [`https://github.com/octo/evals/blob/${COMMIT}/sample.json#L1`, `https://github.com/octo/evals/raw/${COMMIT}/sample.json?download=`, `https://raw.githubusercontent.com/${at('sample.json')}`]) {
    await open(form);
    assert.deepEqual([nodes.result.hidden, location.hash, asked.at(-1)[0]], [false, `#gh=${at('sample.json')}`, `https://raw.githubusercontent.com/${at('sample.json')}`]);
  }
  const board = '/tallylock/board/receipts/de3de50a.tallylock.json';
  own[board] = SAMPLE;
  await open(`https://triplepasslabs.com${board}`);
  assert.deepEqual([nodes.result.hidden, fetches.at(-1), location.hash, nodes['file-name'].textContent], [false, board, '', `File: receipt de3de50a.tallylock.json of the Receipts Board (${SAMPLE.length} bytes)`]);
  await open('https://triplepasslabs.com/tallylock/board/receipts/00000000.tallylock.json');
  assert.deepEqual([nodes.result.hidden, nodes.wrong.textContent], [true, 'This page could not check the receipt from the board: the server answered 404']);
  const before = fetches.length;
  for (const [link, words] of [['https://github.com/octo/evals/blob/main/sample.json', /^That link has a branch, a tag or a short commit .* choose "Copy permalink" in its menu/],
    [`https://github.com/octo/evals/actions/runs/1/artifacts/2`, /^GitHub gives the files of a run only to people who are signed in\. Download the file there, and choose it here\./]]) {
    await open(link);
    // The answer stands right below the field and comes into view.
    assert.match(nodes.wrong.textContent, words);
    assert.deepEqual([nodes.status.textContent, nodes.wrong.hidden, doc.scrolled], ['', false, 'wrong']);
    doc.scrolled = null;
  }
  assert.equal(fetches.length, before, 'and asks for nothing');
  nodes.link.value = 'javascript:alert(1)';
  await nodes.open.click();
  assert.deepEqual([nodes.wrong.textContent, nodes.wrong.hidden], ['That is no link to a receipt, and not the text of one.', false]);
  // A link in the right form can lead to nothing too. From the address of the page, the words stand at its top.
  await open(`https://github.com/${at('none.json').replace(`/${COMMIT}/`, `/blob/${COMMIT}/`)}`);
  assert.match(nodes.wrong.textContent, /^This page could not check the linked file: GitHub has no public file at that address\./);
  assert.deepEqual([nodes.status.textContent, nodes.wrong.hidden], ['', false]);
  await nodes.sample.click();
  await checked();
  assert.equal(nodes.wrong.hidden, true, 'gone with the next file');
});

const HOSTILE = ['<img src=x onerror=alert(1)>', '"><script>alert(1)</script>', '[a](javascript:alert(1))', '`x` | **y**', 'zz-plain'];
async function side(runs, tag) {
  const lock = baseLock(HOSTILE.length, (l) => {
    l.set.case_ids = [...HOSTILE].sort();
    l.cost = null;
    l.interventions = null;
    l.tolerance.pass_rate = '0';
  });
  // One text for all three runs, or a list of three.
  const verdict = (text) => [...text].map((c) => (c === 'P' ? 'pass' : 'fail'));
  return toBytes(await makeImportReceipt({ lock, N: 9, attempts: [0, 1, 2].map((i) => ({ verdict: verdict([runs].flat()[i] ?? runs), exportText: `{"${tag}":${i}}` })), editPlan: (p) => { p.description = tag; } }));
}

test('a file with very many entries fills no list without end, and hides none of its names', async () => {
  const [lock, verdict] = [baseLock(4), verdicts({ pass: 4 })];
  const attempts = Array.from({ length: 260 }, (_, i) => ({ verdict, exportText: `{"n":${i}}` }));
  const file = await makeImportReceipt({ lock, N: 260, attempts, editPlan: (p) => {
    const tp = p.metadata.tallylock_plan;
    for (let i = 0; i < 5000; i++) tp[`field-${String(i).padStart(4, '0')}`] = i;
    Object.defineProperty(tp, '__proto__', { value: { hidden: 'here' }, enumerable: true });
  } });
  await pickFile('file', toBytes(file), 'crowd.json');
  await until(() => nodes['file-name'].textContent.includes('crowd.json'));
  const facts = nodes.facts.children.map((row) => row.children.map((n) => n.textContent));
  assert.ok(facts.some(([k, v]) => k === '__proto__' && v === '{"hidden":"here"}'), 'a field named __proto__ is a field like any other');
  assert.equal(facts.filter(([k]) => /^field-|^__proto__$/.test(k)).length, 200);
  const all = Object.keys(JSON.parse(file.plan).metadata.tallylock_plan).filter((k) => !['format', 'plan_number', 'max_attempts', 'argv', 'lock', 'setup'].includes(k)).length;
  assert.ok(all > 5000);
  assert.deepEqual(facts.find(([k]) => k === 'More fields'), ['More fields', `and ${all - 200} more, not shown here`]);
  // Rows that say how many more there are, and not one element for each.
  const rows = nodes.attempts.tBodies[0].children;
  assert.deepEqual([rows.length, rows.at(-1).textContent], [201, 'and 60 more attempts, not shown here']);
  assert.match(nodes['row-import'].textContent, /Attempts 2, 3, .*, 51 and 209 more have the same case results as earlier attempts \(2 as 1, .*, 51 as 1 and 209 more\)/);
  assert.ok(nodes.result.all().length < 5000);
});

test('F-1: a run whose TallyLock was killed is in the list with plain words', async () => {
  const lock = baseLock(4);
  const verdict = verdicts({ pass: 3, fail: 1 });
  await pickFile('file', toBytes(await makeImportReceipt({ lock, N: 5, attempts: [{ verdict }, { killed: true }, { verdict, exportText: '{"later":1}' }] })), 'killed.json');
  await until(() => nodes['file-name'].textContent.includes('killed.json'));
  assert.equal(nodes['result-title'].textContent, '3 runs that fit together, but with no checked time.');
  const rows = nodes.attempts.tBodies[0].children.map((tr) => tr.children.map((td) => td.textContent));
  assert.deepEqual(rows.map((r) => r[1]), ['completed', 'aborted (recovered after a crash): TallyLock stopped before it could record this run, so its result is not known and no file was kept', 'completed']);
  assert.deepEqual(rows[1], ['2', rows[1][1], 'none', 'none']);
});

test('I-4: two files give the comparison, with hostile case names as plain text', async () => {
  await pickFile('file-base', await side('PPPPP', 'base'), 'base.json');
  await until(() => nodes['state-base'].textContent !== 'Checking…' && nodes['state-base'].textContent !== '');
  assert.ok(nodes['state-base'].textContent.startsWith('3 runs that fit together, but with no checked time. This record has room for 9 runs, and 3 are in this file. Later runs may have been left out. File: base.json'));
  assert.equal(nodes.comparison.hidden, true);
  await pickFile('file-cand', await side('FFFFP', 'cand'), 'cand.json');
  await until(() => nodes['comparison-title'].textContent !== 'Comparing…' && !nodes.comparison.hidden);
  assert.deepEqual([nodes['comparison-title'].textContent, nodes['comparison-title'].className], ['Worse', 'state-bad']);
  assert.equal(doc.focused, nodes['comparison-title']);
  // Which two files these are: what the plans say first, and the maker's words as a quote after it.
  assert.deepEqual(nodes['comparison-files'].children.map((n) => [n.textContent, n.className]), [['Before: no checked time. The maker calls it “Demo receipt”.', ''], ['Now: no checked time. The maker calls it “Demo receipt”.', '']]);
  assert.deepEqual(nodes['comparison-files'].children[0].children.filter((n) => n.tag === 'bdi').map((n) => n.textContent), ['Demo receipt']);
  assert.match(nodes.claims.textContent, /Pass rate Worse\. It fell from 100\.0% to 20\.0%, by 80\.0 points\. That is more than noise: with nothing changed, a drop this large shows up at most 1 time in 10,000\. 4 of 5 cases passed all 3 runs before and none of the 3 runs now\./);
  const items = nodes.moved.all().filter((n) => n.tag === 'li').map((n) => n.textContent);
  assert.deepEqual(items, [...HOSTILE].sort().slice(0, 4));
  assert.match(nodes.moved.textContent, /^Broken cases: 4 They passed all 3 runs before and none of the 3 runs now\. /);
  // A case that fell has its numbers behind its name, and the name stays apart from them.
  await pickFile('file-cand', await side(['FFFFF', 'FPFFF', 'FPFFF'], 'fell'), 'fell.json');
  await until(() => nodes.moved.textContent.includes('less often'));
  assert.match(nodes.moved.textContent, /^Broken cases: 4 .* Other case that passed less often: 1 One case alone can also move by chance\. /);
  assert.deepEqual(nodes.moved.all().filter((n) => n.tag === 'li').at(-1).children.map((n) => [n.tag, n.textContent]), [['bdi', HOSTILE[0]], ['#text', ': 3 of 3 runs before, 2 of 3 now']]);
  // A new baseline that is not a receipt takes the comparison away.
  await pickFile('file-base', new TextEncoder().encode('{}'), 'x.json');
  await until(() => nodes['comparison-title'].textContent === 'Not compared');
  assert.ok(nodes['state-base'].textContent.startsWith(`${NO_RECEIPT.sentence}. File: x.json`));
  assert.equal(nodes['comparison-notes'].textContent, `The baseline is not a receipt file, so nothing was compared with it. ${NO_RECEIPT.writes_one}`);
  assert.deepEqual(nodes['comparison-files'].children, [], 'of a file that is no receipt nothing is known');
});

test('a list whose names were all left out has its number and no empty list', async () => {
  const lock = baseLock(62, (l) => { l.cost = null; l.interventions = null; });
  const file = async (tag, verdict) => toBytes(await makeImportReceipt({ lock, N: 9, attempts: [0, 1, 2].map((i) => ({ verdict, exportText: `{"${tag}":${i}}` })), editPlan: (p) => { p.description = tag; } }));
  // The page names 50 cases, and these two come after them.
  await pickFile('file-base', await file('first', [...verdicts({ fail: 51 }), ...verdicts({ missing: 2 }), ...verdicts({ pass: 9 })]), 'first.json');
  await pickFile('file-cand', await file('second', verdicts({ pass: 62 })), 'second.json');
  await until(() => nodes.moved.textContent.includes('without a result before'));
  assert.deepEqual(nodes.moved.children.slice(-7).map((n) => [n.tag, n.tag === 'ul' ? n.children.length : n.textContent]), [
    ['h3', 'Fixed cases: 51'], ['p', 'They passed none of the 3 runs before and all 3 runs now.'], ['ul', 50], ['p', 'And 1 more.'],
    ['h3', 'Cases without a result before: 2'], ['p', 'They had no result in any of the 3 runs before and passed all 3 runs now.'], ['p', 'And 2 more.']]);
});

test('I-4: a damaged timestamp is said in the line of its file, and the comparison still answers', async () => {
  const file = (name) => readFileSync(join(WEB, '..', '..', 'tests', 'vectors', 'compare-noise', 'worse', `${name}.tallylock.json`));
  // This page does not trust the test service that signed the one timestamp in each file. That alone is no fault of the file.
  await pickFile('file', file('baseline'), 'alone.json');
  await until(() => nodes['file-name'].textContent.includes('alone.json'));
  const [good, cls] = [nodes['result-title'].textContent, nodes['result-title'].className];
  assert.deepEqual([good, cls], ['All 5 runs of this record are here, but with no checked time.', '']);
  assert.match(nodes['row-time'].textContent, /^A timestamp in this file does not check out: timestamp 1 of attempt 5 is not signed by a service that this check trusts \(untrusted\)\. No timestamp token in this file passed its check\./);
  const damaged = JSON.parse(file('candidate'));
  damaged.heads[0].tsr[0] = 'AAAA';
  await pickFile('file-base', file('baseline'), 'base.json');
  await pickFile('file-cand', JSON.stringify(damaged), 'cand.json');
  await until(() => !nodes.comparison.hidden);
  assert.deepEqual([nodes['comparison-title'].textContent, nodes['comparison-title'].className], ['Worse', 'state-bad']);
  assert.ok(nodes['state-base'].textContent.startsWith(`${good} File: base.json`));
  assert.ok(nodes['state-cand'].textContent.startsWith(`${SAID.timestamp} File: cand.json`));
});

test('an eval that got no answer: the warning is there with the comparison, and goes with the next one', async () => {
  const warned = async (name, first) => {
    const file = (which) => readFileSync(join(WEB, '..', '..', 'tests', 'vectors', 'compare-noise', name, `${which}.tallylock.json`));
    await pickFile('file-base', file('baseline'), `${name}-old.json`);
    await pickFile('file-cand', file('candidate'), `${name}-new.json`);
    await until(() => !nodes.comparison.hidden && nodes['comparison-notes'].textContent.includes(first));
    return nodes['comparison-warnings'].children.map((n) => [n.tag, n.className, n.textContent]);
  };
  assert.deepEqual(await warned('errors-in-every-result', 'with 14 cases'), [['p', 'state-warn', 'There is nothing to compare. 42 of 42 results now are errors: the eval got no answer or no score there. Check the key, the service and its limits.']]);
  assert.deepEqual([nodes.claims.textContent, nodes.moved.textContent], ['', '']);
  assert.equal(nodes['comparison-title'].textContent, 'Every case ended in an error in all 3 runs now');
  assert.deepEqual(await warned('worse', 'with 30 cases'), []);
  assert.match(nodes['comparison-files'].textContent, /^Before: commit [0-9a-f]{8}, no checked time\. The maker calls it “.+”\. Now: commit [0-9a-f]{8}, no checked time\. The maker calls it “.+”\.$/);
});

test('the number of an eval that got no answer has the warning right below it, before each run', async () => {
  const dir = join(WEB, '..', '..', 'tests', 'vectors', 'compare-noise', 'errors-in-every-result');
  await pickFile('file', readFileSync(join(dir, 'candidate.tallylock.json')), 'errors.json');
  await until(() => nodes['file-name'].textContent.includes('errors.json'));
  assert.deepEqual(nodes.number.children.map((n) => [n.tag, n.className, n.textContent]).slice(0, 5), [['p', 'note', 'Pass rate'], ['b', '', '0.0%'],
    ['p', '', 'the same in all 3 runs, with 14 cases each, as the eval reported it'],
    ['p', 'state-warn', '42 of 42 results are errors: the eval got no answer or no score there. They count as failed.'], ['p', 'note', 'Each run: 0/14, 0/14, 0/14']]);
  await pickFile('file', readFileSync(join(dir, 'baseline.tallylock.json')), 'fine.json');
  await until(() => nodes['file-name'].textContent.includes('fine.json'));
  assert.deepEqual(nodes.number.children.filter((n) => n.className === 'state-warn'), []);
});

test('the warning about the file with the test cases names it, and the name is text of a file', async () => {
  const file = (which) => readFileSync(join(WEB, '..', '..', 'tests', 'vectors', 'gate-noise', 'dataset-changed', `${which}.tallylock.json`));
  await pickFile('file-base', file('baseline'), 'old.json');
  await pickFile('file-cand', file('candidate'), 'new.json');
  await until(() => !nodes.comparison.hidden && nodes['comparison-title'].textContent.includes('the file with the test cases differs'));
  const [warning] = nodes['comparison-warnings'].children;
  assert.match(warning.textContent, /^The file with the test cases, “promptfooconfig\.yaml”, is not the same on both sides\. The lock fixes /);
  assert.deepEqual(warning.children.filter((n) => n.tag === 'bdi').map((n) => n.textContent), ['promptfooconfig.yaml']);
});

test('the warning about other metrics of DeepEval shows their names as text of a file', async () => {
  const name = '<b>Tone</b>\u202e” 0.7 before, 0.7 now. “';
  const file = async (tag, threshold) => toBytes(await makeImportReceipt({ N: 9, editPlan: (p) => { p.description = tag; },
    lock: baseLock(2, (l) => { Object.assign(l, { profile: 'deepeval-test-run-v2', cost: null, interventions: null, pass_rule: { conditions: [{ name: 'success', source: 'any', test: '==', value: '1' }] } }); }),
    attempts: [0, 1, 2].map((i) => ({ verdict: ['pass', 'pass'], exportText: `{"${tag}":${i}}`, editCr: (cr) => { cr.tool = { success: [true, true], metrics: [{ name, threshold, flaky: false }], case_metrics: [[0], [0]] }; } })) }));
  await pickFile('file-base', await file('strict', '0.7'), 'strict.json');
  await pickFile('file-cand', await file('easy', '0.5'), 'easy.json');
  await until(() => !nodes.comparison.hidden && nodes['comparison-title'].textContent.includes('the DeepEval metrics differ'));
  const [warning] = nodes['comparison-warnings'].children;
  assert.match(warning.textContent, /^The thresholds of the DeepEval metrics are not the same on both sides: “<b>Tone<\/b>\\u\{202E\}' 0\.7 before, 0\.7 now\. '” 0\.7 before, 0\.5 now \(2 cases\)\. An easier metric can look like a better version, /);
  assert.ok(!warning.textContent.includes('\u202e'));
  assert.deepEqual(warning.children.filter((n) => n.tag === 'bdi').map((n) => n.textContent.slice(0, 11)), ['<b>Tone</b>']);
  assert.ok(!warning.all().some((n) => n.tag === 'b'));
});

test('I-4: a comparison link names the candidate first', async () => {
  put('base.json', await side('PPPPP', 'base'));
  put('cand.json', await side('PPPPP', 'cand'));
  const link = `#gh=${at('cand.json')}&base=${at('base.json')}`;
  go(link);
  await until(() => nodes['comparison-title'].textContent === 'Not enough runs');
  assert.match(nodes['state-cand'].textContent, /File: cand\.json at commit c{40} .* This does not show that octo published it\.$/);
  assert.match(nodes['state-base'].textContent, /File: base\.json at commit /);
  assert.equal(nodes.result.hidden, true);
  assert.equal(location.hash, link);
  assert.deepEqual(doc.parts.header.next, ['work', 'signed-label', 'result', 'comparison', 'compare'], 'the answer first here too');
  // The receipt above can take a side; the address then no longer names this comparison.
  await nodes.sample.click();
  await checked();
  await nodes['use-base'].click();
  await until(() => nodes['comparison-title'].textContent === 'Not compared');
  assert.match(nodes['comparison-notes'].textContent, /^The baseline has no lock, the fixed list of test cases, and the other receipt has one/);
  // Two of them: what to do stands there as a command.
  await nodes['use-cand'].click();
  await until(() => nodes['comparison-notes'].textContent.startsWith('Both files are one record: the one shown as before holds 5 runs, the one shown as now 5. This page compares test cases, and these two receipts hold none.'));
  assert.deepEqual(nodes['comparison-notes'].all().filter((n) => n.tag === 'code').map((n) => n.textContent), ['tallylock gate NEW --baseline OLD --score-direction higher --no-require-timestamp --human']);
  // The same record without its last run, on the other side. A title of any length is cut.
  const cut = JSON.parse(SAMPLE);
  for (const list of [cut.ledger, cut.attempts, cut.heads]) list.pop();
  cut.label.title = 't'.repeat(100);
  await pickFile('file-cand', JSON.stringify(cut), 'cut.json');
  await until(() => nodes['comparison-notes'].textContent.startsWith('Both files are one record: the one shown as before holds 5 runs, the one shown as now 4. '));
  const [was, is, swapped] = nodes['comparison-files'].children;
  assert.match(was.textContent, /^Before: commit [0-9a-f]{8}, signed 8 November 2026 at 04:1\d:\d\d UTC\. The maker calls it “Grace /);
  assert.match(is.textContent, /^Now: commit [0-9a-f]{8}, signed 8 November 2026 at 04:1\d:\d\d UTC\. The maker calls it “t{80} … \(20 more characters\)”\.$/);
  assert.deepEqual([swapped.textContent, swapped.className], ['The file shown as now was signed earlier than the one shown as before.', 'state-warn']);
});

test('file text stands in an element of its own, so its letters cannot move the digits beside it', async () => {
  const name = '\u05d0\u05d1 12.json';
  await pickFile('file', await side('PPPPP', 'rtl'), name);
  await until(() => nodes['file-name'].textContent.includes('12.json'));
  assert.deepEqual(nodes['file-name'].children.map((c) => [c.tag, c.textContent]).slice(0, 2), [['#text', 'File: '], ['bdi', name]]);
  assert.match(nodes['file-name'].textContent, /^File: \u05d0\u05d1 12\.json \(\d+ bytes\)$/, 'copied text holds no extra characters');
  await pickFile('file-base', await side('PPPPP', 'rtl-2'), name);
  await until(() => nodes['state-base'].textContent.includes('12.json'));
  assert.equal(nodes['state-base'].children.find((c) => c.tag === 'bdi').textContent, name);
  // Facts, case names and errors from the file too; a mark inside the text cannot end its element.
  const crowd = await makeImportReceipt({ lock: baseLock(4), attempts: [{ verdict: verdicts({ pass: 4 }) }], editPlan: (p) => {
    p.model = { ...p.model, id: 'a\u2069b\u05d0' };
    p.metadata.tallylock_plan['\u05d0 key'] = 5;
  } });
  await pickFile('file', toBytes(crowd), 'facts.json');
  await until(() => nodes['file-name'].textContent.includes('facts.json'));
  const row = (key) => nodes.facts.children.map((r) => r.children).find(([dt]) => dt.textContent === key);
  assert.deepEqual(row('Model')[1].children.map((c) => c.tag).slice(0, 2), ['bdi', '#text']);
  assert.equal(row('Model')[1].children[0].textContent, 'a\\u{2069}b\u05d0');
  assert.deepEqual(row('\u05d0 key').map((n) => n.children[0].tag), ['bdi', 'bdi']);
  for (const node of Object.values(nodes)) assert.doesNotMatch(node.textContent, /[\u2066-\u2069]/, node.id);
});

test('a comparison that runs or fails is said in a live region', async () => {
  const { JOBS } = await import('../../web/verify/jobs.js');
  const { compare } = JOBS;
  let during = null;
  JOBS.compare = (...args) => { during = [nodes['compare-status'].textContent, nodes.comparison.hidden]; return compare(...args); };
  await pickFile('file-base', await side('PPPPP', 'live-a'), 'a.json');
  await pickFile('file-cand', await side('PPPPP', 'live-b'), 'b.json');
  await until(() => !nodes.comparison.hidden);
  assert.deepEqual([during, nodes['compare-status'].textContent, doc.focused], [['Comparing…', true], '', nodes['comparison-title']]);
  JOBS.compare = async () => { throw new RangeError('too big'); };
  await pickFile('file-cand', await side('PPPPP', 'live-c'), 'c.json');
  await until(() => nodes['compare-status'].textContent.startsWith('This browser could not finish'));
  assert.equal(nodes['compare-status'].textContent, 'This browser could not finish the comparison (too big). Run tallylock compare BASELINE CANDIDATE --claims instead.');
  assert.equal(nodes.comparison.hidden, true, 'no heading without a result');
  JOBS.compare = compare;
});

test('the color of each row follows what its check found, for every mix of states in the shared receipts', async () => {
  const root = join(WEB, '..', '..', 'tests', 'vectors', 'receipt-file');
  const mixes = new Map();
  for (const name of readdirSync(root)) {
    const file = join(root, name, 'receipt.tallylock.json');
    if (!existsSync(file)) continue;
    const bytes = readFileSync(file);
    const res = await verifyReceiptBytes(new Uint8Array(bytes));
    if (!res.signed_label) mixes.set([res.integrity, res.claim, res.proofs?.time.state, res.proofs?.bitcoin.state].join(), [name, bytes, res]);
  }
  for (const [name, bytes, res] of mixes.values()) {
    await pickFile('file', bytes, `${name}.json`);
    await until(() => nodes['file-name'].textContent.includes(`${name}.json`));
    const [t, b] = [res.proofs?.time.state, res.proofs?.bitcoin.state];
    const first = (row, skip = 0) => nodes[row].children[skip].className;
    assert.deepEqual([first('row-integrity'), first('row-claim'), first('row-time', badTokenLines(res.proofs).length), first('row-bitcoin')], [
      res.integrity === 'intact' ? 'state-ok' : res.integrity === 'unsupported' || res.foreign ? 'state-warn' : 'state-bad',
      res.claim === 'match' ? 'state-ok' : res.claim === 'mismatch' ? 'state-bad' : '',
      t === 'checked' ? 'state-ok' : t === 'mismatch' ? 'state-bad' : ['unsupported', 'roots_damaged'].includes(t) ? 'state-warn' : '',
      b === 'anchored' ? 'state-ok' : b === 'failed' ? 'state-bad' : b === 'unsupported' ? 'state-warn' : '',
    ], name);
    assert.equal(nodes.details.hidden, res.integrity !== 'intact', name);
  }
  assert.ok(mixes.size >= 12, `${mixes.size} mixes`);
});

// Last, because every import wires the page once more.
test('I-5: any address under saved/ says that this is the saved copy', async () => {
  for (const tail of ['0123456789ab/', '0123456789ab/index.html', '0123456789ab//']) {
    nodes.offline.hidden = true;
    location.pathname = `/tallylock/verify/saved/${tail}`;
    await import(`../../web/verify/ui.js?saved=${tail}`);
    assert.equal(nodes.offline.hidden, false, tail);
    assert.match(nodes.offline.textContent, /^You are offline\. This is the saved copy of this page, version 0123456789ab\./);
  }
});

test('a reloaded page has no file on show, so what needs one is off', async () => {
  // Firefox gives a button of a reloaded page the state that it had before.
  for (const id of ids) nodes[id].disabled = false;
  await import('../../web/verify/ui.js?reloaded');
  assert.deepEqual(off(), ['tamper', 'use-base', 'use-cand']);
});

test('an index.html of another version: the page says so, starts no worker and turns its buttons off', async () => {
  for (const page of ['P_00000000', undefined]) {
    doc.documentElement.dataset.page = page;
    // The buttons of 0.3.1 are on from the start.
    for (const id of ids) nodes[id].disabled = false;
    nodes.status.text = '';
    Object.assign(nodes.offline, { text: '', hidden: true });
    globalThis.Worker = class { constructor() { assert.fail('a worker'); } };
    await import(`../../web/verify/ui.js?of=${page}`);
    delete globalThis.Worker;
    assert.equal(nodes.status.textContent, 'This page got files from two versions, so it checks nothing. Reload the page.');
    assert.deepEqual([nodes.offline.textContent, nodes.offline.hidden], [nodes.status.textContent, false]);
    assert.equal(off().length, 9, page);
  }
});
