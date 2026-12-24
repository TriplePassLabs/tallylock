// "Tamper with it": change one digit in a copy of a receipt file, so a reader
// can watch the check fail. The input is never changed.

import { whatDoesNotFit } from './words.js';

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

// What stands in the place of the answer while the changed copy is on show: the first line, and those below it. The reader
// changed the copy, so nothing here may sound as if the file was bad. In a record that is all here, a missing run would show.
export function tamperText(t, res, { attempts_in_file: m, max_attempts: n }) {
  const noticed = res.integrity === 'broken';
  return [`You changed a copy, and this page ${noticed ? 'noticed' : 'did not notice'}.`, `One byte of the copy is different: at position ${t.offset} stands a ${t.to}, and in the original a ${t.from}.`,
    ...(noticed ? [`What does not fit now: ${whatDoesNotFit(res)}.`, `This page cannot notice other words in the title${m < n ? ', or last runs that were left out' : ''}.`] : []), 'The original file is as it was.'];
}
export const P_c687c003 = true; // see version.js
