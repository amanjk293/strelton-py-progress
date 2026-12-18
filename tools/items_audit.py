#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ITEMS = ROOT / "ITEMS.csv"
SPEC_CANDIDATES = (
    Path("/workspace/stage1_attachments/improvements.txt"),
    ROOT / "docs/workbook/improvements.txt",
    ROOT / "improvements.txt",
)
SPEC = next((path for path in SPEC_CANDIDATES if path.exists()), SPEC_CANDIDATES[1])
EXPECTED = [
    *(f"A{index:02d}" for index in range(1, 14)),
    *(f"B{index:02d}" for index in range(1, 19)),
    *(f"C{index:02d}" for index in range(1, 25)),
    *(f"D{index:02d}" for index in range(1, 21)),
    *(f"E{index:02d}" for index in range(1, 13)),
    *(f"F{index:02d}" for index in range(1, 14)),
    *(f"G{index:02d}" for index in range(1, 21)),
    *(f"H{index:02d}" for index in range(1, 16)),
    *(f"I{index:02d}" for index in range(1, 13)),
    *(f"J{index:02d}" for index in range(1, 17)),
    *(f"K{index:02d}" for index in range(1, 11)),
]


def spec_ids(path: Path = SPEC) -> list[str]:
    if not path.exists():
        return []
    return re.findall(r"^\[([A-K]\d{2})\]", path.read_text(), flags=re.MULTILINE)


def audit_items(path: Path = ITEMS, spec: Path = SPEC) -> dict[str, Any]:
    problems: list[str] = []
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    seen: dict[str, dict[str, str]] = {}
    for row in rows:
        item_id = (row.get("id") or "").strip()
        if not item_id:
            problems.append("row without id")
            continue
        if item_id in seen:
            problems.append(f"{item_id}: duplicate row")
        seen[item_id] = row
    expected = spec_ids(spec) or EXPECTED
    for item_id in expected:
        row = seen.get(item_id)
        if row is None:
            problems.append(f"{item_id}: missing row")
            continue
        if (row.get("status") or "").strip() != "DONE":
            problems.append(f"{item_id}: status is {row.get('status')!r}")
        for field in ("commit", "test", "evidence"):
            if not (row.get(field) or "").strip():
                problems.append(f"{item_id}: empty {field}")
        for reference in re.findall(
            r"(?:tests|docs|tools|packages)/[A-Za-z0-9_./-]+",
            row.get("test") or "",
        ):
            target = ROOT / reference.rstrip(".,;:")
            if not target.exists():
                problems.append(f"{item_id}: missing test reference {reference}")
    for item_id in sorted(set(seen) - set(expected)):
        problems.append(f"{item_id}: unexpected row")
    return {
        "ok": not problems,
        "count": len(expected),
        "rows": len(rows),
        "done": sum(1 for row in rows if row.get("status") == "DONE"),
        "problems": problems,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--items", type=Path, default=ITEMS)
    parser.add_argument("--spec", type=Path, default=SPEC)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    result = audit_items(args.items, args.spec)
    if args.json:
        print(json.dumps(result, sort_keys=True))
    else:
        print(
            f"items {result['done']}/{result['count']} done; "
            f"{len(result['problems'])} problems"
        )
        for problem in result["problems"]:
            print(problem)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
