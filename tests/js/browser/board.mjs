// The page of a Receipts Board in Chromium, Firefox and WebKit, at four sizes: what a tap opens, links, buttons, Esc, no script, a
// high-contrast mode, paper, and that nothing sticks out or lies on something else. Not part of the Node suite. Needs Playwright, as engines.mjs does:
//   tallylock board REGISTRY --out SITE/NAME       (one or more boards next to each other)
//   node browser/board.mjs SITE [OUT_DIR] [chromium|firefox|webkit ...]
import { createServer } from 'node:http';
import { existsSync, mkdirSync, readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import * as playwright from 'playwright';

const SITE = resolve(process.argv[2]), OUT = resolve(process.argv[3] || 'board-screenshots');
const ENGINES = process.argv.length > 4 ? process.argv.slice(4) : ['chromium', 'firefox', 'webkit'];
const BOARDS = readdirSync(SITE).filter((name) => existsSync(join(SITE, name, 'index.html')));
const SIZES = [[320, 620], [390, 844], [834, 1112], [1440, 900]];
const KINDS = { html: 'text/html', json: 'application/json', woff2: 'font/woff2', svg: 'image/svg+xml' };
mkdirSync(OUT, { recursive: true });
let failed = BOARDS.length ? 0 : 1;

const server = createServer((request, answer) => {
  const path = decodeURIComponent(request.url.split(/[?#]/)[0]), file = join(SITE, path.endsWith('/') ? `${path}index.html` : path);
  if (!existsSync(file)) { answer.writeHead(404); answer.end(); return; }
  answer.writeHead(200, { 'content-type': KINDS[file.split('.').pop()] ?? 'text/plain' });
  answer.end(readFileSync(file));
});
await new Promise((done) => { server.listen(0, '127.0.0.1', done); });
const base = `http://127.0.0.1:${server.address().port}`;

// Runs in the page: what sticks out, what lies on something else, and what is too small for a finger.
const faults = () => {
  const wide = document.documentElement.clientWidth, found = new Set();
  const seen = (el) => el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden' && !el.closest('details:not([open]) > :not(summary)');
  if (document.documentElement.scrollWidth > wide) found.add('the page can be moved sideways');
  for (const el of document.querySelectorAll('body *')) {
    const box = el.getBoundingClientRect();
    if (el.tagName !== 'SCRIPT' && seen(el) && box.width && (box.right > wide + 0.5 || box.left < -0.5)) found.add(`sticks out: ${el.className} ${el.textContent.slice(0, 30)}`);
  }
  const words = 'h1,h2,h3,.kind,.span b,.span span,.num,.flags,.tie-link,.btn,.pick button,.setting,.fine,.what,.warn,.lead,.sum,.scale,.axis i,.top a,.big dt,.big dd,.pm,.more>summary';
  const texts = [...document.querySelectorAll(words)].filter(seen).map((el) => {
    const range = document.createRange();
    range.selectNodeContents(el);
    return [el, (el.matches('.btn,button') ? el : range).getBoundingClientRect()];
  }).filter(([, box]) => box.width);
  texts.forEach(([one, a], place) => {
    for (const [other, b] of texts.slice(place + 1)) {
      if (one.contains(other) || other.contains(one)) continue;
      const across = Math.min(a.right, b.right) - Math.max(a.left, b.left), down = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      if (across > 1 && down > 3) found.add(`on each other: ${one.textContent.slice(0, 40)} / ${other.textContent.slice(0, 40)}`);
    }
  });
  for (const el of document.querySelectorAll('.pick button,.btn,button.copy,.test>summary,.entry>summary,.more>summary,.top a')) {
    if (seen(el) && el.getBoundingClientRect().height < 40) found.add(`too small for a finger: ${el.textContent.slice(0, 20)}`);
  }
  return [...found].slice(0, 8);
};
const opened = () => [...document.querySelectorAll('.test[open],.entry[open]')].map((el) => el.id);
const id = (name) => `[id="${name}"]`;

async function look(browser, engine, board, [width, height]) {
  const tag = `${board}-${width}`, start = width > 900 ? 1 : 0;
  const wrong = (...said) => { failed += 1; console.log('WRONG', engine, tag, ...said); };
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: width < 500 ? 2 : 1, hasTouch: width < 900 });
  const page = await context.newPage();
  page.on('pageerror', (error) => wrong('error', error.message));
  page.on('request', (request) => { if (!request.url().startsWith(base)) wrong('asks another site', request.url()); });
  const now = () => page.evaluate(opened);
  const picture = async (name) => {
    for (const fault of await page.evaluate(faults)) wrong(name, fault);
    await page.screenshot({ path: join(OUT, `${tag}-${name}-${engine}.png`), fullPage: await page.evaluate(() => document.documentElement.scrollHeight) < 9000 });
  };
  // A tapped line stays where the finger is, unless the page ends there.
  const tap = async (query) => {
    const line = page.locator(query).first();
    await line.scrollIntoViewIfNeeded();
    const before = (await line.boundingBox()).y;
    await line.click({ position: { x: 20, y: 12 } });
    await page.waitForTimeout(520);
    const after = (await line.boundingBox()).y, end = await page.evaluate(() => scrollY <= 0 || scrollY + innerHeight >= document.documentElement.scrollHeight - 2);
    if (Math.abs(before - after) > 3 && !end) wrong('the tapped line moved', Math.round(after - before), query);
  };

  await page.goto(`${base}/${board}/`);
  await page.waitForTimeout(200);
  let open = await now();
  if (open.length !== start) wrong('open at the start:', open);
  if (start) { await picture('0-start'); await tap(`${id(open[0])}>summary`); }
  await picture('1-closed');
  console.log(engine, tag, 'closed:', (await page.evaluate(() => document.documentElement.scrollHeight / innerHeight)).toFixed(2), 'screens');

  const tests = await page.evaluate(() => [...document.querySelectorAll('.test')].map((el) => el.id));
  for (const [place, test] of tests.slice(0, 8).entries()) {
    await tap(`${id(test)}>summary`);
    open = await now();
    if (open.join() !== test) wrong('after a tap on', test, 'open:', open);
    if (await page.evaluate(() => decodeURIComponent(location.hash)) !== `#${test}`) wrong('the address does not name', test);
    await picture(`2-test${place + 1}`);
    const lists = page.locator(`${id(test)} .set:visible`), buttons = page.locator(`${id(test)} .pick button`);
    if (await lists.count() > 1) wrong('more than one list in sight:', test);
    if (await buttons.count()) {
      await buttons.last().click();
      if (await lists.count() !== 1) wrong('not one list in sight after a button:', test);
      await picture(`3-setting${place + 1}`);
    }
    const rows = page.locator(`${id(test)} .set:not(.off) .entry, ${id(test)} .apart .entry`);
    const entry = await rows.nth(Math.min(1, await rows.count() - 1)).getAttribute('id');
    await tap(`${id(entry)}>summary`);
    open = await now();
    if (open.join() !== `${test},${entry}`) wrong('after a tap on', entry, 'open:', open);
    await picture(`4-model${place + 1}`);
    await tap(`${id(entry)} .more>summary`);
    await picture(`5-record${place + 1}`);
    await page.keyboard.press('Escape');
    await page.waitForTimeout(320);
    if ((await now()).join() !== test) wrong('Esc leaves', await now());
  }

  // A link opens its test, its setting and its model, also one inside the open page to a setting that is not in sight. One that names nothing opens nothing.
  const names = await page.evaluate(() => [...document.querySelectorAll('.entry')].map((el) => el.id));
  const hidden = await page.evaluate(() => (document.querySelector('.set.off .entry') ?? [...document.querySelectorAll('.entry')].at(-1)).id);
  await page.evaluate((name) => { scrollTo(0, 0); location.hash = name; }, hidden);
  await page.waitForTimeout(150);
  const place = await page.evaluate((name) => document.getElementById(name).getBoundingClientRect().top, hidden);
  if ((await now()).at(-1) !== hidden || place < -2 || place > height) wrong('a link inside the page to', hidden, 'opens', await now(), place);
  for (const name of width === 390 || width === 1440 ? [...names.filter((_, place) => place < 3 || place % 7 === 5), names.at(-1), 'nobody', '%E0%A4%A', 'claim:x'] : []) {
    await page.goto('about:blank');
    await page.goto(`${base}/${board}/#${name}`);
    await page.waitForTimeout(150);
    open = await now();
    if (!names.includes(name)) { if (open.length !== start) wrong('the link to', name, 'opens', open); continue; }
    const top = await page.evaluate((entry) => document.getElementById(entry).getBoundingClientRect().top, name);
    if (open.length !== 2 || open[1] !== name || top < -2 || top > height || !(await page.locator(`${id(name)}>summary`).isVisible())) wrong('the link to', name, 'opens', open, top);
  }
  await context.close();
}

async function withoutScript(browser, engine, board) {
  const wrong = (...said) => { failed += 1; console.log('WRONG', engine, board, ...said); };
  const page = await (await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false })).newPage();
  await page.goto(`${base}/${board}/`);
  const test = page.locator('.test').first(), lists = test.locator('.set,.apart');
  await test.locator('summary').first().click();
  if (await test.locator('.pick:visible').count()) wrong('buttons that do nothing without a script');
  for (let place = 0; place < await lists.count(); place += 1) if (!await lists.nth(place).isVisible()) wrong('a list is hidden without a script');
  await test.locator('.entry>summary').first().click();
  await test.locator('.entry .more>summary').first().click();
  if (!await test.locator('.entry .old').first().isVisible()) wrong('no record without a script');
  await page.screenshot({ path: join(OUT, `${board}-390-6-noscript-${engine}.png`) });
  if (engine === 'chromium') await page.pdf({ path: join(OUT, `${board}-paper-noscript.pdf`), format: 'A4' });
  await page.context().close();
}

async function otherEyes(browser, engine, board) {
  for (const [name, options] of [['7-forced', { reducedMotion: 'reduce', forcedColors: 'active' }], ['8-light', { colorScheme: 'light', contrast: 'more' }]]) {
    const page = await (await browser.newContext({ viewport: { width: 390, height: 844 }, ...options })).newPage();
    await page.goto(`${base}/${board}/`);
    await page.locator('.test>summary').first().click();
    if (options.reducedMotion && await page.evaluate(() => document.getAnimations().length)) { failed += 1; console.log('WRONG', engine, board, 'moves for a reader who asked for no motion'); }
    await page.waitForTimeout(500);
    await page.screenshot({ path: join(OUT, `${board}-390-${name}-${engine}.png`), fullPage: true });
    if (engine === 'chromium' && options.contrast) await page.pdf({ path: join(OUT, `${board}-paper.pdf`), format: 'A4' });
    await page.context().close();
  }
}

for (const engine of ENGINES) {
  const browser = await playwright[engine].launch(), before = failed;
  for (const board of BOARDS) {
    for (const size of SIZES) await look(browser, engine, board, size);
    await withoutScript(browser, engine, board);
    await otherEyes(browser, engine, board);
  }
  await browser.close();
  console.log(engine, failed > before ? `${failed - before} WRONG` : 'all right');
}
server.close();
process.exit(failed ? 1 : 0);
