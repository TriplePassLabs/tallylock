// Share links (V0.3_FLAGSHIP.md, S-3): #gh=OWNER/REPO/COMMIT/PATH, and for a comparison
// #gh=CANDIDATE&base=BASELINE. The raw text must match this closed grammar; nothing is decoded.
// The one file named is read from GitHub, with the size limit enforced while reading.

export const RAW_ORIGIN = 'https://raw.githubusercontent.com';
export const API_ORIGIN = 'https://api.github.com';
export const PAGE_URL = 'https://triplepasslabs.com/tallylock/verify/';
const REF = /^([A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?)\/([A-Za-z0-9._-]{1,100})\/([0-9a-f]{40})\/([A-Za-z0-9._@+=/-]{1,400})$/;
const SEGMENT = /^[A-Za-z0-9._@+=-]{1,128}$/;
const dots = (s) => s === '.' || s === '..';

// One OWNER/REPO/COMMIT/PATH, or null.
export function parseRef(text) {
  const m = REF.exec(text);
  if (!m) return null;
  const [, owner, repo, commit, path] = m;
  const parts = path.split('/');
  if (dots(repo) || parts.length > 16 || !path.endsWith('.json')) return null;
  if (!parts.every((s) => SEGMENT.test(s) && !dots(s))) return null;
  const url = `${RAW_ORIGIN}/${text}`;
  // The browser must read the address exactly as it is written here.
  return String(new URL(url)) === url ? { owner, repo, commit, path, url } : null;
}

// A fragment with its '#': {file, base} with base null for one file, or null when it is not a share link.
export function parseShare(hash) {
  const m = /^#gh=([^&]*)(?:&base=([^&]*))?$/.exec(hash);
  if (!m) return null;
  const file = parseRef(m[1]);
  const base = m[2] === undefined ? null : parseRef(m[2]);
  return file === null || (m[2] !== undefined && base === null) ? null : { file, base };
}

const ON_GITHUB = /^https:\/\/(?:github\.com\/([^/?#]+\/[^/?#]+)\/(?:blob|raw)|raw\.githubusercontent\.com\/([^/?#]+\/[^/?#]+))\/([^?#]+)/;
const ON_BOARD = /^https:\/\/triplepasslabs\.com(\/tallylock\/board\/receipts\/[0-9a-f]{8,64}\.tallylock\.json)$/;

// Text a reader pasted: this page's address with a share link or the fragment alone, the address of a file on GitHub, or that
// of a receipt on our board. {file, base}, {board: path on this site}, {says: why it cannot be opened}, or null for other text.
export function parsePasted(text) {
  const t = text.trim();
  const link = parseShare(t.startsWith(PAGE_URL) ? t.slice(PAGE_URL.length) : t);
  if (link !== null) return link;
  const [, board] = ON_BOARD.exec(t) ?? [];
  if (board) return { board };
  const [, seen, raw, path] = ON_GITHUB.exec(t) ?? [];
  if (path) {
    const file = parseRef(`${seen ?? raw}/${path}`);
    if (file !== null) return { file, base: null };
    if (/^[0-9a-f]{40}\//.test(path)) return { says: 'This page opens only .json files with simple names from GitHub. Download the file, and choose it here.' };
    return { says: 'That link has a branch, a tag or a short commit where this page needs the full commit. On GitHub, open the file, choose "Copy permalink" in its menu (…), and paste that link.' };
  }
  if (/^https:\/\/github\.com\/[^/?#]+\/[^/?#]+\/actions\/runs\//.test(t)) return { says: 'GitHub gives the files of a run only to people who are signed in. Download the file there, and choose it here. It may stay a .zip.' };
  return null;
}

export class ShareError extends Error {}

const STATUS = {
  403: 'GitHub refused the request. It may be limiting requests from your network. Try again later.',
  404: 'GitHub has no public file at that address. The repository may be private, or the link may be wrong.',
  429: 'GitHub is limiting requests from your network. Try again later.',
};

// GitHub's file host refuses some browsers at times, or lets them wait. Then its API is asked once, and
// after that the file host twice more, with pauses.
const asks = ({ url, owner, repo, commit, path }) => [
  { url, within: 4000 },
  { url: `${API_ORIGIN}/repos/${owner}/${repo}/contents/${path}?ref=${commit}`, api: { headers: { accept: 'application/vnd.github.raw+json' } } },
  { url, pause: 2000 }, { url, pause: 6000 }];
const later = (status) => status === 429 || (status >= 500 && status <= 599);

// deps: {fetch, sleep, signal, onBytes, onWait}. sleep(ms) fails when signal ends. onWait(ms) comes before a pause.
// The file's bytes, at most `limit`, or a ShareError.
export async function loadShared(ref, limit, deps) {
  let reply;
  try {
    for (const { url, within, api, pause } of asks(ref)) {
      reply?.body?.cancel().catch(() => {});
      if (pause) {
        deps.onWait?.(pause);
        await deps.sleep(pause);
      }
      const ask = new AbortController();
      const stop = () => ask.abort();
      if (deps.signal?.aborted) stop();
      deps.signal?.addEventListener('abort', stop);
      let slow = false;
      const timer = within && setTimeout(() => { slow = true; stop(); }, within);
      try {
        reply = await deps.fetch(url, {
          method: 'GET', mode: 'cors', credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error',
          cache: 'no-store', signal: ask.signal, ...api,
        });
      } catch (e) {
        if (!(slow || api) || deps.signal?.aborted) throw e;
        continue;
      } finally {
        clearTimeout(timer);
      }
      // The API has a limit too: only the file and "no such file" are answers.
      if (api ? [200, 404].includes(reply.status) : !later(reply.status)) break;
    }
  } catch {
    throw new ShareError('The file could not be loaded from GitHub. Check your connection, or download the file and choose it here.');
  }
  if (reply.status !== 200) throw new ShareError(STATUS[reply.status] ?? `GitHub answered with status ${reply.status}.`);
  const reader = reply.body.getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    let part;
    try {
      part = await reader.read();
    } catch {
      throw new ShareError('The download from GitHub stopped before the file was complete, so nothing was checked.');
    }
    if (part.done) break;
    size += part.value.length;
    if (size > limit) {
      reader.cancel().catch(() => {});
      throw new ShareError(`The file is larger than ${limit / 1048576} MB, more than this page checks.`);
    }
    chunks.push(part.value);
    if (deps.onBytes) deps.onBytes(size);
  }
  const bytes = new Uint8Array(size);
  let at = 0;
  for (const c of chunks) {
    bytes.set(c, at);
    at += c.length;
  }
  return bytes;
}

// Where the file came from. GitHub serves a fork's commits under the parent repository's name, so
// the address never shows who wrote the file.
export const sourceLine = (ref) => `Loaded from GitHub, addressed through ${ref.owner}/${ref.repo}. This does not show that ${ref.owner} published it.`;
export const fileLine = (ref, size) => `File: ${ref.path} at commit ${ref.commit} (${size} bytes)`;
export const P_20135108 = true; // see version.js
