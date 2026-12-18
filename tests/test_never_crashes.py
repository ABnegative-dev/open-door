"""A packet of the wrong shape is reported as malformed. It never makes the checker fall over.

A value in an example packet is replaced by a value of the wrong kind: a list
where a word is expected, a number where an object is expected, and so on. The
checker must then do one of two things. It says the packet is malformed, or it
finds the packet still well formed and checks it. Any other error is a fault
in the checker.

The full product, every place in every example with every wrong value, is some
42,000 cases and takes most of a minute, so two fixed samples of it are run
here. There is no randomness: the same cases run every time.
"""

import copy
import json
import os
import unittest

from opendoor.packet import PacketError, check
from opendoor.summary import summarise
from opendoor.validate import render, validate
from tests.test_opendoor import EXAMPLES, PACKETS, agent_packet

WRONG = (None, True, 0, 1.5, "", "x", [], {}, [1], {"a": 1})
# 53 shares no factor with the ten wrong values, so the value used moves on from place to place.
STRIDE = 53


def full_packet():
    """A well-formed packet that uses every member the draft defines, the optional ones included."""
    key = "11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo="
    packet = agent_packet()
    packet["note"] = "A note."
    packet["forum"]["checklist"] = "the forum's checklist"
    packet["human_review"]["statement"] = "I have read this."
    packet["assertions"][0]["value"].update(text="Order 1", date="2026-02-01")
    packet["assertions"][0]["evidence"][0]["paragraph"] = "4(b)"
    packet["checklist_claims"][0]["note"] = "A note."
    packet["checklist_claims"].append({"item": "7(b)", "answer": "in_order"})
    packet["checks_declared"] = [{"check": "pointers_resolve", "result": "pass", "by": "agent"}]
    mandate = packet["mandate"]
    mandate["agent"]["key"] = key
    mandate["may_settle"] = {"allowed": True, "floor": {"amount": "4000.50", "currency": "INR"},
                             "may_release_other_claims": True, "note": "A note."}
    mandate["answerable"] = {"who": "named_person", "name": "A person", "statement": "I answer for it."}
    mandate["signature"] = {"alg": "Ed25519", "public_key": key, "value": "not a signature"}
    packet["seal"] = {"alg": "Ed25519", "public_key": key, "value": "not a signature"}
    return packet


def example(name):
    with open(os.path.join(PACKETS, name, "packet.json"), encoding="utf-8") as handle:
        return json.load(handle)


def places(value, path="", kind=""):
    """Every place in a JSON value where another value could be put.

    Yields (holder, key, path, kind). `path` says where the place is, such as
    assertions[2].evidence[0].page, and `kind` is the path without the numbers,
    assertions[].evidence[].page, which is the same for every pointer.
    """
    if isinstance(value, dict):
        for key in value:
            here = f"{path}.{key}" if path else key
            sort = f"{kind}.{key}" if kind else key
            yield value, key, here, sort
            yield from places(value[key], here, sort)
    elif isinstance(value, list):
        for number in range(len(value)):
            here, sort = f"{path}[{number}]", kind + "[]"
            yield value, number, here, sort
            yield from places(value[number], here, sort)


class NeverCrashes(unittest.TestCase):
    def setUp(self):
        self.malformed = self.checked = 0

    def put(self, name, packet, holder, key, path, wrong):
        """Put `wrong` at one place, run the checker over the packet, and put the old value back."""
        original = holder[key]
        holder[key] = copy.deepcopy(wrong)
        try:
            try:
                check(packet)
            except PacketError:
                self.malformed += 1
                return
            docs = os.path.join(PACKETS, name, "docs")
            result = validate(packet, docs if os.path.isdir(docs) else None)
            render(packet, result)
            summarise(packet)
            self.checked += 1
        except Exception as error:  # the point of the test: nothing else may be raised
            self.fail(f"{name}: with {path} set to {wrong!r} the checker raised "
                      f"{type(error).__name__}: {error}")
        finally:
            holder[key] = original

    def test_every_kind_of_place_with_every_wrong_value(self):
        seen = set()
        for name in EXAMPLES:
            packet = example(name)
            for holder, key, path, kind in list(places(packet)):
                if kind not in seen:
                    seen.add(kind)
                    for wrong in WRONG:
                        self.put(name, packet, holder, key, path, wrong)
        # The examples between them use every member the draft defines, the optional ones included.
        for kind in ("mandate.answerable.who", "mandate.agent.key", "mandate.signature.value",
                     "seal.alg", "assertions[].evidence[].pages[]", "checks_declared[].result",
                     "checklist_claims[].item", "documents[].sha256"):
            self.assertIn(kind, seen)
        # Both outcomes were reached, so neither half of put() went unused.
        self.assertGreater(self.malformed, 500)
        self.assertGreater(self.checked, 50)

    def test_every_member_the_draft_defines_with_every_wrong_value(self):
        # The examples leave a few optional members out. This packet has them all.
        packet = check(full_packet())
        kinds = set()
        for holder, key, path, kind in list(places(packet)):
            kinds.add(kind)
            for wrong in WRONG:
                self.put("a packet with every member", packet, holder, key, path, wrong)
        for kind in ("note", "forum.checklist", "human_review.statement", "assertions[].value.text",
                     "assertions[].evidence[].paragraph", "checklist_claims[].note",
                     "mandate.may_settle.floor.currency", "mandate.may_settle.note",
                     "mandate.answerable.name", "mandate.answerable.statement", "seal.value"):
            self.assertIn(kind, kinds)
        self.assertGreater(self.malformed, 500)
        self.assertGreater(self.checked, 50)
        self.assertEqual(packet, check(full_packet()))

    def test_a_file_name_the_system_cannot_open(self):
        packet = example("CS-0001")
        packet["documents"][0]["file"] = "a\u0000b.txt"
        result = validate(check(packet), os.path.join(PACKETS, "CS-0001", "docs"))
        self.assertEqual(result["counts"]["points_nowhere"], 1)

    def test_every_place_in_every_example_at_a_fixed_stride(self):
        case = 0
        for name in EXAMPLES:
            packet = example(name)
            for holder, key, path, _ in list(places(packet)):
                for wrong in WRONG:
                    case += 1
                    if case % STRIDE == 0:
                        self.put(name, packet, holder, key, path, wrong)
        self.assertGreater(self.malformed, 500)
        self.assertGreater(self.checked, 30)

    def test_a_packet_that_is_not_an_object(self):
        for wrong in WRONG:
            with self.assertRaises(PacketError, msg=repr(wrong)):
                check(copy.deepcopy(wrong))

    def test_the_example_packets_are_left_as_they_were(self):
        packet = example("M-03")
        before = copy.deepcopy(packet)
        for holder, key, path, _ in list(places(packet))[::7]:
            self.put("M-03", packet, holder, key, path, [1])
        self.assertEqual(packet, before)


if __name__ == "__main__":
    unittest.main()
