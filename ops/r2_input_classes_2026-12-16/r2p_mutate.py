#!/usr/bin/env python3
"""Drive R2's partition checks (P1-P4) the other way: each mutation below breaks
one thing the 2026-12-16 change claims to guard, runs test_r2_semantics.py on a
patched copy in a temp folder, and requires that run to FAIL naming the check.
The real file is never written. Run from the repository root:

    python ops/r2_input_classes_2026-12-16/r2p_mutate.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "test_r2_semantics.py")
NEEDS = ("spec_reference.py", "triangulate.py", "scale.py")

MUTATIONS = [
    ("edge cases counted into the enumerated climb total again", "R2.P2",
     '        counts["edges"] += 1\n        ok, why, rep_s = compare_tree(tree)\n'
     '        tally["edges"].append((label, climb_class(rep_s)))',
     '        counts["edges"] += 1\n        counts["climb"] += 1\n'
     '        ok, why, rep_s = compare_tree(tree)\n'
     '        tally["edges"].append((label, climb_class(rep_s)))'),
    ("the first form's rule: a DIVERGED level always carries a divergence", "R2.P4",
     "                if d and not carry:\n",
     '                if (d or verdict == "DIVERGED") and not carry:\n'),
    ("a tie classified as a strict plurality", "R2.P1",
     'return ATTEST_CLASSES[2] if r["reference"] is not None else ATTEST_CLASSES[3]',
     "return ATTEST_CLASSES[2]"),
    ("one tree built for an out-of-bound class removed", "R2.P3",
     '        "level DIVERGED; no silent child":\n'
     '            {"name": "t", "quorum": 0, "children": []},\n',
     ""),
    ("silence read from the wrong field", "R2.P2",
     'key = (bool(rep.get("silent_diverged")), bool(rep.get("silent_unproven")))',
     'key = (bool(rep.get("silent_unproven")), bool(rep.get("silent_diverged")))'),
]


def main():
    base = open(SRC, encoding="utf-8").read()
    caught = 0
    for label, check_id, old, new in MUTATIONS:
        if base.count(old) != 1:
            print("NOT APPLIED  %s -- anchor found %d times" % (label, base.count(old)))
            continue
        tmp = tempfile.mkdtemp(prefix="r2p_")
        try:
            for n in NEEDS:
                shutil.copy(os.path.join(ROOT, n), tmp)
            os.makedirs(os.path.join(tmp, "docs"))
            shutil.copy(os.path.join(ROOT, "docs", "CONFORMANCE_SPEC.json"),
                        os.path.join(tmp, "docs"))
            with open(os.path.join(tmp, "test_r2_semantics.py"), "w",
                      encoding="utf-8", newline="\n") as f:
                f.write(base.replace(old, new))
            p = subprocess.run([sys.executable, "test_r2_semantics.py"], cwd=tmp,
                               capture_output=True, encoding="utf-8",
                               errors="replace", timeout=600)
            fails = [ln for ln in p.stdout.splitlines() if ln.startswith("FAIL")]
            hit = p.returncode != 0 and any(check_id + " " in ln for ln in fails)
            caught += hit
            print("%s  %s -> %s" % ("caught  " if hit else "MISSED  ", label,
                                    ", ".join(ln.split()[1] for ln in fails) or "no FAIL"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("\nr2p_mutate: %d/%d caught" % (caught, len(MUTATIONS)))
    return 0 if caught == len(MUTATIONS) else 1


if __name__ == "__main__":
    sys.exit(main())
