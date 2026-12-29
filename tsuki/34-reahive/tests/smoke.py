"""Exercise a deployed node with a locally built, never executed ELF."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
rea = [str(root / "scripts/reahive"), *sys.argv[1:]]
with tempfile.TemporaryDirectory() as tmp:
    sample = Path(tmp) / "ticket 'price test"
    report = Path(tmp) / "result.json"
    subprocess.run(["cc", "-O0", root / "runtime/sample.c", "-o", sample], check=True)
    original = hashlib.sha256(sample.read_bytes()).hexdigest()
    subprocess.run(
        [*rea, "--out", report, "inspect-artifact", "@" + str(sample), "--json"],
        check=True,
    )
    evidence = json.loads(report.read_text())
    assert evidence["subject"]["identity"]["sha256"] == original
    assert hashlib.sha256(sample.read_bytes()).hexdigest() == original
    assert evidence["subject"]["identity"]["format"] == "elf"
    assert b"reverse-engineer-anything" in subprocess.check_output([*rea, "guide"])
    print("OK", evidence["evidence_id"])
