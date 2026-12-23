// SHA-256 through WebCrypto (browsers and Node 22) and the RFC 9162 tree.

export async function sha256(bytes) {
  return new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
}

export function toHex(bytes) {
  let out = '';
  for (let i = 0; i < bytes.length; i++) out += bytes[i].toString(16).padStart(2, '0');
  return out;
}

export async function sha256Hex(bytes) {
  return toHex(await sha256(bytes));
}

function prefixed(tag, ...parts) {
  let n = 1;
  for (const p of parts) n += p.length;
  const out = new Uint8Array(n);
  out[0] = tag;
  let o = 1;
  for (const p of parts) { out.set(p, o); o += p.length; }
  return out;
}

// Digests are requested in batches, not awaited one by one, so a long records
// file does not stall the page on a serial chain of WebCrypto calls.
const BATCH = 4096;

async function sha256All(inputs) {
  const out = [];
  for (let i = 0; i < inputs.length; i += BATCH) {
    out.push(...(await Promise.all(inputs.slice(i, i + BATCH).map((x) => sha256(x)))));
  }
  return out;
}

// RFC 9162 Merkle tree hash: 0x00 leaf prefix, 0x01 node prefix, SHA256 of
// nothing for the empty tree. Splitting at the largest power of two below n is
// the same as pairing each level left to right and carrying an odd last node
// up unchanged, which lets every level be hashed as one batch.
export async function merkleRoot(leaves) {
  if (leaves.length === 0) return sha256(new Uint8Array(0));
  let level = await sha256All(leaves.map((leaf) => prefixed(0x00, leaf)));
  while (level.length > 1) {
    const pairs = [];
    for (let i = 0; i + 1 < level.length; i += 2) pairs.push(prefixed(0x01, level[i], level[i + 1]));
    const next = await sha256All(pairs);
    if (level.length % 2 === 1) next.push(level[level.length - 1]);
    level = next;
  }
  return level[0];
}
export const P_c40d4e6e = true; // see version.js
