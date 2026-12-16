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

// RFC 9162 Merkle tree hash: 0x00 leaf prefix, 0x01 node prefix, split at the
// largest power of two below n, SHA256 of nothing for the empty tree.
export async function merkleRoot(leaves) {
  if (leaves.length === 0) return sha256(new Uint8Array(0));
  const hashes = [];
  for (const leaf of leaves) hashes.push(await sha256(prefixed(0x00, leaf)));
  const reduce = async (lo, hi) => {
    const n = hi - lo;
    if (n === 1) return hashes[lo];
    let k = 1;
    while (k * 2 < n) k *= 2;
    const left = await reduce(lo, lo + k);
    const right = await reduce(lo + k, hi);
    return sha256(prefixed(0x01, left, right));
  };
  return reduce(0, hashes.length);
}
