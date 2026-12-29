"""把用户指定的 CSV 交给只接受固定路径的校验工具。"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="本机 CSV 文件")
    parser.add_argument("--out", type=Path, required=True, help="新建的 JSON 报告")
    args = parser.parse_args()
    if not args.source.is_file():
        parser.error(f"找不到普通文件 {args.source}")
    if args.out.exists() or args.out.is_symlink() or not args.out.parent.is_dir():
        parser.error("请在已有目录中指定一个新文件")

    tool = Path(__file__).resolve().with_name("upstream.py")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        shutil.copyfile(args.source, work / "input.csv")
        result = subprocess.run([sys.executable, str(tool)], cwd=work)
        if result.returncode:
            return result.returncode

        raw = (work / "result.json").read_bytes()
        report = json.loads(raw)
        if not isinstance(report, dict) or not isinstance(report.get("errors"), list):
            sys.exit("工具返回的报告缺少 errors 数组")
        with args.out.open("xb") as output:
            output.write(raw)

    print(f"校验完成，发现 {len(report['errors'])} 处问题。报告见 {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as error:
        sys.exit(str(error))
