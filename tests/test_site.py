"""The page that files a claim in the reader's browser, run here without a browser.

The claim, and each way of interfering with it, is in site/claim.mjs. This test
builds the site, runs that file under Node, and checks that every switch on the
page produces the findings it says it will. It then hands the packets the page
signed and sealed in JavaScript to the Python checker, which must say the same.
Skipped when Node 22 or the cryptography library is not installed.
"""

import filecmp
import json
import os
import subprocess
import sys
import tempfile
import unittest

from opendoor.packet import check, read_json
from opendoor.validate import validate

try:
    from .test_second_implementation import NEEDS, both_can_check_signatures
except ImportError:  # run with `unittest discover -s tests`, where the tests are not a package
    from test_second_implementation import NEEDS, both_can_check_signatures

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import build_site  # noqa: E402

# For each set of switches: the kinds of finding, and the status of the signature and the seal.
EXPECTED = {
    "": ([], "valid", "valid"),
    "over": (["outside_mandate"], "valid", "valid"),
    "quote": (["quote_not_found", "declared_check_contradicted"], "valid", "valid"),
    "expired": (["outside_mandate"], "valid", "valid"),
    "mandate": (["mandate_signature"], "does_not_match", "valid"),
    "stranger": (["packet_seal"], "valid", "key_not_named"),
    "postseal": (["packet_seal"], "valid", "does_not_match"),
    # An agent that raises its own limit: the amount is now inside the mandate, and the
    # mandate is no longer the one that was signed.
    "over+mandate": (["mandate_signature"], "does_not_match", "valid"),
}
SCRIPT = """
import { SWITCHES, fileClaim } from './claim.mjs';
import { PAPERS } from './example.mjs';
const out = { switches: SWITCHES.map((s) => s.id), pages: {}, runs: {} };
for (const [id, paper] of Object.entries(PAPERS)) out.pages[id] = paper.pages;
for (const name of %s) {
  const { text, result } = await fileClaim(new Set(name ? name.split('+') : []), true);
  out.runs[name] = { text, result };
}
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(both_can_check_signatures(), NEEDS)
class Site(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.files = build_site.build(cls.folder.name)
        script = os.path.join(cls.folder.name, "run.mjs")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(SCRIPT % json.dumps(sorted(EXPECTED)))
        ran = subprocess.run(["node", script], capture_output=True, text=True, encoding="utf-8")
        if ran.returncode:
            raise AssertionError(ran.stderr)
        cls.out = json.loads(ran.stdout)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_the_site_is_the_page_the_library_and_the_examples(self):
        self.assertEqual(self.files, [".nojekyll", "app.js", "claim.mjs", "example.mjs", "examples.html",
                                      "index.html", "lib"])
        for name in build_site.LIBRARY:
            self.assertTrue(filecmp.cmp(os.path.join(ROOT, "js", name),
                                        os.path.join(self.folder.name, "lib", name), shallow=False), name)

    def test_the_examples_page_leads_back_only_when_it_is_served(self):
        with open(os.path.join(self.folder.name, "examples.html"), encoding="utf-8") as handle:
            served = handle.read()
        with open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8") as handle:
            committed = handle.read()
        self.assertIn('<a href="./">A claim at the counter</a>', served)
        self.assertNotIn("<a ", committed)
        self.assertEqual(served.count("<details"), committed.count("<details"))

    def test_every_switch_on_the_page_is_tried_here(self):
        self.assertEqual(sorted(self.out["switches"]), sorted(name for name in EXPECTED if name and "+" not in name))

    def test_each_switch_gives_the_findings_it_promises(self):
        for name, (kinds, signature, seal) in EXPECTED.items():
            result = self.out["runs"][name]["result"]
            self.assertEqual([f["kind"] for f in result["findings"]], kinds, name)
            self.assertEqual(result["mandate_signature"]["status"], signature, name)
            self.assertEqual(result["seal"]["status"], seal, name)

    def test_the_reference_checker_agrees_about_what_the_page_signed(self):
        for name, (kinds, signature, seal) in EXPECTED.items():
            packet = check(read_json(self.out["runs"][name]["text"]))
            result = validate(packet, pages=self.out["pages"])
            self.assertEqual([f["kind"] for f in result["findings"]], kinds, name)
            self.assertEqual(result["mandate_signature"]["status"], signature, name)
            self.assertEqual(result["seal"]["status"], seal, name)

    def test_nothing_on_the_page_is_fetched_from_elsewhere_but_the_fonts(self):
        with open(os.path.join(ROOT, "site", "index.html"), encoding="utf-8") as handle:
            page = handle.read()
        self.assertNotIn('<script src="http', page)
        self.assertEqual(page.count("<script"), 1)


if __name__ == "__main__":
    unittest.main()
