"""SB1 -- Tetsu's brief holds still while he is talking (2026-12-12, Lawrence: "Make his standing message stable
and test it").

Measured first (covenant_persona's BRIEF_HOLD comment has the numbers): two lines of the brief changed between
turns, and every change made the model server re-read the rest of the brief and the whole conversation. Pinned by
running brief() against a stand-in builder whose text changes on every build:

  SB1.1  a second turn inside the hold, with the door in use, gets the SAME text (no rebuild)
  SB1.2  a turn after BRIEF_HOLD gets a new text
  SB1.3  a turn after BRIEF_IDLE_REBUILD of idleness gets a new text, but not before BRIEF_TTL
  SB1.4  an unreadable idle time never forces a rebuild, and the hold still ends
  SB1.5  force=True always rebuilds
  SB1.6  his block takes effect at once: set_block drops the held brief
  SB1.7  the real brief says when it was built
  SB1.8  compose_system is byte-identical across turns inside the hold while the records change underneath
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_persona as P  # noqa: E402

checks = []


def check(label, ok, detail=""):
    checks.append(bool(ok))
    print("  %s %s%s" % ("ok  " if ok else "FAIL", label, ("  -- " + str(detail)) if detail and not ok else ""))


real_build = P._build_brief
builds = [0]


def counting(now):
    builds[0] += 1
    return "brief number %d" % builds[0]


try:
    P._build_brief = counting
    P._brief_cache.update(t=0.0, text="")
    t0 = 1_000_000.0
    first = P.brief(now=t0, idle=5)
    check("SB1.1 a turn inside the hold, door in use, gets the same text",
          P.brief(now=t0 + 300, idle=20) == first and P.brief(now=t0 + P.BRIEF_HOLD - 1, idle=30) == first and builds[0] == 1)
    after_hold = P.brief(now=t0 + P.BRIEF_HOLD, idle=30)
    check("SB1.2 a turn at BRIEF_HOLD gets a new text", after_hold != first and builds[0] == 2)
    t1 = t0 + P.BRIEF_HOLD
    check("SB1.3a idleness inside BRIEF_TTL does not rebuild", P.brief(now=t1 + P.BRIEF_TTL - 1, idle=P.BRIEF_IDLE_REBUILD + 99) == after_hold)
    check("SB1.3b ...just under BRIEF_IDLE_REBUILD of idleness does not rebuild",
          P.brief(now=t1 + P.BRIEF_TTL + 5, idle=P.BRIEF_IDLE_REBUILD - 1) == after_hold and builds[0] == 2)
    idle_rebuilt = P.brief(now=t1 + P.BRIEF_TTL + 6, idle=P.BRIEF_IDLE_REBUILD)
    check("SB1.3c ...and BRIEF_IDLE_REBUILD of idleness rebuilds", idle_rebuilt != after_hold and builds[0] == 3)
    t2 = t1 + P.BRIEF_TTL + 6
    real_idle = P._idle_seconds
    try:
        P._idle_seconds = lambda now: None
        check("SB1.4a an unreadable idle time does not force a rebuild", P.brief(now=t2 + 900) == idle_rebuilt and builds[0] == 3)
        check("SB1.4b ...and the hold still ends", P.brief(now=t2 + P.BRIEF_HOLD) != idle_rebuilt and builds[0] == 4)
    finally:
        P._idle_seconds = real_idle
    n = builds[0]
    P.brief(force=True, now=t2 + P.BRIEF_HOLD + 1, idle=0)
    check("SB1.5 force=True always rebuilds", builds[0] == n + 1)
    with tempfile.TemporaryDirectory() as tmp:
        held = P.brief(now=t2 + P.BRIEF_HOLD + 2, idle=0)
        P.set_block("phone", True, path=os.path.join(tmp, "blocks.json"))
        n = builds[0]
        nxt = P.brief(now=t2 + P.BRIEF_HOLD + 3, idle=0)
        check("SB1.6 his block drops the held brief: the next turn rebuilds", builds[0] == n + 1 and nxt != held)
finally:
    P._build_brief = real_build
    P._brief_cache.update(t=0.0, text="")

real = P.brief(force=True)
check("SB1.7 the real brief says when it was built and how long it holds (Tetsu's condition)",
      (not real) or ("as of " in real and " UTC, held for up to %d minutes" % (P.BRIEF_HOLD // 60) in real), real[:160])

with tempfile.TemporaryDirectory() as tmp:
    persona = os.path.join(tmp, "persona.json")
    flips = [0]

    def changing(now):
        flips[0] += 1
        return "What is true today: teacher's queue: %d row(s) waiting | phone: last check-in 12:%02d" % (flips[0], flips[0])
    try:
        P._build_brief = changing
        P._brief_cache.update(t=0.0, text="")
        base = 2_000_000.0
        msgs = []
        for i, dt in enumerate((0, 90, 240, 600, 1200, P.BRIEF_HOLD - 5)):
            P._brief_cache_now = base + dt
            b = P.brief(now=base + dt, idle=60)
            msgs.append(P.compose_system("FIXED", path=persona, with_brief=False) + "\n\n" + b)
        check("SB1.8 the standing message is byte-identical across six turns inside the hold while the records change",
              len(set(msgs)) == 1 and flips[0] == 1, "distinct=%d builds=%d" % (len(set(msgs)), flips[0]))
    finally:
        P._build_brief = real_build
        P._brief_cache.update(t=0.0, text="")

print("SB1: %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
