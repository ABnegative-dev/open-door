import test from 'node:test';
import assert from 'node:assert/strict';
import { compareAmounts, isAmount, isDate, money, problemsIn } from '../packet.mjs';
import { squash } from '../text.mjs';
import { readJson } from '../read.mjs';

const minimal = () => ({
  packet_version: '0.2',
  filer: { id: 'filer-1', jurisdiction: 'Navapura (fictional)' },
  forum: { id: 'forum-1', case_type: 'refund_claim' },
  prepared_by: { mode: 'person' },
  human_review: { reviewed: true },
  relief_sought: ['Refund the second charge.'],
  assertions: [{ id: 'a1', type: 'fact', statement: 'I was charged twice.', evidence: [{ document_id: 'd1', page: 1 }] }],
  documents: [{ id: 'd1', title: 'Bank statement', page_count: 1 }],
});

test('a minimal packet is well formed', () => {
  assert.deepEqual(problemsIn(minimal()), []);
});

test('a date is a real day written YYYY-MM-DD', () => {
  for (const good of ['2026-11-03', '2028-02-29', '2000-02-29', '0001-01-01', '9999-12-31']) assert.ok(isDate(good), good);
  for (const bad of [
    '2026-W01-1', '2026-02-30', '2027-02-29', '1900-02-29', '2026-13-01', '2026-00-10', '2026-01-00', '0000-01-01',
    '2026-1-03', '20261103', '2026-11-03T00:00', ' 2026-11-03', '２０２６-11-03', '2026/11/03', 20261103, null,
  ]) assert.ok(!isDate(bad), String(bad));
});

test('white space is the Unicode White_Space set and nothing else', () => {
  assert.equal(squash('  Court fee\u00a0paid:\r\n\tRs.\u2003300 \u3000'), 'Court fee paid: Rs. 300');
  for (const not of ['\u001c', '\u001f', '\ufeff', '\u200b', '\u2060']) {
    assert.equal(squash(`a${not}b`), `a${not}b`, 'U+' + not.codePointAt(0).toString(16));
  }
  for (const yes of ['\u0009', '\u000b', '\u000c', '\u0085', '\u00a0', '\u1680', '\u2000', '\u200a', '\u2028', '\u2029', '\u202f', '\u205f', '\u3000']) {
    assert.equal(squash(`a${yes}${yes}b`), 'a b', 'U+' + yes.codePointAt(0).toString(16));
  }
  const blank = minimal();
  blank.assertions[0].statement = '\u00a0\u2003';
  assert.equal(problemsIn(blank).length, 1);
});

test('amounts are whole numbers or decimals written as text, and compare exactly', () => {
  for (const good of [0, 1499, -5, '1499', '1499.50', '0.10', '-3.5']) assert.ok(isAmount(good), String(good));
  for (const bad of ['1,499', '1499.', '.5', '01', '1e3', '', ' 1', '1499 INR', true, null, []]) assert.ok(!isAmount(bad), String(bad));
  assert.equal(compareAmounts(1499, '1499.00'), 0);
  assert.equal(compareAmounts('0.1', '0.10'), 0);
  assert.equal(compareAmounts('-0', 0), 0);
  assert.equal(compareAmounts('1499.01', 1499), 1);
  assert.equal(compareAmounts('-2', '-1.5'), -1);
  assert.equal(compareAmounts('0.30000000000000000001', '0.3'), 1);
  assert.equal(compareAmounts('9007199254740993', '9007199254740992'), 1);
});

test('money is shown with separators and the fraction as written', () => {
  assert.equal(money(357000, 'INR'), '357,000 INR');
  assert.equal(money('1499.00', 'INR'), '1,499.00 INR');
  assert.equal(money(999), '999');
  assert.equal(money('-1234567.5', null), '-1,234,567.5');
});

test('names that JavaScript objects inherit are not names a packet may use', () => {
  for (const name of ['constructor', 'toString', '__proto__', 'hasOwnProperty']) {
    const mode = minimal();
    mode.prepared_by.mode = name;
    assert.equal(problemsIn(mode).length, 1, name);
    const type = minimal();
    type.assertions[0].type = name;
    assert.equal(problemsIn(type).length, 1, name);
  }
});

test('a number with a fraction is reported once, with the rule about numbers', () => {
  const packet = readJson(JSON.stringify(minimal()).replace('"evidence"', '"value": {"name": "refund", "amount": 1499.50}, "evidence"'));
  const problems = problemsIn(packet);
  assert.equal(problems.length, 1);
  assert.match(problems[0], /is written 1499\.50\./);
});

test('every fault is listed, not only the first', () => {
  const packet = minimal();
  delete packet.filer;
  packet.documents[0].page_count = 0;
  packet.assertions[0].evidence[0].pages = [1, 2];
  packet.filed_on = '2026-W01-1';
  assert.equal(problemsIn(packet).length, 4);
  assert.deepEqual(problemsIn([]), ['the packet must be a JSON object']);
  assert.deepEqual(problemsIn(null), ['the packet must be a JSON object']);
});
