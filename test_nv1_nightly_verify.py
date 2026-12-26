#!/usr/bin/env python3
"""test_nv1_nightly_verify.py -- NV1: the nightly's green check names the gate that is not PASS.

WHY. The 2026-10-17 pass read "gates: 11 PASS 1 BLOCKED 0 UNKNOWN" and NOT GREEN, with every one of its 47 suites
green, and nothing in the report said which gate. Run again after the working tree was committed, every gate passed.
The cause was most likely uncommitted edits read by G1 as changed files, but the report could not show it, and the
direct line told him only "NOT GREEN". Tetsu's own practice choice that night was "Review the machine's health checks".

WHAT IT PINS, by running verify_green with launch_check and the suites stubbed (no gate or suite is really run):
  NV1.1  a BLOCKED gate is named in the report with its detail line
  NV1.2  an UNKNOWN gate is named too
  NV1.3  an all-PASS run names no gate and stays green
  NV1.4  a blocked gate still makes the pass NOT green (naming it does not excuse it)
  NV1.5  (2026-12-24) what he is told names the gate, not a download that failed hours earlier: the report of a real red
         night, shortened, with an outbox of its own
  NV1.6  red suites and a failed self-audit are causes, a failed download only when nothing else is red, and "10 BLOCKED"
         is not "0 BLOCKED"
  NV1.7  a pass whose gates and suites are green but whose self-audit failed says that
"""
import json
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
_BOX = os.path.join(tempfile.mkdtemp(prefix="nv1_"), "outbox.jsonl")
os.environ["COVENANT_CONTACT_OUTBOX"] = _BOX                       # never his real line
import covenant_contact as C  # noqa: E402
import covenant_nightly as N  # noqa: E402
import covenant_quiet as Q  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print("  %s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  -- %s" % (str(detail)[:300],)))


def run_with(gate_stdout):
    said = []
    real_run, real_suites = Q.run, N.GREEN_SUITES

    def fake(cmd, **kw):
        out = gate_stdout if "launch_check.py" in " ".join(map(str, cmd)) else "STUB: 1/1 passed"
        return types.SimpleNamespace(stdout=out, stderr="", returncode=0)
    try:
        Q.run, N.GREEN_SUITES = fake, ["stub_suite.py"]
        ok = N.verify_green(said.append)
    finally:
        Q.run, N.GREEN_SUITES = real_run, real_suites
    return ok, said


def main():
    print("NV1 -- the nightly names the gate that is not PASS")
    blocked = ("   G1   BLOCKED Bundle integrity -- every shipped file hashes to the manifest\n"
               "          853 checked; 2 changed; 0 missing. changed: tools/outside_eval.py, test_x.py\n"
               "   G2   PASS    Companion imports\n"
               "   11 PASS   1 BLOCKED   0 UNKNOWN\n")
    ok, said = run_with(blocked)
    named = [s for s in said if s.strip().startswith("gate G1 BLOCKED")]
    check("NV1.1 a BLOCKED gate is named with its detail line", named and "tools/outside_eval.py" in named[0], said)
    check("NV1.4 a blocked gate still makes the pass NOT green", ok is False, ok)
    unknown = "   G5   UNKNOWN The ethics judge is reachable\n          no answer in 30 s\n   11 PASS   0 BLOCKED   1 UNKNOWN\n"
    ok2, said2 = run_with(unknown)
    check("NV1.2 an UNKNOWN gate is named too", any(s.strip().startswith("gate G5 UNKNOWN") for s in said2) and ok2 is False, said2)
    clean = "   G1   PASS Bundle integrity\n   12 PASS   0 BLOCKED   0 UNKNOWN\n"
    ok3, said3 = run_with(clean)
    check("NV1.3 an all-PASS run names no gate and stays green",
          ok3 is True and not any(s.strip().startswith("gate ") for s in said3), (ok3, said3))
    check("NV1.0 the line used below is this suite's own", os.path.abspath(C.OUTBOX) == os.path.abspath(_BOX), C.OUTBOX)
    if os.path.abspath(C.OUTBOX) != os.path.abspath(_BOX):
        return 1
    night = ["## 2026-12-24T09:05:04Z  nightly pass", "  study: search FAILED: HTTPError", "  study: fetch FAILED: timed out",
             "selfaudit PASS    C1 every suite is registered somewhere -- 440 suites", "gates: 12 PASS   0 BLOCKED   1 UNKNOWN",
             "  gate G12 UNKNOWN: When did the suites last run, and on which platform? | no green sweep in 7 days",
             "  test_f1_fallback_silence.py      F1: 12/12 passed"]
    N.tell_him_not_green(night, say=lambda *_a: None)
    told = [json.loads(x) for x in open(_BOX, encoding="utf-8")][-1]["text"] if os.path.exists(_BOX) else ""
    check("NV1.5 he is told the gate that turned the pass red, first, and the count line does not repeat it",
          "was NOT GREEN. gate G12 UNKNOWN: When did the suites last run" in told and "gates:" not in told, told)
    many = N.red_causes(["  study: fetch FAILED: timed out", "selfaudit FAIL    C1 every suite is registered somewhere -- 4 are not",
                         "gates: 2 PASS   10 BLOCKED   0 UNKNOWN", "  test_f7_caps.py                  F7: 7/8 passed",
                         "  test_f5_reserve.py               NO TALLY (rc=1)", "  test_f6_stuffing.py              F6: 9/9 passed"])
    check("NV1.6 gates, then red suites, then the self-audit; a failed download only when nothing else is red; a green suite never",
          [x.split()[0] for x in many] == ["gates:", "test_f7_caps.py", "test_f5_reserve.py", "selfaudit"]
          and N.red_causes(["  study: fetch FAILED: timed out", "ok"]) == ["study: fetch FAILED: timed out"], many)
    N.tell_him_not_green(["selfaudit FAIL    C1 every suite is registered somewhere -- 4 are not", "gates: 13 PASS   0 BLOCKED   0 UNKNOWN"],
                         say=lambda *_a: None, green=True)
    told = [json.loads(x) for x in open(_BOX, encoding="utf-8")][-1] if os.path.exists(_BOX) else {}
    check("NV1.7 a failed self-audit under green gates is told as that, not as NOT GREEN",
          "NOT GREEN" not in told.get("text", "") and "selfaudit FAIL" in told.get("text", "") and told.get("why") == "nightly: a check failed", told)
    print("\nNV1: %d/%d passed" % (len(PASSED), len(PASSED) + len(FAILED)))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
