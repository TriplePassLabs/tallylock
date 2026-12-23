// Strict JSON reader for TallyLock receipt files.
// Byte checks run first (BOM, UTF-8 validity), then a small recursive-descent
// parser that rejects everything the spec forbids. JSON.parse is never used.

export const MAX_DEPTH = 64;

export class JsonError extends Error {
  constructor(code, offset) {
    super(`${code} at offset ${offset}`);
    this.code = code;
    this.offset = offset;
  }
}

const UTF8 = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true });
const ENC = new TextEncoder();

export function utf8Encode(s) {
  return ENC.encode(s);
}

// Returns the offset of the first invalid byte, or -1 when the bytes are
// well-formed UTF-8 (no overlongs, no surrogates, nothing above U+10FFFF).
export function firstBadUtf8(bytes) {
  const n = bytes.length;
  let i = 0;
  while (i < n) {
    const b = bytes[i];
    if (b < 0x80) { i++; continue; }
    let need, lo = 0x80, hi = 0xbf;
    if (b >= 0xc2 && b <= 0xdf) need = 1;
    else if (b === 0xe0) { need = 2; lo = 0xa0; }
    else if (b >= 0xe1 && b <= 0xec) need = 2;
    else if (b === 0xed) { need = 2; hi = 0x9f; }
    else if (b >= 0xee && b <= 0xef) need = 2;
    else if (b === 0xf0) { need = 3; lo = 0x90; }
    else if (b >= 0xf1 && b <= 0xf3) need = 3;
    else if (b === 0xf4) { need = 3; hi = 0x8f; }
    else return i;
    if (i + need >= n) return i;
    const c1 = bytes[i + 1];
    if (c1 < lo || c1 > hi) return i;
    for (let k = 2; k <= need; k++) {
      const c = bytes[i + k];
      if (c < 0x80 || c > 0xbf) return i;
    }
    i += need + 1;
  }
  return -1;
}

// Decode strictly checked UTF-8 bytes to a string.
export function decodeUtf8Strict(bytes) {
  if (bytes.length >= 3 && bytes[0] === 0xef && bytes[1] === 0xbb && bytes[2] === 0xbf) {
    throw new JsonError('bom', 0);
  }
  const bad = firstBadUtf8(bytes);
  if (bad >= 0) throw new JsonError('utf8', bad);
  try {
    return UTF8.decode(bytes);
  } catch {
    throw new JsonError('utf8', 0);
  }
}

const NUMBER = /-?(?:0|[1-9][0-9]*)/y;
const ANY_NUMBER = /-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/y;

// Parse strict JSON from bytes. Objects come back with a null prototype so a
// key such as "__proto__" stays an ordinary own property.
export function parseStrict(bytes) {
  return parseStrictText(decodeUtf8Strict(bytes));
}

// other: null for TallyLock's own files. For a tool's export (reimport.js), {depth, number, words}: the
// deepest level allowed, what a number token becomes (null refuses it) and any bare words with their values.
export function parseStrictText(s, other = null) {
  const deepest = other === null ? MAX_DEPTH : other.depth;
  const len = s.length;
  let pos = 0;

  const fail = (code) => { throw new JsonError(code, pos); };

  const ws = () => {
    while (pos < len) {
      const c = s.charCodeAt(pos);
      if (c === 0x20 || c === 0x09 || c === 0x0a || c === 0x0d) pos++;
      else break;
    }
  };

  const hex4 = (at) => {
    if (at + 4 > len) { pos = at; fail('bad_escape'); }
    let v = 0;
    for (let k = 0; k < 4; k++) {
      const c = s.charCodeAt(at + k);
      let d;
      if (c >= 0x30 && c <= 0x39) d = c - 0x30;
      else if (c >= 0x41 && c <= 0x46) d = c - 0x37;
      else if (c >= 0x61 && c <= 0x66) d = c - 0x57;
      else { pos = at + k; fail('bad_escape'); }
      v = v * 16 + d;
    }
    return v;
  };

  const string = () => {
    let i = pos + 1;
    let start = i;
    let out = '';
    for (;;) {
      if (i >= len) { pos = i; fail('unterminated_string'); }
      const c = s.charCodeAt(i);
      if (c === 0x22) {
        out += s.slice(start, i);
        pos = i + 1;
        return out;
      }
      if (c < 0x20) { pos = i; fail('control_in_string'); }
      if (c >= 0xd800 && c <= 0xdfff) {
        // Decoded UTF-8 only holds paired surrogates; guard anyway.
        const hiS = c <= 0xdbff;
        const next = s.charCodeAt(i + 1);
        if (!hiS || !(next >= 0xdc00 && next <= 0xdfff)) { pos = i; fail('lone_surrogate'); }
        i += 2;
        continue;
      }
      if (c !== 0x5c) { i++; continue; }
      out += s.slice(start, i);
      const e = s.charCodeAt(i + 1);
      switch (e) {
        case 0x22: out += '"'; i += 2; break;
        case 0x5c: out += '\\'; i += 2; break;
        case 0x2f: out += '/'; i += 2; break;
        case 0x62: out += '\b'; i += 2; break;
        case 0x66: out += '\f'; i += 2; break;
        case 0x6e: out += '\n'; i += 2; break;
        case 0x72: out += '\r'; i += 2; break;
        case 0x74: out += '\t'; i += 2; break;
        case 0x75: {
          const u = hex4(i + 2);
          if (u >= 0xdc00 && u <= 0xdfff) { pos = i; fail('lone_surrogate'); }
          if (u >= 0xd800 && u <= 0xdbff) {
            if (s.charCodeAt(i + 6) !== 0x5c || s.charCodeAt(i + 7) !== 0x75) { pos = i; fail('lone_surrogate'); }
            const lo = hex4(i + 8);
            if (lo < 0xdc00 || lo > 0xdfff) { pos = i; fail('lone_surrogate'); }
            out += String.fromCharCode(u, lo);
            i += 12;
          } else {
            out += String.fromCharCode(u);
            i += 6;
          }
          break;
        }
        default:
          pos = i;
          fail('bad_escape');
      }
      start = i;
    }
  };

  const number = () => {
    NUMBER.lastIndex = pos;
    const m = NUMBER.exec(s);
    if (!m) fail('bad_token');
    const tok = m[0];
    const end = pos + tok.length;
    const next = s.charCodeAt(end);
    if (next === 0x2e || next === 0x65 || next === 0x45) { pos = end; fail('not_integer'); }
    if (next >= 0x30 && next <= 0x39) { pos = end; fail('leading_zero'); }
    if (tok === '-0') fail('negative_zero');
    const digits = tok.charCodeAt(0) === 0x2d ? tok.length - 1 : tok.length;
    const v = digits > 16 ? NaN : Number(tok);
    if (!Number.isSafeInteger(v)) fail('unsafe_integer');
    pos = end;
    return v;
  };

  const anyNumber = () => {
    ANY_NUMBER.lastIndex = pos;
    const m = ANY_NUMBER.exec(s);
    const v = m && other.number(m[0]);
    if (!v) fail('bad_number');
    pos += m[0].length;
    return v;
  };

  const literal = (word, value) => {
    if (s.startsWith(word, pos)) { pos += word.length; return value; }
    return fail('bad_token');
  };

  const value = (depth) => {
    if (depth > deepest) fail('too_deep');
    ws();
    if (pos >= len) fail('unexpected_end');
    const c = s.charCodeAt(pos);
    if (c === 0x7b) return object(depth);
    if (c === 0x5b) return array(depth);
    if (c === 0x22) return string();
    if (c === 0x74) return literal('true', true);
    if (c === 0x66) return literal('false', false);
    if (c === 0x6e) return literal('null', null);
    const word = other === null ? undefined : Object.keys(other.words).find((w) => s.startsWith(w, pos));
    if (word !== undefined) return literal(word, other.words[word]);
    if (c === 0x2d || (c >= 0x30 && c <= 0x39)) return other === null ? number() : anyNumber();
    return fail('bad_token');
  };

  const object = (depth) => {
    pos++;
    const obj = Object.create(null);
    ws();
    if (s.charCodeAt(pos) === 0x7d) { pos++; return obj; }
    for (;;) {
      ws();
      if (s.charCodeAt(pos) !== 0x22) fail('expected_key');
      const keyAt = pos;
      const key = string();
      if (Object.hasOwn(obj, key)) { pos = keyAt; fail('duplicate_key'); }
      ws();
      if (s.charCodeAt(pos) !== 0x3a) fail('expected_colon');
      pos++;
      obj[key] = value(depth + 1);
      ws();
      const c = s.charCodeAt(pos);
      if (c === 0x2c) { pos++; continue; }
      if (c === 0x7d) { pos++; return obj; }
      fail('expected_comma_or_brace');
    }
  };

  const array = (depth) => {
    pos++;
    const arr = [];
    ws();
    if (s.charCodeAt(pos) === 0x5d) { pos++; return arr; }
    for (;;) {
      arr.push(value(depth + 1));
      ws();
      const c = s.charCodeAt(pos);
      if (c === 0x2c) { pos++; continue; }
      if (c === 0x5d) { pos++; return arr; }
      fail('expected_comma_or_bracket');
    }
  };

  const root = value(0);
  ws();
  if (pos !== len) fail('trailing_data');
  return root;
}
export const P_36f26eab = true; // see version.js
