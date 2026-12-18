// A strict reader for the JSON text of a packet.
//
// JSON.parse is too forgiving for something that will be signed. It keeps the last of
// two members with the same name and says nothing, and it cannot tell 5000.0 from
// 5000. A second reader that kept the first member, or that kept the fraction, would
// be checking a different packet. So this reads the text itself:
//
//   * no member name twice in one object;
//   * a number written with a fraction or an exponent, or too large to carry exactly,
//     comes back as a BadNumber holding the text as written, so that the fault can be
//     reported with every other fault rather than stopping at the first;
//   * no byte order mark, nothing after the value but white space;
//   * at most MAX_DEPTH levels of nesting. The packet itself is level 1, and each
//     object or list inside another adds one.

export const MAX_DEPTH = 64;
const MAX_SAFE = BigInt(Number.MAX_SAFE_INTEGER);

export class ReadError extends Error {
  constructor(message) {
    super(message);
    this.name = 'ReadError';
  }
}

/** A number token a packet may not contain, kept as it was written. */
export class BadNumber {
  constructor(token) {
    this.token = token;
  }
}

const NUMBER = /-?(?:0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?/y;
const ESCAPES = { '"': '"', '\\': '\\', '/': '/', b: '\b', f: '\f', n: '\n', r: '\r', t: '\t' };
const HEX4 = /^[0-9a-fA-F]{4}$/;

export function readJson(text) {
  let at = 0;

  const fail = (what) => {
    throw new ReadError(`${what} at character ${at + 1}`);
  };

  const skipWhiteSpace = () => {
    for (;;) {
      const unit = text.charCodeAt(at);
      if (unit === 0x20 || unit === 0x09 || unit === 0x0a || unit === 0x0d) at++;
      else return;
    }
  };

  const string = () => {
    at++; // the opening quote
    let out = '';
    for (;;) {
      if (at >= text.length) fail('a string that is never closed');
      const ch = text[at];
      if (ch === '"') {
        at++;
        return out;
      }
      if (ch === '\\') {
        const next = text[at + 1];
        if (next === 'u') {
          const hex = text.slice(at + 2, at + 6);
          if (!HEX4.test(hex)) fail('a \\u escape without four hexadecimal digits');
          out += String.fromCharCode(parseInt(hex, 16));
          at += 6;
        } else if (Object.hasOwn(ESCAPES, next ?? '')) {
          out += ESCAPES[next];
          at += 2;
        } else fail('an escape that JSON does not have');
      } else if (ch.charCodeAt(0) < 0x20) fail('a control character inside a string');
      else {
        out += ch;
        at++;
      }
    }
  };

  const number = () => {
    NUMBER.lastIndex = at;
    const match = NUMBER.exec(text);
    if (!match) fail('something that is not a JSON value');
    at = NUMBER.lastIndex;
    const token = match[0];
    if (match[1] !== undefined || match[2] !== undefined) return new BadNumber(token);
    const size = BigInt(token);
    if (size > MAX_SAFE || size < -MAX_SAFE) return new BadNumber(token);
    return Number(token) + 0; // "-0" is the whole number 0
  };

  const literal = (word, result) => {
    if (text.startsWith(word, at)) {
      at += word.length;
      return result;
    }
    return fail('something that is not a JSON value');
  };

  const value = (depth) => {
    skipWhiteSpace();
    const ch = text[at];
    if ((ch === '{' || ch === '[') && depth > MAX_DEPTH) fail(`more than ${MAX_DEPTH} levels of nesting`);
    if (ch === '{') {
      at++;
      const object = {};
      const seen = new Set();
      skipWhiteSpace();
      if (text[at] === '}') {
        at++;
        return object;
      }
      for (;;) {
        skipWhiteSpace();
        if (text[at] !== '"') fail('a member without a name in quotes');
        const key = string();
        if (seen.has(key)) fail(`the member '${key}' given twice in one object`);
        seen.add(key);
        skipWhiteSpace();
        if (text[at] !== ':') fail('a member name with no colon after it');
        at++;
        // defineProperty, so that a member called "__proto__" is a member and nothing more.
        Object.defineProperty(object, key, {
          value: value(depth + 1), enumerable: true, writable: true, configurable: true,
        });
        skipWhiteSpace();
        if (text[at] === ',') at++;
        else if (text[at] === '}') {
          at++;
          return object;
        } else fail('an object that is never closed');
      }
    }
    if (ch === '[') {
      at++;
      const array = [];
      skipWhiteSpace();
      if (text[at] === ']') {
        at++;
        return array;
      }
      for (;;) {
        array.push(value(depth + 1));
        skipWhiteSpace();
        if (text[at] === ',') at++;
        else if (text[at] === ']') {
          at++;
          return array;
        } else fail('a list that is never closed');
      }
    }
    if (ch === '"') return string();
    if (ch === 't') return literal('true', true);
    if (ch === 'f') return literal('false', false);
    if (ch === 'n') return literal('null', null);
    return number();
  };

  if (text.charCodeAt(0) === 0xfeff) fail('a byte order mark');
  const result = value(1);
  skipWhiteSpace();
  if (at < text.length) fail('something after the end of the value');
  return result;
}
