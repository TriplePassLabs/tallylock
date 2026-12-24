// The receipt-file text rule: lengths in Unicode scalar values and a fixed
// list of forbidden code points that does not depend on a Unicode version.

export function scalarLength(s) {
  let n = 0;
  for (const _ of s) n++;
  return n;
}

export function isForbiddenCodePoint(cp) {
  return (
    cp <= 0x1f ||
    (cp >= 0x7f && cp <= 0x9f) ||
    cp === 0xa0 ||
    cp === 0xad ||
    cp === 0x61c ||
    cp === 0x1680 ||
    cp === 0x180e ||
    (cp >= 0x2000 && cp <= 0x200f) ||
    (cp >= 0x2028 && cp <= 0x202f) ||
    (cp >= 0x205f && cp <= 0x206f) ||
    cp === 0x3000 ||
    (cp >= 0xd800 && cp <= 0xdfff) ||
    cp === 0xfeff ||
    (cp >= 0xfff9 && cp <= 0xfffb) ||
    (cp >= 0xe0000 && cp <= 0xe007f)
  );
}

export function passesTextRule(s) {
  for (const ch of s) {
    if (isForbiddenCodePoint(ch.codePointAt(0))) return false;
  }
  return true;
}

// A text field: string, min..max scalar values, the text rule, and no
// leading or trailing U+0020.
export function isTextField(v, min, max) {
  if (typeof v !== 'string') return false;
  const n = scalarLength(v);
  if (n < min || n > max) return false;
  if (!passesTextRule(v)) return false;
  if (v.startsWith(' ') || v.endsWith(' ')) return false;
  return true;
}

const BIDI = (cp) =>
  cp === 0x61c || cp === 0x200e || cp === 0x200f ||
  (cp >= 0x202a && cp <= 0x202e) || (cp >= 0x2066 && cp <= 0x2069);

// Code points the text rule allows although a reader sees nothing: Unicode's Default_Ignorable_Code_Point
// (joiners, fillers, variation selectors) and the blank Braille pattern, as a fixed list.
const INVISIBLE = [[0x34f, 0x34f], [0x115f, 0x1160], [0x17b4, 0x17b5], [0x180b, 0x180f], [0x2800, 0x2800], [0x3164, 0x3164], [0xfe00, 0xfe0f],
  [0xffa0, 0xffa0], [0xfff0, 0xfff8], [0x1bca0, 0x1bca3], [0x1d173, 0x1d17a], [0xe0080, 0xe0fff]];

// What can look like the end of a quote: curly marks, primes, accents and the like, as a fixed list.
const MARKS = /["'\u00a8\u00b4\u02b9-\u02bd\u02c8\u02ca\u02dd\u02ee\u02f5-\u02f6\u0374\u0384\u055a-\u055b\u055d\u05f3-\u05f4\u07f4-\u07f5\u1cd3\u1fbd\u1fbf\u1ffd-\u1ffe\u2018-\u201f\u2032-\u2037\u2057\u275b-\u2760\u2e42\u3003\u301d-\u301f\u309b\ua78b-\ua78c\uff02\uff07\u{1f676}-\u{1f678}]+/gu;
// Text from a file for a place between quotation marks of this page. Each run of marks becomes one ', as in a quote inside a quote.
export const insideQuotes = (s) => s.replace(MARKS, "'");

// Text for display: bidi controls, other forbidden code points, line breaks and
// invisible characters are shown as \u{XXXX}, so nothing unseen reaches the page.
export function escapeForDisplay(s) {
  let out = '';
  for (const ch of s) {
    const cp = ch.codePointAt(0);
    if (BIDI(cp) || isForbiddenCodePoint(cp) || INVISIBLE.some(([from, to]) => cp >= from && cp <= to)) {
      out += '\\u{' + cp.toString(16).toUpperCase().padStart(4, '0') + '}';
    } else {
      out += ch;
    }
  }
  return out;
}
export const P_5da65461 = true; // see version.js
