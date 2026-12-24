import { test } from 'node:test';
import assert from 'node:assert/strict';
import { canonicalize, parseCanonicalCore } from '../../web/verify/canonical.js';
import { parseStrict } from '../../web/verify/strict-json.js';
import { canonicalBase64Length, decodeCanonicalBase64 } from '../../web/verify/base64.js';
import { encodeBase64 } from './helpers/base64.mjs';

const enc = (s) => new TextEncoder().encode(s);
const canon = (s) => canonicalize(parseStrict(enc(s)));

test('keys sort by UTF-16 code units, not code points', () => {
  // By code point U+FF61 comes before U+1F600, but U+1F600 starts with the
  // UTF-16 unit 0xD83D, which sorts before 0xFF61.
  const s = canon('{"｡":1,"😀":2,"a":3}');
  assert.equal(s, '{"a":3,"😀":2,"｡":1}');
});

test('integer-like keys are sorted as strings', () => {
  assert.equal(canon('{"10":1,"9":2,"a":3,"1":4}'), '{"1":4,"10":1,"9":2,"a":3}');
});

test('string escaping follows RFC 8785', () => {
  assert.equal(canon('"\\u0000\\u001f\\b\\f\\n\\r\\t\\"\\\\\\/"'), '"\\u0000\\u001f\\b\\f\\n\\r\\t\\"\\\\/"');
  // DEL, U+2028, U+2029 and non-ASCII stay literal.
  assert.equal(canon('"\\u007f\\u2028\\u2029\\u00e9"'), '"\u007f  é"');
});

test('nested values and whitespace removal', () => {
  assert.equal(canon(' { "b" : [ 1 , { "y":null, "x":true } ], "a":-5 } '), '{"a":-5,"b":[1,{"x":true,"y":null}]}');
});

test('parseCanonicalCore accepts canonical text and rejects anything else', () => {
  assert.equal(parseCanonicalCore('{"a":1,"b":[2]}').ok, true);
  assert.equal(parseCanonicalCore('{"b":1,"a":2}').error, 'not_canonical');
  assert.equal(parseCanonicalCore('{"a": 1}').error, 'not_canonical');
  assert.equal(parseCanonicalCore('{"a":1}\n').error, 'not_canonical');
  assert.equal(parseCanonicalCore('"\\u00e9"').error, 'not_canonical');
  assert.equal(parseCanonicalCore('"\\/"').error, 'not_canonical');
  assert.equal(parseCanonicalCore('{"a":1.0}').error, 'strict_json:not_integer');
  assert.equal(parseCanonicalCore('{"a":1,"a":1}').error, 'strict_json:duplicate_key');
  assert.equal(parseCanonicalCore('{"a":"x"}', 9).ok, true);
  assert.equal(parseCanonicalCore('{"a":"xy"}', 9).error, 'too_large');
  // U+2028 inside a string round-trips.
  assert.equal(parseCanonicalCore('{"notes":"a b "}').ok, true);
});

test('base64: canonical strings decode and re-encode to themselves', () => {
  for (const s of ['', 'Zg==', 'Zm8=', 'Zm9v', 'Zm9vYg==', 'AAECAwQFBgcICQ==', '+/+/']) {
    const b = decodeCanonicalBase64(s);
    assert.ok(b, s);
    assert.equal(encodeBase64(b), s);
    assert.equal(canonicalBase64Length(s), b.length);
  }
});

test('base64: rejects whitespace, bad padding and non-canonical tail bits', () => {
  for (const s of ['Zg', 'Zg=', 'Zg===', 'Z===', '=Zg=', 'Zm 9v', 'Zm9v\n', ' Zm9v', 'Zh==', 'Zm9=',
    'Zm-v', 'Zm_v', 'Zg==Zg==', 'Z=g=', 'Zm9vYg', 'é===']) {
    assert.equal(canonicalBase64Length(s), -1, JSON.stringify(s));
    assert.equal(decodeCanonicalBase64(s), null, JSON.stringify(s));
  }
});

test('base64: decoded length without decoding', () => {
  assert.equal(canonicalBase64Length('A'.repeat(4 * 1000)), 3000);
  assert.equal(canonicalBase64Length('AAAAAA=='), 4);
});
