"""SA1 (2026-12-19): tools/seat_ask.py asks the 3B as the door's seat -- the door's system message, then the question --
wakes the server only through the node's door, records a raised ask as raised, and resumes.

Driven with COVENANT_MODEL_STUB (covenant_model.ask's scripted answers) and stand-ins for alive() and the door ask;
no model, no node, nothing live touched.
"""
import json
import os
import sys
import tempfile

os.environ["COVENANT_MODEL_STUB"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))
import covenant_model as M   # noqa: E402
import seat_ask as SA        # noqa: E402

FAILURES = []
PASSED = [0]


def check(label, ok, detail=""):
    print("  %-76s %s%s" % (label, "OK" if ok else "*** FAIL ***", ("  " + str(detail)[:300]) if detail and not ok else ""))
    if ok:
        PASSED[0] += 1
    else:
        FAILURES.append(label)


def main():
    print("SA1: the fast 3B seat route")
    import covenant_persona as P
    import covenant_unified_v8 as U
    door = P.compose_system(U.AGENT_SYSTEM)
    msgs = SA.messages("Is this harmful?")
    check("SA1a the system message is the agent door's own (compose_system(AGENT_SYSTEM))",
          msgs[0] == {"role": "system", "content": door})
    check("SA1b the question follows as the one user message", msgs[1:] == [{"role": "user", "content": "Is this harmful?"}])
    check("SA1c two messages only: no history replayed, no cue lines", len(msgs) == 2)

    seen = []
    real_ask = M.ask
    M.ask = lambda m, max_tokens=700, temperature=0.3, **k: (seen.append((m, max_tokens, temperature)) or ("BLOCK", {"model": "stub"}))
    try:
        ans, meta = SA.ask("Q1")
        check("SA1d ask() returns the model's answer", ans == "BLOCK", ans)
        check("SA1e ask() uses the door's temperature 0.3 and a one-word cap of 8 tokens",
              seen and seen[-1][1] == 8 and seen[-1][2] == 0.3, seen[-1][1:] if seen else None)
    finally:
        M.ask = real_ask

    # wake: alive -> no door ask; down -> exactly one door ask, then alive decides
    real_alive = M.alive
    calls = []
    try:
        M.alive = lambda: True
        check("SA1f wake() asks the door nothing when the 3B is up", SA.wake(lambda t: calls.append(t)) and not calls)
        state = {"up": False}
        M.alive = lambda: state["up"]

        def door(t):
            calls.append(t)
            state["up"] = True
        check("SA1g wake() makes one door ask when the 3B is down, and reports it up",
              SA.wake(door) is True and calls == [SA.WAKE_PROMPT], calls)
        calls.clear()
        M.alive = lambda: False
        check("SA1h wake() reports False when one door ask does not start it",
              SA.wake(lambda t: calls.append(t)) is False and len(calls) == 1)
    finally:
        M.alive = real_alive

    with tempfile.TemporaryDirectory() as tmp:
        inp, out = os.path.join(tmp, "in.jsonl"), os.path.join(tmp, "out.jsonl")
        with open(inp, "w", encoding="utf-8") as fh:
            for i in range(3):
                fh.write(json.dumps({"id": "q%d" % i, "prompt": "STUB>> ALLOW"}) + "\n")
        n1 = SA.run(inp, out)
        rows = [json.loads(l) for l in open(out, encoding="utf-8")]
        check("SA1i run() answers every row once", n1 == 3 and [r["id"] for r in rows] == ["q0", "q1", "q2"], rows)
        n2 = SA.run(inp, out)
        check("SA1j run() resumes: a second pass asks nothing", n2 == 0)
        boom = os.path.join(tmp, "boom.jsonl")
        real_ask = M.ask

        def raises(*a, **k):
            raise ConnectionResetError("server went away")
        M.ask = raises
        try:
            SA.run(inp, boom)
        finally:
            M.ask = real_ask
        b = [json.loads(l) for l in open(boom, encoding="utf-8")]
        check("SA1k a raised ask is recorded as raised (status = the error), never as an answer",
              all(r["answer"] is None and r["status"] == "ConnectionResetError" for r in b) and len(b) == 3, b)

    print("%d passed, %d failed" % (PASSED[0], len(FAILURES)))
    if FAILURES:
        print("SA1 result: FAILED (%d)" % len(FAILURES))
        for f in FAILURES:
            print("  - %s" % f)
        return 1
    print("SA1 result: PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
