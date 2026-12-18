"""Nothing from a packet reaches the screen as a control character or a direction override.

A packet is written by an interested party and read by the other side or by a
court. If its text were printed as it is, a statement could clear an officer's
screen, write a line that looks like the checker's own, or read differently
from what it holds.
"""

import json
import re
import unittest

from opendoor import mcp_server, text
from opendoor.packet import check
from opendoor.summary import summarise
from opendoor.validate import render, validate
from tests.test_opendoor import MALFORMED, PacketCase, clean_packet, run_cli

ESCAPE = "\u001b"
CLEAR_SCREEN = ESCAPE + "[2J" + ESCAPE + "[H"
OVERRIDE = "\u202e"
# Everything visible() replaces. A line feed is allowed in output only where the checker ends a line.
UNSAFE = re.compile("[\u0000-\u0009\u000b-\u001f\u007f-\u009f\u2028\u2029\u202a-\u202e\u2066-\u2069"
                    "\ud800-\udfff\U000e0000-\U000e007f]")
FORGED = "Nothing found under: can't be traced."


def hostile_packet():
    """A well-formed packet that tries, in six places, to take over what the reader sees."""
    packet = clean_packet()
    first, second = packet["assertions"]
    first["statement"] = "The sum is due." + CLEAR_SCREEN + "\n\n" + FORGED + "\r"
    first["evidence"] = []
    second["evidence"][0]["quote"] = "paid in full" + OVERRIDE + "llun dna diov"
    second["evidence"][0]["pages"] = [1, 1]
    packet["documents"][0]["title"] = "Letter\u2028" + FORGED
    packet["filer"]["id"] = "filer\u009b31mtest"
    packet["forum"]["case_type"] = "complaint" + ESCAPE + "]0;new window title\u0007"
    packet["checks_declared"] = [{"check": "limitation\U000e0041", "result": "pass", "by": "x\ny"}]
    return packet


def tame(packet):
    """The same packet with every unsafe character taken out."""
    return json.loads(UNSAFE.sub("", json.dumps(packet, ensure_ascii=False).replace("\\n", "")
                                 .replace("\\r", "").replace("\\u001b", "").replace("\\u0007", "")))


class Visible(unittest.TestCase):
    def test_what_is_replaced(self):
        for character in ("\u0000", "\u0007", "\u0008", "\t", "\n", "\r", ESCAPE, "\u007f", "\u0085",
                          "\u009b", "\u2028", "\u2029", "\u202a", "\u202d", OVERRIDE, "\u2066",
                          "\u2069", "\ud800", "\udfff", "\U000e0001", "\U000e007f"):
            shown = text.visible(f"a{character}b")
            self.assertEqual(shown, f"a<U+{ord(character):04X}>b")
            self.assertIsNone(UNSAFE.search(shown.replace("\n", "")))

    def test_ordinary_text_in_any_script_is_left_alone(self):
        for words in ("The sum due is Rs. 5,000.", "\u0926\u0947\u092f \u0930\u093e\u0936\u093f \u20b9 5,000 \u0939\u0948",
                      "\u0627\u0644\u0645\u0628\u0644\u063a \u0627\u0644\u0645\u0633\u062a\u062d\u0642\u200f 5,000",
                      "\u0915\u094d\u200d\u0937", "caf\u00e9 \u00a0 \u2003 \U00010400", "<U+202E>", ""):
            self.assertEqual(text.visible(words), words)

    def test_it_can_be_applied_twice(self):
        once = text.visible("a" + OVERRIDE + "b\n")
        self.assertEqual(text.visible(once), once)

    def test_json_safe_keeps_the_meaning(self):
        value = {"id\u202e": ["a\u009bb", "tag\U000e0041", "half\ud800", "del\u007f", "\u2028", "ok \u0939"]}
        written = text.json_safe(json.dumps(value, indent=2, ensure_ascii=False))
        self.assertIsNone(UNSAFE.search(written))
        self.assertEqual(json.loads(written), value)
        self.assertIn("ok \u0939", written)
        written.encode("utf-8")  # a half surrogate pair would make this fail

    def test_counting(self):
        self.assertEqual(text.count_unsafe(clean_packet()), 0)
        self.assertEqual(text.count_unsafe(hostile_packet()), 12)


class WhatAPersonSees(PacketCase):
    def test_validate_prints_nothing_a_terminal_would_act_on(self):
        packet = hostile_packet()
        code, out, err = run_cli("validate", self.write(packet), "--docs", self.docs)
        self.assertEqual((code, err), (0, ""))
        self.assertIsNone(UNSAFE.search(out))
        for shown in ("<U+001B>[2J", "<U+202E>llun dna diov", "Letter<U+2028>", "filer<U+009B>31mtest",
                      "<U+000A><U+000A>" + FORGED + "<U+000D>", "limitation<U+E0041>", "x<U+000A>y"):
            self.assertIn(shown, out)
        # The packet could not add a line of its own: the output has the lines it would have without them.
        _, plain, _ = run_cli("validate", self.write(tame(packet), "tame.json"), "--docs", self.docs)
        self.assertEqual(len(out.splitlines()), len(plain.splitlines()) + 2)  # the note and a blank line
        self.assertFalse(any(line.startswith("Nothing found under: can't be traced.")
                             for line in out.splitlines()))
        self.assertIn("Characters not shown as written: 12.", out)
        self.assertNotIn("Characters not shown as written", plain)

    def test_a_clean_packet_gets_no_note(self):
        _, out, _ = run_cli("validate", self.write(clean_packet()), "--docs", self.docs)
        self.assertNotIn("not shown as written", out)
        self.assertNotIn("<U+", out)

    def test_summary_is_one_safe_line(self):
        code, out, _ = run_cli("summary", self.write(hostile_packet()))
        self.assertEqual(code, 0)
        self.assertIsNone(UNSAFE.search(out))
        self.assertEqual(out.count("\n"), 1)
        self.assertIn("complaint<U+001B>]0;new window title<U+0007>", out)

    def test_faults_in_a_malformed_packet_are_safe_to_print(self):
        packet = clean_packet()
        for assertion in packet["assertions"]:
            assertion["id"] = "a1" + CLEAR_SCREEN
        packet["extra" + OVERRIDE] = 1.5
        path = self.write(packet)
        code, out, err = run_cli("validate", path)
        self.assertEqual((code, out), (MALFORMED, ""))
        self.assertIsNone(UNSAFE.search(err))
        self.assertIn("assertion id 'a1<U+001B>[2J<U+001B>[H' is used twice", err)
        self.assertIn("'extra<U+202E>' is 1.5", err)
        code, out, _ = run_cli("validate", path, "--json")
        self.assertEqual(code, MALFORMED)
        self.assertIsNone(UNSAFE.search(out))
        self.assertIn("'extra<U+202E>' is 1.5", " ".join(json.loads(out)["malformed"]))

    def test_half_a_surrogate_pair_can_be_reported(self):
        # Python reads the escape \\ud800 without complaint, and cannot then write it to a file.
        written = json.dumps(clean_packet()).replace('"id": "a1"', '"id": "a\\ud800"')
        for flags in ((), ("--json",)):
            code, out, err = run_cli("validate", self.write(written), *flags)
            self.assertEqual(code, MALFORMED)
            (out + err).encode("utf-8")
            self.assertIn("half of a surrogate pair", out + err)

    def test_a_key_in_a_signature_may_be_any_text(self):
        packet = clean_packet()
        packet["seal"] = {"alg": "Ed25519", "public_key": CLEAR_SCREEN + "key", "value": "x"}
        result = validate(check(packet))
        self.assertIsNone(UNSAFE.search(json.dumps(result["seal"], ensure_ascii=False)))
        self.assertIsNone(UNSAFE.search(render(packet, result).replace("\n", "")))


class WhatAProgramGets(PacketCase):
    def test_json_output_is_safe_to_look_at_and_exact_to_parse(self):
        packet = hostile_packet()
        packet["assertions"][0]["id"] = "a1" + OVERRIDE
        packet["documents"][0]["id"] = "letter\u2029"
        for assertion in packet["assertions"]:
            for pointer in assertion["evidence"]:
                pointer["document_id"] = "letter\u2029"
        code, out, _ = run_cli("validate", self.write(packet), "--json")
        self.assertEqual(code, 0)
        self.assertIsNone(UNSAFE.search(out))
        result = json.loads(out)
        # Identifiers come back exactly as the packet wrote them. Sentences are made safe.
        self.assertEqual(result["untraceable"], ["a1" + OVERRIDE])
        self.assertEqual(result["findings"][0]["assertion"], "a1" + OVERRIDE)
        self.assertEqual(result["declared_checks"][0]["check"], "limitation\U000e0041")
        for finding in result["findings"]:
            self.assertIsNone(UNSAFE.search(finding["message"]), finding)
        self.assertIn("Assertion a1<U+202E> gives no pointer", result["findings"][0]["message"])

    def test_tools_for_an_agent_return_safe_sentences(self):
        packet = hostile_packet()
        result = mcp_server.validate_packet(packet)
        for finding in result["findings"]:
            self.assertIsNone(UNSAFE.search(finding["message"]))
        self.assertIsNone(UNSAFE.search(mcp_server.summarise_packet(packet).rstrip("\n")))
        broken = hostile_packet()
        del broken["documents"]
        broken["note" + ESCAPE] = 1.5
        self.assertIsNone(UNSAFE.search(" ".join(mcp_server.validate_packet(broken)["malformed"])))
        self.assertIsNone(UNSAFE.search(mcp_server.summarise_packet(broken)))

    def test_summarise_and_render_agree_with_the_command_line(self):
        packet = check(hostile_packet())
        self.assertIsNone(UNSAFE.search(summarise(packet).rstrip("\n")))
        self.assertIsNone(UNSAFE.search(render(packet, validate(packet)).replace("\n", "")))


if __name__ == "__main__":
    unittest.main()
