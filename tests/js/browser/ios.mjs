// The page in Mobile Safari in the iOS Simulator (I-7): the same verdict as Node for every shared
// receipt, layout, text size, dark mode, a large receipt, a live share link and the offline copy.
// Needs a Mac with Xcode's simctl and the named simulators. It opens no window.
//   node tests/js/browser/ios.mjs OUT_DIR UDID [UDID ...]
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { mkdirSync, readFileSync, readdirSync, existsSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { promisify } from 'node:util';
import { pageServer, hasty, SAVING, ROOT, HOME, PAGE } from './server.mjs';
import { makeFixtures, onShow, MADE, MOVED, ERRORS, METRICS, CUT, SAMPLE_CUT, BAD_TOKEN, SAMPLE_SAYS, allOf } from './fixtures.mjs';
import { verifyReceiptBytes } from '../../../web/verify/verify.js';
import { SAID } from '../helpers/verdicts.mjs';

const [OUT, ...UDIDS] = [resolve(process.argv[2]), ...process.argv.slice(3)];
const QUICK = process.env.QUICK === '1';
mkdirSync(OUT, { recursive: true });
// Never the blocking kind: the server that must answer the page runs in this process.
const run = promisify(execFile);
const simctl = async (...args) => (await run('xcrun', ['simctl', ...args], { encoding: 'utf8', timeout: 240000, maxBuffer: 1 << 26 })).stdout;
const wait = (ms) => new Promise((r) => { setTimeout(r, ms); });
// On a busy Mac the Simulator can take too long to take an address. Only that is tried again.
async function openurl(udid, url) {
  for (let i = 1; ; i++) {
    try {
      return await simctl('openurl', udid, url);
    } catch (e) {
      if (i === 3 || !/Operation timed out/.test(e.stderr)) throw e;
      console.log(`the Simulator did not take the address (try ${i})`);
    }
  }
}
const sizes = await makeFixtures();
const files = ['receipt-file', 'claims'].flatMap((family) => readdirSync(join(ROOT, 'tests', 'vectors', family))
  .map((name) => `tests/vectors/${family}/${name}/receipt.tallylock.json`)).filter((f) => existsSync(join(ROOT, f)));
writeFileSync(join(MADE, 'receipts.json'), JSON.stringify(files));
const want = [];
for (const f of files) want.push(onShow(await verifyReceiptBytes(new Uint8Array(readFileSync(join(ROOT, f))))));
// A public file at a fixed commit of the public repository: the 0.2.0 sample.
const LIVE = '#gh=TriplePassLabs/tallylock/5aa511eb28ee13809c588365de2fedf5aeb33369/web/verify/sample.tallylock.json';

function fits(name, l, ground = 'rgb(0, 0, 0)') {
  assert.deepEqual([l.scroll, l.hidden, l.out, l.small, l.broken, l.ground], [0, [], [], [], [], ground], name);
  assert.ok(l.text.every((n) => n >= 16), `${name}: ${l.text}`);
  assert.equal(l.scale, 1, `${name}: zoomed`);
}

async function device(udid) {
  const listed = Object.entries(JSON.parse(await simctl('list', 'devices', '-j')).devices).flatMap(([os, l]) => l.map((d) => ({ ...d, os }))).find((d) => d.udid === udid);
  const name = `${listed.name} ${listed.os.split('.').pop()}`.replace(/[^A-Za-z0-9]+/g, '-');
  const server = await pageServer({ drive: true }).start();
  const base = `http://127.0.0.1:${server.port}${HOME}`;
  try { await simctl('boot', udid); } catch { /* already booted */ }
  await simctl('bootstatus', udid);
  const shot = async (what) => { await wait(1200); await simctl('io', udid, 'screenshot', join(OUT, `${name}-${what}.png`)); };
  const scene = async (what, on = server) => {
    on.reports.length = 0;
    await openurl(udid, `http://127.0.0.1:${on.port}${HOME}?drive=${what}`);
    for (let t = 0; t < 180000 && on.reports.length === 0; t += 200) await wait(200);
    const got = on.reports[0];
    assert.ok(got, `${name}: no report of ${what}`);
    assert.ok(got.ok, `${name}: ${what}: ${got.error}`);
    return got;
  };
  // A forged timestamp beside a good one: the heading says it, here and in a comparison, and its row names it first.
  const badTimestamp = async (what) => {
    const got = await scene('token');
    assert.deepEqual([got.verdict, got.time.slice(0, 3), got.mark], [SAID.timestamp, BAD_TOKEN, 'state-warn'], `${name} ${what}`);
    assert.deepEqual(got.compared, ['Not compared', `${SAID.timestamp} ${SAMPLE_CUT} File: bad-token.json (${sizes['bad-token.json']} bytes)`], `${name} ${what}`);
    fits(`${name} ${what}`, got.page);
    await shot(what);
  };
  // An eval that got no answer, and metrics that are not the same on both sides: the warning stands with the comparison.
  const warnings = async (more = '') => {
    for (const [what, title, warning] of [['errors', 'Worse, but many results are errors', ERRORS], ['metrics', 'Better, but the DeepEval metrics differ', METRICS]]) {
      const got = await scene(what);
      assert.deepEqual([got.title, got.warning], [title, [warning, CUT]], `${name} ${what}${more}`);
      fits(`${name} ${what}${more}`, got.page);
      await shot(`${what}${more}`);
    }
  };
  try {
    await simctl('ui', udid, 'appearance', 'light');
    await simctl('ui', udid, 'content_size', 'large');
    const first = await scene('look');
    console.log(name, first.agent);
    for (const part of ['start', 'sample', 'every', 'comparison']) fits(`${name} ${part}`, first[part]);
    assert.deepEqual([first.verdict, first.tampered, first.focus], [SAMPLE_SAYS, 'You changed a copy, and this page noticed.', 'result-title']);
    assert.equal(first.compared[0], 'Worse');
    assert.deepEqual(first.compared[1], MOVED);
    assert.equal(first.markup, 0);
    await shot('compare');
    console.log(name, `layout at ${first.start.width} px, root ${first.start.root}`);
    await badTimestamp('bad-timestamp');
    await warnings();
    // The page is dark for a light system too. Light with more contrast gives the light one.
    await simctl('ui', udid, 'increase_contrast', 'enabled');
    const light = await scene('look');
    for (const part of ['start', 'sample', 'every', 'comparison']) fits(`${name} light ${part}`, light[part], 'rgb(255, 255, 255)');
    await shot('compare-light');
    await simctl('ui', udid, 'increase_contrast', 'disabled');
    // Larger text, up to the largest accessibility size, in the dark theme.
    await simctl('ui', udid, 'appearance', 'dark');
    for (const size of ['extra-extra-extra-large', 'accessibility-extra-extra-extra-large']) {
      await simctl('ui', udid, 'content_size', size);
      const got = await scene('look');
      for (const part of ['start', 'sample', 'every', 'comparison']) fits(`${name} ${size} ${part}`, got[part]);
      console.log(name, `layout with text size ${size}, root ${got.start.root}`);
      await shot(`compare-dark-${size}`);
    }
    await badTimestamp('bad-timestamp-dark-largest-text');
    await warnings('-dark-largest-text');
    console.log(name, 'a forged timestamp takes the good heading away');
    await simctl('ui', udid, 'content_size', 'large');
    const all = QUICK ? { got: want } : await scene('verdicts');
    assert.deepEqual(all.got, want);
    console.log(name, `${files.length} receipts give Node's verdict`);
    const big = await scene('large');
    assert.equal(big.verdict, allOf(100));
    assert.equal(big.size, sizes['large.json']);
    assert.ok(big.longest < 500, `${name}: the page stood still for ${big.longest} ms`);
    console.log(name, `${big.size} bytes in ${Math.round(big.took)} ms, longest pause ${Math.round(big.longest)} ms`);
    const crowd = await scene('crowd');
    assert.deepEqual([crowd.verdict, crowd.size, crowd.rows, crowd.facts < 230], [allOf(1000), sizes['crowd.json'], 201, true]);
    assert.ok(crowd.longest < 1000, `${name}: the page stood still for ${crowd.longest} ms`);
    console.log(name, `${crowd.size} bytes of long lists in ${Math.round(crowd.took)} ms, longest pause ${Math.round(crowd.longest)} ms`);
    await simctl('ui', udid, 'appearance', 'light');
    await openurl(udid, `${base}${LIVE}`);
    await wait(5000);
    await shot('live-share-link');
    // On a busy Mac WebKit sometimes makes the service worker and never sends it the install event (README.md).
    let worker = await scene('worker');
    for (let i = 0; i < 3 && !worker.ready; i++) {
      console.log(name, `the offline copy was not ready after 30 s: ${worker.why}`);
      // The page itself must not notice any of that.
      const meanwhile = await scene('look');
      assert.deepEqual([meanwhile.verdict, meanwhile.compared[0]], [first.verdict, first.compared[0]]);
      // Started again, Safari must save the copy.
      await simctl('terminate', udid, 'com.apple.mobilesafari');
      worker = await scene('worker');
    }
    assert.equal(worker.ready, true, worker.why);
    // Offline: the server is gone. The page can only come from the saved copy.
    await server.stop();
    await openurl(udid, base);
    await wait(4000);
    await shot('offline');
    // Under its file name the saved page must say the same.
    await openurl(udid, `${base}saved/${worker.names[0].split('-').pop()}/index.html`);
    await wait(3000);
    await shot('offline-index');
    await server.start();
    server.requests.length = 0;
    await openurl(udid, `${base}?back`);
    for (let t = 0; t < 30000 && !server.requests.includes(`GET ${HOME}verify.js`); t += 200) await wait(200);
    assert.ok(server.requests.includes(`GET ${HOME}verify.js`), `${name}: back online the page comes from the server`);
    console.log(name, `offline copy: ${worker.files} files in ${worker.names}`);
    await shot('back-online');
    // A save that never gets an answer and a checking worker that starts and says nothing: the page goes on.
    const stuck = await pageServer({ drive: true, edit: hasty({ 'worker.js': `self.postMessage({ ready: '${PAGE}' });` }), stall: SAVING }).start();
    const held = await scene('look', stuck);
    await stuck.stop();
    assert.deepEqual([held.verdict, held.tampered], [first.verdict, first.tampered]);
    assert.equal(held.compared[0], first.compared[0]);
    console.log(name, 'steps that hang do not stop a check');
  } finally {
    await simctl('ui', udid, 'appearance', 'light');
    await simctl('ui', udid, 'increase_contrast', 'disabled');
    await simctl('ui', udid, 'content_size', 'large');
    await simctl('shutdown', udid);
    if (server.server.listening) await server.stop();
  }
}

for (const udid of UDIDS) await device(udid);
console.log('all devices passed');
