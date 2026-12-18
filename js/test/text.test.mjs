import assert from 'node:assert/strict';
import { test } from 'node:test';

import { hasText, jsonSafe, squash, visible } from '../text.mjs';
import { short } from '../sign.mjs';

test('white space is the 25 White_Space characters and no others', () => {
  assert.equal(squash('  Court fee\u00a0paid:\r\n\tRs.\u2003300 \u3000'), 'Court fee paid: Rs. 300');
  assert.equal(hasText('\u2028\u0085\u3000'), false);
  for (const not of ['\u001c', '\u001f', '\u200b', '\ufeff']) assert.equal(hasText(not), true);
});

test('what a terminal would act on is written out, not shown', () => {
  assert.equal(visible('paid\u001b[2Jin full'), 'paid<U+001B>[2Jin full');
  assert.equal(visible('line one\nFindings: none'), 'line one<U+000A>Findings: none');
  assert.equal(visible('a\tb\u007f\u0085'), 'a<U+0009>b<U+007F><U+0085>');
});

test('what changes the direction of text, or cannot be seen, is written out', () => {
  assert.equal(visible('Rs. \u202e0051'), 'Rs. <U+202E>0051');
  assert.equal(visible('\u2066x\u2069\u2028'), '<U+2066>x<U+2069><U+2028>');
  assert.equal(visible('\u{e0041}'), '<U+E0041>');
});

test('ordinary text in any script is left alone', () => {
  for (const text of ['ರಸೀದಿ', 'رسید\u200f', 'क्\u200dष', 'receipt 😀', 'a b']) assert.equal(visible(text), text);
});

test('half of a surrogate pair is written out; a whole pair is one character', () => {
  assert.equal(visible('\ud83d'), '<U+D83D>');
  assert.equal(visible('\ude00\ud83d'), '<U+DE00><U+D83D>');
  assert.equal(visible('\ud83d\ude00'), '\ud83d\ude00');
});

test('visible() changes nothing the second time', () => {
  const once = visible('\u001b\u202e\ud800\u{e0001}');
  assert.equal(visible(once), once);
});

test('a key is cut by characters, never through the middle of one', () => {
  assert.equal(short('😀'.repeat(20)), '😀'.repeat(12) + '...');
  assert.equal(short('abc\u202edef'), 'abc<U+202E>def...');
});

test('JSON keeps its meaning and loses its unsafe characters', () => {
  const value = { id: 'a\u202eb', note: 'x\u2028y\u{e0041}z\u0085' };
  const safe = jsonSafe(JSON.stringify(value));
  assert.equal(safe, '{"id":"a\\u202eb","note":"x\\u2028y\\udb40\\udc41z\\u0085"}');
  assert.deepEqual(JSON.parse(safe), value);
});
