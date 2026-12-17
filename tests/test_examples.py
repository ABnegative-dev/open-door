"""The files in examples/ are real output: these tests regenerate and compare them."""

import os
import tempfile
import unittest

from tests.test_roundtrip import run_cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(ROOT, "examples")
ANSWER_KEY = os.path.join(ROOT, "checkslip", "sample", "answer_key.json")
LABEL = "Worked example with made-up reviewer outcomes. Not a real audit."


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


class WorkedExample(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.plan = os.path.join(self.folder.name, "plan.json")
        self.results = os.path.join(EXAMPLES, "results.csv")
        code, _, _ = run_cli(
            "plan", "--queue-size", "240", "--canaries", "12", "--seed", "navapura-demo-2026",
            "--days", "10", "--answer-key", ANSWER_KEY, "--out", self.plan,
        )
        self.assertEqual(code, 0)

    def assertSameAsExample(self, name):
        self.assertEqual(
            read(os.path.join(self.folder.name, name)), read(os.path.join(EXAMPLES, name)), name
        )

    def test_plan_is_reproduced_from_the_seed(self):
        self.assertSameAsExample("plan.json")
        self.assertSameAsExample("plan.csv")

    def test_record_and_report_are_reproduced(self):
        run_cli("record", "--plan", self.plan, "--results", self.results,
                "--out", os.path.join(self.folder.name, "record.json"))
        run_cli("report", "--plan", self.plan, "--results", self.results, "--label", LABEL,
                "--out", os.path.join(self.folder.name, "report.md"))
        for name in ("record.json", "report.md", "report.json"):
            self.assertSameAsExample(name)

    def test_example_headline(self):
        report = read(os.path.join(EXAMPLES, "report.md"))
        self.assertIn("| Defective canaries caught | 7 of 8 |", report)
        self.assertIn("| Clean controls wrongly flagged | 1 of 4 |", report)
        self.assertIn(
            "With 95% confidence, reviewers miss fewer than 47.07% of defects of this kind.",
            report,
        )

    def test_watch_and_howmany_output(self):
        _, out, _ = run_cli("watch", "--plan", self.plan, "--results", self.results)
        self.assertEqual(out, read(os.path.join(EXAMPLES, "watch.txt")))
        _, out, _ = run_cli("howmany", "--target-miss-rate", "0.05", "--confidence", "0.95")
        self.assertEqual(out, read(os.path.join(EXAMPLES, "howmany.txt")))


if __name__ == "__main__":
    unittest.main()
