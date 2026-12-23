// "Tamper with it": change one digit in a copy of a receipt file, so a reader
// can watch the check fail. The input is never changed.

const MARK = [...'"ledger":['].map((c) => c.charCodeAt(0));
const isDigit = (b) => b >= 0x30 && b <= 0x39;

function indexOf(bytes, pattern) {
  outer: for (let i = 0; i + pattern.length <= bytes.length; i++) {
    for (let j = 0; j < pattern.length; j++) if (bytes[i + j] !== pattern[j]) continue outer;
    return i;
  }
  return -1;
}

function firstDigit(bytes, from) {
  for (let i = from; i < bytes.length; i++) if (isDigit(bytes[i])) return i;
  return -1;
}

// The first digit after `"ledger":[` (inside the first ledger line), else the
// first digit in the file. Returns null when the file has no digit at all.
export function tamperOneByte(bytes) {
  const copy = new Uint8Array(bytes);
  const mark = indexOf(copy, MARK);
  let offset = mark < 0 ? -1 : firstDigit(copy, mark + MARK.length);
  if (offset < 0) offset = firstDigit(copy, 0);
  if (offset < 0) return null;
  const from = copy[offset];
  copy[offset] = 0x30 + ((from - 0x30 + 1) % 10);
  return { bytes: copy, offset, from: String.fromCharCode(from), to: String.fromCharCode(copy[offset]) };
}

// The status sentence after a tampered copy is checked. A file that is no receipt file is called that, as in the heading.
export function tamperText(t, res) {
  const result = res.foreign ? 'not a receipt file' : res.reason === null ? res.integrity : `${res.integrity} (${res.reason})`;
  return `Changed one byte at position ${t.offset} from '${t.from}' to '${t.to}'. Result: ${result}.`;
}
export const P_30957806 = true; // see version.js
