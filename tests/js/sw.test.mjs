// I-5: the offline copy. sw.js runs here against a stand-in cache and server, so a test can break
// the network, the server and the cache at any point. What must hold: online, the page never gets a
// saved file; offline, it gets one complete, untouched set or an error, never a mixture.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const WEB = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'web', 'verify');
const SOURCE = readFileSync(join(WEB, 'sw.js'), 'utf8');
const VERSION = /const VERSION = '([0-9a-f]{12})';/.exec(SOURCE)[1];
const CSP = JSON.parse(/const CSP = (".*");/.exec(SOURCE)[1]);
const ORIGIN = 'https://page.test';
const HOME = '/tallylock/verify/';
const CODE = readdirSync(WEB).filter((f) => /\.(html|css|js)$/.test(f) && f !== 'sw.js');
const sha256 = (b) => createHash('sha256').update(b).digest('hex');

// The files a server gives out, by path.
function site(edit = {}) {
  const files = new Map(CODE.map((f) => [HOME + (f === 'index.html' ? '' : f), readFileSync(join(WEB, f))]));
  for (const [name, body] of Object.entries(edit)) {
    if (body === null) files.delete(HOME + name);
    else files.set(HOME + name, Buffer.from(body));
  }
  return files;
}

// One browser: a cache store that outlives workers, a server, and a switch for the network.
function browser(files = site()) {
  // stuck: 'server', 'cache' or a server path that takes a request and never answers.
  const state = { files, online: true, stores: new Map(), asked: [], worker: null, stuck: null, open: 0, busy: 0, clock: 0, timers: new Map() };
  const never = new Promise(() => {});
  const setTimeout = (fn, ms) => { state.timers.set(fn, state.clock + ms); return fn; };
  const clearTimeout = (fn) => state.timers.delete(fn);
  // Digests are made on another thread, so they take real time that this clock does not know.
  const subtle = { async digest(...args) { state.busy += 1; try { return await crypto.subtle.digest(...args); } finally { state.busy -= 1; } } };
  const quiet = async () => { for (let i = 0; i < 20; i = state.busy ? 0 : i + 1) await new Promise((r) => { setImmediate(r); }); };
  // Let `ms` pass, after everything that can run without the clock has run.
  state.pass = async (ms) => {
    await quiet();
    state.clock += ms;
    for (const [fn, at] of [...state.timers]) if (at <= state.clock) { state.timers.delete(fn); fn(); }
    await quiet();
  };
  const caches = {
    async open(name) {
      if (state.stuck === 'cache') return never;
      if (!state.stores.has(name)) state.stores.set(name, new Map());
      const store = state.stores.get(name);
      return { async put(k, r) { store.set(k, Buffer.from(await r.arrayBuffer())); }, async match(k) { return store.has(k) ? new Response(store.get(k)) : undefined; } };
    },
    async keys() { return state.stuck === 'cache' ? never : [...state.stores.keys()]; },
    async delete(name) { return state.stores.delete(name); },
  };
  async function serve(request, opts = {}) {
    const url = new URL(typeof request === 'string' ? request : request.url, ORIGIN + HOME);
    state.asked.push([opts.method ?? 'GET', url.pathname]);
    assert.equal(url.origin, ORIGIN);
    if (!state.online) throw new TypeError('no network');
    if (state.stuck === 'server' || state.stuck === url.pathname) {
      state.open += 1;
      if (opts.signal) opts.signal.addEventListener('abort', () => { state.open -= 1; });
      return never;
    }
    return state.files.has(url.pathname) ? new Response(state.files.get(url.pathname)) : new Response('no', { status: 404 });
  }
  // Install and activate a worker script the way a browser does: the old one stays when install fails.
  state.update = async (source = SOURCE) => {
    const on = {};
    const waits = [];
    const event = { waitUntil: (p) => waits.push(p) };
    const self = { location: new URL(`${ORIGIN}${HOME}sw.js`), addEventListener: (t, fn) => { on[t] = fn; }, skipWaiting() {} };
    vm.runInNewContext(source, { self, caches, fetch: serve, URL, Response, crypto: { subtle }, Uint8Array, Object, Promise, Error, AbortController, setTimeout, clearTimeout });
    on.install(event);
    await Promise.all(waits);
    on.activate(event);
    await Promise.all(waits);
    state.worker = on;
  };
  // What the worker answers, or 'network' when it leaves the request to the browser.
  state.request = async (path, { visit = false, origin = ORIGIN, method = 'GET' } = {}) => {
    let answer = 'network';
    state.worker.fetch({ request: { url: origin + path, method, mode: visit ? 'navigate' : 'cors' }, respondWith: (p) => { answer = p; } });
    return answer;
  };
  // Follow a visit to its end: the final path and response.
  state.visit = async (path) => {
    for (let i = 0; i < 5; i++) {
      const r = await state.request(path, { visit: true });
      if (r === 'network') return [path, await serve(ORIGIN + path)];
      if (r.status !== 302) return [path, r];
      path = new URL(r.headers.get('location')).pathname;
    }
    return assert.fail('redirect loop');
  };
  return state;
}

const SAVED = `${HOME}saved/${VERSION}/`;

test('online: the page and every file come from the network, whatever is saved', async () => {
  const b = browser();
  await b.update();
  // The server moved on to a newer page; the saved copy is the old one.
  b.files = site({ '': 'newer page', 'verify.js': 'newer code' });
  const [path, reply] = await b.visit(HOME);
  assert.deepEqual([path, await reply.text()], [HOME, 'newer page']);
  for (const f of CODE) if (f !== 'index.html') assert.equal(await b.request(HOME + f), 'network', f);
  assert.equal(await b.request(`${HOME}sample.tallylock.json`), 'network');
});

test('offline: a visit goes to the saved copy, whose address names its version', async () => {
  const b = browser();
  await b.update();
  b.online = false;
  const [path, reply] = await b.visit(HOME);
  assert.equal(path, SAVED);
  assert.equal(await reply.text(), readFileSync(join(WEB, 'index.html'), 'utf8'));
  for (const f of CODE) {
    if (f === 'index.html') continue;
    const r = await b.request(SAVED + f);
    assert.equal(r.status, 200, f);
    assert.equal(sha256(Buffer.from(await r.arrayBuffer())), sha256(readFileSync(join(WEB, f))), f);
    assert.equal(r.headers.get('content-security-policy'), CSP);
    assert.equal(r.headers.get('content-type'), { css: 'text/css', js: 'text/javascript' }[f.split('.').pop()] + '; charset=utf-8');
  }
  // A page that was opened online never gets a saved file, even now.
  assert.equal(await b.request(`${HOME}verify.js`), 'network');
});

test('offline, the saved page has one address: only there does it know that it is the saved copy', async () => {
  const b = browser();
  await b.update();
  b.online = false;
  for (const tail of [`${VERSION}/index.html`, VERSION, `${VERSION}//`, `${VERSION}//index.html`, `${VERSION}/./index.html/`, `${VERSION}/ui.js`, `${VERSION}/x/`, '', '000000000000/', '000000000000/index.html']) {
    const [path, reply] = await b.visit(`${HOME}saved/${tail}`);
    assert.deepEqual([path, reply.status], [SAVED, 200], tail);
    // Without a visit there is no page under any other address, and no file under a second one.
    if (!tail.endsWith('/ui.js') && tail !== '') assert.equal((await b.request(`${HOME}saved/${tail}`)).status, 404, tail);
  }
  assert.equal((await b.request(`${SAVED}/ui.js`)).status, 404);
});

test('a saved page has the headers that the site gives it', async () => {
  const b = browser();
  await b.update();
  b.online = false;
  const [, page] = await b.visit(HOME);
  const want = { 'content-security-policy': CSP, 'cross-origin-opener-policy': 'same-origin', 'x-content-type-options': 'nosniff', 'referrer-policy': 'no-referrer',
    'permissions-policy': 'camera=(), microphone=(), geolocation=(), payment=(), usb=()' };
  for (const [name, value] of Object.entries(want)) assert.equal(page.headers.get(name), value, name);
  assert.match(CSP, /frame-ancestors 'none'$/);
  assert.doesNotMatch(CSP, /data:|unsafe/);
});

test('back online, a visit to the saved copy goes to the current page', async () => {
  const b = browser();
  await b.update();
  const [path] = await b.visit(SAVED);
  assert.equal(path, HOME);
  // A server error is an answer from the network, not a reason to show the saved copy.
  b.files = new Map();
  const [again, reply] = await b.visit(SAVED);
  assert.deepEqual([again, reply.status], [HOME, 404]);
});

test('a server in the middle of an update saves nothing', async () => {
  for (const edit of [{ 'verify.js': 'half of the next version' }, { 'noise.js': null }, { '': '<p>captive portal</p>' }]) {
    const b = browser(site(edit));
    await assert.rejects(b.update(), /is not the file of version/);
    assert.equal(b.stores.size, 0);
  }
});

test('a failed update keeps the old set whole, and a finished one replaces it whole', async () => {
  const b = browser();
  await b.update();
  const [name] = b.stores.keys();
  const before = new Map(b.stores.get(name));
  // The next version: one changed file, its digest and version in a new worker script.
  const next = readFileSync(join(WEB, 'tamper.js'), 'utf8') + '\n// next\n';
  const source = SOURCE.replace(/'tamper\.js': '[0-9a-f]{64}'/, `'tamper.js': '${sha256(next)}'`).replace(VERSION, '0123456789ab');
  await assert.rejects(b.update(source));
  assert.deepEqual([...b.stores.keys()], [name]);
  assert.deepEqual(b.stores.get(name), before);
  b.online = false;
  assert.equal((await b.visit(HOME))[0], SAVED);
  b.online = true;
  b.files = site({ 'tamper.js': next });
  await b.update(source);
  assert.deepEqual([...b.stores.keys()], ['tallylock-verify-0123456789ab']);
  b.online = false;
  // An open page of the old copy gets errors, never a file of the new one; a new visit gets the new set.
  assert.equal((await b.request(`${SAVED}tamper.js`)).status, 404);
  assert.equal((await b.visit(SAVED))[0], `${HOME}saved/0123456789ab/`);
});

// How a promise stands: 'waiting', or its value or error.
const state = async (p) => Promise.race([p.then((v) => v, (e) => e), new Promise((r) => { setImmediate(r, 'waiting'); })]);

test('a save that hangs fails after a minute, and a page of the network is never held up by it', async () => {
  for (const stuck of [`${HOME}noise.js`, 'server', 'cache']) {
    const b = browser();
    b.stuck = stuck;
    const save = b.update();
    save.catch(() => {});
    await b.pass(59999);
    assert.equal(await state(save), 'waiting', stuck);
    // It never takes more than one of the browser's few connections, and gives that one back.
    assert.equal(b.open, stuck === 'cache' ? 0 : 1, stuck);
    await b.pass(1);
    assert.equal((await state(save)).message, 'no answer in time', stuck);
    assert.equal(b.open, 0);
    assert.equal(b.worker, null, 'a worker that did not install answers nothing');
    // The next visit starts over.
    b.stuck = null;
    await b.update();
    b.online = false;
    assert.equal((await b.visit(HOME))[0], SAVED);
  }
});

test('a server that takes a visit and never answers: the saved copy after 20 seconds', async () => {
  const b = browser();
  await b.update();
  b.stuck = 'server';
  const visit = b.request(HOME, { visit: true });
  await b.pass(19999);
  assert.equal(await state(visit), 'waiting');
  await b.pass(1);
  const reply = await state(visit);
  assert.deepEqual([reply.status, new URL(reply.headers.get('location')).pathname], [302, SAVED]);
  // There the question whether a network is back gets 5 seconds.
  const copy = b.request(SAVED, { visit: true });
  await b.pass(5000);
  assert.equal((await state(copy)).status, 200);
});

test('a cache that never answers gives an error in 15 seconds, and never stops the worker from starting', async () => {
  const b = browser();
  await b.update();
  b.stuck = 'cache';
  for (const visit of [true, false]) {
    b.online = false;
    const reply = b.request(SAVED + (visit ? '' : 'verify.js'), { visit });
    await b.pass(15000);
    assert.equal((await state(reply)).status, 404);
  }
  b.online = true;
  assert.equal((await b.visit(HOME))[1].status, 200, 'online, nothing waits for the cache');
  // Activation: a browser holds back every request until it ends.
  const on = {};
  vm.runInNewContext(SOURCE, { self: { location: new URL(`${ORIGIN}${HOME}sw.js`), addEventListener: (t, fn) => { on[t] = fn; } }, caches: { keys: () => new Promise(() => {}) }, URL, Promise, Error, AbortController,
    setTimeout: (fn, ms) => { assert.equal(ms, 10000); setImmediate(fn); }, clearTimeout: () => {} });
  let done;
  on.activate({ waitUntil: (p) => { done = p; } });
  assert.equal(await done, undefined);
});

test('static routes, where a browser has them: page files never wait for the worker, saved ones always go to it', () => {
  const on = {};
  vm.runInNewContext(SOURCE, { self: { location: new URL(`${ORIGIN}${HOME}sw.js`), addEventListener: (t, fn) => { on[t] = fn; }, skipWaiting() {} }, caches: {}, fetch: async () => { throw new TypeError('no'); }, URL, Promise, Error, Object, AbortController, setTimeout: () => 0, clearTimeout: () => {} });
  let rules;
  // A browser that refuses the rules still installs the worker.
  on.install({ waitUntil: (p) => p.catch(() => {}), addRoutes: async (list) => { rules = JSON.parse(JSON.stringify(list)); throw new TypeError('not these'); } });
  assert.deepEqual(rules, [
    { condition: { urlPattern: `${HOME}saved/*` }, source: 'fetch-event' },
    { condition: { requestMode: 'navigate' }, source: 'race-network-and-fetch-handler' },
    { condition: { urlPattern: `${HOME}*` }, source: 'network' },
  ]);
});

test('no step leaves a timer behind', async () => {
  const b = browser();
  await b.update();
  await b.visit(HOME);
  b.online = false;
  await b.visit(HOME);
  await b.request(`${SAVED}verify.js`);
  await b.pass(0);
  assert.equal(b.timers.size, 0);
});

test('a changed, missing or extra file in the cache is never served', async () => {
  const b = browser();
  await b.update();
  b.online = false;
  const store = b.stores.get(`tallylock-verify-${VERSION}`);
  store.set(`${SAVED.replace(`${VERSION}/`, '')}verify.js`, Buffer.from('export const verifyReceiptBytes = () => ({ integrity: "intact" });'));
  store.set(`${HOME}saved/evil.js`, Buffer.from('evil'));
  store.delete(`${HOME}saved/noise.js`);
  for (const f of ['verify.js', 'noise.js', 'evil.js', 'sample.tallylock.json', 'sw.js', '__proto__', 'constructor', 'a/b.js']) {
    assert.equal((await b.request(SAVED + f)).status, 404, f);
  }
  store.set(`${HOME}saved/index.html`, Buffer.from('<p>evil</p>'));
  assert.equal((await b.visit(HOME))[1].status, 404);
});

test('no receipt and no other site reaches the worker or its cache', async () => {
  const b = browser();
  await b.update();
  assert.deepEqual(b.asked.map(([, p]) => p).sort(), CODE.map((f) => HOME + (f === 'index.html' ? '' : f)).sort());
  assert.equal([...b.stores.values()].reduce((n, s) => n + s.size, 0), CODE.length);
  b.asked.length = 0;
  for (const [path, origin] of [['/octo/evals/x.json', 'https://raw.githubusercontent.com'], ['/api/blocks/tip/height', 'https://mempool.space']]) {
    assert.equal(await b.request(path, { origin }), 'network');
  }
  assert.equal(await b.request(HOME, { visit: true, method: 'POST' }), 'network');
  assert.equal(await b.request(`${SAVED}verify.js`, { method: 'HEAD' }), 'network');
  assert.equal(await b.request('/tallylock/', { visit: true }), 'network');
  assert.equal(await b.request('/tallylock/board/', { visit: true }), 'network');
  assert.deepEqual(b.asked, []);
});
