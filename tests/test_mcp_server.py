"""Protocol and stdio subprocess tests for api.mcp_server."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

from api.mcp_server import McpServer

ROOT = Path(__file__).resolve().parents[1]


class McpServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = McpServer()

    def test_initialize_and_tools_list(self) -> None:
        init = self.server.handle_message({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05"},
        })
        assert init is not None
        self.assertEqual(init["result"]["serverInfo"]["name"], "session-rule-assistant")
        self.assertIsNone(self.server.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        listed = self.server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert listed is not None
        names = [t["name"] for t in listed["result"]["tools"]]
        self.assertEqual(names, ["adjudicate_session", "search_clauses", "list_eval_fixtures"])

    def test_adjudicate_session_and_refusal(self) -> None:
        resp = self.server.handle_message({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "adjudicate_session",
                "arguments": {
                    "question": "这节课扣多少课时？",
                    "case": {
                        "status": "已完成",
                        "planned_hours": 1.0,
                        "segments": [{"start": "10:00", "end": "11:00"}],
                    },
                },
            },
        })
        assert resp is not None
        self.assertFalse(resp["result"]["isError"])
        body = json.loads(resp["result"]["content"][0]["text"])
        self.assertIn("verdict", body)
        self.assertIn("trace", body)

        # Missing question must refuse deterministically
        refuse_resp = self.server.handle_message({
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "adjudicate_session", "arguments": {"question": ""}},
        })
        assert refuse_resp is not None
        refuse_body = json.loads(refuse_resp["result"]["content"][0]["text"])
        self.assertEqual(refuse_body["verdict"]["kind"], "insufficient_evidence")

    def test_search_clauses_and_unknown_tool(self) -> None:
        resp = self.server.handle_message({
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "search_clauses", "arguments": {"query": "手动", "limit": 3}},
        })
        assert resp is not None
        data = json.loads(resp["result"]["content"][0]["text"])
        self.assertGreater(data["total"], 0)
        self.assertTrue(all(m["clause_id"] for m in data["matches"]))

        err = self.server.handle_message({
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {"name": "nonexistent_tool", "arguments": {}},
        })
        assert err is not None
        self.assertEqual(err["error"]["code"], -32602)

    def test_stdio_subprocess_roundtrip(self) -> None:
        requests = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_eval_fixtures", "arguments": {}}}),
        ]) + "\n"
        proc = subprocess.run(
            [sys.executable, "-m", "api.mcp_server"],
            input=requests,
            capture_output=True,
            text=True,
            cwd=str(ROOT),
            timeout=10,
            check=True,
        )
        lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["id"], 1)
        self.assertEqual(lines[1]["id"], 2)
        fixtures = json.loads(lines[1]["result"]["content"][0]["text"])
        self.assertTrue(bool(fixtures))


if __name__ == "__main__":
    unittest.main()
