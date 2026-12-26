from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

GROUPS = {
    "importorskip": "`pytest.importorskip` inside a test",
    "collection": "Whole module needs a package",
    "presence": "Framework presence matrix",
    "django_deploy": "`needs uvicorn and django installed`",
    "kafka": "kafka client not importable",
    "parity": "Full parity matrix",
}
HEADER = re.compile(r"\*\*(\d+) passed, (\d+) skipped")


def classify(message: str) -> str:
    if message == "collection skipped":
        return "collection"
    if message.startswith("could not import '"):
        return "importorskip"
    if "STRELTON_REQUIRE_FRAMEWORKS=1" in message:
        return "presence"
    if message.startswith("needs uvicorn and django installed"):
        return "django_deploy"
    if message.startswith("kafka client is not importable"):
        return "kafka"
    if "STRELTON_ULTIMATE_FULL=1" in message:
        return "parity"
    return "other"


def measure(junit: Path) -> dict[str, Any]:
    counts = dict.fromkeys(GROUPS, 0)
    other: dict[str, int] = {}
    passed = 0
    skipped = 0
    for case in ET.parse(junit).iter("testcase"):
        skip = case.find("skipped")
        if skip is None:
            if case.find("failure") is None and case.find("error") is None:
                passed += 1
            continue
        skipped += 1
        group = classify((skip.get("message") or "").strip())
        if group == "other":
            key = (skip.get("message") or "").strip().split("\n")[0][:80]
            other[key] = other.get(key, 0) + 1
        else:
            counts[group] += 1
    return {"passed": passed, "skipped": skipped, "groups": counts, "other": other}


def audit(doc: Path, measured: dict[str, Any]) -> list[str]:
    text = doc.read_text()
    problems: list[str] = []
    header = HEADER.search(text)
    if header is None:
        problems.append(f"{doc}: no '**N passed, M skipped' line to compare")
    else:
        skipped = int(header.group(2))
        if skipped != measured["skipped"]:
            problems.append(f"doc says {skipped} skipped, run had {measured['skipped']}")
    for group, label in GROUPS.items():
        row = re.search(rf"^\| {re.escape(label)} \| (\d+) \|", text, re.MULTILINE)
        if row is None:
            problems.append(f"doc has no row for group {label!r}")
            continue
        documented = int(row.group(1))
        actual = measured["groups"][group]
        if documented != actual:
            problems.append(f"{label}: doc says {documented}, run had {actual}")
    for message, count in measured["other"].items():
        problems.append(f"unclassified skip ({count}): {message}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="audit the test-suite skip table")
    parser.add_argument("--junit", type=Path, required=True)
    parser.add_argument("--doc", type=Path, default=Path("docs/guides/test-suite.md"))
    args = parser.parse_args(argv)
    measured = measure(args.junit)
    problems = audit(args.doc, measured)
    for group, label in GROUPS.items():
        print(f"{measured['groups'][group]:4d}  {label}")
    print(f"{measured['passed']} passed, {measured['skipped']} skipped")
    for problem in problems:
        print(f"problem: {problem}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
