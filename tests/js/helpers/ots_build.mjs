// Builds OpenTimestamps proofs byte by byte for tests (spec 1B 3.1).
import { cat } from './der_build.mjs';

export const MAGIC = cat([0], new TextEncoder().encode('OpenTimestamps'), [0, 0], new TextEncoder().encode('Proof'), [0],
  [0xbf, 0x89, 0xe2, 0xe8, 0x84, 0xe8, 0x92, 0x94]);
export const TAG = { bitcoin: '0588960d73d71901', pending: '83dfe30d2ef90c8e', litecoin: '06869a0d73d71b45', unknown: '0102030405060708' };

export function varuint(n) {
  const out = [];
  let v = BigInt(n);
  do {
    let b = Number(v & 0x7fn);
    v >>= 7n;
    if (v > 0n) b |= 0x80;
    out.push(b);
  } while (v > 0n);
  return Uint8Array.from(out);
}
export const varbytes = (b) => cat(varuint(b.length), b);
const hexb = (h) => Uint8Array.from(Buffer.from(h, 'hex'));

// Entries: ['att', tagHex, payload] or ['op', tag, arg | null, childEntries].
export const bitcoin = (h) => ['att', TAG.bitcoin, varuint(h)];
export const pending = (uri) => ['att', TAG.pending, varbytes(new TextEncoder().encode(uri))];
export const op = (tag, arg, child) => ['op', tag, arg, child];

export function node(entries) {
  return cat(...entries.map((e, i) => cat(i < entries.length - 1 ? [0xff] : [], entry(e))));
}
function entry(e) {
  if (e[0] === 'att') return cat([0], hexb(e[1]), varbytes(e[2]));
  return cat([e[1]], e[2] ? varbytes(e[2]) : [], node(e[3]));
}

export const proof = (digest, entries, { major = 1, fileHash = 0x08 } = {}) => cat(MAGIC, [major, fileHash], digest, node(entries));
