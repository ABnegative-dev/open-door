// What counts as white space, what counts as some text, and what is safe to show.
//
// White space. Programming languages disagree about it, so the draft names the
// characters: the 25 code points with the Unicode property White_Space, and
// nothing else. U+001C to U+001F, U+200B and U+FEFF are not white space here.
// No Unicode normalisation and no case folding is applied anywhere.
//
// Showing. A packet is written by one side of a dispute and read by the other
// side or by a court. Nothing from a packet is shown as it is if a terminal
// would act on it or if it would change how the text around it is displayed.

const WS = '\\u0009-\\u000d\\u0020\\u0085\\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000';
const RUN_OF_WHITE_SPACE = new RegExp(`[${WS}]+`, 'g');
const NOT_WHITE_SPACE = new RegExp(`[^${WS}]`);

/** Collapse every run of white space to one space, and drop it at the ends. */
export function squash(text) {
  return text.replace(RUN_OF_WHITE_SPACE, ' ').replace(/^ | $/g, '');
}

/** True for a string with at least one character that is not white space. */
export const hasText = (value) => typeof value === 'string' && NOT_WHITE_SPACE.test(value);

// Characters from a packet that are never shown as they are. With the "u" flag a
// range of surrogates matches only half of a pair; a whole pair is one character.
const OTHER_UNSAFE = '\\u007f-\\u009f' // DEL and the second block of control characters
  + '\\u2028\\u2029' // line separator and paragraph separator
  + '\\u202a-\\u202e\\u2066-\\u2069' // embeddings, overrides and isolates, which reorder text
  + '\\ud800-\\udfff' // half of a surrogate pair, which cannot be written out
  + '\\u{e0000}-\\u{e007f}'; // tag characters, which cannot be seen
const UNSAFE = new RegExp(`[\\u0000-\\u001f${OTHER_UNSAFE}]`, 'gu');
const UNSAFE_IN_JSON = new RegExp(`[${OTHER_UNSAFE}]`, 'gu'); // JSON text already escapes what is below U+0020

const hex = (code, upper) => {
  const digits = code.toString(16).padStart(4, '0');
  return upper ? digits.toUpperCase() : digits;
};

/**
 * `text` with every unsafe character written out as <U+XXXX>, for showing to a person.
 *
 * Control characters (line feed and tab included), the line and paragraph separators,
 * the characters that embed, override or isolate the direction of text, tag characters
 * and half surrogate pairs are replaced. The marks ordinary right-to-left text uses
 * (U+200E, U+200F, U+061C) and the zero-width joiners many scripts need are left alone.
 */
export function visible(text) {
  return String(text).replace(UNSAFE, (found) => `<U+${hex(found.codePointAt(0), true)}>`);
}

/**
 * JSON text with every unsafe character written as a \uXXXX escape. The JSON still
 * means the same, so a program reading it gets every identifier exactly as the packet
 * wrote it. Unsafe characters can only occur inside strings, so this is safe to do
 * wherever they are.
 */
export function jsonSafe(jsonText) {
  return jsonText.replace(UNSAFE_IN_JSON, (found) => {
    const code = found.codePointAt(0);
    if (code <= 0xffff) return `\\u${hex(code)}`;
    const rest = code - 0x10000; // JSON writes a character beyond U+FFFF as a pair
    return `\\u${hex(0xd800 + (rest >> 10))}\\u${hex(0xdc00 + (rest & 0x3ff))}`;
  });
}
