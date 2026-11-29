"""Scan the public tree for real class names or obvious personal data."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".venv"}
TEXT_SUFFIXES = {
    ".md",
    ".py",
    ".json",
    ".html",
    ".css",
    ".js",
    ".txt",
    ".yml",
    ".yaml",
    ".toml",
    ".csv",
}

FORBIDDEN_SUBSTRINGS = ("小邓", "小班")
# 「星」as a real class name, not as part of a longer ordinary word such as 星期.
STAR_AS_CLASS = ("循环课-星", '"星"', "「星」", "课名星", "小星")


def _iter_text_files():
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.name == "test_pii_scan.py":
            continue
        if path.suffix.lower() in TEXT_SUFFIXES or path.name in {".gitignore", "README", ".env.example", "LICENSE"}:
            yield path


class PiiScanTest(unittest.TestCase):
    def test_no_real_class_names(self) -> None:
        hits: list[str] = []
        for path in _iter_text_files():
            text = path.read_text(encoding="utf-8")
            rel = path.relative_to(ROOT).as_posix()
            for needle in FORBIDDEN_SUBSTRINGS:
                if needle in text:
                    hits.append(f"{rel}: {needle}")
            sanitized = text.replace("星期", "")
            if "星" in sanitized:
                for needle in STAR_AS_CLASS:
                    if needle in text:
                        hits.append(f"{rel}: {needle}")
                # Also flag a recurring_class_label whose value is exactly 星.
                if path.suffix == ".json":
                    try:
                        data = json.loads(path.read_text(encoding="utf-8"))
                    except json.JSONDecodeError:
                        data = None
                    labels = list(_iter_label_values(data))
                    for label in labels:
                        if label == "星" or "小邓" in str(label) or "小班" in str(label):
                            hits.append(f"{rel}: recurring_class_label={label}")
        self.assertEqual(hits, [], msg="公开树中出现了禁止的真实课名")

    def test_synthetic_subjects_and_recurring_labels(self) -> None:
        examples = ROOT / "data" / "synthetic"
        for path in examples.rglob("*.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            for subject in _iter_field_values(data, "subject_ref"):
                if subject is None:
                    continue
                self.assertIsInstance(subject, str)
                self.assertTrue(
                    subject.startswith("学员-"),
                    f"{path} 主体引用不是合成编号：{subject}",
                )
            for label in _iter_field_values(data, "recurring_class_label"):
                if label is None:
                    continue
                self.assertIsInstance(label, str)
                self.assertTrue(
                    label.startswith("循环课-"),
                    f"{path} 循环课类名不是合成名：{label}",
                )
                self.assertNotIn("小邓", label)
                self.assertNotIn("小班", label)
                self.assertNotEqual(label, "星")


def _iter_label_values(data) -> list:
    return list(_iter_field_values(data, "recurring_class_label"))


def _iter_field_values(data, field: str):
    if isinstance(data, dict):
        if field in data:
            yield data[field]
        for value in data.values():
            yield from _iter_field_values(value, field)
    elif isinstance(data, list):
        for item in data:
            yield from _iter_field_values(item, field)


if __name__ == "__main__":
    unittest.main()
