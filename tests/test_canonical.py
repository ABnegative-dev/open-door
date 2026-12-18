"""The canonical form (RFC 8785) for the JSON that packets use. Every expected value is worked out by hand."""

import json
import unittest

from opendoor.canonical import MAX_INTEGER, CanonicalError, canonical, faults


class CanonicalForm(unittest.TestCase):
    def test_tokens_are_packed_and_keys_sorted_at_every_level(self):
        value = {"b": [1, {"z": None, "a": True}], "a": {"d": False, "c": []}, "": {}}
        self.assertEqual(
            canonical(value),
            b'{"":{},"a":{"c":[],"d":false},"b":[1,{"a":true,"z":null}]}',
        )

    def test_arrays_keep_their_order(self):
        self.assertEqual(canonical(["b", "a", 2, 1]), b'["b","a",2,1]')

    def test_output_is_utf8_and_non_ascii_is_not_escaped(self):
        self.assertEqual(canonical({"€": "é"}), b'{"\xe2\x82\xac":"\xc3\xa9"}')
        self.assertEqual(canonical("न्याय"), '"न्याय"'.encode("utf-8"))
        # U+2028 and U+007F are escaped by some JSON writers. RFC 8785 writes them as they are.
        self.assertEqual(canonical("\u2028\x7f"), b'"\xe2\x80\xa8\x7f"')

    def test_keys_are_sorted_by_utf16_code_unit_not_by_code_point(self):
        # The example in RFC 8785, section 3.2.3. U+1F600 is written in UTF-16 as D83D DE00, so it
        # sorts before U+FB33, although its code point is the larger of the two.
        value = json.loads(
            '{"\\u20ac": "Euro Sign", "\\r": "Carriage Return", '
            '"\\ufb33": "Hebrew Letter Dalet With Dagesh", "1": "One", '
            '"\\ud83d\\ude00": "Emoji: Grinning Face", "\\u0080": "Control", '
            '"\\u00f6": "Latin Small Letter O With Diaeresis"}'
        )
        expected = (
            '{"\\r":"Carriage Return","1":"One","\u0080":"Control",'
            '"\u00f6":"Latin Small Letter O With Diaeresis","\u20ac":"Euro Sign",'
            '"\U0001f600":"Emoji: Grinning Face","\ufb33":"Hebrew Letter Dalet With Dagesh"}'
        )
        self.assertEqual(canonical(value), expected.encode("utf-8"))
        self.assertLess("\ufb33", "\U0001f600")  # by code point the order would be the other way
        self.assertEqual(
            canonical({"\U0001f600": 1, "\ufb33": 2}), '{"\U0001f600":1,"\ufb33":2}'.encode("utf-8")
        )

    def test_string_escapes(self):
        # The string in the example of RFC 8785, section 3.2.2.
        text = json.loads('"\\u20ac$\\u000F\\u000aA\'\\u0042\\u0022\\u005c\\\\\\"\\/"')
        self.assertEqual(text, "\u20ac$\x0f\nA'B\"\\\\\"/")
        self.assertEqual(canonical(text), '"\u20ac$\\u000f\\nA\'B\\"\\\\\\\\\\"/"'.encode("utf-8"))

    def test_every_control_character_is_escaped_and_nothing_else_is(self):
        short = {8: "\\b", 9: "\\t", 10: "\\n", 12: "\\f", 13: "\\r"}
        for code in range(0x20):
            expected = short.get(code, "\\u%04x" % code)
            self.assertEqual(canonical(chr(code)), ('"' + expected + '"').encode("ascii"), code)
        self.assertEqual(canonical("\x00\x1b[31m\x1f"), b'"\\u0000\\u001b[31m\\u001f"')
        # Nothing at or above U+0020 is escaped except the double quote and the backslash.
        self.assertEqual(canonical(" /<>&'\x7f\x80\x9f"), "\" /<>&'\x7f\x80\x9f\"".encode("utf-8"))

    def test_whole_numbers_are_written_as_their_digits(self):
        self.assertEqual(canonical([0, -1, 1499, MAX_INTEGER, -MAX_INTEGER]),
                         b"[0,-1,1499,9007199254740991,-9007199254740991]")
        self.assertEqual(canonical(json.loads("-0")), b"0")

    def test_true_and_false_are_not_numbers(self):
        self.assertEqual(canonical([True, False, 1, 0]), b"[true,false,1,0]")

    def test_numbers_with_a_fraction_or_an_exponent_have_no_canonical_form(self):
        for text in ("1499.5", "5000.0", "5e3", "-0.0", "1E400"):
            with self.assertRaises(CanonicalError, msg=text):
                canonical({"amount": json.loads(text)})
        problems = faults({"assertions": [{"value": {"amount": 1499.5}}]})
        self.assertEqual(len(problems), 1)
        self.assertIn("'assertions[0].value.amount' is 1499.5", problems[0])
        self.assertIn('"1499.50"', problems[0])

    def test_whole_numbers_beyond_the_exact_range_have_no_canonical_form(self):
        for value in (MAX_INTEGER + 1, -MAX_INTEGER - 1, 10 ** 30):
            with self.assertRaises(CanonicalError):
                canonical([value])
        self.assertIn("'[0]' is 9007199254740992", faults([2 ** 53])[0])

    def test_half_a_surrogate_pair_has_no_canonical_form(self):
        lone = json.loads('"\\ud83d"')
        for value in (lone, {"statement": "x" + lone}, {lone: 1}):
            with self.assertRaises(CanonicalError):
                canonical(value)
        self.assertIn("U+D83D", faults({"statement": lone})[0])
        self.assertEqual(canonical(json.loads('"\\ud83d\\ude00"')), "\"\U0001f600\"".encode("utf-8"))

    def test_only_json_values_have_a_canonical_form(self):
        for value in ({1: "a"}, {"a": b"bytes"}, {"a": {1, 2}}, object()):
            with self.assertRaises(CanonicalError):
                canonical(value)

    def test_every_fault_is_listed(self):
        problems = faults({"a": 1.5, "b": [2 ** 60, {"c": 2.5}]})
        self.assertEqual(len(problems), 3)
        self.assertEqual(faults({"a": [1, "two", None, True, {"b": {}}]}), [])

    def test_the_form_does_not_depend_on_how_the_object_was_built(self):
        one = {"b": 1, "a": {"y": [1, 2], "x": "é"}}
        two = {"a": {"x": "é", "y": [1, 2]}, "b": 1}
        self.assertEqual(canonical(one), canonical(two))
        self.assertEqual(canonical(json.loads(canonical(one))), canonical(one))


if __name__ == "__main__":
    unittest.main()
