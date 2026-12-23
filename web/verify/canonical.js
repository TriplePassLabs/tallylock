// RFC 8785 canonical form for integer-only JSON, plus small value helpers.
// Object keys are ordered by UTF-16 code units (the default JS string order).
// Strings use the ECMAScript JSON.stringify escaping that RFC 8785 adopts.

import { parseStrict, utf8Encode, JsonError } from './strict-json.js';

export function canonicalize(v) {
  if (v === null) return 'null';
  if (v === true) return 'true';
  if (v === false) return 'false';
  if (typeof v === 'number') return String(v);
  if (typeof v === 'string') return JSON.stringify(v);
  if (Array.isArray(v)) {
    let out = '[';
    for (let i = 0; i < v.length; i++) {
      if (i) out += ',';
      out += canonicalize(v[i]);
    }
    return out + ']';
  }
  const keys = Object.keys(v).sort();
  let out = '{';
  for (let i = 0; i < keys.length; i++) {
    if (i) out += ',';
    out += JSON.stringify(keys[i]) + ':' + canonicalize(v[keys[i]]);
  }
  return out + '}';
}

// Parse an embedded core string under the strict rules and require that it
// re-encodes to itself. Returns { ok, value, bytes, error }.
export function parseCanonicalCore(text, maxBytes) {
  const bytes = utf8Encode(text);
  if (maxBytes !== undefined && bytes.length > maxBytes) {
    return { ok: false, error: 'too_large', bytes };
  }
  let value;
  try {
    value = parseStrict(bytes);
  } catch (e) {
    if (e instanceof JsonError) return { ok: false, error: `strict_json:${e.code}`, bytes };
    throw e;
  }
  if (canonicalize(value) !== text) return { ok: false, error: 'not_canonical', bytes };
  return { ok: true, value, bytes };
}

export const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
export const isInt = (v) => typeof v === 'number' && Number.isSafeInteger(v);
export const isStr = (v) => typeof v === 'string';

export function hasExactKeys(o, keys) {
  const own = Object.keys(o);
  if (own.length !== keys.length) return false;
  for (const k of keys) if (!Object.hasOwn(o, k)) return false;
  return true;
}
export const P_aa0815d5 = true; // see version.js
