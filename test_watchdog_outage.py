#!/usr/bin/env python3
"""
test_watchdog_outage.py -- what the watchdog does when the mesh is gone, and
which warnings it has agreed not to shout about.

Both behaviours were found by a real outage on 2026-09-06 and both are the
kind that fail silently: a watchdog that never quite reaches its third strike
looks identical to a watchdog that is working, and a suppression pattern that
stops matching turns a documented non-event into permanent noise, which is how
an operator learns to ignore alerts.

Offline: `health` and `start_node` are stubbed, no node is contacted and none
is started, and the highway is fenced (A244, below).

Run:  python test_watchdog_outage.py
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_watchdog as W          # noqa: E402
import covenant_highway as _HW         # noqa: E402

FAILS = []
RAN = []


def check(cond, label):
    RAN.append(bool(cond))
    print(("ok    " if cond else "FAIL  ") + label)
    if not cond:
        FAILS.append(label)


_started = []
W.start_node = lambda n: _started.append(n["id"])
W.log = lambda level, msg: None
# Nor is anything else of this machine asked (2026-12-25): every pass read mycelium() and anomalies() of the nodes that run
# HERE, 26 requests a run, and some runs in a row were a rate_limit_rejection spike on their owner's line.
for _f in ("tend_seal_service", "tend_earn_service", "tend_tetsu_plane", "tend_pending"):
    setattr(W, _f, lambda *a, **k: "not in this suite")
W.mycelium = W.anomalies = lambda *a, **k: (None, "not in this suite")
OK = {"warnings": [], "chain_height": 9, "peers": 1, "version": "v8.40", "judge": "quorum(x)"}

# THE HIGHWAY IS FENCED (2026-10-04, A244). one_pass() ends by running
# covenant_highway.run_once, and stubbing health and start_node does not reach
# it: in the production tree, run by hand, that pass ACTS (restart_nodes ->
# rolling_restart, among others). highway_may_act() keeps a staged copy dry;
# nothing kept this tree's own hand run dry. The spy takes every call. The
# tripwire sits on sense(), the REAL run_once's first call, which nothing else
# one_pass reaches calls -- so a pass that gets past the spy is stopped before it
# senses or repairs anything, and A244a/b say so.
_passes, _hw_spy, _hw_real = [], [], []


def _hw_run_once(*_a, **k):
    _hw_spy.append(k.get("dry_run"))
    return [], []


def _hw_tripwire(*_a, **_k):
    _hw_real.append(1)
    raise RuntimeError("A244: the REAL covenant_highway.run_once was entered from a suite")


_HW.run_once = _hw_run_once
_HW.sense = _hw_tripwire


def run(health):
    W.health = health
    _started.clear()
    _passes.append(1)
    W.one_pass()
    return sorted(_started)


# --- O: a total outage is not a blip ---------------------------------------
W._fail_counts = {n["id"]: 0 for n in W.NODES}
got = run(lambda port, timeout=8: (None, "connection refused"))
check(got == sorted(n["id"] for n in W.NODES),
      "O1 every node unreachable in one pass restarts all of them immediately")

W._fail_counts = {n["id"]: 0 for n in W.NODES}
one_down = lambda port, timeout=8: ((None, "refused") if port == W.NODES[0]["port"] else (dict(OK), None))
first = run(one_down)
second = run(one_down)
third = run(one_down)
check(first == [] and second == [],
      "O2 a single node blipping is NOT restarted on the first two misses")
check(third == [W.NODES[0]["id"]],
      "O3 ...and is restarted on the third, which is what the strike rule is for")

W._fail_counts = {n["id"]: 0 for n in W.NODES}
run(one_down)
run(lambda port, timeout=8: (dict(OK), None))
check(run(one_down) == [], "O4 a node that comes back resets its own counter")

# --- A244: the highway was reached only through the spy ---------------------
_would_act = sum(1 for d in _hw_spy if d is False)
check(_passes and len(_hw_spy) == len(_passes),
      "A244a every one_pass() reached the highway through the spy "
      "(%d passes, %d spy calls, %d of them would have ACTED)"
      % (len(_passes), len(_hw_spy), _would_act))
check(not _hw_real,
      "A244b the REAL covenant_highway.run_once was never entered (tripwire: %d)"
      % len(_hw_real))

# --- D: only the daemon speaks (2026-12-24) ---------------------------------
# The nightly runs this suite in the live tree. Three passes with one standing alert were enough for the push gate, so
# on 16 nights since 2026-11-02 this file put an alert on his real line. Delivery is replaced here, never reached.
_sent, _real_cfg, _real_deliver = [], W.push_config, W.deliver
W.push_config = lambda path=None: {"direct_line": True}
W.deliver = lambda messages, cfg=None, say=None, post=None: _sent.extend(messages) or []
_warn = dict(OK, warnings=["anomaly spike: ['peer_message_error']"])
for _ in range(5):
    run(lambda port, timeout=8: (dict(_warn), None))
W.push_config, W.deliver = _real_cfg, _real_deliver
check(_sent == [], "D1 five passes with a standing alert, outside the daemon: nothing goes to his line (%d did)" % len(_sent))

# --- L: a ledger fork stands until the next check finds agreement ------------
_tmp = tempfile.mkdtemp(prefix="wdo_")
for _n in list(W.NODES) + [{"db": "nodeA_prod.db.key"}]:
    open(os.path.join(_tmp, _n["db"]), "w").close()
_here, _balance, _round = W.HERE, W.balance, W._self_eval["round"]
W.HERE = _tmp
W.health = lambda port, timeout=8: (dict(OK), None)


def _forked(round_no, reads):
    W._self_eval["round"] = round_no
    W.balance = lambda db, key: reads[db]
    return any(a.startswith("FORK: founder") for a in W.one_pass())


_dbs = [n["db"] for n in W.NODES]
_apart, _agree, _blind = dict(zip(_dbs, (1.0, 2.0, 1.0))), dict.fromkeys(_dbs, 1.0), dict.fromkeys(_dbs)
_E = W.BALANCE_EVERY
got = [_forked(0, _apart), _forked(1, _agree), _forked(_E - 1, _agree), _forked(_E, _blind), _forked(_E + 1, _blind),
       _forked(2 * _E, _agree), _forked(2 * _E + 1, _agree)]
check(got == [True, True, True, True, True, False, False],
      "L1 a FORK stays an alert between two checks and through one that could not read, and ends on agreement (%s)" % got)

# --- T: "told" means a channel took it, and it outlives the process (2026-12-25) -----------------
# As the daemon, with its files in the temp folder; what only the daemon does is replaced first, and no round here is one in
# which it looks at the desk, the model or the self-evaluation.
W._evict_twins, W.refine_background, W.claim_single = lambda: None, lambda *a, **k: [], lambda *a, **k: ("held", "")
W.LOGDIR = os.path.join(_tmp, "logs")
W.PUSH_GATE_STATE, W.SELF_EVAL_STATE = (os.path.join(W.LOGDIR, n) for n in ("push_gate.json", "self_eval_state.json"))
W.push_config = lambda path=None: {"direct_line": _line[0] != "off"}
W._self_eval["persist"] = True
_line, _told = ["up"], []


class _FirstRound(Exception):
    pass


def _first_round():
    raise _FirstRound()


def _restart():
    """A new process: it knows nothing, and the real main() runs up to its first round."""
    W._push_gate, W._daemon_round = W.PushGate(), _first_round
    argv, sys.argv = sys.argv, ["covenant_watchdog.py"]
    try:
        W.main()
    except _FirstRound:
        pass
    finally:
        sys.argv, _HW.DAEMON_READS = argv, False


def _deliver(messages, cfg=None, say=None, post=None):
    if _line[0] == "stopped":
        raise _FirstRound()                                      # the process ends before the message is on the line
    _told.extend(m for m in messages if _line[0] == "up")
    return [("direct_line", "sent" if _line[0] == "up" else "failed", "") for _ in messages]


def _daemon(rounds, about, reads=_agree, due=False, line="up"):
    """What reached him in these rounds about one thing."""
    del _told[:]
    _line[0] = line
    W.balance = lambda db, key: reads[db]
    for _ in range(rounds):
        W._self_eval["round"] = 2 * _E if due else 2 * _E + 1
        W.one_pass()
    return [m for m in _told if about in m.lower()]


W.deliver, W._push_gate = _deliver, W.PushGate()
got = [_daemon(1, "fork", _apart, due=True), _daemon(5, "fork")]
_restart()
got += [_daemon(10, "fork"), _daemon(1, "fork", due=True), _daemon(4, "fork")]
check([[m.split(" balance")[0] for m in g] for g in got] == [[], ["ALERT started: FORK: founder"], [], [], ["CLEARED: fork: founder"]],
      "T1 a FORK is told once, a restart does not call it over, and its end is told when a check finds agreement (%s)" % got)
W._push_gate.forks["nodeZ"] = "FORK: nodeZ balance disagrees across databases -- of a node that is no longer here"
_daemon(1, "fork", due=True)
check(W._push_gate.forks == {}, "T2 a fork of an identity nobody checks any more does not stand for ever")

_spike, _n = "peer_message_error", len(W.NODES)
W.health = lambda port, timeout=8: (dict(_warn), None)
got = [_daemon(6, _spike, line="down"), _daemon(4, _spike), _daemon(6, _spike, line="off")]
W.health = lambda port, timeout=8: (dict(OK), None)
got += [_daemon(6, _spike, line="off"), _daemon(4, _spike)]
check([len(g) for g in got] == [0, _n, 0, 0, _n] and all(m.startswith("ALERT started: node") for m in got[1])
      and all(m.startswith("CLEARED: node") for m in got[4]),
      "T3 what the line did not take, or was said while the push was off, reaches him when it is back, once (%s)" % got)
W.health = lambda port, timeout=8: (dict(_warn), None)
_daemon(2, _spike)
try:
    _daemon(1, _spike, line="stopped")
except _FirstRound:
    pass
_restart()
got = _daemon(4, _spike)
check(len(got) == _n, "T4 a stop between the round and the message costs no message (%s)" % got)

W.health, W._push_gate = (lambda port, timeout=8: (dict(OK), None)), W.PushGate(standing_hold=7)
_HW.run_once = lambda **k: ([], ["highway: mirror_lag still present; resync last refused at 07:26 -- nothing done this pass"])
got = [_daemon(9, "mirror_lag")]
_HW.run_once = lambda **k: ([], ["highway: mirror_lag could not be measured -- {}"])
got += [_daemon(9, "mirror_lag")]
_HW.run_once = _hw_run_once
got += [_daemon(4, "mirror_lag")]
check([len(g) for g in got] == [1, 0, 1] and got[0][0].startswith("STILL THERE after 7 rounds") and got[2] == ["CLEARED: highway: mirror_lag"],
      "T5 through the real round: a repair that only waits is told at the standing hold, a reading that failed ends nothing (%s)" % got)
W._fail_counts, W.health = {n["id"]: 0 for n in W.NODES}, one_down
got = _daemon(12, "node a down")
check(len(got) == 1 and got[0].startswith("STILL THERE after 7 rounds"), "T6 ...and so is a node that is restarted and stays down (%s)" % got)
W.HERE, W.balance, W._self_eval["round"], W._self_eval["persist"] = _here, _balance, _round, False
W.push_config, W.deliver, W._push_gate = _real_cfg, _real_deliver, W.PushGate()

# --- F: the suppression list, matched as substrings ------------------------
LIVE = [
    ("no provider key: the ethics seat is the deferring chain (the distilled students, then HELD unless the policy seats a runner) plus "
     "the semantic judge; a hold fails CLOSED, a clean verdict admits", True,
     "F1 the CURRENT keyless-seat wording is suppressed"),
    ("ethics gate has no provider key and is failing CLOSED -- this node will reject "
     "every transaction", True,
     "F2 ...and so is the wording it replaced, so an old node is not noisy either"),
    ("code sandbox unavailable -- no usable 'fork' start method on this platform (win32)",
     True, "F3 a platform fact that fails closed is suppressed, not shouted every pass"),
    # F4 INVERTED 2026-09-14 (A114). This asserted that "node minted its OWN
    # genesis" is SUPPRESSED, and it was, because /health raised it permanently
    # on the founder: own_genesis asked who SIGNED the genesis rather than
    # whether this node's genesis IS the canonical one, so node A -- whose key
    # signed the genesis B and C adopted -- declared itself unable to converge
    # for ever while running a chain identical to theirs. The mute was the right
    # answer to a false alarm and the wrong answer to a true one.
    #
    # The false alarm is fixed upstream now, so the mute is gone, and this check
    # has to say the opposite or it pins the bug. A node that raises this today
    # genuinely cannot converge with its peers, and the watchdog must alert.
    # The suite was shipped RED by the commit that removed the mute (450bd06):
    # it is registered in covenant_one, it went from green to exit 1, and
    # nothing noticed until an adversarial review ran it. Deleting a
    # suppression is a behaviour change, and the test that named it is part of
    # the change.
    ("node minted its OWN genesis -- it cannot converge with peers", False,
     "F4 the genesis warning ALERTS again (A114: it is no longer a false positive)"),
    ("anomaly spike: ['peer_message_error']", False, "F5 a real anomaly still alerts"),
    ("INSECURE mock judge active -- ethics gate is keyword matching", False,
     "F6 an insecure judge still alerts -- suppression must never reach a safety claim"),
]
for text, want_suppressed, label in LIVE:
    got = any(fp in text for fp in W.FALSE_POSITIVE_WARNINGS)
    check(got is want_suppressed, label)

# --- R: the repairs do not hang on the phone's report (2026-12-24) ----------
# The highway's pass sat inside the try-block of the phone's report: one check-in file that could not be read, and no
# repair ran, with one INFO line that named the phone. Driven through the real one_pass().
import covenant_daily_plan as _DP      # noqa: E402


def _raises(*_a, **_k):
    raise ValueError("a file that cannot be read")


_checkin, _before = _DP.checkin_report, len(_hw_spy)
_DP.checkin_report = _raises
run(lambda port, timeout=8: (dict(OK), None))
_DP.checkin_report = _checkin
check(len(_hw_spy) == _before + 1, "R1 the phone's report cannot be read: the repair pass still runs")
_HW.run_once = _raises
_alerts = W.one_pass()
_HW.run_once = _hw_run_once
check([a for a in _alerts if a.startswith("NO SELF-REPAIR THIS ROUND") and "ValueError" in a],
      "R2 the repair pass itself fails: that is an alert, not one line of information")
check(not [a for a in W.one_pass() if a.startswith("NO SELF-REPAIR")], "R3 ...and a pass that ran raises none")

# --- G: somebody guards the watchdog (2026-12-24) ----------------------------
# The guard heals a dead watchdog and nothing watched the guard. Its log has a line on every pass; the real one_pass()
# reads how old the last one is. Files in a temp folder; the ages are set, not waited for.
import tempfile                        # noqa: E402
import time                            # noqa: E402


def _guard_alerts(age_s, slept=0, rounds=1):
    W.GUARD_LOG = os.path.join(tempfile.mkdtemp(prefix="wdg_"), "guard.log")
    if age_s is not None:
        open(W.GUARD_LOG, "w").close()
        os.utime(W.GUARD_LOG, (time.time() - age_s,) * 2)
    # this process has looked every minute for a day, up to the moment the machine fell asleep
    getattr(W, "_guard_look", {}).update(last=time.time() - 60 - slept, since=time.time() - 86400)
    return [a for _ in range(rounds) for a in W.one_pass() if "GUARDS THE WATCHDOG" in a]


class _Later:
    """The clock, ten minutes on."""
    time = staticmethod(lambda: time.time() + 600)

    def __getattr__(self, name):
        return getattr(time, name)


_guard_log = getattr(W, "GUARD_LOG", None)
check(_guard_alerts(892) == [], "G2 none at 892 s, the guard's longest gap awake since 08-30")
check(_guard_alerts(None) == [], "G3 a tree in which no guard ever ran says nothing")
check(_guard_alerts(25260, slept=25200, rounds=5) == [],
      "G4 the first rounds after seven hours asleep, before the guard's first line: no false alarm")
_said = _guard_alerts(7200)
check(len(_said) == 1, "G1 no line from the guard for two hours: an alert")
W.time = _Later()
check([a for a in W.one_pass() if "GUARDS THE WATCHDOG" in a] == _said,
      "G5 ...in the same words ten minutes later: a number that moves is a new line in the log every round")
W.time = time
getattr(W, "_guard_look", {}).update(last=time.time() - 25200)
_slept = [a for a in W.one_pass() if "GUARDS THE WATCHDOG" in a]
os.utime(W.GUARD_LOG)
check(_slept == _said and [a for a in W.one_pass() if "GUARDS THE WATCHDOG" in a] == [],
      "G6 ...and it still stands after a sleep, until the guard writes a line")
_told = W._push_gate._told


def _started(told, age=7200):
    """The first round of a watchdog that has just started, beside a guard.log `age` s old. `told`: what he was told."""
    os.utime(W.GUARD_LOG, (time.time() - age,) * 2)
    getattr(W, "_guard_look", {}).update(last=None, since=0.0, gone=None)
    W._push_gate._told = told
    return len([a for a in W.one_pass() if "GUARDS THE WATCHDOG" in a])


_guard_alerts(7200)
_ids = {W.alert_identity(a) for a in _said}
_starts = _started(set()), _started(set(_ids)), _started(set(_ids), age=60)
W._push_gate._told = _told
check(_starts[:2] == (0, 1), "G7 a watchdog that has just started cannot tell sleep from silence and says nothing; but when he "
                             "has been told, a restart does not call it over")
check(_starts[2] == 0, "G8 ...unless the guard is back: it may be the guard that started this watchdog")
W.GUARD_LOG = _guard_log

print()
if FAILS:
    print(f"{len(FAILS)} FAILED:")
    for f in FAILS:
        print("  -", f)
    sys.exit(1)
print(f"WATCHDOG OUTAGE: {len(RAN)}/{len(RAN)} passed (offline; no node contacted, none started, highway fenced)")
