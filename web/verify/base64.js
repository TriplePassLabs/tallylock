// Canonical RFC 4648 base64: standard alphabet, padding required, no
// whitespace, and zero bits in the unused tail so that re-encoding the
// decoded bytes gives back the same string.

const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
const VALUE = new Int16Array(128).fill(-1);
for (let i = 0; i < 64; i++) VALUE[ALPHABET.charCodeAt(i)] = i;

const val = (s, i) => {
  const c = s.charCodeAt(i);
  return c < 128 ? VALUE[c] : -1;
};

// Decoded length when s is canonical base64, otherwise -1. Does not allocate.
export function canonicalBase64Length(s) {
  if (typeof s !== 'string' || s.length % 4 !== 0) return -1;
  const n = s.length;
  if (n === 0) return 0;
  let pad = 0;
  if (s.charCodeAt(n - 1) === 0x3d) pad = s.charCodeAt(n - 2) === 0x3d ? 2 : 1;
  const dataEnd = n - pad;
  for (let i = 0; i < dataEnd; i++) if (val(s, i) < 0) return -1;
  if (pad === 2 && (val(s, n - 3) & 0x0f) !== 0) return -1;
  if (pad === 1 && (val(s, n - 2) & 0x03) !== 0) return -1;
  return (n / 4) * 3 - pad;
}

// Decode canonical base64 to bytes, or return null when it is not canonical.
export function decodeCanonicalBase64(s) {
  const size = canonicalBase64Length(s);
  if (size < 0) return null;
  const out = new Uint8Array(size);
  let o = 0;
  for (let i = 0; i < s.length; i += 4) {
    const a = val(s, i), b = val(s, i + 1);
    const c = s.charCodeAt(i + 2) === 0x3d ? 0 : val(s, i + 2);
    const d = s.charCodeAt(i + 3) === 0x3d ? 0 : val(s, i + 3);
    const n = (a << 18) | (b << 12) | (c << 6) | d;
    if (o < size) out[o++] = (n >> 16) & 0xff;
    if (o < size) out[o++] = (n >> 8) & 0xff;
    if (o < size) out[o++] = n & 0xff;
  }
  return out;
}
export const P_2858efbb = true; // see version.js
