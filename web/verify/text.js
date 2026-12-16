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

// Text for display: bidi controls, other forbidden code points and line
// breaks are shown escaped as \u{XXXX} so nothing invisible reaches the page.
export function escapeForDisplay(s) {
  let out = '';
  for (const ch of s) {
    const cp = ch.codePointAt(0);
    if (BIDI(cp) || isForbiddenCodePoint(cp)) {
      out += '\\u{' + cp.toString(16).toUpperCase().padStart(4, '0') + '}';
    } else {
      out += ch;
    }
  }
  return out;
}
