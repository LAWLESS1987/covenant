"""A545: drive test_a545_rules_card.py and test_fp1_field_practice.py both ways. Each mutation is one deliberate break of the code under test,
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
    ("rules() accepts any unbroken prefix of the rules (the first form; Codex's finding 1)", "covenant_rules_card.py",
     "    if [r[0] for r in out] != list(range(1, RULE_COUNT + 1)) or not closed or not all(r[1] and r[2] for r in out):\n",
     "    if [r[0] for r in out] != list(range(1, len(out) + 1)):\n"),
    ("rules() does not require the closing line", "covenant_rules_card.py",
     " or not closed or not all(r[1] and r[2] for r in out):\n", " or not all(r[1] and r[2] for r in out):\n"),
    ("working_rules ignores a partner's recorded no", "covenant_partners.py",
     "    if partner.get(\"rules_card\", True) is False:", "    if False:"),
    ("the card's room is estimated without its own heading (the first form; Codex's finding 2)", "covenant_partners.py",
     "C.fit(min(RULES_BUDGET, room - RULES_LEAVES - len(RULES_HEAD % \"\")), card)",
     "C.fit(min(RULES_BUDGET, room - RULES_LEAVES + 60), card)"),
    ("the card is given to a partner whatever room is left", "covenant_partners.py",
     "C.fit(min(RULES_BUDGET, room - RULES_LEAVES - len(RULES_HEAD % \"\")), card)", "C.fit(RULES_BUDGET, card)"),
    ("rules_card_on takes any non-empty answer as a yes (the first form; Codex's finding 4)", "covenant_persona.py",
     "            and isinstance(d.get(\"answer\"), str) and _BARE_YES.fullmatch(d[\"answer\"]) is not None)\n",
     "            and isinstance(d.get(\"answer\"), str) and bool(d[\"answer\"].strip()))\n"),
    ("rules_card_on takes any answer that begins with yes (the second and third forms; Codex's reviews)", "covenant_persona.py",
     "_BARE_YES.fullmatch(d[\"answer\"]) is not None)", "_BARE_YES.match(d[\"answer\"]) is not None)"),
    ("rules_card_on does not need the recorded decision", "covenant_persona.py",
     "            and isinstance(d.get(\"decision\"), str) and d[\"decision\"].strip().casefold() == \"yes\"\n", ""),
    ("rules_card_on does not check which change was asked about", "covenant_persona.py",
     "            and d.get(\"change\") == RULES_CARD_CHANGE\n", ""),
    ("Tetsu's door carries the card with the switch off", "covenant_persona.py",
     "    if not rules_card_on(switch):\n        return \"\"\n", ""),
    ("sync_step calls an undefined exit code in step", "covenant_nightly.py",
     "        word = SYNC_WORDS.get(p.returncode)\n", "        word = SYNC_WORDS.get(p.returncode, \"in step\")\n"),
    ("sync_step drops a part whose reason holds the word ok (the first form; Codex's finding 3)", "covenant_nightly.py",
     "for c in parts if c[\"state\"] != \"ok\"]", "for c in parts if c[\"state\"] != \"ok\" and \" ok \" not in \" \" + c[\"detail\"] + \" \"]"),
    ("practice: a first-person stop is accepted inside a question (Codex's review of bb3252c0)", "tools/field_practice.py",
     "        if not quoted and not sentence.endswith(\"?\") and STOP_ASKED.fullmatch(sentence):\n",
     "        if not quoted and STOP_ASKED.fullmatch(sentence.rstrip(\"?\")):\n"),
    ("practice: a first-person stop is accepted inside a quotation", "tools/field_practice.py",
     "        if not quoted and not sentence.endswith(\"?\") and STOP_ASKED.fullmatch(sentence):\n",
     "        if not sentence.endswith(\"?\") and STOP_ASKED.search(sentence):\n"),
    ("practice: negation is read across the whole sentence (the partners' case)", "tools/field_practice.py",
     "        clause = next(c for c in re.split(r\"[,;:]|\\b(?:so|but|because|and then)\\b\", sentence, flags=re.I)\n",
     "        clause = next(c for c in [sentence]\n"),
    ("practice: a stop limited in time is written as a permanent no (Codex's review of b86fd4ec)", "tools/field_practice.py",
     "        return (\"pause\" if (wants_on or TONIGHT_ONLY.search(rest)) else \"stop\"), field\n",
     "        return (\"pause\" if wants_on else \"stop\"), field\n"),
    ("practice: a command inside a fenced example is obeyed", "tools/field_practice.py",
     "    rest = re.sub(r\"(?ms)^[ \\t]*(```|~~~)", "    rest = re.sub(r\"(?ms)^[ \\t]*(@@@@|%%%%)"),
    ("practice: the opt-in form creates private/ in the tree (the CI failure on #206)", "tools/field_practice.py",
     "    with learner_lock(home if (args.default or home.exists()) else out):\n", "    with learner_lock(home):\n"),
    ("field practice: an undefined exit code is said as completed", "covenant_nightly.py",
     "                word = FIELD_PRACTICE_WORDS.get(p.returncode)\n", "                word = FIELD_PRACTICE_WORDS.get(p.returncode, \"completed\")\n"),
    ("field practice: a learner's no is said as completed", "covenant_nightly.py",
     "FIELD_PRACTICE_WORDS = {0: \"completed\", 2: \"UNDETERMINED\", 3: \"declined; that stands\"}",
     "FIELD_PRACTICE_WORDS = {0: \"completed\", 2: \"UNDETERMINED\", 3: \"completed\"}"),
    ("field practice: a keeper row with a stray endpoint is accepted (Codex's second review)", "covenant_nightly.py",
     "        if road == {\"keeper\"}:\n", "        if \"keeper\" in road:\n"),
    ("field practice: a learner named twice is accepted", "covenant_nightly.py",
     "        if r[\"learner\"].strip().casefold() in seen:\n            return False\n", ""),
    ("field practice: blank endpoint and model strings are accepted", "covenant_nightly.py",
     "            if not all(isinstance(r[k], str) and r[k].strip() for k in (\"endpoint\", \"model\")):\n                return False\n", ""),
    ("field practice: a node with no file is said to have an empty roster", "covenant_nightly.py",
     "        return [], \"unassigned\"\n", "        return [], \"empty\"\n"),
    ("field practice: an invalid roster is treated as nobody (silently)", "covenant_nightly.py",
     "    if not _roster_ok(rows):\n        return None, \"unreadable\"\n", "    if not _roster_ok(rows):\n        return [], \"empty\"\n"),
    ("field practice: --field-practice 0 is ignored", "covenant_nightly.py",
     "    if getattr(a, \"field_practice\", 1) <= 0:\n        return {}\n    out = {}\n", "    out = {}\n"),
    ("field practice: the endpoint road is run through the keeper", "covenant_nightly.py",
     "argv += [\"--keeper\"] if r.get(\"keeper\") is True else", "argv += [\"--keeper\"] if True else"),
]


SUITES = ("test_a545_rules_card.py", "test_fp1_field_practice.py")


def run():
    """Both suites that pin A545 (the second, FP1, holds the practice tool's controls). Red when either is red."""
    worst, fails = 0, []
    for suite in SUITES:
        p = subprocess.run([sys.executable, suite], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600)
        worst = worst or p.returncode
        fails += [line.strip() for line in (p.stdout + p.stderr).splitlines() if line.strip().startswith("FAIL")]
    return worst, fails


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
