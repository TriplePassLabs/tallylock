// 0.2 step 5, 8.3 and build step 4: drop a signed label on the page in a real browser.
// Not part of the Node suite. Needs Playwright and its Chromium:
//   cd tests/js && npm install --no-save playwright@1.57.0 && npx playwright install chromium
//   node browser/label_drop.mjs [OUT_DIR]
// It serves web/verify on 127.0.0.1, drops tests/vectors/label/prod-github-builder/label.sigstore.json at
// 320 and 1440 px in the dark look and in the light one, which needs a reader who asks for more contrast. It
// checks P-1 and P-2, counts requests, and writes four screenshots to OUT_DIR (default: ./label-screenshots).
import { createServer } from 'node:http';
import { mkdirSync, readFileSync, existsSync } from 'node:fs';
import { join, dirname, extname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const WEB = join(ROOT, 'web', 'verify');
const LABEL = join(ROOT, 'tests', 'vectors', 'label', 'prod-github-builder', 'label.sigstore.json');
const OUT = resolve(process.argv[2] || 'label-screenshots');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json' };
const P1 = "This is a signed TallyLock label, not a receipt file. This page does not check signatures yet. To check it, "
  + "run pipx install 'tallylock[sign]' and tallylock label verify RECEIPT LABEL --identity ... --issuer ....";

const server = createServer((req, res) => {
  const name = req.url === '/' ? 'index.html' : decodeURIComponent(req.url.slice(1).split('?')[0]);
  const file = join(WEB, name);
  if (!file.startsWith(WEB) || !existsSync(file)) { res.writeHead(404); res.end(); return; }
  res.writeHead(200, { 'content-type': TYPES[extname(file)] || 'application/octet-stream' });
  res.end(readFileSync(file));
});
await new Promise((ok) => server.listen(0, '127.0.0.1', ok));
const base = `http://127.0.0.1:${server.address().port}/`;
mkdirSync(OUT, { recursive: true });
const label = JSON.parse(readFileSync(LABEL, 'utf8'));
const cert = Buffer.from(label.verificationMaterial.certificate.rawBytes, 'base64').toString('latin1');
const forbidden = ['tallylock-action-demo', 'sigtest', 'token.actions.githubusercontent.com', 'receipt.tallylock.json',
  'tested by the builder', label.verificationMaterial.tlogEntries[0].logIndex];
assert.ok(cert.includes('tallylock-action-demo'));

const browser = await chromium.launch();
try {
  for (const width of [320, 1440]) {
    for (const theme of ['light', 'dark']) {
      const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: theme, contrast: theme === 'light' ? 'more' : null });
      const page = await context.newPage();
      const requests = [];
      page.on('request', (r) => requests.push(r.url()));
      await page.goto(base);
      // Since 0.3 a worker loads the page code too. Wait until nothing more is asked for.
      for (let n = -1; n !== requests.length;) {
        n = requests.length;
        await page.waitForTimeout(500);
      }
      const before = requests.length;
      await page.setInputFiles('#file', LABEL);
      await page.waitForSelector('#signed-label:not([hidden])');
      const text = (await page.innerText('body')).replace(/\s+/g, ' ');
      assert.ok(text.includes(P1), text);
      for (const word of forbidden) assert.ok(!text.includes(word), word);
      assert.equal(await page.isHidden('#result'), true);
      assert.equal(await page.innerText('#status'), '');
      assert.equal(requests.length, before, `requests after the drop: ${requests.slice(before)}`);
      assert.ok(requests.every((url) => url.startsWith(base)), requests.join(' '));
      await page.screenshot({ path: join(OUT, `label-${width}-${theme}.png`), fullPage: true });
      await context.close();
    }
  }
  console.log(`P-1 and P-2 hold at 320 and 1440 px in both themes; zero requests after the drop. Screenshots: ${OUT}`);
} finally {
  await browser.close();
  server.close();
}
