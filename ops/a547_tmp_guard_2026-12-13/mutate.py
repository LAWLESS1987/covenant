"""A547: break covenant_one's /tmp guard ten ways; TG1 must go red on each (rule 8). Restores the file after."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TARGET = os.path.join(ROOT, "covenant_one.py")
MUTANTS = [
    ("pressure ignored", "    if not short:\n        return []\n    now = time.time()", "    now = time.time()"),
    ("live runs not checked", "        if alive(int(tail)):\n            continue\n", ""),
    ("age not checked", "        if age < PRUNE_MIN_AGE:\n            continue\n", ""),
    ("own copy not skipped", "os.path.normcase(os.path.abspath(work)):\n            continue", "os.path.normcase(os.path.abspath(work)):\n            pass"),
    ("any suffix accepted", "        if not tail.isdigit():\n            continue\n", ""),
    ("pruned copies redone", "        if os.path.exists(os.path.join(path, PRUNED_NOTE)):\n            continue\n", ""),
    ("logs removed too", "            if entry == \"logs\":\n                continue\n", ""),
    ("stage never calls it", "    pruned = prune_stale_stages(tempfile.gettempdir(), work)", "    pruned = []"),
    ("share rule dropped", " or (total > 0 and free < total * PRESSURE_FREE_SHARE)", ""),
    ("pid always alive (posix)", "    except ProcessLookupError:\n        return False", "    except ProcessLookupError:\n        return True"),
    ("pid always alive (nt)", "                return code.value == 259", "                return True"),
]
# Each _pid_alive branch runs only on its own OS, so its mutant is measured only there; the other is NOT RUN.
ONLY_ON = {"pid always alive (posix)": "posix", "pid always alive (nt)": "nt"}


def main():
    orig = open(TARGET, encoding="utf-8").read()
    caught, run = 0, 0
    try:
        for name, old, new in MUTANTS:
            if ONLY_ON.get(name, os.name) != os.name:
                print("  NOT RUN %-24s its branch runs only on %s" % (name, ONLY_ON[name]))
                continue
            run += 1
            if orig.count(old) != 1:
                print("  SETUP  %-24s anchor found %d times" % (name, orig.count(old)))
                continue
            open(TARGET, "w", encoding="utf-8", newline="").write(orig.replace(old, new))
            r = subprocess.run([sys.executable, "test_tg1_tmp_guard.py"], cwd=ROOT, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=300)   # A549: explicit, for the A542 ratchet
            red = r.returncode != 0
            caught += red
            last = (r.stdout.strip().splitlines() or ["?"])[-1]
            print("  %s %-24s %s" % ("caught " if red else "MISSED ", name, last))
    finally:
        open(TARGET, "w", encoding="utf-8", newline="").write(orig)
    print("A547 mutate: %d/%d caught on %s (%d not run on this OS)" % (caught, run, os.name, len(MUTANTS) - run))
    return 0 if caught == run else 1


if __name__ == "__main__":
    sys.exit(main())
