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
export const HOME = '/tallylock/verify/';
const WEB = join(ROOT, 'web', 'verify');
const TYPES = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8', '.json': 'application/json', '.png': 'image/png', '.webmanifest': 'application/manifest+json' };
// The two header blocks of the public site that reach the page, as web/verify/README.md states them.
export const HEADERS = {
  'content-security-policy': `${/http-equiv="Content-Security-Policy" content="([^"]+)"/.exec(readFileSync(join(WEB, 'index.html'), 'utf8'))[1]}; frame-ancestors 'none'`,
  'cache-control': 'no-cache, no-transform',
  'x-content-type-options': 'nosniff',
  'referrer-policy': 'strict-origin-when-cross-origin',
  'permissions-policy': 'camera=(), microphone=(), geolocation=(), payment=(), usb=()',
  'cross-origin-opener-policy': 'same-origin',
  'x-frame-options': 'DENY',
};

// options: {edit: {name: bytes}} replaces served page files, {drive} adds a scenario script to the page.
export function pageServer(options = {}) {
  const state = { requests: [], reports: [], edit: options.edit ?? {}, server: null, port: 0 };
  const handler = (req, res) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    state.requests.push(`${req.method} ${url.pathname}`);
    const send = (status, body, type) => {
      res.writeHead(status, { ...HEADERS, 'content-type': type ?? 'text/plain; charset=utf-8', 'content-length': Buffer.byteLength(body) });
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
    if (url.pathname.startsWith(HOME) && Object.hasOwn(state.edit, name)) return send(200, state.edit[name], TYPES[extname(name || 'index.html')]);
    if (file === null || !(file.startsWith(WEB) || file.startsWith(ROOT)) || !existsSync(file) || !statSync(file).isFile()) return send(404, 'not found');
    let body = readFileSync(file);
    if (url.pathname === HOME && options.drive && url.searchParams.has('drive')) {
      body = body.toString('utf8').replace('</head>', '<script type="module" src="/tests/js/browser/drive.mjs"></script>\n</head>');
    }
    return send(200, body, TYPES[extname(file)]);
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
