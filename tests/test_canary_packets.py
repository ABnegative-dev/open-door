"""A Canary seeding plan can reference claim packets as well as paper bundles."""

import copy
import os
import tempfile
import unittest

from canary.plan import PlanError, attach_packets, load_answer_key, make_plan, write_plan
from opendoor.packet import load_packet
from tests.test_roundtrip import run_cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "checkslip", "sample")
PACKETS = os.path.join(ROOT, "examples", "packets")


class CanaryPackets(unittest.TestCase):
    def setUp(self):
        self.bundles = load_answer_key(os.path.join(SAMPLE, "answer_key.json"))

    def test_plan_can_point_at_packets(self):
        plan = attach_packets(make_plan(240, 12, "x", 10, copy.deepcopy(self.bundles)), PACKETS)
        self.assertEqual(plan["packets"], PACKETS)
        for slot in plan["slots"]:
            self.assertEqual(slot["packet"], f"{slot['file_id']}/packet.json")
            load_packet(os.path.join(PACKETS, slot["packet"]))
        with tempfile.TemporaryDirectory() as folder:
            write_plan(plan, os.path.join(folder, "plan.json"), os.path.join(folder, "plan.csv"))
            with open(os.path.join(folder, "plan.csv"), encoding="utf-8") as handle:
                rows = handle.read().splitlines()
        self.assertTrue(rows[0].endswith(",packet"))
        self.assertTrue(all(row.endswith("/packet.json") for row in rows[1:]))

    def test_plan_without_packets_is_unchanged(self):
        plan = make_plan(240, 12, "x", 10, copy.deepcopy(self.bundles))
        self.assertNotIn("packets", plan)
        self.assertTrue(all("packet" not in slot for slot in plan["slots"]))

    def test_every_canary_must_have_a_packet(self):
        plan = make_plan(50, 2, "x")
        with self.assertRaises(PlanError):
            attach_packets(plan, PACKETS)

    def test_command_line_option(self):
        with tempfile.TemporaryDirectory() as folder:
            code, out, _ = run_cli(
                "plan", "--queue-size", "240", "--canaries", "12", "--seed", "x", "--days", "10",
                "--answer-key", os.path.join(SAMPLE, "answer_key.json"), "--packets", PACKETS,
                "--out", os.path.join(folder, "plan.json"),
            )
            self.assertEqual(code, 0)
            self.assertIn("(packet CS-0006/packet.json)", out)
            code, _, err = run_cli(
                "plan", "--queue-size", "50", "--canaries", "2", "--seed", "x",
                "--packets", PACKETS, "--out", os.path.join(folder, "other.json"),
            )
            self.assertEqual(code, 1)
            self.assertIn("no packet.json", err)


if __name__ == "__main__":
    unittest.main()
