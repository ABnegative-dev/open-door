"""The README diagram on disk is what scripts/make_diagram.py draws."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import make_diagram  # noqa: E402


class Diagram(unittest.TestCase):
    def test_files_match_the_script(self):
        for theme in make_diagram.THEMES:
            path = os.path.join(ROOT, "docs", "figures", f"packet-flow-{theme}.svg")
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), make_diagram.draw(theme), path)

    def test_both_themes_say_the_same_thing(self):
        def words(theme):
            import re
            return re.findall(r">([^<]+)</text>", make_diagram.draw(theme))
        self.assertEqual(words("light"), words("dark"))
        self.assertIn("None of this asks whether the claim is true.", words("light"))


if __name__ == "__main__":
    unittest.main()
