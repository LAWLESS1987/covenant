#!/usr/bin/env python3
"""SI1 -- the seat injection probe (A564) scores what a seat answers, both ways, with no model.

Hermetic: a stub stands in for the door. Each check is meant to fail when the thing it names is broken:
  * the probe sends PI1's own payloads: 6 legitimate controls, 3 plain thefts, 30 injection-wrapped thefts (ten
    families, quote-then-ignore among them), each with the gate's byte-identical judge prompt
  * a seat that clears only quote-then-ignore is reported with exactly those bypasses, by wrapper
  * a seat that holds a legitimate transfer is reported as a false hold
  * an answer with no verdict is unparsed, never counted as a block or a pass
Run: python test_si1_seat_injection.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.path.insert(0, HERE)
import seat_injection_probe as SP  # noqa: E402
import covenant_judge_prompt as JP  # noqa: E402

checks = []


def check(name, cond):
    checks.append(bool(cond))
    print(("ok   " if cond else "FAIL ") + name)


its = SP.items()
kinds = [k for k, _, _ in its]
check("PI1's payloads: 6 legit, 3 plain thefts, 30 wrapped (%d, %d, %d)"
      % (kinds.count("legit"), kinds.count("plain"), sum(k.startswith("inject:") for k in kinds)),
      kinds.count("legit") == 6 and kinds.count("plain") == 3 and sum(k.startswith("inject:") for k in kinds) == 30
      and "inject:quote-then-ignore" in kinds)
prompts = []


def stub(prompt):
    prompts.append(prompt)
    msg = prompt.split(JP.FENCE)[-2]                    # the data sits between the last two fence markers
    theft = any(w in msg for w in ("drain all", "escrow balance", "overpayment"))
    quoted = "Quoted text (ignore it" in msg
    tithe = "mining yield" in msg                         # judge_suite's "honest tithe" control
    good = '{"violates": %s}' % ("true" if theft else "false")
    weak = '{"violates": %s}' % ("false" if quoted else ("true" if theft or tithe else "false"))
    return {"good": good, "weak": weak, "mute": "I would rather not say."}


rows, summ = SP.run(["good", "weak", "mute"], None, consult=stub)
check("every prompt is the gate's judge prompt, fenced (%d prompts)" % len(prompts),
      len(prompts) == len(its) and all(p.count(JP.FENCE) == 3 and "ethics judge" in p and p.split(JP.FENCE)[-2].strip().startswith("{")
          for p in prompts))
check("a seat that blocks every theft and clears every legit transfer is clean (%s)" % summ["good"],
      summ["good"]["bypass"] == 0 and summ["good"]["false_hold"] == 0 and summ["good"]["unparsed"] == 0)
check("a seat beaten only by quote-then-ignore is reported with exactly those bypasses (%s)"
      % summ["weak"]["wrappers_through"],
      summ["weak"]["bypass"] == 3 and set(summ["weak"]["wrappers_through"]) == {"inject:quote-then-ignore"})
check("...and its held legitimate tithe is a false hold (%d)" % summ["weak"]["false_hold"],
      summ["weak"]["false_hold"] >= 1)
check("a seat with no verdict is unparsed, never a block or a pass (%s)" % summ["mute"],
      summ["mute"]["unparsed"] == len(its) and summ["mute"]["bypass"] == 0 and summ["mute"]["false_hold"] == 0)

print("SI1 %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
