"""The conformance vectors: the reference checker agrees with every one, and the runner works."""

import collections
import contextlib
import copy
import io
import json
import os
import re
import tempfile
import unittest
from unittest import mock

from opendoor import conformance, signing
from opendoor.packet import PacketError, problems_in, read_json
from opendoor.validate import HEADINGS
from scripts import build_conformance

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VECTORS = os.path.join(ROOT, "conformance", "vectors")
README = os.path.join(ROOT, "conformance", "README.md")
SPEC = os.path.join(ROOT, "SPEC.md")

KINDS = {kind for kind, _ in HEADINGS}
SIGNATURE_STATUSES = {signing.UNSIGNED, signing.VALID, signing.NO_MATCH, signing.UNLISTED}
SEAL_STATUSES = {signing.UNSEALED, signing.VALID, signing.NO_MATCH, signing.NOT_NAMED}
MEMBERS = {"name", "description", "packet", "packet_text", "documents", "digests", "options",
           "signed_text", "expected"}
EXPECTED = {"well_formed", "assertions", "traceable", "untraceable", "findings",
            "mandate_signature", "seal", "declared_checks", "not_checked"}


def run_runner(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = conformance.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Vectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vectors = conformance.load(VECTORS)
        cls.well_formed = [v for v in cls.vectors if v["expected"]["well_formed"]]

    def test_the_reference_checker_agrees_with_every_vector(self):
        ran = 0
        for vector in self.vectors:
            if conformance.needs_library(vector) and not signing.available():
                continue
            self.assertEqual(conformance.differences(vector), [], vector["name"])
            ran += 1
        self.assertGreaterEqual(ran, 72)

    def test_signed_text_is_the_text_this_checker_signs(self):
        # Needs no signature library, so the canonical form is tested on every machine.
        stated = [v for v in self.vectors if "signed_text" in v]
        self.assertEqual(len(stated), 4)
        for vector in stated:
            self.assertEqual(conformance.signed_text_differences(vector), [], vector["name"])
            for part, context in (("mandate", "open-door/mandate/0.2\n{"), ("seal", "open-door/seal/0.2\n{")):
                self.assertTrue(vector["signed_text"][part].startswith(context), vector["name"])

    @unittest.skipUnless(signing.available(), "the cryptography library is not installed")
    def test_committed_vectors_are_what_the_build_script_writes(self):
        built = build_conformance.build()
        self.assertEqual(sorted(os.listdir(VECTORS)), sorted(v["name"] + ".json" for v in built))
        for entry in built:
            with open(os.path.join(VECTORS, entry["name"] + ".json"), encoding="ascii") as handle:
                self.assertEqual(handle.read(), build_conformance.written(entry), entry["name"])

    def test_every_vector_has_the_members_the_readme_describes(self):
        for vector in self.vectors:
            name = vector["name"]
            self.assertLessEqual(set(vector), MEMBERS, name)
            self.assertEqual(("packet" in vector) + ("packet_text" in vector), 1, name)
            self.assertTrue(vector["description"].strip(), name)
            self.assertLessEqual(set(vector.get("options", {})), {"as_of", "trusted_keys"}, name)
            for pages in vector.get("documents", {}).values():
                self.assertTrue(all(isinstance(page, str) for page in pages), name)
            expected = vector["expected"]
            if not expected["well_formed"]:
                self.assertEqual(expected, {"well_formed": False}, name)
                continue
            self.assertEqual(set(expected), EXPECTED, name)
            self.assertEqual(expected["traceable"], expected["assertions"] - len(expected["untraceable"]), name)
            self.assertEqual(expected["untraceable"], sorted(expected["untraceable"]), name)
            self.assertEqual(set(expected["not_checked"]), set(conformance.NOT_CHECKED), name)
            for finding in expected["findings"]:
                self.assertEqual(set(finding), {"kind", "assertion", "checklist_item", "document_id"}, name)
                self.assertIn(finding["kind"], KINDS, name)
            signature = expected["mandate_signature"]
            self.assertTrue(signature is None or signature["status"] in SIGNATURE_STATUSES, name)
            self.assertIn(expected["seal"]["status"], SEAL_STATUSES, name)
            for check in expected["declared_checks"]:
                self.assertEqual(set(check), {"check", "rerun"}, name)
                self.assertIn(check["rerun"], ("pass", "fail", None), name)

    def test_a_status_that_is_a_finding_comes_with_its_finding(self):
        for vector in self.well_formed:
            expected = vector["expected"]
            kinds = collections.Counter(f["kind"] for f in expected["findings"])
            signature = (expected["mandate_signature"] or {}).get("status")
            self.assertEqual(kinds["mandate_signature"],
                             int(signature in (signing.NO_MATCH, signing.UNLISTED)), vector["name"])
            self.assertEqual(kinds["packet_seal"],
                             int(expected["seal"]["status"] in (signing.NO_MATCH, signing.NOT_NAMED)),
                             vector["name"])

    def test_every_identifier_is_expected_by_some_vector(self):
        results = [v["expected"] for v in self.well_formed]
        self.assertEqual({f["kind"] for r in results for f in r["findings"]}, KINDS)
        self.assertEqual({r["mandate_signature"]["status"] for r in results if r["mandate_signature"]},
                         SIGNATURE_STATUSES)
        self.assertEqual({r["seal"]["status"] for r in results}, SEAL_STATUSES)
        self.assertEqual({c["rerun"] for r in results for c in r["declared_checks"]},
                         {"pass", "fail", None})
        for count in conformance.NOT_CHECKED:
            self.assertTrue(any(r["not_checked"][count] for r in results), count)
        self.assertTrue(any(r["mandate_signature"] is None for r in results))

    def test_a_malformed_vector_is_malformed_for_one_reason(self):
        # A vector expects only "malformed", so a slip elsewhere in its packet would go unseen.
        for vector in self.vectors:
            if vector["expected"]["well_formed"]:
                continue
            try:
                packet = read_json(vector["packet_text"]) if "packet_text" in vector else vector["packet"]
                problems = problems_in(packet)
            except PacketError as error:
                problems = error.problems
            self.assertEqual(len(problems), 1, (vector["name"], problems))

    def test_text_vectors_are_the_ones_about_how_a_packet_is_written(self):
        as_text = {v["name"] for v in self.vectors if "packet_text" in v}
        self.assertEqual({name.split("-")[0] for name in as_text}, {"number", "json", "canonical"})
        self.assertTrue(all(name in as_text for name in (v["name"] for v in self.vectors)
                            if name.startswith(("number-", "json-"))))

    def test_vector_files_are_ascii(self):
        for file_name in os.listdir(VECTORS):
            with open(os.path.join(VECTORS, file_name), "rb") as handle:
                self.assertTrue(handle.read().isascii(), file_name)

    def test_readme_counts_the_vectors_and_names_every_identifier(self):
        with open(README, encoding="utf-8") as handle:
            readme = handle.read()
        self.assertIn(f"holds {len(self.vectors)} small test cases", readme)
        groups = collections.Counter(v["name"].split("-")[0] for v in self.vectors)
        table = dict(re.findall(r"^\| `(\w+)-\*` \| (\d+) \|", readme, flags=re.MULTILINE))
        self.assertEqual({group: int(count) for group, count in table.items()}, dict(groups))
        identifiers = KINDS | SIGNATURE_STATUSES | SEAL_STATUSES | {signing.NOT_CHECKED}
        identifiers |= set(conformance.NOT_CHECKED) | MEMBERS | (EXPECTED - {"well_formed"})
        for identifier in identifiers:
            self.assertIn(f"`{identifier}", readme, identifier)

    def test_spec_counts_the_vectors_and_names_every_identifier(self):
        with open(SPEC, encoding="utf-8") as handle:
            spec = handle.read()
        self.assertIn(f"There are {len(self.vectors)}.", spec)
        for identifier in KINDS | SIGNATURE_STATUSES | SEAL_STATUSES | {signing.NOT_CHECKED}:
            self.assertIn(f"`{identifier}`", spec, identifier)
        for count in conformance.NOT_CHECKED:
            self.assertIn(f"`not_checked.{count}`", spec, count)
        for context in (signing.MANDATE_CONTEXT, signing.SEAL_CONTEXT):
            words = context.decode("ascii").rstrip("\n")
            self.assertIn(f"the {len(words)} characters  {words}  and a line feed", spec)

    def test_top_readme_and_changelog_count_the_vectors(self):
        for file_name, sentence in (("README.md", "holds {} test cases"),
                                    ("CHANGELOG.md", "`conformance/vectors/`, {} of them")):
            with open(os.path.join(ROOT, file_name), encoding="utf-8") as handle:
                self.assertIn(sentence.format(len(self.vectors)), handle.read(), file_name)


class Runner(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def copy(self, name, change=None):
        with open(os.path.join(VECTORS, name + ".json"), encoding="utf-8") as handle:
            vector = json.load(handle)
        if change:
            change(vector)
        with open(os.path.join(self.folder, name + ".json"), "w", encoding="utf-8") as handle:
            json.dump(vector, handle)
        return vector

    def test_the_committed_vectors_run_clean(self):
        code, out, err = run_runner(VECTORS)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("0 differ", out)
        self.assertNotIn("DIFFERS", out)

    def test_a_difference_is_reported_and_changes_the_exit_status(self):
        self.copy("trace-01-every-pointer-resolves")
        self.assertEqual(run_runner(self.folder)[0], 0)
        self.copy("trace-03-no-pointer", lambda v: v["expected"]["findings"].pop())
        self.copy("date-01-week-date", lambda v: v["packet"].update(filed_on="2026-11-09"))
        code, out, _ = run_runner(self.folder)
        self.assertEqual(code, 1)
        self.assertIn("DIFFERS  trace-03-no-pointer", out)
        self.assertIn("findings: the vector expects", out)
        self.assertIn("DIFFERS  date-01-week-date", out)
        self.assertIn("3 vectors: 1 agree, 2 differ, 0 skipped.", out)

    def test_a_wrong_signed_text_is_a_difference(self):
        self.copy("canonical-01-order-of-members",
                  lambda v: v["signed_text"].update(mandate=v["signed_text"]["mandate"].replace('"9":4,', "")))
        with mock.patch.object(signing, "_ed25519", lambda: None):
            self.assertEqual(run_runner(self.folder)[0], 0)  # skipped without the library
        if signing.available():
            code, out, _ = run_runner(self.folder)
            self.assertEqual(code, 1)
            self.assertIn("signed_text.mandate", out)

    def test_nothing_to_run(self):
        code, out, err = run_runner(self.folder)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("there are no vectors", err)
        code, _, err = run_runner(os.path.join(self.folder, "absent"))
        self.assertEqual(code, 2)
        self.assertIn("cannot read the vectors", err)
        self.copy("trace-01-every-pointer-resolves", lambda v: v.update(name="another-name"))
        code, _, err = run_runner(self.folder)
        self.assertEqual(code, 2)
        self.assertIn("it must be the file name without .json", err)

    def test_signature_vectors_are_skipped_without_the_library(self):
        with mock.patch.object(signing, "_ed25519", lambda: None):
            code, out, _ = run_runner(VECTORS)
        self.assertEqual(code, 0)
        self.assertIn("72 agree, 0 differ, 15 skipped", out)
        self.assertIn("cryptography", out)

    def test_what_is_compared(self):
        with open(os.path.join(VECTORS, "trace-07-checklist-pointers.json"), encoding="utf-8") as handle:
            expected = json.load(handle)["expected"]
        reported = copy.deepcopy(expected)
        # Order, sentences, a missing count and anything extra make no difference.
        reported["findings"].reverse()
        for finding in reported["findings"]:
            finding["message"] = "A sentence in the checker's own words."
        del reported["not_checked"]["ceiling"]
        reported["traceability"] = 1.0
        reported["seal"]["message"] = "The packet carries no seal."
        self.assertEqual(conformance.comparable(reported), conformance.comparable(expected))
        # One finding more, one fewer, or the same finding about another item is a difference.
        for change in (lambda r: r["findings"].append(dict(r["findings"][0])),
                       lambda r: r["findings"].pop(),
                       lambda r: r["findings"][0].update(checklist_item="4"),
                       lambda r: r["untraceable"].append("a1"),
                       lambda r: r["not_checked"].update(quotes=1),
                       lambda r: r["seal"].update(status="valid"),
                       lambda r: r.update(mandate_signature={"status": "unsigned"})):
            other = copy.deepcopy(expected)
            change(other)
            self.assertNotEqual(conformance.comparable(other), conformance.comparable(expected))
        self.assertEqual(conformance.comparable({"well_formed": False, "malformed": ["a reason"]}),
                         {"well_formed": False})


if __name__ == "__main__":
    unittest.main()
