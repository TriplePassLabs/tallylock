// A checker made of files from two versions could give a wrong verdict. Here one file of a copy of the page is of another
// version, and the browser's rule for a missing export must stop all of it before any code runs. The real browsers do the
// same in browser/engines.mjs.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { Worker } from 'node:worker_threads';
import * as version from '../../web/verify/version.js';
import { render } from './gen/make_sw.mjs';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'web', 'verify');
const [[PAGE, value]] = Object.entries(version);
const CODE = readdirSync(WEB).filter((f) => /\.(html|css|js)$/.test(f));
const read = (f) => readFileSync(join(WEB, f), 'utf8');

// A copy of the page's code in a folder of its own, with some files changed or added.
function copy(t, edit = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'tallylock-page-'));
  t.after(() => rmSync(dir, { recursive: true }));
  for (const f of CODE) writeFileSync(join(dir, f), read(f));
  for (const [f, text] of Object.entries({ 'package.json': '{"type": "module"}', ...edit })) writeFileSync(join(dir, f), text);
  return dir;
}

// Starts a file in a thread of its own and says how it ended. GitHub runs all test files in one process, where
// ui_smoke.test.mjs makes a stand-in page. A started ui.js would find that page, and leave its own marks on it.
const THREAD = `const { parentPort } = require('node:worker_threads');
  parentPort.on('message', (file) => import(file).then(() => 'started', String).then((end) => parentPort.postMessage(end)));`;
function starter(t) {
  const thread = new Worker(THREAD, { eval: true });
  t.after(() => thread.terminate());
  return async (dir, f) => {
    thread.postMessage(pathToFileURL(join(dir, f)).href);
    return (await once(thread, 'message'))[0];
  };
}

test('one file of another version: neither the page nor the worker starts', async (t) => {
  const start = starter(t);
  assert.equal(value, PAGE);
  // Without a page around it, the first line that runs fails. That is how to see that something ran.
  const whole = copy(t);
  for (const f of ['ui.js', 'worker.js']) assert.match(await start(whole, f), /^ReferenceError: /);
  const modules = CODE.filter((f) => f.endsWith('.js') && f !== 'sw.js');
  assert.ok(modules.length > 25);
  for (const f of modules) {
    assert.ok(read(f).includes(PAGE), f);
    const dir = copy(t, { [f]: read(f).replaceAll(PAGE, 'P_00000000') });
    for (const first of ['ui.js', 'worker.js']) {
      if (first !== f && ['ui.js', 'worker.js'].includes(f)) continue;
      assert.match(await start(dir, first), /^SyntaxError: .*\bP_[0-9a-f]{8}\b/, `${f} under ${first}`);
    }
  }
});

test('one wrong number in the Unicode tables: neither starts', async (t) => {
  const start = starter(t);
  const dir = copy(t, { 'casefold.js': read('casefold.js').replace('65,26,1,32,', '65,26,1,31,') });
  for (const first of ['ui.js', 'worker.js']) assert.equal(await start(dir, first), "Error: This page's Unicode tables are damaged.");
});

test('the stamp changes with every code file but the style sheet, and a new module gets one', (t) => {
  const stamp = (files) => /data-page="(P_[0-9a-f]{8})"/.exec(files['index.html'])[1];
  assert.equal(stamp(render()), PAGE);
  for (const f of CODE.filter((x) => !['sw.js', 'version.js'].includes(x))) {
    const files = render(copy(t, { [f]: `/* x */ ${read(f)}` }));
    assert.equal(stamp(files) === PAGE, f === 'verify.css', f);
    assert.notEqual(files['sw.js'], read('sw.js'), f);
  }
  const files = render(copy(t, { 'new-one.js': 'export const x = 1;\n' }));
  const now = stamp(files);
  assert.equal(files['new-one.js'], `export const x = 1;\nexport const ${now} = true; // see version.js\n`);
  assert.ok(files['version.js'].includes(`import { ${now} as new_one } from './new-one.js';\n`));
  // Written once more, nothing changes. A line that is no longer the last one moves back to the end.
  assert.deepEqual(render(copy(t, files)), files);
  assert.equal(render(copy(t, { 'text.js': `${read('text.js')}// x\n` }))['text.js'].split('see version.js').length, 2);
});
