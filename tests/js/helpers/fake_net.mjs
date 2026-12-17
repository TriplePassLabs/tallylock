// Offline provider replies for the online Bitcoin check (spec 1B 8.1): replies maps a URL to
// a list of responses, one per call ({status, body, retry_after, delay_ms, type} or
// "network_error"). Every URL is recorded, sleeps and delays advance a fake clock.

export function fakeNet(replies, { now = '2026-12-16T12:00:00Z' } = {}) {
  let clock = 0;
  const used = new Map();
  const net = {
    requests: [],
    sleeps: [],
    deps: {
      clock: () => clock,
      now: () => now,
      wall: () => Date.parse(now) + clock,
      sleep: async (ms) => {
        net.sleeps.push(ms);
        clock += ms;
      },
      fetch: async (url, opts) => {
        net.requests.push(url);
        net.lastOptions = opts;
        const list = replies[url];
        const i = used.get(url) ?? 0;
        used.set(url, i + 1);
        if (!list || i >= list.length) throw new Error(`no reply left for ${url}`);
        const r = list[i];
        if (r === 'network_error') throw new TypeError('network error');
        clock += r.delay_ms ?? 0;
        if (r.type === 'opaqueredirect') return { type: 'opaqueredirect', status: 0, headers: new Headers() };
        const headers = new Headers();
        if (r.retry_after !== undefined && r.retry_after !== null) headers.set('retry-after', String(r.retry_after));
        return new Response(r.status === 204 ? null : r.body ?? '', { status: r.status, headers });
      },
    },
  };
  return net;
}

// Replies for a consistent chain: headers is a list of 80-byte hex headers from height `base`.
const P = ['https://blockstream.info/api', 'https://mempool.space/api'];
export function chainReplies({ headers, base = 0, tips, hashes }) {
  const r = {};
  const add = (url, reply) => { (r[url] ??= []).push(reply); };
  P.forEach((p, i) => {
    add(`${p}/blocks/tip/height`, { status: 200, body: String(tips[i]) });
    add(`${p}/blocks/tip/hash`, { status: 200, body: 'a'.repeat(64) });
  });
  return { replies: r, add, hashAt: (h) => hashes[h - base] };
}
