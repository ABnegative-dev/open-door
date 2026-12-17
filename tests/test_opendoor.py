"""Open Door: the packet validator, make-packet, and the twelve example packets."""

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
from opendoor.cli import MALFORMED, main
from opendoor.packet import PacketError, check, load_packet, problems_in
from opendoor.summary import summarise
from opendoor.validate import CANT_TRACE, INCONSISTENT, NOWHERE, QUOTE, render, validate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "checkslip", "sample")
PACKETS = os.path.join(ROOT, "examples", "packets")
BUNDLES = [f"CS-{n:04d}" for n in range(1, 13)]

# What `validate --docs` reports for each example. The same table is in examples/packets/README.md.
EXPECTED = {bundle: {} for bundle in BUNDLES}
EXPECTED["CS-0002"] = {NOWHERE: 1}
EXPECTED["CS-0006"] = {QUOTE: 1}
EXPECTED_SCORE = {bundle: None for bundle in BUNDLES}
EXPECTED_SCORE.update({"CS-0002": (7, 8), "CS-0006": (8, 9)})

LETTER = "Letter dated 01.02.2026.\n\nThe sum due is Rs. 5,000\nin all.\n\fSecond page.\n\f"


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


def clean_packet():
    return {
        "packet_version": "0.1",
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


class Validator(unittest.TestCase):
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

    def test_clean_packet_has_no_findings(self):
        result = validate(check(self.packet), self.docs)
        self.assertEqual(result["findings"], [])
        self.assertEqual((result["traceable"], result["assertions"]), (2, 2))
        self.assertEqual(result["traceability"], 1.0)
        self.assertEqual(result["not_checked"], {"quotes": 0, "hashes": 0})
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
        self.assertEqual(result["not_checked"], {"quotes": 1, "hashes": 1})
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
        for mode in ("person_with_ai_assistance", "agent_on_instruction"):
            packet = clean_packet()
            packet["prepared_by"] = {"mode": mode, "tool": "some tool"}
            packet["human_review"] = {"reviewed": False}
            self.assertEqual(validate(check(packet), self.docs), baseline)
            self.assertIn("some tool", summarise(packet))


class ExamplePackets(unittest.TestCase):
    def folder(self, bundle):
        return os.path.join(PACKETS, bundle)

    def test_make_packet_reproduces_every_example(self):
        with tempfile.TemporaryDirectory() as out:
            for bundle in BUNDLES:
                target = os.path.join(out, bundle)
                code, _, err = run_cli(
                    "make-packet", "--bundle", os.path.join(SAMPLE, bundle + ".md"),
                    "--assertions", os.path.join(self.folder(bundle), "assertions.json"),
                    "--out", target,
                )
                self.assertEqual(code, 0, err)
                names = sorted(os.listdir(os.path.join(target, "docs")))
                self.assertEqual(names, sorted(os.listdir(os.path.join(self.folder(bundle), "docs"))))
                same, different, errors = filecmp.cmpfiles(
                    target, self.folder(bundle),
                    ["packet.json"] + [os.path.join("docs", n) for n in names], shallow=False,
                )
                self.assertEqual((different, errors), ([], []), bundle)

    def test_each_example_validates_with_the_findings_in_the_readme_table(self):
        for bundle in BUNDLES:
            packet = load_packet(os.path.join(self.folder(bundle), "packet.json"))
            result = validate(packet, os.path.join(self.folder(bundle), "docs"))
            found = {kind: count for kind, count in result["counts"].items() if count}
            self.assertEqual(found, EXPECTED[bundle], bundle)
            self.assertEqual(result["not_checked"], {"quotes": 0, "hashes": 0}, bundle)
            if EXPECTED_SCORE[bundle]:
                self.assertEqual((result["traceable"], result["assertions"]), EXPECTED_SCORE[bundle])
            else:
                self.assertEqual(result["traceability"], 1.0, bundle)

    def test_readme_table_says_the_same(self):
        with open(os.path.join(PACKETS, "README.md"), encoding="utf-8") as handle:
            rows = dict(re.findall(r"^\| (CS-\d{4}) \|[^|]*\| ([^|]*) \|", handle.read(), flags=re.M))
        self.assertEqual(sorted(rows), BUNDLES)
        wording = {NOWHERE: "points somewhere that doesn't exist", QUOTE: "quote not found on that page"}
        for bundle in BUNDLES:
            if EXPECTED[bundle]:
                for kind in EXPECTED[bundle]:
                    self.assertIn(wording[kind], rows[bundle].lower(), bundle)
            else:
                self.assertTrue(rows[bundle].strip().lower().startswith("nothing"), bundle)

    def test_committed_output_is_real_output(self):
        for bundle in BUNDLES:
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

    def test_every_example_is_marked_synthetic(self):
        for bundle in BUNDLES:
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
