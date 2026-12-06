"""Zero-dependency read-only MCP Server (JSON-RPC 2.0 over stdio).

Exposes deterministic rule adjudication, SQLite FTS5 clause search, and synthetic
fixture discovery to any MCP-compatible host (Claude Desktop, Cursor, Antigravity,
Hermes, Codex) without external packages or rule duplication.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from typing import Any

from api.handler import adjudicate
from evaluation.fixtures import list_fixtures
from tools.pack import load_pack

SERVER_INFO = {
    "name": "session-rule-assistant",
    "version": "0.3.0",
}
PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "adjudicate_session",
        "description": (
            "对一对一课次规则问题执行受控裁决（强制 refuse → retrieve → calculate 顺序），"
            "返回裁决结论、条款引用与完整依据链 Trace；缺字段或冲突时拒答不编造。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "用户提问（必填），例如“这节课扣多少课时？”。",
                },
                "case": {
                    "type": "object",
                    "description": "可选课次输入（status、planned_hours、segments、manual_deduction、is_recurring、notes 等）。",
                },
                "candidates": {
                    "type": "array",
                    "items": {"type": "object"},
                    "description": "可选候选记录列表（用于检测多课次身份歧义）。",
                },
            },
            "required": ["question"],
        },
    },
    {
        "name": "search_clauses",
        "description": (
            "基于零依赖只读 SQLite FTS5 + 关键词回退检索本地条款包，"
            "按条款编号或中文关键词返回真实条款原文与版本号，绝不编造条款。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "条款编号（如 R-MANUAL-01）或关键词（如 请假、手动扣课、循环课）。",
                },
                "limit": {
                    "type": "integer",
                    "description": "最大返回条数，默认 5，上限 20。",
                    "minimum": 1,
                    "maximum": 20,
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "list_eval_fixtures",
        "description": "列出本地合成评测案例与候选问法集，便于快速复现边界场景与拒答测试。",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]


class ClauseIndex:
    """In-memory read-only SQLite FTS5 index over the local clause pack."""

    def __init__(self) -> None:
        self._clauses: list[dict[str, Any]] = list(load_pack().get("clauses", []))
        self._conn = sqlite3.connect(":memory:")
        self._fts_enabled = False
        try:
            self._conn.execute(
                "CREATE VIRTUAL TABLE clauses_fts USING fts5("
                "clause_id, title, body, tokenize='unicode61'"
                ")"
            )
            for c in self._clauses:
                self._conn.execute(
                    "INSERT INTO clauses_fts(clause_id, title, body) VALUES (?, ?, ?)",
                    (
                        str(c.get("id", "")),
                        str(c.get("title", "")),
                        json.dumps(c, ensure_ascii=False),
                    ),
                )
            self._fts_enabled = True
        except sqlite3.OperationalError:
            self._fts_enabled = False

    def search(self, query: str, limit: int = 5) -> dict[str, Any]:
        q = (query or "").strip()
        cap = max(1, min(int(limit), 20))
        if not q:
            return {"query": q, "engine": "empty", "total": 0, "matches": []}

        by_id = {str(c.get("id", "")): c for c in self._clauses}
        hits: list[dict[str, Any]] = []
        seen: set[str] = set()
        engine = "exact_id"

        # 1. Exact or prefix clause_id match
        q_upper = q.upper()
        for cid, clause in by_id.items():
            if cid.upper() == q_upper or q_upper in cid.upper():
                hits.append(clause)
                seen.add(cid)

        # 2. SQLite FTS5 match (space-separated tokens)
        if len(hits) < cap and self._fts_enabled:
            tokens = [t.replace('"', "") for t in q.split() if t.strip()]
            if tokens:
                fts_query = " OR ".join(f'"{t}"' for t in tokens)
                try:
                    rows = self._conn.execute(
                        "SELECT clause_id FROM clauses_fts WHERE clauses_fts MATCH ? ORDER BY rank LIMIT ?",
                        (fts_query, cap * 2),
                    ).fetchall()
                    for (cid,) in rows:
                        if cid not in seen and cid in by_id:
                            hits.append(by_id[cid])
                            seen.add(cid)
                            engine = "sqlite_fts5"
                except sqlite3.OperationalError:
                    pass

        # 3. CJK-friendly substring fallback (unicode61 does not segment unspaced Chinese)
        if len(hits) < cap:
            q_lower = q.lower()
            terms = [t for t in q_lower.split() if t] or [q_lower]
            scored: list[tuple[int, dict[str, Any]]] = []
            for clause in self._clauses:
                cid = str(clause.get("id", ""))
                if cid in seen:
                    continue
                blob = json.dumps(clause, ensure_ascii=False).lower()
                score = sum(1 for t in terms if t in blob)
                if score > 0:
                    scored.append((score, clause))
            scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("id", ""))))
            for _, clause in scored:
                hits.append(clause)
                seen.add(str(clause.get("id", "")))
                if engine == "exact_id":
                    engine = "substring_fallback"
                if len(hits) >= cap:
                    break

        return {
            "query": q,
            "engine": engine if hits else ("sqlite_fts5" if self._fts_enabled else "substring_fallback"),
            "total": len(hits[:cap]),
            "matches": [
                {
                    "clause_id": c.get("id"),
                    "version": str(c.get("version", "")),
                    "title": c.get("title", ""),
                    "rule": c.get("rule") or c.get("text") or c.get("summary") or "",
                }
                for c in hits[:cap]
            ],
        }


class McpServer:
    """Stateless JSON-RPC 2.0 dispatcher for MCP stdio transport."""

    def __init__(self) -> None:
        self.index = ClauseIndex()

    def handle_message(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        # Notifications have no id and expect no response.
        if req_id is None:
            return None

        if method == "initialize":
            client_ver = params.get("protocolVersion")
            return self._ok(req_id, {
                "protocolVersion": client_ver if isinstance(client_ver, str) else PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            })

        if method == "ping":
            return self._ok(req_id, {})

        if method == "tools/list":
            return self._ok(req_id, {"tools": TOOLS})

        if method == "tools/call":
            return self._handle_tool_call(req_id, params)

        return self._err(req_id, -32601, f"Method not found: {method}")

    def _handle_tool_call(self, req_id: Any, params: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return self._err(req_id, -32602, "Tool arguments must be a JSON object")

        if name == "adjudicate_session":
            payload: dict[str, Any] = {"question": args.get("question")}
            if "case" in args and isinstance(args["case"], dict):
                payload["case"] = args["case"]
            if "candidates" in args and isinstance(args["candidates"], list):
                payload["candidates"] = args["candidates"]
            payload["meta"] = {"client": "mcp"}
            result = adjudicate(payload)
            return self._tool_ok(req_id, result)

        if name == "search_clauses":
            query = str(args.get("query") or "")
            limit = args.get("limit", 5)
            try:
                limit_int = int(limit)
            except (TypeError, ValueError):
                return self._err(req_id, -32602, "limit must be an integer")
            result = self.index.search(query, limit=limit_int)
            return self._tool_ok(req_id, result)

        if name == "list_eval_fixtures":
            return self._tool_ok(req_id, list_fixtures())

        return self._err(req_id, -32602, f"Unknown tool: {name}")

    @staticmethod
    def _ok(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    @staticmethod
    def _tool_ok(req_id: Any, data: Any) -> dict[str, Any]:
        text = json.dumps(data, ensure_ascii=False, indent=2)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": text}],
                "isError": False,
            },
        }

    @staticmethod
    def _err(req_id: Any, code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def main() -> None:
    server = McpServer()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = McpServer._err(None, -32700, f"Parse error: {exc}")
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        if not isinstance(msg, dict):
            continue
        resp = server.handle_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
