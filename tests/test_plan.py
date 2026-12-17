import json
import os
import tempfile
import unittest

from canary.plan import PlanError, draw_positions, load_plan, make_plan, write_plan

BUNDLES = [
    {"id": "A", "defects": [{"type": "court_fee_mismatch", "checklist_items": [5]}]},
    {"id": "B", "defects": []},
    {"id": "C", "defects": [{"type": "missing_annexure", "checklist_items": [9]}]},
]
PINNED = [6, 35, 42, 53, 73]


class Planning(unittest.TestCase):
    def test_same_seed_gives_the_same_plan(self):
        first = make_plan(500, 20, "registry-2026", days=10)
        second = make_plan(500, 20, "registry-2026", days=10)
        self.assertEqual(first, second)

    def test_different_seed_gives_a_different_plan(self):
        first = draw_positions(500, 20, "seed-one")
        second = draw_positions(500, 20, "seed-two")
        self.assertNotEqual(first, second)

    def test_known_draw_is_stable_across_versions(self):
        # Pinned so that a change to the drawing method cannot go unnoticed.
        self.assertEqual(draw_positions(100, 5, "pinned"), PINNED)

    def test_positions_are_distinct_sorted_and_in_range(self):
        positions = draw_positions(240, 12, "x")
        self.assertEqual(len(set(positions)), 12)
        self.assertEqual(positions, sorted(positions))
        self.assertTrue(all(1 <= p <= 240 for p in positions))

    def test_every_position_can_be_drawn(self):
        self.assertEqual(draw_positions(7, 7, "x"), [1, 2, 3, 4, 5, 6, 7])

    def test_draw_is_roughly_uniform(self):
        counts = [0] * 10
        for seed in range(2000):
            for position in draw_positions(10, 1, seed):
                counts[position - 1] += 1
        self.assertTrue(all(140 <= c <= 260 for c in counts), counts)

    def test_refuses_more_canaries_than_files(self):
        with self.assertRaises(PlanError):
            make_plan(10, 11, "x")

    def test_refuses_to_reuse_a_bundle(self):
        with self.assertRaises(PlanError):
            make_plan(100, 4, "x", bundles=BUNDLES)

    def test_days_split_the_queue_evenly(self):
        plan = make_plan(100, 100, "x", days=4)
        per_day = {}
        for slot in plan["slots"]:
            per_day.setdefault(slot["day"], []).append(slot["position_in_day"])
        self.assertEqual(sorted(per_day), [1, 2, 3, 4])
        for positions in per_day.values():
            self.assertEqual(positions, list(range(1, 26)))

    def test_bundles_are_assigned_once_each(self):
        plan = make_plan(50, 3, "x", bundles=BUNDLES)
        self.assertEqual(sorted(s["file_id"] for s in plan["slots"]), ["A", "B", "C"])
        kinds = {s["file_id"]: s["kind"] for s in plan["slots"]}
        self.assertEqual(kinds, {"A": "defective", "B": "clean", "C": "defective"})

    def test_without_answer_key_canaries_are_numbered(self):
        plan = make_plan(50, 2, "x")
        self.assertEqual([s["file_id"] for s in plan["slots"]], ["CANARY-001", "CANARY-002"])
        self.assertTrue(all(s["kind"] == "defective" for s in plan["slots"]))

    def test_write_and_load(self):
        plan = make_plan(50, 3, "x", days=5, bundles=BUNDLES)
        with tempfile.TemporaryDirectory() as folder:
            json_path = os.path.join(folder, "plan.json")
            csv_path = os.path.join(folder, "plan.csv")
            write_plan(plan, json_path, csv_path)
            self.assertEqual(load_plan(json_path), plan)
            with open(csv_path, encoding="utf-8") as handle:
                rows = handle.read().splitlines()
            self.assertEqual(len(rows), 4)
            self.assertTrue(rows[0].startswith("file_id,position,day"))

    def test_load_rejects_other_json(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "other.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"hello": "world"}, handle)
            with self.assertRaises(PlanError):
                load_plan(path)


if __name__ == "__main__":
    unittest.main()
