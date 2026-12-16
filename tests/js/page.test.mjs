// Static checks on the page sources: no inline script, handlers or styles,
// no HTML or attribute sinks for file text, no network APIs, size budget.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'web', 'verify');
const read = (f) => readFileSync(join(WEB, f), 'utf8');
const files = readdirSync(WEB).filter((f) => statSync(join(WEB, f)).isFile());

test('page total stays under 150 KB', () => {
  const total = files.reduce((n, f) => n + statSync(join(WEB, f)).size, 0);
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
  assert.match(html, /connect-src 'none'/);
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
    const src = read(f);
    for (const bad of [/innerHTML/, /outerHTML/, /insertAdjacentHTML/, /document\.write/, /setAttribute/, /\.href\s*=/,
      /\.src\s*=/, /\.style\b/, /\bfetch\s*\(/, /XMLHttpRequest/, /WebSocket/, /EventSource/, /sendBeacon/, /\beval\s*\(/,
      /new Function/, /import\s*\(/, /JSON\.parse\s*\(/]) {
      assert.ok(!bad.test(src), `${f}: ${bad}`);
    }
  }
});

test('stylesheet loads nothing external', () => {
  const css = read('verify.css');
  assert.doesNotMatch(css, /url\(/i);
  assert.doesNotMatch(css, /@import/i);
});
