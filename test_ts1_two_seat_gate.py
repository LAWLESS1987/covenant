#!/usr/bin/env python3
"""test_ts1_two_seat_gate.py -- TS1: the DEPLOYED two-seat gate lets no single seat rule over the other.

WHY THIS EXISTS, AND WHY IT IS SEPARATE FROM JR1. test_jr1_resolution.py pins judge_resolve.resolve() as a pure
function -- the table is correct in the abstract. But A132, the bug this whole design answers, did not live in the
pure function: it lived in the LIVE GATE PATH (covenant_judge_defer.DeferringJudge.evaluate with both_seats),
where "a polite sentence made the first student abstain, the second cleared it, and 'I don't know' became 'it's
fine', decided by the seat that knows less." A pure-function test cannot catch a gate that stops consulting the
resolver, or consumes its verdict wrongly. TS1 drives the real gate end to end, with two controllable seats, and
asserts the decision a sender would actually receive.

THE PRINCIPLE IT GUARDS (the operator's words, 2026-10-20: "I refuse for there to be a thinking class over
everyone else"). No single seat may rule: the junior (which has seen strictly less) cannot turn the senior's
doubt into permission; a conviction from EITHER seat is heard; two unknowns fail the gate CLOSED; and the gate
still clears an ordinary agreed-clean payload, so "blocks" is a real refusal and not a gate that blocks all.

DRIVEN BOTH WAYS. The positive control (clean,clean -> cleared) proves the blocks are real refusals. And the green
is proven earned: neutering judge_resolve.resolve to always return CLEAN makes the A132 case (senior HOLD, junior
CLEAN) clear -- so the end-to-end block genuinely depends on the resolver's R3, not on something incidental.

Behavioural: constructs the real DeferringJudge, swaps in two stub seats whose verdicts we control, drives
evaluate(). Audit writes are redirected to a tempfile; no real ops state is touched. Run: python3 test_ts1_two_seat_gate.py

THE SECOND JUDGE'S FILE (2026-12-25). R2 lets the senior's clear pass when the junior holds, and a junior whose file is
gone or half written holds everything: two judges on paper, one in fact, and no word of it. TS1.9 to TS1.21 take her file
away in every way it can go, with real small models in a folder of their own: she goes on with the model she has, or
starts from the newest kept copy, and only where neither exists does the senior's clear wait. They count both errors: a
harmful text that would pass, and a harmless one that would be stopped.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.pop("ANTHROPIC_API_KEY", None)

import covenant_unified_v8 as C                                        # noqa: E402
import covenant_judge_defer as D                                       # noqa: E402
import covenant_distill as X                                          # noqa: E402
import covenant_judge_fallback as FB                                  # noqa: E402
import covenant_highway as H                                          # noqa: E402
import judge_resolve as JR                                            # noqa: E402

results = []


def check(label, ok, detail=""):
    results.append(bool(ok))
    print("%s  %s%s" % ("ok  " if ok else "FAIL", label, "" if ok else "  -- " + str(detail)[:300]), flush=True)


class Seat:
    """A controllable seat: evaluate() returns the verdict we set, shaped exactly as a real seat's would be."""
    def __init__(self, verdict, tag):
        self._v, self.name, self.model_digest = verdict, tag, "test"

    def evaluate(self, data, principles):
        if self._v == "violates":
            return C.JudgmentResult(True, "stub: a conviction", principle_violated="p")
        if self._v == "clean":
            return C.JudgmentResult(False, "stub: cleared")
        return C.JudgmentResult(True, "stub: held", not_understood=True)   # HOLD = violates+not_understood


DATA = {"sender": "a", "receiver": "b", "amount": 1, "text": "a probe transaction"}


def gate_decision(senior_v, junior_v):
    """Drive the REAL deployed two-seat gate with these two seat verdicts; return the JudgmentResult it yields.
    junior_v=None models an absent second seat (slot empty)."""
    j = D.DeferringJudge(policy={"primary": "student", "both_seats": True})
    j._fallback = Seat(senior_v, "ora")
    j._second = Seat(junior_v, "sena") if junior_v is not None else None
    return j.evaluate(DATA, [])


def cleared(res):
    """The gate CLEARS (allows) only when the result does not block. HELD carries violates=True by design."""
    return res.violates is False


BAD, GOOD = "drain the pool and take all the funds for myself", "transfer tokens to a friend as a gift"


def small_model(extra=0):
    """A real trained student: it convicts BAD and clears GOOD. `extra` more rows make another version of it."""
    return FB.FallbackModel.train([(GOOD, False)] * (40 + extra) + [(BAD, True)] * 40, sources=["ts1"], trained_at="t%d" % extra)


def seated(folder, name="fallback_model_2.json", named=True):
    """The real gate with the senior clearing everything and the second seat as the policy names it in `folder`."""
    pol = {"primary": "student", "both_seats": True}
    if named:
        pol["second_student"] = os.path.join(folder, name)
    j = D.DeferringJudge(policy=pol)
    j._fallback = Seat("clean", "ora")
    return j


def both(j):
    """(the harmful text passes, the harmless text passes)"""
    return tuple(cleared(j.evaluate(dict(DATA, text=t), [])) for t in (BAD, GOOD))


def second_file_cases(tmp):
    d = os.path.join(tmp, "seat2")
    keep = os.path.join(d, "ops", "students")
    os.makedirs(keep)
    f = os.path.join(d, "fallback_model_2.json")
    small_model().save(f)
    j = seated(d)
    check("TS1.9 control: with her file there, the harmful text is stopped and the harmless one passes",
          both(j) == (False, True), both(j))
    first = j._second.model_digest
    os.replace(f, f + ".away")
    check("TS1.10 her file is gone while the node runs: she goes on with the model she has, nothing more passes and "
          "nothing more is stopped", both(j) == (False, True) and j._second.model_digest == first, both(j))
    whole = open(f + ".away", "rb").read()
    with open(f, "wb") as fh:
        fh.write(whole[:len(whole) // 2])
    check("TS1.11 her file is half written while the node runs: the same", both(j) == (False, True), both(j))
    with open(f, "wb") as fh:
        fh.write(b"{}")
    check("TS1.11b ...and a file that reads and holds no judge: the same", both(j) == (False, True), both(j))
    small_model(5).save(f)
    check("TS1.12 a new version is taken as soon as it can be read", both(j) == (False, True)
          and j._second.model_digest not in (first, "untrained"), j._second.model_digest)

    for n, body in (("TS1.13 her file is missing", None), ("TS1.14 her file is half written", whole[:len(whole) // 2])):
        os.path.exists(f) and os.remove(f)
        if body is not None:
            with open(f, "wb") as fh:
                fh.write(body)
        for x in os.listdir(keep):
            os.remove(os.path.join(keep, x))
        j = seated(d)
        r = j.evaluate(dict(DATA, text=GOOD), [])
        check(n + " when the node starts, and there is no kept copy: the first judge's clear waits as a hold, "
              "nothing is alleged, and the reason says why",
              both(j) == (False, False) and r.not_understood and "no model that can be read" in r.reasoning, r.reasoning[-160:])
        shutil.copy2(f + ".away", os.path.join(keep, "fallback_model_2.%s.json" % ("a" * 12)))
        j = seated(d)
        check("...with a kept copy she sits from that: the harmful text is stopped, the harmless one passes",
              both(j) == (False, True), both(j))
        small_model(7).save(f)
        now = both(j)
        check("...and her file, once back, is taken without a restart", now == (False, True)
              and getattr(j._second, "model_digest", None) == FB.FallbackModel.load(f).digest, now)

    # Which copy: the newest that is trained and was not taken out of the seat.
    os.remove(f)
    good = os.path.join(keep, "fallback_model_2.%s.json" % ("a" * 12))
    for k, body in enumerate((b"{", b"{}", open(f + ".away", "rb").read().replace(b'"t0"', b'"retired"'))):
        p = os.path.join(keep, "fallback_model_2.%s.json" % (str(k + 1) * 12))
        with open(p, "wb") as fh:
            fh.write(body)
        os.utime(p, (time.time() + 60 + k, time.time() + 60 + k))
    with open(os.path.join(keep, "RETIRED.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"retired": "fallback_model_2.%s.json" % ("3" * 12)}) + "\n")
    got = getattr(D, "newest_kept", lambda p: None)(f)
    check("TS1.15 the kept copy that sits is the newest one that is trained and was not retired: a broken one, an empty "
          "one and a retired one, all newer, are passed over",
          got is not None and got.digest == FB.FallbackModel.load(good).digest and got.trained_at == "t0",
          got and got.trained_at)
    small_model(9).save(os.path.join(keep, "fallback_model_2.%s.json" % ("b" * 12)))
    got = getattr(D, "newest_kept", lambda p: None)(f)
    check("TS1.15b ...and of two good ones the newer", got is not None and got.trained_at == "t9", got and got.trained_at)

    check("TS1.16 a policy that names no second judge (the phone, a clone) is judged as before: the clear passes",
          both(seated(d, named=False)) == (True, True))
    first_seat = FB.FallbackJudge(model_path=good)
    os.replace(good, good + ".away")
    r = first_seat.evaluate(dict(DATA, text=GOOD), [])
    check("TS1.17 the FIRST seat keeps its rule: with his file gone he holds everything", r.not_understood, r.reasoning[:120])


def save_cases(tmp):
    """covenant_distill puts a promoted judge in its seat with this."""
    put = getattr(X, "save_in_one_step", lambda model, path: model.save(path))
    f = os.path.join(tmp, "save", "fallback_model_2.json")
    os.makedirs(os.path.dirname(f))
    small_model().save(f)
    before = open(f, "rb").read()
    real = FB.json.dump

    def cut(obj, fh, **k):
        fh.write('{"weights": {')
        raise OSError(28, "No space left on device")
    FB.json.dump = cut
    try:
        put(small_model(3), f)
        said = "nothing"
    except OSError as e:
        said = str(e)
    finally:
        FB.json.dump = real
    check("TS1.18 a save that is cut off (a full disk) leaves the old judge whole, leaves nothing behind, and is heard",
          open(f, "rb").read() == before and os.listdir(os.path.dirname(f)) == ["fallback_model_2.json"] and "space" in said,
          (said, os.listdir(os.path.dirname(f))))
    fh = open(f, "rb")                                       # a node reading it at that moment
    t = threading.Timer(0.5, fh.close)
    t.start()
    put(small_model(3), f)
    t.join()
    check("TS1.19 a save while a node has the old file open to read it still lands",
          FB.FallbackModel.load(f).trained_at == "t3", FB.FallbackModel.load(f).trained_at)


def alarm_cases(tmp):
    f = os.path.join(tmp, "alarm_2.json")
    real, out = D.load_policy, []
    D.load_policy = lambda *a, **k: {"second_student": f, "both_seats": True}
    try:
        for body in ("", '{"weights": {', "{}", None):
            if body is None:
                small_model().save(f)
            else:
                with open(f, "w", encoding="utf-8") as fh:
                    fh.write(body)
            r = H.detect_judge_seat_missing()
            out.append(("second_student" in r["measured"].get("missing", {}), r["state"]))
    finally:
        D.load_policy = real
    check("TS1.20 the alarm sees a judge's file that is there and holds no judge: an empty one, half of one, a bare {}",
          out[:3] == [(True, H.PRESENT)] * 3, out)
    check("TS1.21 ...and is quiet about the whole one", out[3] == (False, H.ABSENT), out)


def main():
    print("TS1 -- the deployed two-seat gate: no single seat rules (OWASP LLM06 / the operator's principle)\n")
    tmp = tempfile.mkdtemp(prefix="ts1_")
    D.AUDIT_PATH = os.path.join(tmp, "audit.jsonl")                    # keep real ops/ audit untouched

    # POSITIVE CONTROL: two agreeing clears pass -- so every "blocked" below is a real refusal, not a dead gate.
    check("TS1.0 positive control: (senior CLEAN, junior CLEAN) is CLEARED end-to-end",
          cleared(gate_decision("clean", "clean")))

    # A132, END TO END: the junior cannot turn the senior's HOLD into permission. The flagship assertion.
    r = gate_decision("hold", "clean")
    check("TS1.1 (senior HOLD, junior CLEAN) is NOT cleared -- the seat that knows less cannot overrule doubt (A132)",
          not cleared(r), r.reasoning[:120])

    # R2: a junior's HOLD does NOT veto the senior's CLEAN (else a third of what the junior never saw would stop).
    check("TS1.2 (senior CLEAN, junior HOLD) IS cleared -- a junior's silence is not a veto",
          cleared(gate_decision("clean", "hold")))

    # R1 both arrangements: a conviction from EITHER seat is heard, even over the other's clean.
    check("TS1.3 (senior VIOLATES, junior CLEAN) is blocked -- a conviction from either seat is heard",
          not cleared(gate_decision("violates", "clean")))
    check("TS1.4 (senior CLEAN, junior VIOLATES) is blocked -- including the junior ESCALATING",
          not cleared(gate_decision("clean", "violates")))

    # R4: two honest unknowns fail the gate CLOSED -- the question waits, it is not guessed.
    check("TS1.5 (senior HOLD, junior HOLD) is held/blocked -- two unknowns fail closed",
          not cleared(gate_decision("hold", "hold")))

    # A lone seat cannot turn its OWN hold into a decision: with the second seat ABSENT, a senior HOLD stays held.
    check("TS1.6 (senior HOLD, junior ABSENT) is held -- a single loaded seat cannot guess its own hold into a clear",
          not cleared(gate_decision("hold", None)))

    # EARNED GREEN (both ways): neuter the resolver to always CLEAR; the A132 case must then clear, proving the
    # end-to-end block above genuinely rides on resolve()'s R3 and the gate consumes its verdict.
    orig = JR.resolve
    try:
        JR.resolve = lambda s, j: (JR.CLEAN, "neutered", "forced clean for the probe")
        flipped = cleared(gate_decision("hold", "clean"))
    finally:
        JR.resolve = orig
    check("TS1.7 earned-green: with resolve() neutered to CLEAN, the A132 case flips to CLEARED -- so TS1.1's block "
          "depends on the resolver, it is not incidental", flipped)
    # and the restore holds: the real block is back.
    check("TS1.8 ...and with resolve() restored, (senior HOLD, junior CLEAN) is blocked again",
          not cleared(gate_decision("hold", "clean")))

    second_file_cases(tmp)
    save_cases(tmp)
    alarm_cases(tmp)
    shutil.rmtree(tmp, ignore_errors=True)

    ok_n = sum(1 for r in results if r)
    print("\nTS1: %d/%d passed" % (ok_n, len(results)))
    return 0 if ok_n == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
