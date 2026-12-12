"""A545: drive test_a545_rules_card.py both ways. Each mutation is one deliberate break of the code under test,
applied in place, the suite run, and the file restored byte for byte (checked) whatever happens. A mutation the
suite does not catch is printed as MISSED and the run exits 1.

    python ops/a545_rules_card_2026-12-12/mutate.py        (from the repository root)
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MUTATIONS = [
    ("fit() cuts the full form to the budget instead of falling back", "covenant_rules_card.py",
     "    if len(f) <= budget:\n        return f, \"full\"\n",
     "    if len(f) <= budget or budget > 900:\n        return f[:budget], \"full\"\n"),
    ("rules() accepts a gap in the numbering", "covenant_rules_card.py",
     "    if [r[0] for r in out] != list(range(1, len(out) + 1)):\n        return []\n", ""),
    ("working_rules ignores a partner's recorded no", "covenant_partners.py",
     "    if partner.get(\"rules_card\", True) is False:", "    if False:"),
    ("the card is given to a partner even when it squeezes out its own exchanges", "covenant_partners.py",
     "C.fit(min(RULES_BUDGET, room - RULES_LEAVES), card)", "C.fit(RULES_BUDGET, card)"),
    ("rules_card_on honours \"on\" with no recorded answer", "covenant_persona.py",
     "            and all(isinstance(d.get(k), str) and d[k].strip() for k in (\"asked_at\", \"answer\")))", "            )"),
    ("Tetsu's door carries the card with the switch off", "covenant_persona.py",
     "    if not rules_card_on(switch):\n        return \"\"\n", ""),
    ("sync_step calls an undefined exit code in step", "covenant_nightly.py",
     "        word = SYNC_WORDS.get(p.returncode)\n", "        word = SYNC_WORDS.get(p.returncode, \"in step\")\n"),
]


def run():
    p = subprocess.run([sys.executable, "test_a545_rules_card.py"], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=600)
    return p.returncode, [line.strip() for line in p.stdout.splitlines() if line.strip().startswith("FAIL")]


def main():
    rc, _ = run()
    print("unchanged: %s" % ("green" if rc == 0 else "RED (stop: the suite must be green before it is mutated)"))
    if rc != 0:
        return 2
    missed = 0
    for label, rel, old, new in MUTATIONS:
        path = os.path.join(ROOT, rel)
        with open(path, "rb") as fh:
            original = fh.read()
        text = original.decode("utf-8")
        nl = "\r\n" if "\r\n" in text else "\n"
        o, n = old.replace("\n", nl), new.replace("\n", nl)
        if text.count(o) != 1:
            print("NOT APPLIED  %s -- its target appears %d time(s) in %s" % (label, text.count(o), rel))
            missed += 1
            continue
        try:
            with open(path, "wb") as fh:
                fh.write(text.replace(o, n, 1).encode("utf-8"))
            rc, fails = run()
        finally:
            with open(path, "wb") as fh:
                fh.write(original)
        with open(path, "rb") as fh:
            assert hashlib.sha256(fh.read()).digest() == hashlib.sha256(original).digest(), rel
        if rc == 0:
            missed += 1
            print("MISSED       %s" % label)
        else:
            print("CAUGHT       %s -- %d check(s) red: %s" % (label, len(fails), "; ".join(f[5:60] for f in fails[:3])))
    rc, _ = run()
    print("restored: %s" % ("green" if rc == 0 else "RED"))
    print("%d of %d mutations caught" % (len(MUTATIONS) - missed, len(MUTATIONS)))
    return 0 if missed == 0 and rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
