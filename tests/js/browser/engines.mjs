// The page in Chromium, Firefox and WebKit, and in WebKit as an iPhone and an iPad: layout, share
// links, comparison, offline copy, and the same verdict as Node for every shared receipt.
// Not part of the Node suite. Needs Playwright 1.57 and its three browsers:
//   cd tests/js && npm install --no-save playwright@1.57.0 && npx playwright install
//   node browser/engines.mjs [OUT_DIR] [chromium|firefox|webkit ...]
import assert from 'node:assert/strict';
import { mkdirSync, readFileSync, readdirSync, existsSync } from 'node:fs';
import { join, resolve } from 'node:path';
import * as playwright from 'playwright';
import { pageServer, hasty, SAVING, ROOT, HOME, PAGE } from './server.mjs';
import { makeFixtures, onShow, MADE, MOVED, GONE, BACK, ERRORS, METRICS, CUT, SAMPLE_CUT, BAD_TOKEN, SAMPLE_SAYS, allOf } from './fixtures.mjs';
import { verifyReceiptBytes } from '../../../web/verify/verify.js';
import { SAID, VERDICTS, NO_RECEIPT } from '../helpers/verdicts.mjs';

const OUT = resolve(process.argv[2] || 'engine-screenshots');
const ENGINES = process.argv.length > 3 ? process.argv.slice(3) : ['chromium', 'firefox', 'webkit'];
const SAMPLE_FILE = join(ROOT, 'web', 'verify', 'sample.tallylock.json');
const SAMPLE = readFileSync(SAMPLE_FILE);
const COMMIT = 'c'.repeat(40);
const RAW = 'https://raw.githubusercontent.com';
// The two block servers of the vector whose recorded header contradicts its proof.
const PROVIDERS = JSON.parse(readFileSync(join(ROOT, 'tests', 'vectors', 'receipt-file', 'proofs-ots-wrong-recorded-header-online', 'replies.json'), 'utf8'));
const sizes = await makeFixtures();
console.log('fixtures', JSON.stringify(sizes));
mkdirSync(OUT, { recursive: true });

const RECEIPTS = ['receipt-file', 'claims'].flatMap((family) => readdirSync(join(ROOT, 'tests', 'vectors', family))
  .map((name) => join(ROOT, 'tests', 'vectors', family, name, 'receipt.tallylock.json')).filter(existsSync));
const want = [];
for (const file of RECEIPTS) want.push(onShow(await verifyReceiptBytes(new Uint8Array(readFileSync(file)))));

const devices = playwright.devices;
// The page is dark, also for a reader whose system is light. Light with more contrast gives the light one.
const LIGHT = { contrast: 'more' };
const VIEWS = {
  chromium: [['320', { viewport: { width: 320, height: 800 } }], ['1440-dark', { viewport: { width: 1440, height: 900 }, colorScheme: 'dark' }],
    ['640-light', { viewport: { width: 640, height: 450 }, ...LIGHT }], ['1024-forced', { viewport: { width: 1024, height: 768 }, forcedColors: 'active' }]],
  firefox: [['320-dark', { viewport: { width: 320, height: 800 }, colorScheme: 'dark' }], ['1024-light', { viewport: { width: 1024, height: 768 }, ...LIGHT }]],
  webkit: [['1280-light', { viewport: { width: 1280, height: 800 }, ...LIGHT }],
    ['iphone-se-light', { ...devices['iPhone SE'], ...LIGHT }], ['iphone-dark', { ...devices['iPhone 15'], colorScheme: 'dark' }],
    ['iphone-landscape', { ...devices['iPhone 15 landscape'] }], ['ipad', { ...devices['iPad (gen 7)'] }],
    ['ipad-pro-landscape-dark', { ...devices['iPad Pro 11 landscape'], colorScheme: 'dark' }]],
};

// Everything on the page fits its width, every control is a 44 by 44 target with 16 px text, and no heading is
// so large that a word breaks in the middle, except for the largest text on the smallest phone.
async function layout(page, name) {
  const got = await page.evaluate(() => {
    const seen = (e) => e.getClientRects().length > 0;
    const width = document.documentElement.clientWidth;
    const inWrap = (e) => e.closest('.table-wrap') !== null;
    // Of file text every letter must fit. Only a space at the end of a line may hang over the edge.
    const letterPast = (t) => [...t.data.matchAll(/\S/g)].some(({ index: i }) => {
      const r = document.createRange();
      r.setStart(t, i);
      r.setEnd(t, i + 1);
      return [...r.getClientRects()].some((x) => x.width > 0 && x.right > width + 0.5);
    });
    const past = (e) => e.getBoundingClientRect().right > width + 0.5 && (e.tagName !== 'BDI' || letterPast(e.firstChild));
    // A button inside a sentence reaches past its box through ::after, so that it is large enough for a finger.
    const target = (e) => {
      const [{ width: w, height: h }, more] = [e.getBoundingClientRect(), getComputedStyle(e, '::after')];
      return { width: w, height: more.position === 'absolute' ? h - parseFloat(more.top) - parseFloat(more.bottom) : h };
    };
    return {
      hidden: [...document.querySelectorAll('[hidden]')].filter(seen).map((e) => e.id || e.tagName),
      scroll: document.documentElement.scrollWidth - width,
      out: [...document.querySelectorAll('main *')].filter((e) => seen(e) && !inWrap(e) && past(e)).map((e) => e.id || e.tagName),
      small: [...document.querySelectorAll('button, input:not([type=file]), summary, .brand a, #from a')].filter(seen).map((e) => [e.id || e.textContent, target(e)])
        .filter(([, r]) => r.width < 44 || r.height < 44).map(([id, r]) => `${id} ${r.width}x${r.height}`),
      broken: [...document.querySelectorAll('h1, h2, h3')].filter(seen).filter((e) => {
        e.style.setProperty('overflow-wrap', 'normal');
        const broken = e.scrollWidth > e.clientWidth + 1;
        e.style.removeProperty('overflow-wrap');
        return broken;
      }).map((e) => e.textContent),
      largest: width < 390 && parseFloat(getComputedStyle(document.documentElement).fontSize) > 40,
      text: [...document.querySelectorAll('input:not([type=file])')].filter(seen).map((e) => parseFloat(getComputedStyle(e).fontSize)),
    };
  });
  assert.deepEqual(got.hidden, [], `${name}: hidden parts on show`);
  assert.equal(got.scroll, 0, `${name}: sideways scroll ${got.scroll}`);
  assert.deepEqual(got.out, [], `${name}: past the edge`);
  assert.deepEqual(got.small, [], `${name}: small targets`);
  if (!got.largest) assert.deepEqual(got.broken, [], `${name}: words broken in a heading`);
  assert.ok(got.text.every((n) => n >= 16), `${name}: ${got.text}`);
}

const text = async (page, sel) => (await page.locator(sel).innerText()).replace(/\s+/g, ' ').trim();
const verdict = async (page) => text(page, '#result-title');
// The same for a part that can stand in the closed fold, and the fold itself.
const inside = (page, sel) => page.locator(sel).evaluate((e) => e.textContent.replace(/\s+/g, ' ').trim());
const unfold = (page) => page.evaluate(() => { document.getElementById('every').open = true; });
// A file is on show. A page that a link opened says no more about it than its answer.
const onPage = (page, name) => page.waitForFunction((n) => !document.getElementById('result').hidden && document.getElementById('file-name').textContent.includes(n), name, { timeout: 20000 });
// The buttons and fields that are off, in the order of the page. Before the code runs that is each of them.
const off = (page) => page.locator('button:disabled, input:disabled').evaluateAll((all) => all.map((e) => e.id).join(' '));
const ALL = 'pick sample tamper link open pick-base use-base pick-cand use-cand';
const checked = (page, words = 'Checked') => page.waitForFunction((w) => document.getElementById('status').textContent.startsWith(w), words, { timeout: 20000 });
const compared = (page) => page.waitForFunction(() => !document.getElementById('comparison').hidden && document.getElementById('comparison-title').textContent !== 'Comparing…', null, { timeout: 60000 });

async function run(engine) {
  const server = await pageServer().start();
  const browser = await playwright[engine].launch();
  // Playwright cannot set a dark theme in Firefox, so a second Firefox starts with one.
  const dark = engine === 'firefox' ? await playwright.firefox.launch({ firefoxUserPrefs: { 'layout.css.prefers-color-scheme.content-override': 0 } }) : browser;
  const requests = [];
  const problems = [];
  const asked = {};
  const watch = (tab) => {
    tab.on('request', (r) => requests.push([r.url(), r.headers()]));
    tab.on('pageerror', (e) => problems.push(String(e)));
    tab.on('console', (m) => { if (m.type() === 'error') problems.push(m.text()); });
    tab.on('dialog', (d) => { problems.push(`dialog ${d.message()}`); d.dismiss(); });
    return tab;
  };
  // Playwright's Firefox can lose a visit, or the end of its loading, when it starts right after its tab was made. Then goto()
  // waits for ever, although the page is there. With a pause it lost none of 160.
  const tab = async (context) => {
    const page = watch(await context.newPage());
    if (engine === 'firefox') await page.waitForTimeout(300);
    return page;
  };
  const open = async (view = {}, hash = '') => {
    const context = await (view.colorScheme === 'dark' ? dark : browser).newContext(view);
    // The stand-in for GitHub: made files, the sample, and nothing else. Only where a test uses a link:
    // Playwright's Firefox leaves a worker's requests hanging while a route is set.
    if (hash !== '') await context.route(/^https:/, (route) => {
      const url = route.request().url();
      const name = new URL(url).pathname.split('/').pop();
      const headers = { 'access-control-allow-origin': '*', 'content-type': 'text/plain; charset=utf-8' };
      if (Object.hasOwn(PROVIDERS, url)) return route.fulfill({ status: 200, headers, body: PROVIDERS[url][0].body });
      if (name === 'slow.json') return undefined;
      // The file host refuses this one, and the API has it: no pause, no word about one.
      if (name === 'refused.json') {
        const api = url === `https://api.github.com/repos/${link(name).split('/').slice(0, 2).join('/')}/contents/${name}?ref=${link(name).split('/')[2]}`;
        (asked.refused ??= []).push(new URL(url).host);
        return api ? route.fulfill({ status: 200, headers, body: Buffer.from(SAMPLE) }) : route.fulfill({ status: 429, headers, body: '<b>no</b>' });
      }
      if (name === 'busy.json' || name === 'moody.json') {
        asked[name] = (asked[name] ?? 0) + 1;
        return name === 'moody.json' && asked[name] === 3 ? route.fulfill({ status: 200, headers, body: Buffer.from(SAMPLE) }) : route.fulfill({ status: 429, headers, body: '<b>no</b>' });
      }
      const file = name === 'sample.json' ? SAMPLE : name === 'tampered.json' ? tampered : existsSync(join(MADE, name)) ? readFileSync(join(MADE, name)) : null;
      return file === null ? route.fulfill({ status: 404, headers, body: '<b>no</b>' }) : route.fulfill({ status: 200, headers, body: Buffer.from(file) });
    });
    const page = await tab(context);
    await page.goto(server.url() + hash);
    return page;
  };
  const { tamperOneByte } = await import('../../../web/verify/tamper.js');
  const tampered = tamperOneByte(SAMPLE).bytes;

  // Every shared receipt gives Node's verdict, checked in the worker.
  let page = await open();
  await page.waitForFunction(() => document.getElementById('status').textContent === '');
  assert.equal(page.workers().length, 1, 'the check runs in a worker');
  for (const [i, file] of RECEIPTS.entries()) {
    await page.locator('#status').evaluate((e) => { e.textContent = ''; });
    await page.setInputFiles('#file', file);
    await checked(page).catch(async (e) => { throw new Error(`${file}: ${await text(page, '#status')} | ${await verdict(page)}`, { cause: e }); });
    const got = await page.evaluate(() => [document.getElementById('result-title').textContent, document.querySelector('#row-integrity span').textContent,
      [...document.querySelectorAll('#row-time p')].map((e) => e.textContent)]);
    assert.deepEqual(got, want[i], file);
  }
  assert.equal(page.workers().length, 1, 'and the page did not give the worker up');
  console.log(`${engine}: ${RECEIPTS.length} receipts give Node's verdict`);
  await page.context().close();

  for (const [name, view] of VIEWS[engine]) {
    page = await open(view);
    assert.equal(await page.evaluate(() => matchMedia('(prefers-color-scheme: dark)').matches), view.colorScheme === 'dark', `${name}: theme`);
    if (view.forcedColors) assert.equal(await page.evaluate(() => matchMedia('(forced-colors: active)').matches), true);
    else assert.equal(await page.evaluate(() => getComputedStyle(document.body).backgroundColor), view.contrast ? 'rgb(255, 255, 255)' : 'rgb(0, 0, 0)', name);
    await layout(page, `${name} start`);
    await page.click('#sample');
    await checked(page);
    assert.equal(await verdict(page), SAMPLE_SAYS);
    assert.equal(await page.evaluate(() => document.activeElement.id), 'result-title');
    // The answer, the number, what it is and what the file does not show: on the first two screens of a phone.
    const [end, screen] = await page.evaluate(() => [document.getElementById('limits').getBoundingClientRect().bottom - document.getElementById('result-title').getBoundingClientRect().top, innerHeight]);
    console.log(`${engine} ${name}: the answer ends after ${(end / screen).toFixed(2)} screens`);
    if (view.isMobile && view.viewport.width >= 390) assert.ok(end < 2 * screen, `${name}: ${end} of ${screen}`);
    await layout(page, `${name} answer`);
    await page.screenshot({ path: join(OUT, `${engine}-${name}-answer.png`), fullPage: true });
    assert.equal(await page.isVisible('#row-integrity'), false, 'every detail is in a closed fold');
    await unfold(page);
    assert.deepEqual(await page.locator('#every .rows > .row:not([hidden]) > dt').allInnerTexts(), ['Integrity', 'Completeness', 'Claim', 'Label supplied by the file, not checked', 'Time (RFC 3161)', 'Bitcoin']);
    assert.ok((await page.locator('#row-label').innerText()).includes(VERDICTS.label));
    await layout(page, `${name} sample`);
    await page.screenshot({ path: join(OUT, `${engine}-${name}-sample.png`), fullPage: true });
    await page.click('#tamper');
    await page.waitForSelector('#back');
    assert.deepEqual([await verdict(page), await page.getAttribute('#result-title', 'class')], ['You changed a copy, and this page noticed.', '']);
    await layout(page, `${name} tampered`);
    await page.locator('#result').screenshot({ path: join(OUT, `${engine}-${name}-changed.png`) });
    await page.click('#back');
    assert.deepEqual([await verdict(page), await page.locator('#back').count(), await page.isEnabled('#tamper')], [SAMPLE_SAYS, 0, true]);
    // A lock is no broken receipt.
    await page.setInputFiles('#file', { name: 'only-a-lock.json', mimeType: 'application/json', buffer: Buffer.from(NO_RECEIPT.files[0].text) });
    await page.waitForFunction(() => document.getElementById('file-name').textContent.includes('only-a-lock'));
    assert.deepEqual([await verdict(page), await page.getAttribute('#result-title', 'class')], [`${NO_RECEIPT.sentence}.`, 'state-warn']);
    assert.ok((await inside(page, '#row-integrity')).endsWith(NO_RECEIPT.writes_one));
    await layout(page, `${name} no receipt`);
    await page.locator('#result').screenshot({ path: join(OUT, `${engine}-${name}-no-receipt.png`) });
    // A forged timestamp beside a good one: the heading says it, here and in a comparison, and its row names it first.
    await page.setInputFiles('#file', join(MADE, 'bad-token.json'));
    await page.waitForFunction(() => document.getElementById('file-name').textContent.includes('bad-token'));
    await unfold(page);
    assert.deepEqual((await page.locator('#row-time p').allInnerTexts()).slice(0, 3), BAD_TOKEN);
    assert.equal(await page.locator('#row-time p').first().getAttribute('class'), 'state-warn');
    assert.deepEqual([await verdict(page), await page.getAttribute('#result-title', 'class')], [SAID.timestamp, 'state-bad']);
    await page.setInputFiles('#file-base', join(MADE, 'bad-token.json'));
    await page.setInputFiles('#file-cand', SAMPLE_FILE);
    await compared(page);
    assert.deepEqual([await text(page, '#comparison-title'), await text(page, '#state-base')], ['Not compared', `${SAID.timestamp} ${SAMPLE_CUT} File: bad-token.json (${sizes['bad-token.json']} bytes)`]);
    await layout(page, `${name} bad timestamp`);
    await page.screenshot({ path: join(OUT, `${engine}-${name}-bad-timestamp.png`), fullPage: true });
    await page.setInputFiles('#file-base', join(MADE, 'baseline.json'));
    await page.setInputFiles('#file-cand', join(MADE, 'worse.json'));
    await compared(page);
    assert.equal(await text(page, '#comparison-title'), 'Worse');
    assert.deepEqual(await page.locator('#moved li').allInnerTexts(), MOVED);
    assert.match(await text(page, '#moved'), /Other cases that passed less often: 12\s+The largest moves come first, and one case alone can also move by chance\.[^]*And 2 more\.$/);
    assert.equal(await page.locator('#moved img, #moved script, #moved b, #moved a').count(), 0);
    await layout(page, `${name} comparison`);
    await page.screenshot({ path: join(OUT, `${engine}-${name}-compare.png`), fullPage: true });
    // Cases that one side did not run: named as that, whichever side it is.
    await page.setInputFiles('#file-cand', join(MADE, 'gone.json'));
    await page.waitForFunction(() => document.getElementById('moved').textContent.includes('no result now'));
    assert.deepEqual(await page.locator('#moved li').allInnerTexts(), GONE);
    assert.ok((await text(page, '#claims')).includes('3 cases have no result now. Were they taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it.'));
    await layout(page, `${name} cases that were not run`);
    await page.locator('#comparison').screenshot({ path: join(OUT, `${engine}-${name}-not-run.png`) });
    await page.setInputFiles('#file-base', join(MADE, 'gone.json'));
    await page.setInputFiles('#file-cand', join(MADE, 'baseline.json'));
    await page.waitForFunction(() => document.getElementById('moved').textContent.includes('without a result before'));
    assert.deepEqual(await page.locator('#moved h3, #moved li').allInnerTexts(), BACK);
    await layout(page, `${name} cases that ran for the first time`);
    // An eval that got no answer: the warning stands between the heading and the numbers.
    await page.setInputFiles('#file-base', join(MADE, 'baseline.json'));
    await page.setInputFiles('#file-cand', join(MADE, 'errors.json'));
    await page.waitForFunction(() => document.getElementById('moved').textContent.includes('only errors or no result now'));
    assert.deepEqual([await text(page, '#comparison-title'), await page.getAttribute('#comparison-title', 'class')], ['Worse, but many results are errors', 'state-bad']);
    // These plans name no commit.
    assert.deepEqual((await page.locator('#comparison-files p').allTextContents()).map((line) => line.split('.')[0]), ['Before: no checked time', 'Now: no checked time']);
    assert.deepEqual(await page.locator('#comparison-warnings p').allTextContents(), [ERRORS, CUT]);
    assert.ok(await page.evaluate(() => { const [title, warning, claims] = ['comparison-title', 'comparison-warnings', 'claims'].map((i) => document.getElementById(i).getBoundingClientRect()); return title.bottom <= warning.top && warning.height > 0 && warning.bottom <= claims.top; }));
    await layout(page, `${name} errors`);
    await page.locator('#comparison').screenshot({ path: join(OUT, `${engine}-${name}-errors.png`) });
    // Metrics that are not the same on both sides.
    await page.setInputFiles('#file-base', join(MADE, 'strict.json'));
    await page.setInputFiles('#file-cand', join(MADE, 'easy.json'));
    await page.waitForFunction(() => document.getElementById('comparison-title').textContent.includes('metrics differ'));
    assert.deepEqual([await text(page, '#comparison-title'), await page.getAttribute('#comparison-title', 'class')], ['Better, but the DeepEval metrics differ', 'state-warn']);
    assert.deepEqual(await page.locator('#comparison-warnings p').allTextContents(), [METRICS, CUT]);
    assert.equal(await page.locator('#comparison-warnings b').count(), 0);
    await layout(page, `${name} metrics`);
    await page.locator('#comparison').screenshot({ path: join(OUT, `${engine}-${name}-metrics.png`) });
    // Text at 200%: the root size doubles, as when a reader sets larger text.
    await page.addStyleTag({ content: '' }).catch(() => {});
    await page.evaluate(() => { document.documentElement.style.setProperty('font-size', '32px', 'important'); });
    await layout(page, `${name} text at 200%`);
    // The largest text size of an iPhone.
    await page.evaluate(() => { document.documentElement.style.setProperty('font-size', '53px', 'important'); });
    await layout(page, `${name} root 53px`);
    await page.evaluate(() => { document.documentElement.style.setProperty('font-size', '32px', 'important'); });
    // Firefox draws no picture higher than 32,767 pixels, so this one may end before the page does.
    const high = await page.evaluate(() => document.documentElement.scrollHeight);
    await page.screenshot({ path: join(OUT, `${engine}-${name}-200.png`), fullPage: true, clip: { x: 0, y: 0, width: view.viewport.width, height: Math.min(high, 32000 / (view.deviceScaleFactor ?? 1)) } });
    await page.context().close();
  }
  console.log(`${engine}: layout holds in ${VIEWS[engine].length} views`);
  assert.deepEqual(problems.filter((p) => !/Content.Security.Policy|content security/i.test(p)), []);
  problems.length = 0;

  // S-3: links.
  const link = (path) => `octo/evals/${COMMIT}/${path}`;
  requests.length = 0;
  page = await open({}, `#gh=${link('r/sample.json')}`);
  await onPage(page, 'r/sample.json');
  assert.equal(await verdict(page), SAMPLE_SAYS);
  // The answer stands first, at the top of the screen, and the form below it.
  const tops = (...ids) => page.evaluate((all) => all.map((id) => document.getElementById(id).getBoundingClientRect().top + scrollY), ids);
  const [answer, form, below] = await tops('result', 'drop', 'compare');
  assert.ok(answer < 200 && answer < form && form < below, `${answer} ${form} ${below}`);
  assert.deepEqual([await text(page, '#status'), await page.evaluate(() => document.activeElement.id)], ['', 'result-title']);
  assert.equal(await inside(page, '#file-name'), `File: r/sample.json at commit ${COMMIT} (${SAMPLE.length} bytes)`);
  assert.equal(await inside(page, '#source-note'), 'Loaded from GitHub, addressed through octo/evals. This does not show that octo published it.');
  assert.equal(await text(page, '#from'), 'Opened from the address octo/evals on GitHub.');
  assert.equal(await page.getAttribute('#from a', 'href'), `https://github.com/octo/evals/blob/${COMMIT}/r/sample.json`);
  const outside = requests.filter(([u]) => new URL(u).origin !== new URL(server.url()).origin);
  assert.deepEqual(outside.map(([u]) => u), [`${RAW}/${link('r/sample.json')}`]);
  for (const h of ['cookie', 'referer', 'authorization']) assert.equal(outside[0][1][h], undefined, h);
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('tampered.json')}`);
  await onPage(page, 'tampered');
  assert.equal(await verdict(page), `${VERDICTS.broken.edited.opening}.`);
  // The address of the file on GitHub, from the field.
  await page.fill('#link', `https://github.com/octo/evals/blob/${COMMIT}/r/sample.json#L1`);
  await page.click('#open');
  await onPage(page, 'r/sample.json');
  assert.deepEqual([await verdict(page), await page.evaluate(() => location.hash)], [SAMPLE_SAYS, `#gh=${link('r/sample.json')}`]);
  await page.fill('#link', 'https://github.com/octo/evals/blob/main/r/sample.json');
  await page.click('#open');
  // The answer to a wrong link stands right below the field, on the screen.
  await page.waitForFunction(() => document.getElementById('wrong').textContent.startsWith('That link has a branch, a tag or a short commit where this page needs the full commit.'));
  const [low, field, high] = await page.evaluate(() => ['open', 'wrong', 'wrong'].map((id, i) => document.getElementById(id).getBoundingClientRect()[i < 2 ? ['bottom', 'top'][i] : 'bottom']));
  assert.ok(low <= field && field - low < 40 && high <= await page.evaluate(() => innerHeight), `${low} ${field} ${high}`);
  await layout(page, 'a wrong link');
  for (const bad of [`#gh=${link('../x.json')}`, `#gh=${link('a%2fx.json')}`, '#gh=<img src=x onerror=alert(1)>', '#x']) {
    const before = requests.length;
    await page.evaluate((h) => { location.hash = h; }, bad);
    await checked(page, 'This is not a valid share link');
    assert.equal(await page.isHidden('#result'), true, bad);
    assert.equal(requests.length, before, bad);
  }
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('none.json')}`);
  await checked(page, 'This page could not check the linked file: GitHub has no public file');
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('over.json')}`);
  await checked(page, 'This page could not check the linked file: The file is larger than 16 MB');
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('same.json')}&base=${link('baseline.json')}`);
  await compared(page);
  assert.equal(await text(page, '#comparison-title'), 'No clear change');
  assert.ok(!(await text(page, '#comparison-notes')).includes('new and passed'));
  const [first, second, third] = await tops('comparison', 'compare', 'drop');
  assert.ok(first < 200 && first < second && second < third, `${first} ${second} ${third}`);
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('grown.json')}&base=${link('baseline.json')}`);
  await page.waitForFunction(() => document.getElementById('comparison-notes').textContent.includes('new and passed'));
  assert.equal(await text(page, '#comparison-title'), 'No clear change');
  assert.match(await text(page, '#comparison-notes'), /with 24 cases each\. 2 cases are new and passed 0 of 6 times now\. The baseline does not have them, so they were not compared, and the numbers here are those of the other 24 cases\./);
  assert.equal(await text(page, '#moved'), 'No case broke. All 24 cases passed all 3 runs before and all 3 runs now.');
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('slow.json')}`);
  await page.click('#stop');
  await checked(page, 'This page could not check the linked file: you stopped the download.');
  assert.deepEqual([await page.isHidden('#stop'), await page.evaluate(() => document.activeElement.id)], [true, 'pick']);
  // GitHub refuses for a moment: the page says that it waits, asks again and shows the file. Stop ends a pause too.
  const waits = (seconds) => page.waitForFunction((n) => document.getElementById('status').textContent === `GitHub did not give the file yet. This page asks again in ${n} seconds…`, seconds);
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('moody.json')}`);
  await waits(2);
  assert.equal(await page.isVisible('#stop'), true);
  await onPage(page, 'moody.json');
  assert.deepEqual([asked['moody.json'], await verdict(page), await text(page, '#status')], [3, SAMPLE_SAYS, '']);
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('refused.json')}`);
  await onPage(page, 'refused.json');
  assert.deepEqual([asked.refused, await verdict(page), await text(page, '#status')], [['raw.githubusercontent.com', 'api.github.com'], SAMPLE_SAYS, '']);
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('busy.json')}`);
  await waits(6);
  await page.click('#stop');
  await checked(page, 'This page could not check the linked file: you stopped the download.');
  assert.equal(asked['busy.json'], 3);
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('r/busy.json')}`);
  await checked(page, 'This page could not check the linked file: GitHub is limiting requests from your network. Try again later.');
  assert.equal(asked['busy.json'], 7);
  // The same with a comparison link: its sides say what became of the files, and no line about waiting stays.
  const sides = (words, ...which) => page.waitForFunction(([w, ids]) => document.getElementById('status').textContent === '' && ids.every((id) => document.getElementById(id).textContent === w), [`This page could not check the file: ${words}`, which.map((s) => `state-${s}`)]);
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('busy.json')}&base=${link('r/busy.json')}`);
  await waits(2);
  await page.click('#stop');
  await sides('you stopped the download.', 'base', 'cand');
  assert.deepEqual([await page.isHidden('#stop'), await page.isHidden('#comparison'), asked['busy.json']], [true, true, 11]);
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('busy.json')}&base=${link('baseline.json')}`);
  await waits(6);
  await sides('GitHub is limiting requests from your network. Try again later.', 'cand');
  assert.deepEqual([await page.isHidden('#stop'), await page.isHidden('#comparison'), (await text(page, '#state-base')).includes('baseline.json'), asked['busy.json']], [true, true, true, 15]);
  // The browser writes its own line about each refusal.
  problems.splice(0, problems.length, ...problems.filter((p) => !/429/.test(p)));
  // Two servers whose blocks contradict a proof: the good heading goes.
  await page.evaluate((h) => { location.hash = h; }, `#gh=${link('wrong-online.json')}`);
  await onPage(page, 'wrong-online');
  assert.equal(await page.getAttribute('#result-title', 'class'), '');
  await page.click('#online');
  await checked(page, `Online check done. ${SAID.timestamp}`);
  assert.deepEqual([await verdict(page), await page.getAttribute('#result-title', 'class')], [SAID.timestamp, 'state-bad']);
  await page.context().close();
  console.log(`${engine}: share links, Stop and the online check`);

  // I-6: a large receipt, with the page answering while it is checked.
  page = await open();
  await page.evaluate(() => {
    window.longest = 0;
    let last = performance.now();
    setInterval(() => { const now = performance.now(); window.longest = Math.max(window.longest, now - last); last = now; }, 20);
    window.bars = new Set();
    new MutationObserver(() => window.bars.add(document.getElementById('progress').value)).observe(document.getElementById('progress'), { attributes: true });
  });
  const start = Date.now();
  await page.setInputFiles('#file', join(MADE, 'large.json'));
  await checked(page);
  const took = Date.now() - start;
  const { longest, bars } = await page.evaluate(() => ({ longest: window.longest, bars: window.bars.size }));
  assert.equal(await verdict(page), allOf(100));
  assert.ok(longest < 500, `the page stood still for ${longest} ms`);
  assert.ok(bars > 5, `${bars} progress steps`);
  await page.setInputFiles('#file', join(MADE, 'over.json'));
  await page.waitForFunction(() => document.getElementById('file-name').textContent.includes('over.json'));
  assert.equal(await verdict(page), 'This page cannot check this file.');
  console.log(`${engine}: ${sizes['large.json']} bytes in ${took} ms, longest pause ${Math.round(longest)} ms`);
  // A .zip from GitHub, unpacked by the browser itself.
  await page.setInputFiles('#file', join(MADE, 'from-github.zip'));
  await onPage(page, 'tallylock-release-de3de50a');
  assert.deepEqual([await verdict(page), await inside(page, '#source-note')], [SAMPLE_SAYS, 'Unpacked from from-github.zip, which holds 1 other file that was not opened.']);
  assert.equal(await text(page, '#from'), await inside(page, '#source-note'));
  // A hostile one, with very long lists: the page shows their start and stays quick.
  await page.evaluate(() => { document.getElementById('status').textContent = ''; window.longest = 0; });
  await page.setInputFiles('#file', join(MADE, 'crowd.json'));
  await checked(page);
  const crowd = await page.evaluate(async () => {
    await new Promise((r) => { requestAnimationFrame(() => setTimeout(r, 300)); });
    return { longest: window.longest, facts: document.querySelectorAll('#facts > div').length, rows: document.querySelectorAll('#attempts tbody tr').length,
      names: [...document.querySelectorAll('#facts dt')].map((e) => e.textContent) };
  });
  assert.ok(crowd.longest < 1000, `the page stood still for ${crowd.longest} ms`);
  assert.deepEqual([crowd.facts < 230, crowd.rows, crowd.names.includes('__proto__'), crowd.names.includes('More fields')], [true, 201, true, true]);
  // Letters written from right to left stay inside their own part of the line.
  await page.setInputFiles('#file', { name: '\u05d0\u05d1\u05d2 7', mimeType: 'application/json', buffer: Buffer.from('{}') });
  await page.waitForFunction(() => document.getElementById('file-name').textContent.includes('\u05d0'));
  const parts = await page.evaluate(() => [...document.getElementById('file-name').childNodes].map((n) => { const r = document.createRange(); r.selectNodeContents(n); const { left, right } = r.getBoundingClientRect(); return [left, right]; }));
  assert.equal(parts.length, 3);
  assert.ok(parts[0][1] <= parts[1][0] + 1 && parts[1][1] <= parts[2][0] + 1, JSON.stringify(parts));
  await page.context().close();
  console.log(`${engine}: ${sizes['crowd.json']} bytes of long lists, longest pause ${Math.round(crowd.longest)} ms`);

  // Playwright's Firefox loses most pages that go through the service worker in a tab that was there before: it answers
  // no question about them any more, while the page itself runs on. In a new tab it does not, so every visit gets one.
  const visit = async (address) => {
    const last = page;
    page = await tab(last.context());
    await last.close();
    await page.goto(address);
  };
  // A part that still does not end is done again in Firefox, in a new context. A wrong answer is never asked for
  // twice, and other engines get one try.
  const part = async (what, steps) => {
    for (let i = 1; ; i++) {
      let timer;
      const late = new Promise((_, no) => { timer = setTimeout(() => no(Object.assign(new Error(`${engine}: ${what}: no end after 30 s`), { name: 'TimeoutError' })), 30000); });
      const work = steps();
      work.catch(() => {});
      try {
        return await Promise.race([work, late]);
      } catch (e) {
        if (e.name !== 'TimeoutError' || engine !== 'firefox' || i === 5) throw e;
        console.log(`${engine}: ${what}: try ${i} did not end`);
        page.context().close().catch(() => {});
        if (!server.server.listening) await server.start();
      } finally {
        clearTimeout(timer);
      }
    }
  };

  // I-5: offline. The second visit has no server to reach.
  const active = await part('offline copy', async () => {
    page = await open();
    const active = await page.evaluate(async () => {
      if (!navigator.serviceWorker) return false;
      await navigator.serviceWorker.ready;
      return true;
    });
    if (active) {
      const saved = await page.evaluate(async () => {
        const names = await caches.keys();
        return Promise.all(names.map(async (n) => [n, (await (await caches.open(n)).keys()).map((r) => new URL(r.url).pathname)]));
      });
      assert.equal(saved.length, 1);
      assert.ok(saved[0][1].length > 20 && saved[0][1].every((p) => /\/saved\/[a-z0-9-]+\.(js|css|html)$/.test(p)), JSON.stringify(saved));
      // Online, a visit uses the server's files and never the copy.
      server.requests.length = 0;
      await visit(server.url());
      await page.waitForFunction(() => document.getElementById('status').textContent === '');
      assert.ok(server.requests.includes(`GET ${HOME}verify.js`) && server.requests.includes(`GET ${HOME}`));
      assert.equal(await page.isHidden('#offline'), true);
      await server.stop();
      await visit(server.url()).catch((e) => { throw new Error(`offline visit: ${e.message}`); });
      await page.waitForFunction(() => document.getElementById('status').textContent === '');
      assert.match(page.url(), /\/saved\/[0-9a-f]{12}\/$/);
      assert.match(await text(page, '#offline'), /^You are offline\. This is the saved copy of this page, version [0-9a-f]{12}\./);
      assert.deepEqual(await page.locator('.brand a').evaluateAll((links) => links.map((a) => a.href)), ['https://triplepasslabs.com/', 'https://triplepasslabs.com/tallylock/']);
      // The same page under its file name goes to the address that says so.
      const copy = page.url();
      await visit(`${copy}index.html`);
      await page.waitForFunction(() => document.getElementById('status').textContent === '');
      assert.deepEqual([page.url(), await page.isVisible('#offline')], [copy, true]);
      await page.setInputFiles('#file', SAMPLE_FILE);
      await checked(page);
      assert.equal(await verdict(page), SAMPLE_SAYS);
      await page.screenshot({ path: join(OUT, `${engine}-offline.png`) });
      await page.click('#sample');
      await checked(page, 'This page could not check the sample');
      const after = await page.evaluate(async () => (await Promise.all((await caches.keys()).map(async (n) => (await (await caches.open(n)).keys()).map((r) => r.url)))).flat());
      assert.ok(!after.some((u) => u.includes('sample') || u.includes('receipt')), 'no receipt in the cache');
      await server.start();
      await visit(copy);
      await page.waitForFunction(() => document.getElementById('status').textContent === '');
      assert.equal(new URL(page.url()).pathname, HOME, 'back online, back to the current page');
      console.log(`${engine}: offline copy`);
    } else console.log(`${engine}: no service worker here, so the offline copy was not tested`);
    await page.context().close();
    return active;
  });

  // Steps that hang: a save that gets no answer, a checking worker that starts and then says nothing, one
  // that never arrives, and a server that takes a visit and never answers it. The page must go on.
  const works = async (p) => {
    await p.setInputFiles('#file', SAMPLE_FILE);
    await checked(p);
    assert.equal(await verdict(p), SAMPLE_SAYS);
  };
  await part('steps that hang', async () => {
    Object.assign(server.edit, hasty({ 'worker.js': `self.postMessage({ ready: '${PAGE}' });` }));
    server.hold(SAVING);
    page = await open();
    await works(page);
    // The page's own requests still get through beside the stuck one.
    await page.click('#sample');
    await checked(page, 'Checked the sample');
    if (active) {
      // The save is given up, and nothing half-done is left in charge.
      await page.waitForFunction(async () => (await navigator.serviceWorker.getRegistration()) === undefined, null, { timeout: 15000, polling: 200 });
      server.hold((name) => name === 'worker.js');
      await page.reload({ waitUntil: 'domcontentloaded' });
      await works(page);
      server.hold(() => false);
      delete server.edit['worker.js'];
      // The list in sw.js holds the real files, so the page goes back to them for a save that ends well.
      delete server.edit['check.js'];
      await page.reload({ waitUntil: 'domcontentloaded' });
      await page.evaluate(() => navigator.serviceWorker.ready);
      server.hold((name) => name === '');
      await visit(server.url());
      assert.match(page.url(), /\/saved\/[0-9a-f]{12}\/$/);
      await works(page);
      assert.equal(await page.isVisible('#offline'), true);
    }
    server.hold(() => false);
    for (const name of Object.keys(server.edit)) delete server.edit[name];
    await page.context().close();
  });
  console.log(`${engine}: steps that hang`);

  // Files of two versions. The other one differs only in its stamp, so it would check a file just as well.
  const other = (name) => readFileSync(join(ROOT, 'web', 'verify', name), 'utf8').replaceAll(PAGE, 'P_00000000');
  const TWO = 'This page got files from two versions, so it checks nothing. Reload the page.';
  const serve = (edit = {}) => {
    for (const name of Object.keys(server.edit)) delete server.edit[name];
    Object.assign(server.edit, edit);
  };
  // No code of the page runs: every button is off, the first line stays, and after five seconds the top says it too.
  const stands = async (name) => {
    await page.locator('#late').waitFor({ state: 'visible', timeout: 10000 });
    assert.equal(await text(page, '#late'), 'This page has not started yet, so its buttons do nothing. If this line stays, reload the page. Some of its files may be missing, damaged or from another version.');
    assert.deepEqual([await text(page, '#status'), await off(page)], ['The code of this page has not started. If this line stays, reload the page.', ALL]);
    await page.screenshot({ path: join(OUT, `${engine}-${name}.png`) });
  };
  let returning;
  await part('files of two versions', async () => {
    // One module is of the other version. Playwright's Firefox does not pass this error on.
    problems.length = 0;
    serve({ 'noise.js': other('noise.js') });
    page = await open();
    await stands('not-started');
    assert.ok(engine === 'firefox' || problems.some((p) => p.includes(PAGE)), problems.join('\n'));
    // Only index.html is: the code runs and says so.
    serve({ '': other('index.html') });
    await page.goto(server.url());
    await checked(page, TWO);
    assert.deepEqual([await text(page, '#offline'), await page.locator('#late').count(), await off(page)], [TWO, 0, ALL]);
    await page.screenshot({ path: join(OUT, `${engine}-two-versions.png`) });
    // A worker that would answer, and one whose own files do not fit together: the page checks the file itself.
    for (const worker of ["self.postMessage({ ready: 'P_00000000' }); self.onmessage = ({ data: { id } }) => self.postMessage({ id, error: 'old' });", other('worker.js')]) {
      serve({ 'worker.js': worker });
      await page.goto(server.url());
      await works(page);
    }
    await page.context().close();
    // A browser that keeps scripts for hours comes back after a new version went online.
    const all = readdirSync(join(ROOT, 'web', 'verify')).filter((f) => /\.(js|html)$/.test(f) && f !== 'sw.js');
    server.age = 14400;
    serve(Object.fromEntries(all.map((f) => [f === 'index.html' ? '' : f, other(f)])));
    page = await open();
    await works(page);
    serve();
    server.requests.length = 0;
    const later = await tab(page.context());
    await later.goto(server.url());
    returning = server.requests.includes(`GET ${HOME}ui.js`) ? 'a visitor who comes back got every script anew' : 'a visitor who comes back with old scripts is told to reload';
    if (returning.endsWith('reload')) await checked(later, TWO);
    else await works(later);
    server.age = 0;
    await page.context().close();
  });
  console.log(`${engine}: files of two versions; ${returning}`);

  // One wrong number in the Unicode tables could change a verdict, so the page does not start with it.
  await part('a damaged table', async () => {
    problems.length = 0;
    serve({ 'casefold.js': readFileSync(join(ROOT, 'web', 'verify', 'casefold.js'), 'utf8').replace('65,26,1,32,', '65,26,1,31,') });
    page = await open();
    await stands('damaged');
    assert.ok(problems.some((p) => p.includes("This page's Unicode tables are damaged.")), problems.join('\n'));
    await page.context().close();
  });

  // A reload starts over, also with files that do not fit together. Without autocomplete="off", Firefox gives a button
  // the state that it had before. It does so here only when the page itself reloads, not with Playwright's reload().
  await part('a reload', async () => {
    const again = async () => {
      await page.evaluate(() => { document.body.id = 'before'; setTimeout(() => location.reload(), 0); });
      await page.waitForFunction(() => document.readyState === 'complete' && document.body.id !== 'before');
    };
    serve();
    page = await open({ serviceWorkers: 'block' });
    await works(page);
    assert.equal(await off(page), '');
    await again();
    assert.equal(await off(page), 'tamper use-base use-cand');
    serve({ 'noise.js': other('noise.js') });
    await again();
    assert.equal(await off(page), ALL);
    await page.context().close();
  });

  // Without JavaScript the page says what it needs. The two lines about a page that does not start stay away.
  await part('no JavaScript', async () => {
    serve();
    page = await open({ javaScriptEnabled: false, viewport: { width: 320, height: 800 } });
    await page.waitForTimeout(5500);
    assert.equal(await text(page, '#no-js'), 'This page needs JavaScript, because the check runs in your browser. Turn JavaScript on and reload the page, or run tallylock verify FILE in a terminal.');
    assert.deepEqual([await page.isVisible('#late'), await page.isVisible('#status'), await off(page)], [false, false, ALL]);
    await layout(page, `${engine} without JavaScript`);
    await page.screenshot({ path: join(OUT, `${engine}-no-javascript.png`), fullPage: true });
    await page.context().close();
  });
  console.log(`${engine}: a damaged table, a reload, no JavaScript`);

  // A slow line: one script is still on its way after five seconds. The box at the top goes away when the code starts.
  await part('a slow line', async () => {
    serve();
    server.hold((name) => name === 'claim.js');
    const context = await browser.newContext();
    page = await tab(context);
    await page.goto(server.url(), { waitUntil: 'commit' });
    await page.locator('#late').waitFor({ state: 'visible', timeout: 10000 });
    server.release();
    await page.waitForFunction(() => document.getElementById('status').textContent === '');
    assert.deepEqual([await page.locator('#late').count(), await off(page)], [0, 'tamper use-base use-cand']);
    await works(page);
    await context.close();
  });
  console.log(`${engine}: a slow line`);
  const strange = requests.map(([u]) => u).filter((u) => ![`http://127.0.0.1:${server.port}`, RAW, 'https://api.github.com'].includes(new URL(u).origin) && !Object.hasOwn(PROVIDERS, u));
  assert.deepEqual(strange, []);
  await browser.close();
  if (dark !== browser) await dark.close();
  await server.stop();
}

for (const engine of ENGINES) await run(engine);
console.log('all engines passed');
