#!/usr/bin/env python3
"""Verify frozen baseline expectations against calculate/refuse hard rules."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# `eval` is a Python builtin, so this directory cannot be imported as a package.
sys.path.insert(0, str(ROOT / "eval" / "candidate"))

from check_pending_freeze import check_file  # noqa: E402

CASES = Path(__file__).with_name("cases.json")


def main() -> int:
    return check_file(CASES, label="eval/baseline/cases.json")


if __name__ == "__main__":
    raise SystemExit(main())
