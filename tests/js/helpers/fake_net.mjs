// Offline provider replies for the online Bitcoin check (spec 1B 8.1), in the format of
// tests/vectors/headers/README.md: replies maps a URL to a list of responses, one per call,
// each {status, body, retry_after, elapsed?} or {network_error: true} ("network_error" also works).
// Every URL is recorded in order. The clock starts at 0 (milliseconds); `elapsed` (seconds)
// moves it while a request runs and sleeping moves it by the delay. now: an epoch in seconds or
// the observed_at text.

const iso = (now) => (typeof now === 'number' ? new Date(Math.floor(now) * 1000).toISOString().replace(/\.[0-9]{3}Z$/, 'Z') : now);

export function fakeNet(replies, { now = '2026-12-16T12:00:00Z' } = {}) {
  let clock = 0;
  const used = new Map();
  const net = {
    requests: [],
    sleeps: [],
    // URLs requested with no reply left: a test error, whatever the verifier then does.
    unexpected: [],
    deps: {
      clock: () => clock,
      now: () => iso(now),
      wall: () => Date.parse(iso(now)) + clock,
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
        if (!list || i >= list.length) {
          net.unexpected.push(url);
          throw new Error(`no reply left for ${url}`);
        }
        const r = list[i];
        clock += 1000 * (r.elapsed ?? 0) + (r.delay_ms ?? 0);
        if (r === 'network_error' || r.network_error) throw new TypeError('network error');
        if (r.type === 'opaqueredirect') return { type: 'opaqueredirect', status: 0, headers: new Headers() };
        const headers = new Headers();
        if (r.retry_after !== undefined && r.retry_after !== null) headers.set('retry-after', String(r.retry_after));
        const body = r.status === 204 ? null : Uint8Array.from(r.body ?? '', (c) => c.charCodeAt(0) & 0xff);
        return new Response(body, { status: r.status, headers });
      },
    },
  };
  return net;
}
