// A .zip, as GitHub hands out the files of a check: finds the one receipt in it and unpacks that one. Names and sizes come
// from the central directory alone, because the header in front of the data may leave the sizes out.

export class ZipError extends Error {}
const fail = (text) => { throw new ZipError(text); };
const DAMAGED = 'This .zip is damaged or not complete. Download it again.';

// A zip begins with an entry, or with its end when it is empty.
export const isZip = (b) => b[0] === 0x50 && b[1] === 0x4b && ((b[2] === 3 && b[3] === 4) || (b[2] === 5 && b[3] === 6));

// The end record holds the length of the comment that follows it, so the right one ends where the file ends.
function endRecord(view) {
  for (let at = view.byteLength - 22; at >= Math.max(0, view.byteLength - 22 - 0xffff); at -= 1) {
    if (view.getUint32(at, true) === 0x06054b50 && at + 22 + view.getUint16(at + 20, true) === view.byteLength) return at;
  }
  return fail(DAMAGED);
}

// The checksum of a zip (CRC-32). With it a damaged download is called that, and not a changed receipt.
const STEPS = Uint32Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k += 1) c = c & 1 ? (c >>> 1) ^ 0xedb88320 : c >>> 1;
  return c;
});
export function crc32(bytes) {
  let c = -1;
  for (let i = 0; i < bytes.length; i += 1) c = STEPS[(c ^ bytes[i]) & 255] ^ (c >>> 8);
  return ~c >>> 0;
}

// Every entry of the central directory: {name, flags, method, sum, packed, size, at}. It must fill its place exactly.
function entries(bytes, view) {
  const end = endRecord(view);
  const [count, length, start] = [view.getUint16(end + 10, true), view.getUint32(end + 12, true), view.getUint32(end + 16, true)];
  if (count === 0xffff || start === 0xffffffff || view.getUint16(end + 8, true) !== count) fail('This page does not read this kind of .zip. Unpack it, and choose the receipt.');
  if (start + length > end) fail(DAMAGED);
  const list = [];
  let at = start;
  for (let i = 0; i < count; i += 1) {
    if (at + 46 > start + length || view.getUint32(at, true) !== 0x02014b50) fail(DAMAGED);
    const nameEnd = at + 46 + view.getUint16(at + 28, true);
    const next = nameEnd + view.getUint16(at + 30, true) + view.getUint16(at + 32, true);
    if (next > start + length) fail(DAMAGED);
    list.push({ name: new TextDecoder().decode(bytes.subarray(at + 46, nameEnd)), flags: view.getUint16(at + 8, true), method: view.getUint16(at + 10, true),
      sum: view.getUint32(at + 16, true), packed: view.getUint32(at + 20, true), size: view.getUint32(at + 24, true), at: view.getUint32(at + 42, true) });
    at = next;
  }
  if (at !== start + length) fail(DAMAGED);
  return { list, start };
}

async function inflate(data, size) {
  if (typeof DecompressionStream === 'undefined') fail('This browser cannot unpack a .zip. Unpack it, and choose the receipt.');
  const out = new Uint8Array(size);
  let at = 0;
  const reader = new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
  for (;;) {
    const { done, value } = await reader.read().catch(() => fail(DAMAGED));
    if (done) break;
    if (at + value.length > size) {
      reader.cancel().catch(() => {});
      fail(DAMAGED);
    }
    out.set(value, at);
    at += value.length;
  }
  return at === size ? out : fail(DAMAGED);
}

// Finder adds a shadow of every file under __MACOSX/, with the same ending.
const isReceipt = ({ name }) => name.endsWith('.tallylock.json') && !name.startsWith('__MACOSX/');

// {bytes, name, others}: the receipt, its name as the zip has it, and how many other files there are. limit: for its size.
export async function receiptInZip(bytes, limit) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const { list, start } = entries(bytes, view);
  const files = list.filter(({ name }) => !name.endsWith('/'));
  const found = files.filter(isReceipt);
  if (found.length === 0) fail('This .zip holds no receipt. The name of a receipt file ends with .tallylock.json.');
  if (found.length > 1) fail(`This .zip holds ${found.length} receipts. Unpack it, and choose one of them.`);
  const [{ name, flags, method, sum, packed, size, at }] = found;
  if (flags & 1) fail('The receipt in this .zip is locked with a password. Unpack it, and choose the receipt.');
  if (method !== 0 && method !== 8) fail('This page does not read this kind of .zip. Unpack it, and choose the receipt.');
  if (size > limit) fail(`The receipt in this .zip is larger than ${limit / 1048576} MB, more than this page checks.`);
  if (at + 30 > start || view.getUint32(at, true) !== 0x04034b50) fail(DAMAGED);
  const from = at + 30 + view.getUint16(at + 26, true) + view.getUint16(at + 28, true);
  if (from + packed > start || (method === 0 && packed !== size)) fail(DAMAGED);
  const data = bytes.subarray(from, from + packed);
  const out = method === 0 ? data.slice() : await inflate(data, size);
  if (crc32(out) !== sum) fail(DAMAGED);
  return { bytes: out, name, others: files.length - 1 };
}
export const P_f80e084a = true; // see version.js
