// Static checks on the page sources: no inline script, handlers or styles,
// no HTML or attribute sinks for file text, one same-origin request for the
// sample and no other network APIs, size budget.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'web', 'verify');
const read = (f) => readFileSync(join(WEB, f), 'utf8');
const files = readdirSync(WEB).filter((f) => statSync(join(WEB, f)).isFile());
const SAMPLE_FETCH = "fetch(SAMPLE_URL, { cache: 'no-store', credentials: 'omit', redirect: 'error' })";

// The sample receipt is data the page loads on request, not page code, and the
// README is not served to the page, so neither counts toward the code budget.
const DATA = ['sample.tallylock.json', 'README.md'];

test('page code stays under 150 KB', () => {
  const code = files.filter((f) => !DATA.includes(f));
  assert.ok(code.includes('index.html') && code.includes('ui.js') && code.includes('tamper.js'));
  const total = code.reduce((n, f) => n + statSync(join(WEB, f)).size, 0);
  assert.ok(total < 150 * 1024, `${total} bytes`);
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
  // The policy allows same-origin requests (the sample) and nothing else.
  assert.ok(html.includes(`content="default-src 'none'; script-src 'self'; style-src 'self'; img-src data:; font-src 'none'; `
    + `connect-src 'self'; media-src 'none'; object-src 'none'; frame-src 'none'; worker-src 'none'; manifest-src 'none'; `
    + `base-uri 'none'; form-action 'none'"`));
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
    // ui.js has exactly one request: the sample, same origin, on a button press (checked below).
    const src = f === 'ui.js' ? read(f).replace(SAMPLE_FETCH, '') : read(f);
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
  assert.equal([...src.matchAll(/\bfetch\s*\(/g)].length, 1);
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
