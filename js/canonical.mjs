// The canonical form of a packet: RFC 8785 (JSON Canonicalization Scheme), for the
// part of JSON that packets use. It shares no code with the Python reference; the two
// are held together by the conformance vectors.
//
// Packets may hold objects, arrays, strings, whole numbers, true, false and null. A
// whole number must lie between -(2^53 - 1) and 2^53 - 1, where RFC 8785 writes it as
// its decimal digits, so the floating-point part of RFC 8785 is never reached.

import { BadNumber } from './read.mjs';

export const MAX_INTEGER = Number.MAX_SAFE_INTEGER; // 2^53 - 1

export class CanonicalError extends Error {
  constructor(problems) {
    super(problems.join('; '));
    this.name = 'CanonicalError';
    this.problems = problems;
  }
}

const NUMBER_RULE = 'Every number in a packet must be a whole number between -(2^53 - 1) and 2^53 - 1; '
  + 'an amount with a fraction is written as text, for example "1499.50"';

const SHORT_ESCAPES = new Map([
  [0x08, '\\b'], [0x09, '\\t'], [0x0a, '\\n'], [0x0c, '\\f'], [0x0d, '\\r'], [0x22, '\\"'], [0x5c, '\\\\'],
]);

function loneSurrogate(text) {
  for (let i = 0; i < text.length; i++) {
    const unit = text.charCodeAt(i);
    if (unit >= 0xd800 && unit <= 0xdbff) {
      const next = text.charCodeAt(i + 1);
      if (next >= 0xdc00 && next <= 0xdfff) i++;
      else return unit;
    } else if (unit >= 0xdc00 && unit <= 0xdfff) return unit;
  }
  return null;
}

function writeString(text) {
  let out = '"';
  for (let i = 0; i < text.length; i++) {
    const unit = text.charCodeAt(i);
    if (SHORT_ESCAPES.has(unit)) out += SHORT_ESCAPES.get(unit);
    else if (unit < 0x20) out += '\\u' + unit.toString(16).padStart(4, '0');
    else out += text[i];
  }
  return out + '"';
}

// JavaScript compares strings by UTF-16 code unit, which is the order RFC 8785 asks for.
const byCodeUnit = (a, b) => (a < b ? -1 : a > b ? 1 : 0);

function walk(value, path, out, problems) {
  const where = path ? `'${path}'` : 'the top level';
  if (value === null) out.push('null');
  else if (value === true) out.push('true');
  else if (value === false) out.push('false');
  else if (value instanceof BadNumber) problems.push(`${where} is written ${value.token}. ${NUMBER_RULE}`);
  else if (typeof value === 'number') {
    if (!Number.isInteger(value) || Math.abs(value) > MAX_INTEGER) problems.push(`${where} is ${value}. ${NUMBER_RULE}`);
    else out.push(String(value + 0));
  } else if (typeof value === 'string') {
    const lone = loneSurrogate(value);
    if (lone === null) out.push(writeString(value));
    else problems.push(`${where} holds half of a surrogate pair (U+${lone.toString(16).toUpperCase()}), which is not a character`);
  } else if (Array.isArray(value)) {
    out.push('[');
    value.forEach((item, number) => {
      if (number) out.push(',');
      walk(item, `${path}[${number}]`, out, problems);
    });
    out.push(']');
  } else if (typeof value === 'object') {
    out.push('{');
    let first = true;
    for (const key of Object.keys(value).sort(byCodeUnit)) {
      if (loneSurrogate(key) !== null) {
        problems.push(`${where} has a key that holds half of a surrogate pair`);
        continue;
      }
      if (!first) out.push(',');
      first = false;
      out.push(writeString(key), ':');
      walk(value[key], path ? `${path}.${key}` : key, out, problems);
    }
    out.push('}');
  } else problems.push(`${where} is a ${typeof value}, which JSON cannot carry`);
}

/** Reasons why `value` has no canonical form; empty when it has one. */
export function faults(value) {
  const problems = [];
  walk(value, '', [], problems);
  return problems;
}

/** The RFC 8785 form of `value` as a string. */
export function canonicalText(value) {
  const out = [];
  const problems = [];
  walk(value, '', out, problems);
  if (problems.length) throw new CanonicalError(problems);
  return out.join('');
}

/** The RFC 8785 form of `value` as UTF-8: the bytes that are signed. */
export function canonicalBytes(value) {
  return new TextEncoder().encode(canonicalText(value));
}
