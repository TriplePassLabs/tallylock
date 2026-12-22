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

test('pasted text: this page\'s address or the fragment, nothing else', () => {
  assert.equal(parsePasted(` ${PAGE_URL}#gh=${ref()}\n`).file.path, 'receipts/a.tallylock.json');
  assert.equal(parsePasted(`#gh=${ref()}`).file.owner, 'octo');
  for (const text of [ref(), `https://evil.example/#gh=${ref()}`, `http://triplepasslabs.com/tallylock/verify/#gh=${ref()}`, `${PAGE_URL}?x#gh=${ref()}`, PAGE_URL, '{"format":1}', '']) {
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
  assert.deepEqual(calls, [[file.url, {
    method: 'GET', mode: 'cors', credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error', cache: 'no-store', signal,
  }]]);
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

test('failures are plain sentences and never hold server text', async () => {
  const reason = async (fetch) => {
    try {
      await loadShared(file, 10, { fetch });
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
