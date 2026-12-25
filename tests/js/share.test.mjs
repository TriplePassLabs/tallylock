// S-3: the share link grammar is closed, and the one download goes to one origin, with no
// credentials, referrer or redirect, and stops at the size limit.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseRef, parseShare, parsePasted, loadShared, ShareError, RAW_ORIGIN, PAGE_URL, sourceLine } from '../../web/verify/share.js';

const C = '0123456789abcdef0123456789abcdef01234567';
const ref = (path = 'receipts/a.tallylock.json', owner = 'octo', repo = 'evals', commit = C) => `${owner}/${repo}/${commit}/${path}`;

test('a valid link gives one address on the one origin', () => {
  const got = parseShare(`#gh=${ref()}`);
  assert.deepEqual(got, {
    file: { owner: 'octo', repo: 'evals', commit: C, path: 'receipts/a.tallylock.json', url: `${RAW_ORIGIN}/${ref()}` },
    base: null,
  });
  assert.equal(sourceLine(got.file), 'Loaded from GitHub, addressed through octo/evals. This does not show that octo published it.');
});

test('every accepted form keeps its exact address, on the one origin', () => {
  const seg = 'a'.repeat(128);
  const sixteen = [...Array(15).fill('d'), 'x.json'].join('/');
  const long = [seg, seg, seg, `${'b'.repeat(400 - 3 * 129 - 5)}.json`].join('/');
  assert.equal(long.length, 400);
  for (const text of [ref(), ref('x.json'), ref('.json'), ref(sixteen), ref(long), ref('v1.0.0+b=1/@scope/a_b-c.json'), ref('...json'), ref('.../x.json'),
    ref('x.json', 'a'), ref('x.json', 'A-9'), ref('x.json', 'a'.repeat(39)), ref('x.json', 'o', '...'), ref('x.json', 'o', '.github'), ref('x.json', 'o', 'r'.repeat(100))]) {
    const got = parseRef(text);
    assert.ok(got, text);
    assert.equal(got.url, `${RAW_ORIGIN}/${text}`);
    const url = new URL(got.url);
    assert.equal(url.href, got.url);
    assert.equal(url.origin, RAW_ORIGIN);
    assert.equal(url.pathname, `/${text}`);
    assert.equal(url.username + url.password + url.port + url.search + url.hash, '');
  }
});

const BAD_REFS = [
  '', '/', 'octo', 'octo/evals', `octo/evals/${C}`, `octo/evals/${C}/`, `/octo/evals/${C}/x.json`,
  // owner
  ref('x.json', ''), ref('x.json', '-a'), ref('x.json', 'a-'), ref('x.json', 'a'.repeat(40)), ref('x.json', 'a.b'), ref('x.json', 'a_b'), ref('x.json', 'a@b'),
  ref('x.json', '..'), ref('x.json', 'evil.example:443'),
  // repository
  ref('x.json', 'o', ''), ref('x.json', 'o', '.'), ref('x.json', 'o', '..'), ref('x.json', 'o', 'r'.repeat(101)), ref('x.json', 'o', 'a+b'),
  // commit: a branch, a short or long or upper-case hash
  ref('x.json', 'o', 'r', 'main'), ref('x.json', 'o', 'r', C.slice(1)), ref('x.json', 'o', 'r', `${C}0`), ref('x.json', 'o', 'r', C.toUpperCase()),
  ref('x.json', 'o', 'r', 'refs/heads/main'),
  // path
  ref('x.txt'), ref('x.json.txt'), ref('x.JSON'), ref('x'), ref('/x.json'), ref('a//x.json'), ref('x.json/'), ref('./x.json'), ref('../x.json'), ref('a/../x.json'),
  ref('a/./x.json'), ref('a/../../../../evil/repo/x.json'), ref([...Array(16).fill('d'), 'x.json'].join('/')), ref(`${'a'.repeat(129)}/x.json`),
  ref(`${'a'.repeat(124)}.json`), ref([...Array(4).fill('a'.repeat(99)), 'x.json'].join('/')),
  // characters that are never decoded or accepted
  ref('a%2Fx.json'), ref('%2e%2e/x.json'), ref('a b.json'), ref('a\tb.json'), ref('x.json\n'), ref('\nx.json'), ref('a\\x.json'), ref('a?x.json'), ref('x.json?token=1'),
  ref('x.json#y.json'), ref('a&x.json'), ref('é.json'), ref('\u202ex.json'), ref('<img src=x onerror=alert(1)>.json'), ref('"x.json'), ref("'x.json"), ref('a:b.json'), ref('x.json;.json'),
];

test('everything else is refused', () => {
  assert.equal(ref(`${'a'.repeat(124)}.json`).split('/').pop().length, 129);
  for (const text of BAD_REFS) {
    assert.equal(parseRef(text), null, JSON.stringify(text));
    assert.equal(parseShare(`#gh=${text}`), null, JSON.stringify(text));
    assert.equal(parseShare(`#gh=${text}&base=${ref()}`), null, `as candidate ${JSON.stringify(text)}`);
    assert.equal(parseShare(`#gh=${ref()}&base=${text}`), null, `as baseline ${JSON.stringify(text)}`);
  }
  for (const hash of ['', '#', 'gh=', `gh=${ref()}`, `#GH=${ref()}`, `#gh:${ref()}`, `#%67h=${ref()}`, `##gh=${ref()}`, `# gh=${ref()}`, `#gh=${ref()} `, `#gh=${ref()}#`, `#gh=${ref()}&`,
    `#gh=${ref()}&base`, `#gh=${ref()}&x=1`, `#gh=${ref()}&gh=${ref()}`, `#gh=${ref()}&BASE=${ref()}`, `#gh=${ref()}&base=${ref()}&base=${ref()}`, `#base=${ref()}`,
    `#base=${ref()}&gh=${ref()}`, `#x=1&gh=${ref()}`, `#gh=${ref()}&base=${ref()}&`, `#gh=https://raw.githubusercontent.com/${ref()}`]) {
    assert.equal(parseShare(hash), null, JSON.stringify(hash));
  }
});

test('a comparison link names the candidate first, then the baseline', () => {
  const got = parseShare(`#gh=${ref('cand.json')}&base=${ref('base.json', 'other')}`);
  assert.equal(got.file.path, 'cand.json');
  assert.equal(got.base.path, 'base.json');
  assert.equal(got.base.owner, 'other');
});

test('pasted text: this page\'s address or the fragment, and no other address with a share link in it', () => {
  assert.equal(parsePasted(` ${PAGE_URL}#gh=${ref()}\n`).file.path, 'receipts/a.tallylock.json');
  assert.equal(parsePasted(`#gh=${ref()}`).file.owner, 'octo');
  for (const text of [ref(), `https://evil.example/#gh=${ref()}`, `http://triplepasslabs.com/tallylock/verify/#gh=${ref()}`, `${PAGE_URL}?x#gh=${ref()}`, PAGE_URL, '{"format":1}', '']) {
    assert.equal(parsePasted(text), null, text);
  }
});

test('pasted text: a file on GitHub at one full commit opens like a share link', () => {
  const [repo, rest] = ['octo/evals', `${C}/receipts/a.tallylock.json`];
  for (const text of [`https://github.com/${repo}/blob/${rest}`, `https://github.com/${repo}/raw/${rest}`, `https://raw.githubusercontent.com/${repo}/${rest}`,
    ` https://github.com/${repo}/blob/${rest}#L1-L9 `, `https://github.com/${repo}/blob/${rest}?raw=true`]) {
    assert.deepEqual(parsePasted(text), { file: parseRef(ref()), base: null }, text);
  }
});

test('pasted text: what cannot be opened says why, and what to do', () => {
  const branch = /^That link has a branch, a tag or a short commit where this page needs the full commit\. On GitHub, open the file, choose "Copy permalink" in its menu \(…\), and paste that link\.$/;
  const plain = /^This page opens only \.json files with simple names from GitHub\. Download the file, and choose it here\.$/;
  const run = /^GitHub gives the files of a run only to people who are signed in\. Download the file there, and choose it here\. It may stay a \.zip\.$/;
  for (const [text, words] of [
    ['https://github.com/octo/evals/blob/main/x.json', branch], ['https://github.com/octo/evals/blob/v1.0/x.json', branch], [`https://github.com/octo/evals/blob/${C.slice(0, 7)}/x.json`, branch],
    [`https://github.com/octo/evals/blob/${C.toUpperCase()}/x.json`, branch], ['https://raw.githubusercontent.com/octo/evals/refs/heads/main/x.json', branch],
    [`https://github.com/octo/evals/blob/${C}/x.txt`, plain], [`https://github.com/octo/evals/blob/${C}/a%20b.json`, plain], [`https://github.com/octo/evals/blob/${C}/../../x.json`, plain], [`https://github.com/octo/evals/raw/${C}/x.zip`, plain],
    ['https://github.com/octo/evals/actions/runs/123', run], ['https://github.com/octo/evals/actions/runs/123/artifacts/456', run]]) {
    const got = parsePasted(text);
    assert.deepEqual(Object.keys(got), ['says'], text);
    assert.match(got.says, words, text);
  }
});

test('pasted text: a receipt of our own board, by its whole address and nothing like it', () => {
  const path = '/tallylock/board/receipts/24aef689.tallylock.json';
  assert.deepEqual(parsePasted(`https://triplepasslabs.com${path}`), { board: path });
  assert.deepEqual(parsePasted(`https://triplepasslabs.com/tallylock/board/receipts/${'a'.repeat(64)}.tallylock.json\n`), { board: `/tallylock/board/receipts/${'a'.repeat(64)}.tallylock.json` });
  for (const text of [`http://triplepasslabs.com${path}`, `https://evil.example${path}`, `https://triplepasslabs.com.evil.example${path}`, `https://triplepasslabs.com@evil.example${path}`, `https://eviltriplepasslabs.com${path}`, `https://triplepasslabs.com${path}?x`,
    `https://triplepasslabs.com${path}#x`, 'https://triplepasslabs.com/tallylock/board/', 'https://triplepasslabs.com/tallylock/board/receipts/../entries.json', 'https://triplepasslabs.com/tallylock/board/receipts/24AEF689.tallylock.json', path,
    `https://github.com.evil.example/octo/evals/blob/${C}/x.json`, `https://github.com@evil.example/octo/evals/blob/${C}/x.json`, `http://github.com/octo/evals/blob/${C}/x.json`, `https://gist.github.com/octo/evals/blob/${C}/x.json`,
    'https://github.com/octo/evals', 'https://github.com/octo/evals/pull/3', 'https://github.com/octo/evals/actions']) {
    assert.equal(parsePasted(text), null, text);
  }
});

const file = parseRef(ref());
const stream = (chunks, seen = {}) => new ReadableStream({
  pull(ctrl) {
    seen.pulled = (seen.pulled ?? 0) + 1;
    const next = chunks.shift();
    if (next === undefined) ctrl.close();
    else if (next instanceof Error) ctrl.error(next);
    else ctrl.enqueue(next);
  },
  cancel() { seen.cancelled = true; },
}, { highWaterMark: 0 });

test('one GET, no credentials, no referrer, no redirect, no cache', async () => {
  const calls = [];
  const sizes = [];
  const signal = new AbortController().signal;
  const bytes = await loadShared(file, 10, {
    fetch: async (...a) => { calls.push(a); return new Response(stream([new Uint8Array([1, 2]), new Uint8Array([3])])); },
    signal, onBytes: (n) => sizes.push(n),
  });
  assert.deepEqual([...bytes], [1, 2, 3]);
  assert.deepEqual(sizes, [2, 3]);
  assert.equal(calls.length, 1);
  assert.deepEqual([calls[0][0], { ...calls[0][1], signal: null }], [file.url, {
    method: 'GET', mode: 'cors', credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error', cache: 'no-store', signal: null,
  }]);
});

test('the size limit holds while reading, whatever the headers say', async () => {
  const seen = {};
  const endless = Array.from({ length: 1000 }, () => new Uint8Array(4));
  await assert.rejects(loadShared(file, 10, { fetch: async () => new Response(stream(endless, seen), { headers: { 'content-length': '3' } }) }),
    (e) => e instanceof ShareError && /larger than/.test(e.message));
  assert.equal(seen.cancelled, true);
  assert.ok(seen.pulled < 6, `${seen.pulled} chunks read`);
  // Exactly the limit is accepted.
  assert.equal((await loadShared(file, 8, { fetch: async () => new Response(stream([new Uint8Array(4), new Uint8Array(4)])) })).length, 8);
});

const API = `https://api.github.com/repos/octo/evals/contents/receipts/a.tallylock.json?ref=${C}`;

test('a refusal sends one request to the API, and then the first one twice more, after 2 and 6 seconds', async () => {
  // Each status in turn, then the file. What went on is a list of the requests, the words about a pause and the pauses.
  const went = async (statuses, stop = null) => {
    const log = [];
    const ctrl = new AbortController();
    const deps = {
      signal: ctrl.signal,
      fetch: async (url, { signal, headers, ...rest }) => {
        assert.deepEqual(rest, { method: 'GET', mode: 'cors', credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error', cache: 'no-store' });
        assert.deepEqual(headers, url === API ? { accept: 'application/vnd.github.raw+json' } : undefined);
        if (signal.aborted) throw signal.reason;
        log.push({ [file.url]: 'GET', [API]: 'API' }[url]);
        if (statuses[0] === 'broken') { statuses.shift(); throw new TypeError('Failed to fetch'); }
        return new Response(new Uint8Array([7]), { status: statuses.shift() ?? 200 });
      },
      onWait: (ms) => log.push(`says ${ms}`),
      sleep: async (ms) => { log.push(ms); if (ms === stop) { ctrl.abort(); throw ctrl.signal.reason; } },
    };
    return [await loadShared(file, 10, deps).then((bytes) => [...bytes], (e) => { assert.ok(e instanceof ShareError); return e.message; }), log];
  };
  assert.deepEqual(await went([429]), [[7], ['GET', 'API']]);
  assert.deepEqual(await went([503, 500]), [[7], ['GET', 'API', 'says 2000', 2000, 'GET']]);
  // The API's own limit is 403 or 429, and nothing but the file and "no such file" counts as its answer.
  for (const status of [403, 429, 206, 502]) assert.deepEqual(await went([429, status]), [[7], ['GET', 'API', 'says 2000', 2000, 'GET']], status);
  // An API that cannot be reached is no reason to give up. A file host that cannot be reached is one.
  assert.deepEqual(await went([429, 'broken']), [[7], ['GET', 'API', 'says 2000', 2000, 'GET']]);
  assert.match((await went(['broken']))[0], /^The file could not be loaded from GitHub\./);
  const [none, asks] = await went([429, 404]);
  assert.match(none, /^GitHub has no public file/);
  assert.deepEqual(asks, ['GET', 'API']);
  const all = ['GET', 'API', 'says 2000', 2000, 'GET', 'says 6000', 6000, 'GET'];
  assert.deepEqual(await went([429, 403, 500]), [[7], all]);
  // Four requests are the end, with the sentence of the last answer.
  assert.deepEqual(await went([500, 403, 502, 429, 200]), ['GitHub is limiting requests from your network. Try again later.', all]);
  assert.deepEqual(await went([429, 429, 429, 599, 200]), ['GitHub answered with status 599.', all]);
  // Any other answer is one: nothing is asked again.
  for (const [status, words] of [[404, /^GitHub has no public file/], [403, /^GitHub refused the request\./], [206, /status 206/], [418, /status 418/], [499, /status 499/]]) {
    const [said, log] = await went([status]);
    assert.match(said, words);
    assert.deepEqual(log, ['GET']);
  }
  // Stop ends a pause, and no request follows.
  assert.deepEqual((await went([429, 403], 2000))[1], ['GET', 'API', 'says 2000', 2000]);
  assert.deepEqual((await went([500, 500, 500], 6000))[1], all.slice(0, -1));
});

test('a file host that says nothing for 4 seconds is left for the API, and Stop ends every request', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const turn = () => new Promise((go) => { setImmediate(go); });
  const log = [];
  // A request that ends only when its signal does.
  const silent = (url, { signal }) => new Promise((_, no) => { log.push(url); signal.addEventListener('abort', () => { log.push('ended'); no(signal.reason); }); });
  const got = loadShared(file, 10, { signal: new AbortController().signal, fetch: (url, o) => (url === API ? (log.push(url), Promise.resolve(new Response(new Uint8Array([7])))) : silent(url, o)) });
  t.mock.timers.tick(3999); await turn();
  assert.deepEqual(log, [file.url]);
  t.mock.timers.tick(1);
  assert.deepEqual([...await got], [7]);
  assert.deepEqual(log, [file.url, 'ended', API]);
  // Stop: in the first request, and in the one to the API, which has no limit of 4 seconds.
  for (const late of [false, true]) {
    log.length = 0;
    const ctrl = new AbortController();
    const end = assert.rejects(loadShared(file, 10, { signal: ctrl.signal, fetch: silent, onWait: (ms) => log.push(ms), sleep: async () => {} }), ShareError);
    if (late) { t.mock.timers.tick(4000); await turn(); t.mock.timers.tick(60000); await turn(); }
    ctrl.abort();
    await end;
    assert.deepEqual(log, late ? [file.url, 'ended', API, 'ended'] : [file.url, 'ended']);
  }
  // An answer that began in time may take longer: the limit is for its start alone. Stop still ends it.
  const ctrl = new AbortController();
  let asked;
  const slow = loadShared(file, 10, { signal: ctrl.signal, fetch: async (url, { signal }) => { asked = signal; return new Response(new ReadableStream({ start(c) { signal.addEventListener('abort', () => c.error(signal.reason)); } })); } });
  await turn();
  t.mock.timers.tick(60000);
  assert.equal(asked.aborted, false);
  ctrl.abort();
  await assert.rejects(slow, /stopped before the file was complete/);
});

test('failures are plain sentences and never hold server text', async () => {
  const reason = async (fetch) => {
    try {
      await loadShared(file, 10, { fetch, sleep: async () => {} });
    } catch (e) {
      assert.ok(e instanceof ShareError, String(e));
      return e.message;
    }
    return assert.fail('no error');
  };
  const evil = '<script>alert(1)</script>';
  assert.match(await reason(async () => new Response(evil, { status: 404, statusText: 'evil' })), /^GitHub has no public file at that address\./);
  assert.match(await reason(async () => new Response(evil, { status: 429 })), /limiting requests/);
  assert.equal(await reason(async () => new Response(evil, { status: 500 })), 'GitHub answered with status 500.');
  assert.equal(await reason(async () => new Response(evil, { status: 206 })), 'GitHub answered with status 206.');
  assert.match(await reason(async () => { throw new TypeError(evil); }), /^The file could not be loaded from GitHub\./);
  assert.match(await reason(async () => new Response(stream([new Uint8Array(2), new Error(evil)]))), /^The download from GitHub stopped before/);
});
