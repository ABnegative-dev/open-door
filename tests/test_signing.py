"""Signed mandates. Needs the optional `cryptography` library, except where it tests its absence."""

import base64
import json
import os
import tempfile
import unittest
from unittest import mock

from opendoor import signing
from opendoor.canonical import canonical
from opendoor.packet import check, load_packet, problems_in
from opendoor.validate import SIGNATURE, render, validate
from scripts import example_keys
from tests.test_opendoor import MALFORMED, PACKETS, ROOT, agent_packet, run_cli

KEYS = os.path.join(ROOT, "examples", "keys")
NEEDS_LIBRARY = unittest.skipUnless(signing.available(), "the cryptography library is not installed")
PRINCIPAL = example_keys.private("principal")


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

    def test_what_is_signed_is_a_context_line_and_the_canonical_mandate(self):
        mandate = {"b": 1, "a": {"d": "é", "c": [1, 2]}, "signature": {"value": "x"}}
        self.assertEqual(
            signing.mandate_bytes(mandate),
            b"open-door/mandate/0.2\n" + '{"a":{"c":[1,2],"d":"é"},"b":1}'.encode("utf-8"),
        )
        unsigned = {key: value for key, value in mandate.items() if key != "signature"}
        self.assertEqual(signing.mandate_bytes(mandate), signing.MANDATE_CONTEXT + canonical(unsigned))

    def test_signature_must_have_its_three_parts(self):
        packet = agent_packet()
        packet["mandate"]["signature"] = {"alg": "Ed25519", "value": "abc"}
        self.assertTrue(problems_in(packet))

    def test_keys_are_compared_as_bytes(self):
        key = example_keys.public("principal")
        self.assertTrue(signing.same_key(key, key))
        # The last character of 32 bytes in base64 carries two unused bits. "o=" and "p=" end the same bytes.
        self.assertTrue(key.endswith("o="))
        other_spelling = key[:-2] + "p="
        self.assertEqual(base64.b64decode(other_spelling), base64.b64decode(key))
        self.assertTrue(signing.same_key(key, other_spelling))
        self.assertFalse(signing.same_key(key, example_keys.public("unlisted")))
        self.assertFalse(signing.same_key(key, "not a key"))

    def test_no_private_key_file_is_kept_and_the_example_keys_are_labelled(self):
        self.assertEqual(sorted(os.listdir(KEYS)), [
            "README.md", "agent-operator.public", "principal.public", "trusted-keys.txt", "unlisted.public",
        ])
        with open(os.path.join(KEYS, "README.md"), encoding="utf-8") as handle:
            readme = " ".join(handle.read().split())
        self.assertIn("RFC 8032, section 7.1", readme)
        self.assertIn("they protect nothing", readme)
        for role in example_keys.RFC8032:
            path = os.path.join(KEYS, role + ".public")
            self.assertEqual(signing.read_key(path), example_keys.public(role))
            with open(path, encoding="utf-8") as handle:
                self.assertIn("It protects nothing", handle.readline())
        self.assertEqual(signing.read_trusted_keys(os.path.join(KEYS, "trusted-keys.txt")),
                         {example_keys.public("principal")})


@NEEDS_LIBRARY
class ExampleKeys(unittest.TestCase):
    def test_they_are_the_rfc_8032_test_vectors(self):
        for role, (_, secret, public) in example_keys.RFC8032.items():
            self.assertEqual(signing.public_key_of(example_keys.private(role)),
                             base64.b64encode(bytes.fromhex(public)).decode("ascii"), role)
            self.assertEqual(len(bytes.fromhex(secret)), 32)
        # RFC 8032, section 7.1, TEST 1: the signature of the empty message.
        from cryptography.hazmat.primitives.asymmetric import ed25519
        key = ed25519.Ed25519PrivateKey.from_private_bytes(bytes.fromhex(example_keys.RFC8032["principal"][1]))
        self.assertEqual(key.sign(b"").hex(), (
            "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
            "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
        ))


@NEEDS_LIBRARY
class Signing(unittest.TestCase):
    def setUp(self):
        self.packet = signing.sign_mandate(agent_packet(), PRINCIPAL)

    def status(self, trusted=None):
        result = validate(check(self.packet), trusted_keys=trusted)
        return result["mandate_signature"]["status"], result["counts"][SIGNATURE]

    def test_signed_mandate_is_valid_and_signing_is_repeatable(self):
        self.assertEqual(self.status(), (signing.VALID, 0))
        again = signing.sign_mandate(agent_packet(), PRINCIPAL)
        self.assertEqual(again["mandate"]["signature"], self.packet["mandate"]["signature"])
        self.assertEqual(sorted(self.packet["mandate"]["signature"]), ["alg", "public_key", "value"])
        self.assertEqual(self.packet["mandate"]["signature"]["public_key"], example_keys.public("principal"))
        self.assertIn("does not show who holds that key",
                      validate(self.packet)["mandate_signature"]["message"])

    def test_the_signature_is_over_the_documented_bytes(self):
        from cryptography.hazmat.primitives.asymmetric import ed25519
        mandate = self.packet["mandate"]
        unsigned = {key: value for key, value in mandate.items() if key != "signature"}
        key = ed25519.Ed25519PublicKey.from_public_bytes(base64.b64decode(mandate["signature"]["public_key"]))
        key.verify(base64.b64decode(mandate["signature"]["value"]),
                   b"open-door/mandate/0.2\n" + canonical(unsigned))

    def test_a_signature_made_without_the_context_line_does_not_match(self):
        from cryptography.hazmat.primitives.asymmetric import ed25519
        key = ed25519.Ed25519PrivateKey.from_private_bytes(base64.b64decode(PRINCIPAL))
        mandate = self.packet["mandate"]
        unsigned = {name: value for name, value in mandate.items() if name != "signature"}
        mandate["signature"]["value"] = base64.b64encode(key.sign(canonical(unsigned))).decode("ascii")
        self.assertEqual(self.status(), (signing.NO_MATCH, 1))

    def test_mandate_changed_after_signing_does_not_match(self):
        self.packet["mandate"]["scope"]["ceiling"]["amount"] = 999999
        self.assertEqual(self.status(), (signing.NO_MATCH, 1))
        result = validate(self.packet)
        self.assertEqual(result["traceability"], 1.0)
        self.assertIn("Mandate signature: does not match", render(self.packet, result))

    def test_the_order_of_keys_in_the_file_does_not_matter(self):
        mandate = self.packet["mandate"]
        self.packet["mandate"] = {key: mandate[key] for key in reversed(list(mandate))}
        self.assertEqual(self.status(), (signing.VALID, 0))

    def test_unreadable_signature_does_not_match(self):
        self.packet["mandate"]["signature"]["value"] = "not base64 at all"
        self.assertEqual(self.status(), (signing.NO_MATCH, 1))
        self.packet = signing.sign_mandate(agent_packet(), PRINCIPAL)
        self.packet["mandate"]["signature"]["alg"] = "ROT13"
        self.assertEqual(self.status(), (signing.NO_MATCH, 1))

    def test_trusted_keys(self):
        listed = signing.read_trusted_keys(os.path.join(KEYS, "trusted-keys.txt"))
        self.assertEqual(listed, {self.packet["mandate"]["signature"]["public_key"]})
        self.assertEqual(self.status(listed), (signing.VALID, 0))
        other = {example_keys.public("unlisted")}
        self.assertEqual(self.status(other), (signing.UNLISTED, 1))
        result = validate(self.packet, trusted_keys=other)
        self.assertIn("signed by a key this forum has not been told about",
                      render(self.packet, result))

    def test_the_changed_example_was_signed_before_its_ceiling_was_raised(self):
        packet = load_packet(os.path.join(PACKETS, "M-04", "packet.json"))
        self.assertEqual(validate(packet)["mandate_signature"]["status"], signing.NO_MATCH)
        self.assertEqual(packet["mandate"]["scope"]["ceiling"]["amount"], 1500000)
        packet["mandate"]["scope"]["ceiling"]["amount"] = 1260000
        self.assertEqual(validate(packet)["mandate_signature"]["status"], signing.VALID)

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
            code, _, _ = run_cli("keygen", "--out", os.path.join(folder, "keys"), "--name", "operator")
            self.assertEqual(code, 0)
            self.assertTrue(os.path.isfile(os.path.join(folder, "keys", "operator.public")))


if __name__ == "__main__":
    unittest.main()
