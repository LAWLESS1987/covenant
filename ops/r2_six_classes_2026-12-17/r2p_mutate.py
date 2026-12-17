#!/usr/bin/env python3
"""Drive R2's partition checks (P1-P4) the other way, as of 2026-12-17: each
mutation below breaks one thing the class list now claims to guard, runs test_r2_semantics.py on a
patched copy in a temp folder, and requires that run to FAIL naming the check.
The real file is never written. Run from the repository root:

    python ops/r2_six_classes_2026-12-17/r2p_mutate.py

The 2026-12-16 script beside the first change is kept as written; its second
mutation patched the prune this change removed, so it no longer applies.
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
    ("the merged form's prune: a silent DIVERGED child always carries", "R2.P4",
     '            for carry in (False, True):\n                out.append(',
     '            for carry in (False, True):\n                if d and not carry:\n                    continue\n                out.append('),
    ("the first form's prune: a DIVERGED level always carries", "R2.P4",
     '            for carry in (False, True):\n                out.append(',
     '            for carry in (False, True):\n                if (d or verdict == "DIVERGED") and not carry:\n                    continue\n                out.append('),
    ("Codex's tree removed from the constructed set", "R2.P3",
     '        "level UNPROVEN; silent: diverged only":\n'
     '            {"name": "t", "children": [\n'
     '                {"name": "e", "quorum": 0, "children": []}]},\n',
     ""),
    ("edge cases counted into the enumerated climb total again", "R2.P2",
     '        counts["edges"] += 1\n        ok, why, rep_s = compare_tree(tree)\n'
     '        tally["edges"].append((label, climb_class(rep_s)))',
     '        counts["edges"] += 1\n        counts["climb"] += 1\n'
     '        ok, why, rep_s = compare_tree(tree)\n'
     '        tally["edges"].append((label, climb_class(rep_s)))'),
    ("a tie classified as a strict plurality", "R2.P1",
     'return ATTEST_CLASSES[2] if r["reference"] is not None else ATTEST_CLASSES[3]',
     "return ATTEST_CLASSES[2]"),
    # Caught by R2.P2 on 2026-12-16, when the list was pruned and a swapped label
    # could fall outside it. With the full product, every swapped label is still
    # listed, so P2 cannot see this; P3 does, because the trees built for each
    # class land in the wrong one. A loss of coverage in P2, stated, not hidden.
    ("silence read from the wrong field", "R2.P3",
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
