"""A545 -- the rules card reaches models through the code, on by default, and each switch is driven both ways.

What is pinned here, by running the code (never by reading its text):

  RC1  the shipped card parses into its fifteen numbered rules, each with a reason
  RC2  short() carries every rule sentence and no reason; full() carries both
  RC3  fit() gives the fullest form that fits and never a cut rule; "none" and "absent" are told apart
  RC4  a missing card, or one that lost a rule, yields nothing (no invented card) and status() says so
  RC5  the PC partners get the card by default; a partner's recorded no turns it off and says so; a tight budget
       leaves it out, says so, and keeps the partner's own notes
  RC6  Tetsu's doors carry the card only when this node records his own yes; "on" with no recorded answer is off
  RC7  the nightly sync step says the verdict in one line, never calls an undefined exit "in step", never raises

Seven mutations turn it red (ops/a545_rules_card_2026-12-12/mutate.py and RESULT.txt), among them: fit() cutting the full form (RC3);
rules() accepting a gap in the numbering (RC4); working_rules ignoring "rules_card": false (RC5); rules_card_on
honouring "on" without an answer (RC6); sync_step mapping an unknown exit code to "in step" (RC7).
"""
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_rules_card as C            # noqa: E402
import covenant_partners as P              # noqa: E402
import covenant_persona as S               # noqa: E402
import covenant_nightly as N               # noqa: E402

checks = []


def check(label, ok):
    checks.append(bool(ok))
    print("  %s %s" % ("ok  " if ok else "FAIL", label))


tmp = tempfile.mkdtemp(prefix="a545_")
try:
    # ---- RC1/RC2: the shipped card
    rs = C.rules()
    check("RC1 the shipped card parses into 15 rules numbered 1..15", [r[0] for r in rs] == list(range(1, 16)))
    check("RC1b every rule has a sentence and a reason", all(s and r for _, s, r in rs))
    sh, fu = C.short(), C.full()
    check("RC2 short() carries every rule sentence", all(s in sh for _, s, _r in rs))
    check("RC2b short() carries no rule's reason", not any(r in sh for _, _s, r in rs))
    check("RC2c full() carries every sentence and every reason", all(s in fu and r in fu for _, s, r in rs))
    check("RC2d the short form fits a small model's window (%d characters, under 900)" % len(sh), 0 < len(sh) < 900)

    # ---- RC3: fit
    t, form = C.fit(len(fu))
    check("RC3 fit() gives the full form when it fits exactly", form == "full" and t == fu)
    t, form = C.fit(len(fu) - 1)
    check("RC3b one character short of the full form gives the short form, whole", form == "short" and t == sh)
    t, form = C.fit(len(sh) - 1)
    check("RC3c one character short of the short form gives nothing, and says the card exists", form == "none" and t == "")
    check("RC3d no budget ever returns a cut rule (every length 0..full tried)",
          all(C.fit(n)[0] in ("", sh, fu) for n in range(0, len(fu) + 2)))

    # ---- RC4: missing and damaged cards
    gone = os.path.join(tmp, "no_card.md")
    check("RC4 a missing card yields no rules and empty forms", C.rules(gone) == [] and C.short(gone) == "" and C.full(gone) == "")
    check("RC4b fit() on a missing card says absent", C.fit(5000, gone) == ("", "absent"))
    check("RC4c status() says UNDETERMINED for it", C.status(gone)["state"].startswith("UNDETERMINED") and C.status()["state"] == "ok")
    with open(C.CARD, encoding="utf-8") as fh:
        whole = fh.read()
    damaged = os.path.join(tmp, "lost_rule.md")
    with open(damaged, "w", encoding="utf-8") as fh:
        fh.write("\n".join(line for line in whole.splitlines() if not line.startswith("7. ")))
    check("RC4d a card that lost rule 7 is not handed on as whole", C.rules(damaged) == [] and C.short(damaged) == "")

    # ---- RC5: the PC partners
    reg = {"partners": {"a-27b": {"model": "model-a", "name": "Aye", "agreed": True},
                        "b-27b": {"model": "model-b", "name": "Bee", "agreed": True, "rules_card": False}}}
    mem = os.path.join(tmp, "mem")
    sa = P.build_system("a-27b", reg, mem_root=mem)
    check("RC5 a partner gets the card's short form by default, after the shared record and before its notes",
          sh in sa and sa.index("THE PROJECT'S SHARED RECORD") < sa.index("THE WORKING RULES") < sa.index("YOUR NOTES"))
    sb = P.build_system("b-27b", reg, mem_root=mem)
    check("RC5b a partner's recorded no turns it off, and the message says so instead of leaving a hole",
          sh not in sb and "you do not want the rules card" in sb)
    check("RC5c the prompt with the card stays inside SYSTEM_BUDGET (%d characters)" % len(sa), len(sa) <= P.SYSTEM_BUDGET)
    tight = P.working_rules(reg["partners"]["a-27b"], P.RULES_LEAVES + len(sh) - 1)
    check("RC5d with one character too little room the card is left out and one line says so",
          sh not in tight and "not shown this time" in tight)
    check("RC5e with exactly enough room it is given whole", P.working_rules(reg["partners"]["a-27b"], P.RULES_LEAVES + len(sh)) == sh)
    check("RC5f an unreadable card costs the partner nothing (empty, no error)",
          P.working_rules(reg["partners"]["a-27b"], 5000, card=gone) == "")
    P.ask("a-27b", "note this", reg, mem_root=mem, consult=lambda q, m, s: ("REMEMBER: the gate judges actions", 5, None))
    long_q = "x" * (P.CONTEXT_CHARS - P.ANSWER_RESERVE - P.MIN_SYSTEM - 10)
    squeezed = P.build_system("a-27b", reg, mem_root=mem, question_chars=len(long_q))
    check("RC5g under a long question the partner's own note is kept and the card gives way",
          "the gate judges actions" in squeezed and sh not in squeezed)

    # ---- RC6: Tetsu's doors
    persona = os.path.join(tmp, "persona.json")
    switch = os.path.join(tmp, "door.json")
    off = S.compose_system("FIXED", path=persona, with_brief=False, rules_switch=switch)
    check("RC6 with no record of his answer the card is not in his system message", sh not in off)
    with open(switch, "w", encoding="utf-8") as fh:
        json.dump({"on": True}, fh)
    check("RC6b \"on\" with no recorded answer is not honoured", not S.rules_card_on(switch)
          and sh not in S.compose_system("FIXED", path=persona, with_brief=False, rules_switch=switch))
    with open(switch, "w", encoding="utf-8") as fh:
        json.dump({"on": True, "asked_at": "2026-12-12T15:00:00Z", "answer": "YES"}, fh)
    on = S.compose_system("FIXED", path=persona, with_brief=False, with_method=True, rules_switch=switch)
    check("RC6c with his yes on record the card is there, before the method", S.rules_card_on(switch)
          and sh in on and on.index(sh) < on.index("How you work"))
    with open(switch, "w", encoding="utf-8") as fh:
        json.dump({"on": False, "asked_at": "2026-12-12T15:00:00Z", "answer": "NO"}, fh)
    check("RC6d his no on record keeps it out", not S.rules_card_on(switch)
          and sh not in S.compose_system("FIXED", path=persona, with_brief=False, rules_switch=switch))
    with open(switch, "w", encoding="utf-8") as fh:
        fh.write("{not json")
    check("RC6e an unreadable switch is off", not S.rules_card_on(switch))

    # ---- RC7: the nightly sync step
    def fake(rc, out=""):
        return lambda: types.SimpleNamespace(returncode=rc, stdout=out)
    said = []
    rc = N.sync_step(said.append, run=fake(0, "feed        ok   all UNISON\nSYNC: in step\n"))
    check("RC7 exit 0 is said as in step, in one line", rc == 0 and said == ["sync: in step"])
    said = []
    rc = N.sync_step(said.append, run=fake(1, "feed        ok            fine\nlive        OUT OF STEP   lacks 3 commit(s)\nSYNC: OUT OF STEP\n"))
    check("RC7b exit 1 names the part that is out of step and not the parts that are ok",
          rc == 1 and len(said) == 1 and "OUT OF STEP" in said[0] and "lacks 3 commit(s)" in said[0] and "fine" not in said[0])
    said = []
    rc = N.sync_step(said.append, run=fake(2, "site        UNDETERMINED  refused\nSYNC: UNDETERMINED\n"))
    check("RC7c exit 2 is UNDETERMINED", rc == 2 and said[0].startswith("sync: UNDETERMINED"))
    said = []
    rc = N.sync_step(said.append, run=fake(7, "SYNC: in step\n"))
    check("RC7d an exit code the tool does not define is UNDETERMINED, whatever it printed",
          rc is None and "UNDETERMINED" in said[0] and "in step" not in said[0].replace("UNDETERMINED", ""))

    def boom():
        raise OSError("no such tool")
    said = []
    rc = N.sync_step(said.append, run=boom)
    check("RC7e a check that cannot be run is said as UNDETERMINED and does not raise", rc is None and "UNDETERMINED" in said[0])
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("A545: %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
