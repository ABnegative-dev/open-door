"""The rules two independent readers of the draft could otherwise disagree about.

Dates, white space, base64, how named values are compared, how deep a packet
may nest, and how the JSON text is read. Each is stated in SPEC.md and has a
conformance vector; these tests pin the reference checker to the same rules.
"""

import json
import unittest

from opendoor import canonical, signing, text
from opendoor.packet import PacketError, check, is_date, problems_in, read_json
from opendoor.validate import INCONSISTENT, NOWHERE, QUOTE, validate
from tests.test_opendoor import MALFORMED, PacketCase, agent_packet, clean_packet, run_cli

PAGES = {"letter": ["Letter dated 01.02.2026.\n\nThe sum due is Rs. 5,000\nin all.\n", "Second page.\n"]}


def kinds(result):
    return sorted(finding["kind"] for finding in result["findings"])


def quoting(page, quote):
    """The findings when a one-assertion packet quotes `quote` from a page reading `page`."""
    packet = clean_packet()
    packet["assertions"][0]["evidence"][0]["quote"] = quote
    return kinds(validate(check(packet), pages={"letter": [page, "Second page."]}))


class Dates(unittest.TestCase):
    def test_a_date_is_ten_ascii_characters_and_a_real_day(self):
        for good in ("2026-02-01", "2028-02-29", "0001-01-01", "9999-12-31"):
            self.assertTrue(is_date(good), good)
        for bad in ("2026-W01-1", "2026-02-30", "2027-02-29", "0000-01-01", "2026-2-1", "20260201",
                    "2026/02/01", "2026-02-01\n", " 2026-02-01", "2026-02-01T00:00:00",
                    "\u0662\u0660\u0662\u0666-\u0660\u0662-\u0660\u0661", 20260201, None):
            self.assertFalse(is_date(bad), bad)

    def test_a_week_date_makes_the_packet_malformed(self):
        packet = agent_packet()
        packet["filed_on"] = "2026-W10-1"
        self.assertIn("'filed_on', when given, must be a date written YYYY-MM-DD", problems_in(packet))


class WhiteSpace(unittest.TestCase):
    def test_exactly_twenty_five_characters_are_white_space(self):
        spaces = [chr(c) for c in range(0x110000) if not text.has_text(chr(c))]
        self.assertEqual(len(spaces), 25)
        self.assertEqual(
            [f"{ord(c):04X}" for c in spaces],
            ["0009", "000A", "000B", "000C", "000D", "0020", "0085", "00A0", "1680", "2000",
             "2001", "2002", "2003", "2004", "2005", "2006", "2007", "2008", "2009", "200A",
             "2028", "2029", "202F", "205F", "3000"])

    def test_squash_folds_runs_and_trims(self):
        self.assertEqual(text.squash("\u3000 Rs.\u00a05,000\r\n\tin\u2003all \u2029"), "Rs. 5,000 in all")
        self.assertEqual(text.squash("a\u001fb\u200bc\ufeffd"), "a\u001fb\u200bc\ufeffd")

    def test_a_quote_is_found_across_a_line_break_and_a_no_break_space(self):
        self.assertEqual(quoting("The sum due is Rs. 5,000\nin all.", "Rs. 5,000 in all."), [])
        self.assertEqual(quoting("The sum due is Rs.\u00a05,000 in all.", "Rs. 5,000 in all."), [])

    def test_characters_that_only_look_like_space_do_not_match_a_space(self):
        for almost in ("\u001f", "\ufeff", "\u200b"):
            page = f"The sum due is Rs.{almost}5,000 in all."
            self.assertEqual(quoting(page, "Rs. 5,000 in all."), [QUOTE], repr(almost))

    def test_matching_is_otherwise_exact(self):
        self.assertEqual(quoting("The sum due is Rs. 5,000 in all.", "the sum due"), [QUOTE])
        # U+00E9 on the page, e followed by U+0301 in the quote: no normalisation is applied.
        self.assertEqual(quoting("Caf\u00e9 bill, Rs. 5,000.", "Cafe\u0301 bill"), [QUOTE])

    def test_text_of_white_space_only_is_no_text(self):
        packet = clean_packet()
        packet["assertions"][0]["statement"] = "\u00a0\u2003\n"
        self.assertIn("assertion a1 has no 'statement'", problems_in(packet))
        packet = clean_packet()
        packet["assertions"][0]["statement"] = "\u001f"
        self.assertEqual(problems_in(packet), [])

    def test_optional_text_must_be_text_when_given(self):
        for breakage in (
            lambda p: p.update(note=5),
            lambda p: p["prepared_by"].update(tool=["a tool"]),
            lambda p: p["human_review"].update(statement=True),
            lambda p: p["forum"].update(checklist=1),
            lambda p: p["assertions"][0]["value"].update(currency=356),
            lambda p: p["assertions"][0]["value"].update(text={"words": "x"}),
            lambda p: p["checklist_claims"][0].update(note=0),
        ):
            packet = clean_packet()
            breakage(packet)
            self.assertEqual(len(problems_in(packet)), 1, problems_in(packet))
        packet = clean_packet()
        packet.update(note="")
        packet["prepared_by"]["tool"] = ""
        self.assertEqual(problems_in(packet), [])


class NamedValues(unittest.TestCase):
    def found(self, field, one, other):
        packet = clean_packet()
        first, second = packet["assertions"]
        first["value"] = {"name": "thing", field: one}
        second["value"] = {"name": "thing", field: other}
        return kinds(validate(check(packet)))

    def test_amounts_are_the_same_when_they_are_the_same_decimal(self):
        self.assertEqual(self.found("amount", 1499, "1499.00"), [])
        self.assertEqual(self.found("amount", "1499", "1499.0"), [])
        self.assertEqual(self.found("amount", 0, "-0.0"), [])
        self.assertEqual(self.found("amount", 1499, "1499.01"), [INCONSISTENT])

    def test_other_fields_are_the_same_when_they_are_written_the_same(self):
        self.assertEqual(self.found("currency", "INR", "INR"), [])
        self.assertEqual(self.found("currency", "INR", "inr"), [INCONSISTENT])
        self.assertEqual(self.found("text", "Order 1", "Order  1"), [INCONSISTENT])
        self.assertEqual(self.found("text", "1", "\u0661"), [INCONSISTENT])
        self.assertEqual(self.found("date", "2026-02-01", "2026-02-02"), [INCONSISTENT])


class Base64(unittest.TestCase):
    KEY = "11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo="

    def test_a_key_is_standard_base64_with_padding(self):
        self.assertTrue(signing.is_public_key(self.KEY))
        for bad in (self.KEY[:-1], self.KEY + "\n", " " + self.KEY, self.KEY[:20] + "\n" + self.KEY[20:],
                    self.KEY.replace("/", "_"), self.KEY[:-4], self.KEY + "AAAA", "", None, 5):
            self.assertFalse(signing.is_public_key(bad), repr(bad))

    def test_keys_are_compared_as_bytes(self):
        # The last character before the padding carries two bits that are not part of the key.
        other_spelling = self.KEY[:-2] + "p="
        self.assertNotEqual(other_spelling, self.KEY)
        self.assertTrue(signing.is_public_key(other_spelling))
        self.assertTrue(signing.same_key(self.KEY, other_spelling))
        self.assertFalse(signing.same_key(self.KEY, "PUAXw+hDiVqStwqnTRt+vJyYLM8uxJaMwM1V8Sr0Zgw="))

    def test_an_unpadded_agent_key_makes_the_packet_malformed(self):
        packet = agent_packet()
        packet["mandate"]["agent"]["key"] = self.KEY[:-1]
        self.assertEqual(len(problems_in(packet)), 1)
        self.assertIn("mandate.agent.key", problems_in(packet)[0])

    def test_a_signature_that_cannot_be_read_is_well_formed(self):
        packet = agent_packet()
        packet["mandate"]["signature"] = {"alg": "Ed25519", "public_key": self.KEY, "value": "not base64"}
        packet["seal"] = {"alg": "something else", "public_key": "x", "value": "y"}
        self.assertEqual(problems_in(packet), [])
        result = validate(packet)
        expected = signing.NO_MATCH if signing.available() else signing.NOT_CHECKED
        self.assertEqual(result["mandate_signature"]["status"], expected)
        self.assertEqual(result["seal"]["status"], expected)


class Nesting(unittest.TestCase):
    def nested(self, levels):
        """A packet whose deepest value sits `levels` levels down, counting the packet as 1."""
        packet = clean_packet()
        inner = "end"
        for _ in range(levels - 1):
            inner = [inner]
        packet["extension"] = inner
        return packet

    def test_thirty_two_levels_are_accepted_and_the_limit_is_sixty_four(self):
        self.assertEqual(problems_in(self.nested(32)), [])
        self.assertEqual(problems_in(self.nested(canonical.MAX_NESTING)), [])
        problems = problems_in(self.nested(canonical.MAX_NESTING + 1))
        self.assertEqual(len(problems), 1)
        self.assertIn("nested more than 64 levels deep", problems[0])

    def test_very_deep_text_is_refused_without_falling_over(self):
        deep = '{"extension": ' + "[" * 10000 + "]" * 10000 + "}"
        with self.assertRaises(PacketError):
            check(read_json(deep))


class JsonText(PacketCase):
    def test_what_the_reader_refuses(self):
        good = json.dumps(clean_packet())
        self.assertEqual(problems_in(read_json(good)), [])
        self.assertEqual(problems_in(read_json(" \t\r\n" + good + "\n ")), [])
        for name, bad in (
            ("a byte order mark", "\ufeff" + good),
            ("a trailing comma", good[:-1] + ",}"),
            ("something after the value", good + " {}"),
            ("a raw control character in a string", good.replace("The sum due", "The\tsum due", 1)),
            ("a comment", "// packet\n" + good),
            ("single quotes", good.replace('"packet_version"', "'packet_version'")),
            ("Infinity", good.replace('"amount": 5000', '"amount": -Infinity')),
            ("a no-break space between tokens", good.replace('{"packet_version"', '{\u00a0"packet_version"')),
            ("a name given twice", good[:-1] + ', "filer": {"id": "x", "jurisdiction": "y"}}'),
        ):
            with self.assertRaises(PacketError, msg=name):
                read_json(bad)

    def test_numbers_are_judged_by_how_they_are_written(self):
        good = json.dumps(clean_packet())
        for written, well_formed in (("5000", True), ("-0", True), ("9007199254740991", True),
                                     ("-9007199254740991", True), ("5000.0", False), ("5e3", False),
                                     ("5E3", False), ("1499.5", False), ("9007199254740992", False),
                                     ("-9007199254740992", False)):
            packet = read_json(good.replace('"amount": 5000', '"amount": ' + written))
            self.assertEqual(problems_in(packet) == [], well_formed, written)
        # -0 is the whole number 0 and is written 0 in the canonical form.
        self.assertEqual(canonical.canonical(read_json('{"amount": -0}')), b'{"amount":0}')

    def test_a_file_that_is_not_utf8_or_starts_with_a_byte_order_mark_is_malformed(self):
        good = json.dumps(clean_packet()).encode("utf-8")
        for name, raw in (("byte order mark", b"\xef\xbb\xbf" + good),
                          ("Latin-1", good.replace(b"Nowhere", b"Nowh\xe8re")),
                          ("UTF-16", json.dumps(clean_packet()).encode("utf-16"))):
            path = self.write("")
            with open(path, "wb") as handle:
                handle.write(raw)
            code, _, err = run_cli("validate", path)
            self.assertEqual(code, MALFORMED, name)
            self.assertIn("not a well-formed packet", err, name)

    def test_json_output_for_a_malformed_packet_is_still_json(self):
        broken = clean_packet()
        del broken["documents"]
        code, out, err = run_cli("validate", self.write(broken), "--json")
        self.assertEqual((code, err), (MALFORMED, ""))
        answer = json.loads(out)
        self.assertIs(answer["well_formed"], False)
        self.assertIn("'documents' is missing or is not a list", answer["malformed"])
        code, out, _ = run_cli("validate", self.write(clean_packet()), "--json")
        self.assertEqual(code, 0)
        self.assertIs(json.loads(out)["well_formed"], True)


class PapersInHand(unittest.TestCase):
    """validate() can be given the page text directly, as the conformance vectors do."""

    def test_page_text_given_directly(self):
        result = validate(check(clean_packet()), pages=PAGES)
        self.assertEqual(result["findings"], [])
        self.assertTrue(result["papers_supplied"])
        # No digest was given, so the one document's hash was not compared.
        self.assertEqual(result["not_checked"], {"quotes": 0, "hashes": 1, "mandate_dates": 0, "ceiling": 0})

    def test_a_digest_is_compared_when_given(self):
        packet = check(clean_packet())
        listed = packet["documents"][0]["sha256"]
        result = validate(packet, pages=PAGES, digests={"letter": listed.upper()})
        self.assertEqual((result["findings"], result["not_checked"]["hashes"]), ([], 0))
        result = validate(packet, pages=PAGES, digests={"letter": "0" * 64})
        self.assertEqual(kinds(result), [NOWHERE])
        self.assertEqual(result["untraceable"], ["a1", "a2"])
        self.assertEqual(result["findings"][0]["document_id"], "letter")

    def test_a_listed_document_that_was_not_supplied(self):
        result = validate(check(clean_packet()), pages={})
        self.assertEqual(kinds(result), [NOWHERE])
        self.assertEqual((result["traceable"], result["assertions"]), (0, 2))

    def test_fewer_pages_of_text_than_the_pointer_cites(self):
        result = validate(check(clean_packet()), pages={"letter": []})
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["not_checked"]["quotes"], 1)


if __name__ == "__main__":
    unittest.main()
