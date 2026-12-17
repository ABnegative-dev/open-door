import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "checkslip", "sample")

DEFECT_TYPES = {
    "missing_annexure",
    "pleading_annexure_mismatch",
    "court_fee_mismatch",
    "limitation_no_condonation",
    "pagination_or_index",
    "vakalatnama_or_verification",
    "wrong_bench",
    "affidavit_not_attested",
}


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as handle:
        return handle.read()


class Sample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = json.loads(read(SAMPLE, "answer_key.json"))
        cls.bundles = cls.key["bundles"]

    def test_twelve_bundles_eight_defective_four_clean(self):
        self.assertEqual(len(self.bundles), 12)
        self.assertEqual(sum(1 for b in self.bundles if b["defects"]), 8)
        self.assertEqual(sum(1 for b in self.bundles if not b["defects"]), 4)

    def test_every_defect_type_is_planted_once(self):
        planted = [d["type"] for b in self.bundles for d in b["defects"]]
        self.assertEqual(sorted(planted), sorted(DEFECT_TYPES))
        self.assertEqual(set(self.key["defect_types"]), DEFECT_TYPES)

    def test_checklist_items_exist(self):
        checklist = read(ROOT, "checkslip", "checklist.md")
        numbers = {int(n) for n in re.findall(r"^\| (\d+) \|", checklist, flags=re.M)}
        self.assertEqual(numbers, set(range(1, 13)))
        for bundle in self.bundles:
            for defect in bundle["defects"]:
                self.assertTrue(defect["checklist_items"])
                self.assertTrue(set(defect["checklist_items"]) <= numbers)
                self.assertTrue(defect["where"])

    def test_every_file_is_watermarked_synthetic(self):
        names = sorted(os.listdir(SAMPLE))
        self.assertEqual(len([n for n in names if n.startswith("CS-")]), 12)
        for name in names:
            first_line = read(SAMPLE, name).splitlines()[0]
            if name.endswith(".json"):
                self.assertIn("SYNTHETIC", self.key["notice"])
                self.assertEqual(list(self.key)[0], "notice")
            else:
                self.assertIn("SYNTHETIC", first_line, name)

    def test_each_bundle_has_index_pleading_and_annexures(self):
        for bundle in self.bundles:
            text = read(SAMPLE, bundle["file"])
            self.assertIn(bundle["id"], text.splitlines()[0])
            self.assertIn("HIGH COURT OF NAVAPURA", text)
            for heading in ("## Filing sheet", "## Index", "## Annexures and other papers as filed"):
                self.assertIn(heading, text, bundle["id"])
            self.assertIn("**Verification.**", text)

    def test_file_names_do_not_give_the_answer_away(self):
        for bundle in self.bundles:
            self.assertRegex(bundle["file"], r"^CS-\d{4}\.md$")


if __name__ == "__main__":
    unittest.main()
