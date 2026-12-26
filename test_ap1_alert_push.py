#!/usr/bin/env python3
"""AP1 (A367, 2026-10-17): what the watchdog pushes to his phone is a held-down state change, not a log line.

His words: "yes turn alert push on". Pushing each rendered ALERT line would have sent about 1,250 a day. These checks
pin the gate that makes push worth having: one identity per condition, a 3-round hold-down each way, the phone's
heartbeat backoff left out, and delivery that never breaks a round. Pure: no node, no network, no outbox written.

2026-12-24: AP1.14 to AP1.23 pin what a week of his absence would have hidden: a condition whose repair does not help is
told once, a reading that failed is not an end, and a restart neither repeats nor forgets what he was told.
2026-12-25: AP1.25 to AP1.28: a repair that holds for a round or two has ended nothing, and "told" means a channel took it.

    python test_ap1_alert_push.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_watchdog as W  # noqa: E402

RESULTS = []


def check(label, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}" + ("" if ok else f"   -- {detail}"))


def main():
    print("AP1 -- alert push sends starts and clears, held down")
    sr = "highway: sweep_red is present and run_full_sweep held -- no targeted re-run since this sweep"
    sr2 = "highway: sweep_red is present and rerun_unclean refused -- quarantined: measured not fixing it 2 times"
    check("AP1.1 one identity per highway condition, whatever its remedy note says",
          W.alert_identity(sr) == W.alert_identity(sr2) == "highway: sweep_red", (W.alert_identity(sr), W.alert_identity(sr2)))
    check("AP1.2 node lines keep their node and kind, digits ignored",
          W.alert_identity("node C: silent for 3612 s") == W.alert_identity("node C: silent for 3672 s")
          and W.alert_identity("node C: silent for 3612 s") != W.alert_identity("node B: silent for 3612 s"))

    g = W.PushGate(hold=3)
    out = [g.observe([sr]), g.observe([sr2])]
    check("AP1.3 under the hold-down nothing is sent (2 rounds present)", out == [[], []], out)
    third = g.observe([sr])
    check("AP1.4 the third round present sends exactly one 'started'", len(third) == 1 and third[0].startswith("ALERT started: "), third)
    more = [g.observe([sr2]) for _ in range(40)]
    check("AP1.5 a standing condition is not repeated (40 more rounds, wording changing: nothing sent)",
          all(m == [] for m in more), [m for m in more if m])
    gone = [g.observe([]) for _ in range(3)]
    check("AP1.6 cleared only after 3 rounds absent, once", gone[:2] == [[], []] and gone[2] == ["CLEARED: highway: sweep_red"], gone)

    g2 = W.PushGate(hold=3)
    flap = []
    for i in range(30):                            # present 2 rounds, gone 1: a rolling restart pattern
        flap += g2.observe(["node C down"] if i % 3 != 2 else [])
    check("AP1.7 a condition that never lasts 3 rounds is never sent (30 rounds of flapping)", flap == [], flap)

    g3 = W.PushGate(hold=3)
    backoff = "node A: 1 peer(s) unreachable -- heartbeats backed off"
    sent = [g3.observe([backoff]) for _ in range(10)]
    check("AP1.8 the phone peer's heartbeat backoff is left out (phone_silent is its alert)", all(s == [] for s in sent), sent)

    g4 = W.PushGate(hold=3)
    twice = [g4.observe(["node C down"]) for _ in range(3)] + [g4.observe([]) for _ in range(3)] + [g4.observe(["node C down"]) for _ in range(3)]
    check("AP1.9 a condition that clears and returns is told again", sum(len(x) for x in twice) == 3
          and twice[2] and twice[5] and twice[8], twice)

    said, posted = [], []
    say = lambda text, why, actor: said.append((text, why, actor)) or {"id": "x"}                 # noqa: E731
    post = lambda msg: posted.append(msg) or ("disabled", "no url")                               # noqa: E731
    r = W.deliver(["ALERT started: node C down"], cfg={"direct_line": True}, say=say, post=post)
    check("AP1.10 direct_line on: the message goes to the direct line with a reason and the watchdog as actor",
          said == [("ALERT started: node C down", "watchdog alert (A367)", "watchdog")] and r == [("direct_line", "sent", "")], (said, r))
    said.clear()
    r = W.deliver(["ALERT started: node C down"], cfg={}, say=say, post=post)
    check("AP1.11 direct_line off: nothing goes to the direct line", said == [] and r == [], (said, r))
    boom = lambda text, why, actor: 1 / 0                                                          # noqa: E731
    r = W.deliver(["x"], cfg={"direct_line": True}, say=boom, post=post)
    check("AP1.12 a failing channel never raises (a round is never broken by its alerting)", r == [("direct_line", "failed", "ZeroDivisionError")], r)
    check("AP1.13 the config reader treats a missing or broken file as off",
          W.push_config(os.path.join(HERE, "no_such_alert_push.json")) == {})

    tried = "highway: sweep_red is present and run_full_sweep refused -- quarantined: measured not fixing it 2 times"
    waits = "highway: sweep_red still present; run_full_sweep last refused at 2026-12-14T13:18:02Z -- nothing done this pass"
    g5, sent = W.PushGate(hold=3, standing_hold=170), []
    for i in range(1000):                          # tried once an hour, "still present" in between: the 12-14 shape
        sent += [(i + 1, m) for m in (g5.observe([tried]) if i % 48 == 0 else g5.observe([], [waits]))]
    check("AP1.14 a condition whose repair does not help is told once, at the standing hold, with its alert text",
          len(sent) == 1 and sent[0][0] == 170 and tried in sent[0][1] and "no repair here has ended it" in sent[0][1], sent)
    gone = [g5.observe([]) for _ in range(3)]
    check("AP1.15 ...and its end is told once", gone == [[], [], ["CLEARED: highway: sweep_red"]], gone)
    g6, sent = W.PushGate(), []
    for i in range(1000):                          # there for 100 rounds, repaired, away for 20
        sent += g6.observe([tried] if i % 120 == 0 else [], [waits] if 0 < i % 120 < 100 else [])
    check("AP1.16 a condition a repair ends inside the standing hold is never sent", sent == [], sent)
    g7, sent = W.PushGate(), []
    for i in range(1000):                          # the strike rule: one alert in every third round of a node that stays down
        sent += g7.observe(["node A down"] if i % 3 == 2 else [], ["node A down"])
    check("AP1.17 a node that stays down although it is restarted is told once", len(sent) == 1 and "node A down" in sent[0], sent)

    g8 = W.PushGate(hold=3)
    for _ in range(3):
        g8.observe([sr])
    blind = W._unmeasured_in(["highway: sweep_red could not be measured -- {}"])
    dark = [g8.observe([], (), blind) for _ in range(20)]
    check("AP1.18 a reading that failed is not an end: nothing is called over while nobody could look", all(d == [] for d in dark), dark)
    seen_again = [g8.observe([sr]) for _ in range(5)]
    gone = [g8.observe([], (), W._unmeasured_in(["highway: mirror_lag could not be measured -- {}"])) for _ in range(3)]
    check("AP1.19 ...nor is it told again when the reading returns, and another condition's failed reading hides nothing",
          all(s == [] for s in seen_again) and gone[2] == ["CLEARED: highway: sweep_red"], (seen_again, gone))
    paused = W._unmeasured_in(["highway: PAUSED (his word) -- sensing only. Present now: sweep_red"])
    check("AP1.20 a paused highway ends no highway condition; a node line is not the highway's",
          paused("highway: sweep_red") and not paused("node a down"))

    state = os.path.join(tempfile.mkdtemp(prefix="ap1_"), "logs", "push_gate.json")
    g9 = W.PushGate(hold=3)
    for _ in range(3):
        g9.observe([sr], ["highway: mirror_lag still present; x last refused at y -- nothing done this pass"])
    saved = g9.save(state)
    g10 = W.PushGate(hold=3, standing_hold=6)
    loaded = g10.load(state)
    after = [g10.observe([sr], ["highway: mirror_lag still present; x last refused at y -- nothing done this pass"]) for _ in range(3)]
    check("AP1.21 a restart repeats nothing he was told, and the count of a standing condition goes on",
          saved and loaded and after[:2] == [[], []] and len(after[2]) == 1 and "mirror_lag" in after[2][0], after)
    gone = [g10.observe([]) for _ in range(3)]
    check("AP1.22 the end of a condition told by the process before is told", "CLEARED: highway: sweep_red" in gone[2], gone)
    with open(state, "w", encoding="utf-8") as fh:
        fh.write('{"told": [')
    g11 = W.PushGate()
    check("AP1.23 a damaged or missing state starts empty and raises nothing",
          g11.load(state) is False and g11.load(state + ".none") is False and g11.observe([sr]) == [])
    check("AP1.24 a new build or source hash is not a new condition",
          W.alert_identity("phone phone: running 0.9.1+3c63844, and build 0.9.2+a1e0cbd is here and")
          == W.alert_identity("phone phone: running 0.9.1+4d74955, and build 0.9.2+d0d0f1a is here and"))

    g12, sent = W.PushGate(), []
    for i in range(1000):                          # repaired every twenty rounds, and back after two
        sent += [m for m in g12.observe([tried] if i % 20 == 2 else [], [waits] if i % 20 > 2 else [])]
    check("AP1.25 a repair that holds for two rounds at a time has ended nothing: he is told once",
          len(sent) == 1 and sent[0].startswith("STILL THERE after 170 rounds"), sent)
    g13 = W.PushGate(hold=3)
    first = [g13.observe([sr]) for _ in range(3)][2]
    g13.take_back(first[0])
    again = g13.observe([], [waits])               # by now its repair waits: a round without an alert of its own
    quiet = [g13.observe([], [waits]) for _ in range(3)]
    over = [g13.observe([]) for _ in range(3)][2]
    g13.take_back(over[0])
    over2, after = g13.observe([]), [g13.observe([]) for _ in range(3)]
    check("AP1.26 a start and an end that no channel took are said again in the next round, then no more",
          again == first == ["ALERT started: " + sr] and quiet == [[]] * 3
          and over2 == over == ["CLEARED: highway: sweep_red"] and after == [[]] * 3, (first, again, quiet, over, over2, after))
    g14 = W.PushGate(hold=3)
    g14.take_back([g14.observe([sr]) for _ in range(3)][2][0])
    gone = [g14.observe([]) for _ in range(5)] + [g14.observe([sr]) for _ in range(2)]
    check("AP1.27 one that was over before a channel took it is not told, neither its start nor its end", gone == [[]] * 7, gone)
    nobody = W._unmeasured_in(["phone check-ins unreadable: JSONDecodeError"])
    check("AP1.28 the phone's silence is not over because its check-ins could not be read; the highway's pass runs without them "
          "since 2026-12-24, and the end of a condition of its own is told",
          nobody(W.alert_identity("phone phone: silent since 2026-12-24T22:13:07-0500")) and not nobody("highway: sweep_red")
          and not nobody("node a: down"))

    n, good = len(RESULTS), sum(RESULTS)
    print(f"AP1: {good}/{n} passed")
    return 0 if good == n else 1


if __name__ == "__main__":
    sys.exit(main())
