"""HTTP /healthz and structured JSON logging tests for api.server."""

from __future__ import annotations

import json
import os
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from api.server import Handler


class ServerHealthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_healthz_returns_ok_and_routing_status(self) -> None:
        prev = os.environ.get("LOG_FORMAT")
        os.environ["LOG_FORMAT"] = "json"
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/healthz", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode("utf-8"))
        finally:
            if prev is None:
                os.environ.pop("LOG_FORMAT", None)
            else:
                os.environ["LOG_FORMAT"] = prev

        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["service"], "session-rule-assistant")
        self.assertIn("llm_routing", body)


if __name__ == "__main__":
    unittest.main()
