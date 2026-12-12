import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

import httpx
from google import genai
from google.genai import types

from agent.run_with_tools import run_with_tools
from agent.tools import Workspace

CALCULATOR = Path(__file__).parent / "calculator"


class AgentTests(unittest.TestCase):
    def test_tool_turn(self):
        # Exercise the SDK serialization and chat history without a network request.
        requests: list[httpx.Request] = []

        def respond(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            parts = (
                [
                    {
                        "functionCall": {"id": "1", "name": "get_files_info"},
                        "thoughtSignature": "YWJj",
                    },
                    {
                        "functionCall": {
                            "id": "2",
                            "name": "run_python_file",
                            "args": {"file_path": "main.py", "args": ["3 + 5"]},
                        }
                    },
                ]
                if len(requests) == 1
                else [{"text": "8"}]
            )
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"role": "model", "parts": parts}}]},
            )

        options = types.HttpOptions(
            client_args={"transport": httpx.MockTransport(respond)}
        )
        with genai.Client(api_key="fixture", http_options=options) as client:
            self.assertEqual(run_with_tools(client, "Calculate", CALCULATOR), "8")
        self.assertEqual(len(requests), 2)
        body = json.loads(requests[1].content)
        turns = body["contents"]
        self.assertEqual([t["role"] for t in turns], ["user", "model", "user"])
        self.assertEqual(turns[1]["parts"][0]["thoughtSignature"], "YWJj")
        results = [part["functionResponse"] for part in turns[-1]["parts"]]
        self.assertEqual([r["id"] for r in results], ["1", "2"])
        self.assertIn("main.py", results[0]["response"]["result"])
        self.assertIn('"result": 8', results[1]["response"]["result"])
        declarations = body["tools"][0]["functionDeclarations"]
        self.assertEqual(
            {d["name"]: d["parameters"].get("required", []) for d in declarations},
            {
                "get_files_info": [],
                "get_file_content": ["file_path"],
                "run_python_file": ["file_path"],
                "write_file": ["file_path", "content"],
            },
        )

    def test_bad_calls_are_tool_errors(self):
        tools = Workspace(CALCULATOR)
        for name, args in [
            ("unknown", {}),
            ("run_python_file", {"file_path": "main.py", "args": "3 + 5"}),
            ("write_file", {"file_path": "abc"}),
            ("get_files_info", {"working_directory": ".."}),
        ]:
            part = tools.call(types.FunctionCall(name=name, args=args))
            assert part.function_response is not None
            self.assertIn("error", part.function_response.response or {})

    def test_empty_and_unfinished_turns_fail(self):
        client = Mock()
        send = client.chats.create.return_value.send_message
        send.return_value = types.GenerateContentResponse()
        with self.assertRaisesRegex(RuntimeError, "answer"):
            run_with_tools(client, "Empty", CALCULATOR)
        send.return_value = Mock(
            function_calls=[types.FunctionCall(name="get_files_info")]
        )
        with self.assertRaisesRegex(RuntimeError, "limit"):
            run_with_tools(client, "Loop", CALCULATOR, max_iterations=2)
        self.assertEqual(send.call_count, 3)

    def test_calculator_and_execution_errors(self):
        tools = Workspace(CALCULATOR)
        self.assertIn("Usage:", tools.run_python_file("main.py"))
        tests = tools.run_python_file("tests.py")
        self.assertIn("Exit code: 0", tests)
        self.assertIn("OK", tests)
        for path in ("../main.py", "nonexistent.py", "lorem.txt"):
            with self.subTest(path=path), self.assertRaises((OSError, ValueError)):
                tools.run_python_file(path)

    def test_script_runs_in_project_and_reports_failure(self):
        with TemporaryDirectory() as folder:
            tools = Workspace(Path(folder))
            tools.write_file("note", "workspace data")
            script = "from pathlib import Path\nprint(Path('note').read_text())\nraise SystemExit('failed')"
            tools.write_file("task.py", script)
            result = tools.run_python_file("task.py")
            self.assertIn("Exit code: 1", result)
            self.assertIn("STDOUT:\nworkspace data", result)
            self.assertIn("STDERR:\nfailed", result)

    def test_read_limit_and_paths(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "project"
            root.mkdir()
            tools = Workspace(root)
            for n in (9999, 10000, 10001):
                tools.write_file("text", "x" * n)
                text = tools.get_file_content("text")
                self.assertEqual(text[:10000], "x" * min(n, 10000))
                self.assertEqual("truncated" in text, n > 10000)
            sibling = root.with_name("project-other")
            sibling.mkdir()
            (root / "link").symlink_to(sibling)
            for path in ("../project-other/out", "link/out", str(sibling / "out")):
                with self.assertRaises(ValueError):
                    tools.write_file(path, "no")
            self.assertFalse((sibling / "out").exists())


if __name__ == "__main__":
    unittest.main()
