"""What counts as white space, what counts as some text, and what is safe to print.

White space. One definition, used everywhere.

Programming languages disagree about white space, so this draft names the
characters: the 25 code points that have the Unicode property White_Space.

    U+0009 to U+000D, U+0020, U+0085, U+00A0, U+1680, U+2000 to U+200A,
    U+2028, U+2029, U+202F, U+205F, U+3000

Nothing else is white space here. U+001C to U+001F, U+200B and U+FEFF are not.
No Unicode normalisation and no case folding is applied anywhere.

Printing. A packet is written by one side of a dispute and read by the other
side or by a court. Whatever it holds may end up on an officer's screen, so
nothing from a packet is printed as it is if a terminal would act on it or if
it would change how the text around it is displayed. See visible().
"""

import re

WHITE_SPACE = "\u0009-\u000d\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000"
_RUN = re.compile(f"[{WHITE_SPACE}]+")
_SOMETHING_ELSE = re.compile(f"[^{WHITE_SPACE}]")


def squash(text):
    """Fold every run of white space to one space, and drop white space from both ends."""
    return _RUN.sub(" ", text).strip(" ")


def has_text(value):
    """True for a string with at least one character that is not white space."""
    return isinstance(value, str) and bool(_SOMETHING_ELSE.search(value))


# Characters from a packet that are never printed as they are.
_BELOW_SPACE = "\u0000-\u001f"        # control characters, the line feed and the tab among them
_OTHER_UNSAFE = (
    "\u007f-\u009f"                   # DEL and the second block of control characters
    "\u2028\u2029"                    # line separator and paragraph separator
    "\u202a-\u202e\u2066-\u2069"      # embeddings, overrides and isolates, which reorder text
    "\ud800-\udfff"                   # half of a surrogate pair, which cannot be written out
    "\U000e0000-\U000e007f"           # tag characters, which cannot be seen
)
_UNSAFE = re.compile(f"[{_BELOW_SPACE}{_OTHER_UNSAFE}]")
_UNSAFE_IN_JSON = re.compile(f"[{_OTHER_UNSAFE}]")  # JSON text already escapes what is below U+0020


def visible(text):
    """`text` with every unsafe character written out as <U+XXXX>, for showing to a person.

    A terminal obeys escape sequences: text from a packet could otherwise clear
    the screen, rewrite a line already shown, or start a new line that looks
    like the checker's own. A direction override can make a line read
    differently from what it holds. So control characters (line feed and tab
    included), the line and paragraph separators, the characters that embed,
    override or isolate the direction of text, tag characters and half
    surrogate pairs are all replaced.

    The marks ordinary right-to-left text uses (U+200E, U+200F, U+061C) and
    the zero-width joiners many scripts need are left alone.
    """
    return _UNSAFE.sub(lambda found: f"<U+{ord(found.group()):04X}>", str(text))


def count_unsafe(value):
    """How many characters visible() would replace, in every string and key of a JSON value."""
    if isinstance(value, str):
        return len(_UNSAFE.findall(value))
    if isinstance(value, dict):
        return sum(count_unsafe(key) + count_unsafe(item) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return sum(count_unsafe(item) for item in value)
    return 0


def _json_escape(found):
    code = ord(found.group())
    if code > 0xFFFF:  # JSON writes a character beyond U+FFFF as a pair
        code -= 0x10000
        return f"\\u{0xD800 + (code >> 10):04x}\\u{0xDC00 + (code & 0x3FF):04x}"
    return f"\\u{code:04x}"


def json_safe(json_text):
    """JSON text with every unsafe character written as a \\uXXXX escape.

    The JSON still means the same, so a program reading it gets every
    identifier exactly as the packet wrote it, and a person looking at it in a
    terminal is not at the mercy of what the packet holds. Unsafe characters
    can only occur inside strings, so replacing them wherever they are is safe.
    """
    return _UNSAFE_IN_JSON.sub(_json_escape, json_text)
