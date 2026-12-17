// DER building and editing for tests: encode elements, and parse any DER into an editable
// tree ({t, kids} for constructed tags, {t, v} otherwise) that encodes back to bytes.

import { oidBytes, lengthBytes } from '../../../web/verify/der.js';

export function cat(...parts) {
  const flat = parts.map((p) => (p instanceof Uint8Array ? p : Uint8Array.from(p)));
  const out = new Uint8Array(flat.reduce((n, p) => n + p.length, 0));
  let o = 0;
  for (const p of flat) {
    out.set(p, o);
    o += p.length;
  }
  return out;
}

export const tlv = (t, ...parts) => {
  const body = cat(...parts);
  return cat([t, ...lengthBytes(body.length)], body);
};
export const seq = (...p) => tlv(0x30, ...p);
export const set = (...p) => tlv(0x31, ...p);
export const ctx = (n, ...p) => tlv(0xa0 + n, ...p);
export const oid = (text) => tlv(0x06, oidBytes(text));
export const octet = (b) => tlv(0x04, b);
export const bits = (b) => tlv(0x03, [0], b);
export const NULL = Uint8Array.from([5, 0]);
export const bool = (v = true) => tlv(0x01, [v ? 0xff : 0]);
export const utf8 = (s) => tlv(0x0c, new TextEncoder().encode(s));
export const gtime = (s) => tlv(0x18, new TextEncoder().encode(s));
export const utime = (s) => tlv(0x17, new TextEncoder().encode(s));

export function int(v) {
  let n = BigInt(v);
  const out = [];
  for (;;) {
    out.unshift(Number(n & 0xffn));
    const rest = n >> 8n;
    if ((rest === 0n && !(out[0] & 0x80)) || (rest === -1n && out[0] & 0x80)) break;
    n = rest;
  }
  return tlv(0x02, out);
}

export const alg = (text, params = true) => (params ? seq(oid(text), NULL) : seq(oid(text)));

export function parse(b, s = 0, end = b.length) {
  const out = [];
  while (s < end) {
    const t = b[s];
    let len = b[s + 1];
    let c = s + 2;
    if (len & 0x80) {
      const n = len & 0x7f;
      len = 0;
      for (let i = 0; i < n; i++) len = len * 256 + b[c + i];
      c += n;
    }
    out.push(t & 0x20 ? { t, kids: parse(b, c, c + len) } : { t, v: b.slice(c, c + len) });
    s = c + len;
  }
  return out;
}

export const tree = (b) => parse(b)[0];
export const build = (n) => (n.kids ? tlv(n.t, ...n.kids.map(build)) : tlv(n.t, n.v));
export const leaf = (bytes) => tree(bytes);

// Path into a parsed token: [response, contentInfo, ...].
export const tok = {
  status: (r) => r.kids[0],
  signed: (r) => r.kids[1].kids[1].kids[0],
  eci: (r) => tok.signed(r).kids[2],
  tst: (r) => tree(tok.eci(r).kids[1].kids[0].v),
  setTst: (r, t) => { tok.eci(r).kids[1].kids[0].v = build(t); },
  certs: (r) => tok.signed(r).kids.find((k) => k.t === 0xa0),
  signerInfo: (r) => tok.signed(r).kids[tok.signed(r).kids.length - 1].kids[0],
  attrs: (r) => tok.signerInfo(r).kids[3],
};
