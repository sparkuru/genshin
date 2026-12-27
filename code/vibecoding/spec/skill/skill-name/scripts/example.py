#!/usr/bin/env python3
"""Render a Markdown report from existing check results on stdin."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from string import Template

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "template.md"
LABELS = {"pass": "通过", "fail": "失败", "unverified": "未验证"}


def field(item: dict, key: str, index: int) -> str:
    """Require nonempty single-line fields before generating output."""
    value = item.get(key)
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError(f"Item {index} requires a single-line {key}")
    return value.strip()


def cell(text: str) -> str:
    """Escape Markdown punctuation in plain-text table cells."""
    return "".join("\\" + ch if ch in r"\|`*_[]<>~&!" else ch for ch in text)


def render(data: object, template: Template) -> str:
    """Preserve the order and reported status of every check."""
    if not isinstance(data, list) or not data:
        raise ValueError("Expected a nonempty JSON array")
    counts: Counter[str] = Counter()
    rows = []
    for index, item in enumerate(data, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Item {index} must be an object")
        name = field(item, "name", index)
        status = field(item, "status", index)
        evidence = field(item, "evidence", index)
        if status not in LABELS:
            raise ValueError(f"Item {index} has an unknown status")
        counts[status] += 1
        rows.append(f"| {cell(name)} | {LABELS[status]} | {cell(evidence)} |")
    return template.substitute(
        total=len(data),
        passed=counts["pass"],
        failed=counts["fail"],
        unverified=counts["unverified"],
        rows="\n".join(rows),
    )


def main() -> int:
    """Write only a complete report to stdout."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        data = json.load(sys.stdin)
        template = Template(TEMPLATE.read_text(encoding="utf-8"))
        report = render(data, template)
    except ValueError as exc:
        parser.error(str(exc))
    except (OSError, KeyError) as exc:
        print(f"Cannot render report: {exc}", file=sys.stderr)
        return 1
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
