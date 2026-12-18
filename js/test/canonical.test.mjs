import test from 'node:test';
import assert from 'node:assert/strict';
import { canonicalText, canonicalBytes, faults, CanonicalError, MAX_INTEGER } from '../canonical.mjs';
import { readJson } from '../read.mjs';

const hex = (bytes) => Buffer.from(bytes).toString('hex');

test('tokens are packed and keys sorted at every level', () => {
  const value = { b: [1, { z: null, a: true }], a: { d: false, c: [] }, '': {} };
  assert.equal(canonicalText(value), '{"":{},"a":{"c":[],"d":false},"b":[1,{"a":true,"z":null}]}');
});

test('arrays keep their order', () => {
  assert.equal(canonicalText(['b', 'a', 2, 1]), '["b","a",2,1]');
});

test('output is UTF-8 and non-ASCII is not escaped', () => {
  assert.equal(hex(canonicalBytes({ '€': 'é' })), hex(Buffer.from('{"€":"é"}', 'utf8')));
  assert.equal(hex(canonicalBytes('\u2028\x7f')), '22e280a87f22');
});

test('keys sort by UTF-16 code unit (RFC 8785 section 3.2.3)', () => {
  const value = JSON.parse('{"\\u20ac": "Euro Sign", "\\r": "Carriage Return", "\\ufb33": "Hebrew Letter Dalet With Dagesh", "1": "One", "\\ud83d\\ude00": "Emoji: Grinning Face", "\\u0080": "Control", "\\u00f6": "Latin Small Letter O With Diaeresis"}');
  assert.equal(canonicalText(value),
    '{"\\r":"Carriage Return","1":"One","\u0080":"Control","\u00f6":"Latin Small Letter O With Diaeresis","\u20ac":"Euro Sign","\u{1f600}":"Emoji: Grinning Face","\ufb33":"Hebrew Letter Dalet With Dagesh"}');
});

test('string escapes (RFC 8785 section 3.2.2)', () => {
  const text = JSON.parse('"\\u20ac$\\u000F\\u000aA\'\\u0042\\u0022\\u005c\\\\\\"\\/"');
  assert.equal(canonicalText(text), '"\u20ac$\\u000f\\nA\'B\\"\\\\\\\\\\"/"');
});

test('every control character is escaped and nothing else is', () => {
  const short = { 8: '\\b', 9: '\\t', 10: '\\n', 12: '\\f', 13: '\\r' };
  for (let code = 0; code < 0x20; code++) {
    const expected = short[code] ?? '\\u' + code.toString(16).padStart(4, '0');
    assert.equal(canonicalText(String.fromCharCode(code)), '"' + expected + '"');
  }
  assert.equal(canonicalText(" /<>&'\x7f\x80\x9f"), "\" /<>&'\x7f\x80\x9f\"");
});

test('whole numbers are written as their digits', () => {
  assert.equal(canonicalText([0, -1, 1499, MAX_INTEGER, -MAX_INTEGER]), '[0,-1,1499,9007199254740991,-9007199254740991]');
  assert.equal(canonicalText(JSON.parse('-0')), '0');
  assert.equal(canonicalText(readJson('-0')), '0');
});

test('fractions and exponents are refused, by the text', () => {
  assert.throws(() => canonicalText({ amount: 1499.5 }), CanonicalError);
  for (const text of ['1499.5', '5000.0', '5e3', '-0.0', '1E400']) {
    const problems = faults(readJson(`{"amount": ${text}}`));
    assert.equal(problems.length, 1);
    assert.ok(problems[0].startsWith(`'amount' is written ${text}.`), problems[0]);
  }
  assert.deepEqual(faults(readJson('{"note": "costs 12.50 or 5e3", "n": 12, "b": [1, 2, -3]}')), []);
});

test('whole numbers beyond the exact range are refused', () => {
  assert.equal(faults(readJson('[9007199254740992]')).length, 1);
  assert.equal(faults(readJson('[-9007199254740992]')).length, 1);
  assert.equal(faults(readJson('[1000000000000000000000000000000]')).length, 1);
  assert.deepEqual(faults(readJson('[9007199254740991, -9007199254740991]')), []);
  assert.throws(() => canonicalText([2 ** 53]), CanonicalError);
});

test('half a surrogate pair is refused', () => {
  const lone = JSON.parse('"\\ud83d"');
  assert.throws(() => canonicalText(lone), CanonicalError);
  assert.throws(() => canonicalText({ statement: 'x' + lone }), CanonicalError);
  assert.throws(() => canonicalText({ [lone]: 1 }), CanonicalError);
  assert.match(faults({ statement: lone })[0], /U\+D83D/);
  assert.equal(canonicalText(JSON.parse('"\\ud83d\\ude00"')), '"\u{1f600}"');
});

test('the form does not depend on how the object was built', () => {
  const one = { b: 1, a: { y: [1, 2], x: 'é' } };
  const two = { a: { x: 'é', y: [1, 2] }, b: 1 };
  assert.equal(canonicalText(one), canonicalText(two));
  assert.equal(canonicalText(JSON.parse(canonicalText(one))), canonicalText(one));
});
