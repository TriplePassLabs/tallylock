import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseStrict, JsonError, MAX_DEPTH, firstBadUtf8 } from '../../web/verify/strict-json.js';

const enc = (s) => new TextEncoder().encode(s);
const bytes = (...b) => new Uint8Array(b);
const rejects = (input, code) => {
  const b = typeof input === 'string' ? enc(input) : input;
  assert.throws(() => parseStrict(b), (e) => e instanceof JsonError && (code === undefined || e.code === code), String(input));
};

test('accepts ordinary JSON with whitespace', () => {
  const v = parseStrict(enc(' {\n\t"a" : [1, -2, 0, "x", true, false, null] }\r\n'));
  assert.deepEqual(Object.keys(v), ['a']);
  assert.deepEqual(v.a, [1, -2, 0, 'x', true, false, null]);
});

test('objects have a null prototype and keep __proto__ as data', () => {
  const v = parseStrict(enc('{"__proto__": 1, "constructor": 2}'));
  assert.equal(Object.getPrototypeOf(v), null);
  assert.equal(v.__proto__, 1);
  assert.deepEqual(Object.keys(v), ['__proto__', 'constructor']);
});

test('rejects the BOM', () => rejects(bytes(0xef, 0xbb, 0xbf, 0x7b, 0x7d), 'bom'));

test('rejects malformed UTF-8', () => {
  rejects(bytes(0x22, 0xc3, 0x22), 'utf8'); // truncated sequence
  rejects(bytes(0x22, 0xc0, 0xaf, 0x22), 'utf8'); // overlong
  rejects(bytes(0x22, 0xed, 0xa0, 0x80, 0x22), 'utf8'); // encoded surrogate
  rejects(bytes(0x22, 0xf4, 0x90, 0x80, 0x80, 0x22), 'utf8'); // above U+10FFFF
  rejects(bytes(0x22, 0xff, 0x22), 'utf8');
  rejects(bytes(0x22, 0xe2, 0x82), 'utf8'); // truncated at end
  assert.equal(firstBadUtf8(enc('héllo 😀')), -1);
});

test('rejects lone surrogate escapes and accepts pairs', () => {
  rejects('"\\ud800"', 'lone_surrogate');
  rejects('"\\udc00"', 'lone_surrogate');
  rejects('"\\ud800\\u0041"', 'lone_surrogate');
  rejects('"\\ud800x"', 'lone_surrogate');
  assert.equal(parseStrict(enc('"\\ud83d\\ude00"')), '😀');
});

test('rejects duplicate keys at depth 1 and depth 5', () => {
  rejects('{"a":1,"a":2}', 'duplicate_key');
  rejects('{"x":{"y":{"z":{"w":{"k":1,"k":1}}}}}', 'duplicate_key');
  rejects('[[[[{"k":1,"k":2}]]]]', 'duplicate_key');
  // Same text after escapes is a duplicate too.
  rejects('{"a":1,"\\u0061":2}', 'duplicate_key');
});

test('number tokens: safe integers only', () => {
  rejects('1.0', 'not_integer');
  rejects('1e2', 'not_integer');
  rejects('1E2', 'not_integer');
  rejects('-0', 'negative_zero');
  rejects('[-0]', 'negative_zero');
  rejects('01', 'leading_zero');
  rejects('9007199254740992', 'unsafe_integer');
  rejects('-9007199254740992', 'unsafe_integer');
  rejects('100000000000000000000', 'unsafe_integer');
  rejects('-', 'bad_token');
  rejects('+1', 'bad_token');
  rejects('NaN');
  rejects('Infinity');
  assert.equal(parseStrict(enc('9007199254740991')), 9007199254740991);
  assert.equal(parseStrict(enc('-9007199254740991')), -9007199254740991);
  assert.equal(parseStrict(enc('0')), 0);
});

test('depth: root is 0, 64 accepted, 65 rejected', () => {
  assert.equal(MAX_DEPTH, 64);
  // 65 nested arrays: the innermost array sits at depth 64.
  assert.doesNotThrow(() => parseStrict(enc('['.repeat(65) + ']'.repeat(65))));
  // 66 nested arrays: the innermost sits at depth 65.
  rejects('['.repeat(66) + ']'.repeat(66), 'too_deep');
  // A scalar at depth 64 is fine; at depth 65 it is not.
  assert.doesNotThrow(() => parseStrict(enc('['.repeat(64) + '1' + ']'.repeat(64))));
  rejects('['.repeat(65) + '1' + ']'.repeat(65), 'too_deep');
  // Objects count the same way.
  assert.doesNotThrow(() => parseStrict(enc('{"a":'.repeat(64) + '1' + '}'.repeat(64))));
  rejects('{"a":'.repeat(65) + '1' + '}'.repeat(65), 'too_deep');
});

test('rejects raw control characters, bad escapes and trailing data', () => {
  rejects('"a\nb"', 'control_in_string');
  rejects('"a\u0000"', 'control_in_string');
  rejects('"\\x41"', 'bad_escape');
  rejects('"\\u12G4"', 'bad_escape');
  rejects('{} {}', 'trailing_data');
  rejects('{"a":1,}');
  rejects('[1,]');
  rejects('');
  rejects('   ');
  rejects("{'a':1}");
  rejects('"abc');
});

test('U+2028 and U+2029 are ordinary string content', () => {
  assert.equal(parseStrict(enc('"a b c"')), 'a b c');
});
