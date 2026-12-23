// Synchronous pure-JS hashes for OpenTimestamps evaluation (spec 1B 3.3a): SHA-256, SHA-1,
// RIPEMD-160 and Keccak-256 (original Keccak padding, not SHA3-256). Inputs are at most a
// few kilobytes, so the code favours size over speed.

const rotl = (x, n) => (x << n) | (x >>> (32 - n));

// Merkle-Damgard padding to 64-byte blocks with a 64-bit bit length.
function pad(msg, little) {
  const n = msg.length;
  const out = new Uint8Array(Math.ceil((n + 9) / 64) * 64);
  out.set(msg);
  out[n] = 0x80;
  const dv = new DataView(out.buffer);
  const bits = n * 8;
  const hi = Math.floor(bits / 2 ** 32);
  if (little) {
    dv.setUint32(out.length - 8, bits >>> 0, true);
    dv.setUint32(out.length - 4, hi, true);
  } else {
    dv.setUint32(out.length - 8, hi);
    dv.setUint32(out.length - 4, bits >>> 0);
  }
  return dv;
}

function words(h, little) {
  const out = new Uint8Array(h.length * 4);
  const dv = new DataView(out.buffer);
  h.forEach((w, i) => dv.setUint32(i * 4, w, little));
  return out;
}

const K256 = [];
{
  // The first 32 bits of the fractional parts of the cube roots of the first 64 primes.
  const primes = [];
  for (let n = 2; primes.length < 64; n++) if (primes.every((p) => n % p)) primes.push(n);
  for (const p of primes) K256.push(Math.floor((Math.cbrt(p) % 1) * 2 ** 32) >>> 0);
}

export function sha256(msg) {
  const dv = pad(msg, false);
  const h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
  const w = new Array(64);
  for (let o = 0; o < dv.byteLength; o += 64) {
    for (let i = 0; i < 16; i++) w[i] = dv.getUint32(o + i * 4);
    for (let i = 16; i < 64; i++) {
      const a = w[i - 15], b = w[i - 2];
      const s0 = rotl(a, 25) ^ rotl(a, 14) ^ (a >>> 3);
      const s1 = rotl(b, 15) ^ rotl(b, 13) ^ (b >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
    }
    let [a, b, c, d, e, f, g, k] = h;
    for (let i = 0; i < 64; i++) {
      const t1 = (k + (rotl(e, 26) ^ rotl(e, 21) ^ rotl(e, 7)) + ((e & f) ^ (~e & g)) + K256[i] + w[i]) | 0;
      const t2 = ((rotl(a, 30) ^ rotl(a, 19) ^ rotl(a, 10)) + ((a & b) ^ (a & c) ^ (b & c))) | 0;
      [k, g, f, e, d, c, b, a] = [g, f, e, (d + t1) | 0, c, b, a, (t1 + t2) | 0];
    }
    [a, b, c, d, e, f, g, k].forEach((x, i) => { h[i] = (h[i] + x) >>> 0; });
  }
  return words(h, false);
}

export function sha1(msg) {
  const dv = pad(msg, false);
  const h = [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0];
  const w = new Array(80);
  for (let o = 0; o < dv.byteLength; o += 64) {
    for (let i = 0; i < 16; i++) w[i] = dv.getUint32(o + i * 4);
    for (let i = 16; i < 80; i++) w[i] = rotl(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
    let [a, b, c, d, e] = h;
    for (let i = 0; i < 80; i++) {
      const [f, k] = i < 20 ? [(b & c) | (~b & d), 0x5a827999] : i < 40 ? [b ^ c ^ d, 0x6ed9eba1]
        : i < 60 ? [(b & c) | (b & d) | (c & d), 0x8f1bbcdc] : [b ^ c ^ d, 0xca62c1d6];
      [e, d, c, b, a] = [d, c, rotl(b, 30), a, (rotl(a, 5) + f + e + k + w[i]) | 0];
    }
    [a, b, c, d, e].forEach((x, i) => { h[i] = (h[i] + x) >>> 0; });
  }
  return words(h, false);
}

const nums = (s) => s.split(/[ ,]+/).map(Number);
const RL = nums('0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 7 4 13 1 10 6 15 3 12 0 9 5 2 14 11 8 3 10 14 4 9 15 8 1 2 7 0 6 13 11 5 12 1 9 11 10 0 8 12 4 13 3 7 15 14 5 6 2 4 0 5 9 7 12 2 10 14 1 3 8 11 6 15 13');
const RR = nums('5 14 7 0 9 2 11 4 13 6 15 8 1 10 3 12 6 11 3 7 0 13 5 10 14 15 8 12 4 9 1 2 15 5 1 3 7 14 6 9 11 8 12 2 10 0 4 13 8 6 4 1 3 11 15 0 5 12 2 13 9 7 10 14 12 15 10 4 1 5 8 7 6 2 13 14 0 3 9 11');
const SL = nums('11 14 15 12 5 8 7 9 11 13 14 15 6 7 9 8 7 6 8 13 11 9 7 15 7 12 15 9 11 7 13 12 11 13 6 7 14 9 13 15 14 8 13 6 5 12 7 5 11 12 14 15 14 15 9 8 9 14 5 6 8 6 5 12 9 15 5 11 6 8 13 12 5 12 13 14 11 8 5 6');
const SR = nums('8 9 9 11 13 15 15 5 7 7 8 11 14 14 12 6 9 13 15 7 12 8 9 11 7 7 12 7 6 15 13 11 9 7 15 11 8 6 6 14 12 13 5 14 13 13 7 5 15 5 8 11 14 14 6 14 6 9 12 9 12 5 15 8 8 5 12 9 12 5 14 6 8 13 6 5 15 13 11 11');
const KL = [0, 0x5a827999, 0x6ed9eba1, 0x8f1bbcdc, 0xa953fd4e];
const KR = [0x50a28be6, 0x5c4dd124, 0x6d703ef3, 0x7a6d76e9, 0];

function rf(j, x, y, z) {
  if (j < 16) return x ^ y ^ z;
  if (j < 32) return (x & y) | (~x & z);
  if (j < 48) return (x | ~y) ^ z;
  if (j < 64) return (x & z) | (y & ~z);
  return x ^ (y | ~z);
}

export function ripemd160(msg) {
  const dv = pad(msg, true);
  const h = [0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0];
  const x = new Array(16);
  for (let o = 0; o < dv.byteLength; o += 64) {
    for (let i = 0; i < 16; i++) x[i] = dv.getUint32(o + i * 4, true);
    let [al, bl, cl, dl, el] = h;
    let [ar, br, cr, dr, er] = h;
    for (let j = 0; j < 80; j++) {
      const r = j >> 4;
      let t = (rotl((al + rf(j, bl, cl, dl) + x[RL[j]] + KL[r]) | 0, SL[j]) + el) | 0;
      [al, el, dl, cl, bl] = [el, dl, rotl(cl, 10), bl, t];
      t = (rotl((ar + rf(79 - j, br, cr, dr) + x[RR[j]] + KR[r]) | 0, SR[j]) + er) | 0;
      [ar, er, dr, cr, br] = [er, dr, rotl(cr, 10), br, t];
    }
    const t = (h[1] + cl + dr) >>> 0;
    h[1] = (h[2] + dl + er) >>> 0;
    h[2] = (h[3] + el + ar) >>> 0;
    h[3] = (h[4] + al + br) >>> 0;
    h[4] = (h[0] + bl + cr) >>> 0;
    h[0] = t;
  }
  return words(h, true);
}

// Keccak-f[1600] on 25 lanes held as (low, high) 32-bit pairs.
const ROT = [0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39, 41, 45, 15, 21, 8, 18, 2, 61, 56, 14];
const RC = [];
{
  // Round constants from the LFSR of the Keccak reference.
  let r = 1;
  for (let i = 0; i < 24; i++) {
    let lo = 0, hi = 0;
    for (let j = 0; j < 7; j++) {
      if (r & 1) {
        const bit = (1 << j) - 1;
        if (bit < 32) lo ^= 1 << bit;
        else hi ^= 1 << (bit - 32);
      }
      r = r & 0x80 ? ((r << 1) ^ 0x71) & 0xff : r << 1;
    }
    RC.push(lo, hi);
  }
}

// pi: lane i moves to lane PI[i]; theta and chi neighbours as pair offsets. Kept allocation-free:
// a 4096-byte message takes 31 permutations, and 3.3a lets one run hash 64 MiB.
const PI = Array.from({ length: 25 }, (_, i) => (i / 5 | 0) + 5 * ((2 * (i % 5) + 3 * (i / 5 | 0)) % 5));
const C = new Int32Array(10);
const B = new Int32Array(50);

function keccakF(s) {
  for (let round = 0; round < 24; round++) {
    for (let i = 0; i < 10; i++) C[i] = s[i] ^ s[i + 10] ^ s[i + 20] ^ s[i + 30] ^ s[i + 40];
    for (let x = 0; x < 5; x++) {
      const p = 2 * ((x + 4) % 5), q = 2 * ((x + 1) % 5);
      const ql = C[q], qh = C[q + 1];
      const dl = C[p] ^ ((ql << 1) | (qh >>> 31)), dh = C[p + 1] ^ ((qh << 1) | (ql >>> 31));
      for (let y = 2 * x; y < 50; y += 10) {
        s[y] ^= dl;
        s[y + 1] ^= dh;
      }
    }
    for (let i = 0; i < 25; i++) {
      const lo = s[2 * i], hi = s[2 * i + 1], j = 2 * PI[i];
      let n = ROT[i];
      if (n === 0) {
        B[j] = lo;
        B[j + 1] = hi;
      } else if (n < 32) {
        B[j] = (lo << n) | (hi >>> (32 - n));
        B[j + 1] = (hi << n) | (lo >>> (32 - n));
      } else if (n === 32) {
        B[j] = hi;
        B[j + 1] = lo;
      } else {
        n -= 32;
        B[j] = (hi << n) | (lo >>> (32 - n));
        B[j + 1] = (lo << n) | (hi >>> (32 - n));
      }
    }
    for (let y = 0; y < 50; y += 10) {
      for (let x = 0; x < 5; x++) {
        const i = y + 2 * x, j = y + 2 * ((x + 1) % 5), k = y + 2 * ((x + 2) % 5);
        s[i] = B[i] ^ (~B[j] & B[k]);
        s[i + 1] = B[i + 1] ^ (~B[j + 1] & B[k + 1]);
      }
    }
    s[0] ^= RC[2 * round];
    s[1] ^= RC[2 * round + 1];
  }
}

// Keccak with a 136-byte rate and a 32-byte output; domain 0x01 is Keccak-256, 0x06 SHA3-256.
export function keccak(msg, domain) {
  const rate = 136;
  const blocks = new Uint8Array((Math.floor(msg.length / rate) + 1) * rate);
  blocks.set(msg);
  blocks[msg.length] ^= domain;
  blocks[blocks.length - 1] ^= 0x80;
  const s = new Int32Array(50);
  const dv = new DataView(blocks.buffer);
  for (let o = 0; o < blocks.length; o += rate) {
    for (let i = 0; i < rate / 4; i++) s[i] ^= dv.getInt32(o + i * 4, true);
    keccakF(s);
  }
  const out = new Uint8Array(32);
  const ov = new DataView(out.buffer);
  for (let i = 0; i < 8; i++) ov.setInt32(i * 4, s[i], true);
  return out;
}

export const keccak256 = (msg) => keccak(msg, 0x01);
export const P_88a7660a = true; // see version.js
