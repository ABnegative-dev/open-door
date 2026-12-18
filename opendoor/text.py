"""What counts as white space, and what counts as some text. One definition, used everywhere.

Programming languages disagree about white space, so this draft names the
characters: the 25 code points that have the Unicode property White_Space.

    U+0009 to U+000D, U+0020, U+0085, U+00A0, U+1680, U+2000 to U+200A,
    U+2028, U+2029, U+202F, U+205F, U+3000

Nothing else is white space here. U+001C to U+001F, U+200B and U+FEFF are not.
No Unicode normalisation and no case folding is applied anywhere.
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
