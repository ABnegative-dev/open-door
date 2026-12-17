"""Signed mandates. Needs the optional `cryptography` library, except where it tests its absence."""

import base64
import json
import os
import tempfile
import unittest
from unittest import mock

from opendoor import signing
from opendoor.packet import check, problems_in
from opendoor.validate import SIGNATURE, render, validate
from tests.test_opendoor import MALFORMED, PACKETS, ROOT, agent_packet, run_cli

KEYS = os.path.join(ROOT, "examples", "keys")
NEEDS_LIBRARY = unittest.skipUnless(signing.available(), "the cryptography library is not installed")


def example_key():
    return signing.read_key(os.path.join(KEYS, "example-mandate-key.private"))


class WithoutTheLibrary(unittest.TestCase):
    def test_unsigned_mandate_is_reported_as_unsigned(self):
        result = validate(check(agent_packet()))
        self.assertEqual(result["mandate_signature"]["status"], signing.UNSIGNED)
        self.assertEqual(result["findings"], [])
        self.assertIn("Mandate signature: unsigned", render(agent_packet(), result))

    def test_packet_without_a_mandate_says_nothing_about_signatures(self):
        packet = agent_packet()
        packet["prepared_by"] = {"mode": "person"}
        del packet["mandate"]
        result = validate(check(packet))
        self.assertIsNone(result["mandate_signature"])
        self.assertNotIn("Mandate signature", render(packet, result))

    def test_signed_mandate_is_not_checked_when_the_library_is_missing(self):
        with open(os.path.join(PACKETS, "M-01", "packet.json"), encoding="utf-8") as handle:
            packet = json.load(handle)
        with mock.patch.object(signing, "_ed25519", return_value=None):
            self.assertFalse(signing.available())
            result = validate(check(packet))
            self.assertEqual(result["mandate_signature"]["status"], signing.NOT_CHECKED)
            self.assertEqual(result["counts"][SIGNATURE], 0)
            self.assertIn("Mandate signature: not checked", render(packet, result))
            with tempfile.TemporaryDirectory() as folder:
                code, _, err = run_cli("keygen", "--out", folder)
            self.assertEqual(code, MALFORMED)
            self.assertIn("cryptography", err)

    def test_canonical_form_is_sorted_compact_and_leaves_the_signature_out(self):
        mandate = {"b": 1, "a": {"d": "é", "c": [1, 2]}, "signature": {"value": "x"}}
        self.assertEqual(signing.canonical(mandate), '{"a":{"c":[1,2],"d":"é"},"b":1}'.encode("utf-8"))

    def test_signature_must_have_its_three_parts(self):
        packet = agent_packet()
        packet["mandate"]["signature"] = {"alg": "Ed25519", "value": "abc"}
        self.assertTrue(problems_in(packet))

    def test_example_key_is_loudly_labelled(self):
        for name in ("example-mandate-key.private", "README.md"):
            with open(os.path.join(KEYS, name), encoding="utf-8") as handle:
                self.assertIn("PROTECTS NOTHING", handle.read().upper(), name)


@NEEDS_LIBRARY
class Signing(unittest.TestCase):
    def setUp(self):
        self.packet = signing.sign_mandate(agent_packet(), example_key())

    def status(self, trusted=None):
        result = validate(check(self.packet), trusted_keys=trusted)
        return result["mandate_signature"]["status"], result["counts"][SIGNATURE]

    def test_signed_mandate_is_valid_and_signing_is_repeatable(self):
        self.assertEqual(self.status(), (signing.VALID, 0))
        again = signing.sign_mandate(agent_packet(), example_key())
        self.assertEqual(again["mandate"]["signature"], self.packet["mandate"]["signature"])
        self.assertEqual(self.packet["mandate"]["signature"]["signed"], signing.SIGNED)
        self.assertIn("does not show who holds that key",
                      validate(self.packet)["mandate_signature"]["message"])

    def test_mandate_changed_after_signing_does_not_match(self):
        self.packet["mandate"]["scope"]["ceiling"]["amount"] = 999999
        self.assertEqual(self.status(), (signing.NO_MATCH, 1))
        result = validate(self.packet)
        self.assertEqual(result["traceability"], 1.0)
        self.assertIn("Mandate signature: does not match", render(self.packet, result))

    def test_unreadable_signature_does_not_match(self):
        self.packet["mandate"]["signature"]["value"] = "not base64 at all"
        self.assertEqual(self.status(), (signing.NO_MATCH, 1))
        self.packet = signing.sign_mandate(agent_packet(), example_key())
        self.packet["mandate"]["signature"]["alg"] = "ROT13"
        self.assertEqual(self.status(), (signing.NO_MATCH, 1))

    def test_trusted_keys(self):
        listed = signing.read_trusted_keys(os.path.join(KEYS, "trusted-keys.txt"))
        self.assertEqual(listed, {self.packet["mandate"]["signature"]["public_key"]})
        self.assertEqual(self.status(listed), (signing.VALID, 0))
        other = {base64.b64encode(bytes(32)).decode("ascii")}
        self.assertEqual(self.status(other), (signing.UNLISTED, 1))
        result = validate(self.packet, trusted_keys=other)
        self.assertIn("signed by a key this forum has not been told about",
                      render(self.packet, result))

    def test_keygen_and_sign_mandate_commands(self):
        with tempfile.TemporaryDirectory() as folder:
            unsigned = os.path.join(folder, "packet.json")
            with open(unsigned, "w", encoding="utf-8") as handle:
                json.dump(agent_packet(), handle)
            code, out, _ = run_cli("keygen", "--out", os.path.join(folder, "keys"))
            self.assertEqual(code, 0)
            self.assertIn("does not show who holds the key", out)
            private = os.path.join(folder, "keys", "mandate-key.private")
            public = os.path.join(folder, "keys", "mandate-key.public")
            signed = os.path.join(folder, "signed.json")
            code, _, err = run_cli("sign-mandate", unsigned, "--key", private, "--out", signed)
            self.assertEqual(code, 0, err)
            code, out, _ = run_cli("validate", signed, "--trusted-keys", public)
            self.assertEqual(code, 0)
            self.assertIn("Mandate signature: valid", out)
            code, out, _ = run_cli(
                "validate", signed, "--trusted-keys", os.path.join(KEYS, "trusted-keys.txt"))
            self.assertEqual(code, 0)
            self.assertIn("Mandate signature: signed by a key this forum has not been told about", out)
            code, _, err = run_cli("sign-mandate", unsigned, "--key", public + ".missing", "--out", signed)
            self.assertEqual(code, MALFORMED)


if __name__ == "__main__":
    unittest.main()
