// Sign a mandate, seal a packet, and check both. Ed25519 (RFC 8032) through WebCrypto,
// which browsers and Node both provide.
//
// There are two signatures, made by two parties. The mandate signature is the
// principal's and covers what the agent may do. The seal is the agent side's and
// covers the whole packet, the mandate and its signature included. In both cases the
// bytes signed are a context line followed by the canonical form (canonical.mjs):
//
//     "open-door/mandate/0.2\n" + canonical(mandate without "signature")
//     "open-door/seal/0.2\n"    + canonical(packet without "seal")
//
// Neither shows who holds a key. Tying a key to a person is not done here.

import { canonicalBytes } from './canonical.mjs';
import { visible } from './text.mjs';

export const ALG = 'Ed25519';
export const MANDATE_CONTEXT = 'open-door/mandate/0.2\n';
export const SEAL_CONTEXT = 'open-door/seal/0.2\n';

// Status identifiers: part of the result and of the conformance vectors.
export const VALID = 'valid';
export const NO_MATCH = 'does_not_match';
export const NOT_CHECKED = 'not_checked';
export const UNSIGNED = 'unsigned';
export const UNLISTED = 'key_not_listed';
export const UNSEALED = 'unsealed';
export const NOT_NAMED = 'key_not_named';
export const STATUS_WORDS = new Map([
  [VALID, 'valid'],
  [NO_MATCH, 'does not match'],
  [NOT_CHECKED, 'not checked'],
  [UNSIGNED, 'unsigned'],
  [UNLISTED, 'signed by a key this forum has not been told about'],
  [UNSEALED, 'unsealed'],
  [NOT_NAMED, 'sealed by a key the mandate does not name'],
]);

export class SigningError extends Error {
  constructor(message) {
    super(message);
    this.name = 'SigningError';
  }
}

const subtle = globalThis.crypto?.subtle;
const PKCS8_PREFIX = Uint8Array.from([
  0x30, 0x2e, 0x02, 0x01, 0x00, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x04, 0x22, 0x04, 0x20,
]);
const BASE64 = /^[A-Za-z0-9+/]*={0,2}$/;

/**
 * Bytes from base64 in the standard alphabet with padding (RFC 4648, section 4), or
 * null. `atob` alone also takes white space and missing padding, which this refuses.
 */
export function fromBase64(text, length) {
  if (typeof text !== 'string' || text.length % 4 !== 0 || !BASE64.test(text)) return null;
  const bytes = Uint8Array.from(atob(text), (character) => character.charCodeAt(0));
  return length === undefined || bytes.length === length ? bytes : null;
}

export const toBase64 = (bytes) => btoa(String.fromCharCode(...bytes));

/** True for 32 bytes written in base64. This is a check of shape only. */
export const isPublicKey = (text) => fromBase64(text, 32) !== null;

/** Keys are compared as bytes, so two ways of writing one key in base64 are one key. */
export function sameKey(one, other) {
  const a = fromBase64(one, 32);
  const b = fromBase64(other, 32);
  return a !== null && b !== null && a.every((byte, index) => byte === b[index]);
}

/**
 * Enough of a key to recognise it by: its first twelve characters. A key in a packet
 * may be any text, so what is shown of it is made safe to show.
 */
export const short = (key) => visible([...String(key)].slice(0, 12).join('')) + '...';

function without(object, key) {
  return Object.fromEntries(Object.entries(object).filter(([name]) => name !== key));
}

function withContext(context, value) {
  const head = new TextEncoder().encode(context);
  const body = canonicalBytes(value);
  const bytes = new Uint8Array(head.length + body.length);
  bytes.set(head);
  bytes.set(body, head.length);
  return bytes;
}

/** The bytes that are signed: the context line, then the mandate without its signature. */
export const mandateBytes = (mandate) => withContext(MANDATE_CONTEXT, without(mandate, 'signature'));

/** The bytes that are sealed: the context line, then the packet without its seal. */
export const sealBytes = (packet) => withContext(SEAL_CONTEXT, without(packet, 'seal'));

let supported;
/** Can this runtime do Ed25519? Older browsers cannot. */
export async function available() {
  if (supported === undefined) {
    try {
      await subtle.importKey('raw', new Uint8Array(32).fill(1), { name: ALG }, false, ['verify']);
      supported = true;
    } catch {
      supported = false;
    }
  }
  return supported;
}

async function privateKey(text) {
  const seed = fromBase64(text, 32);
  if (seed === null) throw new SigningError('the private key is not 32 bytes in base64');
  const pkcs8 = new Uint8Array(PKCS8_PREFIX.length + 32);
  pkcs8.set(PKCS8_PREFIX);
  pkcs8.set(seed, PKCS8_PREFIX.length);
  return subtle.importKey('pkcs8', pkcs8, { name: ALG }, true, ['sign']);
}

/** The base64 public half of a base64 private key. */
export async function publicKeyOf(privateKeyText) {
  const jwk = await subtle.exportKey('jwk', await privateKey(privateKeyText));
  const padded = jwk.x.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (jwk.x.length % 4)) % 4);
  return toBase64(fromBase64(padded, 32));
}

async function signature(privateKeyText, message) {
  const key = await privateKey(privateKeyText);
  return {
    alg: ALG,
    public_key: await publicKeyOf(privateKeyText),
    value: toBase64(new Uint8Array(await subtle.sign({ name: ALG }, key, message))),
  };
}

async function holds(signed, message) {
  // An unreadable signature and a wrong one come to the same thing.
  try {
    if (signed.alg !== ALG) return false;
    const key = fromBase64(signed.public_key, 32);
    const value = fromBase64(signed.value, 64);
    if (key === null || value === null) return false;
    const imported = await subtle.importKey('raw', key, { name: ALG }, false, ['verify']);
    return await subtle.verify({ name: ALG }, imported, value, message);
  } catch {
    return false;
  }
}

/**
 * Add `mandate.signature` to the packet, signing with the base64 private key. With
 * `agentKey` (a base64 public key) the mandate first names that key as the agent key
 * the principal authorises. The mandate is signed before the packet is sealed,
 * because the seal covers the mandate's signature.
 */
export async function signMandate(packet, privateKeyText, agentKey) {
  const mandate = packet.mandate;
  if (typeof mandate !== 'object' || mandate === null) throw new SigningError('the packet has no mandate to sign');
  if (Object.hasOwn(packet, 'seal')) {
    throw new SigningError('the packet is already sealed, and a seal covers the mandate and its signature. '
      + 'Sign the mandate first, then seal the packet');
  }
  if (agentKey !== undefined) {
    if (!isPublicKey(agentKey)) throw new SigningError('the agent key is not an Ed25519 public key (32 bytes in base64)');
    mandate.agent.key = agentKey;
  }
  delete mandate.signature;
  mandate.signature = await signature(privateKeyText, mandateBytes(mandate));
  return packet;
}

/** Add `seal` to the packet, signing everything else in it with the base64 private key. */
export async function sealPacket(packet, privateKeyText) {
  delete packet.seal;
  packet.seal = await signature(privateKeyText, sealBytes(packet));
  return packet;
}

/** The agent key the packet's mandate names, or undefined. */
export const agentKeyOf = (packet) => packet.mandate?.agent?.key;

/** { status, message } for a mandate's signature. `trustedKeys` is a list of base64 public keys, or null. */
export async function checkSignature(mandate, trustedKeys = null) {
  const signed = mandate.signature;
  if (signed === undefined) return { status: UNSIGNED, message: 'The mandate carries no signature.' };
  if (!(await available())) {
    return { status: NOT_CHECKED, message: 'The mandate is signed, but this runtime cannot check Ed25519 signatures.' };
  }
  if (!(await holds(signed, mandateBytes(mandate)))) {
    return {
      status: NO_MATCH,
      message: 'The mandate in this packet is not the mandate that was signed. It was changed after it was signed, '
        + 'or the signature belongs to something else.',
    };
  }
  const key = signed.public_key;
  if (trustedKeys !== null && !trustedKeys.some((listed) => sameKey(key, listed))) {
    return {
      status: UNLISTED,
      message: 'The mandate has not been changed since it was signed, but it was signed by a key this forum has '
        + `not been told about (${short(key)}).`,
    };
  }
  return {
    status: VALID,
    message: `The mandate has not been changed since it was signed with the key ${short(key)} `
      + 'This does not show who holds that key.',
  };
}

/** { status, message } for a packet's seal. The seal is compared with the agent key the mandate names. */
export async function checkSeal(packet) {
  const seal = packet.seal;
  const named = agentKeyOf(packet);
  if (seal === undefined) {
    let message = 'The packet carries no seal.';
    if (named) {
      message += ' The mandate names an agent key, and nothing here shows that the packet came from the holder of that key.';
    }
    return { status: UNSEALED, message };
  }
  if (!(await available())) {
    return { status: NOT_CHECKED, message: 'The packet is sealed, but this runtime cannot check Ed25519 signatures.' };
  }
  if (!(await holds(seal, sealBytes(packet)))) {
    return {
      status: NO_MATCH,
      message: 'The packet is not the packet that was sealed. It was changed after it was sealed, or the seal '
        + 'belongs to something else.',
    };
  }
  const key = seal.public_key;
  if (named && !sameKey(key, named)) {
    return {
      status: NOT_NAMED,
      message: `The packet has not been changed since it was sealed, but it was sealed with the key ${short(key)} `
        + `The mandate names a different agent key (${short(named)}).`,
    };
  }
  let message = `The packet has not been changed since it was sealed with the key ${short(key)}`;
  if (named) message += ', the agent key the mandate names.';
  else if (Object.hasOwn(packet, 'mandate')) message += ' The mandate names no agent key to compare it with.';
  return { status: VALID, message: message + ' This does not show who holds that key.' };
}
