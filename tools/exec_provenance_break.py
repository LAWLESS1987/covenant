#!/usr/bin/env python3
"""Reproduce PX1 green/red in isolated copies; retain every fixture and output."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OLD = b'return False, "no independently recorded source"'
NEW = b'return True, "deliberate provenance bypass"'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="a new evidence directory")
    folder = parser.parse_args().folder.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    original = (ROOT / "covenant_exec_guard_provenance.py").read_bytes()
    assert original.count(OLD) == 1
    results = {}
    retirements = []
    for kind, source, expected in (("green", original, 0), ("bypass", original.replace(OLD, NEW), 1)):
        fixture = folder / kind
        fixture.mkdir()
        for name in ("test_px1_exec_provenance.py", "covenant_consent_release.py", "covenant_exec_guard.py"):
            shutil.copyfile(ROOT / name, fixture / name)
        (fixture / "covenant_exec_guard_provenance.py").write_bytes(source)
        environment = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        run = subprocess.run([sys.executable, "-B", "test_px1_exec_provenance.py"], cwd=fixture,
                             env=environment, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        (folder / (kind + ".stdout")).write_bytes(run.stdout)
        assert run.returncode == expected, kind
        if kind == "bypass":
            assert b"FAIL missing recorded source holds" in run.stdout
        results[kind] = {"exit": run.returncode, "source_sha256": hashlib.sha256(source).hexdigest(),
                         "output_sha256": hashlib.sha256(run.stdout).hexdigest(),
                         "last_line": run.stdout.decode().splitlines()[-1]}
        for item in fixture.iterdir():
            item.rename(item.with_name(item.name + ".retired"))
        retired = folder / ".trash" / kind
        retired.parent.mkdir(exist_ok=True)
        assert fixture.resolve().is_relative_to(folder) and retired.resolve().is_relative_to(folder)
        fixture.rename(retired)
        retirements.append({"by": "Codex (AI)", "why": "retire executed isolated fixture without creating orphan suites",
                            "path": str(retired.relative_to(folder))})
    (folder / "results.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8", newline="\n")
    (folder / "retirements.json").write_text(json.dumps(retirements, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
