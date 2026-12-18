"""docs/index.html is generated from the real packets; this keeps the committed page honest."""

import importlib.util
import os
import re
import unittest

from opendoor import signing

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_builder():
    spec = importlib.util.spec_from_file_location(
        "build_demo", os.path.join(ROOT, "scripts", "build_demo.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(signing.available(), "the page shows signature and seal results; needs cryptography")
class DemoPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = load_builder().build()

    def test_committed_page_is_what_the_script_generates(self):
        with open(os.path.join(ROOT, "docs", "index.html"), encoding="utf-8") as handle:
            self.assertEqual(handle.read(), self.page)

    def test_page_is_self_contained(self):
        self.assertIsNone(re.search(r"https?://|<script|<link|@import|url\(|<img|<iframe", self.page))

    def test_page_is_labelled_synthetic_and_shows_every_example(self):
        self.assertEqual(self.page.count("<details"), 18)
        self.assertEqual(self.page.count('<span class="tag">SYNTHETIC</span>'), 19)
        self.assertIn("Mandate signature: does not match", self.page)
        self.assertIn("<strong>Packet seal: does not match</strong>", self.page)
        self.assertIn("<strong>Packet seal: sealed by a key the mandate does not name</strong>", self.page)
        self.assertEqual(self.page.count("<p>Packet seal: valid."), 7)
        self.assertIn("The mandate allows no more than 357,000 INR.", self.page)
        self.assertIn("prefers-color-scheme: dark", self.page)
        self.assertIn('name="viewport"', self.page)


if __name__ == "__main__":
    unittest.main()
