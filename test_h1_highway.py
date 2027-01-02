#!/usr/bin/env python3
"""
test_h1_highway.py -- H1 (2026-09-16): the mycelial highway's five invariants.

WHAT THE HIGHWAY IS. covenant_highway.py senses conditions on this machine,
repairs the ones it is allowed to repair, and shares what worked as an OFFER to
peers over the tailnet. The whole design rests on five promises about what it
will not do. A promise in a docstring is worth nothing, so each one here is
mutation-tested: the guard is removed and the refusal must DISAPPEAR, then put
back and the refusal must return. A guard nobody has watched fail is not a
guard (M31, and the 35-of-36 fake guards of 2026-09-09).

THE FIVE
  H1a  class. The ENGINE refuses PROPOSE_ONLY -- it does not trust each remedy
       to refuse on its own. The refused remedy's function is never entered.
  H1b  an operator's explicit choice (ops/OPERATOR_CHOICES.json) is untouchable.
       A125: a fix of mine silently overrode a scope he had chosen, and only a
       full sweep found it.
  H1c  stateless, or an undo on record. Anything else is refused.
  H1d  no node may be COMMANDED. A peer reporting a condition changes nothing:
       the receiving node measures for itself and declines when it is absent.
  H1e  a remedy measured failing twice is quarantined, and a later success
       clears it. The "bot that learns" is this counter and nothing more.

AND TWO AUDITS OF THE REGISTRY ITSELF
  H1f  every AUTO_REVERSIBLE remedy is stateless or carries an undo, and every
       remedy declares mutual benefit with BOTH gains and cost. A benefit
       block listing only gains is advertising.
  H1g  a refusal under H1a is not a dead end: the row carries what was
       measured, the mutual-benefit block, and what the covenant's own running
       seat said about doing it -- including HELD reported as held, because an
       "I don't know" read as a No is an abstention turned into a veto.
  H1h  a report shares detector names, states and outcome counts -- no paths,
       no file contents, no money, no people.

    python test_h1_highway.py
"""
from __future__ import annotations

import inspect
import json
import os
import re
import sys
import socket as _fsock
import tempfile
import time

# ---- A501: the network fence (installed before anything under test is imported) ----
# A493 measured that this suite reached whatever services the machine it runs on
# happens to serve: on the operator's PC the LIVE nodes A/B/C (5000/5020/5060), the
# headscale and git-host ports, the model on 8081, the failover pair 8771/8772, the
# test-mesh ports, and two HTTPS reads (threefold, the public CI). On a CI runner the
# same calls were refused, at ~2 s each on Windows, so H1's duration and inputs
# depended on the machine. The fence makes every run look like CI, at once: a connect
# goes through only to a socket THIS process bound (H1's own throwaway servers);
# anything else is refused immediately and counted, and a non-local name is not
# looked up. No check's assertion changes: CI already ran all of them with every
# outward call refused (Ubuntu lanes green), and the fence only makes that the rule.
_FENCE = {"on": True, "own": set(), "refused": [], "real_out": []}
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "0.0.0.0", "", "::"}
_f_orig_bind = _fsock.socket.bind
_f_orig_connect = _fsock.socket.connect
_f_orig_connect_ex = _fsock.socket.connect_ex
_f_orig_getaddrinfo = _fsock.getaddrinfo


def _f_bind(self, addr):
    out = _f_orig_bind(self, addr)
    try:
        _FENCE["own"].add(self.getsockname()[1])
    except OSError:
        pass
    return out


def _f_allowed(addr):
    if not isinstance(addr, tuple) or len(addr) < 2:
        return True                                   # AF_UNIX and the like: not the network
    return str(addr[0]) in _LOCAL_HOSTS and addr[1] in _FENCE["own"]


def _f_connect(self, addr):
    if _f_allowed(addr):
        return _f_orig_connect(self, addr)
    if _FENCE["on"]:
        _FENCE["refused"].append(addr[:2])
        raise ConnectionRefusedError(111, "refused by H1's network fence (A501): %r" % (addr[:2],))
    _FENCE["real_out"].append(addr[:2])
    return _f_orig_connect(self, addr)


def _f_connect_ex(self, addr):
    if _f_allowed(addr):
        return _f_orig_connect_ex(self, addr)
    if _FENCE["on"]:
        _FENCE["refused"].append(addr[:2])
        return 111                                    # nonzero: "not listening", as on a CI runner
    _FENCE["real_out"].append(addr[:2])
    return _f_orig_connect_ex(self, addr)


def _f_getaddrinfo(host, *a, **k):
    h = host.decode() if isinstance(host, bytes) else host
    if _FENCE["on"] and h is not None and str(h) not in _LOCAL_HOSTS:
        _FENCE["refused"].append((str(h), a[0] if a else None))
        raise _fsock.gaierror(_fsock.EAI_NONAME, "not looked up: H1's network fence (A501)")
    return _f_orig_getaddrinfo(host, *a, **k)


_fsock.socket.bind = _f_bind
_fsock.socket.connect = _f_connect
_fsock.socket.connect_ex = _f_connect_ex
_fsock.getaddrinfo = _f_getaddrinfo

import covenant_highway as H  # noqa: E402  (after the fence, on purpose)
import covenant_gateway_attest as _GA  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__)) or "."

# A501: the real detectors that this suite sweeps write two gitignored files in ops/. One is the gateway's
# holds and its 15-minute stamp (A475): a test run that wrote it stopped the LIVE gateway check from
# measuring for 15 minutes. The other is the threefold witness's cache. Point the gateway's at a temp
# file (H1 already does this for the threefold cache where it drives it), and check at the end that
# neither live file changed. A third since 2026-12-24, the end dates of the links: a visit this suite's
# fence refuses, written down there, puts the live watchdog's next visit off by 12 hours.
_GA.STATE = tempfile.mktemp(suffix="_gateway_attest_state.json")
_LIVE_OPS_FILES = [os.path.join(HERE, "ops", "gateway_attest_state.json"), H.THREEFOLD_CACHE, H.LINK_DATES]
H.LINK_DATES = tempfile.mktemp(suffix="_link_dates.json")


def _f_stat(p):
    try:
        st = os.stat(p)
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


_LIVE_OPS_BEFORE = {p: _f_stat(p) for p in _LIVE_OPS_FILES}

results = []


def check(label, ok, detail=""):
    results.append((label, bool(ok)))
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  -- {detail}" if detail else ""))


def tmp_ledger():
    return tempfile.mktemp(suffix="_highway.jsonl")


def present(measured=None):
    return {"state": H.PRESENT, "measured": measured or {"why": "a fixture"}}


def spy_remedy(calls, ok=True):
    def fn(measured, dry_run=True):
        calls.append({"measured": measured, "dry_run": dry_run})
        return ok, "spy ran"
    return fn


def main():
    # Every pass this suite drives saves its sensed states (save_last_sense, 2026-09-25); they go
    # to a temp file, never the live ops/highway_last_sense.json the PC page reads.
    os.environ["COVENANT_HIGHWAY_LAST_SENSE"] = tempfile.mktemp(suffix="_h1_last_sense.json")
    # ---- H1a: the engine refuses the class, and the function is never entered
    calls = []
    real = dict(H.REMEDIES["install_on_phone"])
    try:
        H.REMEDIES["install_on_phone"] = dict(real, fn=spy_remedy(calls))
        led = tmp_ledger()
        row = H.apply_remedy("install_on_phone", present(), "app_build_gap",
                             dry_run=False, ledger=led, cooldown_s=0)
        check("H1a a PROPOSE_ONLY remedy is not executed", row["outcome"] == "proposed", row["outcome"])
        check("H1a ...and its function is never entered", not calls, str(calls))

        # MUTATION: the same remedy, same function, CLASS changed -- and its
        # subject changed too, because two separate guards refuse this remedy
        # and a mutation that isolates neither proves nothing. The class is
        # what H1a is about; the subject is H1i's, below.
        H.REMEDIES["install_on_phone"] = dict(real, fn=spy_remedy(calls), klass=H.AUTO_REVERSIBLE,
                                              kind="stateless", touches=["a temp file"])
        row = H.apply_remedy("install_on_phone", present(), "app_build_gap",
                             dry_run=False, ledger=led, cooldown_s=0)
        check("H1a mutation: class flipped -> the engine runs it", bool(calls) and row["outcome"] != "proposed",
              "%s calls=%d" % (row["outcome"], len(calls)))
    finally:
        H.REMEDIES["install_on_phone"] = real

    # ---- H1b: an operator's choice is untouchable
    calls = []
    real_rl = dict(H.REMEDIES["rotate_log"])
    try:
        H.REMEDIES["rotate_log"] = dict(real_rl, fn=spy_remedy(calls))
        led = tmp_ledger()
        row = H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=False, cooldown_s=0, ledger=led,
                             choices={"logs": "I want the full log kept for the audit"})
        check("H1b a remedy that touches an operator's choice refuses",
              row["outcome"] == "refused" and "operator chose" in row.get("why", ""), row.get("why", ""))
        check("H1b ...without entering the remedy", not calls, str(calls))
        # MUTATION: the choice is withdrawn.
        row = H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=False, cooldown_s=0, ledger=led, choices={})
        check("H1b mutation: choice withdrawn -> it proceeds", bool(calls), row["outcome"])
    finally:
        H.REMEDIES["rotate_log"] = real_rl

    # ---- H1c: stateless, or an undo on record
    calls = []
    H.REMEDIES["_fixture_no_undo"] = {"fn": spy_remedy(calls), "klass": H.AUTO_REVERSIBLE,
                                      "for": ["log_bloat"], "kind": "undoable", "touches": [],
                                      "benefit": {"gains": ["x"], "cost": ["y"], "irreversible": []}}
    try:
        led = tmp_ledger()
        row = H.apply_remedy("_fixture_no_undo", present(), "log_bloat", dry_run=False,
                             ledger=led, choices={}, cooldown_s=0)
        check("H1c a state-changing remedy with no undo refuses",
              row["outcome"] == "refused" and "undo" in row.get("why", ""), row.get("why", ""))
        check("H1c ...without entering the remedy", not calls, str(calls))
        H.REMEDIES["_fixture_no_undo"]["undo"] = "put it back"
        row = H.apply_remedy("_fixture_no_undo", present(), "log_bloat", dry_run=False,
                             ledger=led, choices={}, cooldown_s=0)
        check("H1c mutation: an undo on record -> it proceeds", bool(calls), row["outcome"])
    finally:
        H.REMEDIES.pop("_fixture_no_undo", None)

    # ---- H1d: no node may be commanded
    calls = []
    real_det = H.DETECTORS.get("log_bloat")
    real_rl = dict(H.REMEDIES["rotate_log"])
    try:
        H.REMEDIES["rotate_log"] = dict(real_rl, fn=spy_remedy(calls))
        H.DETECTORS["log_bloat"] = lambda health=None: {"state": H.ABSENT, "measured": {"fixture": True}}
        led = tmp_ledger()
        out = H.ingest({"node": "peer", "conditions": {"log_bloat": H.PRESENT}},
                       dry_run=False, ledger=led, cooldown_s=0)
        did = out["did"][0]
        check("H1d a peer's PRESENT is declined when this node measures ABSENT",
              did["action"] == "declined", json.dumps(did))
        check("H1d ...and nothing ran on the peer's word", not calls, str(calls))
        # MUTATION: the condition really is present here.
        H.DETECTORS["log_bloat"] = lambda health=None: {"state": H.PRESENT, "measured": {"fixture": True}}
        out = H.ingest({"node": "peer", "conditions": {"log_bloat": H.PRESENT}},
                       dry_run=False, ledger=led, cooldown_s=0)
        check("H1d mutation: present HERE too -> this node acts, on its own measurement",
              bool(calls), json.dumps(out["did"]))
    finally:
        H.REMEDIES["rotate_log"] = real_rl
        if real_det:
            H.DETECTORS["log_bloat"] = real_det

    # ---- H1e: quarantine after two measured failures, cleared by a success
    led = tmp_ledger()
    for _ in range(2):
        H.write_ledger({"remedy": "rotate_log", "outcome": "did not fix"}, led)
    check("H1e two measured failures quarantine a remedy", H.quarantined("rotate_log", led))
    row = H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=True, ledger=led, choices={}, cooldown_s=0)
    check("H1e ...and the engine refuses it, saying why",
          row["outcome"] == "refused" and "quarantin" in row.get("why", ""), row.get("why", ""))
    H.write_ledger({"remedy": "rotate_log", "outcome": "fixed"}, led)
    check("H1e mutation: a later success clears the quarantine", not H.quarantined("rotate_log", led))

    # ---- H1qp: probation (A293). A quarantine whose last failure is a day old gets ONE attempt a day.
    ledp = tmp_ledger()
    _old = time.time() - H.PROBATION_AFTER_S - 600
    for k in range(2):
        H.write_ledger({"remedy": "rotate_log", "outcome": "did not fix", "at": _old + k}, ledp)
    st_old, _ = H.quarantine_state("rotate_log", ledp)
    rowp = H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=True, ledger=ledp, choices={}, cooldown_s=0)
    H.write_ledger({"remedy": "rotate_log", "outcome": "did not fix", "at": time.time()}, ledp)
    st_failed, _ = H.quarantine_state("rotate_log", ledp)
    H.write_ledger({"remedy": "rotate_log", "outcome": "fixed", "at": time.time()}, ledp)
    st_fixed, _ = H.quarantine_state("rotate_log", ledp)
    ledr = tmp_ledger()
    for k in range(2):
        H.write_ledger({"remedy": "rotate_log", "outcome": "did not fix", "at": time.time() - 3600 + k}, ledr)
    st_recent, _ = H.quarantine_state("rotate_log", ledr)
    check("H1qp a quarantine a day old is on probation: one attempt runs, marked as such; a failure renews the "
          "quarantine; a success clears it; failures an hour old stay quarantined",
          st_old == "probation" and rowp.get("outcome") != "refused" and "A293" in str(rowp.get("probation"))
          and st_failed == "quarantined" and st_fixed == "ok" and st_recent == "quarantined",
          (st_old, rowp.get("outcome"), rowp.get("probation"), st_failed, st_fixed, st_recent))

    # ---- H1f: the registry audits
    bad_undo = [n for n, r in H.REMEDIES.items()
                if r["klass"] == H.AUTO_REVERSIBLE and r.get("kind") != "stateless" and not r.get("undo")]
    check("H1f every AUTO_REVERSIBLE remedy is stateless or has an undo", not bad_undo, str(bad_undo))
    thin = [n for n, r in H.REMEDIES.items()
            if not (r.get("benefit", {}).get("gains") and r.get("benefit", {}).get("cost"))]
    check("H1f every remedy declares BOTH gains and cost", not thin, str(thin))
    no_det = [n for n, r in H.REMEDIES.items() if not set(r["for"]) & set(H.DETECTORS)]
    check("H1f every remedy answers a detector that exists", not no_det, str(no_det))

    # ---- H1g: the refusal is a referral, with the running seat's own words
    led = tmp_ledger()
    row = H.apply_remedy("install_on_phone", present({"alerts": ["the phone is two builds behind"]}),
                         "app_build_gap", dry_run=True, ledger=led, choices={}, cooldown_s=0)
    cov = row.get("covenant", {})
    check("H1g the proposal carries what was measured", bool(row.get("measured")), json.dumps(row.get("measured"))[:80])
    check("H1g ...the mutual benefit, cost included",
          bool(row.get("mutual_benefit", {}).get("cost")), json.dumps(row.get("mutual_benefit"))[:80])
    check("H1g ...and the covenant's own seat, named and quoted",
          bool(cov.get("seat")) and bool(cov.get("said")) and cov.get("principles_put_to_it", 0) > 0,
          json.dumps(cov)[:120])
    check("H1g a HELD seat is reported as held, never as a refusal",
          cov.get("verdict") in ("held -- no finding", "clean", "flagged for review", H.UNKNOWN),
          str(cov.get("verdict")))

    # ---- H1h: a report is narrow
    rep = H.report(node_id="test", health={"A": None, "B": None, "C": None}, ledger=led)
    blob = json.dumps(rep)
    leaks = [w for w in (os.sep + "Users", "holdings", "balance", "pubkey", "BEGIN ", ".db", ".key")
             if w in blob]
    check("H1h a report carries no path, key, database or money word", not leaks, str(leaks))
    check("H1h ...and says out loud that it is an offer",
          "not an instruction" in rep.get("offer", ""), rep.get("offer", ""))
    check("H1h ...naming states only, not measurements",
          all(v in (H.PRESENT, H.ABSENT, H.UNKNOWN) for v in rep["conditions"].values()),
          json.dumps(rep["conditions"]))

    # ---- H1i: the line that does not move, whatever class a remedy claims
    calls = []
    real = dict(H.REMEDIES["install_on_phone"])
    try:
        # The class is flipped to the executable one AND made stateless, so the
        # only thing left refusing is what it TOUCHES.
        H.REMEDIES["install_on_phone"] = dict(real, fn=spy_remedy(calls),
                                              klass=H.AUTO_REVERSIBLE, kind="stateless")
        led = tmp_ledger()
        row = H.apply_remedy("install_on_phone", present(), "app_build_gap",
                             dry_run=False, cooldown_s=0, ledger=led, choices={})
        check("H1i a remedy touching the phone refuses even as AUTO_REVERSIBLE",
              row["outcome"] == "proposed" and not calls, "%s calls=%d" % (row["outcome"], len(calls)))
        check("H1i ...and says which subject it crossed",
              "phone" in row.get("why", ""), row.get("why", ""))
        # MUTATION: the same remedy, same class, touching something ordinary.
        H.REMEDIES["install_on_phone"] = dict(real, fn=spy_remedy(calls), klass=H.AUTO_REVERSIBLE,
                                              kind="stateless", touches=["a temp file"])
        row = H.apply_remedy("install_on_phone", present(), "app_build_gap",
                             dry_run=False, cooldown_s=0, ledger=led, choices={})
        check("H1i mutation: touching nothing protected -> it runs", bool(calls), row["outcome"])
        protected = [w for w in ("money", "trader", "rule", "judge", "phone", "key")
                     if w not in H.NEVER_AUTOMATIC]
        check("H1i money, the trader, the rules, the seats, the phone and keys are all on the line",
              not protected, str(protected))
    finally:
        H.REMEDIES["install_on_phone"] = real

    # ---- H1j: the pass does not kill its own caller
    #
    # A160 (2026-09-20): THIS CHECK WAS KILLING THE PRODUCTION WATCHDOG. Two
    # remedies are registered for watchdog_stale and only one was a stub; the
    # other, schedule_watchdog_restart, ran for real from the sweep's staged
    # copy, and its detached restarter stopped every process whose command
    # line carried the bare filename -- the production watchdog included --
    # then started a replacement from the temporary directory the sweep was
    # about to delete. Seven watchdog deaths sat in the last ninety seconds of
    # a sweep before anyone looked. So now: EVERY remedy for the condition is
    # a spy, subprocess is fenced so nothing can spawn even if a future remedy
    # is added unstubbed, and the fence is checked, not assumed.
    import subprocess as _sp
    calls, sched, spawned = [], [], []

    class _NoSpawn(object):
        def __init__(self, args, **kw):
            spawned.append(("Popen", args))
            self.pid = 0

        def poll(self):
            return None

    def _no_run(args, **kw):
        spawned.append(("run", args))
        return _sp.CompletedProcess(args, 0, "", "")

    real_rw = dict(H.REMEDIES["restart_watchdog"])
    real_sw = dict(H.REMEDIES["schedule_watchdog_restart"])
    real_det = H.DETECTORS.get("watchdog_stale")
    real_popen, real_run = _sp.Popen, _sp.run
    try:
        H.REMEDIES["restart_watchdog"] = dict(real_rw, fn=spy_remedy(calls))
        H.REMEDIES["schedule_watchdog_restart"] = dict(real_sw, fn=spy_remedy(sched))
        _sp.Popen, _sp.run = _NoSpawn, _no_run
        H.DETECTORS["watchdog_stale"] = lambda health=None: {"state": H.PRESENT, "measured": {"fixture": True}}
        led = tmp_ledger()
        only = {"watchdog_stale": H.DETECTORS["watchdog_stale"]}
        saved, H.DETECTORS = H.DETECTORS, only
        try:
            H.run_once(dry_run=False, ledger=led, cooldown_s=0)
            check("H1j run_once excludes the watchdog's own restart by default", not calls, str(calls))
            check("H1j the scheduled (detached) restart is the one it may use on itself", bool(sched), str(len(sched)))
            H.run_once(dry_run=False, exclude=(), ledger=led, cooldown_s=0)
            check("H1j mutation: asked for explicitly, it runs", bool(calls), str(len(calls)))
            unstubbed = [n for n, r in H.REMEDIES.items()
                         if "watchdog_stale" in r["for"] and r["fn"].__name__ != "fn"]
            check("H1j every remedy registered for watchdog_stale is a stub in this test",
                  not unstubbed, str(unstubbed))
            check("H1j nothing real was spawned by either pass -- the production watchdog "
                  "is not this test's to stop", not spawned, str(spawned)[:200])
        finally:
            H.DETECTORS = saved
    finally:
        _sp.Popen, _sp.run = real_popen, real_run
        H.REMEDIES["restart_watchdog"] = real_rw
        H.REMEDIES["schedule_watchdog_restart"] = real_sw
        if real_det:
            H.DETECTORS["watchdog_stale"] = real_det

    # ---- H1m: the hourly cooldown, learned from the first live hour
    calls = []
    real_rl = dict(H.REMEDIES["rotate_log"])
    try:
        H.REMEDIES["rotate_log"] = dict(real_rl, fn=spy_remedy(calls))
        led = tmp_ledger()
        H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=False, ledger=led, choices={})
        row2 = H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=False, ledger=led, choices={})
        rows = [r for r in H.read_ledger(led) if r.get("remedy") == "rotate_log"]
        check("H1m an identical attempt inside the hour is not repeated",
              len(calls) == 1 and row2.get("repeat") is True, "calls=%d repeat=%s" % (len(calls), row2.get("repeat")))
        check("H1m ...and writes no second row -- the ledger records changes, not ticks",
              len(rows) == 1, "%d rows" % len(rows))
        row3 = H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=False, ledger=led,
                              choices={}, cooldown_s=0)
        check("H1m mutation: asked for explicitly (cooldown_s=0) it runs again",
              len(calls) == 2 and not row3.get("repeat"), "calls=%d" % len(calls))
        # H1m2 (2026-09-25): a DRY RUN is not an attempt. A rehearsal row held the real
        # node restart for an hour on the live ledger (18:45:50). Both ways: a dry row does
        # not hold a real run; it still holds another dry run, so rehearsals stay quiet.
        led2 = tmp_ledger()
        H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=True, ledger=led2, choices={})
        n0 = len(calls)
        real_after_dry = H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=False, ledger=led2, choices={})
        check("H1m2 a real repair is not held by a rehearsal's row: it runs",
              len(calls) == n0 + 1 and not real_after_dry.get("repeat"), "calls=%d repeat=%s" % (len(calls) - n0, real_after_dry.get("repeat")))
        led3 = tmp_ledger()
        H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=True, ledger=led3, choices={})
        dry_again = H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=True, ledger=led3, choices={})
        check("H1m2 ...while a second rehearsal inside the hour is still held (no second row)",
              dry_again.get("repeat") is True and len(H.read_ledger(led3)) == 1, dry_again.get("repeat"))
    finally:
        H.REMEDIES["rotate_log"] = real_rl

    # ---- H1o: a remedy whose effect is asynchronous is not graded on the spot
    calls = []
    H.REMEDIES["_fixture_async"] = {"fn": spy_remedy(calls), "klass": H.AUTO_REVERSIBLE,
                                    "for": ["log_bloat"], "kind": "stateless", "async": True,
                                    "touches": ["a build runner"],
                                    "benefit": {"gains": ["x"], "cost": ["y"], "irreversible": []}}
    real_det = H.DETECTORS.get("log_bloat")
    try:
        H.DETECTORS["log_bloat"] = lambda health=None: {"state": H.PRESENT, "measured": {}}
        led = tmp_ledger()
        r1 = H.apply_remedy("_fixture_async", present(), "log_bloat", dry_run=False,
                            ledger=led, choices={}, cooldown_s=0)
        r2 = H.apply_remedy("_fixture_async", present(), "log_bloat", dry_run=False,
                            ledger=led, choices={}, cooldown_s=0)
        check("H1o an async remedy records 'started', not a grade",
              r1["outcome"] == "started" and r2["outcome"] == "started",
              "%s, %s" % (r1["outcome"], r2["outcome"]))
        check("H1o ...so two runs do not quarantine a remedy that works",
              not H.quarantined("_fixture_async", led))
        # MUTATION: drop the async flag and the same two runs condemn it, which
        # is exactly what happened to fetch_build on its first live hour.
        H.REMEDIES["_fixture_async"].pop("async")
        H.apply_remedy("_fixture_async", present(), "log_bloat", dry_run=False,
                       ledger=led, choices={}, cooldown_s=0)
        H.apply_remedy("_fixture_async", present(), "log_bloat", dry_run=False,
                       ledger=led, choices={}, cooldown_s=0)
        check("H1o mutation: graded on the spot, two runs quarantine it",
              H.quarantined("_fixture_async", led))

        # ---- H1x (2026-09-19): a remedy that DECLINES is graded "held", never
        # "did not fix". Every quarantine in the live ledger that day was a
        # correct refusal graded as a failure (rehash_bundle: "uncommitted
        # tracked changes"; restart_nodes: "already on the disk source").
        H.REMEDIES["_fixture_decline"] = {"fn": lambda m, dry_run=False: (False, "declined: the tree is dirty"),
                                          "klass": H.AUTO_REVERSIBLE, "for": ["log_bloat"], "kind": "stateless",
                                          "touches": ["nothing"],
                                          "benefit": {"gains": ["x"], "cost": ["y"], "irreversible": []}}
        led2 = tmp_ledger()
        d1 = H.apply_remedy("_fixture_decline", present(), "log_bloat", dry_run=False, ledger=led2, choices={}, cooldown_s=0)
        d2 = H.apply_remedy("_fixture_decline", present(), "log_bloat", dry_run=False, ledger=led2, choices={}, cooldown_s=0)
        check("H1x a remedy that returns ran=False is graded 'held', with the condition still on the record",
              d1["outcome"] == "held" and d2["outcome"] == "held" and d1.get("after") == H.PRESENT and d1.get("ran") is False,
              (d1.get("outcome"), d1.get("after"), d1.get("ran")))
        check("H1x ...and two declines do not quarantine it", not H.quarantined("_fixture_decline", led2))
        # MUTATION: the same remedy claiming it RAN (True) with the condition still
        # PRESENT is the real failure, graded as before, and two of them quarantine.
        H.REMEDIES["_fixture_decline"]["fn"] = lambda m, dry_run=False: (True, "ran, changed nothing")
        m1 = H.apply_remedy("_fixture_decline", present(), "log_bloat", dry_run=False, ledger=led2, choices={}, cooldown_s=0)
        H.apply_remedy("_fixture_decline", present(), "log_bloat", dry_run=False, ledger=led2, choices={}, cooldown_s=0)
        check("H1x mutation: ran=True with the condition still PRESENT is 'did not fix', and two of them quarantine",
              m1["outcome"] == "did not fix" and H.quarantined("_fixture_decline", led2), m1.get("outcome"))
        H.REMEDIES.pop("_fixture_decline", None)

        # The same function, graded differently per condition: synchronous for
        # one, asynchronous for the other. fetch_build is both -- it clears
        # build_stale_on_pc at once, and phone_build_behind_core only after the
        # runner has finished building.
        H.REMEDIES["_fixture_async"]["for"] = ["log_bloat", "height_lag"]
        H.REMEDIES["_fixture_async"]["async_for"] = ["height_lag"]
        led2 = tmp_ledger()
        sync_row = H.apply_remedy("_fixture_async", present(), "log_bloat", dry_run=False,
                                  ledger=led2, choices={}, cooldown_s=0)
        async_row = H.apply_remedy("_fixture_async", present(), "height_lag", dry_run=False,
                                   ledger=led2, choices={}, cooldown_s=0)
        check("H1o one remedy, graded synchronously for one condition and not the other",
              sync_row["outcome"] == "did not fix" and async_row["outcome"] == "started",
              "%s / %s" % (sync_row["outcome"], async_row["outcome"]))
    finally:
        H.REMEDIES.pop("_fixture_async", None)
        if real_det:
            H.DETECTORS["log_bloat"] = real_det

    # ---- H1u: a pass that did nothing must not report someone else's action
    calls = []
    real_rl = dict(H.REMEDIES["rotate_log"])
    real_det = H.DETECTORS.get("log_bloat")
    saved_dets = H.DETECTORS
    try:
        H.REMEDIES["rotate_log"] = dict(real_rl, fn=spy_remedy(calls))
        H.DETECTORS = {"log_bloat": lambda health=None: {"state": H.PRESENT, "measured": {}}}
        led = tmp_ledger()
        a1, i1 = H.run_once(dry_run=False, ledger=led, cooldown_s=0)      # really acts
        a2, i2 = H.run_once(dry_run=False, ledger=led)                    # cooled down
        check("H1u the second pass does not run the remedy again", len(calls) == 1, "calls=%d" % len(calls))
        check("H1u ...and says nothing was done, instead of repeating the first pass's detail",
              any("nothing done this pass" in x for x in i2) and not a2,
              (i2[0] if i2 else "") + " | alerts=" + str(a2)[:60])
        check("H1u ...and the ledger gains no row for a pass that did nothing",
              len([r for r in H.read_ledger(led) if r.get("remedy") == "rotate_log"]) == 1,
              str(len(H.read_ledger(led))))
    finally:
        H.DETECTORS = saved_dets
        H.REMEDIES["rotate_log"] = real_rl
        if real_det:
            H.DETECTORS["log_bloat"] = real_det

    # ---- H1t: a node that rate-limits is ANSWERING (A115), and it cost a restart
    #
    # At 11:22 today this detector called three healthy nodes "down" because
    # they 429'd health probes I was sending too fast, and the engine reached
    # for restart_nodes on a live mesh. rolling_restart.py refused -- "node A
    # ALIVE but rate-limiting (429) -- asked too often, not down ... restarted
    # nothing" -- so nothing was lost, and the save was theirs, not mine.
    up = {"chain_height": 28, "source_sha256": "ddfaaa9f704f00"}
    limited = H.detect_node_down({"A": up, "B": {"http": 429}, "C": up})
    dead = H.detect_node_down({"A": None, "B": {"http": 429}, "C": up})
    fine = H.detect_node_down({"A": up, "B": up, "C": up})
    check("H1t a 429 is not death -- UNKNOWN, never PRESENT",
          limited["state"] == H.UNKNOWN and limited["measured"]["down"] == [],
          json.dumps(limited)[:120])
    check("H1t ...so nothing is restarted on account of it",
          limited["state"] != H.PRESENT, limited["state"])
    check("H1t mutation: a socket that does not answer IS down, and only that node",
          dead["state"] == H.PRESENT and dead["measured"]["down"] == ["A"],
          json.dumps(dead["measured"])[:120])
    check("H1t three healthy nodes are healthy", fine["state"] == H.ABSENT, json.dumps(fine)[:90])
    drift = H.detect_source_drift({"A": up, "B": {"http": 429}, "C": up})
    check("H1t a node that could not be read is not counted as drifted either",
          "B" not in drift["measured"].get("live", {}) and "B" not in drift["measured"].get("drifted", []),
          json.dumps(drift["measured"])[:120])
    # H1aa (2026-09-25, "everything we do must be designed to run independently"): a node on the
    # right core whose imports changed under it is drift too, so the watchdog restarts it
    # without a person. Both ways, against the real disk fingerprints.
    import covenant_watchdog as _W
    _disk, _imp = _W.disk_source_sha12(), _W.disk_imports_sha12()
    _same = {"source_sha256": _disk, "imports_sha12": _imp, "chain_height": 5}
    _stale = dict(_same, imports_sha12="000000000000")
    d_same = H.detect_source_drift({"A": _same, "B": _same, "C": _same})
    d_imp = H.detect_source_drift({"A": _same, "B": _stale, "C": _same})
    check("H1aa a node on the disk core whose imports changed under it is drift (PRESENT, that node only)",
          d_imp["state"] == H.PRESENT and d_imp["measured"]["imports_drifted"] == ["B"] and d_imp["measured"]["drifted"] == ["B"],
          json.dumps(d_imp["measured"])[:160])
    check("H1aa ...and three nodes current on core and imports are ABSENT", d_same["state"] == H.ABSENT, json.dumps(d_same["measured"])[:160])
    lag = H.detect_height_lag({"A": up, "B": {"http": 429}, "C": up})
    check("H1t ...nor as a height of zero",
          lag["measured"]["heights"].get("B") is None, json.dumps(lag["measured"])[:110])

    # ---- H1s: the watchdog can replace itself without killing its own round
    sched = H.REMEDIES.get("schedule_watchdog_restart", {})
    check("H1s a remedy exists that the scheduled pass may use on the watchdog",
          bool(sched) and sched.get("klass") == H.AUTO_REVERSIBLE and sched.get("async"),
          json.dumps({k: v for k, v in sched.items() if k != "fn"})[:120])
    check("H1s ...and it is NOT the one the watchdog must exclude",
          "schedule_watchdog_restart" not in ("restart_watchdog",),
          "run_once's default exclude is restart_watchdog only")
    import subprocess as _sp
    real_popen = _sp.Popen

    class DeadProc:
        pid = 1234

        def poll(self):
            return 1                      # exited immediately: nothing was scheduled

    try:
        _sp.Popen = lambda *a, **k: DeadProc()
        ok, why = H.remedy_schedule_watchdog_restart({}, dry_run=False)
        check("H1s a restarter that dies on the spot is reported as a failure, not 'scheduled'",
              not ok and "exited immediately" in why, why[:80])
    finally:
        _sp.Popen = real_popen

    # ---- H1r: the manifest is rewritten only over a clean tree
    # A255 (2026-10-04): "clean" is now verify_bundle's own answer
    # (--write-if-clean=HEAD: every HASHED file as HEAD holds it), not a
    # `git status` count that included the outputs it never hashes. H1r pins
    # that the highway OBEYS that answer; test_a255_runtime_outputs.py U*
    # pins that the answer is right, against real git in a scratch repository.
    import subprocess
    real_run = subprocess.run
    seen = {}

    def fake_run(cmd, *a, **k):
        seen.setdefault("calls", []).append(list(cmd))
        rc, out = seen.get("answer", (0, "wrote MANIFEST.sha256"))
        if rc == 0 and "--dry" not in cmd:
            seen["wrote"] = seen.get("wrote", 0) + 1
        class R:
            returncode, stdout, stderr = rc, out, ""
        return R()

    try:
        subprocess.run = fake_run
        seen["answer"] = (3, "left alone: 2 hashed file(s) on disk differ from HEAD (covenant_highway.py, "
                             "docs/HIGHWAY.md) -- a manifest written now would describe content no commit contains")
        ok, why = H.remedy_rehash_bundle({}, dry_run=False)
        check("H1r a dirty tree refuses the rehash -- a manifest would describe nothing that exists",
              not ok and "left alone" in why and "covenant_highway.py" in why and not seen.get("wrote"), why[:90])
        check("H1r ...and it asks verify_bundle against HEAD, not against an index no commit is using",
              any("--write-if-clean=HEAD" in c for c in seen["calls"]), str(seen["calls"][-1:])[:120])
        seen["answer"] = (0, "wrote MANIFEST.sha256 over 900 files")
        ok, why = H.remedy_rehash_bundle({}, dry_run=False)
        check("H1r mutation: a clean tree -> it writes, exactly once",
              ok and seen.get("wrote") == 1, why[:90])
        seen["calls"] = []
        ok, why = H.remedy_rehash_bundle({}, dry_run=True)
        check("H1r a dry run passes --dry and writes nothing",
              ok and seen.get("wrote") == 1 and all("--dry" in c for c in seen["calls"]), str(seen["calls"])[:120])
    finally:
        subprocess.run = real_run

    # ---- H1q: "running != deployed" covers the modules, not just the file
    files = H._watchdog_module_files()
    names = [os.path.basename(f) for f in files]
    check("H1q the staleness check watches the watchdog's imports, not only itself",
          "covenant_watchdog.py" in names and "covenant_highway.py" in names and len(names) > 2,
          str(names[:6]))
    check("H1q ...and reads them from the source, so a new import is covered the day it lands",
          "covenant_daily_plan.py" in names, str(names[:6]))

    # ---- H1q2 (A504, 2026-11-29): the import GRAPH, not one level of it.
    # The watchdog that started 2026-11-23T11:40:12Z ran an older copy of covenant_gateway_attest until the next
    # start on 2026-11-29T05:23:17Z, and held SMOL's and PHI's pins on a tolerance the file on disk no longer had.
    # The module is imported inside a function of covenant_highway and named nowhere in covenant_watchdog.py, and
    # the list was the watchdog's file plus the covenant_* names in it. `as_written` is that rule, kept here so the
    # gap it left is SHOWN on every run rather than remembered: it must miss what the graph finds.
    def as_written(here):
        src = os.path.join(here, "covenant_watchdog.py")
        out = [src]
        for name in sorted(set(re.findall(r"import\s+(covenant_[a-z0-9_]+)", open(src, encoding="utf-8").read()))):
            f = os.path.join(here, name + ".py")
            if os.path.exists(f):
                out.append(f)
        return out

    old_names = [os.path.basename(f) for f in as_written(H.HERE)]
    check("H1q2 a module the highway imports inside a function is watched (the gateway-attest case)",
          "covenant_gateway_attest.py" in names, "%d files" % len(names))
    check("H1q2 ...and the one-level rule as written did not watch it -- the gap, shown",
          "covenant_gateway_attest.py" not in old_names and "covenant_highway.py" in old_names, str(len(old_names)))
    check("H1q2 nothing the one-level rule watched is dropped, no file twice, the watchdog first",
          set(old_names) <= set(names) and len(names) == len(set(names)) and names[0] == "covenant_watchdog.py",
          str(sorted(set(old_names) - set(names))))
    fx = tempfile.mkdtemp(prefix="h1q2_")
    for fname, body in (
            ("covenant_watchdog.py", "import covenant_fxa\n"),
            ("covenant_fxa.py", "def f():\n    import covenant_fxb\n    from fx_plain import x\n    import covenant_fxe\n"),
            ("covenant_fxb.py", "import importlib\nm = importlib.import_module('covenant_fxc')\n"
                                "# import covenant_fxd\ns = 'import covenant_fxd'\n"),
            ("covenant_fxc.py", "import json\nimport covenant_watchdog\nimport covenant_fxa\n"),
            ("covenant_fxd.py", "x = 1\n"),
            ("covenant_fxe.py", "def broken(:\n"),
            ("fx_plain.py", "x = 1\n")):
        with open(os.path.join(fx, fname), "w", encoding="utf-8") as fh:
            fh.write(body)
    got = sorted(os.path.basename(f) for f in H._watchdog_module_files(fx))
    check("H1q2 fixture: a lazy import, a literal importlib name and a module without the covenant_ prefix are found",
          got == ["covenant_fxa.py", "covenant_fxb.py", "covenant_fxc.py", "covenant_fxe.py", "covenant_watchdog.py",
                  "fx_plain.py"], str(got))
    check("H1q2 fixture: a name in a comment or a string is not an import; a cycle ends",
          "covenant_fxd.py" not in got and got.count("covenant_watchdog.py") == 1, str(got))
    check("H1q2 fixture: a file that does not parse is still watched itself",
          "covenant_fxe.py" in got, str(got))
    old_got = sorted(os.path.basename(f) for f in as_written(fx))
    check("H1q2 fixture, the other way: the one-level rule sees only the direct import",
          old_got == ["covenant_fxa.py", "covenant_watchdog.py"], str(old_got))
    # What the list is FOR: the newest file decides "stale". A lazy import written after the others must be it.
    _late = os.path.getmtime(os.path.join(fx, "covenant_watchdog.py")) + 1000
    os.utime(os.path.join(fx, "covenant_fxb.py"), (_late, _late))
    newest = lambda fs: max((os.path.getmtime(f), os.path.basename(f)) for f in fs)[1]     # noqa: E731
    check("H1q2 fixture: a lazy import written later is the newest file under the graph, and is not under the old rule",
          newest(H._watchdog_module_files(fx)) == "covenant_fxb.py" and newest(as_written(fx)) != "covenant_fxb.py",
          "%s / %s" % (newest(H._watchdog_module_files(fx)), newest(as_written(fx))))
    # THE DETECTOR ITSELF, both ways, on the fixture: a process start time is handed in, so no process is looked up
    # and the verdict line is the one a live pass runs. covenant_fxb is the lazy import, written at _late.
    st_red = H.detect_watchdog_stale(here=fx, started=_late - 500)
    check("H1q2 detector: a lazily imported module written AFTER the process started -> PRESENT, and it is named",
          st_red["state"] == H.PRESENT and st_red["measured"].get("newest_file") == "covenant_fxb.py"
          and st_red["measured"].get("watched_files") == 6, json.dumps(st_red)[:160])
    st_green = H.detect_watchdog_stale(here=fx, started=_late + 500)
    check("H1q2 detector, the other way: the same tree, a process started after that write -> ABSENT",
          st_green["state"] == H.ABSENT and st_green["measured"].get("stale_by_s") == -500.0,
          json.dumps(st_green)[:160])
    check("H1q2 ...and under the one-level rule every watched file is older than that first start: it was silent",
          max(os.path.getmtime(f) for f in as_written(fx)) < _late - 500,
          "%.1f s before the start" % (_late - 500 - max(os.path.getmtime(f) for f in as_written(fx))))
    # The parse is cached by (mtime, size). A file that changes must be read again, or the cache is the stale copy.
    with open(os.path.join(fx, "covenant_fxa.py"), "w", encoding="utf-8") as fh:
        fh.write("x = 1\n")
    os.utime(os.path.join(fx, "covenant_fxa.py"), (_late + 5, _late + 5))
    got2 = sorted(os.path.basename(f) for f in H._watchdog_module_files(fx))
    check("H1q2 fixture: when the import is removed from the file, the list follows (the cache is not the stale copy)",
          got2 == ["covenant_fxa.py", "covenant_watchdog.py"], str(got2))

    st = H.detect_watchdog_stale()
    check("H1q it reports a state it can defend, and names the file it measured",
          st["state"] in (H.PRESENT, H.ABSENT, H.UNKNOWN)
          and (st["state"] == H.UNKNOWN or "newest_file" in st["measured"]),
          json.dumps(st)[:140])
    check("H1q no watchdog running is UNKNOWN, never ABSENT -- unknown is not pass",
          st["state"] != H.ABSENT or st["measured"].get("running", 0) >= 1,
          json.dumps(st["measured"])[:120])

    # ---- H1p: a remedy that spends his money asks for a longer budget
    calls = []
    real_d = dict(H.REMEDIES["dispatch_phone_build"])
    try:
        H.REMEDIES["dispatch_phone_build"] = dict(real_d, fn=spy_remedy(calls))
        led = tmp_ledger()
        H.apply_remedy("dispatch_phone_build", present(), "phone_build_behind_core",
                       dry_run=False, ledger=led, choices={})
        # Two hours later by the ledger's own clock: the global hour would let
        # this through; the remedy's own day must not.
        rows = H.read_ledger(led)
        rows[-1]["at"] = rows[-1]["at"] - 7200
        with open(led, "w", encoding="utf-8") as fh:
            for r_ in rows:
                fh.write(json.dumps(r_) + chr(10))
        again = H.apply_remedy("dispatch_phone_build", present(), "phone_build_behind_core",
                               dry_run=False, ledger=led, choices={})
        check("H1p a CI dispatch is not repeated two hours later -- it has a daily budget",
              len(calls) == 1 and again.get("repeat") is True,
              "calls=%d repeat=%s" % (len(calls), again.get("repeat")))
        check("H1p ...and that budget is declared on the remedy, not hidden in the engine",
              H.REMEDIES["dispatch_phone_build"].get("cooldown_s", 0) >= 86400,
              str(real_d.get("cooldown_s")))
        # And a person cannot wave the budget away: cooldown_s=0 skips the
        # global hour, never a remedy's declared day.
        manual = H.apply_remedy("dispatch_phone_build", present(), "phone_build_behind_core",
                                dry_run=False, ledger=led, choices={}, cooldown_s=0)
        check("H1p a person typing --repair cannot spend the budget again",
              len(calls) == 1 and manual.get("repeat") is True,
              "calls=%d repeat=%s" % (len(calls), manual.get("repeat")))
        check("H1p ...while a remedy with no declared budget still obeys the person",
              H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=True,
                             ledger=led, choices={}, cooldown_s=0).get("repeat") is not True)
        check("H1p ...and its cost is declared where a person reads it",
              any("Actions" in c or "minute" in c for c in real_d["benefit"]["cost"]),
              str(real_d["benefit"]["cost"]))
    finally:
        H.REMEDIES["dispatch_phone_build"] = real_d

    # ---- H1nz: a remedy's own noise window (A286, 2026-10-06) -----------------
    calls_w = []
    real_w = dict(H.REMEDIES["schedule_watchdog_restart"])
    try:
        H.REMEDIES["schedule_watchdog_restart"] = dict(real_w, fn=spy_remedy(calls_w))
        led_w = tmp_ledger()

        def _age(led, s):
            rows_ = H.read_ledger(led)
            rows_[-1]["at"] = rows_[-1]["at"] - s
            with open(led, "w", encoding="utf-8") as fh:
                for r_ in rows_:
                    fh.write(json.dumps(r_) + chr(10))
        H.apply_remedy("schedule_watchdog_restart", present(), "watchdog_stale", dry_run=False, ledger=led_w, choices={})
        _age(led_w, 600)
        soon = H.apply_remedy("schedule_watchdog_restart", present(), "watchdog_stale", dry_run=False, ledger=led_w, choices={})
        _age(led_w, 400)
        later = H.apply_remedy("schedule_watchdog_restart", present(), "watchdog_stale", dry_run=False, ledger=led_w, choices={})
        check("H1nz the watchdog restart waits out its own 15 min (not the engine's hour): 10 min later a repeat, 16 min later it runs",
              soon.get("repeat") is True and later.get("repeat") is not True and len(calls_w) == 2,
              (soon.get("repeat"), later.get("repeat"), len(calls_w)))
        led_r = tmp_ledger()
        H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=False, ledger=led_r, choices={})
        _age(led_r, 1000)
        r_hour = H.apply_remedy("rotate_log", present(), "log_bloat", dry_run=False, ledger=led_r, choices={})
        check("H1nz ...while a remedy that declares none keeps the engine's hour", r_hour.get("repeat") is True, r_hour.get("repeat"))
    finally:
        H.REMEDIES["schedule_watchdog_restart"] = real_w

    # ---- H1n: a quarantine is cleared on the record, never by forgetting
    led = tmp_ledger()
    for _ in range(2):
        H.write_ledger({"remedy": "fetch_build", "outcome": "did not fix"}, led)
    check("H1n two failures quarantine it", H.quarantined("fetch_build", led))
    H.recalibrate("fetch_build", "graded against the wrong condition", led)
    check("H1n recalibrate() clears it", not H.quarantined("fetch_build", led))
    kept = [r for r in H.read_ledger(led) if r.get("outcome") == "did not fix"]
    said = [r for r in H.read_ledger(led) if r.get("outcome") == "recalibrated"]
    check("H1n ...and the failures are still in the file, with the reason beside them",
          len(kept) == 2 and len(said) == 1 and said[0].get("why"), "%d kept, %d notes" % (len(kept), len(said)))

    # ---- H1k / H1l: the wire
    import covenant_unified_v8 as cov
    import covenant_daily_plan as dp
    m = cov.CovenantUnifiedMaster("H1", host="127.0.0.1", port=5393, p2p_port=5394,
                                  db_path=tempfile.mktemp(suffix="_h1.db"))
    m.add_genesis_block()
    m.node.sentinel = cov.ReasoningSentinel(cov.MockJudge(), cov.DIVINE_PRINCIPLES)
    client = m.api.app.test_client()

    r = client.get("/hwy/state", environ_base={"REMOTE_ADDR": "192.168.1.50"})
    check("H1k /hwy/state refuses a LAN address", r.status_code == 403, str(r.status_code))
    r = client.get("/hwy/state", environ_base={"REMOTE_ADDR": "100.72.0.10"})
    body = r.get_json() or {}
    check("H1k /hwy/state answers the tailnet", r.status_code == 200, str(r.status_code))
    check("H1k ...with states and a recent-row shape, nothing wider",
          isinstance(body.get("state", {}).get("conditions"), dict)
          and all(set(row) <= {"t", "remedy", "detector", "outcome", "why"}
                  for row in body.get("recent", [])),
          json.dumps(body)[:120])

    r = client.post("/hwy/report", data=json.dumps({"node": "peer", "conditions": {}}),
                    environ_base={"REMOTE_ADDR": "100.72.0.10"})
    check("H1l /hwy/report refuses an unsigned offer", r.status_code == 403, str(r.status_code))

    seen = {}
    real_ingest, real_verify = H.ingest, dp.verify_signed
    try:
        H.ingest = lambda peer, dry_run=True, ledger=None: seen.update(dry_run=dry_run, peer=peer) or {"did": []}
        dp.verify_signed = lambda *a, **k: (True, "test-peer")
        import base64 as _b64
        hdrs = {"X-Operator-Pubkey": _b64.b64encode(b"-----BEGIN PUBLIC KEY-----\\n").decode()}
        r = client.post("/hwy/report", data=json.dumps({"node": "peer", "conditions": {"log_bloat": H.PRESENT}}),
                        headers=hdrs, environ_base={"REMOTE_ADDR": "100.72.0.10"})
        check("H1l a signed offer is accepted", r.status_code == 200, str(r.status_code))
        check("H1l ...and is considered with dry_run FORCED true -- a packet cannot make this node act",
              seen.get("dry_run") is True, json.dumps(seen)[:120])
        check("H1l ...and the answer says so", "acted on nothing" in ((r.get_json() or {}).get("note", "")),
              (r.get_json() or {}).get("note", ""))
    finally:
        H.ingest, dp.verify_signed = real_ingest, real_verify

    # ---- H1w: the three the audit below caught as undriven
    #
    # held_core_drift, manifest_stale and resync_held_core were registered and
    # never once exercised by a test. Each reads another program's exit code,
    # which is the easiest thing in this file to get backwards, so each is
    # driven both ways with that program stubbed.
    import subprocess as _sp2
    real_run2 = _sp2.run
    stub = {}

    class R3:
        def __init__(self, rc=0, out=""):
            self.returncode, self.stdout, self.stderr = rc, out, ""

    try:
        _sp2.run = lambda cmd, *a, **k: R3(stub.get("rc", 0), stub.get("out", ""))
        # A214b: this detector no longer shells out -- it was 2.20 s of the
        # highway's 10.78 s of sensing, nearly all of it re-parsing thirteen
        # copies of a 12,700-line core, every sixty seconds. It calls
        # held_core_check() in process now, so this drives THAT seam, the
        # detector's own. A stub of subprocess.run would pass here while
        # measuring nothing, which is exactly the A65 shape this file exists
        # to refuse.
        d1 = H.detect_held_core_drift(check=lambda: (1, "held copies: OUT OF SYNC"))
        d0 = H.detect_held_core_drift(check=lambda: (0, "held copies: in sync"))
        check("H1w held_core_drift reads the sync tool's exit code, both ways",
              d1["state"] == H.PRESENT and d0["state"] == H.ABSENT,
              "%s / %s" % (d1["state"], d0["state"]))

        stub.update(rc=1, out="CHANGED/MISSING  covenant_highway.py\n613 in manifest, 1 changed")
        m1 = H.detect_manifest_stale()
        stub.update(rc=0, out="613 in manifest, 0 changed or missing")
        m0 = H.detect_manifest_stale()
        check("H1w manifest_stale reads verify_bundle both ways and names the file",
              m1["state"] == H.PRESENT and m0["state"] == H.ABSENT
              and m1["measured"]["changed"] == ["covenant_highway.py"],
              "%s / %s / %s" % (m1["state"], m0["state"], m1["measured"].get("changed")))

        ok_dry, why_dry = H.remedy_resync_held_core({}, dry_run=True)
        stub.update(rc=0, out="synced")
        ok_run, _ = H.remedy_resync_held_core({}, dry_run=False)
        check("H1w resync_held_core says what it would do, and reports the tool's result",
              ok_dry and "would run" in why_dry and ok_run, why_dry[:60])
    finally:
        _sp2.run = real_run2

    # ---- H1w: the two youngest registrations, driven HERE as well ----------
    #
    # sweep_red and rerun_unclean arrived 2026-09-17 and H1v caught them with
    # no coverage in this file, which is exactly what H1v is for. The full
    # behavioural pinning is test_p25_sweep_red.py (21 checks). These drive
    # them here so the registry and this suite cannot drift apart -- and so
    # H1v is satisfied by COVERAGE and not by the string appearing in a
    # comment, which would be answering a guard by typing its trigger.
    r_sr = H.detect_sweep_red()
    check("H1w sweep_red returns a real state and carries its measurement",
          r_sr["state"] in (H.PRESENT, H.ABSENT, H.UNKNOWN)
          and isinstance(r_sr.get("measured"), dict), r_sr)
    ok_rr, why_rr = H.remedy_rerun_unclean({"unclean": []}, dry_run=True)
    check("H1w rerun_unclean REFUSES a red that named no unclean suite -- a "
          "genuinely failing check is not a re-run's business",
          ok_rr is False, why_rr)
    ok_rr2, why_rr2 = H.remedy_rerun_unclean({"unclean": ["test_x.py"]},
                                             dry_run=True)
    check("H1w ...and a dry run says what it WOULD do without doing it",
          ok_rr2 is True and "would re-run" in why_rr2, why_rr2)

    # ---- H1ci: public_ci_red (A232), with a stub API and a fixed clock -----
    # H1v drives the real one against the network; these pin its behaviour
    # without it, each way.
    _t0 = 1790000000.0

    def _run(i, concl, hours_ago, status="completed"):
        return {"id": i, "head_sha": "%07x" % i + "0" * 33, "event": "push", "status": status,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_t0 - hours_ago * 3600)),
                "conclusion": concl, "html_url": "https://example.test/run/%d" % i}

    def _api(runs, lines, calls):
        def get(path):
            calls.append(path)
            if "/actions/workflows/" in path:
                return {"workflow_runs": runs}
            if path.endswith("/jobs"):
                return {"jobs": [{"id": 11, "conclusion": "success"}, {"id": 12, "conclusion": "failure"}]}
            if "/check-runs/12/annotations" in path:
                return [{"title": "", "message": "Node.js 20 is deprecated"},
                        {"title": "covenant_one.py --ci", "message": "~".join(lines)}]
            return []
        return get

    def _down(path):
        raise OSError("offline")

    # Every call below passes a stub `tell`: the real one writes the direct line to his phone.
    _told = []

    def _tell(text, why):
        _told.append(text)
        return {"id": "stub"}

    _cdir = tempfile.mkdtemp(prefix="h1ci_")
    _red = [_run(9, "cancelled", 0.1), _run(8, "failure", 0.5), _run(7, "failure", 1.5),
            _run(6, "success", 3.0), _run(5, "failure", 4.0)]
    _ann = ["RESULT: FAIL. Something is wrong and it is named above.",
            "suites not clean    1  -> test_pv1_provenance.py",
            "      | FAIL  PV1.6 a file outside the tree entirely is foreign"]
    # A260, second cycle (2026-10-05): a change of verdict is told only when a SECOND read, CI_RETRY_S later,
    # agrees. Every check below that expects him to be told now takes two reads; the first read alone is pinned.
    _R = H.CI_RETRY_S + 1
    _calls = []
    r_one = H.detect_public_ci_red(get=_api(_red, _ann, _calls), now=_t0,
                                   cache=os.path.join(_cdir, "red.json"), tell=_tell)
    check("H1ci A260 ONE read of red tells him nothing: the confirmed state (green, none told) stands, the change "
          "is pending and the next read is brought forward",
          r_one["state"] == H.ABSENT and "unconfirmed" in r_one["measured"] and not _told
          and json.load(open(os.path.join(_cdir, "red.json")))["next_at"] <= _t0 + H.CI_RETRY_S,
          (r_one["state"], r_one["measured"].get("unconfirmed"), _told))
    r_ci = H.detect_public_ci_red(get=_api(_red, _ann, _calls), now=_t0 + _R,
                                  cache=os.path.join(_cdir, "red.json"), tell=_tell)
    m_ci = r_ci["measured"]
    check("H1ci the newest FINISHED run on main failed -> PRESENT: the cancelled one skipped, the failing check named "
          "from the public annotation, the red counted back to the last green",
          r_ci["state"] == H.PRESENT and m_ci["newest"]["sha"] == "0000008"
          and "FAIL  PV1.6 a file outside the tree entirely is foreign" in m_ci["failing"] and m_ci["red_runs"] == 2
          and m_ci["red_since_sha"] == "0000007" and m_ci["red_since_is"] == "exact", m_ci)
    check("H1ci ...and it tells him on the direct line, naming the check",
          len(_told) == 1 and "red on main" in _told[0] and "PV1.6" in _told[0], _told)
    _n = len(_calls)
    r_ci2 = H.detect_public_ci_red(get=_api(_red, [], _calls), now=_t0 + _R + 60,
                                   cache=os.path.join(_cdir, "red.json"), tell=_tell)
    check("H1ci within its 30 minutes it asks the API nothing, the annotation was fetched once, and he is not told twice",
          len(_calls) == _n and r_ci2["state"] == H.PRESENT and len(_told) == 1
          and sum(1 for c in _calls if "/annotations" in c) == 1
          and any("PV1.6" in x for x in r_ci2["measured"]["failing"]), (_calls, _told))
    for _dt in (_R + H.CI_EVERY_S + 1, 2 * _R + H.CI_EVERY_S + 1):
        r_ci = H.detect_public_ci_red(get=_api([_run(11, "success", 0.1)] + _red, [], _calls), now=_t0 + _dt,
                                      cache=os.path.join(_cdir, "red.json"), tell=_tell)
    check("H1ci broken the other way: when main turns green (and the next read agrees) he is told once that it is green again",
          r_ci["state"] == H.ABSENT and len(_told) == 2 and "green again" in _told[1], _told)
    for _dt in (0, _R):
        r_ci = H.detect_public_ci_red(get=_api([_run(4, "failure", 0.5), _run(3, "failure", 1.0)], [], []),
                                      now=_t0 + _dt, cache=os.path.join(_cdir, "allred.json"), tell=_tell)
    check("H1ci no green run in the page: the start of the red is said as 'at least', not as exact -- to him too",
          r_ci["state"] == H.PRESENT and r_ci["measured"]["red_since_is"] == "at least"
          and any("at least 2 finished run(s) since 0000003 or earlier" in t for t in _told[-1:]),
          (r_ci["measured"], _told[-1:]))
    _green = [_run(10, "success", 0.5), _run(8, "failure", 1.0)]
    _k = len(_told)
    r_ci = H.detect_public_ci_red(get=_api(_green, [], []), now=_t0, cache=os.path.join(_cdir, "green.json"),
                                  tell=_tell)
    check("H1ci broken the other way: the newest finished run green -> ABSENT, whatever came before it, and nothing said",
          r_ci["state"] == H.ABSENT and len(_told) == _k, r_ci["measured"])
    for _dt in (0, _R):
        r_ci = H.detect_public_ci_red(get=_api([_run(10, "success", 25.0)], [], []), now=_t0 + _dt,
                                      cache=os.path.join(_cdir, "silent.json"), tell=_tell)
    check("H1ci green, but nothing on main finished for 25 h (A548: the limit is a day, was 6 h) -> PRESENT: a missing run is not a passing run",
          r_ci["state"] == H.PRESENT and "missing run" in r_ci["measured"].get("why", ""), r_ci["measured"])
    _k = len(_told)
    for _gap in (12.0, 17.7):                    # 17.7 h: the longest gap on a green main measured 12-09..12-13
        for _dt in (0, _R):
            r_ci = H.detect_public_ci_red(get=_api([_run(12, "success", _gap)], [], []), now=_t0 + _dt,
                                          cache=os.path.join(_cdir, "skipped%d.json" % _gap), tell=_tell)
        check("H1ci a green main whose schedule GitHub skipped for %.1f h -> ABSENT, and nothing said (A548)" % _gap,
              r_ci["state"] == H.ABSENT and len(_told) == _k, r_ci["measured"])
    for _dt in (0, _R):
        r_ci = H.detect_public_ci_red(get=_api([_run(13, "failure", 0.5), _run(12, "success", 17.7)], _ann, []), now=_t0 + _dt,
                                      cache=os.path.join(_cdir, "fails.json"), tell=_tell)
    check("H1ci the wider limit hides no failing run: one that failed half an hour ago is said on the second read",
          r_ci["state"] == H.PRESENT and len(_told) == _k + 1 and "red on main" in _told[-1], (r_ci["measured"], _told[-1:]))
    r_ci = H.detect_public_ci_red(get=_down, now=_t0, cache=os.path.join(_cdir, "none.json"), tell=_tell)
    check("H1ci an API that cannot be read -> UNKNOWN, never ABSENT",
          r_ci["state"] == H.UNKNOWN and "offline" in str(r_ci["measured"].get("error")), r_ci["measured"])
    H.detect_public_ci_red(get=_api(_green, [], []), now=_t0, cache=os.path.join(_cdir, "old.json"), tell=_tell)
    r_ci = H.detect_public_ci_red(get=_down, now=_t0 + 3 * 3600, cache=os.path.join(_cdir, "old.json"), tell=_tell)
    check("H1ci broken the other way: a green read three hours old with the API down is UNKNOWN, not the cached green",
          r_ci["state"] == H.UNKNOWN, r_ci["measured"])
    # A260 (2026-10-05): the API answered this query with a page from nine days earlier, twice in two hours,
    # and he was told "red on main" on a run 215.8 h old. Time on main only moves forward.
    _k = len(_told)
    H.detect_public_ci_red(get=_api([_run(21, "success", 0.5), _run(20, "failure", 1.0)], [], []), now=_t0,
                           cache=os.path.join(_cdir, "stale.json"), tell=_tell)
    r_ci = H.detect_public_ci_red(get=_api([_run(5, "failure", 215.8), _run(4, "success", 216.0)], [], []),
                                  now=_t0 + H.CI_EVERY_S + 1, cache=os.path.join(_cdir, "stale.json"), tell=_tell)
    check("H1ci A260 a page whose newest finished run is OLDER than one already read is refused: the fresher green "
          "stands, the read is named stale, and he is told nothing",
          r_ci["state"] == H.ABSENT and r_ci["measured"]["newest"]["sha"] == "0000015" and len(_told) == _k
          and "stale page" in str(json.load(open(os.path.join(_cdir, "stale.json"))).get("error")),
          (r_ci["state"], r_ci["measured"].get("newest"), _told[_k:]))
    for _dt in (2 * (H.CI_EVERY_S + H.CI_RETRY_S), 2 * (H.CI_EVERY_S + H.CI_RETRY_S) + _R):
        r_ci = H.detect_public_ci_red(get=_api([_run(22, "failure", 0.1), _run(21, "success", 0.5)], [], []),
                                      now=_t0 + _dt, cache=os.path.join(_cdir, "stale.json"), tell=_tell)
    check("H1ci A260 broken the other way: a NEWER red is not stale -- PRESENT once the next read agrees, and he is told",
          r_ci["state"] == H.PRESENT and r_ci["measured"]["newest"]["sha"] == "0000016" and len(_told) == _k + 1,
          (r_ci["state"], r_ci["measured"].get("newest"), _told[_k:]))
    # THE 09:28Z CASE: the guard's seed was itself a stale page, so a second stale page that was NEWER than the
    # seed -- but still a day old -- passed it, and "nothing has finished" was told. Each stale page now stays
    # pending; the fresh read that follows agrees with what he was told, and nothing is said.
    _k = len(_told)
    _s = os.path.join(_cdir, "seed.json")
    _seen_states = []
    for _dt, _page in ((0, [_run(30, "success", 216.0)]), (_R, [_run(31, "success", 31.0)]),
                       (2 * _R, [_run(32, "success", 0.2), _run(31, "success", 31.0)])):
        _seen_states.append(H.detect_public_ci_red(get=_api(_page, [], []), now=_t0 + _dt, cache=_s,
                                                   tell=_tell)["state"])
    check("H1ci A260 two stale pages in a row, each a different 'nothing finished', then a fresh green: never told, "
          "never PRESENT, and nothing left pending",
          len(_told) == _k and _seen_states == [H.ABSENT, H.ABSENT, H.ABSENT]
          and not json.load(open(_s)).get("pending"), (_seen_states, _told[_k:]))
    # 2026-10-30: a run concludes 'failure' on an INCOMPLETE sweep (covenant_one exit 2), not only on a FAIL.
    # On a fresh CI clone the node-dependent suites cannot run, so INCOMPLETE is the expected ceiling, nothing
    # failed, and it must NOT read as "red on main" nor nag the direct line.
    _k = len(_told)
    _inc = ["RESULT: INCOMPLETE. Nothing failed; something was not measured.",
            "test_a124_chain_syncable.py  needs a node database -- a NO-OP here"]
    r_inc = H.detect_public_ci_red(get=_api([_run(40, "failure", 0.3), _run(39, "success", 2.0)], _inc, []),
                                   now=_t0, cache=os.path.join(_cdir, "incomplete.json"), tell=_tell)
    check("H1ci an INCOMPLETE run (failure conclusion, no FAIL line) is ABSENT, named INCOMPLETE, and not a red nag",
          r_inc["state"] == H.ABSENT and r_inc["measured"].get("incomplete") is True and len(_told) == _k,
          (r_inc["state"], r_inc["measured"].get("incomplete"), _told[_k:]))
    _incfail = ["RESULT: INCOMPLETE. Nothing failed.", "suites not clean   1  -> test_x.py",
                "      | FAIL  X1 a real failure sits alongside the unmeasured items"]
    for _dt in (0, _R):
        r_if = H.detect_public_ci_red(get=_api([_run(42, "failure", 0.2), _run(41, "success", 1.0)], _incfail, []),
                                      now=_t0 + _dt, cache=os.path.join(_cdir, "incfail.json"), tell=_tell)
    check("H1ci broken the other way: a real FAIL line alongside INCOMPLETE still fires PRESENT, not hidden",
          r_if["state"] == H.PRESENT and any("FAIL  X1" in x for x in r_if["measured"]["failing"]),
          r_if["measured"])

    check("H1ci public_ci_red has no remedy: the fix is a change to the code, and PRESENT reaches him as an alert",
          not [n for n, rr in H.REMEDIES.items() if "public_ci_red" in (rr.get("for") or [])])

    # ---- H1hs: headscale_down + restart_headscale (2026-10-30) -----------------
    # Resilience for our own Tailscale control plane. AUTO-repairable: restarting our own
    # daemon is safe and reversible (unlike the ALARM-only takeover guards). Driven both
    # ways with a stub /health and stub launcher markers, so no live headscale is needed.
    import http.server as _hsrv, threading as _hth, socket as _hsk
    _hsdir = tempfile.mkdtemp(prefix="h1hs_")
    _hsmark = os.path.join(_hsdir, "CovenantHeadscale.vbs")
    open(_hsmark, "w").write("x")

    class _HsOK(_hsrv.BaseHTTPRequestHandler):
        def do_GET(self):                                         # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status":"pass"}')

        def log_message(self, *a):
            pass

    _hsd = _hsrv.HTTPServer(("127.0.0.1", 0), _HsOK)
    _hp = _hsd.server_address[1]
    _htt = _hth.Thread(target=_hsd.serve_forever, daemon=True)
    _htt.start()
    try:
        d = H.detect_headscale_down(url="http://127.0.0.1:%d/health" % _hp, marker=_hsmark)
        check("H1hs deployed + /health passing -> ABSENT", d["state"] == H.ABSENT, str(d))
    finally:
        _hsd.shutdown()
    _s = _hsk.socket()
    _s.bind(("127.0.0.1", 0))
    _dp = _s.getsockname()[1]
    _s.close()
    d = H.detect_headscale_down(url="http://127.0.0.1:%d/health" % _dp, marker=_hsmark)
    check("H1hs deployed but the control plane is DOWN -> PRESENT", d["state"] == H.PRESENT, str(d))
    d = H.detect_headscale_down(url="http://127.0.0.1:%d/health" % _dp,
                                marker=os.path.join(_hsdir, "absent.vbs"))
    check("H1hs not deployed here (no launcher) -> UNKNOWN, never a false alarm on a clone/CI",
          d["state"] == H.UNKNOWN, str(d))
    check("H1hs restart_headscale is AUTO_REVERSIBLE and answers headscale_down",
          H.REMEDIES["restart_headscale"]["klass"] == H.AUTO_REVERSIBLE
          and "headscale_down" in H.REMEDIES["restart_headscale"]["for"])
    # The dry run reads the REAL launcher path under APPDATA, so a stub APPDATA is planted
    # both ways: a check that read this PC's own Startup folder passed here and went red on
    # CI, where no launcher exists (2026-10-30, run 41141403776).
    def _with_appdata(launcher, fn):
        root = tempfile.mkdtemp(prefix="h1appdata_")
        if launcher:
            sd = os.path.join(root, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")
            os.makedirs(sd)
            open(os.path.join(sd, launcher), "w").write("x")
        old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = root
        try:
            return fn()
        finally:
            if old is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = old

    r = _with_appdata("CovenantHeadscale.vbs", lambda: H.remedy_restart_headscale({}, dry_run=True))
    check("H1hs restart_headscale dry_run acts on nothing -- just reports intent", r[0] is True, str(r))
    r = _with_appdata(None, lambda: H.remedy_restart_headscale({}, dry_run=True))
    check("H1hs broken the other way: no launcher here -> the remedy refuses, even as a dry run",
          r[0] is False, str(r))

    # ---- H1lc: the end dates of the links (2026-12-24); test_lc1_link_dates.py drives the rest ----
    _lcd = os.path.join(tempfile.mkdtemp(prefix="h1lc_"), "dates.json")
    _lct = 1_900_000_000.0
    _lc = lambda left, n: H.detect_link_credential_expiring(                                         # noqa: E731
        keys=lambda: [["a key", _lct + left * 86400, H.LINK_KEY_LEFT_S]], door=lambda: [], now=_lct, cache=_lcd + n)["state"]
    check("H1lc link_credential_expiring: 29 days left PRESENT, 31 ABSENT; no remedy, a key is a person's",
          _lc(29, "a") == H.PRESENT and _lc(31, "b") == H.ABSENT
          and not [n for n, r in H.REMEDIES.items() if "link_credential_expiring" in (r.get("for") or [])])

    # ---- H1gh: git_host_down + restart_git_host (2026-10-30) --------------------
    # Resilience for our own smart-HTTP git host, the sibling of headscale_down. AUTO-
    # repairable (restarting our own daemon is safe/reversible). Driven both ways with a
    # stub info/refs server and stub launcher markers, so no live git host is needed.
    _ghdir = tempfile.mkdtemp(prefix="h1gh_")
    _ghmark = os.path.join(_ghdir, "CovenantGitHost.vbs")
    # A realistic launcher: it names the serve.sh the git host is started from, so
    # _githost_server_path() can MEASURE the server's absolute WSL script path from it
    # (A160: kill by absolute path, never the bare filename). The detector only checks that
    # this marker exists, so the richer content changes nothing for H1gh.
    _gh_serve = "/home/tester/githost/serve.sh"
    _gh_script = "/home/tester/githost/git_http_server.py"
    open(_ghmark, "w").write(
        'CreateObject("WScript.Shell").Run "wsl.exe -d Ubuntu -- %s", 0, False\n' % _gh_serve)

    class _GhOK(_hsrv.BaseHTTPRequestHandler):
        def do_GET(self):                                         # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"001e# service=git-upload-pack\n")

        def log_message(self, *a):
            pass

    _ghd = _hsrv.HTTPServer(("127.0.0.1", 0), _GhOK)
    _ghp = _ghd.server_address[1]
    _ghtt = _hth.Thread(target=_ghd.serve_forever, daemon=True)
    _ghtt.start()
    try:
        d = H.detect_git_host_down(url="http://127.0.0.1:%d/info/refs" % _ghp, marker=_ghmark)
        check("H1gh deployed + info/refs 200 -> ABSENT", d["state"] == H.ABSENT, str(d))
    finally:
        _ghd.shutdown()

    class _Gh404(_hsrv.BaseHTTPRequestHandler):                   # server alive, unknown repo path
        def do_GET(self):                                         # noqa: N802
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"not found")

        def log_message(self, *a):
            pass

    _g4 = _hsrv.HTTPServer(("127.0.0.1", 0), _Gh404)
    _g4p = _g4.server_address[1]
    _g4t = _hth.Thread(target=_g4.serve_forever, daemon=True)
    _g4t.start()
    try:
        d = H.detect_git_host_down(url="http://127.0.0.1:%d/info/refs" % _g4p, marker=_ghmark)
        check("H1gh server answers 404 (unknown repo) -> ABSENT -- alive, NOT a false restart",
              d["state"] == H.ABSENT, str(d))
    finally:
        _g4.shutdown()

    _gs = _hsk.socket()
    _gs.bind(("127.0.0.1", 0))
    _gdp = _gs.getsockname()[1]
    _gs.close()
    d = H.detect_git_host_down(url="http://127.0.0.1:%d/info/refs" % _gdp, marker=_ghmark)
    check("H1gh deployed but the git host is DOWN (no response) -> PRESENT", d["state"] == H.PRESENT, str(d))
    d = H.detect_git_host_down(url="http://127.0.0.1:%d/info/refs" % _gdp,
                               marker=os.path.join(_ghdir, "absent.vbs"))
    check("H1gh not deployed here (no launcher) -> UNKNOWN, never a false alarm on a clone/CI",
          d["state"] == H.UNKNOWN, str(d))
    check("H1gh restart_git_host is AUTO_REVERSIBLE and answers git_host_down",
          H.REMEDIES["restart_git_host"]["klass"] == H.AUTO_REVERSIBLE
          and "git_host_down" in H.REMEDIES["restart_git_host"]["for"])
    r = _with_appdata("CovenantGitHost.vbs", lambda: H.remedy_restart_git_host({}, dry_run=True))
    check("H1gh restart_git_host dry_run acts on nothing -- just reports intent", r[0] is True, str(r))
    r = _with_appdata(None, lambda: H.remedy_restart_git_host({}, dry_run=True))
    check("H1gh broken the other way: no launcher here -> the remedy refuses, even as a dry run",
          r[0] is False, str(r))

    # ---- H1gr: the remedy's "it came back" is the DETECTOR's "alive" (2026-10-30) --
    # detect_git_host_down reads ANY HTTP answer (a 404 included) as the process alive.
    # The remedy used to count success only on a 200, so a restarted server answering
    # 404 was ledgered as a FAILED remedy while the detector read ABSENT -- two
    # definitions of one fact. Driven both ways, with EVERY action stubbed: the launcher
    # is a temp marker, subprocess.run is a spy (no pkill, no wscript, no WSL), sleep is
    # a no-op, and the probe URL is a stub server or a closed port. Nothing real is
    # killed or launched.
    import subprocess as _gsub
    _gr_saved = (H._githost_launcher, H.GITHOST_HEALTH, _gsub.run, H.time.sleep)
    _gr_argv = []

    def _gr_spy_run(argv, *a, **k):
        _gr_argv.append(list(argv))
        if list(argv)[:5] == ["wsl.exe", "-d", "Ubuntu", "--", "cat"]:   # serve.sh read
            return _gsub.CompletedProcess(argv, 0,
                "exec python3 %s >> /home/tester/githost/server.log 2>&1\n" % _gh_script, "")
        return _gsub.CompletedProcess(argv, 0, "", "")

    def _gr_restart(url):
        _gr_argv.clear()
        H._githost_launcher = lambda: _ghmark
        H.GITHOST_HEALTH = url
        _gsub.run = _gr_spy_run
        H.time.sleep = lambda *_a, **_k: None
        try:
            return H.remedy_restart_git_host({}, dry_run=False)
        finally:
            (H._githost_launcher, H.GITHOST_HEALTH, _gsub.run, H.time.sleep) = _gr_saved

    _gr4 = _hsrv.HTTPServer(("127.0.0.1", 0), _Gh404)
    _gr4t = _hth.Thread(target=_gr4.serve_forever, daemon=True)
    _gr4t.start()
    try:
        _gr4url = "http://127.0.0.1:%d/info/refs" % _gr4.server_address[1]
        _gr_d = H.detect_git_host_down(url=_gr4url, marker=_ghmark)
        _gr_ok, _gr_msg = _gr_restart(_gr4url)
    finally:
        _gr4.shutdown()
    check("H1gr a restarted git host answering 404 is a SUCCESSFUL remedy -- the same 'alive' the detector "
          "reads ABSENT, not a failure ledgered against a live server",
          _gr_d["state"] == H.ABSENT and _gr_ok is True, "detector=%s remedy=%r" % (_gr_d["state"], (_gr_ok, _gr_msg)))
    check("H1gr ...and the remedy is otherwise unchanged: it MEASURED the server's path from the "
          "launcher (cat serve.sh), ended it by that ABSOLUTE path, then relaunched via the "
          "launcher (all STUBBED -- nothing real ran)",
          _gr_argv == [["wsl.exe", "-d", "Ubuntu", "--", "cat", _gh_serve],
                       ["wsl.exe", "-d", "Ubuntu", "--", "pkill", "-f", _gh_script],
                       ["wscript.exe", _ghmark]], _gr_argv)
    check("H1gr A160: the stop targets the server's ABSOLUTE path, never the bare "
          "'git_http_server.py' that would broad-match every tree's copy on the box",
          ["wsl.exe", "-d", "Ubuntu", "--", "pkill", "-f", "git_http_server.py"] not in _gr_argv
          and _gh_script.startswith("/")
          and [a[-1] for a in _gr_argv if "pkill" in a] == [_gh_script])

    # H1gr fail-safe both-ways: a launcher that names NO serve.sh -> the path is unmeasurable,
    # and the remedy must kill NOTHING (never fall back to a bare 'git_http_server.py').
    _ghbad = os.path.join(_ghdir, "CovenantGitHost_bad.vbs")
    open(_ghbad, "w").write("x")                       # no 'wsl ... serve.sh' line to measure
    _gr_argv.clear()
    _gr_saved2 = (H._githost_launcher, H.GITHOST_HEALTH, _gsub.run, H.time.sleep)
    H._githost_launcher = lambda: _ghbad
    H.GITHOST_HEALTH = "http://127.0.0.1:%d/info/refs" % _gdp    # closed: no answer at all
    _gsub.run = _gr_spy_run
    H.time.sleep = lambda *_a, **_k: None
    try:
        H.remedy_restart_git_host({}, dry_run=False)
    finally:
        (H._githost_launcher, H.GITHOST_HEALTH, _gsub.run, H.time.sleep) = _gr_saved2
    check("H1gr fail-safe: an unmeasurable server path kills NOTHING -- no pkill at all, never a "
          "bare-filename broad match as a fallback (the relaunch still runs and fails honestly)",
          not any("pkill" in a for a in _gr_argv) and ["wscript.exe", _ghbad] in _gr_argv, _gr_argv)

    _gr_ok2, _gr_msg2 = _gr_restart("http://127.0.0.1:%d/info/refs" % _gdp)     # closed port: no answer at all
    _gr_d2 = H.detect_git_host_down(url="http://127.0.0.1:%d/info/refs" % _gdp, marker=_ghmark)
    check("H1gr broken the other way: no response at all after the restart (transport failure) is a FAILED "
          "remedy, exactly where the detector still reads PRESENT",
          _gr_d2["state"] == H.PRESENT and _gr_ok2 is False, "detector=%s remedy=%r" % (_gr_d2["state"], (_gr_ok2, _gr_msg2)))
    check("H1gr nothing was left patched: the launcher, the probe URL, subprocess.run and sleep are the real ones",
          (H._githost_launcher, H.GITHOST_HEALTH, _gsub.run, H.time.sleep) == _gr_saved)

    # ---- H1pb: phone_build_failed (2026-09-27), the same stub API and clock --
    # dispatch_phone_build was told "accepted (HTTP 204)" and nothing ever read
    # whether the build it asked for arrived: three failed on a full artifact
    # quota while the highway looked busy.
    def _papi(runs, calls, steps=("Run actions/upload-artifact@v4",),
              reason="Failed to CreateArtifact: Artifact storage quota has been hit."):
        def get(path):
            calls.append(path)
            if "/actions/workflows/android.yml/runs" in path:
                return {"workflow_runs": runs}
            if path.endswith("/jobs"):
                return {"jobs": [{"id": 21, "conclusion": "success", "steps": []},
                                 {"id": 22, "conclusion": "failure",
                                  "steps": [{"name": "Build APK", "conclusion": "success"}]
                                  + [{"name": s, "conclusion": "failure"} for s in steps]}]}
            if "/check-runs/22/annotations" in path:
                return [{"annotation_level": "warning", "message": "Node.js 20 is deprecated"},
                        {"annotation_level": "failure", "message": reason}]
            return []
        return get

    _pbr = [_run(9, "cancelled", 0.1), _run(8, "failure", 0.5), _run(7, "failure", 24.5),
            _run(6, "success", 110.0), _run(5, "failure", 120.0)]
    _pc = []
    _k = len(_told)
    r_pb = H.detect_phone_build_failed(pipeline=True, get=_papi(_pbr, _pc), now=_t0, cache=os.path.join(_cdir, "pb.json"), tell=_tell)
    m_pb = r_pb["measured"]
    check("H1pb the newest FINISHED phone build failed -> PRESENT: the cancelled one skipped, the failing step and "
          "the runner's own reason named, the failures counted back to the last success",
          r_pb["state"] == H.PRESENT and m_pb["newest"]["sha"] == "0000008"
          and m_pb["failing_steps"] == ["Run actions/upload-artifact@v4"]
          and m_pb["reasons"] == ["Failed to CreateArtifact: Artifact storage quota has been hit."]
          and m_pb["failed_runs"] == 2 and m_pb["failing_since_is"] == "exact"
          and m_pb["last_success"] == _run(6, "success", 110.0)["created_at"], m_pb)
    check("H1pb ...and it tells him once on the direct line, naming the reason and that rebuilds change nothing",
          len(_told) == _k + 1 and "quota has been hit" in _told[-1] and "change nothing" in _told[-1], _told[_k:])
    _n = len(_pc)
    r_pb = H.detect_phone_build_failed(pipeline=True, get=_papi(_pbr, _pc), now=_t0 + 60, cache=os.path.join(_cdir, "pb.json"),
                                       tell=_tell)
    check("H1pb within its 30 minutes it asks the API nothing, and he is not told twice",
          len(_pc) == _n and r_pb["state"] == H.PRESENT and len(_told) == _k + 1
          and r_pb["measured"]["reasons"], (_pc[_n:], _told[_k:]))
    r_pb = H.detect_phone_build_failed(pipeline=True, get=_papi([_run(12, "failure", 0.2)] + _pbr, _pc),
                                       now=_t0 + H.CI_EVERY_S + 1, cache=os.path.join(_cdir, "pb.json"), tell=_tell)
    check("H1pb another failure in the SAME streak is not a new episode: he is not told again",
          r_pb["state"] == H.PRESENT and r_pb["measured"]["failed_runs"] == 3 and len(_told) == _k + 1, _told[_k:])
    r_pb = H.detect_phone_build_failed(pipeline=True, get=_papi([_run(13, "success", 0.1), _run(12, "failure", 0.2)] + _pbr, _pc),
                                       now=_t0 + 2 * H.CI_EVERY_S + 2, cache=os.path.join(_cdir, "pb.json"), tell=_tell)
    check("H1pb broken the other way: a build succeeds -> ABSENT, and he is told once that it succeeded again",
          r_pb["state"] == H.ABSENT and len(_told) == _k + 2 and "succeeded again" in _told[-1], _told[_k:])
    r_pb = H.detect_phone_build_failed(pipeline=True, get=_papi([_run(4, "failure", 0.5), _run(3, "failure", 1.0)], []),
                                       now=_t0, cache=os.path.join(_cdir, "pball.json"), tell=_tell)
    check("H1pb no success in the page: the start of the failures is said as 'at least'",
          r_pb["state"] == H.PRESENT and r_pb["measured"]["failing_since_is"] == "at least"
          and "at least 2 time(s)" in _told[-1], (r_pb["measured"], _told[-1:]))
    _k = len(_told)
    r_pb = H.detect_phone_build_failed(pipeline=True, get=_papi([_run(10, "success", 0.5), _run(8, "failure", 1.0)], []),
                                       now=_t0, cache=os.path.join(_cdir, "pbgreen.json"), tell=_tell)
    check("H1pb broken the other way: the newest finished build succeeded -> ABSENT, and nothing said",
          r_pb["state"] == H.ABSENT and len(_told) == _k, r_pb["measured"])
    r_pb = H.detect_phone_build_failed(pipeline=True, get=_down, now=_t0, cache=os.path.join(_cdir, "pbnone.json"), tell=_tell)
    check("H1pb an API that cannot be read (or no credential) -> UNKNOWN, never ABSENT",
          r_pb["state"] == H.UNKNOWN and "offline" in str(r_pb["measured"].get("error")), r_pb["measured"])
    H.detect_phone_build_failed(pipeline=True, get=_papi([_run(10, "success", 0.5)], []), now=_t0,
                                cache=os.path.join(_cdir, "pbold.json"), tell=_tell)
    r_pb = H.detect_phone_build_failed(pipeline=True, get=_down, now=_t0 + 3 * 3600, cache=os.path.join(_cdir, "pbold.json"),
                                       tell=_tell)
    check("H1pb broken the other way: a success read three hours old with the API down is UNKNOWN, not the cache",
          r_pb["state"] == H.UNKNOWN, r_pb["measured"])
    # The mutation review of 2026-09-27 found each of the following could be broken with H1pb still green.
    _k = len(_told)
    _pc = []
    _seq = [_run(8, "failure", 0.5), _run(6, "success", 110.0)]
    H.detect_phone_build_failed(pipeline=True, get=_papi(_seq, _pc), now=_t0, cache=os.path.join(_cdir, "pb2.json"),
                                tell=_tell)
    H.detect_phone_build_failed(pipeline=True, get=_papi([_run(13, "success", 0.1)] + _seq, _pc),
                                now=_t0 + H.CI_EVERY_S + 1, cache=os.path.join(_cdir, "pb2.json"), tell=_tell)
    H.detect_phone_build_failed(pipeline=True, get=_papi([_run(14, "success", 0.05), _run(13, "success", 0.1)] + _seq,
                                _pc), now=_t0 + 2 * H.CI_EVERY_S + 2, cache=os.path.join(_cdir, "pb2.json"), tell=_tell)
    check("H1pb after 'succeeded again' a second success says nothing more (told is reset, not left on the streak)",
          len(_told) == _k + 2 and "succeeded again" in _told[-1], _told[_k:])
    _refused = []

    def _no(text, why):
        _refused.append(text)
        return None
    for i in range(3):
        H.detect_phone_build_failed(pipeline=True, get=_papi(_pbr, []), now=_t0 + i * (H.CI_EVERY_S + 1),
                                    cache=os.path.join(_cdir, "pbref.json"), tell=_no)
    check("H1pb a direct line that REFUSES is tried once per episode, not every round",
          len(_refused) == 1, _refused)
    _raised = []

    def _boom(text, why):
        _raised.append(text)
        raise OSError("outbox unwritable")
    r_pb = None
    for i in range(3):
        r_pb = H.detect_phone_build_failed(pipeline=True, get=_papi(_pbr, []), now=_t0 + i * (H.CI_EVERY_S + 1),
                                           cache=os.path.join(_cdir, "pbboom.json"), tell=_boom)
    check("H1pb a direct line that RAISES is caught, counted as a refusal, and not retried every round",
          len(_raised) == 1 and r_pb["state"] == H.PRESENT, (_raised, r_pb and r_pb["measured"]))
    _blocker = os.path.join(_cdir, "notadir")
    with open(_blocker, "w") as _fh:
        _fh.write("a file where the cache's directory should be")
    _pc, _k = [], len(_told)
    for i in range(4):
        H.detect_phone_build_failed(pipeline=True, get=_papi(_pbr, _pc), now=_t0 + 60 * i,
                                    cache=os.path.join(_blocker, "pb.json"), tell=_tell)
    check("H1pb a cache that cannot be written: four rounds a minute apart still read the API once and tell once",
          len([c for c in _pc if "/workflows/" in c]) == 1 and len(_told) == _k + 1, (_pc, _told[_k:]))
    _long = [_run(100 - i, "failure", 0.1 + i) for i in range(25)]
    _k = len(_told)
    for i in range(3):
        _page = ([_run(200 + j, "failure", 0.01 * (j + 1)) for j in range(i)] + _long)[:20]
        H.detect_phone_build_failed(pipeline=True, get=_papi(_page, []), now=_t0 + i * (H.CI_EVERY_S + 1),
                                    cache=os.path.join(_cdir, "pblong.json"), tell=_tell)
    check("H1pb a failing streak longer than the page is ONE episode: new failures pushing the oldest off the page "
          "do not tell him again", len(_told) == _k + 1, _told[_k:])
    _jc = []

    def _jobs_down(path):
        _jc.append(path)
        if "/actions/workflows/" in path:
            return {"workflow_runs": _pbr}
        raise OSError("jobs endpoint down")
    for i in range(5):
        H.detect_phone_build_failed(pipeline=True, get=_jobs_down, now=_t0 + 60 * i,
                                    cache=os.path.join(_cdir, "pbjobs.json"), tell=_tell)
    check("H1pb a jobs read that fails waits CI_RETRY_S: five rounds a minute apart ask the jobs endpoint once",
          len([c for c in _jc if c.endswith("/jobs")]) == 1, _jc)
    _pc = []
    r_pb = H.detect_phone_build_failed(pipeline=False, get=_papi(_pbr, _pc), now=_t0,
                                       cache=os.path.join(_cdir, "pbclone.json"), tell=_tell)
    check("H1pb on a PC that never fetched a build of the app repo (a second operator's clone) -> UNKNOWN, and the "
          "API and the credential are never touched (A142)",
          r_pb["state"] == H.UNKNOWN and not _pc and "not this operator" in r_pb["measured"]["why"], r_pb["measured"])
    import covenant_github_judge as _gj
    import urllib.request as _ur
    _seen = {}

    class _Resp:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return self.body

    def _open(req, timeout=None):
        _seen["auth"] = req.get_header("Authorization")
        return _Resp(b'{"workflow_runs": []}')
    _real = (_gj.token, _ur.urlopen, dict(_gj._CREDENTIAL_STORE_OK), dict(_gj._CACHE))
    try:
        _gj._CREDENTIAL_STORE_OK["allowed"] = False
        _gj._CACHE.pop("token", None)

        def _tok():
            _seen["allowed_during"] = _gj._CREDENTIAL_STORE_OK["allowed"]
            _gj._CACHE["token"] = "stubtok"
            return "stubtok"
        _gj.token, _ur.urlopen = _tok, _open
        H._phone_get("/x")
        check("H1pb the real _phone_get sends his credential as a Bearer header (a dropped header reads UNKNOWN "
              "forever against a private repository)", _seen.get("auth") == "Bearer stubtok", _seen)
        check("H1pb ...and leaves the process as it found it: the credential opt-in back to shut and nothing cached, "
              "so the NODE, which also runs sense(), is not opened by a detector (A21)",
              _seen.get("allowed_during") is True and _gj._CREDENTIAL_STORE_OK["allowed"] is False
              and "token" not in _gj._CACHE, (_seen, _gj._CREDENTIAL_STORE_OK))
        _gj.token = lambda: ""
        try:
            H._phone_get("/x")
            _raised_nc = False
        except RuntimeError as e:
            _raised_nc = "no GitHub credential" in str(e)
        check("H1pb broken the other way: with no credential _phone_get RAISES (so the reading is UNKNOWN), never "
              "an empty answer taken as a good read", _raised_nc)
    finally:
        _gj.token, _ur.urlopen = _real[0], _real[1]
        _gj._CREDENTIAL_STORE_OK.clear()
        _gj._CREDENTIAL_STORE_OK.update(_real[2])
        _gj._CACHE.clear()
        _gj._CACHE.update(_real[3])
    # ---- the second review (2026-09-27): each of these was a mutation that left H1 green ----
    import covenant_app_update as _AU
    _real_latest, _real_daemon = _AU.latest, H.DAEMON_READS
    try:
        _pc = []
        H.DAEMON_READS = False
        _AU.latest = lambda: {"run_url": "https://github.com/%s/actions/runs/1" % _AU.REPO}
        r_pb = H.detect_phone_build_failed(get=_papi(_pbr, _pc), now=_t0, cache=os.path.join(_cdir, "pbd0.json"),
                                           tell=_tell)
        check("H1pb outside the watchdog daemon (DAEMON_READS off) -> UNKNOWN, the API and his credential untouched "
              "-- so a node's request threads and every test (H1v too) never read it",
              r_pb["state"] == H.UNKNOWN and not _pc and "not the watchdog daemon" in r_pb["measured"]["why"],
              r_pb["measured"])
        H.DAEMON_READS = True
        r_pb = H.detect_phone_build_failed(get=_papi(_pbr, _pc), now=_t0, cache=os.path.join(_cdir, "pbd1.json"),
                                           tell=lambda t, w: {"id": "stub"})
        check("H1pb ...in the daemon, on the PC whose build record names the app repository, it reads",
              r_pb["state"] == H.PRESENT and _pc, r_pb["measured"])
        _pc = []
        _AU.latest = lambda: {"run_url": "https://github.com/someone-else/app/actions/runs/1",
                              "url": "https://github.com/%s" % _AU.REPO}
        r_pb = H.detect_phone_build_failed(get=_papi(_pbr, _pc), now=_t0, cache=os.path.join(_cdir, "pbd2.json"),
                                           tell=_tell)
        check("H1pb ...and in the daemon on a PC whose build came from another repository -> UNKNOWN, unread "
              "(the gate reads run_url, the field the fetch writes)",
              r_pb["state"] == H.UNKNOWN and not _pc, r_pb["measured"])
    finally:
        _AU.latest, H.DAEMON_READS = _real_latest, _real_daemon

    # Two processes share one cache (the watchdog and, before DAEMON_READS, a node): a memo that always
    # wins would replay a stale "told" over what the other process wrote.
    _k = len(_told)
    _p2 = os.path.join(_cdir, "pb2proc.json")
    _seqf = [_run(8, "failure", 0.5), _run(6, "success", 110.0)]
    _seqg = [_run(13, "success", 0.1)] + _seqf
    H.detect_phone_build_failed(pipeline=True, get=_papi(_seqf, []), now=_t0, cache=_p2, tell=_tell)
    _memo_a = dict(H._PHONE_MEMO[os.path.abspath(_p2)])
    H._PHONE_MEMO.pop(os.path.abspath(_p2))                        # process B: no memo of its own
    H.detect_phone_build_failed(pipeline=True, get=_papi(_seqg, []), now=_t0 + H.CI_EVERY_S + 1, cache=_p2,
                                tell=_tell)
    H._PHONE_MEMO[os.path.abspath(_p2)] = _memo_a                   # process A again, with its older memo
    H.detect_phone_build_failed(pipeline=True, get=_papi(_seqg, []), now=_t0 + 2 * H.CI_EVERY_S + 2, cache=_p2,
                                tell=_tell)
    check("H1pb two processes on one cache: after B said 'succeeded again', A's older memo does not say it again "
          "(the file wins unless this process failed to write it)",
          len(_told) == _k + 2 and "succeeded again" in _told[-1], _told[_k:])

    import stat as _stat
    _ro = os.path.join(_cdir, "pbro.json")
    with open(_ro, "w", encoding="utf-8") as _fh:
        json.dump({"runs": [{"id": 6, "sha": "0000006", "status": "completed", "conclusion": "success",
                             "created": _run(6, "success", 110.0)["created_at"]}],
                   "ok_at": _t0 - 10, "next_at": 0, "told": None}, _fh)
    os.chmod(_ro, _stat.S_IREAD)
    _k = len(_told)
    try:
        for i in range(121):
            H.detect_phone_build_failed(pipeline=True, get=_papi(_pbr, []), now=_t0 + 60 * i, cache=_ro, tell=_tell)
    finally:
        os.chmod(_ro, _stat.S_IREAD | _stat.S_IWRITE)
    check("H1pb a cache that can be READ but not written (a stale success in it): two hours of rounds tell him "
          "once, never alternating 'failed' and a false 'succeeded again'", len(_told) == _k + 1, _told[_k:])
    _k = len(_told)
    _bl2 = os.path.join(_cdir, "notadir2")
    with open(_bl2, "w") as _fh:
        _fh.write("x")
    for i in range(121):
        H.detect_phone_build_failed(pipeline=True, get=_papi(_pbr, []), now=_t0 + 60 * i,
                                    cache=os.path.join(_bl2, "pb.json"), tell=_tell)
    check("H1pb a cache that cannot be written at all: two hours of rounds (four API reads) still tell him once",
          len(_told) == _k + 1, _told[_k:])

    _jup = {"down": True}

    def _jobs_flaky(path):
        if "/actions/workflows/" in path:
            return {"workflow_runs": _pbr}
        if _jup["down"] and path.endswith("/jobs"):
            raise OSError("jobs endpoint down")
        return _papi(_pbr, [])(path)
    H.detect_phone_build_failed(pipeline=True, get=_jobs_flaky, now=_t0, cache=os.path.join(_cdir, "pbflaky.json"),
                                tell=lambda t, w: {"id": "stub"})
    _jup["down"] = False
    r_pb = H.detect_phone_build_failed(pipeline=True, get=_jobs_flaky, now=_t0 + H.CI_RETRY_S + 1,
                                       cache=os.path.join(_cdir, "pbflaky.json"), tell=lambda t, w: {"id": "stub"})
    check("H1pb broken the other way: after CI_RETRY_S a failed jobs read IS retried, and the step and reason arrive",
          r_pb["measured"]["failing_steps"] == ["Run actions/upload-artifact@v4"] and r_pb["measured"]["reasons"],
          r_pb["measured"])

    _k = len(_told)
    _ns = os.path.join(_cdir, "pbnew.json")
    H.detect_phone_build_failed(pipeline=True, get=_papi([_run(8, "failure", 5.0), _run(6, "success", 110.0)], []),
                                now=_t0, cache=_ns, tell=_tell)
    H.detect_phone_build_failed(pipeline=True, get=_papi([_run(10, "failure", 0.2), _run(9, "success", 1.0),
                                                          _run(8, "failure", 5.0), _run(6, "success", 110.0)], []),
                                now=_t0 + H.CI_EVERY_S + 1, cache=_ns, tell=_tell)
    check("H1pb a success BETWEEN two reads ends the streak: the next failure is a new episode and is told",
          len(_told) == _k + 2 and "failed 1 time(s)" in _told[-1], _told[_k:])

    _real2 = (_gj.token, _ur.urlopen, dict(_gj._CREDENTIAL_STORE_OK), dict(_gj._CACHE))
    try:
        _gj._CREDENTIAL_STORE_OK["allowed"] = True
        _gj._CREDENTIAL_STORE_OK["why"] = "an earlier opt-in of someone else's"
        _gj._CACHE["token"] = "pre"
        _gj.token = lambda: _gj._CACHE.get("token", "")
        _ur.urlopen = _open
        H._phone_get("/x")
        check("H1pb _phone_token restores what it FOUND, not a fixed state: an opt-in already open stays open with "
              "its reason, and a token cached before it stays cached",
              _gj._CREDENTIAL_STORE_OK == {"allowed": True, "why": "an earlier opt-in of someone else's"}
              and _gj._CACHE.get("token") == "pre", (_gj._CREDENTIAL_STORE_OK, _gj._CACHE))
    finally:
        _gj.token, _ur.urlopen = _real2[0], _real2[1]
        _gj._CREDENTIAL_STORE_OK.clear()
        _gj._CREDENTIAL_STORE_OK.update(_real2[2])
        _gj._CACHE.clear()
        _gj._CACHE.update(_real2[3])

    check("H1pb phone_build_failed is registered, and has no remedy: the fix is in his repository and account",
          H.DETECTORS.get("phone_build_failed") is H.detect_phone_build_failed
          and not [n for n, rr in H.REMEDIES.items() if "phone_build_failed" in (rr.get("for") or [])])

    # mesh_source_split arrived 2026-09-18 and H1v caught it with no coverage
    # here, which is again exactly what H1v is for. Its behaviour is pinned in
    # test_h2_update_witness.py (S1-S6, R1-R3); what is driven HERE is the one
    # property this file is about -- the class boundary. It is the first
    # registered detector with NO remedy on purpose, because the condition is a
    # peer's bytes and nothing on this PC may change those (rule 5: the phone is
    # asked, never pushed). If a remedy is ever pointed at it, that is a remedy
    # graded against a condition it cannot clear, and the fetch_build quarantine
    # is what that costs.
    def _mesh_health(local, peer_src):
        return {"A": {"source_sha256": local, "mesh": {
            "tracked": 1, "by_source": {peer_src: ["phone:5001"]},
            "heard_s_ago": {"phone:5001": 9.0}}}}

    r_ms = H.detect_mesh_source_split(health=_mesh_health("aaaaaaaaaaaa", "ffffffffffff"))
    check("H1w mesh_source_split is PRESENT for a peer off the running mesh, "
          "and carries the peer, its bytes and the age of the reading",
          r_ms["state"] == H.PRESENT
          and r_ms["measured"]["drifted"] == ["phone:5001"]
          and r_ms["measured"]["heard_s_ago"] == {"phone:5001": 9.0}, r_ms["measured"])
    r_ms2 = H.detect_mesh_source_split(health=_mesh_health("aaaaaaaaaaaa", "aaaaaaaaaaaa"))
    check("H1w ...and ABSENT when the peer matches, so the condition can clear",
          r_ms2["state"] == H.ABSENT and r_ms2["measured"]["drifted"] == [],
          r_ms2["measured"])
    check("H1w mesh_source_split has NO remedy pointed at it -- a condition "
          "this machine cannot clear must not grade one",
          [n for n, r in H.REMEDIES.items()
           if "mesh_source_split" in (r.get("for") or [])] == [],
          str({n: r.get("for") for n, r in H.REMEDIES.items()}))
    # A TEMP LEDGER (2026-09-25): this pass used to write its dry-run rows into the LIVE
    # ops/highway.jsonl, where one held the real node restart for an hour (18:45:50).
    a_ms, _i_ms = H.run_once(dry_run=True, health=_mesh_health("aaaaaaaaaaaa", "ffffffffffff"), ledger=tmp_ledger())
    check("H1w ...and run_once still ALERTS on it, with the numbers -- a finding "
          "with no remedy is not a finding nobody is told about",
          any("mesh_source_split" in a and "phone:5001" in a for a in a_ms),
          str([a[:120] for a in a_ms if "mesh_source_split" in a]))

    # head_commitment_broken and consent_chain_broken arrived 2026-10-29 (takeover
    # resistance) and H1v caught them with no coverage here, which is exactly what
    # H1v is for. Both are ALARM-only on purpose: a tamper of the signed HEAD-
    # commitment ledger or of Tetsu's consent hash-chain must be SEEN by a person,
    # never auto-"healed" (that would erase the evidence), and each touches a
    # NEVER_AUTOMATIC word ('key' for re-signing, 'consent'). Their both-ways
    # behaviour is pinned in test_hw1_takeover_detectors.py; what is driven HERE is
    # the one property this file is about -- the class boundary: no remedy, of any
    # class, may point at either, or a tamper could be graded as auto-fixable.
    for _g in ("head_commitment_broken", "consent_chain_broken", "model_drift", "model_swapped"):
        check("H1tk %s is a registered detector" % _g, _g in H.DETECTORS)
        check("H1tk %s has NO remedy pointed at it -- a tamper must never auto-heal" % _g,
              [n for n, r in H.REMEDIES.items()
               if _g in (r.get("for") or []) or _g in (r.get("async_for") or [])] == [],
              str({n: r.get("for") for n, r in H.REMEDIES.items()}))
        _st_g = H.DETECTORS[_g]().get("state")
        check("H1tk %s runs and returns a valid state against the real tree" % _g,
              _st_g in (H.PRESENT, H.ABSENT, H.UNKNOWN), str(_st_g))

    # gateway_impostor arrived 2026-11-23 (A475) and H1v caught it with no coverage here. Same class boundary as the
    # takeover guards: a model swap behind the TETSU gateway is a person's call, so no remedy may point at it. Its
    # both-ways behaviour is pinned in test_a475_gateway_attest.py; it is driven here with a stub check, never the
    # real gateway (this suite does not reach the network).
    check("H1tk gateway_impostor is a registered detector", "gateway_impostor" in H.DETECTORS)
    check("H1tk gateway_impostor has NO remedy pointed at it -- a swap must never auto-heal",
          [n for n, r in H.REMEDIES.items() if "gateway_impostor" in (r.get("for") or [])
           or "gateway_impostor" in (r.get("async_for") or [])] == [])
    _gi = H.detect_gateway_impostor(check=lambda: {"results": {"LEG": {"status": "mismatch", "why": "x"}},
                                                   "holds": {"c3" * 32: {}}})
    check("H1tk gateway_impostor reads a mismatch as PRESENT", _gi.get("state") == H.PRESENT, str(_gi))

    # app_install_futile arrived 2026-09-18 (A147) and H1v caught it with no
    # coverage here, third in a row, which is the whole argument for that
    # guard. Its behaviour is pinned in test_h2_update_witness.py (F1-F12,
    # driven both ways and mutation-tested); what is driven HERE is this
    # file's own subject -- the class boundary, and the one property that
    # matters about this condition: the ONLY remedy pointed at it is the one
    # that needs a person. The fix for a phone whose installer throws is on
    # the phone, so anything automatic graded against this would be graded
    # against a condition it cannot clear, which is what quarantined
    # fetch_build in this file's first live hour.
    _paired = [n for n, r in H.REMEDIES.items()
               if "app_install_futile" in (r.get("for") or [])]
    check("H1w app_install_futile is paired ONLY with the PROPOSE_ONLY remedy "
          "-- nothing on this PC can clear a phone's installer",
          _paired == ["install_on_phone"]
          and H.REMEDIES["install_on_phone"]["klass"] == H.PROPOSE_ONLY,
          str(_paired))

    import covenant_app_update as _AU
    _real_if = _AU.install_futility
    try:
        _AU.install_futility = lambda *a, **k: {
            "futile": True, "complete": 3, "proved": 3, "bytes": 135490068,
            "want": "0.1.568+2e61e52", "have": "0.1.475+13b946a",
            "why": "delivered whole 3 times and still on 0.1.475+13b946a"}
        r_fu = H.detect_app_install_futile()
        _AU.install_futility = lambda *a, **k: {
            "futile": False, "complete": 0, "proved": 0, "bytes": 0,
            "want": "0.1.568+2e61e52", "have": "0.1.568+2e61e52",
            "why": "phone is on 0.1.568+2e61e52 -- installed"}
        r_fu0 = H.detect_app_install_futile()
        _AU.install_futility = lambda *a, **k: {
            "futile": False, "why": "could not be measured: OSError: nope"}
        r_fuU = H.detect_app_install_futile()
    finally:
        _AU.install_futility = _real_if
    check("H1w app_install_futile is PRESENT on a proved-futile delivery and "
          "carries the count, the bytes and both versions",
          r_fu["state"] == H.PRESENT and r_fu["measured"]["proved"] == 3
          and r_fu["measured"]["bytes"] == 135490068
          and r_fu["measured"]["have"] == "0.1.475+13b946a", r_fu["measured"])
    check("H1w ...ABSENT once the phone reports the build, so it can clear",
          r_fu0["state"] == H.ABSENT, r_fu0["measured"])
    check("H1w ...and UNKNOWN when the measurement could not be taken -- an "
          "unreadable ledger is not evidence that the phone is fine",
          r_fuU["state"] == H.UNKNOWN, r_fuU["measured"])

    # judge_seat_missing arrived 2026-09-19 (A151) -- the fourth detector H1v
    # has met without coverage, and the fourth time it earned its keep. Driven
    # HERE both ways, because the point of this one is that an absent seat is
    # LOUD: a policy naming a file that is not there must read PRESENT, and the
    # real tree -- both models on disk -- must read ABSENT.
    import covenant_judge_defer as _D
    _real_lp = _D.load_policy
    try:
        _D.load_policy = lambda *a, **k: {"second_student": "no_such_model_here.json", "both_seats": True}
        r_js = H.detect_judge_seat_missing()
        _D.load_policy = lambda *a, **k: {"second_student": "fallback_model_2.json", "both_seats": True}
        r_js0 = H.detect_judge_seat_missing()
    finally:
        _D.load_policy = _real_lp
    check("H1w judge_seat_missing is PRESENT when the policy seats a judge whose "
          "model file is not on disk -- the silence A151 named",
          r_js["state"] == H.PRESENT and "second_student" in r_js["measured"]["missing"],
          str(r_js["measured"])[:90])
    check("H1w ...and ABSENT when every seated judge has its model on disk",
          r_js0["state"] == H.ABSENT, str(r_js0["measured"])[:60])
    check("H1w judge_seat_missing has NO remedy -- a missing model is a person's "
          "or the nightly distill's to restore, never this engine's",
          [n for n, r in H.REMEDIES.items()
           if "judge_seat_missing" in (r.get("for") or [])] == [])

    # ---- H1v: nothing registered may go undriven, and every detector must
    # be able to say UNKNOWN
    #
    # Today's errors were one family: asserting from a derived source instead
    # of the primary one, and never asking whether the check could fail. A
    # detector nobody drives is the purest form of it -- it has never been
    # observed returning anything, so its silence means nothing. This audit
    # names the gap instead of trusting that the suite grew with the registry.
    import io as _io
    src = _io.open(os.path.join(HERE, "test_h1_highway.py"), encoding="utf-8").read()
    # stale_test_mesh / evict_test_mesh arrived 2026-09-21 (A187, his words: "Fix the test
    # nodes but tetsu needs to begin handling these fixes also well between him and pc").
    # Driven here with the two measurements stubbed: ports answering, and whether a
    # covenant_one.py sweep is running. The remedy is never run for real in a suite.
    # A214b: REAL listeners on ephemeral ports, not a mock of urlopen. The
    # detector now asks the SOCKET whether anything is there before it asks
    # HTTP -- a dropped SYN to a closed 60x0 port cost ~2.0 s, three times a
    # minute, 56% of all sensing -- so a urlopen mock alone would short-circuit
    # before reaching the fake and pass while measuring nothing. These bind and
    # answer /health for real. The ports are ephemeral, so a sweep's own test
    # nodes on 6000/6020/6060 can never collide with this check.
    import http.server as _hs
    import json as _json
    import threading as _th

    class _HealthOK(_hs.BaseHTTPRequestHandler):
        def do_GET(self):                                         # noqa: N802
            b = _json.dumps({"node_id": "TESTMESH"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def log_message(self, *_a):
            return

    _real_sr = H._sweep_running
    _servers, _ports = [], []
    for _i in range(3):
        _srv = _hs.HTTPServer(("127.0.0.1", 0), _HealthOK)
        _th.Thread(target=_srv.serve_forever, daemon=True).start()
        _servers.append(_srv)
        _ports.append(_srv.server_address[1])
    try:
        H._sweep_running = lambda: False
        r_tm = H.detect_stale_test_mesh(ports=tuple(_ports))
        H._sweep_running = lambda: True
        r_tm_owned = H.detect_stale_test_mesh(ports=tuple(_ports))
        H._sweep_running = lambda: None
        r_tm_unk = H.detect_stale_test_mesh(ports=tuple(_ports))
    finally:
        for _srv in _servers:
            _srv.shutdown()
        H._sweep_running = _real_sr
    try:
        H._sweep_running = lambda: False
        r_tm_none = H.detect_stale_test_mesh(ports=tuple(_ports))   # same ports, now closed
    finally:
        H._sweep_running = _real_sr
    check("H1x stale_test_mesh: REAL listeners with no sweep running is PRESENT, naming the ports",
          r_tm["state"] == H.PRESENT and sorted(r_tm["measured"]["test_ports_up"]) == sorted(_ports), str(r_tm)[:150])
    check("H1x stale_test_mesh: the same ports with a sweep running is ABSENT (a sweep owns its nodes)",
          r_tm_owned["state"] == H.ABSENT and "owns them" in r_tm_owned["measured"].get("note", ""), str(r_tm_owned)[:150])
    check("H1x stale_test_mesh: the process list unreadable is UNKNOWN, never ABSENT",
          r_tm_unk["state"] == H.UNKNOWN and "error" in r_tm_unk["measured"], str(r_tm_unk)[:150])
    check("H1x stale_test_mesh: nothing listening on those ports is ABSENT, so the condition can clear",
          r_tm_none["state"] == H.ABSENT and r_tm_none["measured"]["test_ports_up"] == [], str(r_tm_none)[:150])
    ok_dry, note_dry = H.remedy_evict_test_mesh({"test_ports_up": [6000, 6020]}, dry_run=True)
    ok_no, note_no = H.remedy_evict_test_mesh({"test_ports_up": []}, dry_run=False)
    try:
        H._sweep_running = lambda: None
        ok_unk, note_unk = H.remedy_evict_test_mesh({"test_ports_up": [6000]}, dry_run=False)
    finally:
        H._sweep_running = _real_sr
    check("H1x evict_test_mesh: a dry run names the ports and ends nothing; nothing up ends nothing; an unreadable process list ends nothing",
          ok_dry and "6000, 6020" in note_dry and not ok_no and not ok_unk and "nothing ended" in note_unk, (note_dry, note_no, note_unk))
    check("H1x evict_test_mesh is AUTO_REVERSIBLE, stateless, paired only with stale_test_mesh, and its pattern carries the test port range, never a bare script name",
          H.REMEDIES["evict_test_mesh"]["klass"] == H.AUTO_REVERSIBLE and H.REMEDIES["evict_test_mesh"]["for"] == ["stale_test_mesh"]
          and "60[0-9]0" in inspect.getsource(H.remedy_evict_test_mesh) and "'*run_node.py*'" not in inspect.getsource(H.remedy_evict_test_mesh))

    # defender_threat arrived 2026-09-21 (A201, his words: "virus protection showed a trojan ensure spyware
    # cannot survive our enviroment and we can track where it came from"). Driven with Defender's reader
    # stubbed and the threat ledger redirected; no remedy is paired, on purpose (the quarantine is
    # Defender's and the false-positive call is a person's).
    _real_dd, _real_thr = H._defender_detections, H.THREATS
    _thr = os.path.join(tempfile.mkdtemp(prefix="h1_thr_"), "threats.jsonl")
    try:
        H.THREATS = _thr
        H._defender_detections = lambda hours=24: [{"t": "2026-09-21T15:05:37", "id": "2147735505", "ok": True,
                                                    "process": "C:\\x\\python3.12.exe", "resources": "file:_C:\\Temp\\covenant_one_1\\tools\\llama\\llama-gguf-split.exe"}]
        r_dt = H.detect_defender_threat()
        r_dt2 = H.detect_defender_threat()
        H._defender_detections = lambda hours=24: []
        r_dt0 = H.detect_defender_threat()
        H._defender_detections = lambda hours=24: None
        r_dtU = H.detect_defender_threat()
    finally:
        H._defender_detections, H.THREATS = _real_dd, _real_thr
    _thr_rows = [json.loads(l) for l in open(_thr, encoding="utf-8")] if os.path.exists(_thr) else []
    check("H1y defender_threat: a detection in the last day is PRESENT, naming the file, the writing process and whether Defender acted",
          r_dt["state"] == H.PRESENT and r_dt["measured"]["detections_24h"] == 1 and "llama-gguf-split" in r_dt["measured"]["newest"]["resources"]
          and r_dt["measured"]["newest"]["acted"] is True and "python3.12" in r_dt["measured"]["newest"]["process"], str(r_dt)[:200])
    check("H1y the same detection is kept ONCE in the threat ledger across two reads", len(_thr_rows) == 1 and _thr_rows[0]["threat_id"] == "2147735505", _thr_rows)
    check("H1y no detection is ABSENT; an unreadable history is UNKNOWN, never ABSENT", r_dt0["state"] == H.ABSENT and r_dtU["state"] == H.UNKNOWN and "error" in r_dtU["measured"], (r_dt0, r_dtU))
    check("H1y no remedy is paired with defender_threat (the quarantine is Defender's; the false-positive call is a person's)",
          not [n for n, r in H.REMEDIES.items() if "defender_threat" in (r.get("for") or [])])

    # defense_lapse arrived 2026-09-21 (A202, his words: "need the most advanced defender and anti spyware
    # defense that will ever exist ensure it constantly adapts to protect the mycelal network"). Driven with
    # Defender's status stubbed and the wire's ledger redirected; no remedy is paired, on purpose.
    import covenant_mycelium as _MY
    _real_ds, _real_myl = H._defender_status, _MY.LEDGER
    _myl = os.path.join(tempfile.mkdtemp(prefix="h1_my_"), "mycelium.jsonl")
    try:
        _MY.LEDGER = _myl
        fine = {"RealTimeProtectionEnabled": True, "AMServiceEnabled": True, "AntivirusSignatureAge": 1, "QuickScanAge": 3, "FullScanAge": 20}
        H._defender_status = lambda: dict(fine)
        r_ok = H.detect_defense_lapse()
        H._defender_status = lambda: dict(fine, RealTimeProtectionEnabled=False)
        r_off = H.detect_defense_lapse()
        H._defender_status = lambda: dict(fine, AntivirusSignatureAge=9, QuickScanAge=30, FullScanAge=40)
        r_stale = H.detect_defense_lapse()
        H._defender_status = lambda: None
        r_unk = H.detect_defense_lapse()
        with open(_myl, "w", encoding="utf-8") as fh:
            now_s = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            for _i in range(25):
                fh.write(json.dumps({"kind": "refused", "addr": "192.168.1.77", "path": "/m/agent", "why": "unsigned", "t": now_s}) + "\n")
            fh.write(json.dumps({"kind": "admitted", "addr": "192.168.1.50", "path": "/m/agent", "who": "phone", "t": now_s}) + "\n")
        H._defender_status = lambda: dict(fine)
        r_noisy = H.detect_defense_lapse()
    finally:
        H._defender_status, _MY.LEDGER = _real_ds, _real_myl
    check("H1z defense_lapse: protection on, fresh signatures, a recent scan, a quiet wire -> ABSENT with the readings", r_ok["state"] == H.ABSENT and r_ok["measured"]["real_time"] is True and r_ok["measured"]["lapses"] == [], str(r_ok)[:200])
    check("H1z real-time protection OFF -> PRESENT, named", r_off["state"] == H.PRESENT and any("OFF" in x for x in r_off["measured"]["lapses"]), r_off["measured"]["lapses"])
    check("H1z stale signatures and no scan in a fortnight -> PRESENT, both named", r_stale["state"] == H.PRESENT and len(r_stale["measured"]["lapses"]) == 2, r_stale["measured"]["lapses"])
    check("H1z an unreadable status is UNKNOWN, never ABSENT", r_unk["state"] == H.UNKNOWN)
    check("H1z twenty-five refusals from one address in a day -> PRESENT naming the address and its count; the admitted row is not counted",
          r_noisy["state"] == H.PRESENT and any("192.168.1.77 x25" in x for x in r_noisy["measured"]["lapses"]) and r_noisy["measured"]["wire_refusals_24h"] == {"192.168.1.77": 25}, r_noisy["measured"])
    _paired_dl = [n for n, r in H.REMEDIES.items() if "defense_lapse" in (r.get("for") or [])]
    ok_rt, why_rt = H.remedy_refresh_defender({"lapses": ["real-time protection is OFF"]}, dry_run=False)
    ok_dry, why_dry = H.remedy_refresh_defender({"lapses": ["signatures are 9 days old", "no scan in 30 days"]}, dry_run=True)
    ok_none, why_none = H.remedy_refresh_defender({"lapses": []}, dry_run=False)
    check("H1z defense_lapse is paired ONLY with refresh_defender (AUTO_REVERSIBLE): signatures and a quick scan, never a setting",
          _paired_dl == ["refresh_defender"] and H.REMEDIES["refresh_defender"]["klass"] == H.AUTO_REVERSIBLE, _paired_dl)
    check("H1z the remedy refuses real-time OFF (a person's setting), names both mendable lapses in a dry run, and does nothing with no lapse",
          ok_rt is False and "mine to mend" in why_rt and ok_dry and "signatures are 9 days old" in why_dry and "no scan in 30 days" in why_dry and ok_none is False, (why_rt, why_dry, why_none))

    # ---- H1sc: the sweep measured THIS core (A278, 2026-10-06, his words: "keep expanding the highway").
    # A temp tree with its own core file and transcripts; the remedy's process list and launcher are
    # stand-ins, so no test can start a real sweep.
    import hashlib as _hl
    _sc = tempfile.mkdtemp(prefix="h1sc_")
    with open(os.path.join(_sc, "covenant_unified_v8.py"), "wb") as _fh:
        _fh.write(b"# core v2\n")
    _disk = _hl.sha256(b"# core v2\n").hexdigest()[:12]

    def _transcript(name, core, verdict="PASS", partial=False):
        with open(os.path.join(_sc, name), "w", encoding="utf-8") as fh:
            fh.write(("# scope: PARTIAL\n" if partial else "") + "  core  covenant_unified_v8.py  10 bytes  sha256 %s\n"
                     "  suites run  178\n  checks failed  0\n  RESULT: %s. ...\n" % (core, verdict))
    r_none = H.detect_sweep_not_current(here=_sc)["state"]
    _transcript("OLD.txt", "0123456789ab")
    r_old = H.detect_sweep_not_current(here=_sc)
    _transcript("ONLY.txt", _disk, partial=True)
    r_partial = H.detect_sweep_not_current(here=_sc)["state"]
    _transcript("NEW.txt", _disk, verdict="FAIL")
    r_new = H.detect_sweep_not_current(here=_sc)
    check("H1sc sweep_not_current: no sweep UNKNOWN; a sweep of another core PRESENT (naming both); a partial "
          "run of this core does not count; a full sweep of this core ABSENT even when it says FAIL (that is sweep_red's)",
          r_none == H.UNKNOWN and r_old["state"] == H.PRESENT and r_old["measured"]["transcript_core"] == "0123456789ab"
          and r_old["measured"]["disk_core"] == _disk and r_partial == H.PRESENT and r_new["state"] == H.ABSENT,
          (r_none, r_old, r_partial, r_new))
    # ---- H1nc (A376, 2026-10-19, his words: "The highway's supposed to be repairing itself and it's not. Fix it").
    # A FAILED sweep of THIS core with commits landed after it does not speak for the tree: the 10-18 sweep failed on
    # A117.8c, A373 fixed it in a hook file, and run_full_sweep and rerun_unclean held each other for five hours.
    _sc2 = tempfile.mkdtemp(prefix="h1nc_")
    with open(os.path.join(_sc2, "covenant_unified_v8.py"), "wb") as _fh:
        _fh.write(b"# core v2\n")

    def _t2(verdict, head_line=True):
        with open(os.path.join(_sc2, "ONE_RUN.txt"), "w", encoding="utf-8") as fh:
            fh.write("  core  covenant_unified_v8.py  10 bytes  sha256 %s\n%s  suites run  178\n  checks failed  0\n"
                     "  RESULT: %s. ...\n" % (_disk, "  git HEAD      02e8f6a A368/A369: a commit\n" if head_line else "", verdict))
    _t2("FAIL")
    nc_moved = H.detect_sweep_not_current(here=_sc2, head="d2139213d2f3aaaa")
    nc_same = H.detect_sweep_not_current(here=_sc2, head="02e8f6a0000000000")
    _t2("PASS")
    nc_green = H.detect_sweep_not_current(here=_sc2, head="d2139213d2f3aaaa")
    _t2("FAIL", head_line=False)
    nc_nohead = H.detect_sweep_not_current(here=_sc2, head="d2139213d2f3aaaa")
    check("H1nc a FAILED sweep of this core with commits landed since is PRESENT (naming both heads); the same HEAD, a "
          "green sweep, or a transcript naming no HEAD stay ABSENT",
          nc_moved["state"] == H.PRESENT and nc_moved["measured"]["transcript_head"] == "02e8f6a"
          and nc_moved["measured"]["head"] == "d2139213d2f3" and nc_same["state"] == H.ABSENT
          and nc_green["state"] == H.ABSENT and nc_nohead["state"] == H.ABSENT,
          (nc_moved, nc_same["state"], nc_green["state"], nc_nohead["state"]))
    check("H1nc its measurement carries no 'verdict' key, so run_full_sweep serves it without waiting on rerun_unclean "
          "(the A289 gate that held both for five hours on 10-18/19)",
          "verdict" not in nc_moved["measured"] and "rerun_unclean speaks first" not in
          (H.remedy_run_full_sweep(nc_moved["measured"], dry_run=True)[1] or ""), nc_moved["measured"])
    _rs = H.REMEDIES.get("run_full_sweep") or {}
    # A289: and sweep_red, but only once a clean targeted re-run has shown the red transient (H1tr below)
    check("H1sc run_full_sweep is paired with sweep_not_current and sweep_red: AUTO_REVERSIBLE, stateless, async, at most once in 6 h",
          _rs.get("for") == ["sweep_not_current", "sweep_red"] and _rs.get("klass") == H.AUTO_REVERSIBLE and _rs.get("kind") == "stateless"
          and _rs.get("async") is True and _rs.get("cooldown_s", 0) >= 6 * 3600, _rs)
    _real_sc = (H._sweep_cmdlines, H._sweep_launch, sys.argv[0],
                {k: os.environ.get(k) for k in ("COVENANT_ONE_TRANSCRIPT", "COVENANT_INSECURE_MOCK_JUDGE")})
    _launched = []
    try:
        H._sweep_launch = lambda cmd, log: (_launched.append(cmd), type("P", (), {"pid": 4242})())[1]
        H._sweep_cmdlines = lambda: []
        ok_test, why_test = H.remedy_run_full_sweep({"disk_core": _disk}, dry_run=False)   # argv[0] is this suite
        sys.argv[0] = "covenant_watchdog.py"
        for k in _real_sc[3]:
            os.environ.pop(k, None)
        H._sweep_cmdlines = lambda: ["4711 python covenant_one.py"]
        ok_busy, why_busy = H.remedy_run_full_sweep({"disk_core": _disk}, dry_run=False)
        H._sweep_cmdlines = lambda: None
        ok_blind, why_blind = H.remedy_run_full_sweep({"disk_core": _disk}, dry_run=False)
        H._sweep_cmdlines = lambda: []
        ok_dry, why_dry = H.remedy_run_full_sweep({"disk_core": _disk}, dry_run=True)
        n_before = len(_launched)
        ok_go, why_go = H.remedy_run_full_sweep({"disk_core": _disk}, dry_run=False)
    finally:
        H._sweep_cmdlines, H._sweep_launch, sys.argv[0] = _real_sc[0], _real_sc[1], _real_sc[2]
        for k, v in _real_sc[3].items():
            if v is not None:
                os.environ[k] = v
    if os.name == "nt":
        check("H1sc the remedy declines from a test, beside a running sweep, and when it cannot look; a dry run starts nothing",
              ok_test is False and "test" in why_test and ok_busy is False and "already running" in why_busy
              and ok_blind is False and ok_dry is True and n_before == 0, (why_test, why_busy, why_blind, why_dry, _launched))
        check("H1sc ...and with the way clear it starts exactly one covenant_one.py",
              ok_go is True and len(_launched) == 1 and _launched[0][-1].endswith("covenant_one.py") and "4242" in why_go, (why_go, _launched))
    else:
        check("H1sc off Windows the remedy declines (it cannot see a running sweep) and starts nothing",
              ok_go is False and not _launched, (why_go, _launched))

    # ---- H1am: free granted and silent (A279, 2026-10-06). Every input is a stand-in.
    _n = 1_900_000_000.0
    _g = {"granted": True}
    am = {
        "no_grant": H.detect_ambassador_stalled(grant=None or {}, paused=(False, ""), rounds=[], now=_n)["state"],
        "paused": H.detect_ambassador_stalled(grant=_g, paused=(True, "isolated 2026-10-04: ..."), rounds=[{"at": _n - 600}], now=_n),
        "fresh": H.detect_ambassador_stalled(grant=_g, paused=(False, ""), rounds=[{"at": _n - 3 * 3600}], now=_n)["state"],
        "stale": H.detect_ambassador_stalled(grant=_g, paused=(False, ""), rounds=[{"at": _n - 9 * 3600}, {"t": "2001-01-01T00:00:00Z"}], now=_n),
        "never": H.detect_ambassador_stalled(grant=_g, paused=(False, ""), rounds=[], now=_n)["state"],
    }
    check("H1am ambassador_stalled: no grant ABSENT (his choice); paused PRESENT with the pause's own words; a round 3 h ago "
          "ABSENT; none in 9 h PRESENT; no round ever on record UNKNOWN",
          am["no_grant"] == H.ABSENT and am["paused"]["state"] == H.PRESENT and "isolated" in am["paused"]["measured"]["why"]
          and am["fresh"] == H.ABSENT and am["stale"]["state"] == H.PRESENT and am["stale"]["measured"]["last_live_round_h"] == 9.0
          and am["never"] == H.UNKNOWN, am)
    _rws = [{"kind": "reply", "sent": True}, {"kind": "round", "t": "r1"},
            {"kind": "reply", "why": "held by covenant's judge (no view -- not an objection)", "tetsu": "REFUSE"},
            {"kind": "reply", "why": "held by covenant's judge (no view -- not an objection)"},
            {"kind": "reply", "why": "refused by covenant's judge: quorum=violates"},
            {"kind": "reply", "why": "HELD by Moltbook's own rate limit -- 1 comment per 20s"},
            {"kind": "reply", "sent": True, "tetsu": "SEND"}, {"kind": "round", "t": "r2"}]
    _iso = H.detect_ambassador_stalled(grant=_g, paused=(True, "isolated"), rounds=[{"at": _n - 600}], now=_n, sends=_rws)
    _lr = _iso["measured"].get("last_rounds") or []
    check("H1am when isolated, the road says BY WHAT: per round, held with no view, convicted, rate-limited, sent, and "
          "what Tetsu reviewed and refused (A296)",
          len(_lr) == 2 and _lr[0]["sent"] == 1 and _lr[1] == {"t": "r2", "tried": 5, "sent": 1, "held_no_view": 2, "convicted": 1,
                                                                "rate_limited": 1, "other": 0, "tetsu_reviewed": 2, "tetsu_refused": 1},
          _lr)
    # A348c (2026-10-14): any word counted as a review, so SKIP -- returned before he is asked (reviews_per_run spent, no
    # grant, a dry run, money) -- read as one: 48 "reviewed" for the 04:13Z round of 10-14, when he read 6.
    _hold = "held by covenant's judge (no view -- not an objection)"
    _rws3 = [{"kind": "round", "t": "r0"}, {"kind": "reply", "sent": True, "tetsu": "SEND"},
             {"kind": "reply", "why": "HELD by Moltbook's own rate limit -- 1 comment per 20s", "tetsu": "SEND"},
             {"kind": "reply", "why": _hold, "tetsu": "REFUSE"}, {"kind": "reply", "why": _hold, "tetsu": "PAUSE"},
             {"kind": "reply", "why": _hold, "tetsu": "NONE"}, {"kind": "reply", "why": _hold, "tetsu": None}] \
        + [{"kind": "reply", "why": _hold, "tetsu": "SKIP"}] * 4 + [{"kind": "round", "t": "r1"}]
    _lr3 = H._round_breakdown(_rws3)[-1]
    check("H1am3 a SKIP (never asked) is not a review; SEND, REFUSE, PAUSE and NONE (each an ask) are (A348c)",
          (_lr3["tried"], _lr3["held_no_view"], _lr3["tetsu_reviewed"], _lr3["tetsu_refused"]) == (10, 8, 5, 1), _lr3)
    # A300 (2026-10-07): a starved round (the model could not write) ran but did not speak.
    _sv = lambda h, w="RuntimeError: no weights fit: free 1.6 GB": {"at": _n - h * 3600, "starved": w}  # noqa: E731
    am_s = {
        "starved_after": H.detect_ambassador_stalled(grant=_g, paused=(False, ""), rounds=[{"at": _n - 9 * 3600}, _sv(6), _sv(3)], now=_n),
        "only_starved": H.detect_ambassador_stalled(grant=_g, paused=(False, ""), rounds=[_sv(1)], now=_n),
        "spoke_since": H.detect_ambassador_stalled(grant=_g, paused=(False, ""), rounds=[_sv(6), {"at": _n - 3 * 3600}], now=_n),
    }
    check("H1am a starved round does not reset the stall clock and is named with the model's error; one that spoke "
          "after it clears it (A300)",
          am_s["starved_after"]["state"] == H.PRESENT and am_s["starved_after"]["measured"]["starved"]["rounds"] == 2
          and "could not write" in am_s["starved_after"]["measured"]["why"] and "no weights fit" in am_s["starved_after"]["measured"]["why"]
          and am_s["only_starved"]["state"] == H.PRESENT and am_s["spoke_since"]["state"] == H.ABSENT
          and "starved" not in am_s["spoke_since"]["measured"], am_s)
    # A325 (2026-10-10): A300's rule as written read a round that starved PART-WAY as one that did not write (branch
    # a300-starved-round-claim-as-written-2026-10-10; retracted as A300-STARVED). The 08:10Z round of 10-10, as stand-in.
    _pr = {"at": _n - 2 * 3600, "starved": "ConnectionResetError: [WinError 10054] closed by the remote host",
           "replied": 1, "refused": 87, "deferred": 6}
    am_p = {
        "part": H.detect_ambassador_stalled(grant=_g, paused=(False, ""), rounds=[{"at": _n - 20 * 3600}, _pr], now=_n),
        "none_written": H.detect_ambassador_stalled(grant=_g, paused=(False, ""),
                                                    rounds=[{"at": _n - 20 * 3600}, dict(_pr, replied=0, refused=0)], now=_n),
    }
    check("H1am2 a round that wrote 88 replies before its model failed could write: it resets the clock and is named "
          "part_starved, not a stall; the same round with nothing written still reads as a stall (A325)",
          am_p["part"]["state"] == H.ABSENT and am_p["part"]["measured"]["last_live_round_h"] == 2.0
          and "ConnectionResetError" in (am_p["part"]["measured"].get("part_starved") or "")
          and "starved" not in am_p["part"]["measured"]
          and am_p["none_written"]["state"] == H.PRESENT and am_p["none_written"]["measured"]["starved"]["rounds"] == 1, am_p)
    # A349 B13 (2026-10-14): free's round row counts a reply Moltbook's rate limit held, or that Moltbook created and hid,
    # apart from "refused" now. Such a round still wrote.
    am_b13 = H.detect_ambassador_stalled(grant=_g, paused=(False, ""), now=_n, rounds=[
        {"at": _n - 20 * 3600}, dict(_pr, replied=0, refused=0, rate_held=2, hidden=1)])
    check("H1amB13 a round that wrote 3 replies Moltbook rate-held or hid before its model failed could write: it resets "
          "the clock and is named part_starved, not a stall (A349 B13)",
          am_b13["state"] == H.ABSENT and am_b13["measured"]["last_live_round_h"] == 2.0
          and "ConnectionResetError" in (am_b13["measured"].get("part_starved") or "")
          and "starved" not in am_b13["measured"], am_b13)
    _am_paired =[n for n, r in H.REMEDIES.items() if "ambassador_stalled" in (r.get("for") or [])]
    check("H1am no remedy: lifting a pause is his, and a round speaks in public", _am_paired == [], _am_paired)

    # ---- H1ak: Tetsu up and failing (A282, 2026-10-06). Stand-in rows, a fixed clock.
    _ta = 1_900_000_000.0
    _okr = lambda ago: {"at": _ta - ago, "ok": True, "ms": 900}                                    # noqa: E731
    _bad = lambda ago: {"at": _ta - ago, "ok": False, "ms": 34500, "error": "HTTPError: HTTP Error 500"}  # noqa: E731
    ak = {
        "failing": H.detect_tetsu_asks_failing(rows=[_bad(60), _bad(120), _okr(180), _bad(240)], now=_ta),
        "healthy": H.detect_tetsu_asks_failing(rows=[_okr(60), _okr(120), _bad(180), _okr(240)], now=_ta)["state"],
        "too_few": H.detect_tetsu_asks_failing(rows=[_bad(60), _bad(120)], now=_ta)["state"],
        "old": H.detect_tetsu_asks_failing(rows=[_bad(3 * 3600), _bad(3 * 3600 + 5), _bad(3 * 3600 + 9)], now=_ta)["state"],
    }
    check("H1ak tetsu_asks_failing: 3 of 4 recent asks failed PRESENT naming the error; 1 of 4 ABSENT; 2 asks too few to "
          "judge ABSENT; failures older than the window ABSENT",
          ak["failing"]["state"] == H.PRESENT and "500" in ak["failing"]["measured"]["last_error"]
          and ak["healthy"] == H.ABSENT and ak["too_few"] == H.ABSENT and ak["old"] == H.ABSENT, ak)
    import covenant_model as _CMk
    _real_asks = _CMk.ASKS
    try:
        _CMk.ASKS = os.path.join(tempfile.mkdtemp(prefix="h1ak_"), "absent.jsonl")
        r_noledger = H.detect_tetsu_asks_failing(now=_ta)["state"]
    finally:
        _CMk.ASKS = _real_asks
    check("H1ak no ledger here is UNKNOWN, never ABSENT", r_noledger == H.UNKNOWN, r_noledger)

    # ---- H1ps: the phone gone silent (A329, 2026-10-11). Stand-in rows and wire, a fixed clock; nothing is run.
    _tp = 1_900_000_000.0
    _row = lambda ago: {"when": _tp - ago, "t": "stand-in", "battery": 94}                           # noqa: E731
    _wire = {"online": False, "last_seen": "stand-in"}
    ps = {
        "silent": H.detect_phone_silent(last=_row(53 * 3600), now=_tp, wire=_wire),
        "fresh": H.detect_phone_silent(last=_row(600), now=_tp, wire=_wire)["state"],
        "edge": H.detect_phone_silent(last=_row(H.PHONE_SILENT_S - 1), now=_tp, wire=_wire)["state"],
    }
    check("H1ps phone_silent: 53 h without a check-in PRESENT with the wire's view beside it; 10 min ABSENT; "
          "just under the threshold ABSENT",
          ps["silent"]["state"] == H.PRESENT and ps["silent"]["measured"]["tailscale"]["online"] is False
          and ps["silent"]["measured"]["age_h"] == 53.0 and ps["fresh"] == H.ABSENT and ps["edge"] == H.ABSENT, ps)
    _real_pc = H.PHONE_CHECKINS
    try:
        H.PHONE_CHECKINS = os.path.join(tempfile.mkdtemp(prefix="h1ps_"), "absent.jsonl")
        r_nophone = H.detect_phone_silent(now=_tp, wire={})["state"]
    finally:
        H.PHONE_CHECKINS = _real_pc
    check("H1ps no check-in on record here is UNKNOWN, never ABSENT", r_nophone == H.UNKNOWN, r_nophone)
    _d = tempfile.mkdtemp(prefix="h1ps_tail_")
    _f = os.path.join(_d, "c.jsonl")
    with open(_f, "w", encoding="utf-8") as _fh:
        for _i in range(3000):
            _fh.write(json.dumps({"when": 1000 + _i, "t": "r%d" % _i, "pad": "x" * 40}) + "\n")
        _fh.write("not json\n")
    check("H1ps the newest check-in is read from the end of the file, past a torn last line",
          (H._last_phone_checkin(_f) or {}).get("t") == "r2999", H._last_phone_checkin(_f))
    check("H1ps registered on the road, with no remedy (the phone is his device)",
          H.DETECTORS.get("phone_silent") is H.detect_phone_silent
          and not [n for n, r in H.REMEDIES.items() if "phone_silent" in (r.get("for") or [])])

    # ---- H1mt: the phone checks in and takes no message (2026-12-24). Stand-in rows, marks and check-ins.
    _beats = [_tp - 600 * i for i in range(200)]                   # one every ten minutes, for 33 hours
    _msg = lambda ago, i="m1", **k: dict({"id": i, "at": _tp - ago, "kind": "message"}, **k)          # noqa: E731
    _taken = lambda marks, rows, beats=None: H.detect_messages_not_taken(                               # noqa: E731
        marks=marks, rows=rows, beats=_beats if beats is None else beats, now=_tp)["state"]
    mt = {
        "dead line": _taken({"m0": _tp - 9 * 3600}, [_msg(8 * 3600)]),
        "never confirmed anything": _taken({}, [_msg(8 * 3600)]),
        "in the two hour hold": _taken({"m0": _tp - 7000}, [_msg(6900)]),
        "nothing waits": _taken({"m0": _tp - 20 * 3600}, [_msg(21 * 3600, "m0")]),
        "folded into a summary": _taken({"s": _tp - 20 * 3600}, [_msg(30 * 3600), _msg(21 * 3600, "s", kind="summary", covers=["m1"])]),
        "new after a quiet night": _taken({"m0": _tp - 12 * 3600}, [_msg(1800)]),
        "back after two days away": _taken({"m0": _tp - 48 * 3600}, [_msg(40 * 3600)], [_tp - 1200, _tp - 600, _tp]),
        "no check-in here": _taken({}, [_msg(8 * 3600)], []),
    }
    check("H1mt messages_not_taken: PRESENT only when a message waited through 24 check-ins and none was confirmed; a hold, a "
          "quiet night, a phone just back and a folded message are ABSENT; no check-in here is UNKNOWN",
          [mt.pop("dead line"), mt.pop("never confirmed anything")] == [H.PRESENT] * 2 and mt.pop("no check-in here") == H.UNKNOWN
          and set(mt.values()) == {H.ABSENT}, mt)
    check("H1mt the check-in times are read from the end of the file, past a torn last line",
          H._phone_beats(_f)[-1] == 3999.0 and H._phone_beats(_f + ".none") == [], H._phone_beats(_f)[-2:])
    check("H1mt registered on the road, with no remedy and with a card that says what he can do",
          H.DETECTORS.get("messages_not_taken") is H.detect_messages_not_taken
          and not [n for n, r in H.REMEDIES.items() if "messages_not_taken" in (r.get("for") or [])]
          and "messages_not_taken" in __import__("covenant_fixplan").FIX)

    # ---- H1tf: the covenant witnesses threefold (A294, 2026-10-07). A stand-in reader; nothing is fetched.
    import hashlib as _hlt
    _G = "0" * 64

    def _chain(n, break_at=None):
        lines, prev = [], None
        import sys as _s
        _s.path.insert(0, os.path.join(HERE, "ai_memory_system"))
        import memory_store as _ms
        prev = _ms.GENESIS
        for i in range(n):
            rec = {"at": i, "action": "put", "name": "m%d" % i, "agent": "t", "sha256": "x", "prev": prev if i != break_at else "f" * 64}
            ln = json.dumps(rec, sort_keys=True)
            lines.append(ln)
            prev = _hlt.sha256(ln.encode("utf-8")).hexdigest()
        return "\n".join(lines) + "\n"
    _files0 = ["task-a.md", "jlens-a.md", "task-b.md", "task-b-ocr.md", "jlens-b.md", "task-old.md", ".trash/task-z.md"]
    _tfc = os.path.join(tempfile.mkdtemp(prefix="h1tf_"), "tf.json")
    r0 = H.detect_threefold_witness(read=lambda repo: (_chain(5), _files0), now=1000.0, cache=_tfc)
    r1 = H.detect_threefold_witness(read=lambda repo: (_chain(6), _files0 + ["task-c.md", "jlens-c.md"]), now=5000.0, cache=_tfc)
    r2 = H.detect_threefold_witness(read=lambda repo: (_chain(7), _files0 + ["task-d.md"]), now=9000.0, cache=_tfc)
    r3 = H.detect_threefold_witness(read=lambda repo: (_chain(7, break_at=3), _files0), now=13000.0, cache=_tfc)
    r4 = H.detect_threefold_witness(read=lambda repo: (_ for _ in ()).throw(OSError("offline")), now=17000.0, cache=_tfc)
    check("H1tf threefold_witness: a verifying chain with only the first reading's gaps ABSENT (the gap named); a complete new "
          "task ABSENT; a NEW task without its third (L-Lens) leg PRESENT; a broken chain PRESENT naming the line; unreadable UNKNOWN",
          r0["state"] == H.ABSENT and r0["measured"]["known_gaps"] == ["old"] and r1["state"] == H.ABSENT
          and r2["state"] == H.PRESENT and r2["measured"]["new_gaps"] == ["d"]
          and r3["state"] == H.PRESENT and r3["measured"]["chain_ok"] is False and r3["measured"]["broken_at"] == 4
          and r4["state"] == H.UNKNOWN, (r0, r1, r2, r3, r4))
    # A302: the third leg by discovery -- renamed legs (jspace-, lspace-) count; a reading cached in the future is not used.
    _tfc2 = os.path.join(tempfile.mkdtemp(prefix="h1tf2_"), "tf.json")
    _files2 = ["task-a.md", "jlens-a.md", "task-old.md"]
    q0 = H.detect_threefold_witness(read=lambda repo: (_chain(5), _files2), now=1000.0, cache=_tfc2)
    q1 = H.detect_threefold_witness(read=lambda repo: (_chain(6), _files2 + ["task-e.md", "lspace-e.md", "task-f.md",
                                                                              "jspace-f.md", "task-g.md"]), now=5000.0, cache=_tfc2)
    with open(_tfc2, "w", encoding="utf-8") as _fh:
        json.dump({"at": time.time() + 99999, "known_gaps": ["old"], "last": {"state": "STALE", "measured": {}}}, _fh)
    _real_tfc = H.THREEFOLD_CACHE
    try:
        H.THREEFOLD_CACHE = _tfc2
        _orig_read = H._threefold_read
        H._threefold_read = lambda repo: (_chain(5), _files2)
        q2 = H.detect_threefold_witness(now=time.time())
    finally:
        H.THREEFOLD_CACHE = _real_tfc
        H._threefold_read = _orig_read
    check("H1tf a leg under a new name (lspace-, jspace-) is a leg; only a task with no sibling leg at all is a gap, and "
          "the leg names seen are reported; a reading cached in the future is not reused (A302)",
          q0["state"] == H.ABSENT and q1["state"] == H.PRESENT and q1["measured"]["new_gaps"] == ["g"]
          and q1["measured"]["legs"] == {"jlens": 1, "jspace": 1, "lspace": 1} and q2["state"] == H.ABSENT, (q1, q2))
    # A304: a witnessed head -- a rewritten middle with every later link recomputed verifies, and is still caught.
    def _chain_forged(n, forge_at):
        import sys as _s
        _s.path.insert(0, os.path.join(HERE, "ai_memory_system"))
        import memory_store as _ms
        lines, prev = [], _ms.GENESIS
        for i in range(n):
            rec = {"at": i, "action": "put", "name": "m%d" % i, "agent": "t", "sha256": "FORGED" if i == forge_at else "x",
                   "prev": prev}
            ln = json.dumps(rec, sort_keys=True)
            lines.append(ln)
            prev = _hlt.sha256(ln.encode("utf-8")).hexdigest()
        return "\n".join(lines) + "\n"
    _tfc3 = os.path.join(tempfile.mkdtemp(prefix="h1tf3_"), "tf.json")
    w0 = H.detect_threefold_witness(read=lambda repo: (_chain(5), _files2), now=1000.0, cache=_tfc3)
    w1 = H.detect_threefold_witness(read=lambda repo: (_chain(6), _files2), now=5000.0, cache=_tfc3)
    w2 = H.detect_threefold_witness(read=lambda repo: (_chain_forged(6, 1), _files2), now=9000.0, cache=_tfc3)
    kept = json.load(open(_tfc3, encoding="utf-8")).get("head_witness") or {}
    w2b = H.detect_threefold_witness(read=lambda repo: (_chain_forged(6, 1), _files2), now=11000.0, cache=_tfc3)
    w3 = H.detect_threefold_witness(read=lambda repo: (_chain(3), _files2), now=13000.0, cache=_tfc3)
    check("H1tf a witnessed head (A304): an extended history ABSENT; a middle rewritten with every later link "
          "recomputed -- which verify_chain passes -- PRESENT 'history rewritten'; the witness is not moved by it; "
          "a shortened ledger PRESENT",
          w0["state"] == H.ABSENT and w1["state"] == H.ABSENT
          and w2["state"] == H.PRESENT and w2["measured"]["chain_ok"] is True and "history_rewritten" in w2["measured"]
          and kept.get("entries") == 6 and w2b["state"] == H.PRESENT
          and w3["state"] == H.PRESENT and "history_rewritten" in w3["measured"],
          (w1["state"], w2, kept, w2b["state"], w3["state"]))
    # ---- H1pe: a public commit naming a real address (A306, 2026-10-07). Stand-in API answers; nothing fetched.
    _REAL = "someone.private@example.org"
    _NR = "1+u@users.noreply.github.com"

    def _cm(sha, author, committer):
        return {"sha": sha + "0" * 33, "commit": {"author": {"email": author, "date": "2026-10-07T10:00:00Z"},
                                                   "committer": {"email": committer}}}
    _api = {"repos": [{"name": "a"}, {"name": "b"}, {"name": "c", "private": True}, {"name": "d", "fork": True}],
            "a": [_cm("aaaaaaa", _REAL, _NR), _cm("aaaaaab", _NR, "noreply@github.com")], "b": [_cm("bbbbbbb", _NR, _NR)],
            "c": [_cm("ccccccc", _REAL, _REAL)], "d": [_cm("ddddddd", _REAL, _REAL)], "e": [_cm("eeeeeee", _NR, _REAL)]}
    _asked = []

    def _get(path):
        _asked.append(path)
        if path.startswith("/users/"):
            return list(_api["repos"])
        return list(_api[path.split("/")[3]])
    _pec = os.path.join(tempfile.mkdtemp(prefix="h1pe_"), "pe.json")
    p0 = H.detect_public_email_exposure(get=_get, now=1000.0, cache=_pec)
    _api["a"].insert(0, _cm("aaaaaac", _REAL, _REAL))
    _api["repos"].append({"name": "e"})
    p1 = H.detect_public_email_exposure(get=_get, now=9000.0, cache=_pec)
    p2 = H.detect_public_email_exposure(get=lambda p: (_ for _ in ()).throw(OSError("offline")), now=17000.0, cache=_pec)
    check("H1pe public_email_exposure: repos DISCOVERED (private and forks skipped, never read); the first reading's "
          "exposure counted, not alarmed (ABSENT); a NEW exposed commit PRESENT, including a repo that appeared later "
          "and a committer-only exposure; the API unreadable UNKNOWN",
          p0["state"] == H.ABSENT and p0["measured"]["repos"] == ["a", "b"] and p0["measured"]["known"] == 1
          and not any("/c/" in a or "/d/" in a for a in _asked)
          and p1["state"] == H.PRESENT and p1["measured"]["new"] == ["a@aaaaaac", "e@eeeeeee"]
          and p1["measured"]["newest"]["e"]["fields"] == ["committer"] and p2["state"] == H.UNKNOWN, (p0, p1, p2))
    check("H1pe the address itself is never copied into a reading or the cache -- only repo, sha, field and date",
          _REAL not in json.dumps([p0, p1]) and _REAL not in open(_pec, encoding="utf-8").read())
    check("H1pe no remedy: history is his to rewrite, and another agent's commit settings are that agent's",
          [n for n, r in H.REMEDIES.items() if "public_email_exposure" in (r.get("for") or [])] == [])
    check("H1tf no remedy: the repository and its code are his and Grok's",
          [n for n, r in H.REMEDIES.items() if "threefold_witness" in (r.get("for") or [])] == [])

    # ---- H1st: Moltbook strikes (A283, 2026-10-06; restated A324, 2026-10-10 -- the checks as A283 wrote them are on
    # branch a283-strikes-check-as-written-2026-10-10, retracted as A283-STRIKES). Stand-in ledger rows.
    _ts = 1_900_000_000.0
    _v = lambda req, sol, ab=False, ago=3600, **kw: {"t": "x", "at": _ts - ago, "author": "a", "verification":  # noqa: E731
                                                     dict({"required": req, "solved": sol, "abstained": ab}, **kw)}
    _seq = lambda ks: [_v(True, k == "S", ab=k == "a", ago=3600 * (len(ks) - i)) for i, k in enumerate(ks)]  # noqa: E731
    _st = lambda rows: H.detect_moltbook_strikes(rows=rows, now=_ts)  # noqa: E731
    st_ = {
        "clean": _st([_v(True, True), _v(False, False), {"kind": "reply"}]),
        "reset": _st(_seq("FFFFS")),
        "reset_unordered": _st(list(reversed(_seq("FFFFS")))),
        "run5": _st(_seq("SFaFaa")),
        "abstained5": _st(_seq("Saaaaa")),
        "run4": _st(_seq("Saaaa")),
        "old": _st([_v(True, False, ago=8 * 86400)]),
        "none": _st([{"kind": "reply", "sent": True}]),
    }
    check("H1st moltbook_strikes reads the run of unsolved challenges at the end, as Moltbook's rule does: all solved "
          "ABSENT; four failures then a solve ABSENT (the 10-10 case, PRESENT as A283 wrote it), in ledger order or not; "
          "five unsolved PRESENT, abstentions counted (five abstentions alone were ABSENT as A283 wrote it); four ABSENT; "
          "an old failure is the run but not the week; nothing on record UNKNOWN",
          st_["clean"]["state"] == H.ABSENT and st_["clean"]["measured"]["run"] == 0
          and st_["reset"]["state"] == H.ABSENT and st_["reset"]["measured"]["run"] == 0
          and st_["reset"]["measured"]["failed_7d"] == 4 and st_["reset"]["measured"]["longest_run_7d"] == 4
          and st_["reset_unordered"]["state"] == H.ABSENT
          and st_["run5"]["state"] == H.PRESENT and st_["run5"]["measured"]["run"] == 5 and "suspends" in st_["run5"]["measured"]["why"]
          and st_["abstained5"]["state"] == H.PRESENT and st_["abstained5"]["measured"]["abstained_7d"] == 5
          and st_["run4"]["state"] == H.ABSENT and st_["run4"]["measured"]["run"] == 4
          and st_["old"]["state"] == H.ABSENT and st_["old"]["measured"]["run"] == 1 and st_["old"]["measured"]["failed_7d"] == 0
          and st_["none"]["state"] == H.UNKNOWN, st_)
    _det = _st([_v(True, False, ago=7200), _v(True, False, answer="12.00",
                                             response={"success": False, "http": 400, "error": "Incorrect answer"})])
    check("H1st a failure names what was answered and what Moltbook said when the row kept them, and says when it did not "
          "(A324)", _det["measured"]["failed"][0].endswith("answer and reply not kept (before A324)")
          and _det["measured"]["failed"][1].endswith("answered 12.00, HTTP 400 Incorrect answer"), _det["measured"])
    check("H1st no remedy: the account is his", [n for n, r in H.REMEDIES.items() if "moltbook_strikes" in (r.get("for") or [])] == [])

    # ---- H1sk: the schedule is alive (A281, 2026-10-06). Stand-in task lists; the scheduler is never read here.
    _t = 1_900_000_000.0
    _ok = {"name": "CovenantGuard", "state": "Ready", "last_run": _t - 120, "next_run": _t + 60, "missed": 0}
    sk = {
        "alive": H.detect_schedule_stalled(tasks=[_ok], now=_t)["state"],
        "late": H.detect_schedule_stalled(tasks=[_ok, dict(_ok, name="CovenantDistill", next_run=_t - 2 * 3600)], now=_t),
        "missed": H.detect_schedule_stalled(tasks=[dict(_ok, missed=2)], now=_t)["state"],
        "disabled": H.detect_schedule_stalled(tasks=[dict(_ok, state="Disabled", next_run=_t - 9 * 3600)], now=_t),
        "unread": H.detect_schedule_stalled(tasks=None if False else [], now=_t)["state"],
    }
    check("H1sk schedule_stalled: firing ABSENT; a task 2 h overdue PRESENT naming it; missed runs PRESENT; a DISABLED task "
          "listed and not flagged (his choice); no task here UNKNOWN",
          sk["alive"] == H.ABSENT and sk["late"]["state"] == H.PRESENT and "CovenantDistill" in sk["late"]["measured"]["stalled"][0]
          and sk["missed"] == H.PRESENT and sk["disabled"]["state"] == H.ABSENT and sk["disabled"]["measured"]["disabled"] == ["CovenantGuard"]
          and sk["unread"] == H.UNKNOWN, sk)
    check("H1sk no remedy: the scheduler's configuration is his",
          [n for n, r in H.REMEDIES.items() if "schedule_stalled" in (r.get("for") or [])] == [])

    # A556: a one-week capture completed its last five-minute slot, with an earlier miss still on file.
    _end = 1704067200 + 7 * 86400  # 2024-01-08 00:00 UTC
    _once = dict(kind="MSFT_TaskTimeTrigger", enabled=True, start="2024-01-01T01:00:00+01:00",
                 end=None, delay=None, duration="P7D", interval="PT5M", stop=True)
    _done = dict(name="Capture", state="Ready", enabled=True, missed=1, next_run=None,
                 last_run=_end - 299, result=0, triggers=[_once])
    _past = H.detect_schedule_stalled(tasks=[_done], now=_end + 1)
    check("H1sk completed finite window: historical miss visible without an active stall",
          _past["state"] == H.ABSENT and not _past["measured"]["stalled"]
          and _past["measured"].get("history") == [dict(name="Capture", missed=1,
                                                        last_run=_end - 299, window_end=_end)], _past)
    _bad = {
        "unknown trigger count": dict(_done, triggers=None),
        "second trigger": dict(_done, triggers=[_once, _once]),
        "next run exists": dict(_done, next_run=_end + 600),
        "next run overdue": dict(_done, next_run=_end - 7200),
        "no next-run field": {k: v for k, v in _done.items() if k != "next_run"},
        "failed": dict(_done, result=1),
        "unknown result": dict(_done, result=None),
        "running": dict(_done, state="Running"),
        "no recorded run": dict(_done, last_run=None),
        "missed last slot": dict(_done, last_run=_end - 301),
        "later manual start": dict(_done, last_run=_end + 1),
    }
    for _change in (dict(kind="MSFT_TaskDailyTrigger"), dict(enabled=False), dict(start="2024-01-01T00:00:00"),
                    dict(start="unknown"), dict(delay="PT1H"), dict(end="2024-01-01T04:00:00Z"),
                    dict(duration=None), dict(duration="P1M"), dict(interval="PT0S"), dict(stop=False)):
        _bad[str(_change)] = dict(_done, triggers=[dict(_once, **_change)])
    _lost = [key for key, row in _bad.items()
             if H.detect_schedule_stalled(tasks=[row], now=_end + 1)["state"] != H.PRESENT]
    check("H1sk an active window, incomplete evidence or a missed final slot still warns",
          not _lost and H.detect_schedule_stalled(tasks=[_done], now=_end - 1)["state"] == H.PRESENT, _lost)
    _mix = H.detect_schedule_stalled(tasks=[_done, dict(_done, name="Active", next_run=_end + 60)], now=_end + 1)
    check("H1sk completed capture does not hide another task's missed run",
          _mix["state"] == H.PRESENT and _mix["measured"]["stalled"] == ["Active missed 1 run(s)"], _mix)
    # fromisoformat alone accepts arbitrary separators and normalizes +00:60 into +01:00.
    _ambiguous = ("2024-01-01X01:00:00+01:00", "2024-01-01T01:00:00+00:60")
    check("H1sk a malformed start cannot certify a finished window",
          all(H.detect_schedule_stalled(tasks=[dict(_done, triggers=[dict(_once, start=s)])],
                                        now=_end + 1)["state"] == H.PRESENT for s in _ambiguous))
    _saved_schedule = H._schedule_cache
    try:
        H._schedule_cache = {"tasks": [_done], "at": _end - 1}
        _old_read = H.detect_schedule_stalled(now=_end + 1)
    finally:
        H._schedule_cache = _saved_schedule
    check("H1sk crossing the deadline cannot turn a pre-deadline cached reading into proof",
          _old_read["state"] == H.PRESENT, _old_read)

    # A clock rollback must not borrow completion from a future cached observation.
    import json as _sk_json
    import subprocess as _sk_process
    from types import SimpleNamespace as _sk_namespace
    from unittest.mock import patch as _sk_patch
    with _sk_patch.object(H, "_schedule_cache", {"tasks": [_done], "at": _end + 1}):
        _future_read = H.detect_schedule_stalled(now=_end - 1)
    check("H1sk a future cached observation cannot clear an active window",
          _future_read["state"] == H.PRESENT, _future_read)

    # 2026-12-24: a task that is GONE. Only the reading before can tell, and a reading that failed tells nothing.
    def _readings(*lists):
        with _sk_patch.object(H, "_schedule_cache", {"at": 0.0, "tasks": None}), \
                _sk_patch.object(H, "_read_schedule", side_effect=list(lists)):
            got = [H.detect_schedule_stalled(now=_t + i * (H.SCHEDULE_EVERY_S + 1)) for i in range(len(lists))]
        return [(g["state"], g["measured"].get("stalled")) for g in got]
    _both = [dict(_ok, next_run=_t + 9999), dict(_ok, name="CovenantDistill", next_run=_t + 9999)]
    _went = _readings(_both, _both[:1], None, _both[:1], _both)
    check("H1sk a task that an earlier reading listed is named when it is gone, until it is back; a failed reading says neither",
          [s for s, _ in _went] == [H.ABSENT, H.PRESENT, H.UNKNOWN, H.PRESENT, H.ABSENT]
          and _went[1][1] == ["CovenantDistill is gone from the scheduler (last there 0.2 h ago)"], _went)
    _none = _readings(_both, [])[1]
    check("H1sk all of them gone at once is not a machine without a schedule", _none[0] == H.PRESENT and len(_none[1]) == 2, _none)
    check("H1sk a list that never held it, and a row without a name, accuse nobody",
          _readings(_both[:1], _both[:1])[1][0] == H.ABSENT
          and "gone" not in str(_readings(_both, [_both[0], dict(_both[1], name=None)])[1]))

    _over = dict(_ok, name="CovenantCapture", next_run=None, triggers=[dict(kind="MSFT_TaskTimeTrigger")])
    _boot = dict(_over, name="CovenantGuard-Boot", triggers=[dict(kind="MSFT_TaskBootTrigger")])
    _off = [_both[0], dict(_both[1], state="Disabled")]
    _taken = [_readings(*x, _both[:1])[-1][0] for x in ([[_both[0], _over]], [_both, _off], [[_both[0], _boot]])]
    check("H1sk a job whose window was over, or that was switched off, may be taken away; one that starts with the machine may not",
          _taken == [H.ABSENT, H.ABSENT, H.PRESENT], _taken)

    # refine_check_red (2026-12-24): the lines it reads are driven in test_rk1_refine_kept_tools.py.
    check("H1rk refine_check_red: no log on this machine is UNKNOWN, never clear; no remedy",
          H.detect_refine_check_red(path=os.path.join("no_such_folder", "refine_check.log"))["state"] == H.UNKNOWN
          and [n for n, r in H.REMEDIES.items() if "refine_check_red" in (r.get("for") or [])] == [])

    # Exercise the real Windows decoder on every platform without invoking PowerShell.
    def _schedule_replay(rows, code=0):
        reply = _sk_process.CompletedProcess([], code, _sk_json.dumps(rows))
        with _sk_patch.object(H, "os", _sk_namespace(name="nt")), \
                _sk_patch.object(H, "_schedule_cache", {"tasks": None, "at": 0}), \
                _sk_patch.object(_sk_process, "run", return_value=reply) as run:
            reading = H.detect_schedule_stalled(now=_end + 1)
            return reading["state"], run.call_args[0][0][-1]

    _ready = dict(name="ReadyTask", state="Ready", enabled=True, missed=0, next_known=True, next=_end + 600)
    _partial = dict(_ready, name="Unread", missed=None, next=None, next_known=False)
    _valid, _schedule_ps = _schedule_replay(_ready)
    check("H1sk task information errors terminate the read and nonzero exit cannot certify a clear schedule",
          _valid == H.ABSENT and "Get-ScheduledTaskInfo -ErrorAction Stop" in _schedule_ps
          and _schedule_replay(_ready, 1)[0] == _schedule_replay(_partial, 1)[0] == H.UNKNOWN)
    check("H1sk zero misses and no next run need explicit evidence",
          all(_schedule_replay([_ready, row])[0] == H.UNKNOWN for row in
              (_partial, dict(_ready, missed=None), dict(_ready, next_known=False),
               {k: v for k, v in _ready.items() if k != "next"})))
    check("H1sk a partial row cannot mask a known missed or overdue task",
          _schedule_replay([_partial, dict(_ready, missed=1)])[0] == H.PRESENT
          and _schedule_replay([dict(_ready, missed=None, next=_end - 7200), _partial])[0] == H.PRESENT)

    # ---- H1tr: a red shown transient gets its full sweep (A289); a real failure never does.
    _tr_dir = tempfile.mkdtemp(prefix="h1tr_")
    _art = os.path.join(_tr_dir, "ONE_RUN.txt")
    _heal = os.path.join(_tr_dir, "sweep_heal_last.txt")
    _start_before = H.SWEEP_HEAL_START
    open(_art, "w").write("RESULT: FAIL")
    _real_tr = (H.SWEEP_HEAL, H._sweep_cmdlines, H._sweep_launch, sys.argv[0],
                {k: os.environ.get(k) for k in ("COVENANT_ONE_TRANSCRIPT", "COVENANT_INSECURE_MOCK_JUDGE")})
    _launched_tr = []
    _red = {"verdict": "FAIL", "artifact": _art, "unclean": ["test_wb1_web.py"]}
    try:
        H.SWEEP_HEAL = _heal
        H.SWEEP_HEAL_START = os.path.join(_tr_dir, "retry-start.json")
        os.utime(_art, (time.time() - 90,) * 2)
        with open(H.SWEEP_HEAL_START, "w", encoding="utf-8") as _start:
            json.dump(dict(at=time.time() - 30, suites=_red["unclean"]), _start)
        H._sweep_cmdlines = lambda: []
        H._sweep_launch = lambda cmd, log: (_launched_tr.append(cmd), type("P", (), {"pid": 77})())[1]
        sys.argv[0] = "covenant_watchdog.py"
        for k in _real_tr[4]:
            os.environ.pop(k, None)
        no_heal = H.remedy_run_full_sweep(_red, dry_run=False)
        open(_heal, "w").write("  suites not clean    1  -> test_wb1_web.py" + chr(10))
        os.utime(_heal, (os.path.getmtime(_art) + 60,) * 2)
        unclean = H.remedy_run_full_sweep(_red, dry_run=False)
        # WATCHDOG-RETRY-EVIDENCE-2027-01-01: keep the old fixture as a refusal.
        open(_heal, "w").write("  suites not clean    0" + chr(10))
        os.utime(_heal, (os.path.getmtime(_art) + 60,) * 2)
        cut = H.remedy_run_full_sweep(_red, dry_run=False)
        check("H1tr the tally alone cannot start a full sweep", not cut[0] and not _launched_tr, cut)
        from test_p25_sweep_red import retry_pair
        _body, _raw = retry_pair(_red["unclean"][0])
        with open(_heal, "w", encoding="utf-8") as _finished:
            _finished.write(_body)
        with open(os.path.splitext(_heal)[0] + ".results.json", "w", encoding="utf-8") as _measures:
            json.dump(_raw, _measures)
        clean = H.remedy_run_full_sweep(_red, dry_run=False)
        os.utime(_heal, (os.path.getmtime(_art) - 60,) * 2)
        stale = H.remedy_run_full_sweep(_red, dry_run=False)
    finally:
        H.SWEEP_HEAL_START = _start_before
        H.SWEEP_HEAL, H._sweep_cmdlines, H._sweep_launch, sys.argv[0] = _real_tr[0], _real_tr[1], _real_tr[2], _real_tr[3]
        for k, v in _real_tr[4].items():
            if v is not None:
                os.environ[k] = v
    if os.name == "nt":
        check("H1tr for sweep_red: no re-run yet declines; an unclean re-run declines; a clean re-run newer than the sweep "
              "starts exactly one full sweep; a clean re-run OLDER than the sweep declines",
              no_heal[0] is False and unclean[0] is False and "real failure" in unclean[1] and clean[0] is True
              and stale[0] is False and len(_launched_tr) == 1, (no_heal, unclean, clean, stale, _launched_tr))

    _ru = H.REMEDIES["rerun_unclean"]
    check("H1tr rerun_unclean is graded after the full sweep it hands on has had time (A290), not at once",
          "sweep_red" in (_ru.get("async_for") or []) and _ru.get("grade_after_s", 0) >= 3600, _ru)

    # ---- H1rs: the road watches its own progress (A377, 2026-10-19, his words: "you and tetsu find a constantly
    # healing fix", "that he can handle alone"). detect_road_stalled reads a synthetic ledger; break_stall is run
    # against a stub remedy so no real repair starts. Real wall clock, because quarantine_state reads time.time().
    _NOW = time.time()

    def _led(remedy, detector, outcome, dt_h, **kw):
        return dict({"remedy": remedy, "detector": detector, "outcome": outcome, "dry_run": False,
                     "at": _NOW - dt_h * 3600}, **kw)

    # a condition red for 3 h, every pass a quarantine refusal: PRESENT, kind quarantine
    q_rows = [_led("restart_nodes", "source_drift", "refused", 3.0 - i * 0.2,
                   why="quarantined: measured not fixing it 2 times") for i in range(15)]
    r_q = H.detect_road_stalled(rows=q_rows, now=_NOW)
    # a condition red for 3 h, every pass a proposal (a person decides): NOT a stall, and not even in 'waiting'
    p_rows = [_led("install_on_phone", "app_build_gap", "proposed", 3.0 - i * 0.2) for i in range(15)]
    r_p = H.detect_road_stalled(rows=p_rows, now=_NOW)
    # red only 1 h: too soon
    s_rows = [_led("restart_nodes", "source_drift", "refused", 1.0 - i * 0.1,
                   why="quarantined: measured not fixing it 2 times") for i in range(8)]
    r_s = H.detect_road_stalled(rows=s_rows, now=_NOW)
    # a remedy RAN 1.5 h ago, then quarantine refusals since: the run resets at the ran row, so only ~1 h of
    # refusals stand -> not yet a stall. Without the reset the old refusals would read as a 5 h stall.
    a_rows = ([_led("restart_nodes", "source_drift", "refused", 5.0 - i * 0.3, why="quarantined: measured not fixing it 2 times") for i in range(10)]
              + [_led("restart_nodes", "source_drift", "did not fix", 1.5, ran=True)]
              + [_led("restart_nodes", "source_drift", "refused", 1.0 - i * 0.1, why="quarantined: measured not fixing it 2 times") for i in range(9)])
    r_a = H.detect_road_stalled(rows=a_rows, now=_NOW)
    # last row older than the gap: no longer being worked -> not reported
    old_rows = [_led("restart_nodes", "source_drift", "refused", 10.0 + i,
                     why="quarantined: measured not fixing it 2 times") for i in range(15)]
    r_old = H.detect_road_stalled(rows=old_rows, now=_NOW)
    # a self-wait hold (A376 shape): PRESENT, but break_stall must not retry it
    w_rows = [_led("run_full_sweep", "sweep_red", "held", 3.0 - i * 0.2,
                   why="sweep_red: no targeted re-run since this sweep -- rerun_unclean speaks first") for i in range(15)]
    r_w = H.detect_road_stalled(rows=w_rows, now=_NOW)
    # a declined hold alone (the remedy's own grounds): reported in 'waiting', not PRESENT
    d_rows = [_led("fetch_build", "phone_build_behind_core", "held", 3.0 - i * 0.2,
                   detail="nothing newer to fetch -- still on build 252d3e1") for i in range(15)]
    r_d = H.detect_road_stalled(rows=d_rows, now=_NOW)
    check("H1rs road_stalled: a 3 h quarantine stall is PRESENT; a 3 h run of proposals is not (a person decides); "
          "1 h is too soon; a remedy that RAN clears it; a stall older than the gap is not reported; a self-wait is "
          "PRESENT; a declined-only hold is 'waiting', not PRESENT",
          r_q["state"] == H.PRESENT and r_q["measured"]["stalled"][0]["detector"] == "source_drift"
          and r_p["state"] == H.ABSENT and not r_p["measured"]["waiting"] and r_s["state"] == H.ABSENT and r_a["state"] == H.ABSENT
          and r_old["state"] == H.ABSENT and r_w["state"] == H.PRESENT
          and r_d["state"] == H.ABSENT and any(x["detector"] == "phone_build_behind_core" for x in r_d["measured"]["waiting"]),
          (r_q["state"], r_p["state"], r_s["state"], r_a["state"], r_old["state"], r_w["state"], r_d["state"]))

    # break_stall: a stub remedy, quarantined, that the road is stalled on. One retry with the quarantine lifted
    # heals it (the stub's condition clears); a self-wait stall is declined; a recent retry backs the next off.
    _real_rem = dict(H.REMEDIES)
    _stub_state = {"ran": False}                 # the stub condition is PRESENT until its remedy runs, then ABSENT
    _ran_live = []

    def _stub(measured, dry_run=True):
        if not dry_run:
            _ran_live.append(True)
            _stub_state["ran"] = True            # the quarantine was a grading mistake: the retry clears it
        return (not dry_run), ("would run" if dry_run else "ran the stub")
    try:
        H.REMEDIES["_stub_fix"] = {"fn": _stub, "klass": H.AUTO_REVERSIBLE, "for": ["_stub_cond"],
                                   "kind": "stateless", "touches": [], "benefit": {}}
        H.DETECTORS["_stub_cond"] = lambda health=None: {"state": H.ABSENT if _stub_state["ran"] else H.PRESENT, "measured": {}}
        _bl = os.path.join(tempfile.mkdtemp(prefix="h1rs_"), "l.jsonl")
        # two real failures quarantine the stub (a grading mistake, say), three hours of refusals since
        for i in range(2):
            H.write_ledger(_led("_stub_fix", "_stub_cond", "did not fix", 5.0 - i, ran=True), _bl)
        for i in range(15):
            H.write_ledger(_led("_stub_fix", "_stub_cond", "refused", 3.0 - i * 0.2,
                                why="quarantined: measured not fixing it 2 times"), _bl)
        assert H.quarantine_state("_stub_fix", _bl)[0] == "quarantined"
        stuck = H.detect_road_stalled(now=_NOW, ledger=_bl)
        m = dict(stuck["measured"])
        dry = H.remedy_break_stall(m, dry_run=True)
        live = H.remedy_break_stall(m, dry_run=False)             # stub runs, condition clears -> fixed
        broke_row = H.read_ledger(_bl)[-1]
        healed = H.quarantine_state("_stub_fix", _bl)[0]          # a fix clears the quarantine
        # backoff: a stall still standing, with a stall_break retry 1 h ago, must wait (2 h for the 2nd attempt)
        _bb = os.path.join(tempfile.mkdtemp(prefix="h1bb_"), "l.jsonl")
        H.write_ledger(_led("_stub_fix", "_stub_cond", "did not fix", 1.0, ran=True, stall_break="retry (A377)"), _bb)
        back_m = {"stalled": [{"detector": "_stub_cond", "since_at": _NOW - 3 * 3600,
                               "holds": {"_stub_fix": {"kind": "quarantine", "why": "quarantined: ..."}}}],
                  "_ledger": _bb}
        again = H.remedy_break_stall(back_m, dry_run=False)
        # a self-wait stall offers break_stall nothing to run
        wait_only = H.remedy_break_stall({"stalled": [{"detector": "sweep_red", "since_at": _NOW - 3 * 3600,
                                          "holds": {"run_full_sweep": {"kind": "self-wait", "why": "speaks first"}}}],
                                          "_ledger": _bl}, dry_run=False)
        # A377b: a STATEFUL quarantined remedy is never retried by break_stall (a retry could repeat its action --
        # Moltbook/AiiCLI). The stub above is stateless and IS retried; a stateful twin of it is declined.
        H.REMEDIES["_stub_stateful"] = {"fn": _stub, "klass": H.AUTO_REVERSIBLE, "for": ["_stub_cond2"],
                                        "kind": "mutating", "undo": "x", "touches": [], "benefit": {}}
        H.DETECTORS["_stub_cond2"] = lambda health=None: {"state": H.PRESENT, "measured": {}}
        _bs = os.path.join(tempfile.mkdtemp(prefix="h1sf_"), "l.jsonl")
        for i in range(2):
            H.write_ledger(_led("_stub_stateful", "_stub_cond2", "did not fix", 4.0 - i, ran=True), _bs)
        for i in range(10):
            H.write_ledger(_led("_stub_stateful", "_stub_cond2", "refused", 3.0 - i * 0.2,
                                why="quarantined: measured not fixing it 2 times"), _bs)
        sf = H.remedy_break_stall(dict(H.detect_road_stalled(now=_NOW, ledger=_bs)["measured"]), dry_run=True)
        check("H1rs2 break_stall never retries a STATEFUL quarantined remedy -- a repeat could redo its action (A377b)",
              sf[0] is False and "repeat its action" in sf[1], sf)

        check("H1rs break_stall lifts a quarantine for ONE retry (the stub runs and the condition clears -> the "
              "quarantine is cleared), backs off a retry 1 h after the last, and runs nothing for a self-wait stall",
              stuck["state"] == H.PRESENT and dry[0] is True and "_stub_cond/_stub_fix" in dry[1]
              and live[0] is True and _ran_live == [True] and broke_row.get("stall_break") and broke_row.get("outcome") == "fixed"
              and healed == "ok"
              and again[0] is False and "backing off" in again[1]
              and wait_only[0] is False and "own grounds or a person" in wait_only[1],
              (dry, live, broke_row.get("outcome"), healed, again, wait_only))
    finally:
        H.REMEDIES.clear(); H.REMEDIES.update(_real_rem)
        H.DETECTORS.pop("_stub_cond", None)
        H.DETECTORS.pop("_stub_cond2", None)

    # ---- H1sr: the original _sweep_running is itself again (A289). A278 redefined the name; the eviction remedy's
    # `is not False` then saw [] and refused every eviction. The REAL function is called here, not a stub.
    _r = H._sweep_running()
    check("H1sr _sweep_running (A200) answers True/False/None, and the full-sweep remedy's lister is a different function",
          (_r is True or _r is False or _r is None) and H._sweep_running is not H._sweep_cmdlines, (_r, H._sweep_running))

    # ---- H1tt: Tetsu on the road (A276, 2026-10-06, his words: "get the road green and start expanding
    # the highway"). Two READS of covenant_model.readiness(), driven with a stand-in, each way. No remedy
    # may be paired with either: the model is NEVER_AUTOMATIC and freeing memory is his (A252).
    _mem = lambda: {"verdict": "FAIL", "why": "Tetsu cannot answer: free 1.4 GB", "free_gb": 1.4, "needs_gb": 2.1,  # noqa: E731
                    "smallest": "Qwen3.5-2B-Q4_K_M.gguf"}
    _up = lambda: {"verdict": "PASS", "why": "up: qwen2.5-3b-instruct-q4_k_m.gguf", "free_gb": 0.8}  # noqa: E731
    _orphan = lambda: {"verdict": "UNDETERMINED", "managed": False, "why": "a server answers ... no state (A265)"}  # noqa: E731
    _noruntime = lambda: {"verdict": "FAIL", "why": "no runtime at tools/llama/llama-server.exe"}  # noqa: E731
    _broken = lambda: (_ for _ in ()).throw(OSError("keeper unreadable"))  # noqa: E731
    tc = {n: H.detect_tetsu_cannot_answer(ready=f)["state"] for n, f in
          (("mem", _mem), ("up", _up), ("orphan", _orphan), ("noruntime", _noruntime), ("broken", _broken))}
    check("H1tt tetsu_cannot_answer: the memory case PRESENT; up ABSENT; unmanaged, no runtime (a clone) and an "
          "unreadable keeper UNKNOWN -- never ABSENT for what it could not read",
          tc == {"mem": H.PRESENT, "up": H.ABSENT, "orphan": H.UNKNOWN, "noruntime": H.UNKNOWN, "broken": H.UNKNOWN}, tc)
    mu = {n: H.detect_model_unmanaged(ready=f)["state"] for n, f in
          (("orphan", _orphan), ("up", _up), ("mem", _mem), ("broken", _broken))}
    check("H1tt model_unmanaged: a server the keeper has no record of PRESENT; managed or nothing up ABSENT; "
          "unreadable UNKNOWN", mu == {"orphan": H.PRESENT, "up": H.ABSENT, "mem": H.ABSENT, "broken": H.UNKNOWN}, mu)
    # A287 (2026-10-06): this check said neither condition has a remedy, "freeing memory is his". A252 -- his own
    # words, "find a way to safely ensure tetsus operation" -- left CLOSING to him; a trim closes nothing. So
    # tetsu_cannot_answer now has exactly one remedy, the trim, and model_unmanaged still has none.
    _tt_paired = sorted((n, f) for n, r in H.REMEDIES.items() for f in (r.get("for") or [])
                        if f in ("tetsu_cannot_answer", "model_unmanaged"))
    check("H1tt the only Tetsu remedy is trim_idle_apps, for tetsu_cannot_answer; model_unmanaged has none",
          _tt_paired == [("trim_idle_apps", "tetsu_cannot_answer")], _tt_paired)
    _tr = H.REMEDIES["trim_idle_apps"]
    _crossed = [w for w in H.NEVER_AUTOMATIC for t in _tr.get("touches", []) if w in t.lower()]
    check("H1tt the trim is AUTO_REVERSIBLE, stateless, at most once an hour, and touches no NEVER_AUTOMATIC subject",
          _tr["klass"] == H.AUTO_REVERSIBLE and _tr["kind"] == "stateless" and _tr.get("cooldown_s", 0) >= 3600 and not _crossed,
          (_tr, _crossed))
    _real_runner = H._trim_runner
    try:
        _ran = []
        H._trim_runner = lambda names, dry: (_ran.append((tuple(names), dry)), {"trimmed": 5, "foreground": "Code",
                                                                                "before_gb": 1.6, "after_gb": 3.3})[1]
        ok_nm, why_nm = H.remedy_trim_idle_apps({"verdict": "FAIL", "why": "no runtime"}, dry_run=False)
        ok_tr, why_tr = H.remedy_trim_idle_apps({"free_gb": 1.6, "needs_gb": 2.1}, dry_run=False)
    finally:
        H._trim_runner = _real_runner
    if os.name == "nt":
        check("H1tt the trim declines outside the memory case and, in it, trims and says what it freed and what it spared",
              ok_nm is False and not any(not d for _n, d in _ran[:0]) and ok_tr is True and "1.6 -> 3.3" in why_tr
              and "not Code" in why_tr and len(_ran) == 1, (why_nm, why_tr, _ran))
    check("H1tt the trim's list is background apps only -- never Python (the nodes, the watchdog) or the model server",
          not any(n.lower().startswith(("python", "llama", "pythonw")) for n in H.TRIM_APPS), H.TRIM_APPS)
    check("H1tt both are registered, so sense() runs them every pass",
          H.DETECTORS.get("tetsu_cannot_answer") is H.detect_tetsu_cannot_answer
          and H.DETECTORS.get("model_unmanaged") is H.detect_model_unmanaged)
    # A348g: a detector's own docstring and the registry must agree on whether it has a remedy. Two said it had
    # none while one was registered for it: tetsu_cannot_answer's after A287 paired the trim with it, and
    # defense_lapse's beside refresh_defender from the commit that wrote both (e2bb49b).
    # A sentence speaks for this detector unless it names another detect_* (source_drift's points at mesh_source_split's).
    _paired = {f for r in H.REMEDIES.values() for f in list(r.get("for") or []) + list(r.get("async_for") or [])}
    _says_none = sorted(k for k, fn in H.DETECTORS.items()
                        if any("no remedy" in s.lower() and not [d for d in re.findall(r"detect_\w+", s) if d != fn.__name__]
                               for s in re.split(r"(?<=[.!?])\s+", " ".join((fn.__doc__ or "").split()))))
    _contradicted = [k for k in _says_none if k in _paired]
    check("H1nr a detector whose docstring says it has no remedy has none registered (A348g)",
          _says_none and not _contradicted, (_contradicted, _says_none))

    # ---- H1sf: the sync-fabric registrations, driven HERE as well (A405, 2026-11-02) ----------
    #
    # unison_feed_stale / sync_task_not_firing / sync_task_missing / mirror_lag / github_push_lag, and the
    # remedies rerun_sync_task / trigger_mirror_sync / propose_unison_feed arrived 2026-11-02 and H1v caught them
    # with no coverage here, which is exactly what H1v is for. The full both-ways behavioural pinning is
    # test_sf1_sync_fabric.py (38 checks); these drive them here, for real, so the registry and this suite cannot
    # drift apart -- H1v satisfied by COVERAGE, not by the string appearing in a comment. Each is driven both ways
    # where that fits in one line: a healthy reading and the fault.
    _fresh = {"status": "ok", "interval_s": 900, "checked": time.strftime("%Y-%m-%dT%H:%M:%S"),
              "repos": {"r": {"target": "a" * 40, "heads": {"github": "a" * 40, "hf": "a" * 40, "website": "a" * 40}}}}
    _lag = {"status": "ok", "interval_s": 900, "checked": "2026-11-02T10:00:00",
            "repos": {"r": {"target": "a" * 40, "heads": {"github": "b" * 40, "hf": "b" * 40, "website": "a" * 40}}}}
    check("H1sf unison_feed_stale: a status!=ok feed is PRESENT, a fresh ok feed ABSENT",
          H.detect_unison_feed_stale(feed={"status": "starting", "checked": _fresh["checked"], "interval_s": 900})["state"] == H.PRESENT
          and H.detect_unison_feed_stale(feed=_fresh)["state"] == H.ABSENT)
    _t_ok = {"CovenantHFMirror": {"present": True, "state": "Ready", "result": 0, "interval_s": 7200, "last_run": time.time()},
             "CovenantSiteAutoDeploy": {"present": True, "state": "Ready", "result": 0, "interval_s": 900, "last_run": time.time()}}
    _t_bad = dict(_t_ok, CovenantHFMirror=dict(_t_ok["CovenantHFMirror"], result=1))
    check("H1sf sync_task_not_firing: a nonzero last result is PRESENT, all-green ABSENT",
          H.detect_sync_task_not_firing(tasks=_t_bad)["state"] == H.PRESENT
          and H.detect_sync_task_not_firing(tasks=_t_ok)["state"] == H.ABSENT)
    check("H1sf sync_task_missing: an absent expected task is PRESENT, both present ABSENT",
          H.detect_sync_task_missing(tasks={"CovenantHFMirror": {"present": False}, "CovenantSiteAutoDeploy": {"present": True}})["state"] == H.PRESENT
          and H.detect_sync_task_missing(tasks={"CovenantHFMirror": {"present": True}, "CovenantSiteAutoDeploy": {"present": True}})["state"] == H.ABSENT)
    _cp = tmp_ledger()
    check("H1sf mirror_lag / github_push_lag: a not-ready feed is UNKNOWN (never OK)",
          H.detect_mirror_lag(feed={"status": "starting"}, cache_path=_cp)["state"] == H.UNKNOWN
          and H.detect_github_push_lag(feed={"status": "starting"}, cache_path=_cp)["state"] == H.UNKNOWN)
    # a first reading of a real lag is cycle 1 -> below threshold -> ABSENT (persistence, not a blip), and the
    # github copy is never mirror_lag's to re-run
    _ml = H.detect_mirror_lag(feed=_lag, cache_path=_cp)
    check("H1sf mirror_lag at one reading is ABSENT and never claims a github copy",
          _ml["state"] == H.ABSENT and not _ml["measured"]["rerun_tasks"], _ml["measured"])
    check("H1sf rerun_sync_task / trigger_mirror_sync run when named, decline when not (held, not a failure)",
          H.remedy_rerun_sync_task({"not_firing": ["CovenantHFMirror"]}, dry_run=True)[0] is True
          and H.remedy_rerun_sync_task({"not_firing": []}, dry_run=True)[0] is False
          and H.remedy_trigger_mirror_sync({"rerun_tasks": ["CovenantSiteAutoDeploy"]}, dry_run=True)[0] is True
          and H.remedy_trigger_mirror_sync({"rerun_tasks": []}, dry_run=True)[0] is False)
    _led_sf = tmp_ledger()
    _row_pf = H.apply_remedy("propose_unison_feed", present({"reachable": False}), "unison_feed_stale",
                             dry_run=False, ledger=_led_sf, choices={}, cooldown_s=0)
    check("H1sf propose_unison_feed is PROPOSE_ONLY: the engine refuses it as a proposal",
          _row_pf["outcome"] == "proposed" and bool(_row_pf.get("mutual_benefit", {}).get("cost")), _row_pf.get("outcome"))

    # ---- A407: the parallel-OS redundancy senses/repairs, driven both ways -----
    # redundancy_degraded, environment_down and spof_unremediated come from
    # covenant_failover (registered into H.DETECTORS by covenant_highway's one hook),
    # with start_redundant_instance (AUTO_REVERSIBLE) and propose_provision_redundancy
    # (PROPOSE_ONLY). They are driven here with injected services/probes so every state
    # is observed -- a registered sense nobody drives is the gap H1v exists to catch.
    import covenant_failover as _F
    _pair = {"b": {"require_redundant": True, "min_environments": 2, "arm_gated": False,
                   "failover_class": H.AUTO_REVERSIBLE,
                   "instances": [
                       {"name": "w", "env": "windows", "host": "h", "provisioned": True,
                        "launch": "windows", "port": 1, "probe": {"type": "http", "url": "x"}},
                       {"name": "l", "env": "wsl-ubuntu", "host": "h", "provisioned": True,
                        "launch": "wsl-ubuntu", "port": 2, "probe": {"type": "http", "url": "y"}}]}}
    _up = _F.detect_redundancy_degraded(services=_pair, probe=lambda i: True)
    _one = _F.detect_redundancy_degraded(services=_pair, probe=lambda i: i["env"] != "windows")
    _dark = _F.detect_redundancy_degraded(services=_pair, probe=lambda i: None)
    check("H1-fo redundancy_degraded: ABSENT paired, PRESENT one env down, UNKNOWN when unreadable",
          _up["state"] == H.ABSENT and _one["state"] == H.PRESENT and _dark["state"] == H.UNKNOWN,
          (_up["state"], _one["state"], _dark["state"]))

    _ed_down = _F.detect_environment_down(environments=[{"name": "wsl-ubuntu", "up": False}])
    _ed_up = _F.detect_environment_down(environments=[{"name": "wsl-ubuntu", "up": True}])
    _ed_unk = _F.detect_environment_down(marker="/no/such/marker")
    check("H1-fo environment_down: PRESENT when an expected env is down, ABSENT up, UNKNOWN off-host",
          _ed_down["state"] == H.PRESENT and _ed_up["state"] == H.ABSENT and _ed_unk["state"] == H.UNKNOWN,
          (_ed_down["state"], _ed_up["state"], _ed_unk["state"]))

    _sp_on = _F.detect_spof_unremediated(services=_pair, remind=True)   # _pair is configured -> no spof
    _spoofed = {"h": {"require_redundant": True, "instances": [{"name": "x", "env": "wsl-ubuntu",
                                                                "provisioned": True}]}}
    _sp_hit = _F.detect_spof_unremediated(services=_spoofed, remind=True)
    _sp_off = _F.detect_spof_unremediated(services=_spoofed, remind=False)
    check("H1-fo spof_unremediated: PRESENT only with a real SPOF and the reminder armed; else ABSENT",
          _sp_on["state"] == H.ABSENT and _sp_hit["state"] == H.PRESENT and _sp_off["state"] == H.ABSENT,
          (_sp_on["state"], _sp_hit["state"], _sp_off["state"]))

    # start_redundant_instance: AUTO_REVERSIBLE, dry only here (never launches a real process).
    # It acts for an AUTO_REVERSIBLE service (the beacon) and DECLINES a PROPOSE-only one.
    _rsi = H.REMEDIES["start_redundant_instance"]
    _dry_beacon = _rsi["fn"]({"degraded": [{"service": "beacon",
                              "down": [{"name": "beacon-win", "env": "windows"}]}]}, dry_run=True)
    _dry_hs = _rsi["fn"]({"degraded": [{"service": "headscale",
                          "down": [{"name": "headscale", "env": "wsl-ubuntu"}]}]}, dry_run=True)
    check("H1-fo start_redundant_instance: AUTO_REVERSIBLE/stateless; dry would start the beacon; "
          "declines a PROPOSE-only service",
          _rsi["klass"] == H.AUTO_REVERSIBLE and _rsi["kind"] == "stateless"
          and _dry_beacon[0] is True and "would start" in _dry_beacon[1]
          and _dry_hs[0] is False and "PROPOSE" in _dry_hs[1], (_dry_beacon, _dry_hs))

    # propose_provision_redundancy: PROPOSE_ONLY -- the ENGINE refuses it before the body runs.
    import tempfile as _tf
    _tl = os.path.join(_tf.gettempdir(), "h1_fo_ledger.jsonl")
    _ppr = H.apply_remedy("propose_provision_redundancy",
                          {"state": H.PRESENT, "measured": {"spof": [{"service": "headscale"}]}},
                          "spof_unremediated", dry_run=False, ledger=_tl)
    check("H1-fo propose_provision_redundancy is PROPOSE_ONLY and the engine proposes, never runs it",
          H.REMEDIES["propose_provision_redundancy"]["klass"] == H.PROPOSE_ONLY
          and _ppr.get("outcome") == "proposed", _ppr.get("outcome"))

    # start_githost_standby: AUTO_REVERSIBLE cold cross-OS read fallback for git_host_down. It
    # DECLINES while WSL is up (that is restart_git_host's job) and would start the Windows read
    # standby only when WSL is unreachable. Driven both ways with the WSL/serving probes stubbed.
    _gs = H.REMEDIES["start_githost_standby"]
    _w, _s = _F._wsl_alive, _F._githost_standby_serving
    try:
        _F._githost_standby_serving = lambda *a, **k: False
        _F._wsl_alive = lambda *a, **k: True
        _gs_decline = _gs["fn"]({}, dry_run=True)                 # WSL up -> declines
        _F._wsl_alive = lambda *a, **k: False
        _gs_would = _gs["fn"]({}, dry_run=True)                   # WSL unreachable -> would start
        _F._githost_standby_serving = lambda *a, **k: True
        _gs_already = _gs["fn"]({}, dry_run=True)                 # already serving -> declines
    finally:
        _F._wsl_alive, _F._githost_standby_serving = _w, _s
    check("H1-fo start_githost_standby: AUTO_REVERSIBLE/stateless; declines while WSL up or already "
          "serving; would start the read-only standby when WSL is unreachable",
          _gs["klass"] == H.AUTO_REVERSIBLE and _gs["kind"] == "stateless" and "git_host_down" in _gs["for"]
          and _gs_decline[0] is False and _gs_already[0] is False
          and _gs_would[0] is True and "would start" in _gs_would[1],
          (_gs_decline, _gs_would, _gs_already))

    undriven_d = [k for k in H.DETECTORS if k not in src]
    undriven_r = [k for k in H.REMEDIES if k not in src]
    check("H1v every registered detector is named somewhere in this suite",
          not undriven_d, str(undriven_d))
    check("H1v every registered remedy is named somewhere in this suite",
          not undriven_r, str(undriven_r))

    # Each detector, driven for real, must return one of the three states and
    # must not raise. UNKNOWN is the answer that matters: a detector that
    # cannot measure has to say so rather than report ABSENT, which is how a
    # broken instrument reads as good news (P20).
    bad = []
    for name, fn in sorted(H.DETECTORS.items()):
        try:
            got = fn()
            if got.get("state") not in (H.PRESENT, H.ABSENT, H.UNKNOWN) or "measured" not in got:
                bad.append("%s -> %s" % (name, str(got)[:60]))
        except Exception as e:                                   # noqa: BLE001
            bad.append("%s raised %s" % (name, type(e).__name__))
    check("H1v every detector runs and returns a state with its measurement",
          not bad, str(bad))

    # A407: read the detector's OWN source, wherever it is defined -- some detectors now
    # come from covenant_failover (the parallel-OS redundancy layer), and reading only
    # covenant_highway.py would check the wrong file and pass them by accident (UNKNOWN
    # happens to sit in that file's header). inspect.getsource(fn) is the function's real
    # body, in whatever module registered it, so the invariant is earned, not lucky.
    unknown_capable = []
    for name, fn in sorted(H.DETECTORS.items()):
        try:
            body = inspect.getsource(fn)
        except (OSError, TypeError):
            body = ""
        if "UNKNOWN" not in body:
            unknown_capable.append(name)
    check("H1v every detector has a path that says UNKNOWN rather than ABSENT",
          not unknown_capable, str(unknown_capable))

    # ---- H1o2: what was STARTED is judged, and only when it can be -----------
    # 2026-09-27, his instruction "get ... self healing right". apply_remedy's
    # async branch wrote outcome="started" with the note "the condition is
    # re-measured next pass" and nothing implemented the next pass: measured from
    # the live ledger that morning, 252 starts with 0 outcomes, while --standing
    # printed UNPROVEN and explained that nothing checks what they started. Each
    # promise grade_started() now makes is driven BOTH ways below.
    print("\nH1o2 -- an asynchronous start is graded, late, and only when it can be")
    ASYNC = "dispatch_phone_build"          # async: True in the real table
    WINDOW = float((H.REMEDIES[ASYNC].get("grade_after_s") or H.GRADE_AFTER_S))

    def started_row(led, at, before=H.PRESENT, detector="phone_build_behind_core",
                    remedy=ASYNC):
        return H.write_ledger({"t": "fixture", "at": at, "remedy": remedy,
                               "detector": detector, "dry_run": False,
                               "before": before, "after": before,
                               "outcome": "started"}, led)

    NOW = 1_000_000.0
    ABSENT_NOW = {"phone_build_behind_core": {"state": H.ABSENT, "measured": {}}}
    PRESENT_NOW = {"phone_build_behind_core": present()}
    UNKNOWN_NOW = {"phone_build_behind_core": {"state": H.UNKNOWN, "measured": {}}}

    led = tmp_ledger()
    started_row(led, NOW - WINDOW - 60)
    got = H.grade_started(ABSENT_NOW, ledger=led, now=NOW, dry_run=True)
    check("H1o2 a start past its window, condition now ABSENT -> fixed",
          len(got) == 1 and got[0]["outcome"] == "fixed" and got[0]["graded_late"],
          str([(g["outcome"], g.get("graded_late")) for g in got]))

    led = tmp_ledger()
    started_row(led, NOW - WINDOW - 60)
    got = H.grade_started(PRESENT_NOW, ledger=led, now=NOW, dry_run=True)
    check("H1o2 ...still PRESENT -> did not fix", len(got) == 1
          and got[0]["outcome"] == "did not fix", str([g["outcome"] for g in got]))

    # THE ORIGINAL CAUTION, KEPT. Grading a ten-minute build one second after the
    # dispatch is what quarantined fetch_build in this file's first live hour.
    led = tmp_ledger()
    started_row(led, NOW - 5)
    got = H.grade_started(PRESENT_NOW, ledger=led, now=NOW, dry_run=True)
    check("H1o2 a start INSIDE its window is not graded at all", got == [], str(got))

    # mutation: shrink the window and the same row must now be graded, which
    # proves the check above is the window and not an accident of the fixture.
    _keep = H.REMEDIES[ASYNC].get("grade_after_s")
    try:
        H.REMEDIES[ASYNC]["grade_after_s"] = 1.0
        got = H.grade_started(PRESENT_NOW, ledger=led, now=NOW, dry_run=True)
        check("H1o2 mutation: window shrunk -> that same row IS graded",
              len(got) == 1 and got[0]["outcome"] == "did not fix", str(got))
    finally:
        H.REMEDIES[ASYNC]["grade_after_s"] = _keep

    # A READ THAT FAILED IS NOT A VERDICT. Calling UNKNOWN "did not fix" would
    # quarantine a remedy for the reader's blindness -- rule 9 in one branch.
    led = tmp_ledger()
    started_row(led, NOW - WINDOW - 60)
    got = H.grade_started(UNKNOWN_NOW, ledger=led, now=NOW, dry_run=True)
    check("H1o2 the condition UNKNOWN now -> left ungraded, never a failure",
          got == [], str(got))

    # 2026-10-19 ATTRIBUTION FIX (external review, DeepSeek + Gemini). rerun_unclean re-runs ONLY named suites, so
    # it must be graded on whether THOSE cleared -- not on the whole sweep. A290 graded it on sweep_red 1.5h later,
    # so when the sweep stayed red on OTHER suites (ci1/li1 came clean on its own re-run) it read "did not fix" and
    # was quarantined for a red it never owned. Driven BOTH ways here; the subset credit is earned, not assumed.
    RU = "rerun_unclean"
    RUWIN = float(H.REMEDIES[RU].get("grade_after_s") or H.GRADE_AFTER_S)

    def ru_started(led_, at, targeted):
        return H.write_ledger({"t": "fixture", "at": at, "remedy": RU, "detector": "sweep_red",
                               "dry_run": False, "before": H.PRESENT, "after": H.PRESENT,
                               "outcome": "started", "before_unclean": list(targeted)}, led_)

    def sweep_now(unclean):
        """The sweep as it stands. A667 reads a standing alarm again before "did not fix" and asks whether a run is going:
        both answers are this fixture's, never the machine's (inside a full run one IS going)."""
        reading = {"state": (H.ABSENT if not unclean else H.PRESENT),
                   "measured": {"verdict": ("PASS" if not unclean else "FAIL"), "unclean": list(unclean)}}
        H.DETECTORS["sweep_red"] = lambda **k: reading
        return {"sweep_red": reading}

    _ru_real = (H.DETECTORS["sweep_red"], H._sweep_going)
    H._sweep_going = lambda: False
    led = tmp_ledger()
    ru_started(led, NOW - RUWIN - 60, ["test_ci1.py", "test_li1.py"])
    got = H.grade_started(sweep_now(["test_other.py"]), ledger=led, now=NOW, dry_run=True)
    check("H1ru rerun_unclean: its targeted suites cleared, sweep still red on OTHERS -> FIXED, graded on what it owned",
          len(got) == 1 and got[0]["outcome"] == "fixed" and got[0].get("targeted_cleared") is True,
          str([(g["outcome"], g.get("targeted_cleared")) for g in got]))

    led = tmp_ledger()
    ru_started(led, NOW - RUWIN - 60, ["test_ci1.py", "test_li1.py"])
    got = H.grade_started(sweep_now(["test_ci1.py"]), ledger=led, now=NOW, dry_run=True)
    check("H1ru ...but a targeted suite STILL unclean -> did not fix (subset credit is earned, not assumed)",
          len(got) == 1 and got[0]["outcome"] == "did not fix", str(got))

    led = tmp_ledger()
    ru_started(led, NOW - RUWIN - 60, ["test_ci1.py"])
    got = H.grade_started(sweep_now([]), ledger=led, now=NOW, dry_run=True)
    check("H1ru ...and the whole sweep green -> fixed by the ordinary ABSENT rule too (regression guard)",
          len(got) == 1 and got[0]["outcome"] == "fixed", str(got))

    led = tmp_ledger()
    H.write_ledger({"t": "fixture", "at": NOW - RUWIN - 60, "remedy": RU, "detector": "sweep_red",
                    "dry_run": False, "before": H.PRESENT, "after": H.PRESENT, "outcome": "started"}, led)
    got = H.grade_started(sweep_now(["test_x.py"]), ledger=led, now=NOW, dry_run=True)
    check("H1ru with NO targeted set recorded the old whole-condition rule stands -> did not fix",
          len(got) == 1 and got[0]["outcome"] == "did not fix", str(got))
    H._sweep_going = lambda: True
    got = H.grade_started(sweep_now(["test_x.py"]), ledger=led, now=NOW, dry_run=True)
    check("H1ru while a run is still going the same start is not judged (A667)", got == [], str(got))
    H.DETECTORS["sweep_red"], H._sweep_going = _ru_real

    # A259-GRADE (2026-10-05). schedule_watchdog_restart restarted the watchdog twice
    # that night, a watched file was written inside each grading window, the condition
    # was PRESENT again as a new instance, both were graded "did not fix", and two of
    # those quarantined a remedy that had worked. Driven both ways with the real table.
    WREM = "schedule_watchdog_restart"
    WWIN = float(H.REMEDIES[WREM].get("grade_after_s") or H.GRADE_AFTER_S)
    t0 = NOW - WWIN - 60

    def wd_now(process_started, written):
        return {"watchdog_stale": {"state": H.PRESENT, "measured": {
            "newest_file": "covenant_earn.py", "written": written,
            "process_started": process_started, "running": 2}}}

    led = tmp_ledger()
    started_row(led, t0, detector="watchdog_stale", remedy=WREM)
    got = H.grade_started(wd_now(t0 + 8, t0 + 200), ledger=led, now=NOW, dry_run=True)
    check("H1o3 PRESENT again but the watchdog restarted after the remedy started -> fixed, marked recurred",
          len(got) == 1 and got[0]["outcome"] == "fixed" and got[0].get("recurred") is True,
          str([(g["outcome"], g.get("recurred")) for g in got]))
    led = tmp_ledger()
    started_row(led, t0, detector="watchdog_stale", remedy=WREM)
    got = H.grade_started(wd_now(t0 - 500, t0 + 200), ledger=led, now=NOW, dry_run=True)
    check("H1o3 mutation: the old watchdog is still the oldest running -> did not fix (the remedy did not work)",
          len(got) == 1 and got[0]["outcome"] == "did not fix" and not got[0].get("recurred"),
          str([(g["outcome"], g.get("recurred")) for g in got]))
    # A295 (2026-10-07): the same for restart_nodes. At 06:58:37 the road restarted the nodes after a commit; they
    # started at 06:58:40; a second commit moved the imports mid-restart, and the restart was graded "did not fix".
    NREM = "restart_nodes"
    NWIN = float(H.REMEDIES[NREM].get("grade_after_s") or H.GRADE_AFTER_S)
    tn = NOW - NWIN - 60

    def nd_now(nodes_started):
        return {"source_drift": {"state": H.PRESENT, "measured": {
            "disk": "abc", "live": {"A": "abc"}, "drifted": ["A"], "imports_disk": "new", "imports_drifted": ["A"],
            "nodes_started": nodes_started}}}
    led = tmp_ledger()
    started_row(led, tn, detector="source_drift", remedy=NREM)
    got = H.grade_started(nd_now(tn + 3), ledger=led, now=NOW, dry_run=True)
    led2 = tmp_ledger()
    started_row(led2, tn, detector="source_drift", remedy=NREM)
    got2 = H.grade_started(nd_now(tn - 900), ledger=led2, now=NOW, dry_run=True)
    check("H1o3 source_drift: every node started after the restart began -> fixed, marked recurred; a node older than "
          "the restart -> did not fix (A295)",
          len(got) == 1 and got[0]["outcome"] == "fixed" and got[0].get("recurred") is True
          and len(got2) == 1 and got2[0]["outcome"] == "did not fix" and not got2[0].get("recurred"),
          (str([(g["outcome"], g.get("recurred")) for g in got]), str([(g["outcome"], g.get("recurred")) for g in got2])))
    led = tmp_ledger()
    for k in range(2):
        started_row(led, t0 - 7200 * (1 - k), detector="watchdog_stale", remedy=WREM)
        for g in H.grade_started(wd_now(t0 - 7200 * (1 - k) + 8, t0 + 200), ledger=led, now=NOW):
            pass
    check("H1o3 two recurrences in a row do not quarantine the remedy (two misgrades did, 2026-10-05)",
          not H.quarantined(WREM, led), [r.get("outcome") for r in H.read_ledger(led)])
    led = tmp_ledger()
    started_row(led, NOW - WINDOW - 60, detector="phone_build_behind_core", remedy=ASYNC)   # ITS window, not WWIN
    got = H.grade_started(PRESENT_NOW, ledger=led, now=NOW, dry_run=True)
    check("H1o3 a detector with no recurrence test keeps the old rule (still PRESENT -> did not fix)",
          len(got) == 1 and got[0]["outcome"] == "did not fix", str([g["outcome"] for g in got]))

    # A261 (2026-10-05): the build runner's day is spent by a dispatch that RAN, and its grading window
    # covers the fetch that clears the condition. Both misgrades and the refusal that held the day were
    # measured in the live ledger; each check below runs the real engine.
    DREM, DDET = "dispatch_phone_build", "phone_build_behind_core"

    def _drow(led, ago, outcome, ran=None):
        rw = {"t": "fixture", "at": time.time() - ago, "remedy": DREM, "detector": DDET,
              "dry_run": False, "outcome": outcome}
        if ran is not None:
            rw["ran"] = ran
        H.write_ledger(rw, led)
    led = tmp_ledger()
    _drow(led, 7200, "refused")
    got = H.apply_remedy(DREM, present(), DDET, dry_run=True, ledger=led)
    check("H1o4 a refusal two hours ago does not hold the build runner's day: nothing was spent",
          not got.get("repeat") and got.get("outcome") == "dry run", {k: got.get(k) for k in ("outcome", "repeat")})
    led = tmp_ledger()
    _drow(led, 7200, "started", ran=True)
    got = H.apply_remedy(DREM, present(), DDET, dry_run=True, ledger=led)
    check("H1o4 broken the other way: a dispatch that RAN two hours ago does hold it",
          got.get("repeat") is True, {k: got.get(k) for k in ("outcome", "repeat")})
    led = tmp_ledger()
    _drow(led, 600, "refused")
    got = H.apply_remedy(DREM, present(), DDET, dry_run=True, ledger=led)
    check("H1o4 a refusal ten minutes ago is still inside the hour's noise cooldown: the ledger stays quiet",
          got.get("repeat") is True, {k: got.get(k) for k in ("outcome", "repeat")})
    led = tmp_ledger()
    started_row(led, NOW - 40 * 60, detector=DDET, remedy=DREM)
    got = H.grade_started({DDET: present()}, ledger=led, now=NOW, dry_run=True)
    check("H1o4 A261-WINDOW: a dispatch 40 minutes old is not graded yet -- the fetch that clears the "
          "condition can be an hour away", got == [], str(got))
    _keep = H.REMEDIES[DREM]["grade_after_s"]
    try:
        H.REMEDIES[DREM]["grade_after_s"] = 1800.0
        got = H.grade_started({DDET: present()}, ledger=led, now=NOW, dry_run=True)
        check("H1o4 mutation: the old thirty-minute window grades that same dispatch 'did not fix' -- "
              "the misgrade of 09-28 and 10-03", len(got) == 1 and got[0]["outcome"] == "did not fix", str(got))
    finally:
        H.REMEDIES[DREM]["grade_after_s"] = _keep

    # A RECALIBRATION IS A BARRIER. Re-grading history across it would put back
    # the failures it was written to set aside, and invisibly.
    led = tmp_ledger()
    started_row(led, NOW - WINDOW - 600)
    H.recalibrate(ASYNC, "fixture: the count no longer applies", led)
    got = H.grade_started(PRESENT_NOW, ledger=led, now=NOW, dry_run=True)
    check("H1o2 a start BEFORE a recalibration is never graded", got == [], str(got))
    started_row(led, NOW - WINDOW - 60)
    got = H.grade_started(PRESENT_NOW, ledger=led, now=NOW, dry_run=True)
    check("H1o2 ...and a start AFTER it is", len(got) == 1, str(got))

    # dry_run writes nothing: the grader must be safe to print before it acts.
    led = tmp_ledger()
    started_row(led, NOW - WINDOW - 60)
    n_before = len(H.read_ledger(led))
    H.grade_started(PRESENT_NOW, ledger=led, now=NOW, dry_run=True)
    check("H1o2 dry_run grades on screen and writes no row",
          len(H.read_ledger(led)) == n_before, "%d rows" % len(H.read_ledger(led)))
    H.grade_started(PRESENT_NOW, ledger=led, now=NOW, dry_run=False)
    check("H1o2 ...and with dry_run=False it does write one",
          len(H.read_ledger(led)) == n_before + 1, "%d rows" % len(H.read_ledger(led)))

    # AND THE DECLINE PATH: an async remedy that returned ran=False started
    # nothing, so there is nothing to wait for. 16 fetch_build rows saying
    # "already have build 2ab1ba5" were filed "started" and then graded failures.
    led = tmp_ledger()
    calls = []
    H.REMEDIES["_spy_async"] = {"fn": spy_remedy(calls, ok=False), "klass": H.AUTO_REVERSIBLE,
                                "for": ["phone_build_behind_core"], "kind": "stateless",
                                "async": True, "benefit": {"gains": [], "cost": [], "irreversible": []}}
    try:
        row = H.apply_remedy("_spy_async", present(), "phone_build_behind_core",
                             dry_run=False, ledger=led, cooldown_s=0)
        check("H1o2 an async remedy that DECLINED is held, not 'started'",
              row["outcome"] == "held", row["outcome"])
        check("H1o2 ...so grade_started has nothing to judge for it",
              H.grade_started(PRESENT_NOW, ledger=led, now=NOW, dry_run=True) == [], "")
        H.REMEDIES["_spy_async"]["fn"] = spy_remedy(calls, ok=True)
        row = H.apply_remedy("_spy_async", present(), "phone_build_behind_core",
                             dry_run=False, ledger=led, cooldown_s=0)
        check("H1o2 mutation: the same remedy returning ok -> 'started'",
              row["outcome"] == "started", row["outcome"])
    finally:
        H.REMEDIES.pop("_spy_async", None)

    # ---- H1mp: the machine profile (2026-11-13). Remedies written for one PC must not run on another, and a
    # detector that does not describe this machine must say so instead of reporting it broken. Both ways.
    import covenant_heal as _heal_mod
    _mp_dir = tempfile.mkdtemp(prefix="h1mp_")

    def _profile(text, name="machine.json"):
        p = os.path.join(_mp_dir, name)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text if isinstance(text, str) else json.dumps(text))
        return H.machine_profile(path=p)

    home = H.machine_profile(path=os.path.join(_mp_dir, "no-such-file.json"))
    check("H1mp no profile file is the machine this was written for: everything applies, the highway repairs",
          home == {"acts_here": True, "not_applicable": {}, "why": "", "source": "none", "refused": [], "sha": ""},
          str(home))
    check("H1mp a profile carries the hash of its file, and a changed file a changed hash",
          len(_profile({"acts_here": False})["sha"]) == 12
          and _profile({"acts_here": False})["sha"] != _profile({"acts_here": False, "why": "x"})["sha"])
    _asked = []
    _real_health = H._health
    try:
        H._health = lambda: _asked.append(1) or {}
        _saved_d, H.DETECTORS = H.DETECTORS, {"node_down": lambda health=None: {"state": H.ABSENT, "measured": {"health": health}}}
        try:
            H.sense(machine=_profile({"acts_here": False, "not_applicable": {"node_down": "elsewhere"}}))
            check("H1mp a machine that does not host the home nodes is not asked for their health", not _asked, str(_asked))
            H.sense(machine=_profile({"acts_here": False, "not_applicable": {"log_bloat": "elsewhere"}}))
            H.sense()
            check("H1mp mutation: a profile that does not name node_down, and no profile, both ask as before",
                  len(_asked) == 2, str(_asked))
        finally:
            H.DETECTORS = _saved_d
    finally:
        H._health = _real_health
    away = _profile({"acts_here": False, "why": "hosts node D only",
                     "not_applicable": {"fixture_elsewhere": "asks for A, B and C, which run elsewhere"}})
    check("H1mp a profile is read: does not repair here, and names what does not apply",
          away["acts_here"] is False and away["source"] == "file" and list(away["not_applicable"]) == ["fixture_elsewhere"]
          and away["why"] == "hosts node D only", str(away))
    check("H1mp a list of names is accepted as well as a mapping",
          sorted(_profile({"acts_here": False, "not_applicable": ["node_down", "log_bloat"]})["not_applicable"])
          == ["log_bloat", "node_down"])
    check("H1mp a readable profile that does not say acts_here: true does not repair",
          _profile({"why": "x"})["acts_here"] is False and _profile({"acts_here": "yes"})["acts_here"] is False
          and _profile({"acts_here": 1})["acts_here"] is False)
    check("H1mp mutation: the same profile saying acts_here: true repairs", _profile({"acts_here": True})["acts_here"] is True)
    _broken = [_profile(t) for t in ("{not json", "[1, 2]", '"text"', json.dumps({"acts_here": True, "not_applicable": 5}),
                                     json.dumps({"acts_here": True, "not_applicable": {"node_down": 5}}),
                                     json.dumps({"acts_here": True, "not_applicable": [1]}))]
    check("H1mp a profile that cannot be read, or is the wrong shape, never repairs -- even one that says acts_here: true",
          all(b["acts_here"] is False and b["source"] == "unreadable" and b["not_applicable"] == {} for b in _broken),
          str([(b["acts_here"], b["source"]) for b in _broken]))

    _entered = []
    _saved_dets = H.DETECTORS
    _real_rl = dict(H.REMEDIES["rotate_log"])
    _calls = []
    try:
        def _det(name, state):
            def fn(health=None):
                _entered.append(name)
                return {"state": state, "measured": {"fixture": name}}
            return fn
        # "fixture_elsewhere" is a name NO remedy answers, and every remedy that answers log_bloat is a spy: a pass
        # that really acts must never reach a real remedy (the first draft of this block used node_down, and its
        # "home profile" pass walked into the real restart_nodes).
        H.DETECTORS = {"fixture_elsewhere": _det("fixture_elsewhere", H.PRESENT), "log_bloat": _det("log_bloat", H.PRESENT)}
        H.REMEDIES["rotate_log"] = dict(_real_rl, fn=spy_remedy(_calls))
        _real_fns = [n for n, r in H.REMEDIES.items()
                     if ({"log_bloat", "fixture_elsewhere"} & set(r["for"])) and r["fn"].__name__ != "fn"]
        check("H1mp every remedy that answers this block's fixture detectors is a stub", not _real_fns, str(_real_fns))
        if _real_fns:
            raise RuntimeError("H1mp would run a real remedy: %s" % _real_fns)

        s_none = H.sense(health={})
        check("H1mp sense() without a profile enters every detector, as it always has",
              sorted(_entered) == ["fixture_elsewhere", "log_bloat"] and s_none["fixture_elsewhere"]["state"] == H.PRESENT, str(_entered))
        del _entered[:]
        s_away = H.sense(health={}, machine=away)
        check("H1mp a detector the profile names is reported ABSENT with the reason, and its function is not entered",
              _entered == ["log_bloat"] and s_away["fixture_elsewhere"] == {"state": H.ABSENT, "measured": {
                  "applies_here": False, "why": "asks for A, B and C, which run elsewhere"}}, str(s_away["fixture_elsewhere"]))
        check("H1mp ...and a detector it does not name is still measured", s_away["log_bloat"]["state"] == H.PRESENT)
        check("H1mp the home profile changes nothing in sense()", H.sense(health={}, machine=home) == s_none)

        # A profile cannot switch off a takeover guard, and a profile in force is said on every pass.
        sly = _profile({"acts_here": False, "why": "hosts node D only",
                        "not_applicable": {"consent_chain_broken": "not ours", "head_commitment_broken": "not ours",
                                           "fixture_elsewhere": "elsewhere"}})
        check("H1mp a profile that names the takeover guards has those names dropped and reported",
              sorted(sly["not_applicable"]) == ["fixture_elsewhere"]
              and sly["refused"] == ["consent_chain_broken", "head_commitment_broken"], str(sly))
        check("H1mp ...in the list form too",
              _profile({"not_applicable": ["consent_chain_broken", "log_bloat"]})["refused"] == ["consent_chain_broken"])
        _guard_dets = dict(H.DETECTORS, consent_chain_broken=_det("consent_chain_broken", H.ABSENT),
                           head_commitment_broken=_det("head_commitment_broken", H.ABSENT))
        _fixture_dets, H.DETECTORS = H.DETECTORS, _guard_dets
        try:
            del _entered[:]
            s_sly = H.sense(health={}, machine=sly)
            check("H1mp ...and both guards are measured anyway: their functions are entered",
                  {"consent_chain_broken", "head_commitment_broken"} <= set(_entered)
                  and "applies_here" not in s_sly["consent_chain_broken"]["measured"], str(_entered))
            a_sly, i_sly = H.run_once(dry_run=False, ledger=tmp_ledger(), cooldown_s=0, health={}, machine=sly)
            check("H1mp ...and the pass raises it as an ALERT naming both, and says which detectors the profile switched off",
                  any("takeover guard" in x and "consent_chain_broken" in x and "head_commitment_broken" in x for x in a_sly)
                  and any("marks 1 detector(s) as not applying here: fixture_elsewhere" in x for x in i_sly),
                  str((a_sly, i_sly)))
        finally:
            H.DETECTORS = _fixture_dets
        del _entered[:]
        a_home, i_home = H.run_once(dry_run=True, ledger=tmp_ledger(), cooldown_s=0, health={}, machine=home)
        check("H1mp the home profile says nothing about a profile, and raises no alert about one",
              not any("profile" in x or "machine.json" in x for x in a_home + i_home), str((a_home, i_home)))
        del _entered[:]
        del _calls[:]                                   # the spy records a dry run too

        led = tmp_ledger()
        a_away, i_away = H.run_once(dry_run=False, ledger=led, cooldown_s=0, health={}, machine=away)
        check("H1mp where the highway does not repair, a real pass enters no remedy", not _calls, "calls=%d" % len(_calls))
        check("H1mp ...and says so, with the reason, and still reports what it sees",
              any("NOT REPAIRING ON THIS MACHINE (hosts node D only)" in x and "log_bloat" in x and "fixture_elsewhere" not in x
                  for x in i_away), str(i_away))
        check("H1mp ...and writes nothing to the ledger", not H.read_ledger(led), str(H.read_ledger(led)))
        H.run_once(dry_run=False, ledger=led, cooldown_s=0, health={}, machine=_broken[0])
        check("H1mp a profile that could not be read repairs nothing either", not _calls, "calls=%d" % len(_calls))
        H.run_once(dry_run=False, ledger=led, cooldown_s=0, health={}, machine=home)
        check("H1mp mutation: the home profile, same pass -> the remedy runs", len(_calls) == 1, "calls=%d" % len(_calls))
        del _calls[:]
        H.run_once(dry_run=False, ledger=tmp_ledger(), cooldown_s=0, health={})
        check("H1mp mutation: no profile passed at all -> the remedy runs, as it always has", len(_calls) == 1,
              "calls=%d" % len(_calls))

        # The heal button reads the machine's own profile. Pointed at a file through the environment, never the tree's.
        # heal() hands run_once no ledger, so the pass it starts would write to THIS TREE'S ops/highway.jsonl. The
        # first version of this block did exactly that: on a second run the spy had two "did not fix" rows against
        # it there, was quarantined, and the check below went red. The ledger is pointed at a temp file for the
        # block, and the block checks that the tree's own ledger was not touched.
        del _calls[:]
        _old_env = os.environ.get("COVENANT_MACHINE_PROFILE")
        _real_ledger = H.LEDGER
        _ledger_before = os.path.getsize(_real_ledger) if os.path.exists(_real_ledger) else None
        try:
            H.LEDGER = tmp_ledger()
            os.environ["COVENANT_MACHINE_PROFILE"] = os.path.join(_mp_dir, "machine.json")
            _profile({"acts_here": False, "why": "hosts node D only", "not_applicable": {"fixture_elsewhere": "elsewhere"}})
            out = _heal_mod.heal(dry_run=False, who="h1mp", ledger_path=tmp_ledger())
            left = [x["condition"] for x in out["still_needs_a_person"]]
            check("H1mp a press where the highway does not repair runs no remedy and says acts_here: False",
                  out["ok"] and out["acts_here"] is False and not _calls, "%s calls=%d" % (out.get("acts_here"), len(_calls)))
            check("H1mp ...and a condition that does not apply here is not handed to a person",
                  "fixture_elsewhere" not in left and "log_bloat" in left, str(left))
            os.environ["COVENANT_MACHINE_PROFILE"] = os.path.join(_mp_dir, "no-such-file.json")
            out = _heal_mod.heal(dry_run=False, who="h1mp", ledger_path=tmp_ledger())
            check("H1mp mutation: the same press with no profile repairs, and says acts_here: True",
                  out["ok"] and out["acts_here"] is True and len(_calls) == 1
                  and "fixture_elsewhere" in [x["condition"] for x in out["still_needs_a_person"]],
                  "%s calls=%d" % (out.get("acts_here"), len(_calls)))
        finally:
            H.LEDGER = _real_ledger
            if _old_env is None:
                os.environ.pop("COVENANT_MACHINE_PROFILE", None)
            else:
                os.environ["COVENANT_MACHINE_PROFILE"] = _old_env
        check("H1mp the presses above wrote nothing to this tree's own highway ledger",
              (os.path.getsize(_real_ledger) if os.path.exists(_real_ledger) else None) == _ledger_before)
    finally:
        H.DETECTORS = _saved_dets
        H.REMEDIES["rotate_log"] = _real_rl

    with open(os.path.join(HERE, "ops", "machine.example.json"), encoding="utf-8") as _fh:
        _example = json.load(_fh)
    _unknown = sorted(set(_example["not_applicable"]) - set(H.DETECTORS))
    check("H1mp every detector the example profile names exists", not _unknown, str(_unknown))
    check("H1mp the example profile is a valid one that does not repair",
          H.machine_profile(path=os.path.join(HERE, "ops", "machine.example.json"))["source"] == "file"
          and _example["acts_here"] is False)
    _tracked = os.path.exists(os.path.join(HERE, ".git")) and __import__("subprocess").run(
        ["git", "ls-files", "--error-unmatch", "ops/machine.json"], cwd=HERE, capture_output=True).returncode == 0
    check("H1mp ops/machine.json itself is not tracked: it is a fact about one machine", not _tracked)

    # Route census fixtures never contact the network or contain real endpoints.
    from tools import route_census as RC
    _map = {"self": "T", "targets": {"A": {"current_road": "old", "roads": {"old": {}, "new": {}}},
                                      "phone": {"current_road": "old", "roads": {"old": {}, "new": {}}}}}
    _rows = [{"to": n, "road": road, "result": result} for n in ("A", "phone")
             for road, result in (("old", "SILENT"), ("new", "REPLY"))]
    _load = RC.load_map
    RC.load_map = lambda path: _map
    try:
        def _census(m):
            return {"kind": "route_census_v1", "rows": _rows}
        _route = H.detect_route_redundancy(census_fn=_census)
        check("H1route counts replying roads and proposes for every target", _route["state"] == H.PRESENT
              and _route["measured"]["roads_replying"] == {"A": 1, "phone": 1}
              and len(_route["measured"]["proposed_switches"]) == 2
              and all(x["reason"] == "road not yet bound to the node's verified identity" for x in _route["measured"]["proposed_switches"]))
        check("H1route incomplete census is UNKNOWN", H.detect_route_redundancy(census_fn=lambda m: {"kind": "route_census_v1", "rows": _rows[:-1]})["state"] == H.UNKNOWN)
        _untried = [dict(r, result="UNTRIED") if r["road"] == "old" else r for r in _rows]
        check("H1route an untried road is UNKNOWN", H.detect_route_redundancy(census_fn=lambda m: {"kind": "route_census_v1", "rows": _untried})["state"] == H.UNKNOWN)
        _both = _rows + [{"to": n, "road": "old", "result": "REPLY"} for n in ("A", "phone")]
        check("H1route multiple probes count one road and both live roads are ABSENT",
              H.detect_route_redundancy(census_fn=lambda m: {"kind": "route_census_v1", "rows": _both})["state"] == H.ABSENT)
        _remedy = H.REMEDIES["prefer_live_road"]
        _fn, _class = _remedy["fn"], _remedy["klass"]
        _entered = []
        _remedy["fn"] = lambda *a, **k: (_entered.append(True), "entered")
        try:
            for _klass in (H.PROPOSE_ONLY, H.AUTO_REVERSIBLE):
                _remedy["klass"] = _klass
                _out = H.apply_remedy("prefer_live_road", _route, "route_redundancy", dry_run=False, ledger=tmp_ledger(), cooldown_s=0)
                check("H1route engine refuses execution under " + _klass, _out["outcome"] == "proposed" and not _entered)
        finally:
            _remedy["fn"], _remedy["klass"] = _fn, _class
        # This executable specification stays skipped until the identity-binding API exists.
        import unittest
        class IdentityBindingSpec(unittest.TestCase):
            @unittest.skip("road not yet bound to the node's verified identity")
            def test_verified_road_is_bound_to_target(self):
                self.assertTrue(H.verified_road_identity("A", "new"))
                self.assertFalse(H.verified_road_identity("A", "impostor"))
        _binding = unittest.TestResult()
        IdentityBindingSpec("test_verified_road_is_bound_to_target").run(_binding)
        check("H1route identity binding specification is explicitly skipped", len(_binding.skipped) == 1)
        print("  SKIP H1route identity binding: road not yet bound to the node's verified identity")
    finally:
        RC.load_map = _load
    check("H1route no map is UNKNOWN", H.detect_route_redundancy(map_path=os.path.join(tempfile.gettempdir(), "h1-no-route-map.json"))["state"] == H.UNKNOWN)

    # ---- H1net (A501): the suite reached nothing outside itself, and the counter can see it if it did ----
    _out_during_suite = list(_FENCE["real_out"])
    _refused_during_suite = len(_FENCE["refused"])
    _changed = [os.path.relpath(p, HERE) for p in _LIVE_OPS_FILES if _f_stat(p) != _LIVE_OPS_BEFORE[p]]
    check("H1net the live gateway holds file and the threefold cache are as the suite found them "
          "(a test run no longer silences the gateway check for 15 minutes)", not _changed, str(_changed))
    check("H1net every connect the suite made went to a socket this process bound; nothing reached the machine "
          "or the internet", not _out_during_suite and _FENCE["on"],
          "refused by the fence: %d; reached out: %r" % (_refused_during_suite, _out_during_suite))
    _probe = _fsock.socket()
    _probe.bind(("127.0.0.1", 0))
    _free = _probe.getsockname()[1]
    _probe.close()
    _FENCE["own"].discard(_free)                     # a port nobody in this process is serving
    _t0 = time.time()
    _c = _fsock.socket()
    try:
        _c.settimeout(5)
        _c.connect(("127.0.0.1", _free))
        _refused = False
    except ConnectionRefusedError:
        _refused = True
    finally:
        _c.close()
    check("H1net the fence refuses a connect outside the suite at once, and counts it",
          _refused and time.time() - _t0 < 0.5 and _FENCE["refused"][-1] == ("127.0.0.1", _free),
          "%.3fs" % (time.time() - _t0))
    _FENCE["on"] = False                             # mutation: the fence off
    _c = _fsock.socket()
    try:
        _c.settimeout(2)
        _c.connect_ex(("127.0.0.1", _free))
    finally:
        _c.close()
        _FENCE["on"] = True
    check("H1net mutation: with the fence off, the same connect is SEEN going out (the guard can go red)",
          _FENCE["real_out"] == [("127.0.0.1", _free)], str(_FENCE["real_out"]))
    _FENCE["real_out"].clear()

    failed = [n for n, ok in results if not ok]
    print(f"\nH1: {len(results) - len(failed)}/{len(results)} passed")
    if failed:
        print("FAILED: " + "; ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
