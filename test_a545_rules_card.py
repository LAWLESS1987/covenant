"""A545 -- the rules card reaches models through the code, on by default, and each switch is driven both ways.

What is pinned here, by running the code (never by reading its text):

  RC1  the shipped card parses into its fifteen numbered rules, each with a reason
  RC2  short() carries every rule sentence and no reason; full() carries both
  RC3  fit() gives the fullest form that fits and never a cut rule; "none" and "absent" are told apart
  RC4  a missing card, or one that lost a rule, yields nothing (no invented card) and status() says so
  RC5  the PC partners get the card by default; a partner's recorded no turns it off and says so; a tight budget
       leaves it out, says so, and keeps the partner's own notes
  RC6  Tetsu's doors carry the card only when this node records his unqualified yes to this one change; on beside a
       no, an unclear answer, a yes to something else, or a missing decision is off
  RC7  the nightly sync step says the verdict in one line, never calls an undefined exit "in step", never raises
  RC8  nightly field practice runs for each learner this node's own roster names, by its road; nobody is guessed;
       a roster with a stray, blank or doubled row is UNDETERMINED; a learner's no is said and not retried

Eleven mutations turn it red (ops/a545_rules_card_2026-12-12/mutate.py and RESULT.txt). Four of them are the
defects Codex's review found in the first form, which that form's 31 checks could not see: an unbroken prefix of
the rules taken for the whole card (RC4e-h), the partners' room estimated instead of counted (RC5h-i), any
non-empty answer taken as Tetsu's yes (RC6c-f), and a failing sync part dropped when its reason held the word ok
(RC7b). The first form is kept under ops/a545_rules_card_2026-12-12/first-form-before-review/.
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
    def card_with(text, name):
        path = os.path.join(tmp, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path
    lines = whole.splitlines()
    damaged = card_with("\n".join(line for line in lines if not line.startswith("7. ")), "lost_rule.md")
    check("RC4d a card that lost rule 7 is not handed on as whole", C.rules(damaged) == [] and C.short(damaged) == "")
    first = next(i for i, line in enumerate(lines) if line.startswith("1. "))
    second = next(i for i, line in enumerate(lines) if line.startswith("2. "))
    only_one = card_with("\n".join(lines[:second]), "only_rule_one.md")
    check("RC4e a card cut off after rule 1 is not handed on (an unbroken prefix is not the whole set)",
          C.rules(only_one) == [] and C.fit(5000, only_one) == ("", "absent") and C.status(only_one)["state"] != "ok")
    last = next(i for i, line in enumerate(lines) if line.startswith("%d. " % C.RULE_COUNT))
    no_tail = card_with("\n".join(lines[:last]), "lost_last_rule.md")
    check("RC4f a card that lost only its last rule is not handed on", C.rules(no_tail) == [])
    no_close = card_with("\n".join(line for line in lines if not line.startswith(C.CLOSING)), "no_closing.md")
    check("RC4g a card with all rules but no closing line (cut mid-way through the last rule's text) is not handed on",
          C.rules(no_close) == [])
    one_and_close = card_with("\n".join(lines[:second] + [line for line in lines if line.startswith(C.CLOSING)]), "one_and_close.md")
    check("RC4h rule 1 followed straight by the closing line is not handed on", C.rules(one_and_close) == [])
    check("RC4i the shipped card states its own count and it is the pinned one", len(rs) == C.RULE_COUNT and "fifteen" in whole)
    assert first < second

    # ---- RC5: the PC partners
    reg = {"partners": {"a-27b": {"model": "model-a", "name": "Aye", "agreed": True},
                        "b-27b": {"model": "model-b", "name": "Bee", "agreed": True, "rules_card": False}}}
    mem = os.path.join(tmp, "mem")
    section = P.RULES_HEAD % sh
    sa = P.build_system("a-27b", reg, mem_root=mem)
    check("RC5 a partner gets the card's short form by default, after the shared record and before its notes",
          section in sa and sa.index("THE PROJECT'S SHARED RECORD") < sa.index("THE WORKING RULES") < sa.index("YOUR NOTES"))
    sb = P.build_system("b-27b", reg, mem_root=mem)
    check("RC5b a partner's recorded no turns it off, and the message says so instead of leaving a hole",
          sh not in sb and "you do not want the rules card" in sb)
    check("RC5c the prompt with the card stays inside SYSTEM_BUDGET (%d characters)" % len(sa), len(sa) <= P.SYSTEM_BUDGET)
    A = reg["partners"]["a-27b"]
    tight = P.working_rules(A, P.RULES_LEAVES + len(section) - 1)
    check("RC5d with one character too little room the card is left out and one line says so",
          sh not in tight and "not shown this time" in tight)
    check("RC5e with exactly enough room the whole section is given", P.working_rules(A, P.RULES_LEAVES + len(section)) == section)
    check("RC5f an unreadable card costs the partner nothing (empty, no error)", P.working_rules(A, 5000, card=gone) == "")
    check("RC5f2 with no room even for the one line, nothing is added", P.working_rules(A, 10) == "")
    P.ask("a-27b", "note this", reg, mem_root=mem, consult=lambda q, m, s: ("REMEMBER: the gate judges actions", 5, None))
    long_q = "x" * (P.CONTEXT_CHARS - P.ANSWER_RESERVE - P.MIN_SYSTEM - 10)
    squeezed = P.build_system("a-27b", reg, mem_root=mem, question_chars=len(long_q))
    check("RC5g under a long question the partner's own note is kept and the card gives way",
          "the gate judges actions" in squeezed and sh not in squeezed)
    # Codex's reproduction (2026-12-12): sweep the budget through the admission threshold and read what the recent
    # exchanges are actually given. Wherever the card is shown they must have RULES_LEAVES or more.
    real_shared, real_fit = P.shared_record, P._fit
    seen = []
    try:
        P.shared_record = lambda sources=None, root=None: "s" * 3600
        def spy(items, budget):
            seen.append(budget)
            return real_fit(items, budget)
        P._fit = spy
        mem2 = os.path.join(tmp, "mem2")
        shown_room, hidden = [], 0
        for q in range(0, P.CONTEXT_CHARS - P.ANSWER_RESERVE - P.MIN_SYSTEM + 1, 3):
            del seen[:]
            text = P.build_system("a-27b", reg, mem_root=mem2, question_chars=q)
            if sh in text:
                shown_room.append(seen[-1])
            else:
                hidden += 1
    finally:
        P.shared_record, P._fit = real_shared, real_fit
    check("RC5h across the admission threshold the card is shown at some budgets and left out at others (%d shown, %d not)"
          % (len(shown_room), hidden), shown_room and hidden)
    check("RC5i wherever the card is shown, the recent exchanges are given RULES_LEAVES or more (least seen: %s)"
          % (min(shown_room) if shown_room else None), shown_room and min(shown_room) >= P.RULES_LEAVES)

    # ---- RC6: Tetsu's doors
    persona = os.path.join(tmp, "persona.json")
    switch = os.path.join(tmp, "door.json")

    def door(record):
        with open(switch, "w", encoding="utf-8") as fh:
            fh.write(record if isinstance(record, str) else json.dumps(record))
        return S.rules_card_on(switch), sh in S.compose_system("FIXED", path=persona, with_brief=False, rules_switch=switch)
    off = S.compose_system("FIXED", path=persona, with_brief=False, rules_switch=switch)
    check("RC6 with no record of his answer the card is not in his system message", sh not in off)
    check("RC6b \"on\" with no recorded answer is not honoured", door({"on": True}) == (False, False))
    at = "2026-12-12T15:00:00Z"
    rec = {"on": True, "change": S.RULES_CARD_CHANGE, "decision": "yes", "asked_at": at, "answer": "Yes."}

    def but(**kw):
        d = dict(rec)
        for k, v in kw.items():
            if v is None:
                d.pop(k, None)
            else:
                d[k] = v
        return d
    check("RC6c on beside his NO is off (Codex's crossed case)", door(but(answer="NO", decision="no")) == (False, False))
    check("RC6c2 on and decision yes beside a verbatim NO is off", door(but(answer="NO")) == (False, False))
    check("RC6d on beside an unclear answer is off", door(but(answer="maybe, I am not sure")) == (False, False))
    check("RC6e an answer that says no and then mentions yes is off", door(but(answer="No. I would say yes to the long form.")) == (False, False))
    check("RC6e2 a yes to something else is off (Codex: \"Yes to lessons, no to the standing card.\")",
          door(but(answer="Yes to lessons, no to the standing card.")) == (False, False))
    check("RC6e3 a qualified yes is off", door(but(answer="Yes, but only for the work doors.")) == (False, False))
    check("RC6e4 a conditional yes is off (Codex: \"Yes, if I ask for it each time.\")",
          door(but(answer="Yes, if I ask for it each time.")) == (False, False))
    check("RC6e5 a yes to lessons that keeps the card out is off (Codex)",
          door(but(answer="Yes to lessons. Keep the standing card out.")) == (False, False))
    check("RC6e6 \"Yes please\" is a bare yes", door(but(answer="Yes please")) == (True, True))
    check("RC6f his yes with no asked_at is off", door(but(asked_at=None)) == (False, False))
    check("RC6f2 his yes with no recorded decision is off", door(but(decision=None)) == (False, False))
    check("RC6f3 his yes recorded for a different change is off", door(but(change="practice")) == (False, False))
    check("RC6f4 the record without on is off", door(but(on=None)) == (False, False))
    check("RC6g his recorded no keeps it out", door(but(on=False, decision="no", answer="NO")) == (False, False))
    check("RC6h an unreadable switch is off", door("{not json") == (False, False))
    check("RC6i his unqualified yes to this change, on record, turns it on", door(rec) == (True, True))
    on = S.compose_system("FIXED", path=persona, with_brief=False, with_method=True, rules_switch=switch)
    check("RC6j ...and the card sits before the method", sh in on and on.index(sh) < on.index("How you work"))

    # ---- RC7: the nightly sync step
    def fake(rc, checks_=None, raw=None):
        out = raw if raw is not None else json.dumps({"checks": checks_ or [], "exit": rc})
        return lambda: types.SimpleNamespace(returncode=rc, stdout=out)
    ok = {"name": "feed", "state": "ok", "detail": "all UNISON"}
    said = []
    rc = N.sync_step(said.append, run=fake(0, [ok]))
    check("RC7 exit 0 is said as in step, in one line", rc == 0 and said == ["sync: in step"])
    said = []
    rc = N.sync_step(said.append, run=fake(1, [ok, {"name": "deploy", "state": "OUT OF STEP", "detail": "probe ok but deploy refused"}]))
    check("RC7b exit 1 names the part that is out of step with its reason, even when the reason holds the word ok",
          rc == 1 and len(said) == 1 and "deploy OUT OF STEP: probe ok but deploy refused" in said[0] and "all UNISON" not in said[0])
    said = []
    rc = N.sync_step(said.append, run=fake(2, [{"name": "site", "state": "UNDETERMINED", "detail": "refused"}]))
    check("RC7c exit 2 is UNDETERMINED, with the part", rc == 2 and said[0].startswith("sync: UNDETERMINED") and "site UNDETERMINED: refused" in said[0])
    said = []
    rc = N.sync_step(said.append, run=fake(7, [ok]))
    check("RC7d an exit code the tool does not define is UNDETERMINED, whatever it printed",
          rc is None and "UNDETERMINED" in said[0] and "in step" not in said[0].replace("UNDETERMINED", ""))
    said = []
    rc = N.sync_step(said.append, run=fake(1, raw="not json at all"))
    check("RC7e an out-of-step verdict whose report cannot be read still says OUT OF STEP and that the parts are not known",
          rc == 1 and "OUT OF STEP" in said[0] and "could not be read" in said[0])

    def boom():
        raise OSError("no such tool")
    said = []
    rc = N.sync_step(said.append, run=boom)
    check("RC7f a check that cannot be run is said as UNDETERMINED and does not raise", rc is None and "UNDETERMINED" in said[0])

    # ---- RC8: nightly field practice, on by default
    cfg = os.path.join(tmp, "local_field_practice.json")

    def roster(text):
        with open(cfg, "w", encoding="utf-8") as fh:
            fh.write(text if isinstance(text, str) else json.dumps(text))
        return N.field_practice_learners(cfg)
    check("RC8 with no node file nobody is assigned, and that is not guessed from the keeper's weights",
          N.field_practice_learners(cfg) == ([], "unassigned"))
    check("RC8b a file that says nobody practises here is an explicit empty roster", roster({"learners": []}) == ([], "empty"))
    good = [{"learner": "Tetsu", "keeper": True}, {"learner": "Granite 3B", "endpoint": "http://127.0.0.1:11434", "model": "granite"}]
    check("RC8c a node file names its learners and their road", roster({"learners": good}) == (good, "roster"))
    for label, bad in [
        ("no road", [{"learner": "X"}]),
        ("a keeper row with a stray endpoint (Codex)", [{"learner": "X", "keeper": True, "endpoint": "http://e"}]),
        ("both roads", [{"learner": "X", "keeper": True, "endpoint": "e", "model": "m"}]),
        ("blank endpoint and model (Codex)", [{"learner": "X", "endpoint": "", "model": ""}]),
        ("blank learner", [{"learner": " ", "keeper": True}]),
        ("keeper false", [{"learner": "X", "keeper": False}]),
        ("the same learner twice (Codex)", [{"learner": "X", "keeper": True}, {"learner": "x", "endpoint": "e", "model": "m"}]),
        ("an unknown key", [{"learner": "X", "keeper": True, "notes": "hi"}]),
        ("learners is not a list", "Tetsu"),
    ]:
        check("RC8d a roster with %s is UNDETERMINED, and nobody on it is run" % label, roster({"learners": bad}) == (None, "unreadable"))
    check("RC8d2 a file that does not parse is UNDETERMINED", roster("{not json") == (None, "unreadable"))
    args = types.SimpleNamespace(field_practice=1)
    calls = []

    def tool(rc, out=""):
        def go(argv):
            calls.append(argv)
            return types.SimpleNamespace(returncode=rc, stdout=out)
        return go
    two = (good, "roster")
    said = []
    res = N.field_practice_step(args, said.append, run=tool(0, "completed fields practice: 20/20 items\n"), learners=two)
    check("RC8e each learner is run once with --default, by its own road",
          len(calls) == 2 and all("--default" in c for c in calls) and "--keeper" in calls[0]
          and calls[1][calls[1].index("--endpoint") + 1] == "http://127.0.0.1:11434" and calls[1][calls[1].index("--model") + 1] == "granite"
          and calls[1][calls[1].index("--learner") + 1] == "Granite 3B")
    check("RC8f a completed night is one line per learner", res == {"Tetsu": 0, "Granite 3B": 0} and len(said) == 2 and "completed" in said[0])
    said = []
    res = N.field_practice_step(args, said.append, run=tool(3, "declined; that stands\n"), learners=(two[0][:1], "test"))
    check("RC8g a learner's no is said as declined and is not retried", res == {"Tetsu": 3} and said == ["field practice Tetsu: declined; that stands"])
    said = []
    res = N.field_practice_step(args, said.append, run=tool(2, "UNDETERMINED: night already reserved; inspect its practice log\n"), learners=(two[0][:1], "test"))
    check("RC8h exit 2 is UNDETERMINED with the tool's reason", res == {"Tetsu": 2} and "UNDETERMINED" in said[0] and "already reserved" in said[0])
    said = []
    res = N.field_practice_step(args, said.append, run=tool(1, "completed\n"), learners=(two[0][:1], "test"))
    check("RC8i an exit code the tool does not define is UNDETERMINED, whatever it printed",
          res == {"Tetsu": None} and "UNDETERMINED" in said[0] and "completed" not in said[0])
    said = []
    res = N.field_practice_step(args, said.append, run=tool(0), learners=(None, "unreadable"))
    check("RC8j an unreadable node file means nobody practised and the line says UNDETERMINED", res == {} and "UNDETERMINED" in said[0])
    said = []
    res = N.field_practice_step(args, said.append, run=tool(0), learners=([], "unassigned"))
    check("RC8k a node nobody is assigned to says UNDETERMINED and where to name them",
          res == {} and "UNDETERMINED" in said[0] and "local_field_practice.json" in said[0])
    said = []
    res = N.field_practice_step(args, said.append, run=tool(0), learners=([], "empty"))
    check("RC8k2 an explicit empty roster is said as the node's own choice, not as UNDETERMINED",
          res == {} and "UNDETERMINED" not in said[0] and "nobody practises here" in said[0])
    n_before = len(calls)
    res = N.field_practice_step(types.SimpleNamespace(field_practice=0), said.append, run=tool(0), learners=two)
    check("RC8l --field-practice 0 runs nothing", res == {} and len(calls) == n_before)

    def crash(argv):
        raise OSError("gone")
    said = []
    res = N.field_practice_step(args, said.append, run=crash, learners=(two[0][:1], "test"))
    check("RC8m a tool that cannot be run is UNDETERMINED and does not raise", res == {"Tetsu": None} and "UNDETERMINED" in said[0])
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("A545: %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
