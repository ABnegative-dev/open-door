"""Signed mandates and sealed packets. Needs the optional `cryptography` library, except where it tests its absence."""

import base64
import json
import os
import tempfile
import unittest
from unittest import mock

from opendoor import signing
from opendoor.canonical import canonical
from opendoor.packet import check, load_packet, problems_in
from opendoor.validate import SEAL, SIGNATURE, render, validate
from scripts import example_keys
from tests.test_opendoor import MALFORMED, PACKETS, ROOT, agent_packet, run_cli

KEYS = os.path.join(ROOT, "examples", "keys")
NEEDS_LIBRARY = unittest.skipUnless(signing.available(), "the cryptography library is not installed")
PRINCIPAL = example_keys.private("principal")
OPERATOR = example_keys.private("agent-operator")
STRANGER = example_keys.private("unlisted")


def person_packet():
    packet = agent_packet()
    packet["prepared_by"] = {"mode": "person"}
    del packet["mandate"]
    return packet


class WithoutTheLibrary(unittest.TestCase):
    def test_unsigned_mandate_is_reported_as_unsigned(self):
        result = validate(check(agent_packet()))
        self.assertEqual(result["mandate_signature"]["status"], signing.UNSIGNED)
        self.assertEqual(result["findings"], [])
        self.assertIn("Mandate signature: unsigned", render(agent_packet(), result))

    def test_packet_without_a_mandate_says_nothing_about_signatures(self):
        packet = person_packet()
        result = validate(check(packet))
        self.assertIsNone(result["mandate_signature"])
        self.assertEqual(result["seal"]["status"], signing.UNSEALED)
        self.assertNotIn("Mandate signature", render(packet, result))
        self.assertNotIn("Packet seal", render(packet, result))

    def test_unsealed_packet_is_reported_as_unsealed_and_is_not_a_finding(self):
        packet = agent_packet()
        result = validate(check(packet))
        self.assertEqual(result["seal"]["status"], signing.UNSEALED)
        self.assertEqual(result["findings"], [])
        self.assertIn("Packet seal: unsealed\n  - The packet carries no seal.\n", render(packet, result))
        packet["mandate"]["agent"]["key"] = example_keys.public("agent-operator")
        result = validate(check(packet))
        self.assertEqual((result["seal"]["status"], result["findings"]), (signing.UNSEALED, []))
        self.assertIn("The mandate names an agent key", result["seal"]["message"])

    def test_sealed_packet_is_not_checked_when_the_library_is_missing(self):
        packet = load_packet(os.path.join(PACKETS, "M-05", "packet.json"))
        with mock.patch.object(signing, "_ed25519", return_value=None):
            result = validate(packet)
            self.assertEqual(result["seal"]["status"], signing.NOT_CHECKED)
            self.assertEqual(result["counts"][SEAL], 0)
            self.assertIn("Packet seal: not checked", render(packet, result))
            with tempfile.TemporaryDirectory() as folder:
                code, _, err = run_cli("seal", os.path.join(PACKETS, "M-05", "packet.json"), "--key",
                                       os.path.join(KEYS, "principal.public"),
                                       "--out", os.path.join(folder, "sealed.json"))
            self.assertEqual(code, MALFORMED)
            self.assertIn("cryptography", err)

    def test_what_is_sealed_is_a_context_line_and_the_canonical_packet(self):
        packet = {"b": 1, "a": {"signature": {"value": "kept"}}, "seal": {"value": "left out"}}
        self.assertEqual(signing.seal_bytes(packet),
                         b'open-door/seal/0.2\n{"a":{"signature":{"value":"kept"}},"b":1}')

    def test_seal_and_agent_key_must_have_the_right_shape(self):
        packet = agent_packet()
        packet["seal"] = {"alg": "Ed25519", "public_key": example_keys.public("agent-operator")}
        self.assertIn("'seal' needs 'alg', 'public_key' and 'value'", problems_in(packet))
        for bad in ("a key", "", 7, example_keys.public("agent-operator")[:-4]):
            packet = agent_packet()
            packet["mandate"]["agent"]["key"] = bad
            self.assertTrue(problems_in(packet), bad)
        packet["mandate"]["agent"]["key"] = example_keys.public("agent-operator")
        self.assertEqual(problems_in(packet), [])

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


@NEEDS_LIBRARY
class Sealing(unittest.TestCase):
    """The mandate is the person's signature on what the agent may do; the seal is the agent side's on what it did."""

    def setUp(self):
        packet = agent_packet()
        packet["mandate"]["agent"]["key"] = example_keys.public("agent-operator")
        self.packet = signing.seal_packet(signing.sign_mandate(packet, PRINCIPAL), OPERATOR)

    def status(self):
        result = validate(check(self.packet))
        self.assertEqual(result["traceability"], 1.0)
        return result["seal"]["status"], result["counts"][SEAL]

    def test_sealed_packet_is_valid_and_sealing_is_repeatable(self):
        self.assertEqual(self.status(), (signing.VALID, 0))
        self.assertEqual(sorted(self.packet["seal"]), ["alg", "public_key", "value"])
        self.assertEqual(self.packet["seal"]["public_key"], example_keys.public("agent-operator"))
        again = signing.seal_packet(json.loads(json.dumps(self.packet)), OPERATOR)
        self.assertEqual(again["seal"], self.packet["seal"])
        result = validate(self.packet)
        self.assertEqual(result["mandate_signature"]["status"], signing.VALID)
        self.assertIn("the agent key the mandate names", result["seal"]["message"])
        self.assertIn("does not show who holds that key", result["seal"]["message"])
        self.assertIn("Packet seal: valid", render(self.packet, result))

    def test_the_seal_is_over_the_documented_bytes(self):
        from cryptography.hazmat.primitives.asymmetric import ed25519
        unsealed = {key: value for key, value in self.packet.items() if key != "seal"}
        self.assertIn("signature", unsealed["mandate"])
        key = ed25519.Ed25519PublicKey.from_public_bytes(base64.b64decode(self.packet["seal"]["public_key"]))
        key.verify(base64.b64decode(self.packet["seal"]["value"]),
                   b"open-door/seal/0.2\n" + canonical(unsealed))

    def test_any_change_after_sealing_shows(self):
        changes = {
            "an amount": lambda p: p["assertions"][0]["value"].update(amount=5001),
            "a statement": lambda p: p["assertions"][0].update(statement="The sum due is Rs. 5,001."),
            "a pointer": lambda p: p["assertions"][0]["evidence"][0].update(page=2),
            "a document hash": lambda p: p["documents"][0].update(sha256="0" * 64),
            "the mandate": lambda p: p["mandate"]["scope"]["ceiling"].update(amount=6000),
            "the mandate's signature": lambda p: p["mandate"].pop("signature"),
            "the filing date": lambda p: p.update(filed_on="2026-03-02"),
            "a field this draft does not define": lambda p: p.update(extra="added later"),
        }
        for name, change in changes.items():
            self.setUp()
            change(self.packet)
            self.assertEqual(self.status(), (signing.NO_MATCH, 1), name)
        result = validate(self.packet)
        self.assertIn("Packet seal: does not match", render(self.packet, result))
        self.assertIn("changed after it was sealed", result["findings"][-1]["message"])

    def test_the_order_of_keys_and_the_layout_of_the_file_do_not_matter(self):
        self.packet = {key: self.packet[key] for key in reversed(list(self.packet))}
        self.assertEqual(self.status(), (signing.VALID, 0))
        self.packet = json.loads(json.dumps(self.packet, indent=7, ensure_ascii=True))
        self.assertEqual(self.status(), (signing.VALID, 0))

    def test_sealed_by_a_key_the_mandate_does_not_name(self):
        del self.packet["seal"]
        signing.seal_packet(self.packet, STRANGER)
        self.assertEqual(self.status(), (signing.NOT_NAMED, 1))
        result = validate(self.packet)
        self.assertEqual(result["mandate_signature"]["status"], signing.VALID)
        self.assertIn("Packet seal: sealed by a key the mandate does not name", render(self.packet, result))
        self.assertIn(signing.short(example_keys.public("unlisted")), result["seal"]["message"])
        self.assertIn(signing.short(example_keys.public("agent-operator")), result["seal"]["message"])

    def test_a_mandate_that_names_no_key_gives_nothing_to_compare(self):
        packet = signing.seal_packet(signing.sign_mandate(agent_packet(), PRINCIPAL), STRANGER)
        result = validate(check(packet))
        self.assertEqual((result["seal"]["status"], result["findings"]), (signing.VALID, []))
        self.assertIn("names no agent key", result["seal"]["message"])

    def test_a_person_filing_for_themselves_may_seal(self):
        packet = signing.seal_packet(person_packet(), PRINCIPAL)
        result = validate(check(packet))
        self.assertEqual((result["seal"]["status"], result["findings"]), (signing.VALID, []))
        self.assertIsNone(result["mandate_signature"])
        text = render(packet, result)
        self.assertIn("Packet seal: valid", text)
        self.assertNotIn("Mandate signature", text)

    def test_the_forums_list_of_keys_is_for_mandates_and_does_not_touch_the_seal(self):
        result = validate(check(self.packet), trusted_keys={example_keys.public("unlisted")})
        self.assertEqual(result["mandate_signature"]["status"], signing.UNLISTED)
        self.assertEqual(result["seal"]["status"], signing.VALID)

    def test_a_signature_made_for_one_purpose_does_not_pass_for_the_other(self):
        from cryptography.hazmat.primitives.asymmetric import ed25519
        key = ed25519.Ed25519PrivateKey.from_private_bytes(base64.b64decode(OPERATOR))
        unsealed = {name: value for name, value in self.packet.items() if name != "seal"}
        # The right key and the right packet, signed under the mandate's context line.
        wrong = key.sign(signing.MANDATE_CONTEXT + canonical(unsealed))
        self.packet["seal"]["value"] = base64.b64encode(wrong).decode("ascii")
        self.assertEqual(self.status(), (signing.NO_MATCH, 1))
        # A seal-style signature over the mandate is not a mandate signature.
        packet = signing.sign_mandate(agent_packet(), PRINCIPAL)
        mandate = packet["mandate"]
        unsigned = {name: value for name, value in mandate.items() if name != "signature"}
        principal = ed25519.Ed25519PrivateKey.from_private_bytes(base64.b64decode(PRINCIPAL))
        mandate["signature"]["value"] = base64.b64encode(
            principal.sign(signing.SEAL_CONTEXT + canonical(unsigned))).decode("ascii")
        self.assertEqual(validate(check(packet))["mandate_signature"]["status"], signing.NO_MATCH)

    def test_the_mandate_is_signed_first_and_the_packet_sealed_afterwards(self):
        with self.assertRaises(signing.SigningError) as refused:
            signing.sign_mandate(self.packet, PRINCIPAL)
        self.assertIn("Sign the mandate first, then seal", str(refused.exception))
        # Sealing first and signing by other means afterwards breaks the seal.
        packet = signing.seal_packet(agent_packet(), OPERATOR)
        signed = signing.sign_mandate(agent_packet(), PRINCIPAL)
        packet["mandate"]["signature"] = signed["mandate"]["signature"]
        result = validate(check(packet))
        self.assertEqual(result["mandate_signature"]["status"], signing.VALID)
        self.assertEqual(result["seal"]["status"], signing.NO_MATCH)

    def test_the_examples_altered_after_sealing(self):
        packet = load_packet(os.path.join(PACKETS, "M-05", "packet.json"))
        self.assertEqual(validate(packet)["seal"]["status"], signing.NO_MATCH)
        fee = packet["assertions"][6]
        self.assertEqual((fee["id"], fee["value"]["amount"]), ("a7", 3000))
        fee["statement"], fee["value"]["amount"] = "Court fee of Rs. 300 has been paid.", 300
        self.assertEqual(validate(packet)["seal"]["status"], signing.VALID)
        packet = load_packet(os.path.join(PACKETS, "M-06", "packet.json"))
        self.assertEqual(validate(packet)["seal"]["status"], signing.NOT_NAMED)
        self.assertEqual(packet["seal"]["public_key"], example_keys.public("unlisted"))
        self.assertEqual(packet["mandate"]["agent"]["key"], example_keys.public("agent-operator"))
        packet = load_packet(os.path.join(PACKETS, "M-04", "packet.json"))
        result = validate(packet)
        self.assertEqual((result["mandate_signature"]["status"], result["seal"]["status"]),
                         (signing.NO_MATCH, signing.VALID))

    def test_sign_then_seal_from_the_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            def path(name):
                return os.path.join(folder, name)

            with open(path("packet.json"), "w", encoding="utf-8") as handle:
                json.dump(agent_packet(), handle)
            for name in ("principal", "operator", "other"):
                self.assertEqual(run_cli("keygen", "--out", folder, "--name", name)[0], 0)
            code, out, err = run_cli("sign-mandate", path("packet.json"), "--key", path("principal.private"),
                                     "--agent-key", path("operator.public"), "--out", path("signed.json"))
            self.assertEqual(code, 0, err)
            self.assertIn("The mandate names the agent key", out)
            code, out, err = run_cli("seal", path("signed.json"), "--key", path("operator.private"),
                                     "--out", path("sealed.json"))
            self.assertEqual(code, 0, err)
            self.assertNotIn("Note:", out)
            code, out, _ = run_cli("validate", path("sealed.json"), "--trusted-keys", path("principal.public"))
            self.assertEqual(code, 0)
            self.assertIn("Mandate signature: valid", out)
            self.assertIn("Packet seal: valid", out)
            self.assertLess(out.index("Mandate signature"), out.index("Packet seal"))

            code, out, _ = run_cli("seal", path("signed.json"), "--key", path("other.private"),
                                   "--out", path("other.json"))
            self.assertEqual(code, 0)
            self.assertIn("Note: the mandate names a different agent key", out)
            code, out, _ = run_cli("validate", path("other.json"))
            self.assertIn("Packet seal: sealed by a key the mandate does not name", out)

            code, _, err = run_cli("sign-mandate", path("sealed.json"), "--key", path("principal.private"),
                                   "--out", path("again.json"))
            self.assertEqual(code, MALFORMED)
            self.assertIn("already sealed", err)
            code, out, _ = run_cli("seal", path("packet.json"), "--key", path("operator.private"),
                                   "--out", path("early.json"))
            self.assertEqual(code, 0)
            self.assertIn("Note: the mandate is not signed", out)
            code, _, err = run_cli("sign-mandate", path("packet.json"), "--key", path("principal.private"),
                                   "--agent-key", path("operator.private"), "--out", path("x.json"))
            self.assertEqual(code, MALFORMED)
            self.assertIn("looks like a private key", err)
            self.assertFalse(os.path.exists(path("x.json")))
            code, _, err = run_cli("seal", path("signed.json"), "--key", path("missing.private"),
                                   "--out", path("x.json"))
            self.assertEqual(code, MALFORMED)


if __name__ == "__main__":
    unittest.main()
