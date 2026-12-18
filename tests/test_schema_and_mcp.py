"""The JSON Schema and the experimental MCP server. Both tests skip when their library is missing."""

import asyncio
import copy
import importlib.util
import json
import os
import unittest
from unittest import mock

from opendoor import mcp_server, signing
from opendoor.packet import problems_in
from opendoor.validate import CONTRADICTED, MANDATE, QUOTE, SEAL
from tests.test_never_crashes import WRONG, full_packet, places
from tests.test_opendoor import EXAMPLES, PACKETS, agent_packet, clean_packet

HAVE_JSONSCHEMA = importlib.util.find_spec("jsonschema") is not None
HAVE_MCP = importlib.util.find_spec("mcp") is not None


def example(name):
    with open(os.path.join(PACKETS, name, "packet.json"), encoding="utf-8") as handle:
        return json.load(handle)


class Schema(unittest.TestCase):
    def test_schema_file_is_json_and_names_its_draft(self):
        schema = mcp_server.packet_schema()
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        for field in ("mandate", "checks_declared", "assertions", "documents"):
            self.assertIn(field, schema["properties"])
        self.assertIn("signature", schema["$defs"]["mandate"]["properties"])
        self.assertIn("key", schema["$defs"]["mandate"]["properties"]["agent"]["properties"])
        self.assertEqual(schema["properties"]["seal"]["$ref"], "#/$defs/signature")

    @unittest.skipUnless(HAVE_JSONSCHEMA, "the jsonschema library is not installed")
    def test_every_example_packet_fits_the_schema(self):
        import jsonschema
        schema = mcp_server.packet_schema()
        jsonschema.Draft202012Validator.check_schema(schema)
        checker = jsonschema.Draft202012Validator(schema)
        for name in EXAMPLES:
            self.assertEqual([e.message for e in checker.iter_errors(example(name))], [], name)

    @unittest.skipUnless(HAVE_JSONSCHEMA, "the jsonschema library is not installed")
    def test_schema_refuses_what_the_validator_calls_malformed(self):
        import jsonschema
        checker = jsonschema.Draft202012Validator(mcp_server.packet_schema())
        breakages = [
            lambda p: p.pop("forum"),
            lambda p: p["prepared_by"].update(mode="robot"),
            lambda p: p["assertions"][0]["evidence"][0].pop("page"),
            lambda p: p["documents"][0].update(file="../letter.txt"),
            lambda p: p.update(mandate={"principal": "x"}),
            lambda p: p.update(checks_declared=[{"check": "x", "result": "maybe"}]),
            lambda p: p["assertions"][0]["value"].update(amount=5000.5),
            lambda p: p["assertions"][0]["value"].update(amount="5,000.50"),
            lambda p: p.update(seal={"alg": "Ed25519", "value": "x"}),
            lambda p: p["assertions"][0].update(statement=" \u00a0\t"),
            lambda p: p["prepared_by"].update(tool=5),
            lambda p: p.update(note=["a note"]),
        ]
        self.assertEqual(list(checker.iter_errors(clean_packet())), [])
        with_fraction = clean_packet()
        with_fraction["assertions"][0]["value"]["amount"] = "5000.50"
        self.assertEqual(list(checker.iter_errors(with_fraction)), [])
        # A signature that cannot be read is well formed. The checker reports that it does not match.
        unreadable = clean_packet()
        unreadable["seal"] = {"alg": "something else", "public_key": "x", "value": "y"}
        self.assertEqual(list(checker.iter_errors(unreadable)), [])
        self.assertEqual(problems_in(unreadable), [])
        for number, breakage in enumerate(breakages):
            packet = clean_packet()
            breakage(packet)
            self.assertTrue(list(checker.iter_errors(packet)), number)
            self.assertTrue(problems_in(packet), number)


    @unittest.skipUnless(HAVE_JSONSCHEMA, "the jsonschema library is not installed")
    def test_schema_and_checker_agree_on_values_of_the_wrong_kind(self):
        """Every third case of: each member the draft defines, set to each of ten wrong values."""
        import jsonschema
        checker = jsonschema.Draft202012Validator(mcp_server.packet_schema())
        packet = full_packet()
        self.assertEqual((problems_in(packet), list(checker.iter_errors(packet))), ([], []))
        case = 0
        for holder, key, path, _ in list(places(packet)):
            original = holder[key]
            for wrong in WRONG:
                case += 1
                if case % 3:
                    continue
                holder[key] = copy.deepcopy(wrong)
                self.assertEqual(not problems_in(packet), not list(checker.iter_errors(packet)),
                                 f"{path} set to {wrong!r}")
            holder[key] = original
        self.assertGreater(case, 1000)

    @unittest.skipUnless(HAVE_JSONSCHEMA, "the jsonschema library is not installed")
    def test_schema_and_checker_agree_on_rules_about_more_than_one_member(self):
        import jsonschema
        schema = mcp_server.packet_schema()
        checker = jsonschema.Draft202012Validator(schema)
        both_refuse = [
            lambda p: p["documents"][0].update(file=".."),
            lambda p: p["documents"][0].update(file=" "),
            lambda p: p["mandate"]["may_settle"].update(may_release_other_claims=True),
            lambda p: p["mandate"].update(answerable={"who": "named_person"}),
            lambda p: p["mandate"]["answerable"].update(name=5),
            lambda p: p["mandate"]["scope"].update(forums=[]),
            lambda p: p["mandate"]["agent"].update(key="11qYAYKxCrfVS_7TyWQHOg7hcvPapiMlrwIaaPcHURo="),
            lambda p: p["assertions"][0]["evidence"][0].update(pages=[1, 2]),
            lambda p: p["assertions"][0]["evidence"][0].update(paragraph=""),
            lambda p: p["checklist_claims"][0].update(item=""),
            lambda p: p.update(packet_version="0.3"),
        ]
        for number, change in enumerate(both_refuse):
            packet = agent_packet()
            change(packet)
            self.assertTrue(problems_in(packet), number)
            self.assertTrue(list(checker.iter_errors(packet)), number)
        # Rules a schema cannot state. The checker has them, and the schema says it has not.
        only_the_checker = {
            "ids are unique": lambda p: p["assertions"][1].update(id="a1"),
            "a date is a real day": lambda p: p.update(filed_on="2026-02-30"),
            "expiry is not before its issue": lambda p: p["mandate"].update(issued="2026-07-01"),
            "the first is not greater than the last":
                lambda p: p["assertions"][1]["evidence"][0].update(pages=[2, 1]),
        }
        for rule, change in only_the_checker.items():
            packet = agent_packet()
            change(packet)
            self.assertTrue(problems_in(packet), rule)
            self.assertEqual(list(checker.iter_errors(packet)), [], rule)
            self.assertIn(rule, schema["description"])


class Tools(unittest.TestCase):
    """The tool functions are plain Python and work without the MCP library."""

    def test_validate_packet_gives_the_command_line_findings(self):
        result = mcp_server.validate_packet(example("M-03"), os.path.join(PACKETS, "M-03", "docs"))
        self.assertTrue(result["well_formed"])
        for kind in (QUOTE, MANDATE, CONTRADICTED):
            self.assertEqual(result["counts"][kind], 1)
        self.assertEqual((result["traceable"], result["assertions"]), (8, 9))
        self.assertIn("does not say whether any assertion is true", result["reminder"])

    def test_validate_packet_reports_the_seal(self):
        result = mcp_server.validate_packet(example("CS-0001"))
        self.assertEqual(result["seal"]["status"], signing.UNSEALED)
        result = mcp_server.validate_packet(example("M-05"), os.path.join(PACKETS, "M-05", "docs"))
        if signing.available():
            self.assertEqual(result["seal"]["status"], signing.NO_MATCH)
            self.assertEqual(result["counts"][SEAL], 1)
            self.assertEqual(result["mandate_signature"]["status"], signing.VALID)
        else:
            self.assertEqual(result["seal"]["status"], signing.NOT_CHECKED)

    def test_malformed_packet_is_reported_not_raised(self):
        result = mcp_server.validate_packet({"packet_version": "0.2"})
        self.assertFalse(result["well_formed"])
        self.assertTrue(result["malformed"])
        self.assertIn("not a well-formed packet", mcp_server.summarise_packet({}))

    def test_summary_tool(self):
        self.assertIn("It carries a mandate", mcp_server.summarise_packet(example("M-01")))

    def test_clear_message_when_the_library_is_missing(self):
        with mock.patch.object(mcp_server, "build_server", return_value=None), \
                mock.patch("sys.stderr") as stderr:
            self.assertEqual(mcp_server.main(), 1)
        self.assertIn("pip install mcp", "".join(c.args[0] for c in stderr.write.call_args_list))


@unittest.skipUnless(HAVE_MCP, "the mcp library is not installed")
class Server(unittest.TestCase):
    def test_client_can_list_and_call_the_tools(self):
        async def session():
            from mcp import Client
            async with Client(mcp_server.build_server()) as client:
                listed = await client.list_tools()
                called = await client.call_tool("validate_packet", {
                    "packet": example("M-03"), "docs_dir": os.path.join(PACKETS, "M-03", "docs"),
                })
                return [tool.name for tool in listed.tools], called

        try:
            names, called = asyncio.run(session())
        except ImportError:
            self.skipTest("this version of the mcp library has no in-process Client")
        self.assertEqual(sorted(names), ["packet_schema", "summarise_packet", "validate_packet"])
        self.assertFalse(getattr(called, "is_error", getattr(called, "isError", False)))
        result = getattr(called, "structured_content", None) or getattr(called, "structuredContent", None)
        if result is None:
            result = json.loads(called.content[0].text)
        result = result.get("result", result)
        self.assertEqual(result["counts"][MANDATE], 1)
        self.assertEqual(result["counts"][CONTRADICTED], 1)
        self.assertEqual(result["traceable"], 8)


if __name__ == "__main__":
    unittest.main()
