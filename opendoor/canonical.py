"""The canonical form of a packet: RFC 8785, the JSON Canonicalization Scheme (JCS).

Two parties can check each other's signatures only if both turn the same
packet into the same bytes. RFC 8785 says how: the members of every object in
a fixed order, one way to write each string, nothing between the tokens, and
UTF-8.

Packets use part of JSON: objects, arrays, strings, whole numbers, true, false
and null. A number with a fraction or an exponent is not allowed anywhere in a
packet (an amount with a fraction is written as text, such as "1499.50"), and
a whole number must lie between -(2**53 - 1) and 2**53 - 1. In that range
RFC 8785 writes a whole number as its decimal digits, so the part of RFC 8785
that deals with floating-point numbers is never reached. That is how this
draft avoids it.

The rules, as implemented below:

* object members are sorted by their keys, comparing keys as sequences of
  UTF-16 code units (RFC 8785 section 3.2.3). This differs from sorting by
  code point when a key holds a character outside the Basic Multilingual
  Plane;
* a string is written between double quotes with these escapes and no others:
  backslash and double quote are preceded by a backslash; U+0008, U+0009,
  U+000A, U+000C and U+000D are written as the two characters backslash-b,
  -t, -n, -f and -r; any other character below U+0020 is written as
  backslash-u and four lower-case hexadecimal digits. Every other character is
  written as itself (section 3.2.2.2);
* half of a surrogate pair on its own is an error, as RFC 8785 requires;
* there is no white space between tokens, and the result is UTF-8.

No Unicode normalisation is applied. Strings are signed as they were written.
"""

MAX_INTEGER = 2 ** 53 - 1
# Every reader must accept 32 levels of nesting and may refuse more. This one refuses more than
# 64. The packet itself is level 1; each object or array inside another adds one.
MAX_NESTING = 64

_SHORT_ESCAPES = {
    0x08: "\\b", 0x09: "\\t", 0x0A: "\\n", 0x0C: "\\f", 0x0D: "\\r", 0x22: '\\"', 0x5C: "\\\\",
}


class CanonicalError(ValueError):
    """Raised when a value has no canonical form. `problems` lists every fault found."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


def _utf16(key):
    return key.encode("utf-16-be", "surrogatepass")


def _lone_surrogate(text):
    """The first lone surrogate in `text`, or None. Python keeps a full pair as one character."""
    for character in text:
        if 0xD800 <= ord(character) <= 0xDFFF:
            return character
    return None


def _string(text):
    out = ['"']
    for character in text:
        code = ord(character)
        if code in _SHORT_ESCAPES:
            out.append(_SHORT_ESCAPES[code])
        elif code < 0x20:
            out.append("\\u%04x" % code)
        else:
            out.append(character)
    out.append('"')
    return "".join(out)


def _member(path, key):
    return f"{path}.{key}" if path else key


def _walk(value, path, out, problems, level=1):
    """Append the canonical text of `value` to `out`, and any faults to `problems`."""
    where = f"'{path}'" if path else "the top level"
    if isinstance(value, (list, tuple, dict)) and level > MAX_NESTING:
        problems.append(f"{where} is nested more than {MAX_NESTING} levels deep")
        return
    if value is None:
        out.append("null")
    elif value is True:
        out.append("true")
    elif value is False:
        out.append("false")
    elif isinstance(value, int):
        if abs(value) > MAX_INTEGER:
            problems.append(
                f"{where} is {value}, which is outside the whole numbers every JSON reader "
                f"carries exactly ({-MAX_INTEGER} to {MAX_INTEGER})"
            )
        out.append(str(value))
    elif isinstance(value, float):
        problems.append(
            f"{where} is {value!r}, a number with a fraction or an exponent. Every number in a "
            "packet must be a whole number; an amount with a fraction is written as text, "
            'for example "1499.50"'
        )
    elif isinstance(value, str):
        lone = _lone_surrogate(value)
        if lone:
            problems.append(f"{where} holds half of a surrogate pair (U+{ord(lone):04X}), "
                            "which is not a character")
        else:
            out.append(_string(value))
    elif isinstance(value, (list, tuple)):
        out.append("[")
        for number, item in enumerate(value):
            if number:
                out.append(",")
            _walk(item, f"{path}[{number}]", out, problems, level + 1)
        out.append("]")
    elif isinstance(value, dict):
        keys = []
        for key in value:
            if not isinstance(key, str):
                problems.append(f"{where} has a key that is not text ({key!r})")
            elif _lone_surrogate(key):
                problems.append(f"{where} has a key that holds half of a surrogate pair")
            else:
                keys.append(key)
        out.append("{")
        for number, key in enumerate(sorted(keys, key=_utf16)):
            if number:
                out.append(",")
            out.append(_string(key))
            out.append(":")
            _walk(value[key], _member(path, key), out, problems, level + 1)
        out.append("}")
    else:
        problems.append(f"{where} is a {type(value).__name__}, which JSON cannot carry")


def faults(value):
    """Plain-language reasons why `value` has no canonical form; empty when it has one."""
    problems = []
    _walk(value, "", [], problems)
    return problems


def canonical(value):
    """The RFC 8785 form of `value`, as bytes. Raises CanonicalError if it has none."""
    out, problems = [], []
    _walk(value, "", out, problems)
    if problems:
        raise CanonicalError(problems)
    return "".join(out).encode("utf-8")
