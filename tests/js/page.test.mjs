// Static checks on the page sources: no inline script, handlers or styles,
// no HTML or attribute sinks for file text, one same-origin request for the
// sample or a receipt of our board, the provider requests only through headers.js, size budget.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { render } from './gen/make_sw.mjs';
import { ICONS, matches as iconMatches } from './gen/make_icons.mjs';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'web', 'verify');
const read = (f) => readFileSync(join(WEB, f), 'utf8');
const files = readdirSync(WEB).filter((f) => statSync(join(WEB, f)).isFile());
const OWN_FETCH = "fetch(url, { cache: 'no-store', credentials: 'omit', redirect: 'error' })";
// The online check: ui.js hands the browser fetch to headers.js, which makes every provider request.
const PROVIDER_FETCH = 'fetch: (url, opts) => fetch(url, opts),';
const HEADERS_FETCH = 'res = await deps.fetch(url, {';
// S-3: share.js makes the one request a share link names. I-5: sw.js fetches page code only (sw.test.mjs).
const SHARE_FETCH = 'reply = await deps.fetch(url, {';
const SW_FETCHES = ["fetch(SCOPE + (name === 'index.html' ? '' : name), { cache: 'no-cache', credentials: 'omit', redirect: 'error', signal })",
  "fetch(SCOPE, { method: 'HEAD', cache: 'no-store', credentials: 'omit', redirect: 'error', signal })", 'within(LIMIT.visit, () => fetch(e.request)).catch('];
// The one address that the page makes. Its parts passed the grammar of share.js, and it always leads to GitHub.
const GITHUB_LINK = 'a.href = `https://github.com/${owner}/${repo}/blob/${commit}/${path}`;';
const ALLOWED = { 'ui.js': [OWN_FETCH, PROVIDER_FETCH, GITHUB_LINK], 'headers.js': [HEADERS_FETCH], 'share.js': [SHARE_FETCH], 'sw.js': SW_FETCHES };

// The sample receipt is data the page loads on request, not page code, and the
// README is not served to the page, so neither counts toward the code budget.
const DATA = ['sample.tallylock.json', 'README.md'];

test('page code stays under its budget', () => {
  const code = files.filter((f) => !DATA.includes(f));
  for (const f of ['index.html', 'ui.js', 'tamper.js', 'der.js', 'rfc3161.js', 'tsa-roots.js', 'ots.js', 'ots-hash.js',
    'headers.js', 'difficulty.js', 'proofs.js', 'imports.js', 'reimport.js', 'noise.js']) assert.ok(code.includes(f), f);
  const total = code.reduce((n, f) => n + statSync(join(WEB, f)).size, 0);
  assert.ok(total < 375 * 1000, `${total} bytes`);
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
  // Nothing loads from another address. The two links back to the site are whole addresses, because the saved
  // copy and a downloaded one stand somewhere else.
  assert.deepEqual(html.match(/<a\b[^>]*>/g), ['<a href="https://triplepasslabs.com/">', '<a href="https://triplepasslabs.com/tallylock/">']);
  assert.doesNotMatch(html.replace(/<a\b[^>]*>/g, ''), /(src|href)\s*=\s*"(https?:)?\/\//i);
  assert.match(html, /Content-Security-Policy/);
  // The policy allows same-origin requests (the sample, the offline copy), the two providers and, since
  // 0.3, GitHub's file server for share links (S-3), the page's own workers (I-5, I-6), manifest and icons.
  assert.ok(html.includes(`content="default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'none'; `
    + `connect-src 'self' https://blockstream.info https://mempool.space https://api.github.com https://raw.githubusercontent.com; media-src 'none'; object-src 'none'; frame-src 'none'; `
    + `worker-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'"`));
});

test('index.html has the sample and tamper buttons, and every button and field is off until the code runs', () => {
  const html = read('index.html');
  assert.match(html, /<button type="button" id="pick" autocomplete="off" disabled>Choose a file<\/button>/);
  assert.match(html, /<button type="button" id="sample" autocomplete="off" disabled>Try a sample<\/button>/);
  assert.match(html, /<button type="button" id="tamper" class="secondary" autocomplete="off" disabled>Tamper with it<\/button>/);
  // The button in the result does nothing but move to the comparison, and it is out of sight until a file was checked.
  const shown = html.match(/<(button|input)\b[^>]*>/g).filter((tag) => !/\bhidden\b|\bid="to-compare"/.test(tag));
  assert.equal(shown.length, 9);
  // Without autocomplete="off", Firefox gives a button of a reloaded page the state that it had before.
  for (const tag of shown) assert.match(tag, /\bautocomplete="off"[^>]*\bdisabled\b/);
});

test('a page whose code takes long or does not start says so at its top, without any code', () => {
  assert.match(read('index.html'), /<p id="late" class="offline late">This page has not started yet, so its buttons do nothing\. If this line stays, reload the page\. Some of its files may be missing, damaged or from another version\.<\/p>/);
  assert.match(read('verify.css'), /\.late \{[^}]*visibility: hidden; animation: late 0s 5s forwards; \}/);
  assert.ok(read('ui.js').includes("function setup() {\n  $('late')?.remove();\n"));
});

test('without JavaScript the page says what it needs, and nothing that is not true then', () => {
  assert.ok(read('index.html').includes('<noscript><p id="no-js" class="offline">This page needs JavaScript, because the check runs in your browser. Turn JavaScript on and reload the page, or run <code>tallylock verify FILE</code> in a terminal.</p></noscript>'));
  assert.ok(read('verify.css').includes('\n:root:has(#no-js) :is(#late, #status) { display: none; }\n'));
});

test('index.html carries the required wording', () => {
  const html = read('index.html');
  assert.ok(html.includes('This page runs in your browser and does not send your file anywhere. You are still trusting the copy of this page you loaded.'));
  assert.ok(html.includes("Committed in the plan (consistent with this file's hashes; not proof they are true)"));
  assert.ok(html.includes('Who made this file and what actually ran are not proven.'));
  // The label has no hash, so the reader learns that right under the claim and not at the end.
  assert.match(html, /<dt>Claim<\/dt><dd id="row-claim"><\/dd><\/div>\n {6}<div class="row" id="label-row" hidden><dt>Label supplied by the file, not checked<\/dt><dd id="row-label"><\/dd><\/div>\n {6}<div class="row"><dt>Time /);
  // Which two files these are comes first. Errors explain the numbers and the lists, so their warning stands above them.
  assert.match(html, /id="comparison-title" tabindex="-1">Comparison<\/h2>\n {6}<div id="comparison-files"><\/div>\n {6}<div id="comparison-warnings"><\/div>\n {6}<dl id="claims"/);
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

test('the only request to our own site is the sample, on the button press, or a receipt of the board that a reader named', () => {
  const src = read('ui.js');
  assert.equal(src.split(OWN_FETCH).length, 2, 'exactly one request for a file of our own');
  assert.deepEqual(src.match(/ownFile\([^,)]*/g), ['ownFile(link.board', 'ownFile(url', 'ownFile(SAMPLE_URL'], 'and only for these two');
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

test('good news has no colour: only bad news and warnings do', () => {
  assert.deepEqual([...read('verify.css').matchAll(/\.(state-\w+) \{ color: var\(--(\w+)\)/g)].map((m) => m.slice(1)), [['state-bad', 'bad'], ['state-warn', 'warn']]);
});

test('dark for everyone, light on paper and for light with more contrast, and every colour can be read in both', () => {
  const css = read('verify.css');
  assert.equal(css.split('prefers-color-scheme').length, 2);
  assert.ok(css.includes('@media print, (prefers-color-scheme: light) and (prefers-contrast: more) {'));
  const [dark, light, ...more] = [...css.matchAll(/:root \{([^}]*)\}/g)].map((m) => Object.fromEntries([...m[1].matchAll(/--(\w+): #([0-9a-f]+);/g)].map((c) => c.slice(1))));
  assert.deepEqual(more, []);
  const part = (v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  const bright = (hex) => {
    const [r, g, b] = (hex.length === 3 ? hex.replace(/./g, '$&$&') : hex).match(/../g).map((x) => part(parseInt(x, 16) / 255));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05;
  };
  const contrast = (a, b) => Math.max(bright(a) / bright(b), bright(b) / bright(a));
  // WCAG AA: 4.5 for text, 3 for the line around a button or a field.
  for (const theme of [dark, { ...dark, ...light }]) {
    for (const name of ['fg', 'muted', 'accent', 'bad', 'warn']) assert.ok(contrast(theme[name], theme.bg) >= 4.5, name);
    assert.ok(contrast(theme.edge, theme.bg) >= 3);
  }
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
  for (const f of files.filter((x) => x.endsWith('.js') && !['ui.js', 'headers.js', 'share.js', 'sw.js'].includes(x))) {
    assert.doesNotMatch(read(f), /\bfetch\b|https?:\/\//, f);
  }
});

test('S-3: a share link reaches GitHub, and only from the address or a reader opening it', () => {
  const src = read('share.js');
  assert.equal(src.split(SHARE_FETCH).length, 2);
  assert.equal([...src.matchAll(/\bfetch\s*\(/g)].length, 1);
  assert.ok(src.includes("export const RAW_ORIGIN = 'https://raw.githubusercontent.com';"));
  assert.ok(src.includes("export const API_ORIGIN = 'https://api.github.com';"));
  // The last address is this page's own, which a pasted link must start with.
  assert.ok(src.includes("export const PAGE_URL = 'https://triplepasslabs.com/tallylock/verify/';"));
  assert.equal([...src.matchAll(/https?:\/\//g)].length, 3);
  const ui = read('ui.js');
  assert.equal([...ui.matchAll(/\bloadShared\(/g)].length, 1);
  assert.equal([...ui.matchAll(/\breadShared\(/g)].length, 4, 'its definition, one file, and the two of a comparison');
});

test('the stamps, version.js and sw.js are as their generator writes them', () => {
  for (const [f, text] of Object.entries(render())) assert.equal(read(f), text, `${f}: run node tests/js/gen/make_sw.mjs`);
  assert.ok(read('ui.js').includes('startWorker(PAGE);'), 'or the page never gives its worker a job');
});

test('I-5: sw.js lists every page code file, the policy of index.html and nothing else', () => {
  const sw = read('sw.js');
  const listed = [...sw.matchAll(/^  '([^']+)': '[0-9a-f]{64}',$/gm)].map((m) => m[1]);
  assert.deepEqual(listed, files.filter((f) => /\.(html|css|js)$/.test(f) && f !== 'sw.js').sort());
  assert.ok(!listed.includes('sample.tallylock.json'));
  let rest = sw;
  for (const f of SW_FETCHES) {
    assert.equal(rest.split(f).length, 2, f);
    rest = rest.replace(f, '');
  }
  assert.doesNotMatch(rest, /\bfetch\s*\(|importScripts/);
});

test('I-5: the manifest and the icons are complete, local and drawn by their generator', () => {
  const m = JSON.parse(read('manifest.webmanifest'));
  assert.deepEqual([m.start_url, m.scope, m.id, m.display], ['./', './', './', 'standalone']);
  assert.deepEqual(m.icons.map((i) => i.src).sort(), ['icon-192.png', 'icon-512.png', 'icon-512.png']);
  assert.doesNotMatch(read('manifest.webmanifest'), /https?:/);
  for (const [name, size] of Object.entries(ICONS)) assert.ok(iconMatches(readFileSync(join(WEB, name)), size), name);
  const html = read('index.html');
  for (const link of ['<link rel="manifest" href="manifest.webmanifest">', '<link rel="apple-touch-icon" href="apple-touch-icon.png">']) assert.ok(html.includes(link), link);
  // The installed app has no Back button, so no link in it leads away.
  assert.equal(html.match(/<a\b/g).length, /<p class="brand">.*<\/p>/.exec(html)[0].match(/<a\b/g).length);
  assert.match(read('verify.css'), /@media \(display-mode: standalone\) \{\s*\.brand \{ display: none; \}\s*\}/);
});

test('I-2 and I-3: what the page needs on a phone', () => {
  const html = read('index.html');
  const css = read('verify.css');
  assert.ok(html.includes('viewport-fit=cover') && !/user-scalable|maximum-scale/.test(html), 'pinch zoom stays on');
  for (const side of ['top', 'right', 'bottom', 'left']) assert.ok(css.includes(`env(safe-area-inset-${side})`), side);
  assert.ok(css.includes('[hidden] { display: none !important; }'), 'a row with a display rule stays hidden');
  assert.match(css, /button, input\[type="text"\] \{[^}]*min-height: 44px;[^}]*min-width: 44px;/);
  assert.match(css, /\nbutton \{[^}]*-webkit-user-select: none;[^}]*/, 'a slow tap presses, it does not select text');
  assert.match(css, /input\[type="text"\] \{[^}]*font-size: max\(16px, 1rem\);/);
  assert.equal([...html.matchAll(/<input type="file"[^>]*accept="\.json,application\/json,\.zip,application\/zip"/g)].length, 3);
  // Every control has a name, and the verdict is a heading that can take the focus.
  assert.ok(html.includes('<label for="link">'));
  assert.match(html, /<h2 id="result-title" tabindex="-1">/);
  assert.match(html, /<h2 id="comparison-title" tabindex="-1">/);
  // What changes without a focus is said by a live region that is there from the start.
  for (const id of ['status', 'state-base', 'state-cand', 'compare-status']) assert.match(html, new RegExp(`<p id="${id}" class="status" role="status" aria-live="polite">`), id);
  assert.ok(html.indexOf('id="compare-status"') < html.indexOf('id="comparison"'), 'outside the part that is hidden');
  // A part that scrolls can be reached and named without a mouse.
  assert.ok(html.includes('<h3 id="attempts-title">Runs in this file</h3>'));
  assert.ok(html.includes('<div class="table-wrap" tabindex="0" role="region" aria-labelledby="attempts-title">'));
});
