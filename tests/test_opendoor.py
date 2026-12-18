"""Open Door: the packet checker, make-packet, and the example packets."""

import contextlib
import filecmp
import hashlib
import io
import json
import os
import re
import tempfile
import unittest

from canary.plan import load_answer_key
from opendoor import signing
from opendoor.cli import MALFORMED, main
from opendoor.packet import PacketError, check, load_packet, problems_in
from opendoor.summary import summarise
from opendoor.validate import (
    CANT_TRACE, CONTRADICTED, INCONSISTENT, MANDATE, NOWHERE, QUOTE, SEAL, SIGNATURE, render, validate,
)
from scripts import build_examples

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "checkslip", "sample")
PACKETS = os.path.join(ROOT, "examples", "packets")
BUNDLES = [f"CS-{n:04d}" for n in range(1, 13)]

# What `validate --docs` reports for each example. The same table is in examples/packets/README.md.
MANDATE_EXAMPLES = ["M-01", "M-02", "M-03", "M-04", "M-05", "M-06"]
# Examples that are signed and sealed. Their committed output needs the optional `cryptography` library.
SIGNED_EXAMPLES = ["CS-0004", "CS-0005", "CS-0011"] + MANDATE_EXAMPLES
EXAMPLES = BUNDLES + MANDATE_EXAMPLES
EXPECTED = {example: {} for example in EXAMPLES}
EXPECTED["CS-0002"] = {NOWHERE: 1}
EXPECTED["CS-0006"] = {QUOTE: 1}
EXPECTED["M-02"] = {MANDATE: 1}
EXPECTED["M-03"] = {QUOTE: 1, MANDATE: 1, CONTRADICTED: 1}
EXPECTED["M-04"] = {SIGNATURE: 1}
EXPECTED["M-05"] = {SEAL: 1}
EXPECTED["M-06"] = {SEAL: 1}
EXPECTED_SCORE = {example: None for example in EXAMPLES}
EXPECTED_SCORE.update({"CS-0002": (7, 8), "CS-0006": (8, 9), "M-03": (8, 9)})

LETTER = "Letter dated 01.02.2026.\n\nThe sum due is Rs. 5,000\nin all.\n\fSecond page.\n\f"


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def mandate():
    return {
        "principal": "filer-test",
        "agent": {"name": "test agent", "operator": "test operator"},
        "scope": {"forums": ["test-forum"], "respondent": "A merchant", "matter": "Recover one charge.",
                  "ceiling": {"amount": 5000, "currency": "INR", "of": "sum_due"}},
        "may_settle": {"allowed": False},
        "issued": "2026-01-01", "expires": "2026-06-30",
        "revocation": "Ask the principal.",
        "answerable": {"who": "operator"},
    }


def agent_packet():
    packet = clean_packet()
    packet["prepared_by"] = {"mode": "agent_on_instruction", "tool": "test agent"}
    packet["filed_on"] = "2026-03-01"
    packet["mandate"] = mandate()
    return packet


def clean_packet():
    return {
        "packet_version": "0.2",
        "filer": {"id": "filer-test", "jurisdiction": "Nowhere (test)"},
        "prepared_by": {"mode": "person"},
        "human_review": {"reviewed": True, "statement": "I have read this."},
        "forum": {"id": "test-forum", "case_type": "complaint"},
        "relief_sought": ["Pay Rs. 5,000."],
        "assertions": [
            {"id": "a1", "type": "amount", "statement": "The sum due is Rs. 5,000.",
             "value": {"name": "sum_due", "amount": 5000, "currency": "INR"},
             "evidence": [{"document_id": "letter", "page": 1, "quote": "The sum due is Rs. 5,000 in all."}]},
            {"id": "a2", "type": "date", "statement": "The letter is dated 01.02.2026.",
             "value": {"name": "letter_date", "date": "2026-02-01"},
             "evidence": [{"document_id": "letter", "pages": [1, 2], "paragraph": 1}]},
        ],
        "documents": [
            {"id": "letter", "title": "Letter", "file": "letter.txt", "page_count": 2,
             "sha256": hashlib.sha256(LETTER.encode("utf-8")).hexdigest()},
        ],
        "checklist_claims": [
            {"item": 1, "answer": "in_order", "evidence": [{"document_id": "letter", "page": 2}]},
        ],
    }


class PacketCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.docs = os.path.join(self.folder.name, "docs")
        os.mkdir(self.docs)
        with open(os.path.join(self.docs, "letter.txt"), "w", encoding="utf-8", newline="") as handle:
            handle.write(LETTER)
        self.packet = clean_packet()

    def kinds(self, result):
        return {kind: count for kind, count in result["counts"].items() if count}

    def write(self, packet, name="packet.json"):
        path = os.path.join(self.folder.name, name)
        with open(path, "w", encoding="utf-8") as handle:
            if isinstance(packet, str):
                handle.write(packet)
            else:
                json.dump(packet, handle)
        return path



class Validator(PacketCase):
    def test_clean_packet_has_no_findings(self):
        result = validate(check(self.packet), self.docs)
        self.assertEqual(result["findings"], [])
        self.assertEqual((result["traceable"], result["assertions"]), (2, 2))
        self.assertEqual(result["traceability"], 1.0)
        self.assertEqual(result["not_checked"], {"quotes": 0, "hashes": 0, "mandate_dates": 0, "ceiling": 0})
        self.assertIn("2 of 2 assertions", render(self.packet, result))

    def test_quote_match_ignores_line_breaks_but_is_otherwise_exact(self):
        self.packet["assertions"][0]["evidence"][0]["quote"] = "the sum due is rs. 5,000"
        self.assertEqual(self.kinds(validate(self.packet, self.docs)), {QUOTE: 1})

    def test_assertion_without_evidence_cannot_be_traced(self):
        del self.packet["assertions"][1]["evidence"]
        result = validate(check(self.packet), self.docs)
        self.assertEqual(self.kinds(result), {CANT_TRACE: 1})
        self.assertEqual(result["untraceable"], ["a2"])
        self.assertEqual(result["traceability"], 0.5)

    def test_pointer_to_a_document_not_in_the_manifest(self):
        self.packet["assertions"][0]["evidence"].append({"document_id": "annexure-z", "page": 1})
        result = validate(check(self.packet), self.docs)
        self.assertEqual(self.kinds(result), {NOWHERE: 1})
        self.assertEqual(result["untraceable"], ["a1"])

    def test_pointer_to_a_page_beyond_the_page_count(self):
        self.packet["assertions"][1]["evidence"][0]["pages"] = [2, 3]
        result = validate(check(self.packet), self.docs)
        self.assertEqual(self.kinds(result), {NOWHERE: 1})
        self.assertIn("only 2 pages", result["findings"][0]["message"])

    def test_checklist_pointers_are_followed_but_not_scored(self):
        self.packet["checklist_claims"][0]["evidence"][0]["page"] = 9
        result = validate(check(self.packet), self.docs)
        self.assertEqual(self.kinds(result), {NOWHERE: 1})
        self.assertEqual(result["findings"][0]["checklist_item"], 1)
        self.assertEqual(result["traceability"], 1.0)

    def test_quote_not_on_the_cited_page(self):
        self.packet["assertions"][0]["evidence"][0]["quote"] = "The sum due is Rs. 50,000"
        result = validate(check(self.packet), self.docs)
        self.assertEqual(self.kinds(result), {QUOTE: 1})
        self.assertEqual(result["untraceable"], ["a1"])
        # The words are on page 1 only, so citing page 2 for them fails too.
        self.packet = clean_packet()
        self.packet["assertions"][0]["evidence"][0].update(page=2, quote="The sum due")
        self.assertEqual(self.kinds(validate(self.packet, self.docs)), {QUOTE: 1})

    def test_file_that_is_not_the_one_in_the_manifest(self):
        with open(os.path.join(self.docs, "letter.txt"), "a", encoding="utf-8") as handle:
            handle.write("altered")
        result = validate(check(self.packet), self.docs)
        self.assertEqual(self.kinds(result), {NOWHERE: 1})
        self.assertIn("SHA-256 differs", result["findings"][0]["message"])
        self.assertIn("a1, a2", result["findings"][0]["message"])
        self.assertEqual(result["traceable"], 0)

    def test_file_listed_but_not_supplied(self):
        os.remove(os.path.join(self.docs, "letter.txt"))
        result = validate(check(self.packet), self.docs)
        self.assertEqual(self.kinds(result), {NOWHERE: 1})
        self.assertEqual(result["traceable"], 0)

    def test_same_named_value_given_twice_differently(self):
        self.packet["assertions"][1]["value"] = {"name": "sum_due", "amount": 5500, "currency": "INR"}
        result = validate(check(self.packet), self.docs)
        self.assertEqual(self.kinds(result), {INCONSISTENT: 1})
        self.assertIn("sum_due", result["findings"][0]["message"])
        self.assertEqual(result["traceability"], 1.0)
        self.packet["assertions"][1]["value"] = {"name": "letter_date", "date": "2026-02-01"}
        self.packet["assertions"][0]["value"] = {"name": "letter_date", "date": "2026-02-10"}
        self.assertEqual(self.kinds(validate(check(self.packet), self.docs)), {INCONSISTENT: 1})

    def test_without_the_papers_quotes_and_hashes_are_not_checked(self):
        self.packet["assertions"][0]["evidence"][0]["quote"] = "words that are nowhere"
        result = validate(check(self.packet))
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["not_checked"], {"quotes": 1, "hashes": 1, "mandate_dates": 0, "ceiling": 0})
        self.assertIn("Not checked", render(self.packet, result))

    def test_paper_filing_without_a_hash_is_still_a_packet(self):
        del self.packet["documents"][0]["sha256"]
        result = validate(check(self.packet), self.docs)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["not_checked"]["hashes"], 1)

    def test_malformed_packets_are_named_as_such(self):
        breakages = {
            "missing forum": lambda p: p.pop("forum"),
            "unknown mode": lambda p: p["prepared_by"].update(mode="robot"),
            "review not boolean": lambda p: p["human_review"].update(reviewed="yes"),
            "no statement": lambda p: p["assertions"][0].pop("statement"),
            "bad type": lambda p: p["assertions"][0].update(type="opinion"),
            "duplicate id": lambda p: p["assertions"][1].update(id="a1"),
            "pointer without page": lambda p: p["assertions"][0]["evidence"][0].pop("page"),
            "page zero": lambda p: p["assertions"][0]["evidence"][0].update(page=0),
            "bad date": lambda p: p["assertions"][1]["value"].update(date="01.02.2026"),
            "bad hash": lambda p: p["documents"][0].update(sha256="abc"),
            "path in file name": lambda p: p["documents"][0].update(file="../letter.txt"),
            "no page count": lambda p: p["documents"][0].pop("page_count"),
            "wrong version": lambda p: p.update(packet_version="9"),
        }
        for name, breakage in breakages.items():
            packet = clean_packet()
            breakage(packet)
            self.assertTrue(problems_in(packet), name)
            with self.assertRaises(PacketError, msg=name):
                check(packet)
        self.assertEqual(problems_in(clean_packet()), [])
        self.assertTrue(problems_in([1, 2, 3]))

    def test_a_number_with_a_fraction_anywhere_makes_the_packet_malformed(self):
        places = {
            "an amount": lambda p: p["assertions"][0]["value"].update(amount=5000.5),
            "an amount that happens to be whole": lambda p: p["assertions"][0]["value"].update(amount=5000.0),
            "a page": lambda p: p["assertions"][0]["evidence"][0].update(page=1.0),
            "a field this draft does not define": lambda p: p.update(extra={"weight": [0.5]}),
            "a number too large to carry exactly": lambda p: p.update(extra=2 ** 53),
        }
        for name, breakage in places.items():
            packet = clean_packet()
            breakage(packet)
            self.assertTrue(problems_in(packet), name)
        problems = problems_in({**clean_packet(), "extra": {"weight": [0.5]}})
        self.assertEqual(len(problems), 1)
        self.assertIn("'extra.weight[0]' is 0.5", problems[0])
        self.assertIn("whole number", problems[0])
        text = json.dumps(clean_packet()).replace('"amount": 5000', '"amount": 5000.50')
        code, out, err = run_cli("validate", self.write(text))
        self.assertEqual((code, out), (MALFORMED, ""))
        self.assertIn("'assertions[0].value.amount' is 5000.5", err)
        self.assertEqual(err.count("  - "), 1)  # reported once, with the rule

    def test_an_amount_with_a_fraction_is_written_as_text(self):
        self.packet["assertions"][0]["value"]["amount"] = "5000.00"
        result = validate(check(self.packet), self.docs)
        self.assertEqual(result["findings"], [])
        for bad in ("5,000.00", "Rs. 5000", "5000.", ".50", "05000", "5e3", "", " 5000"):
            self.packet["assertions"][0]["value"]["amount"] = bad
            self.assertTrue(problems_in(self.packet), bad)

    def test_amounts_are_compared_as_numbers(self):
        # 5000, "5000" and "5000.00" are one amount; "5000.50" is another.
        self.packet["assertions"][1]["value"] = {"name": "sum_due", "amount": "5000.00", "currency": "INR"}
        self.assertEqual(validate(check(self.packet), self.docs)["findings"], [])
        self.packet["assertions"][1]["value"]["amount"] = "5000.50"
        result = validate(check(self.packet), self.docs)
        self.assertEqual(self.kinds(result), {INCONSISTENT: 1})
        self.assertIn("5000 in a1; 5000.50 in a2", result["findings"][0]["message"])

    def test_json_is_read_strictly(self):
        text = json.dumps(clean_packet())
        twice = text.replace('"packet_version": "0.2"', '"packet_version": "0.1", "packet_version": "0.2"')
        self.assertNotEqual(twice, text)
        for name, bad in (("a key given twice", twice),
                          ("NaN", text.replace('"amount": 5000', '"amount": NaN')),
                          ("nested too deeply", "[" * 100000 + "]" * 100000)):
            code, _, err = run_cli("validate", self.write(bad))
            self.assertEqual(code, MALFORMED, name)
            self.assertIn("not a well-formed packet", err, name)
        with self.assertRaises(PacketError) as caught:
            load_packet(self.write(twice))
        self.assertIn("'packet_version' is given twice", str(caught.exception))

    def test_exit_status_is_nonzero_only_for_malformed_packets(self):
        untraceable = clean_packet()
        for assertion in untraceable["assertions"]:
            assertion["evidence"] = []
        code, out, _ = run_cli("validate", self.write(untraceable), "--docs", self.docs)
        self.assertEqual(code, 0)
        self.assertIn("0 of 2 assertions", out)
        self.assertIn("Can't be traced: 2", out)

        broken = clean_packet()
        del broken["documents"]
        code, out, err = run_cli("validate", self.write(broken))
        self.assertEqual((code, out), (MALFORMED, ""))
        self.assertIn("not a well-formed packet", err)
        self.assertIn("'documents' is missing", err)
        code, _, err = run_cli("validate", self.write("{not json", "bad.json"))
        self.assertEqual(code, MALFORMED)
        self.assertIn("not valid JSON", err)
        code, _, _ = run_cli("validate", os.path.join(self.folder.name, "absent.json"))
        self.assertEqual(code, MALFORMED)

    def test_json_output_and_summary(self):
        path = self.write(self.packet)
        code, out, _ = run_cli("validate", path, "--docs", self.docs, "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["traceability"], 1.0)
        code, out, _ = run_cli("summary", path)
        self.assertEqual(code, 0)
        self.assertEqual(out, summarise(self.packet))
        self.assertEqual(out.count("\n"), 1)
        self.assertIn("prepared by a person,", out)
        self.assertIn("checks nothing", out)

    def test_ai_disclosure_is_recorded_and_never_a_finding(self):
        baseline = validate(check(clean_packet()), self.docs)
        packet = clean_packet()
        packet["prepared_by"] = {"mode": "person_with_ai_assistance", "tool": "some tool"}
        packet["human_review"] = {"reviewed": False}
        self.assertEqual(validate(check(packet), self.docs), baseline)
        self.assertIn("some tool", summarise(packet))
        result = validate(check(agent_packet()), self.docs)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["traceability"], baseline["traceability"])

    def test_draft_01_packets_are_still_read(self):
        self.packet["packet_version"] = "0.1"
        result = validate(check(self.packet), self.docs)
        self.assertEqual((result["findings"], result["packet_version"]), ([], "0.1"))


class Mandate(PacketCase):
    """Findings under "Outside the mandate". None of them changes the exit status or the score."""

    def setUp(self):
        super().setUp()
        self.packet = agent_packet()

    def found(self, as_of=None):
        result = validate(check(self.packet), self.docs, as_of)
        self.assertEqual(result["traceability"], 1.0)
        return self.kinds(result), " ".join(f["message"] for f in result["findings"])

    def test_agent_packet_within_its_mandate(self):
        self.assertEqual(self.found(), ({}, ""))
        self.assertEqual(self.found("2026-06-30"), ({}, ""))

    def test_mandate_is_optional_unless_an_agent_filed(self):
        del self.packet["mandate"]
        kinds, words = self.found()
        self.assertEqual(kinds, {MANDATE: 1})
        self.assertIn("carries no mandate", words)
        self.assertIn("no mandate", summarise(self.packet))
        self.packet["prepared_by"] = {"mode": "person"}
        self.assertEqual(self.found(), ({}, ""))
        self.packet["mandate"] = mandate()
        self.assertEqual(self.found(), ({}, ""))

    def test_principal_must_be_the_filer(self):
        self.packet["mandate"]["principal"] = "someone-else"
        kinds, words = self.found()
        self.assertEqual(kinds, {MANDATE: 1})
        self.assertIn("someone-else", words)

    def test_filed_before_issue_or_after_expiry(self):
        self.packet["filed_on"] = "2025-12-31"
        self.assertIn("before the mandate was issued", self.found()[1])
        self.packet["filed_on"] = "2026-07-01"
        kinds, words = self.found()
        self.assertEqual(kinds, {MANDATE: 1})
        self.assertIn("after the mandate expired (2026-06-30)", words)

    def test_as_of_asks_whether_the_mandate_is_in_force_on_a_day(self):
        kinds, words = self.found("2026-09-01")
        self.assertEqual(kinds, {MANDATE: 1})
        self.assertIn("As of 2026-09-01, after the mandate expired", words)
        del self.packet["filed_on"]
        result = validate(check(self.packet), self.docs)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["not_checked"]["mandate_dates"], 1)
        self.assertIn("mandate's dates were not compared", render(self.packet, result))
        code, out, _ = run_cli("validate", self.write(self.packet), "--as-of", "2026-09-01")
        self.assertEqual(code, 0)
        self.assertIn("Outside the mandate: 1", out)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["validate", self.write(self.packet), "--as-of", "next week"])

    def test_forum_outside_the_scope(self):
        self.packet["mandate"]["scope"]["forums"] = ["another-forum", "a-third"]
        kinds, words = self.found()
        self.assertEqual(kinds, {MANDATE: 1})
        self.assertIn("another-forum, a-third", words)

    def test_amount_above_the_ceiling(self):
        self.packet["mandate"]["scope"]["ceiling"]["amount"] = 4999
        kinds, words = self.found()
        self.assertEqual(kinds, {MANDATE: 1})
        self.assertIn("5,000 INR as 'sum_due' (in a1)", words)
        self.assertIn("no more than 4,999 INR", words)

    def test_amount_equal_to_the_ceiling_is_within_it(self):
        self.assertEqual(self.packet["mandate"]["scope"]["ceiling"]["amount"], 5000)
        self.assertEqual(self.found(), ({}, ""))
        self.packet["mandate"]["scope"]["ceiling"]["amount"] = "5000.00"
        self.assertEqual(self.found(), ({}, ""))

    def test_ceiling_and_amounts_with_fractions(self):
        self.packet["mandate"]["scope"]["ceiling"]["amount"] = "4999.99"
        kinds, words = self.found()
        self.assertEqual(kinds, {MANDATE: 1})
        self.assertIn("no more than 4,999.99 INR", words)
        self.assertIn("no more than 4,999.99 INR; it may not settle", summarise(self.packet))
        self.packet["mandate"]["scope"]["ceiling"]["amount"] = 5000
        self.packet["assertions"][0]["value"]["amount"] = "5000.01"
        kinds, words = self.found()
        self.assertEqual(kinds, {MANDATE: 1})
        self.assertIn("5,000.01 INR as 'sum_due'", words)

    def test_ceiling_on_a_name_no_assertion_uses_is_not_compared(self):
        self.packet["mandate"]["scope"]["ceiling"]["of"] = "total_claimed"
        result = validate(check(self.packet), self.docs)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["not_checked"]["ceiling"], 1)
        self.assertIn("ceiling was not compared", render(self.packet, result))

    def test_summary_describes_the_mandate(self):
        text = summarise(self.packet)
        self.assertIn("mandate from filer-test to test agent (run by test operator)", text)
        self.assertIn("no more than 5,000 INR; it may not settle", text)
        self.assertIn("the operator of the agent answers for it", text)
        self.packet["mandate"]["may_settle"] = {"allowed": True, "floor": {"amount": 4000, "currency": "INR"}}
        self.packet["mandate"]["answerable"] = {"who": "named_person", "name": "A. Named"}
        text = summarise(check(self.packet))
        self.assertIn("may settle for not less than 4,000 INR but may not release or close any other claim", text)
        self.assertIn("A. Named answers for it", text)

    def test_malformed_mandates(self):
        breakages = {
            "no principal": lambda m: m.pop("principal"),
            "no operator": lambda m: m["agent"].pop("operator"),
            "no forums": lambda m: m["scope"].update(forums=[]),
            "no matter": lambda m: m["scope"].pop("matter"),
            "ceiling without a name": lambda m: m["scope"]["ceiling"].pop("of"),
            "ceiling that is not an amount": lambda m: m["scope"]["ceiling"].update(amount="a lot"),
            "floor that is not an amount": lambda m: m["may_settle"].update(allowed=True, floor={"amount": True}),
            "settle not boolean": lambda m: m["may_settle"].update(allowed="no"),
            "release without settling": lambda m: m["may_settle"].update(may_release_other_claims=True),
            "bad date": lambda m: m.update(issued="1 January"),
            "expires before issued": lambda m: m.update(expires="2025-01-01"),
            "no revocation": lambda m: m.pop("revocation"),
            "nobody answerable": lambda m: m.pop("answerable"),
            "named person without a name": lambda m: m.update(answerable={"who": "named_person"}),
        }
        for name, breakage in breakages.items():
            packet = agent_packet()
            breakage(packet["mandate"])
            self.assertTrue(problems_in(packet), name)
        packet = agent_packet()
        packet["filed_on"] = "yesterday"
        self.assertTrue(problems_in(packet))


class DeclaredChecks(PacketCase):
    def declare(self, *checks):
        self.packet["checks_declared"] = [
            {"check": name, "result": result, "by": "agent"} for name, result in checks
        ]

    def test_declarations_that_hold_are_not_findings(self):
        self.declare(("pointers_resolve", "pass"), ("quotes_on_cited_pages", "pass"),
                     ("named_values_consistent", "pass"))
        result = validate(check(self.packet), self.docs)
        self.assertEqual(result["findings"], [])
        self.assertEqual([c["rerun"] for c in result["declared_checks"]], ["pass"] * 3)
        self.assertIn("declarations, not findings", render(self.packet, result))

    def test_each_rerunnable_check_can_be_contradicted(self):
        cases = {
            "pointers_resolve": lambda p: p["assertions"][0]["evidence"].append(
                {"document_id": "annexure-z", "page": 1}),
            "quotes_on_cited_pages": lambda p: p["assertions"][0]["evidence"][0].update(quote="not there"),
            "named_values_consistent": lambda p: p["assertions"][1].update(
                value={"name": "sum_due", "amount": 1, "currency": "INR"}),
        }
        for name, breakage in cases.items():
            self.packet = clean_packet()
            breakage(self.packet)
            self.declare((name, "pass"))
            result = validate(check(self.packet), self.docs)
            self.assertEqual(result["counts"][CONTRADICTED], 1, name)
            self.assertIn(f"'{name}'", result["findings"][-1]["message"])
            self.assertEqual(result["declared_checks"][0]["rerun"], "fail")

    def test_declared_failure_that_passes_here_is_also_reported(self):
        self.declare(("named_values_consistent", "fail"))
        result = validate(check(self.packet), self.docs)
        self.assertEqual(self.kinds(result), {CONTRADICTED: 1})
        self.assertEqual(result["traceability"], 1.0)

    def test_unknown_checks_are_listed_and_not_rerun(self):
        self.declare(("limitation_computed", "pass"))
        result = validate(check(self.packet), self.docs)
        self.assertEqual(result["findings"], [])
        self.assertIsNone(result["declared_checks"][0]["rerun"])
        self.assertIn("limitation_computed: declared pass by agent; declared, not re-run",
                      render(self.packet, result))

    def test_quote_check_is_not_rerun_without_the_papers(self):
        self.declare(("quotes_on_cited_pages", "pass"))
        result = validate(check(self.packet))
        self.assertEqual(result["findings"], [])
        self.assertIsNone(result["declared_checks"][0]["rerun"])

    def test_malformed_declarations(self):
        self.packet["checks_declared"] = [{"check": "pointers_resolve", "result": "probably"}]
        self.assertTrue(problems_in(self.packet))
        self.packet["checks_declared"] = "all of them"
        self.assertTrue(problems_in(self.packet))


class ExamplePackets(unittest.TestCase):
    def folder(self, bundle):
        return os.path.join(PACKETS, bundle)

    def examples(self):
        """Every example, or only the unsigned ones when signatures cannot be checked here."""
        if signing.available():
            return EXAMPLES
        return [e for e in EXAMPLES if e not in SIGNED_EXAMPLES]

    def source(self, example):
        with open(os.path.join(self.folder(example), "assertions.json"), encoding="utf-8") as handle:
            return json.load(handle)["bundle"]

    def test_build_script_reproduces_every_example(self):
        self.assertEqual(build_examples.EXAMPLES, EXAMPLES)
        with tempfile.TemporaryDirectory() as out:
            for bundle in self.examples():
                target = os.path.join(out, bundle)
                build_examples.build(bundle, target)
                names = sorted(os.listdir(os.path.join(target, "docs")))
                self.assertEqual(names, sorted(os.listdir(os.path.join(self.folder(bundle), "docs"))))
                same, different, errors = filecmp.cmpfiles(
                    target, self.folder(bundle),
                    ["packet.json", "validate.txt", "summary.txt"]
                    + [os.path.join("docs", n) for n in names], shallow=False,
                )
                self.assertEqual((different, errors), ([], []), bundle)

    def test_make_packet_command_builds_an_unsigned_example(self):
        with tempfile.TemporaryDirectory() as out:
            code, printed, err = run_cli(
                "make-packet", "--bundle", os.path.join(SAMPLE, self.source("CS-0006") + ".md"),
                "--assertions", os.path.join(self.folder("CS-0006"), "assertions.json"), "--out", out,
            )
            self.assertEqual(code, 0, err)
            self.assertIn("9 assertions", printed)
            self.assertTrue(filecmp.cmp(os.path.join(out, "packet.json"),
                                        os.path.join(self.folder("CS-0006"), "packet.json"), shallow=False))

    def test_each_example_validates_with_the_findings_in_the_readme_table(self):
        for bundle in self.examples():
            packet = load_packet(os.path.join(self.folder(bundle), "packet.json"))
            result = validate(packet, os.path.join(self.folder(bundle), "docs"))
            found = {kind: count for kind, count in result["counts"].items() if count}
            self.assertEqual(found, EXPECTED[bundle], bundle)
            self.assertEqual(result["not_checked"], {"quotes": 0, "hashes": 0, "mandate_dates": 0, "ceiling": 0}, bundle)
            if EXPECTED_SCORE[bundle]:
                self.assertEqual((result["traceable"], result["assertions"]), EXPECTED_SCORE[bundle])
            else:
                self.assertEqual(result["traceability"], 1.0, bundle)

    def test_readme_table_says_the_same(self):
        with open(os.path.join(PACKETS, "README.md"), encoding="utf-8") as handle:
            rows = dict(re.findall(r"^\| ((?:CS-\d{4})|(?:M-\d\d)) \|[^|]*\| ([^|]*) \|", handle.read(), flags=re.M))
        self.assertEqual(sorted(rows), sorted(EXAMPLES))
        wording = {NOWHERE: "points somewhere that doesn't exist", QUOTE: "quote not found on that page",
                   MANDATE: "outside the mandate", CONTRADICTED: "declared check contradicted",
                   SIGNATURE: "mandate signature", SEAL: "packet seal"}
        for bundle in EXAMPLES:
            if EXPECTED[bundle]:
                for kind in EXPECTED[bundle]:
                    self.assertIn(wording[kind], rows[bundle].lower(), bundle)
            else:
                self.assertTrue(rows[bundle].strip().lower().startswith("nothing"), bundle)

    def test_committed_output_is_real_output(self):
        for bundle in self.examples():
            folder = self.folder(bundle)
            packet = os.path.join(folder, "packet.json")
            for name, argv in (
                ("validate.txt", ("validate", packet, "--docs", os.path.join(folder, "docs"))),
                ("summary.txt", ("summary", packet)),
            ):
                code, out, _ = run_cli(*argv)
                self.assertEqual(code, 0)
                with open(os.path.join(folder, name), encoding="utf-8") as handle:
                    self.assertEqual(out, handle.read(), f"{bundle}/{name}")

    def test_visible_defects_are_the_two_structural_ones(self):
        key = {b["id"]: [d["type"] for d in b["defects"]] for b in load_answer_key(
            os.path.join(SAMPLE, "answer_key.json"))}
        flagged = sorted(b for b in BUNDLES if EXPECTED[b])
        self.assertEqual([key[b] for b in flagged],
                         [["missing_annexure"], ["pleading_annexure_mismatch"]])
        self.assertTrue(all(not EXPECTED[b] for b in BUNDLES if not key[b]))

    def test_agent_filed_examples_carry_a_mandate_and_all_are_draft_02(self):
        for example in EXAMPLES:
            packet = load_packet(os.path.join(self.folder(example), "packet.json"))
            self.assertEqual(packet["packet_version"], "0.2")
            self.assertIn("filed_on", packet)
            if packet["prepared_by"]["mode"] == "agent_on_instruction":
                self.assertEqual(packet["mandate"]["principal"], packet["filer"]["id"], example)
        agents = [e for e in EXAMPLES if "mandate" in load_packet(
            os.path.join(self.folder(e), "packet.json"))]
        self.assertEqual(agents, SIGNED_EXAMPLES)
        for example in EXAMPLES:
            packet = load_packet(os.path.join(self.folder(example), "packet.json"))
            self.assertEqual("seal" in packet, example in SIGNED_EXAMPLES, example)
            if example in SIGNED_EXAMPLES:
                self.assertEqual(packet["mandate"]["signature"]["alg"], "Ed25519", example)
                self.assertEqual(packet["seal"]["alg"], "Ed25519", example)
                self.assertIn("key", packet["mandate"]["agent"], example)

    def test_worked_example_in_the_top_readme_is_real_output(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as handle:
            readme = handle.read()
        with open(os.path.join(self.folder("M-03"), "validate.txt"), encoding="utf-8") as handle:
            output = handle.read()
        shown = output[output.index("Traceability"):output.index("Nothing found under")].rstrip()
        indented = "\n".join("    " + line if line else "" for line in shown.splitlines())
        self.assertIn(indented, readme)

    def test_every_example_is_marked_synthetic(self):
        for bundle in EXAMPLES:
            packet = load_packet(os.path.join(self.folder(bundle), "packet.json"))
            self.assertIn("SYNTHETIC", packet["note"])
            docs = os.path.join(self.folder(bundle), "docs")
            for name in os.listdir(docs):
                with open(os.path.join(docs, name), encoding="utf-8") as handle:
                    self.assertTrue(handle.readline().startswith("SYNTHETIC"), name)

    def test_page_markers_in_the_bundles_match_the_index(self):
        for bundle in BUNDLES:
            with open(os.path.join(SAMPLE, bundle + ".md"), encoding="utf-8") as handle:
                text = handle.read()
            first, last = re.search(r"^\| 2 \| .* \| (\d+)–(\d+) \|$", text, flags=re.M).groups()
            marked = [int(n) for n in re.findall(r"^<!-- page (\d+) -->$", text, flags=re.M)]
            self.assertEqual(marked, list(range(int(first), int(last) + 1)), bundle)


if __name__ == "__main__":
    unittest.main()
