// Static checks on the page sources: no inline script, handlers or styles,
// no HTML or attribute sinks for file text, one same-origin request for the
// sample, the provider requests only through headers.js, size budget.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'web', 'verify');
const read = (f) => readFileSync(join(WEB, f), 'utf8');
const files = readdirSync(WEB).filter((f) => statSync(join(WEB, f)).isFile());
const SAMPLE_FETCH = "fetch(SAMPLE_URL, { cache: 'no-store', credentials: 'omit', redirect: 'error' })";
// The online check: ui.js hands the browser fetch to headers.js, which makes every provider request.
const PROVIDER_FETCH = 'fetch: (url, opts) => fetch(url, opts),';
const HEADERS_FETCH = 'res = await deps.fetch(url, {';
const ALLOWED = { 'ui.js': [SAMPLE_FETCH, PROVIDER_FETCH], 'headers.js': [HEADERS_FETCH] };

// The sample receipt is data the page loads on request, not page code, and the
// README is not served to the page, so neither counts toward the code budget.
const DATA = ['sample.tallylock.json', 'README.md'];

test('page code stays under the step 2 budget of 225 KB', () => {
  const code = files.filter((f) => !DATA.includes(f));
  for (const f of ['index.html', 'ui.js', 'tamper.js', 'der.js', 'rfc3161.js', 'tsa-roots.js', 'ots.js', 'ots-hash.js',
    'headers.js', 'difficulty.js', 'proofs.js', 'imports.js']) assert.ok(code.includes(f), f);
  const total = code.reduce((n, f) => n + statSync(join(WEB, f)).size, 0);
  assert.ok(total < 225 * 1000, `${total} bytes`);
});

test('index.html: no inline script, handlers or style attributes', () => {
  const html = read('index.html');
  for (const m of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
    assert.match(m[1], /\bsrc=/, 'script must load from a file');
    assert.equal(m[2].trim(), '', 'script must have no inline body');
  }
  assert.doesNotMatch(html, /\son[a-z]+\s*=/i);
  assert.doesNotMatch(html, /\sstyle\s*=/i);
  assert.doesNotMatch(html, /<style\b/i);
  assert.doesNotMatch(html, /javascript:/i);
  assert.doesNotMatch(html, /(src|href)\s*=\s*"(https?:)?\/\//i);
  assert.match(html, /Content-Security-Policy/);
  // The policy allows same-origin requests (the sample) and the two providers, nothing else (CSP after 1B).
  assert.ok(html.includes(`content="default-src 'none'; script-src 'self'; style-src 'self'; img-src data:; font-src 'none'; `
    + `connect-src 'self' https://blockstream.info https://mempool.space; media-src 'none'; object-src 'none'; frame-src 'none'; `
    + `worker-src 'none'; manifest-src 'none'; base-uri 'none'; form-action 'none'"`));
});

test('index.html has the sample and tamper buttons, tamper disabled at first', () => {
  const html = read('index.html');
  assert.match(html, /<button type="button" id="pick">Choose a file<\/button>/);
  assert.match(html, /<button type="button" id="sample">Try a sample<\/button>/);
  assert.match(html, /<button type="button" id="tamper" class="secondary" disabled>Tamper with it<\/button>/);
});

test('index.html carries the required wording', () => {
  const html = read('index.html');
  assert.ok(html.includes('This page runs in your browser and does not send your file anywhere. You are still trusting the copy of this page you loaded.'));
  assert.ok(html.includes("Committed in the plan (consistent with this file's hashes; not proof they are true)"));
  assert.ok(html.includes('Who made this file and what actually ran are not proven.'));
  assert.ok(html.includes('Label supplied by the file, not checked'));
});

test('scripts: no HTML or attribute sinks and no network APIs', () => {
  for (const f of files.filter((x) => x.endsWith('.js'))) {
    // The allowed request sites are checked below.
    let src = read(f);
    for (const site of ALLOWED[f] ?? []) src = src.replace(site, '');
    for (const bad of [/innerHTML/, /outerHTML/, /insertAdjacentHTML/, /document\.write/, /setAttribute/, /\.href\s*=/,
      /\.src\s*=/, /\.style\b/, /\bfetch\s*\(/, /XMLHttpRequest/, /WebSocket/, /EventSource/, /sendBeacon/, /\beval\s*\(/,
      /new Function/, /import\s*\(/, /JSON\.parse\s*\(/]) {
      assert.ok(!bad.test(src), `${f}: ${bad}`);
    }
  }
});

test('the only request is the sample, from the page directory, on the button press', () => {
  const src = read('ui.js');
  assert.equal(src.split(SAMPLE_FETCH).length, 2, 'exactly one sample fetch');
  assert.equal([...src.matchAll(/\bfetch\s*\(/g)].length, 2);
  assert.equal(src.split(PROVIDER_FETCH).length, 2, 'exactly one provider fetch handed to headers.js');
  assert.ok(src.includes("const SAMPLE_URL = 'sample.tallylock.json';"));
  // Wired to the sample button only, never run at load.
  assert.ok(src.includes("$('sample').addEventListener('click', trySample);"));
  assert.equal([...src.matchAll(/trySample\b/g)].length, 2);
  assert.ok(files.includes('sample.tallylock.json') && files.includes('README.md'));
});

test('stylesheet loads nothing external', () => {
  const css = read('verify.css');
  assert.doesNotMatch(css, /url\(/i);
  assert.doesNotMatch(css, /@import/i);
});

test('the provider requests go only to the two origins in the CSP, and only from the button', () => {
  const h = read('headers.js');
  assert.equal(h.split(HEADERS_FETCH).length, 2);
  assert.equal([...h.matchAll(/\bfetch\s*\(/g)].length, 1);
  assert.ok(h.includes("export const PROVIDERS = ['https://blockstream.info/api', 'https://mempool.space/api'];"));
  assert.equal([...h.matchAll(/https:\/\//g)].length, 2);
  const ui = read('ui.js');
  assert.ok(ui.includes("button.addEventListener('click', checkOnline);"));
  assert.equal([...ui.matchAll(/checkOnline\b/g)].length, 2);
  assert.equal([...ui.matchAll(/online: deps/g)].length, 1);
  // No other module touches the network.
  for (const f of files.filter((x) => x.endsWith('.js') && !['ui.js', 'headers.js'].includes(x))) {
    assert.doesNotMatch(read(f), /\bfetch\b|https?:\/\//, f);
  }
});
