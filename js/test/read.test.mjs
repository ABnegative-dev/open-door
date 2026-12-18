import test from 'node:test';
import assert from 'node:assert/strict';
import { BadNumber, MAX_DEPTH, ReadError, readJson } from '../read.mjs';

const plain = (value) => JSON.parse(JSON.stringify(value));

test('reads what JSON.parse reads', () => {
  for (const text of [
    '{"a": [1, 2, {"b": null}], "c": "d", "e": true, "f": false}',
    ' \t\r\n[ ] ',
    '{}',
    '"\\"\\\\\\/\\b\\f\\n\\r\\t\\u00e9\\ud83d\\ude00"',
    '[0, 12, -12, 9007199254740991]',
    '"plain é € \u{1f600}"',
  ]) assert.deepEqual(plain(readJson(text)), JSON.parse(text), text);
});

test('a member name given twice is refused, at any depth', () => {
  assert.throws(() => readJson('{"a": 1, "a": 2}'), /'a' given twice/);
  assert.throws(() => readJson('{"x": [{"ceiling": 1, "b": 2, "ceiling": 9}]}'), ReadError);
  // The same name written two ways is still the same name.
  assert.throws(() => readJson('{"a": 1, "\\u0061": 2}'), ReadError);
  assert.deepEqual(plain(readJson('{"a": {"a": 1}, "b": {"a": 2}}')), { a: { a: 1 }, b: { a: 2 } });
});

test('a member called __proto__ is a member and nothing more', () => {
  const value = readJson('{"__proto__": {"admin": true}, "constructor": 1, "toString": 2}');
  assert.deepEqual(Object.keys(value), ['__proto__', 'constructor', 'toString']);
  assert.equal(Object.getPrototypeOf(value), Object.prototype);
  assert.equal({}.admin, undefined);
  assert.throws(() => readJson('{"__proto__": 1, "__proto__": 2}'), ReadError);
});

test('numbers a packet may not hold come back as written', () => {
  for (const token of ['1499.50', '5000.0', '5e3', '5E+3', '-0.0', '1E400', '9007199254740992', '-9007199254740992']) {
    const value = readJson(`[${token}]`)[0];
    assert.ok(value instanceof BadNumber, token);
    assert.equal(value.token, token);
  }
  assert.ok(Object.is(readJson('-0'), 0));
  assert.equal(readJson('-9007199254740991'), -9007199254740991);
});

test('what is not JSON is refused', () => {
  for (const text of [
    '', ' ', '{', '[1,]', '{"a": 1,}', '[1 2]', '{"a" 1}', "{'a': 1}", '{a: 1}', '01', '1.', '.5', '+1', '-',
    '0x10', 'NaN', 'Infinity', '-Infinity', 'True', 'nul', 'undefined', '"\\x41"', '"\\u12"', '"unclosed',
    '"tab\there"', '"line\nbreak"', '[1] 2', '{} {}', '// note\n{}', '\ufeff{}',
  ]) assert.throws(() => readJson(text), ReadError, JSON.stringify(text));
});

test('nesting is limited', () => {
  const nest = (depth) => '['.repeat(depth) + ']'.repeat(depth);
  assert.doesNotThrow(() => readJson(nest(32)));
  assert.doesNotThrow(() => readJson(nest(MAX_DEPTH)));
  // What counts is objects and lists. A number inside the deepest list adds no level.
  assert.doesNotThrow(() => readJson('['.repeat(MAX_DEPTH) + '1' + ']'.repeat(MAX_DEPTH)));
  assert.throws(() => readJson(nest(MAX_DEPTH + 1)), /levels of nesting/);
  assert.throws(() => readJson(nest(10000)), ReadError);
  assert.throws(() => readJson('{"a":'.repeat(10000) + '1' + '}'.repeat(10000)), ReadError);
});
