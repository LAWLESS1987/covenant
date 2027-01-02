#!/usr/bin/env python3
"""test_p25_sweep_red.py -- the self-heal loop can finally SEE green.

WHERE THIS CAME FROM. The operator, 2026-09-17: "Supposed to stay green and
self heal with the swarms of students working together to preserve token count.
This should be farther ahead."

He was right, and the gap was exact. covenant_highway.py had nine detectors and
nine remedies, every one of them watching INFRASTRUCTURE -- a node, a log, a
hash, the watchdog. Not one watched the sweep's verdict, the single signal that
defines whether this repository is green. So the sweep read FAIL at 11:48 and
FAIL again at 12:38, two suites measured nothing, and the loop noticed nothing,
because every remedy it owned was correctly reporting healthy.

The cause that day was a node dying at boot on an ACL check -- and this file
ALREADY HAD remedy_restart_nodes. It was never told.

WHAT THIS SUITE PINS.
  D*  the detector reads the MEASUREMENT, finds it by CONTENT not by filename,
      takes the newest, and says UNKNOWN when it cannot tell (rule 9).
  R*  the remedy is targeted, refuses what is not its business, and reports
      failure honestly instead of retrying red into green.
  S*  THE LINE. It may restart the world; it may never edit a check, and it may
      never overwrite G12's evidence of when the suites last ran.

Behavioural throughout: every check drives the real functions on real files in
a temp directory. Nothing here greps source text -- that is A65's defect, where
35 of 36 guards were fake because they read the code instead of running it.

Pure: no network, no node, no database.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import covenant_highway as H                                    # noqa: E402

results = []


def check(label, ok, detail=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", label,
                        "" if ok else "  -- " + str(detail)[:300]), flush=True)


SWEEP_TEMPLATE = """\
==========================================================================
  VERDICT
==========================================================================
  suites run          120
  checks passed       3160
  checks failed       %(failed)d
  suites not clean    %(n)d%(arrow)s
  gates               PASS

  RESULT: %(verdict)s. %(tail)s
"""


def retry_pair(name):
    """A measured --only run as written by covenant_one, beside its machine-readable result."""
    text = ("#  scope: PARTIAL -- --only 1 suite(s); not the sweep, and its verdict speaks for them alone\n"
            "  suites run          1\n  checks passed       3\n  checks failed       0\n"
            "  suites not clean    0\n  suites unmeasured   0\n  ran, measured 0     0\n"
            "  RESULT: PASS. Everything this runner names was measured and correct.\n")
    raw = dict(schema="covenant-one-results-v1", mode=dict(only=[name], repeat=1, quick=False, ci=False),
               suites=[dict(suite=name, state="ok", passed=3, failed=0, returncode=0,
                            invalid_count=False, uncounted_pass=False)],
               totals=dict(checks_passed=3, checks_failed=0, suites_not_clean=0, suites_unmeasured=0),
               measured_nothing=[], interrupted=False, gates=0, exit_code=0, in_place=[])
    return text, raw


def write_sweep(d, name, verdict="FAIL", unclean=(), failed=0, age_s=0):
    n = len(unclean)
    arrow = ("  -> " + ", ".join(unclean)) if unclean else ""
    txt = SWEEP_TEMPLATE % {"verdict": verdict, "n": n, "arrow": arrow,
                            "failed": failed,
                            "tail": "Something is wrong and it is named above."
                                    if verdict == "FAIL" else
                                    "Everything this runner names was measured and correct."}
    p = os.path.join(d, name)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(txt)
    if age_s:
        old = time.time() - age_s
        os.utime(p, (old, old))
    return p


def main():
    print("P25 -- the highway can see the sweep's verdict\n")
    tmp = tempfile.mkdtemp(prefix="p25_")
    real_here = H.HERE
    try:
        H.HERE = tmp

        # ---- D: the detector reads the measurement -------------------------
        r = H.detect_sweep_red()
        check("P25.D1 with NO sweep artifact the answer is UNKNOWN, not "
              "ABSENT -- an unread verdict is not a passing one (rule 9)",
              r["state"] == H.UNKNOWN, r)

        write_sweep(tmp, "ONE_SWEEP.txt", "FAIL",
                    unclean=["test_a.py", "test_b.py"])
        r = H.detect_sweep_red()
        check("P25.D2 a FAILING sweep is PRESENT -- the thing that was "
              "invisible to this loop all along",
              r["state"] == H.PRESENT and r["measured"]["verdict"] == "FAIL", r)
        check("P25.D3 and it names the suites that measured nothing",
              r["measured"]["unclean"] == ["test_a.py", "test_b.py"],
              r["measured"])

        write_sweep(tmp, "ONE_SWEEP.txt", "PASS")
        r = H.detect_sweep_red()
        check("P25.D4 a PASSING sweep is ABSENT -- the detector is driven BOTH "
              "ways, so a green here has been observed and not assumed",
              r["state"] == H.ABSENT, r)

        # Discovery by CONTENT, not by a filename list (rule 2).
        os.remove(os.path.join(tmp, "ONE_SWEEP.txt"))
        with open(os.path.join(tmp, "notes.txt"), "w", encoding="utf-8") as fh:
            fh.write("RESULT: PASS. but this is prose, it has no suite count\n")
        r = H.detect_sweep_red()
        check("P25.D5 a .txt that merely CONTAINS 'RESULT:' is not a sweep -- "
              "prose about data is not data (rule 1)",
              r["state"] == H.UNKNOWN, r)

        # A file the hardcoded list could never have known about.
        write_sweep(tmp, "SWEEP_INVENTED_TOMORROW.txt", "FAIL",
                    unclean=["test_z.py"])
        r = H.detect_sweep_red()
        check("P25.D6 an artifact whose NAME nobody wrote down is still found, "
              "because the filter is content -- the file added after the list "
              "was written is the one a freshness check exists to catch",
              r["state"] == H.PRESENT and r["measured"]["unclean"] == ["test_z.py"],
              r["measured"])

        write_sweep(tmp, "OLD_SWEEP.txt", "PASS", age_s=90000)
        r = H.detect_sweep_red()
        check("P25.D7 the NEWEST artifact decides -- a stale green cannot "
              "outvote a fresh red",
              r["state"] == H.PRESENT, r["measured"])

        # A573: a red whose cause is a check run IN the folder names it, and the re-run remedy says it cannot reach it.
        p = write_sweep(tmp, "IN_PLACE_RED.txt", "FAIL")
        with open(p, encoding="utf-8") as fh:
            body = fh.read()
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(body.replace("  gates  ", "  folder integrity    a.py=ok, verify_bundle.py=FAIL rc=1, c.py=ABSENT\n  gates  "))
        r = H.detect_sweep_red()
        ran, why = H.remedy_rerun_unclean(r["measured"], dry_run=True)
        check("P25.D7b an in-place failure is named, and the suite re-run declines naming it",
              r["state"] == H.PRESENT and r["measured"].get("in_place_unclean") == ["verify_bundle.py"]
              and ran is False and "verify_bundle.py" in why, (r["measured"], ran, why))
        os.remove(p)

        # P25.D8 -- A REAL REGRESSION, 2026-09-18. The content filter asked only
        # whether "RESULT:" and "suites run" appeared. A
        # `covenant_one.py --check` transcript carries both and ends
        # `RESULT: INCOMPLETE` -- gates only, no sweep, no tally. Running the
        # gates for convenience therefore wrote the NEWEST matching file, D7's
        # rule preferred it, the verdict regex could not read it, and the one
        # detector that watches whether the sweep is green went UNKNOWN with a
        # perfectly good ONE_SWEEP.txt sitting beside it. The blinding lasted
        # about an hour and was found by asking why the system was failing.
        for n in ("ONE_SWEEP.txt", "SWEEP_INVENTED_TOMORROW.txt", "OLD_SWEEP.txt",
                  "notes.txt"):
            try:
                os.remove(os.path.join(tmp, n))
            except OSError:
                pass
        write_sweep(tmp, "ONE_SWEEP.txt", "FAIL", unclean=["test_a126.py"], failed=2)
        with open(os.path.join(tmp, "ONE_CHECK.txt"), "w", encoding="utf-8") as fh:
            fh.write("  suites run          0\n"
                     "  RESULT: INCOMPLETE. Nothing failed; something was not measured.\n")
        os.utime(os.path.join(tmp, "ONE_CHECK.txt"), None)   # the NEWEST file
        r = H.detect_sweep_red()
        check("P25.D8 a --check transcript (RESULT: INCOMPLETE) is NOT a sweep "
              "verdict, even though it is newest and contains both trigger "
              "phrases -- the real red is still read",
              r["state"] == H.PRESENT
              and r["measured"].get("artifact") == "ONE_SWEEP.txt"
              and r["measured"].get("unclean") == ["test_a126.py"],
              r["measured"])

        os.remove(os.path.join(tmp, "ONE_SWEEP.txt"))
        r = H.detect_sweep_red()
        check("P25.D8b ...and with ONLY a verdictless transcript the answer is "
              "UNKNOWN that NAMES what it skipped, never ABSENT",
              r["state"] == H.UNKNOWN
              and "ONE_CHECK.txt" in (r["measured"].get("skipped_no_verdict") or []),
              r["measured"])

        # P25.D9 (2026-09-26): a `covenant_one.py --only` run wrote ONE_RUN.txt with a 5-suite FAIL, newer
        # than the last full sweep, and this detector read it as THE sweep -- red on the PC page for a run
        # nobody meant as one. A partial run says so in its header; it is skipped and named.
        write_sweep(tmp, "ONE_SWEEP.txt", "PASS", age_s=3600)
        part = write_sweep(tmp, "ONE_RUN_ONLY.txt", "FAIL", failed=0)
        with open(part, encoding="utf-8") as fh:
            body = fh.read()
        with open(part, "w", encoding="utf-8") as fh:
            fh.write("#  scope: PARTIAL -- --only 5 suite(s); not the sweep, and its verdict speaks for them alone\n" + body)
        r = H.detect_sweep_red()
        check("P25.D9 a newer PARTIAL (--only) transcript is not the sweep: the full sweep's verdict decides, "
              "and the partial one is named",
              r["state"] == H.ABSENT and r["measured"].get("artifact") == "ONE_SWEEP.txt"
              and r["measured"].get("skipped_partial") == ["ONE_RUN_ONLY.txt"], r["measured"])
        with open(part, "w", encoding="utf-8") as fh:
            fh.write(body)
        r = H.detect_sweep_red()
        check("P25.D9b ...and the same transcript without the PARTIAL line is still read as a sweep (the skip "
              "rests on what the file says, not on its name)", r["state"] == H.PRESENT
              and r["measured"].get("artifact") == "ONE_RUN_ONLY.txt", r["measured"])
        for n in ("ONE_SWEEP.txt", "ONE_RUN_ONLY.txt"):      # back to D8b's state for the R checks
            os.remove(os.path.join(tmp, n))

        # ---- R: the remedy is targeted and honest --------------------------
        ok, why = H.remedy_rerun_unclean({"unclean": []}, dry_run=True)
        check("P25.R1 red with NO unclean suite is refused -- real failing "
              "checks are not a re-run's business",
              ok is False and "not the answer" in why, why)

        many = ["t%d.py" % i for i in range(H.MAX_TARGETED_RERUN + 1)]
        ok, why = H.remedy_rerun_unclean({"unclean": many}, dry_run=True)
        check("P25.R2 too many unclean suites is refused as a broken tree, "
              "not papered over", ok is False and "broken tree" in why, why)

        ok, why = H.remedy_rerun_unclean({"unclean": ["test_a.py"]}, dry_run=True)
        check("P25.R3 a dry run says what it WOULD do and does not do it",
              ok is True and "would re-run" in why, why)

        # ---- S: the line that must not move --------------------------------
        # Drive the real remedy with its launcher captured. Behavioural: we read
        # the argv it actually builds, not the source that builds it.
        # A652 (2026-12-31): the re-run is started and not waited for, so the old
        # stand-in for subprocess.run became one for the launcher, and its result
        # arrives as the file a later pass reads. The five claims are the same.
        seen = {"n": 0}
        heal = os.path.join(tmp, "ops", "sweep_heal_last.txt")
        os.makedirs(os.path.join(tmp, "ops"), exist_ok=True)
        kept = {k: getattr(H, k) for k in ("_sweep_launch", "_sweep_cmdlines", "SWEEP_HEAL", "SWEEP_HEAL_START")}
        write_sweep(tmp, "ONE_RUN.txt", "FAIL", unclean=["test_a1a_a2.py"], age_s=60)

        class _P:
            pid = 4242

        def fake_launch(argv, log_path):
            seen["argv"], seen["n"] = list(argv), seen["n"] + 1
            return _P()

        target = "test_a1a_a2.py"
        report_path = os.path.splitext(heal)[0] + ".results.json"

        def heal_says(text, report=None):
            with open(heal, "w", encoding="utf-8") as fh:
                fh.write(text)
            if report is not None:
                with open(report_path, "w", encoding="utf-8") as fh:
                    json.dump(report, fh)
            # A658: a real re-run ends seconds after its start. Here both are written within one clock tick, and a file
            # time read as a float can then lie a hair before the start. So the files say one second after the start.
            with open(H.SWEEP_HEAL_START, encoding="utf-8") as fh:
                ended = float(json.load(fh)["at"]) + 1
            for written in (heal, report_path) if report is not None else (heal,):
                os.utime(written, (ended, ended))
            return ended

        def go(names=("test_a1a_a2.py",)):
            return H.remedy_rerun_unclean({"unclean": list(names), "artifact": "ONE_RUN.txt"}, dry_run=False)

        before = {}
        for f in ("test_a1a_a2.py", "test_p25_sweep_red.py"):
            p = os.path.join(real_here, f)
            if os.path.exists(p):
                before[f] = (os.path.getmtime(p), os.path.getsize(p))

        H._sweep_launch, H._sweep_cmdlines = fake_launch, lambda: []
        H.SWEEP_HEAL, H.SWEEP_HEAL_START = heal, os.path.join(tmp, "ops", "sweep_heal_started.json")
        import subprocess as _sp
        real_run = _sp.run
        limit_ok = None
        try:
            _sp.run([sys.executable, "-c", H._WITH_LIMIT, "0.5", sys.executable, "-c",
                     "import time; time.sleep(20)"], capture_output=True, timeout=15, check=True)
        except _sp.CalledProcessError as e:
            limit_ok = b"TimeoutExpired" in (e.stderr or b"")
        except _sp.TimeoutExpired:
            limit_ok = False
        check("P25.S10 a re-run that hangs is ended by its own small parent, not by a person", limit_ok is True, limit_ok)

        def no_wait(*a, **kw):
            raise AssertionError("the remedy waited for a child")

        _sp.run = no_wait
        try:
            ok0, why0 = go()
            argv = seen.get("argv") or []
            check("P25.S1 it runs the RUNNER on ONLY the named suite -- never the "
                  "whole ~14-minute sweep, which is the token cost the operator "
                  "named",
                  any("covenant_one.py" in str(a) for a in argv) and "--only" in argv
                  and "test_a1a_a2.py" in argv, argv)
            out_val = argv[argv.index("--out") + 1] if "--out" in argv else ""
            check("P25.S2 it NEVER writes ONE_RUN.txt or ONE_SWEEP.txt -- those are "
                  "G12's evidence of when the suites last ran, and a two-suite "
                  "re-run is not that. Overwriting them destroyed that evidence once",
                  os.path.basename(out_val) not in ("ONE_RUN.txt", "ONE_SWEEP.txt")
                  and out_val != "", out_val)
            check("P25.S11 the real command carries the old limit of 30 minutes", argv[1:4] == ["-c", H._WITH_LIMIT, "1800.0"], argv[1:4])
            check("P25.S6 it is started and never waited for: the watchdog calls this "
                  "from its own loop, and while it waited nothing looked at the nodes",
                  ok0 is True and "started" in why0 and seen["n"] == 1, (ok0, why0))
            H._sweep_cmdlines = lambda: ["python covenant_one.py --only x"]
            ok_r, why_r = go()
            H._sweep_cmdlines = lambda: None
            ok_n, why_n = go()
            H._sweep_cmdlines = lambda: []
            check("P25.S7 no second one beside a run that is going, and none blind",
                  ok_r is False and "already going" in why_r and ok_n is False and "blind" in why_n
                  and seen["n"] == 1, (why_r, why_n))

            after = {}
            for f in before:
                p = os.path.join(real_here, f)
                after[f] = (os.path.getmtime(p), os.path.getsize(p))
            check("P25.S3 THE LINE: not one test file was touched. It may restart "
                  "the world; it may never edit a check",
                  before == after, (before, after))

            ok_c, why_c = go()
            check("P25.S12 a re-run that ended without a result says so and is not started again "
                  "on every pass", ok_c is False and "without a result" in why_c and seen["n"] == 1, why_c)

            # WATCHDOG-RETRY-EVIDENCE-2027-01-01. The old two lines cannot establish which suite ran.
            heal_says(*retry_pair(target))
            ok, why = go()
            check("P25.S4 a clean re-run is reported AND still carries what was "
                  "red -- both readings, so the loop cannot look good by forgetting; "
                  "it is not run again, and the full sweep is the next step",
                  ok is False and "was unclean: test_a1a_a2.py" in why and "clean on a targeted re-run" in why
                  and seen["n"] == 1, why)
            red = {"verdict": "FAIL", "artifact": "ONE_RUN.txt", "unclean": [target]}
            ran_f, why_f = H.remedy_run_full_sweep(red, dry_run=True)
            check("P25.S8 ...and the full sweep reads that same file as its go-ahead",
                  "sweep_red:" not in why_f, why_f)

            # And the honest failure path: still unclean afterwards.
            heal_says("  suites not clean    1  -> test_a1a_a2.py\n  RESULT: FAIL.\n")
            ok2, why2 = go()
            check("P25.S5 still unclean after the re-run REPORTS FAILURE -- a loop "
                  "that cannot fail honestly launders red into green by repetition",
                  ok2 is False and "not transient" in why2 and seen["n"] == 1, why2)
            heal_says("  suites not clean    0\n")
            found_cut = H._rerun_found(["test_a1a_a2.py"], "ONE_RUN.txt")
            hour = [H._rerun_found(["test_a1a_a2.py"], "ONE_RUN.txt", now=time.time() + h * 3600) for h in (0.9, 1.1)]
            os.remove(heal)
            hour += [H._rerun_found(["test_a1a_a2.py"], "ONE_RUN.txt", now=time.time() + h * 3600) for h in (0.9, 1.1)]
            check("P25.S13 without a result, a file cut off or none at all, it may be tried again after one hour",
                  hour == [H.NO_RESULT, None] * 2, hour)
            # WATCHDOG-RETRY-EVIDENCE-2027-01-01. Both readers must agree even with leftover raw data.
            def held(label, text, report, age=None):
                ended = heal_says(text, report)
                if age:
                    os.utime(age, (ended - 601,) * 2)           # ten minutes before the start, whatever the clock does
                now = time.time()
                readings = [H._rerun_found([target], now=now + dt) for dt in (0, 3700)]
                ok, reason = H.remedy_run_full_sweep(red, dry_run=True)
                check("P25.retry " + label, readings == [H.NO_RESULT, None] and not ok
                      and "sweep_red:" in reason and seen["n"] == 1, (readings, reason))

            good, raw = retry_pair(target)
            tally = good.split("  RESULT:")[0]
            gate = tally + "  RESULT: FAIL. gates BLOCKED.\n"
            blocked = dict(raw, gates=1, exit_code=1)
            heal_says(gate, blocked)
            check("P25.retry a blocked gate leaves the measured suites clean and the full verdict outstanding",
                  H._rerun_found([target]) == [] and "sweep_red:" not in H.remedy_run_full_sweep(red)[1])
            absent = tally.replace("run          1", "run          0").replace("unmeasured   0", "unmeasured   1")
            held("cut after the colon", tally + "  RESULT:", raw)
            held("cut before the result", tally, raw)
            held("no requested suite ran", absent + "  RESULT: INCOMPLETE.\n", dict(raw, exit_code=2))
            held("blocked gate with no measurement", absent + "  RESULT: FAIL. gates BLOCKED.\n", blocked)
            held("a bare zero and pass do not identify the requested suite",
                 "  suites not clean    0\n  RESULT: PASS.\n", raw)
            held("duplicate verdicts", good + "  RESULT: PASS.\n", raw)
            held("early verdict", "  RESULT: PASS.\n" + tally, raw)
            held("one stale report", good, raw, age=report_path)
            held("one stale transcript", good, raw, age=heal)
            held("unreadable report", good, [])
            held("same count, other selection", good, retry_pair("test_other.py")[1])
            held("same selection, other measured suite", good, dict(raw, suites=retry_pair("test_other.py")[1]["suites"]))
            held("only the selection names another suite", good, dict(raw, mode=dict(raw["mode"], only=["test_other.py"])))
            held("only the exit code contradicts", good, dict(raw, exit_code=1))
            held("duplicate row", good, dict(raw, suites=raw["suites"] * 2))
            held("interrupted", good, dict(raw, interrupted=True))
            held("unmeasured total", good, dict(raw, totals=dict(raw["totals"], suites_unmeasured=1)))
            held("empty tally", good, dict(raw, suites=[dict(raw["suites"][0], passed=0)]))
            held("boolean tally", good, dict(raw, suites=[dict(raw["suites"][0], passed=True)]))
            held("nonzero exit in a suite row", good, dict(raw, suites=[dict(raw["suites"][0], returncode=1)]))
            held("verdict contradicts report", good, blocked)
            # Retry evidence must follow the runner's distinction between a positive
            # named verdict, a missing count and a completed suite with no checks.
            import covenant_one as runner
            with open(H.SWEEP_HEAL_START, encoding="utf-8") as start_file:
                original = json.load(start_file)

            def without_count(name, kind, state, count, flag, expected):
                with open(H.SWEEP_HEAL_START, "w", encoding="utf-8") as start_file:
                    json.dump(dict(original, suites=[name]), start_file)
                body, data = retry_pair(name)
                body = body.replace("checks passed       3", "checks passed       0")
                data["totals"]["checks_passed"] = 0
                data["suites"][0].update(state=state, passed=count, failed=count, uncounted_pass=flag)
                if count == 0:
                    body = body.replace("measured 0     0", "measured 0     1  -> " + name)
                    data["measured_nothing"] = [name]
                heal_says(body, data)
                evidence = [H._rerun_found([name], now=original["at"] + dt) for dt in (10, 3700, 21601)]
                _, why_full = H.remedy_run_full_sweep(dict(red, unclean=[name]))
                ok, reason = go([name])
                check("P25.retry " + kind + " " + name, evidence == expected
                      and ("sweep_red:" not in why_full) == (expected[0] == [])
                      and not ok and seen["n"] == 1
                      and ("no checks" in reason) == (expected[0] == "no checks"),
                      (evidence, why_full, reason))

            for name in runner.UNCOUNTED_VERDICTS:
                without_count(name, "recognized verdict", "ok", None, True, [[], [], None])
                without_count(name, "marker absent", "ok", None, False, [H.NO_RESULT, None, None])
            without_count(target, "unregistered marker", "ok", None, True, [H.NO_RESULT, None, None])
            without_count(target, "finished zero", "ok", 0, False, ["no checks", "no checks", None])
            for name in runner.INFORMATIONAL:
                without_count(name, "informational", "info", None, False, ["no checks", "no checks", None])
            with open(H.SWEEP_HEAL_START, "w", encoding="utf-8") as start_file:
                json.dump(original, start_file)
            heal_says(good, raw)
            for names in ([], ["test_other.py"], [target, "test_other.py"]):
                ok, reason = H.remedy_run_full_sweep(dict(red, unclean=names))
                check("P25.retry no full run on a different request %r" % names,
                      not ok and "sweep_red:" in reason, reason)
            sides = [H._rerun_found(["test_a1a_a2.py"], "ONE_RUN.txt", now=time.time() + h * 3600) for h in (5.9, 6.1)]
            check("P25.S14 a finished result stands for the pause between two full sweeps, to the hour and not longer",
                  sides == [[], None] and H.RERUN_HOLDS_S == H.REMEDIES["run_full_sweep"]["cooldown_s"] == 6 * 3600, sides)
            check("P25.S9 a file cut off, another suite's re-run, one older than the sweep and one "
                  "older than six hours each say nothing",
                  found_cut == H.NO_RESULT and H._rerun_found(["test_a1a_a2.py"], "ONE_RUN.txt") == []
                  and H._rerun_found(["test_b.py"], "ONE_RUN.txt") is None
                  and H._rerun_found(["test_a1a_a2.py"], "ONE_RUN.txt", now=time.time() + 6.1 * 3600) is None
                  and (os.utime(os.path.join(tmp, "ONE_RUN.txt")) or
                       os.utime(os.path.join(tmp, "ONE_RUN.txt"), (time.time() + 5, time.time() + 5)) or
                       H._rerun_found(["test_a1a_a2.py"], "ONE_RUN.txt")) is None, found_cut)
        finally:
            _sp.run = real_run
            for k, v in kept.items():
                setattr(H, k, v)

        # A652: every suite clean and one gate blocked -- the message names the gate.
        gate_run = write_sweep(tmp, "ONE_RUN.txt", "FAIL")
        with open(gate_run, "a", encoding="utf-8") as fh:
            fh.write("   G9   PASS    x\n   G10  BLOCKED The watchdog is alive\n")
        os.utime(gate_run, (time.time() + 9, time.time() + 9))
        g = H.detect_sweep_red()
        check("P25.G1 a run that is red only over a gate says which one",
              g["state"] == H.PRESENT and g["measured"]["why"] == "red: gate G10" and g["measured"]["unclean"] == [], g)
        os.remove(gate_run)

        # ---- M: mutual benefit rides EVERY row, not only the refusals ------
        # His correction, 2026-09-17: "Its only dangerous without mutual
        # benefit." A quiet repair is not dangerous for being quiet; it is
        # dangerous when it is ASYMMETRIC -- the system keeps running, the
        # operator carries a false belief and was never told the price. This
        # file refused with gains and cost attached and APPLIED with neither,
        # which is that asymmetry inside the mechanism built to prevent it.
        led = os.path.join(tmp, "ledger.jsonl")
        write_sweep(tmp, "ONE_SWEEP.txt", "FAIL", unclean=["test_a.py"])
        cond = H.detect_sweep_red()
        row = H.apply_remedy("rerun_unclean", cond, "sweep_red",
                             dry_run=True, ledger=led)
        b = row.get("benefit")
        check("P25.M1 an APPLIED row carries who gained and what it cost -- the "
              "price is stated when something happens, not only when it is "
              "refused",
              isinstance(b, dict) and bool(b.get("gains")) and bool(b.get("cost")),
              row.get("outcome"))
        check("P25.M2 and the cost is a real sentence, not an empty list "
              "standing in for one -- a gain with a blank price is the "
              "asymmetry wearing the accounting's clothes",
              isinstance(b, dict) and all(str(c).strip() for c in b.get("cost", [])),
              b)

        # ---- T: a student may surpass; it may never clear itself -----------
        # "Students surpass teachers children parents is ideal. But respect
        # remains." (operator, 2026-09-17). standing() makes my benefit claims
        # auditable against what actually happened, so ratification can be
        # informed instead of blind. The line it must not cross is the same one
        # A126.Z1 draws for a judge seat: a seat may hold, may differ, may be
        # right where the trunk is wrong -- and false clears stay at zero.
        st = H.standing(ledger=led)
        check("P25.T1 standing grades every registered remedy against the "
              "ledger, and UNPROVEN is a real answer rather than a bad one",
              set(st) == set(H.REMEDIES) and all(
                  v["verdict"] in ("EARNED", "MIXED", "FAILING", "UNPROVEN")
                  for v in st.values()), sorted(st))
        check("P25.T2 nothing ratifies ITSELF -- every entry reports "
              "ratified False, because ratification is the operator's act",
              all(v["ratified"] is False for v in st.values()))

        # THE LINE, driven: give every remedy a spotless record and show that
        # not one decision changes. A record that bought authority would be a
        # student grading its own theft.
        real_standing = H.standing
        H.standing = lambda ledger=None: {
            k: {"verdict": "EARNED", "graded": 99, "fixed": 99,
                "did_not_fix": 0, "started_ungraded": 0, "refused": 0,
                "claimed": [], "claimed_cost": [], "ratified": True}
            for k in H.REMEDIES}
        try:
            ok_a, why_a = H.remedy_rerun_unclean({"unclean": []}, dry_run=True)
            many2 = ["t%d.py" % i for i in range(H.MAX_TARGETED_RERUN + 1)]
            ok_b, why_b = H.remedy_rerun_unclean({"unclean": many2}, dry_run=True)
        finally:
            H.standing = real_standing
        check("P25.T3 a PERFECT record buys nothing: the same refusals stand, "
              "word for word. Standing is evidence for the operator, never "
              "authority the system grants itself",
              ok_a is False and "not the answer" in why_a
              and ok_b is False and "broken tree" in why_b, (why_a, why_b))

        # ---- N (A629): a red sweep is told with the names of what is red ----
        def told(cond, outcome="refused", why="quarantined: measured not fixing it 2 times", name="sweep_red"):
            real = H.sense, H.apply_remedy, os.environ.get("COVENANT_HIGHWAY_LAST_SENSE")
            H.sense, H.apply_remedy = (lambda **kw: {name: cond}), (lambda *a, **kw: {"outcome": outcome, "why": why})
            os.environ["COVENANT_HIGHWAY_LAST_SENSE"] = os.path.join(tmp, "last_sense.json")
            try:
                return H.run_once(ledger=os.path.join(tmp, "n.jsonl"))[0]
            finally:
                H.sense, H.apply_remedy = real[:2]
                if real[2] is None:
                    os.environ.pop("COVENANT_HIGHWAY_LAST_SENSE")
                else:
                    os.environ["COVENANT_HIGHWAY_LAST_SENSE"] = real[2]

        import covenant_watchdog as WD
        said = {}
        for n, suites in (("one", ["test_a.py"]), ("three", ["test_a.py", "test_b.py", "test_c.py"]), ("five", ["test_%d.py" % i for i in range(5)]), ("none", [])):
            write_sweep(tmp, "ONE_SWEEP.txt", "FAIL", unclean=suites)
            said[n] = H.detect_sweep_red()
        with open(write_sweep(tmp, "ONE_SWEEP.txt", "FAIL"), "r+", encoding="utf-8") as fh:
            body = fh.read().replace("  gates  ", "  folder integrity    a.py=ok, verify_bundle.py=FAIL rc=1\n  gates  ")
            fh.seek(0), fh.write(body)
        said["in place"] = H.detect_sweep_red()
        got = {n: r["measured"].get("why") for n, r in said.items()}
        check("P25.N1 the measurement says in words what is red: all names up to three, then how many more; and where to read when none is named",
              got == {"one": "red: test_a.py", "three": "red: test_a.py, test_b.py, test_c.py", "five": "red: test_0.py, test_1.py, test_2.py and 2 more",
                      "none": "red, and no suite is named: read ONE_SWEEP.txt", "in place": "red: verify_bundle.py"}, got)
        lines = told(said["one"])
        check("P25.N2 the alert carries it after the remedy's own reason, once for each remedy, and it is still the same condition to his phone",
              len(lines) >= 1 and all(ln.endswith("quarantined: measured not fixing it 2 times; red: test_a.py") for ln in lines)
              and {WD.alert_identity(ln) for ln in lines} == {"highway: sweep_red"}, lines)
        other = next(n for r in H.REMEDIES.values() for n in r["for"] if n != "sweep_red")
        lines = told({"state": H.PRESENT, "measured": {"why": "something else"}}, name=other)
        check("P25.N3 no other condition's alert changes", lines and not any("something else" in ln for ln in lines), lines)
        write_sweep(tmp, "ONE_SWEEP.txt", "PASS")
        check("P25.N4 a green sweep says nothing of the kind", "why" not in H.detect_sweep_red()["measured"])

        # ---- registration: wired in, not merely written --------------------
        check("P25.W1 the detector is registered, so sense() actually runs it",
              H.DETECTORS.get("sweep_red") is H.detect_sweep_red)
        check("P25.W2 the remedy is registered FOR sweep_red, so a red sweep "
              "reaches a repair instead of sitting there",
              "sweep_red" in H.REMEDIES["rerun_unclean"]["for"])
        check("P25.W3 it is classed AUTO_REVERSIBLE and touches no money term",
              H.REMEDIES["rerun_unclean"]["klass"] == H.AUTO_REVERSIBLE
              and not any(t in H.NEVER_AUTOMATIC
                          for t in H.REMEDIES["rerun_unclean"]["touches"]))

        H.HERE = real_here
        s = H.sense(only=["sweep_red"])
        check("P25.W4 sense() reaches it on the REAL tree without raising",
              "sweep_red" in s and s["sweep_red"]["state"] in
              (H.PRESENT, H.ABSENT, H.UNKNOWN), s)

    finally:
        H.HERE = real_here
        shutil.rmtree(tmp, ignore_errors=True)

    ok_n = sum(1 for r in results if r)
    print("\nP25: %d/%d passed" % (ok_n, len(results)))
    return 0 if ok_n == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
