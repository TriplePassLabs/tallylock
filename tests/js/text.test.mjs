import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { scalarLength, isForbiddenCodePoint, passesTextRule, isTextField, escapeForDisplay, insideQuotes } from '../../web/verify/text.js';

test('lengths count scalar values', () => {
  assert.equal(scalarLength('abc'), 3);
  assert.equal(scalarLength('😀😀'), 2);
  assert.equal('😀😀'.length, 4);
});

test('every forbidden range is rejected at both ends', () => {
  const ranges = [
    [0x00, 0x1f], [0x7f, 0x9f], [0xad, 0xad], [0x61c, 0x61c], [0x180e, 0x180e], [0x200b, 0x200f],
    [0x2028, 0x202e], [0x2060, 0x206f], [0xfeff, 0xfeff], [0xfff9, 0xfffb], [0xe0000, 0xe007f],
    [0xa0, 0xa0], [0x1680, 0x1680], [0x2000, 0x200a], [0x202f, 0x202f], [0x205f, 0x205f], [0x3000, 0x3000],
    [0xd800, 0xdfff],
  ];
  for (const [lo, hi] of ranges) {
    for (const cp of [lo, hi]) {
      assert.equal(isForbiddenCodePoint(cp), true, cp.toString(16));
      if (cp < 0xd800 || cp > 0xdfff) assert.equal(passesTextRule(`a${String.fromCodePoint(cp)}b`), false, cp.toString(16));
    }
  }
  assert.equal(passesTextRule('a\ud800b'), false);
  assert.equal(passesTextRule('a\udfffb'), false);
});

test('neighbours of the forbidden ranges are allowed', () => {
  for (const cp of [0x20, 0x7e, 0xa1, 0xac, 0xae, 0x61b, 0x61d, 0x167f, 0x1681, 0x180d, 0x180f, 0x2027,
    0x2030, 0x205e, 0x2070, 0x2fff, 0x3001, 0xfefe, 0xff00, 0xfff8, 0xfffc, 0xdffff, 0xe0080, 0x1f600, 0x10ffff]) {
    assert.equal(isForbiddenCodePoint(cp), false, cp.toString(16));
  }
  assert.equal(passesTextRule('Hello, wörld 😀 — ok'), true);
});

test('text fields: limits, leading and trailing spaces', () => {
  assert.equal(isTextField('a', 1, 200), true);
  assert.equal(isTextField('', 1, 200), false);
  assert.equal(isTextField(' a', 1, 200), false);
  assert.equal(isTextField('a ', 1, 200), false);
  assert.equal(isTextField('a b', 1, 200), true);
  assert.equal(isTextField(1, 1, 200), false);
  assert.equal(isTextField('a b', 1, 200), false);
  assert.equal(isTextField('a b', 1, 200), false);
  // Astral characters at the 200-value title limit.
  assert.equal(isTextField('😀'.repeat(200), 1, 200), true);
  assert.equal(isTextField('😀'.repeat(201), 1, 200), false);
});

test('display escaping makes bidi and invisible characters visible', () => {
  assert.equal(escapeForDisplay('a‮b'), 'a\\u{202E}b');
  assert.equal(escapeForDisplay('x⁦y⁩'), 'x\\u{2066}y\\u{2069}');
  assert.equal(escapeForDisplay('<b>hi</b>'), '<b>hi</b>');
  assert.equal(escapeForDisplay('tab\there'), 'tab\\u{0009}here');
  assert.equal(escapeForDisplay('\u{e0001}'), '\\u{E0001}');
  // The text rule allows these in a case ID, and a reader could not tell 'a' from 'a' with one of them.
  for (const cp of [0x34f, 0x115f, 0x1160, 0x17b4, 0x180b, 0x2800, 0x3164, 0xfe00, 0xfe0f, 0xffa0, 0x1bca0, 0x1d17a, 0xe0100, 0xe01ef, 0xe0fff]) {
    const c = String.fromCodePoint(cp);
    assert.equal(escapeForDisplay(`a${c}`), `a\\u{${cp.toString(16).toUpperCase().padStart(4, '0')}}`);
    assert.equal(passesTextRule(c), true, 'only the display changes, not what a receipt may hold');
  }
  // The shared list, over every code point: escaped exactly when it is on it. Unicode's ignorable ones are.
  const { escape, examples } = JSON.parse(readFileSync(new URL('../vectors/display/invisible.json', import.meta.url), 'utf8'));
  const ranges = escape.map((r) => r.map((h) => parseInt(h, 16)));
  for (let cp = 0; cp <= 0x10ffff; cp++) {
    const c = String.fromCodePoint(cp);
    const listed = ranges.some(([from, to]) => cp >= from && cp <= to);
    assert.equal(escapeForDisplay(c) !== c, listed, cp.toString(16));
    if (/\p{Default_Ignorable_Code_Point}/u.test(c)) assert.equal(listed, true, cp.toString(16));
  }
  for (const { text, shown } of examples) assert.equal(escapeForDisplay(text), shown);
});

test('no mark inside a quote looks like its end', () => {
  const { marks, examples } = JSON.parse(readFileSync(new URL('../vectors/display/quotation-marks.json', import.meta.url), 'utf8'));
  const ranges = marks.map((r) => r.map((h) => parseInt(h, 16)));
  for (let cp = 0; cp <= 0x10ffff; cp++) {
    const c = String.fromCodePoint(cp);
    const listed = ranges.some(([from, to]) => cp >= from && cp <= to);
    assert.equal(insideQuotes(c), listed ? "'" : c, cp.toString(16));
    // Nobody takes one of these brackets for the end of a quote, and names in French or Japanese keep them.
    if (/\p{Quotation_Mark}/u.test(c)) assert.equal(listed, !'«»‹›「」『』﹁﹂﹃﹄｢｣'.includes(c), cp.toString(16));
  }
  for (const { text, inside } of examples) assert.equal(insideQuotes(text), inside);
});
