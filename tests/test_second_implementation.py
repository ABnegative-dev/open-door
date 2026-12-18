"""The JavaScript checker in js/ must agree with this one on every example packet.

The conformance vectors are the contract between implementations. This test is
the belt to that pair of braces: it runs both checkers over the eighteen example
packets, with and without the papers, with and without a list of trusted keys
and a day to ask about, and compares everything they report, sentences
included. It is skipped when Node 22 or the cryptography library is not installed.
"""

import json
import os
import shutil
import subprocess
import unittest

from opendoor import signing
from opendoor.packet import load_packet
from opendoor.validate import validate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKETS = os.path.join(ROOT, "examples", "packets")
TRUSTED = os.path.join(ROOT, "examples", "keys", "trusted-keys.txt")
CLI = os.path.join(ROOT, "js", "cli.mjs")
SAME = ("packet_version", "well_formed", "papers_supplied", "as_of", "assertions", "traceable", "traceability",
        "untraceable", "findings", "counts", "mandate_signature", "seal", "declared_checks",
        "not_checked")


def _node_can_sign():
    """True when Node 22 or later is installed. It checks Ed25519 through WebCrypto."""
    node = shutil.which("node")
    if not node:
        return False
    probe = ("if (Number(process.versions.node.split('.')[0]) < 22) process.exit(1); "
             "crypto.subtle.importKey('raw', new Uint8Array(32).fill(1), {name: 'Ed25519'}, false, "
             "['verify']).then(() => process.exit(0), () => process.exit(1))")
    return subprocess.run([node, "-e", probe], capture_output=True).returncode == 0


def both_can_check_signatures():
    """Both checkers report on signatures, so comparing them needs both to be able to."""
    return signing.available() and _node_can_sign()


NEEDS = "needs Node 22 or later, and the cryptography library"


@unittest.skipUnless(both_can_check_signatures(), NEEDS)
class BothCheckersAgree(unittest.TestCase):
    def test_on_every_example_packet(self):
        runs = 0
        for name in sorted(os.listdir(PACKETS)):
            folder = os.path.join(PACKETS, name)
            if not os.path.isdir(folder):
                continue
            packet_path = os.path.join(folder, "packet.json")
            for docs in (None, os.path.join(folder, "docs")):
                for keys in (None, TRUSTED):
                    for as_of in (None, "2030-01-01"):
                        command = ["node", CLI, packet_path]
                        command += ["--docs", docs] if docs else []
                        command += ["--trusted-keys", keys] if keys else []
                        command += ["--as-of", as_of] if as_of else []
                        ran = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
                        theirs = json.loads(ran.stdout)
                        ours = validate(
                            load_packet(packet_path), docs, as_of,
                            signing.read_trusted_keys(keys) if keys else None)
                        ours = json.loads(json.dumps(ours))  # as it would be written out
                        where = f"{name}, docs={bool(docs)}, keys={bool(keys)}, as_of={as_of}"
                        self.assertIs(theirs["well_formed"], True, where)
                        for field in SAME:
                            self.assertEqual(theirs[field], ours[field], f"{where}: {field}")
                        self.assertEqual(ran.returncode, 0, where)  # findings are never an error
                        runs += 1
        self.assertEqual(runs, 18 * 8)


if __name__ == "__main__":
    unittest.main()
