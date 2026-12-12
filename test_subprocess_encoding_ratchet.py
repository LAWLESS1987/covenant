"""Run in the checkout: the denominator is the tracked Python tree (git ls-files)."""
import json
from tools import subprocess_encoding_audit as audit


def main():
    sample = """import subprocess as sp
from subprocess import check_output as capture
sp.run(args, text=True)
capture(args, universal_newlines=True)
sp.Popen(args, errors="replace")
sp.run(args, text=True, encoding="utf-8")
sp.run(args, text=False)
unrelated.run(args, text=True)
"""
    planted = audit.inspect_source(sample, "fixture.py")
    assert [(r["line"],r["api"]) for r in planted] == [(3,"run"),(4,"check_output"),(5,"Popen")]
    assert not audit.within_budget(planted, planted[:-1])
    assert audit.within_budget(planted, planted)
    paths, rows = audit.inventory()
    baseline = json.loads(audit.BASELINE.read_bytes())
    if not audit.within_budget(rows, baseline):
        for row in rows:
            print(f'{row["path"]}:{row["line"]} {row["api"]}')
        raise AssertionError(f"{len(rows)} implicit text calls exceed baseline {len(baseline)}")
    print(f"{len(rows)} calls / {len(paths)} tracked Python files; baseline {len(baseline)} calls")
    print("4/4 passed")


if __name__ == "__main__":
    main()
