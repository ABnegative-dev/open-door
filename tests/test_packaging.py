"""Packaging: the checker needs nothing but Python, and the installed commands exist."""

import ast
import contextlib
import importlib
import io
import os
import re
import sys
import unittest
from unittest import mock

from opendoor import __version__, mcp_server
from opendoor.cli import main
from tests.test_opendoor import run_cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPTIONAL = {"cryptography", "jsonschema", "mcp"}


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


class Packaging(unittest.TestCase):
    def test_nothing_is_required_but_python(self):
        project = read("pyproject.toml")
        self.assertIn("\ndependencies = []\n", project)
        self.assertIn('requires-python = ">=3.9"', project)
        extras = project.split("[project.optional-dependencies]")[1].split("[project.scripts]")[0]
        named = set(re.findall(r'"([a-z]+)', extras))
        self.assertEqual(named, OPTIONAL)

    def test_no_module_imports_an_optional_library_when_it_is_loaded(self):
        # An optional library may be imported inside a function, where its absence can be
        # reported politely. At the top of a module it would stop the whole package loading.
        for package in ("opendoor", "canary"):
            for name in sorted(os.listdir(os.path.join(ROOT, package))):
                if not name.endswith(".py"):
                    continue
                imported = set()
                for node in ast.parse(read(package, name)).body:
                    if isinstance(node, ast.Import):
                        imported |= {alias.name.split(".")[0] for alias in node.names}
                    elif isinstance(node, ast.ImportFrom) and node.level == 0:
                        imported.add(node.module.split(".")[0])
                self.assertFalse(imported & OPTIONAL, f"{package}/{name}")
                if hasattr(sys, "stdlib_module_names"):  # Python 3.10 and later
                    self.assertLessEqual(imported, set(sys.stdlib_module_names), f"{package}/{name}")

    def test_installed_commands_point_at_real_functions(self):
        scripts = read("pyproject.toml").split("[project.scripts]")[1].split("[tool.setuptools]")[0]
        commands = dict(re.findall(r'^(\w+) = "([\w.:]+)"$', scripts, flags=re.MULTILINE))
        self.assertEqual(set(commands), {"opendoor", "canary"})
        for target in commands.values():
            module, function = target.split(":")
            self.assertTrue(callable(getattr(importlib.import_module(module), function)), target)

    def test_version_is_stated_once(self):
        self.assertIn('version = { attr = "opendoor.__version__" }', read("pyproject.toml"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as stop:
            main(["--version"])  # argparse prints the version and exits
        self.assertEqual((stop.exception.code, out.getvalue().strip()), (0, f"opendoor {__version__}"))

    def test_schema_is_found_from_a_checkout(self):
        self.assertTrue(os.path.isfile(mcp_server.SCHEMA_PATHS[-1]))
        self.assertEqual(mcp_server.packet_schema()["title"], "Open Door claim packet, draft 0.2")

    def test_mcp_server_command_says_so_when_the_library_is_missing(self):
        with mock.patch.object(mcp_server, "build_server", lambda: None):
            code, out, err = run_cli("mcp-server")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("needs the optional 'mcp' library", err)

    def test_workflow_runs_the_tests_and_the_vectors_on_four_versions(self):
        workflow = read(".github", "workflows", "tests.yml")
        for needed in ('python: ["3.9", "3.11", "3.13", "3.15"]', "python -m pip install -e .\n",
                       'python -m pip install -e ".[signing,schema,agent]"',
                       "python -m unittest", "python -m opendoor.conformance"):
            self.assertIn(needed, workflow)


if __name__ == "__main__":
    unittest.main()
