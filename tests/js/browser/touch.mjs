// Real taps and the file field in Mobile Safari in the iOS Simulator, through safaridriver (I-2, I-3, S-3):
// the sample, "Tamper with it", a chosen file, a share link, a hostile one and a comparison link. The driver
// types nothing on iOS, so a script fills in the link and presses "Open", which is below the first screen.
// It needs no sign-in. It finds only simulators that the installed Safari supports. With Xcode 27 the driver
// opens Device Hub for every session, even when the simulator is on. That app has a window, and until its first
// start is finished (it asks for an administrator) it may not answer. Then a session ends with "The file “open”
// couldn’t be opened."
//   node tests/js/browser/touch.mjs OUT_DIR iPhone|iPad [iPhone|iPad ...]
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pageServer, ROOT, HOME } from './server.mjs';
import { SAMPLE_SAYS } from './fixtures.mjs';
import { VERDICTS } from '../helpers/verdicts.mjs';

const [OUT, ...DEVICES] = [resolve(process.argv[2]), ...process.argv.slice(3)];
const PORT = 4799;
const wait = (ms) => new Promise((r) => { setTimeout(r, ms); });
mkdirSync(OUT, { recursive: true });
const REF = 'TriplePassLabs/tallylock/5aa511eb28ee13809c588365de2fedf5aeb33369/web/verify/sample.tallylock.json';

async function call(method, path, body) {
  const reply = await fetch(`http://127.0.0.1:${PORT}${path}`, { method, ...(body ? { body: JSON.stringify(body), headers: { 'content-type': 'application/json' } } : {}) });
  const { value } = await reply.json();
  if (value && value.error) throw new Error(`${path}: ${value.error}: ${value.message}`);
  return value;
}

async function device(type) {
  const server = await pageServer().start();
  const { sessionId, capabilities } = await call('POST', '/session', { capabilities: { alwaysMatch: { browserName: 'safari', platformName: 'iOS', 'safari:useSimulator': true, 'safari:deviceType': type } } });
  const at = `/session/${sessionId}`;
  const run = (script, ...args) => call('POST', `${at}/execute/sync`, { script: `return (${script}).apply(null, arguments)`, args });
  const find = async (css) => Object.values(await call('POST', `${at}/element`, { using: 'css selector', value: css }))[0];
  // safaridriver lifts the finger only with its next command, so a tap ends with a release. Its taps miss
  // on a scrolled page, so the page goes to its top first.
  const tap = async (css) => {
    await run('() => { document.activeElement.blur(); scrollTo(0, 0); }');
    await wait(1000);
    await call('POST', `${at}/element/${await find(css)}/click`, {});
    await call('DELETE', `${at}/actions`);
  };
  const text = (id) => run('(id) => document.getElementById(id).textContent', id);
  const until = async (id, want) => {
    for (let i = 0; i < 100; i++) {
      if ((await text(id)).includes(want)) return;
      await wait(200);
    }
    await shot('failed');
    assert.fail(`${type}: #${id} says "${await text(id)}", not "${want}"; the status is "${await text('status')}"; requests: ${server.requests.slice(-5)}`);
  };
  const shot = async (name) => writeFileSync(join(OUT, `touch-${type}-${name}.png`), Buffer.from(await call('GET', `${at}/screenshot`), 'base64'));
  const base = `http://127.0.0.1:${server.port}${HOME}`;
  try {
    console.log(type, capabilities['safari:deviceName'] ?? '', capabilities['safari:platformVersion'] ?? '', capabilities.browserVersion);
    await call('POST', `${at}/url`, { url: base });
    // In a Simulator that has just started, the driver answers before the page is there.
    for (let i = 0; i < 100 && !(await run('() => document.readyState === "complete" && document.getElementById("sample") !== null')); i++) await wait(200);
    await tap('#sample');
    await until('result-title', SAMPLE_SAYS);
    await tap('#tamper');
    await until('result-title', `${VERDICTS.broken.edited.opening}.`);
    await shot('tampered');
    await call('POST', `${at}/element/${await find('#file')}/value`, { text: join(ROOT, 'web/verify/sample.tallylock.json') });
    await until('status', 'Checked the file.');
    await run('(text) => { document.getElementById("link").value = text; document.getElementById("open").click(); }', `#gh=${REF}`);
    await until('source-note', 'Loaded from GitHub, addressed through TriplePassLabs/tallylock.');
    assert.equal(await text('result-title'), SAMPLE_SAYS);
    assert.equal(await run('() => location.hash'), `#gh=${REF}`);
    await shot('share-link');
    // Nothing zoomed when the field took the focus, and the page does not scroll sideways.
    assert.deepEqual(await run('() => [visualViewport.scale, document.documentElement.scrollWidth - innerWidth]'), [1, 0]);
    // A link outside the grammar is refused without a request.
    await call('POST', `${at}/url`, { url: 'about:blank' });
    server.requests.length = 0;
    await call('POST', `${at}/url`, { url: `${base}#gh=${REF.replace('sample', '%2e%2e/sample')}` });
    await until('status', 'This is not a valid share link, so nothing was loaded.');
    assert.equal(await run('() => performance.getEntriesByType("resource").filter((e) => !e.name.startsWith(location.origin)).length'), 0);
    // One link with two files opens the comparison.
    await call('POST', `${at}/url`, { url: 'about:blank' });
    await call('POST', `${at}/url`, { url: `${base}#gh=${REF}&base=${REF}` });
    await until('comparison-title', 'Not compared');
    await shot('comparison-link');
    console.log(type, 'taps, a chosen file, a share link, a refused link and a comparison link passed');
  } finally {
    await call('DELETE', at);
    await server.stop();
  }
}

const driver = spawn('/usr/bin/safaridriver', ['-p', String(PORT)], { stdio: 'ignore' });
await wait(1500);
try {
  for (const type of DEVICES) await device(type);
} finally {
  driver.kill();
}
