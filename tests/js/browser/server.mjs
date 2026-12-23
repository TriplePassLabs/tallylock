// A local copy of the page for browser tests: web/verify/ under /tallylock/verify/ on 127.0.0.1, with
// the security headers the public site must send (web/verify/README.md). Also a stand-in for GitHub's
// file server, a report box and scenario scripts for browsers no driver can reach (ios.mjs).
// Run it alone: node tests/js/browser/server.mjs PORT
import { createServer } from 'node:http';
import { readFileSync, existsSync, statSync } from 'node:fs';
import { join, dirname, extname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
export const ROOT = join(HERE, '..', '..', '..');
// Page files whose time limits are 2 seconds, for tests of steps that hang. Every limit must be found.
export function hasty(edit = {}) {
  const cut = (name, ...limits) => limits.reduce((text, [from, to]) => {
    if (!text.includes(from)) throw new Error(`${name} has no ${from}`);
    return text.replace(from, to);
  }, readFileSync(join(WEB, name), 'utf8'));
  return { 'sw.js': cut('sw.js', ['save: 60000', 'save: 2000'], ['visit: 20000', 'visit: 2000']), 'check.js': cut('check.js', ['QUIET_MS = 20000', 'QUIET_MS = 2000']), ...edit };
}
// The offline copy's own requests, which are never for a script tag or a visit.
export const SAVING = (name, dest) => dest === 'empty' && /^$|\.(js|css)$/.test(name) && name !== 'sw.js';
export const HOME = '/tallylock/verify/';
const WEB = join(ROOT, 'web', 'verify');
// The stamp of this page, which the worker sends first (version.js).
export const PAGE = /data-page="(P_[0-9a-f]{8})"/.exec(readFileSync(join(WEB, 'index.html'), 'utf8'))[1];
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.png': 'image/png', '.webmanifest': 'application/manifest+json' };
// The two header blocks of the public site that reach the page, as web/verify/README.md states them.
export const HEADERS = {
  'content-security-policy': `${/http-equiv="Content-Security-Policy" content="([^"]+)"/.exec(readFileSync(join(WEB, 'index.html'), 'utf8'))[1]}; frame-ancestors 'none'`,
  'cache-control': 'private, no-cache, no-transform',
  'x-content-type-options': 'nosniff',
  'referrer-policy': 'strict-origin-when-cross-origin',
  'permissions-policy': 'camera=(), microphone=(), geolocation=(), payment=(), usb=()',
  'cross-origin-opener-policy': 'same-origin',
  'x-frame-options': 'DENY',
};

// options: {edit: {name: bytes}} replaces served page files, {drive} adds a scenario script to the page,
// {stall: (name, dest) => true} takes a request for a page file and never answers it. With `age` set, browsers may keep
// a script for so many seconds, as they did behind Cloudflare's own cache before 0.3.1.
export function pageServer(options = {}) {
  const state = { requests: [], reports: [], edit: options.edit ?? {}, stall: options.stall ?? (() => false), held: [], age: 0, server: null, port: 0 };
  // Stall other requests from now on, and drop the ones that wait.
  state.hold = (stall) => {
    for (const { res } of state.held.splice(0)) res.destroy();
    state.stall = stall;
  };
  // Answer the ones that wait, and stall no more.
  state.release = () => {
    state.stall = () => false;
    for (const { answer } of state.held.splice(0)) answer();
  };
  const handler = (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    state.requests.push(`${req.method} ${url.pathname}`);
    const send = (status, body, type) => {
      const kept = state.age && type === TYPES['.js'] ? { 'cache-control': `max-age=${state.age}, no-transform` } : {};
      res.writeHead(status, { ...HEADERS, ...kept, 'content-type': type ?? 'text/plain; charset=utf-8', 'content-length': Buffer.byteLength(body) });
      res.end(req.method === 'HEAD' ? undefined : body);
    };
    if (url.pathname === '/report' && req.method === 'POST') {
      const parts = [];
      req.on('data', (d) => parts.push(d));
      req.on('end', () => { state.reports.push(JSON.parse(Buffer.concat(parts).toString('utf8'))); send(200, 'ok'); });
      return;
    }
    let file = null;
    if (url.pathname.startsWith(HOME)) file = join(WEB, url.pathname.slice(HOME.length) || 'index.html');
    else if (/^\/(tests|made)\//.test(url.pathname) && !url.pathname.includes('..')) file = join(ROOT, url.pathname.startsWith('/made/') ? '.worker' : '', url.pathname);
    const name = url.pathname.slice(HOME.length);
    const answer = () => {
      if (url.pathname.startsWith(HOME) && Object.hasOwn(state.edit, name)) return send(200, state.edit[name], TYPES[extname(name || 'index.html')]);
      if (file === null || !(file.startsWith(WEB) || file.startsWith(ROOT)) || !existsSync(file) || !statSync(file).isFile()) return send(404, 'not found');
      let body = readFileSync(file);
      if (url.pathname === HOME && options.drive && url.searchParams.has('drive')) {
        body = body.toString('utf8').replace('</head>', '<script type="module" src="/tests/js/browser/drive.mjs"></script>\n</head>');
      }
      return send(200, body, TYPES[extname(file)]);
    };
    if (url.pathname.startsWith(HOME) && state.stall(name, req.headers['sec-fetch-dest'])) state.held.push({ res, answer });
    else answer();
  };
  state.start = (port = state.port) => new Promise((ok) => {
    state.server = createServer(handler);
    state.server.listen(port, '127.0.0.1', () => { state.port = state.server.address().port; ok(state); });
  });
  state.stop = () => new Promise((ok) => { state.server.closeAllConnections(); state.server.close(ok); });
  state.url = () => `http://127.0.0.1:${state.port}${HOME}`;
  return state;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const s = await pageServer({ drive: true }).start(Number(process.argv[2] ?? 0));
  console.log(s.url());
}
