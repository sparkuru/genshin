"""独立示例工具。只在当前目录读取 input.csv，写入 result.json。"""

import csv
import json
import sys
from pathlib import Path


def main():
    errors = []
    with open("input.csv", encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source, strict=True)
        if not rows.fieldnames or rows.fieldnames.count("quantity") != 1:
            sys.exit("需要唯一的 quantity 列")
        for row in rows:
            value = (row.get("quantity") or "").strip()
            if not (value.isascii() and value.isdecimal()):
                errors.append({"line": rows.line_num, "message": "数量应为非负整数"})

    report = {"errors": errors}
    Path("result.json").write_text(
        json.dumps(report, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    try:
        main()
    except (OSError, UnicodeError, csv.Error) as error:
        sys.exit(str(error))
