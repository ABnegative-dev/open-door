import contextlib
import io
import json
import os
import tempfile
import unittest

from canary.cli import main
from canary.plan import make_plan
from canary.record import (
    CAUGHT, CLEAN_PASSED, FALSE_ALARM, MISSED, PENDING, WRONG_REASON,
    ResultsError, match, outcomes_in_queue_order, read_results,
)
from canary.report import build_report, render_markdown
from canary.stats import miss_rate_upper_bound

BUNDLES = [
    {"id": "FEE", "defects": [{"type": "court_fee_mismatch", "checklist_items": [5]}]},
    {"id": "LATE", "defects": [{"type": "limitation_no_condonation", "checklist_items": [4]}]},
    {"id": "SIGN", "defects": [{"type": "affidavit_not_attested", "checklist_items": [8]}]},
    {"id": "PAGES", "defects": [{"type": "pagination_or_index", "checklist_items": [1, 2]}]},
    {"id": "TWO", "defects": [
        {"type": "court_fee_mismatch", "checklist_items": [5]},
        {"type": "missing_annexure", "checklist_items": [9]},
    ]},
    {"id": "CLEAN-1", "defects": []},
    {"id": "CLEAN-2", "defects": []},
]

RESULTS = """file_id,flagged,items,seconds,evidence_opened
FEE,yes,5,120,yes
LATE,no,,90,no
SIGN,yes,6,100,yes
PAGES,yes,2,,yes
TWO,yes,9,300,
CLEAN-1,no,,60,no
CLEAN-2,yes,11,80,yes
ORDINARY-17,no,,45,
"""


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class RecordAndReport(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.results_path = self.path("results.csv")
        with open(self.results_path, "w", encoding="utf-8") as handle:
            handle.write(RESULTS)
        self.plan = make_plan(200, 7, "round-trip", days=5, bundles=BUNDLES)

    def path(self, name):
        return os.path.join(self.folder.name, name)

    def outcomes(self, record):
        return {e["file_id"]: e["outcome"] for e in record["entries"]}

    def test_each_canary_is_classified(self):
        record = match(self.plan, read_results(self.results_path))
        self.assertEqual(self.outcomes(record), {
            "FEE": CAUGHT,
            "LATE": MISSED,
            "SIGN": WRONG_REASON,
            "PAGES": CAUGHT,
            "TWO": CAUGHT,
            "CLEAN-1": CLEAN_PASSED,
            "CLEAN-2": FALSE_ALARM,
        })
        self.assertEqual(record["rows_ignored"], 1)

    def test_report_figures(self):
        record = match(self.plan, read_results(self.results_path))
        report = build_report(record, confidence=0.95)
        self.assertEqual(report["seeded"], {"total": 7, "defective": 5, "clean": 2})
        self.assertEqual((report["caught"], report["missed"]), (3, 2))
        self.assertEqual(report["missed_but_flagged_for_another_reason"], 1)
        self.assertAlmostEqual(report["catch_rate"], 0.6)
        self.assertAlmostEqual(report["miss_rate_upper_bound"], miss_rate_upper_bound(5, 2, 0.95))
        self.assertEqual(report["clean_controls_wrongly_flagged"], 1)
        self.assertEqual(report["evidence_opened"], {"recorded": 6, "opened": 4, "share": 4 / 6})
        self.assertEqual(report["median_seconds"], 95)
        self.assertFalse(report["target_met"])
        by_type = {row["type"]: row for row in report["by_defect_type"]}
        # The two-defect canary was flagged under item 9 only: annexure found, fee not.
        self.assertEqual(by_type["court_fee_mismatch"]["caught"], 1)
        self.assertEqual(by_type["court_fee_mismatch"]["missed"], 1)
        self.assertEqual(by_type["missing_annexure"]["caught"], 1)

    def test_report_text_has_the_registrar_sentence(self):
        record = match(self.plan, read_results(self.results_path))
        text = render_markdown(build_report(record))
        bound = 100 * miss_rate_upper_bound(5, 2, 0.95)
        self.assertIn(
            f"With 95% confidence, reviewers miss fewer than {bound:.2f}% of defects of this kind.",
            text,
        )
        self.assertIn("Flagged, but not for the planted defect", text)

    def test_sixty_of_sixty_reads_as_expected(self):
        plan = make_plan(1000, 60, "sixty")
        results = {slot["file_id"]: {
            "flagged": True, "items": [], "seconds": None, "evidence_opened": None,
        } for slot in plan["slots"]}
        report = build_report(match(plan, results))
        self.assertEqual(
            report["sentence"],
            "With 95% confidence, reviewers miss fewer than 4.87% of defects of this kind.",
        )
        self.assertTrue(report["target_met"])

    def test_unreviewed_canaries_are_left_out(self):
        results = read_results(self.results_path)
        del results["LATE"]
        record = match(self.plan, results)
        self.assertEqual(self.outcomes(record)["LATE"], PENDING)
        report = build_report(record)
        self.assertEqual(report["pending"], ["LATE"])
        self.assertEqual(report["reviewed"]["defective"], 4)
        self.assertEqual((report["caught"], report["missed"]), (3, 1))

    def test_nothing_reviewed_yet(self):
        report = build_report(match(self.plan, {}))
        self.assertIsNone(report["miss_rate_upper_bound"])
        self.assertIn("nothing can be said", render_markdown(report))

    def test_outcomes_follow_queue_order(self):
        record = match(self.plan, read_results(self.results_path))
        defective = sorted(
            (e for e in record["entries"] if e["kind"] == "defective"),
            key=lambda e: e["position"],
        )
        self.assertEqual(
            outcomes_in_queue_order(record), [e["outcome"] == CAUGHT for e in defective]
        )

    def test_bad_results_are_refused(self):
        for body in (
            "file_id,flagged\nFEE,maybe\n",
            "file_id,flagged\nFEE,yes\nFEE,no\n",
            "file_id,flagged,items\nFEE,yes,five\n",
            "file,flagged\nFEE,yes\n",
        ):
            with open(self.results_path, "w", encoding="utf-8") as handle:
                handle.write(body)
            with self.assertRaises(ResultsError):
                read_results(self.results_path)


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def path(self, name):
        return os.path.join(self.folder.name, name)

    def test_plan_record_report_round_trip(self):
        key = self.path("key.json")
        with open(key, "w", encoding="utf-8") as handle:
            json.dump({"bundles": BUNDLES}, handle)
        results = self.path("results.csv")
        with open(results, "w", encoding="utf-8") as handle:
            handle.write(RESULTS)
        plan = self.path("plan.json")

        code, out, _ = run_cli(
            "plan", "--queue-size", "200", "--canaries", "7", "--seed", "round-trip",
            "--days", "5", "--answer-key", key, "--out", plan,
        )
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(self.path("plan.csv")))
        self.assertIn("5 defective, 2 clean controls", out)

        code, out, _ = run_cli(
            "record", "--plan", plan, "--results", results, "--out", self.path("record.json")
        )
        self.assertEqual(code, 0)
        with open(self.path("record.json"), encoding="utf-8") as handle:
            self.assertEqual(len(json.load(handle)["entries"]), 7)

        code, out, _ = run_cli(
            "report", "--plan", plan, "--results", results, "--out", self.path("report.md")
        )
        self.assertEqual(code, 0)
        with open(self.path("report.md"), encoding="utf-8") as handle:
            self.assertEqual(handle.read().strip(), out.strip())
        with open(self.path("report.json"), encoding="utf-8") as handle:
            saved = json.load(handle)
        self.assertEqual((saved["caught"], saved["missed"]), (3, 2))

        code, out, _ = run_cli("watch", "--plan", plan, "--results", results)
        self.assertEqual(code, 0)
        self.assertIn("Decision: keep going", out)

    def test_plan_refuses_too_many_canaries(self):
        code, _, err = run_cli(
            "plan", "--queue-size", "5", "--canaries", "6", "--seed", "x",
            "--out", self.path("plan.json"),
        )
        self.assertEqual(code, 1)
        self.assertIn("cannot seed 6 canaries into a queue of 5", err)
        self.assertFalse(os.path.exists(self.path("plan.json")))

    def test_howmany(self):
        code, out, _ = run_cli("howmany", "--target-miss-rate", "0.05", "--confidence", "0.95")
        self.assertEqual(code, 0)
        for number in ("59", "93", "124"):
            self.assertIn(number, out)

    def test_watch_decisions(self):
        _, out, _ = run_cli("watch", "--outcomes", "C" * 18)
        self.assertIn("Decision: oversight holding", out)
        _, out, _ = run_cli("watch", "--outcomes", "CMCMM")
        self.assertIn("Decision: catch rate has slipped", out)
        _, out, _ = run_cli("watch", "--outcomes", "CCCC, CCCM")
        self.assertIn("Decision: keep going", out)
        code, _, err = run_cli("watch", "--outcomes", "CCX")
        self.assertEqual(code, 1)
        self.assertIn("C (caught) and M (missed)", err)


if __name__ == "__main__":
    unittest.main()
