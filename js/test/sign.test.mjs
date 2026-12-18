import test from 'node:test';
import assert from 'node:assert/strict';
import { fromBase64, isPublicKey, publicKeyOf, sameKey, toBase64 } from '../sign.mjs';

const hex = (text) => Uint8Array.from(text.match(/../g), (pair) => parseInt(pair, 16));

// RFC 8032, section 7.1: secret key and public key of TEST 1, TEST 2 and TEST 3.
const RFC8032 = [
  ['9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60', 'd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'],
  ['4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb', '3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c'],
  ['c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7', 'fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025'],
];

test('the public half of each RFC 8032 test key is the one the RFC prints', async () => {
  for (const [secret, expected] of RFC8032) {
    assert.equal(await publicKeyOf(toBase64(hex(secret))), toBase64(hex(expected)));
  }
});

test('base64 is the standard alphabet with padding, and nothing looser', () => {
  const key = toBase64(hex(RFC8032[0][1]));
  assert.ok(isPublicKey(key));
  assert.ok(!isPublicKey(key.replace(/=+$/, '')), 'padding left off');
  assert.ok(!isPublicKey(key.replace(/\+/g, '-').replace(/\//g, '_')) || !/[+/]/.test(key), 'URL alphabet');
  assert.ok(!isPublicKey(' ' + key), 'leading space');
  assert.ok(!isPublicKey(key.slice(0, 20) + '\n' + key.slice(20)), 'line break');
  assert.ok(!isPublicKey(toBase64(new Uint8Array(31))), '31 bytes');
  assert.ok(!isPublicKey(toBase64(new Uint8Array(64))), '64 bytes');
  assert.ok(!isPublicKey(42));
  assert.equal(fromBase64('AA=A'), null);
  assert.equal(fromBase64('A==='), null);
  assert.deepEqual(fromBase64(''), new Uint8Array(0));
});

test('two ways of writing one key are one key', () => {
  // 32 bytes leave four unused bits in the last character before the padding.
  const key = toBase64(hex(RFC8032[1][1]));
  const lastChar = key[42];
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  const other = key.slice(0, 42) + alphabet[alphabet.indexOf(lastChar) ^ 1] + '=';
  assert.notEqual(other, key);
  assert.ok(sameKey(key, other));
  assert.ok(!sameKey(key, toBase64(hex(RFC8032[2][1]))));
  assert.ok(!sameKey(key, 'not a key'));
});
