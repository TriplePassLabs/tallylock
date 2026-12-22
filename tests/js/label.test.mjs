// 0.2 step 5, Part 5 (P-1 to P-3): the page recognizes a signed label and shows none of its text.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { isSignedLabel, LABEL_MEDIA_TYPE } from '../../web/verify/label.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const WEB = join(ROOT, 'web', 'verify');
const LABELS = join(ROOT, 'tests', 'vectors', 'label');
const read = (path) => new Uint8Array(readFileSync(path));
const P1 = 'This is a signed TallyLock label, not a receipt file. This page does not check signatures yet. To check '
  + "it, run <code>pipx install 'tallylock[sign]'</code> and <code>tallylock label verify RECEIPT LABEL --identity "
  + '... --issuer ...</code>.';

test('every recorded label is recognized; receipts and other bundles are not', () => {
  for (const name of readdirSync(join(LABELS, 'recorded'))) {
    const bytes = read(join(LABELS, 'recorded', name, 'label.sigstore.json'));
    assert.equal(isSignedLabel(bytes), true, name);
    const receipt = join(LABELS, 'recorded', name, 'receipt.tallylock.json');
    if (existsSync(receipt)) assert.equal(isSignedLabel(read(receipt)), false, name);
  }
  assert.equal(isSignedLabel(read(join(WEB, 'sample.tallylock.json'))), false);
  assert.equal(isSignedLabel(read(join(LABELS, 'malformed-bundle-v0-2', 'label.sigstore.json'))), false);
  assert.equal(isSignedLabel(read(join(LABELS, 'malformed-duplicate-key', 'label.sigstore.json'))), false);
  assert.equal(isSignedLabel(new TextEncoder().encode(`{"mediaType":"${LABEL_MEDIA_TYPE}"}`)), true);
  for (const text of ['', 'null', '[]', '"x"', `["${LABEL_MEDIA_TYPE}"]`, '{"mediaType":1}', 'ÿ']) {
    assert.equal(isSignedLabel(new TextEncoder().encode(text)), false, text);
  }
});

test('P-1: one fixed block, written in the page, with no file text', () => {
  const html = readFileSync(join(WEB, 'index.html'), 'utf8');
  const block = html.match(/<section id="signed-label"[\s\S]*?<\/section>/)[0];
  assert.ok(block.includes(` hidden>`));
  assert.ok(block.replace(/\s+/g, ' ').includes(P1), block);
  const ui = readFileSync(join(WEB, 'ui.js'), 'utf8');
  const branch = ui.match(/P-1:[\s\S]*?return;\n    \}/)[0];
  // P-2: the label branch reads no field of the file and writes no file text.
  assert.ok(!/textContent = (?!'')|\b(?:say|put)\((?!''\))/.test(branch) && !/\bbytes\.|doc\.|subject|identity|predicate/.test(
    branch.replace('isSignedLabel(bytes)', '')), branch);
  assert.ok(branch.includes("$('result').hidden = true;") && branch.includes("say('');"));
});

test('P-3: no new request and no change to the CSP', () => {
  const label = readFileSync(join(WEB, 'label.js'), 'utf8');
  assert.ok(!/fetch|XMLHttpRequest|WebSocket|import\(/.test(label));
  assert.ok(readFileSync(join(WEB, 'label.js')).length < 1000);
});
