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
    # A573: per file. One call moved from a.py to b.py keeps the total and is still growth in b.py.
    a, b = {"path": "a.py", "line": 1, "api": "run"}, {"path": "b.py", "line": 1, "api": "run"}
    assert not audit.within_budget([b, b], [a, b]) and audit.over_budget([b, b], [a, b]) == {"b.py": (2, 1)}
    assert audit.within_budget([b], [a, b])
    paths, rows = audit.inventory()
    assert paths and not any(p.startswith(".trash/") for p in paths)
    baseline = json.loads(audit.BASELINE.read_bytes())
    if not audit.within_budget(rows, baseline):
        over = audit.over_budget(rows, baseline)
        for row in rows:
            if row["path"] in over:
                print(f'{row["path"]}:{row["line"]} {row["api"]}')
        raise AssertionError(f"implicit text calls over their file's baseline (now, baseline): {over}")
    print(f"{len(rows)} calls / {len(paths)} tracked Python files; baseline {len(baseline)} calls")
    print("7/7 passed")


if __name__ == "__main__":
    main()
