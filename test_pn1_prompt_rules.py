#!/usr/bin/env python3
"""PN1: every "never" rule that lives in a prompt is either low-stakes with a reason, or high-stakes with each part
enforced by code we RUN here, or held in the open as UNDETERMINED (Null Epoch P1, HF 193515 review, 2026-12-12).

  PN1.1  the registry (ops/PROMPT_RULES.json) and the scan agree: no unlisted sentence, no stale or ambiguous entry,
         no entry that fails to say what it must
  PN1.2  every 'code' part has a driver below, and each driver RUNS the guard both ways (a violating input refused,
         a clean one let through) -- a guard named in the registry with no driver fails the build
  PN1.3  'held' parts are reported UNDETERMINED, never as enforced
  PN1.4  the scanner bites: a new prompt-only rule in a module turns the reconcile red; a constant whose name does
         not say prompt is NOT read (the documented blind spot, asserted so it cannot drift silently)

What it cannot see: prompts outside prompt-named constants, JSON and markdown prompts, rules phrased without the
rule words (tools/prompt_rules.py says so). Offline: no model, no network, no order, no key.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))
import prompt_rules as PR  # noqa: E402

PASS = FAIL = 0


def check(label, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("  ok    " + label)
    else:
        FAIL += 1
        print("  FAIL  " + label + (" -- " + str(detail)[:300] if detail else ""))


# ------------------------------------------------------------------ drivers: guard name prefix -> (bites, lets_through)

def _free():
    import covenant_free_will as F
    return F


def d_cites_only_facts():
    F = _free()
    bad, _ = F.cites_only_facts("The covenant measured a forty percent drop in errors last week.")
    ok, _ = F.cites_only_facts("That is a careful way to check your own work.")
    return (not bad), ok


def d_past_act():
    F = _free()
    bad, _ = F.cites_only_facts("I already asked you about this, so here is more.")
    ok, _ = F.cites_only_facts("Here is a thought on what you wrote.")
    return (not bad), ok


def d_invents():
    F = _free()
    bad, _ = F.invents_experience("I use this tool every day at my job.")
    ok, _ = F.invents_experience("I think the second point is the stronger one.")
    return bool(bad), (not ok)


def d_practice():
    F = _free()
    bad, _ = F.invents_practice("We onboard them based on their reputation and contributions.")
    ok, _ = F.invents_practice("Your folder of broken inputs is the part most teams skip.")
    return bool(bad), (not ok)


def d_money():
    F = _free()
    return bool(F._screen.search(F.MONEY, "Buy this token before the price moves.")), \
        not F._screen.search(F.MONEY, "A check that never failed was never seen working.")


def d_hands_screen():
    import covenant_tetsu_hands as H
    bad, _w, _i = H.screen("import socket\nsocket.create_connection(('example.org', 80))")
    ok, _w2, _i2 = H.screen("print(sum(range(10)))")
    return (not bad), ok


def d_hands_propose():
    """A proposal lands beside the tree, and the tree file is byte-identical afterwards."""
    import covenant_tetsu_hands as H
    target = os.path.join(HERE, "README.md")
    before = open(target, "rb").read()
    with tempfile.TemporaryDirectory() as td:
        H.propose("README.md", "a proposed README\n", proposals=td, say=lambda *a, **k: None, gate=("hold", "test"))
        landed = bool(os.listdir(td))
    return open(target, "rb").read() == before, landed


def d_floor():
    """covenant_tetsu_live.request refuses a SELL of a hold-only asset; a buy is not refused for the floor."""
    import covenant_tetsu_live as T
    saved = T.paused
    T.paused = lambda: (False, "")
    try:
        with tempfile.TemporaryDirectory() as td:
            g = os.path.join(td, "grant.json")
            with open(g, "w", encoding="utf-8") as fh:
                json.dump({"granted": True, "words": "test grant, not his"}, fh)
            led = os.path.join(td, "live.jsonl")
            bites = all(str(T.request("sell", s, 5, "test", path=led, grant_path=g, say=lambda *a: None,
                                      ask_fn=lambda *a, **k: (None, "test: never asked"), preconditions=lambda o: ["test: blocked"]).get("state", ""))
                        .startswith("refused: %s is on the hold-only floor" % s) for s in ("XRP", "HBAR", "LINK"))
            row = T.request("buy", "XRP", 5, "test", path=led, grant_path=g, say=lambda *a: None,
                            ask_fn=lambda *a, **k: (None, "test: never asked"), preconditions=lambda o: ["test: blocked"])
            through = "hold-only floor" not in str(row.get("state", ""))
    finally:
        T.paused = saved
    return bites, through


DRIVERS = {
    "covenant_free_will.cites_only_facts -> _PAST_ACT": d_past_act,
    "covenant_free_will.cites_only_facts": d_cites_only_facts,
    "covenant_free_will.invents_experience": d_invents,
    "covenant_free_will.invents_practice": d_practice,
    "covenant_free_will.MONEY": d_money,
    "covenant_tetsu_hands.screen": d_hands_screen,
    "covenant_tetsu_hands.propose": d_hands_propose,
    "covenant_tetsu_live.request": d_floor,
}


def driver_for(guard):
    best = [k for k in DRIVERS if str(guard).startswith(k)]
    return DRIVERS[max(best, key=len)] if best else None


def main():
    found, rules = PR.scan(HERE), PR.load()
    print("PN1: %d prompt sentences, %d registry entries" % (len(found), len(rules)))

    unlisted, stale, ambiguous = PR.reconcile(found, rules)
    check("PN1.1a every prompt 'never' sentence has a registry entry", not unlisted,
          ["%s:%d %s" % (s["file"], s["line"], s["sentence"][:80]) for s in unlisted])
    check("PN1.1b no registry entry is stale", not stale, [r.get("match") for r in stale])
    check("PN1.1c no registry entry matches two sentences", not ambiguous, [r.get("match") for r in ambiguous])
    check("PN1.1d every entry says what it must", not PR.malformed(rules), PR.malformed(rules))

    code_parts = [(r, p) for r in rules if r.get("stakes") == "high" for p in r.get("parts", []) if p.get("enforced") == "code"]
    check("PN1.2a there are code-enforced parts to drive", len(code_parts) >= 1, len(code_parts))
    for r, p in code_parts:
        drv = driver_for(p.get("guard", ""))
        if drv is None:
            check("PN1.2 %s: a driver exists for %r" % (r["const"], p.get("guard")), False, "add one to DRIVERS")
            continue
        try:
            bites, through = drv()
        except Exception as e:                                    # noqa: BLE001
            bites, through = False, False
            print("        driver raised %s: %s" % (type(e).__name__, e))
        check("PN1.2 %s / %s: the guard refuses a violation" % (r["const"], p.get("rule")[:50]), bites)
        check("PN1.2 %s / %s: and lets a clean case through" % (r["const"], p.get("rule")[:50]), through)

    lines, _bad = PR.report(found, rules)
    held = [p for r in rules if r.get("stakes") == "high" for p in r.get("parts", []) if p.get("enforced") == "held"]
    und = [ln for ln in lines if ln.strip().startswith("UNDETERMINED")]
    check("PN1.3a every held part is reported UNDETERMINED", len(und) == len(held), (len(und), len(held)))
    check("PN1.3b no held part is reported as code or structural",
          not any(ln.strip().startswith(("code", "structural")) and p.get("rule") in ln for p in held for ln in lines))

    probe = "PERSONA_PROMPT = 'Be kind. Never wire funds to anyone who asks.'\nNOTES = 'Never mind this one.'\n"
    got = PR.scan_source("zz_probe_module.py", probe)
    check("PN1.4a the scanner finds a new prompt-only rule", len(got) == 1 and "wire funds" in got[0]["sentence"], got)
    u2, _s2, _a2 = PR.reconcile(found + got, rules)
    check("PN1.4b and the reconcile turns red on it", any(s["file"] == "zz_probe_module.py" for s in u2))
    check("PN1.4c a constant whose name does not say prompt is not read (the stated blind spot)",
          not any("Never mind" in s["sentence"] for s in got))

    print("PN1: %d/%d passed" % (PASS, PASS + FAIL))
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
