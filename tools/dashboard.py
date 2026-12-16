#!/usr/bin/env python3

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from typing import Any


def render(report: dict[str, Any]) -> str:
    summary = report.get("summary", {})
    rows = []
    for test in report.get("tests", []):
        outcome = test.get("outcome", "unknown")
        rows.append(
            "<tr><td>{}</td><td class='{}'>{}</td><td>{:.3f}s</td></tr>".format(
                html.escape(test.get("nodeid", "")),
                html.escape(outcome),
                html.escape(outcome),
                float(test.get("duration", 0.0)),
            )
        )
    counts = " ".join(
        f"<span class='{html.escape(key)}'>{html.escape(key)}: {value}</span>"
        for key, value in sorted(summary.items())
    )
    return f"""<!doctype html><meta charset="utf-8"><title>Strelton test dashboard</title>
<style>body{{font:14px system-ui;margin:2rem}}table{{border-collapse:collapse;width:100%}}
td,th{{border-bottom:1px solid #ddd;padding:.4rem;text-align:left}}.passed{{color:#087f23}}
.failed{{color:#b00020}}.skipped{{color:#666}}</style>
<h1>Strelton test dashboard</h1><p>{counts}</p>
<table><thead><tr><th>Test</th><th>Outcome</th><th>Duration</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("report")
    parser.add_argument("--out", default="test-dashboard.html")
    args = parser.parse_args()
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    Path(args.out).write_text(render(report), encoding="utf-8")
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
