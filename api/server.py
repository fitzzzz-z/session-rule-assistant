"""Minimal stdlib HTTP server. The web stack is replaceable."""

from __future__ import annotations

import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from api.handler import adjudicate
from evaluation.fixtures import list_fixtures, load_fixture
from evaluation.intent_score import load_intent_summary, rescore_intent_and_save
from evaluation.summary import load_eval_summary, rescore_and_save
from orchestrator.routing import load_dotenv, routing_status

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
HOST = "127.0.0.1"
PORT = 8765


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB), **kwargs)

    def log_message(self, fmt: str, *args) -> None:
        sys_stderr_write = super().log_message
        sys_stderr_write(fmt, *args)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/adjudicate":
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                self._json(400, {"error": "invalid json"})
                return
            if isinstance(payload, dict):
                payload.setdefault("meta", {})
                if isinstance(payload["meta"], dict):
                    payload["meta"].setdefault("client", "web")
            self._json(200, adjudicate(payload if isinstance(payload, dict) else {}))
            return
        if parsed.path == "/api/eval/score":
            # Drain any body so keep-alive clients stay in sync; baseline scoring stays keyword-off.
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(length)
            self._json(200, rescore_and_save())
            return
        if parsed.path == "/api/eval/score-intent":
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            mode = "keyword"
            if raw:
                try:
                    body = json.loads(raw.decode("utf-8"))
                except json.JSONDecodeError:
                    self._json(400, {"error": "invalid json"})
                    return
                if isinstance(body, dict) and body.get("mode"):
                    mode = str(body.get("mode"))
            try:
                self._json(200, rescore_intent_and_save(mode=mode))
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
            return
        self.send_error(404)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/eval/summary":
            self._json(200, load_eval_summary())
            return
        if parsed.path == "/api/eval/intent":
            self._json(200, load_intent_summary())
            return
        if parsed.path == "/api/status":
            self._json(200, {"llm_routing": routing_status()})
            return
        if parsed.path == "/api/contract":
            contract = json.loads((ROOT / "api" / "contract.json").read_text(encoding="utf-8"))
            self._json(200, contract)
            return
        if parsed.path == "/api/fixtures":
            self._json(200, list_fixtures())
            return
        if parsed.path == "/api/fixture":
            query = parse_qs(parsed.query, keep_blank_values=False)
            case_id = (query.get("id") or [None])[0]
            file = (query.get("file") or [None])[0]
            try:
                body = load_fixture(case_id=case_id, file=file)
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
                return
            except FileNotFoundError as exc:
                self._json(404, {"error": str(exc)})
                return
            self._json(200, body)
            return
        super().do_GET()

    def _json(self, status: int, body: object) -> None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main() -> None:
    load_dotenv()
    status = routing_status()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"裁决台: http://{HOST}:{PORT}/")
    print(f"评测页: http://{HOST}:{PORT}/eval.html")
    if status["requested"] and status["has_api_key"]:
        print(f"LLM 路由：已启用（模型 {status['model']}）")
    else:
        print("LLM 路由：未启用，使用关键词硬定性")
    server.serve_forever()


if __name__ == "__main__":
    main()
