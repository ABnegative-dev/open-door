"""What the README says can be checked, so it is.

The numbers it gives are counted, and every link to a file in the repository
must lead to one. The output it shows is compared with what the checker prints
in tests/test_opendoor.py.
"""

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ("README.md", "docs/commands.md", "docs/statistics.md", "js/README.md", "conformance/README.md",
         "examples/packets/README.md", "examples/keys/README.md", "MANUAL.md", "SPEC.md", "CHANGELOG.md")
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)|(?:src|srcset|href)=\"([^\"#]+)\"")


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


class Readme(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = read("README.md")

    def test_the_number_of_vectors_is_the_number_of_vectors(self):
        vectors = [name for name in os.listdir(os.path.join(ROOT, "conformance", "vectors"))
                   if name.endswith(".json")]
        stated = re.findall(r"(\d+) (?:conformance )?vectors", self.readme)
        self.assertEqual(len(stated), 3)
        self.assertEqual(set(stated), {str(len(vectors))})

    def test_the_number_of_examples_is_the_number_of_examples(self):
        packets = os.path.join(ROOT, "examples", "packets")
        examples = [name for name in os.listdir(packets) if os.path.isdir(os.path.join(packets, name))]
        self.assertEqual(len(examples), 18)
        self.assertIn("Eighteen packets", self.readme)

    def test_the_canary_figures_are_the_ones_the_examples_give(self):
        self.assertIn("reviewers miss fewer than 47.07% of defects of this kind.", self.readme)
        self.assertIn("With 95% confidence, reviewers miss fewer than 47.07% of defects of this kind.",
                      read("examples", "report.md"))
        self.assertIn("59 canaries reviewed, if none are missed", read("examples", "howmany.txt"))
        self.assertIn("It takes 59 canaries", self.readme)

    def test_every_link_to_a_file_leads_to_one(self):
        for page in PAGES:
            if not os.path.exists(os.path.join(ROOT, page)):
                continue
            folder = os.path.dirname(os.path.join(ROOT, page))
            for match in LINK.finditer(read(page)):
                target = match.group(1) or match.group(2)
                if re.match(r"[a-z]+:", target):
                    continue
                self.assertTrue(os.path.exists(os.path.normpath(os.path.join(folder, target))),
                                f"{page} links to {target}, which is not there")


if __name__ == "__main__":
    unittest.main()
