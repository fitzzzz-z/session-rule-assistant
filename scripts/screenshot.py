#!/usr/bin/env python3
"""截取当前裁决台、依据链和评测页。

Playwright 只在跑本脚本时需要，不进入默认 requirements.txt。在运行本脚本的
同一个 Python 环境里执行：

    pip install playwright
    playwright install chromium

若 `playwright` 不在 PATH 上，第二条等价于 `python3 -m playwright install chromium`。
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "screenshots"
HOST = "127.0.0.1"
PORT = 8765
BASE = f"http://{HOST}:{PORT}"
VIEWPORT = {"width": 1280, "height": 900}
READY_TIMEOUT_S = 20
STOP_TIMEOUT_S = 5


def _port_open() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        return sock.connect_ex((HOST, PORT)) == 0


def _wait_until_ready(proc: subprocess.Popen[bytes], log_path: Path) -> None:
    deadline = time.monotonic() + READY_TIMEOUT_S
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            log = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"api.server 在端口就绪前退出（code={proc.returncode}）。\n{log}")
        if _port_open():
            return
        time.sleep(0.2)
    log = log_path.read_text(encoding="utf-8", errors="replace")
    raise TimeoutError(f"{READY_TIMEOUT_S}s 内端口 {PORT} 未就绪。\n{log}")


def _stop_server(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=STOP_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            return
        proc.wait(timeout=STOP_TIMEOUT_S)


def _capture() -> None:
    from playwright.sync_api import sync_playwright

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport=VIEWPORT)
            page.set_default_timeout(60_000)

            page.goto(f"{BASE}/", wait_until="domcontentloaded")
            page.wait_for_selector("h1")
            page.wait_for_function(
                """() => {
                  const heading = document.querySelector('h1');
                  const form = document.querySelector('#question');
                  const fixture = document.querySelector('option[value="id:U-BND-44"]');
                  const status = document.querySelector('#routing-status');
                  const statusText = status ? status.textContent || '' : '';
                  return Boolean(
                    heading && heading.textContent.includes('问答')
                    && form
                    && fixture
                    && statusText
                    && !statusText.includes('正在读取')
                  );
                }"""
            )
            page.screenshot(path=str(OUT_DIR / "01-adjudication.png"), full_page=True)

            page.select_option("#fixture", "id:U-BND-44")
            page.wait_for_function(
                """() => {
                  const question = document.querySelector('#question');
                  const planned = document.querySelector('#planned_hours');
                  return Boolean(
                    question && question.value.includes('19:44')
                    && planned && planned.value !== ''
                  );
                }"""
            )
            with page.expect_response(lambda response: response.url.endswith("/api/adjudicate") and response.ok):
                page.click("#submit")
            page.wait_for_selector("#trace-panel[open]")
            page.wait_for_function(
                """() => {
                  const panel = document.querySelector('#trace-panel');
                  if (!panel || !panel.open) return false;
                  const text = panel.innerText || '';
                  return text.includes('工具调用顺序') && text.includes('refuse');
                }"""
            )
            page.locator("#trace-panel").scroll_into_view_if_needed()
            page.screenshot(path=str(OUT_DIR / "02-trace.png"), full_page=True)

            page.goto(f"{BASE}/eval.html", wait_until="domcontentloaded")
            page.wait_for_function(
                """() => {
                  const counts = document.querySelector('#counts');
                  const text = counts ? counts.textContent || '' : '';
                  const badges = document.querySelectorAll('#groups .badge-pass, #groups .badge-fail');
                  const intent = document.querySelector('#intent-counts');
                  const intentText = intent ? intent.textContent || '' : '';
                  const intentRows = document.querySelectorAll('#intent-results tbody tr');
                  return text.includes('通过')
                    && text.includes('失败')
                    && !text.includes('正在读取')
                    && !text.includes('还没有候选跑分')
                    && badges.length > 0
                    && intentText
                    && !intentText.includes('正在读取')
                    && intentRows.length > 0;
                }"""
            )
            page.screenshot(path=str(OUT_DIR / "03-eval.png"), full_page=True)
        finally:
            browser.close()


def main() -> int:
    if _port_open():
        print(f"端口 {PORT} 已被占用。本脚本只停止自己启动的服务，不会接管已有进程。", file=sys.stderr)
        return 1

    log_file = tempfile.NamedTemporaryFile(prefix="session-rule-server-", suffix=".log", delete=False)
    log_path = Path(log_file.name)
    proc: subprocess.Popen[bytes] | None = None
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "api.server"],
            cwd=ROOT,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        log_file.close()
        _wait_until_ready(proc, log_path)
        _capture()
    finally:
        _stop_server(proc)
        try:
            log_file.close()
        except Exception:
            pass
        deadline = time.monotonic() + STOP_TIMEOUT_S
        while _port_open() and time.monotonic() < deadline:
            time.sleep(0.1)
        if _port_open():
            print(f"停止服务后端口 {PORT} 仍在监听。", file=sys.stderr)
            return 1
    for name in ("01-adjudication.png", "02-trace.png", "03-eval.png"):
        path = OUT_DIR / name
        if not path.is_file() or path.stat().st_size < 1000:
            print(f"截图未生成或过小：{name}", file=sys.stderr)
            return 1
        if path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
            print(f"不是 PNG：{name}", file=sys.stderr)
            return 1
    print("已写入 docs/screenshots/01-adjudication.png")
    print("已写入 docs/screenshots/02-trace.png")
    print("已写入 docs/screenshots/03-eval.png")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
