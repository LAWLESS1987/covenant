#!/usr/bin/env python3
"""
covenant_watchdog.py -- keep two Covenant nodes up, and notice the failure
that nothing else notices.

WHAT THIS IS FOR
  Two console windows started by hand is a demo. Production means: it comes
  back after a crash, it comes back after a reboot, it writes to a log
  somebody can read tomorrow, and it tells you when it is wrong.

THE CHECK THAT MATTERS
  Every other health signal on this node compares TIP HASHES.
  SANDBOX_VERIFICATION section 3 demonstrated two nodes reporting
  `converged on one tip: True` while disagreeing 0 vs 1000 on a spendable
  balance. Tip equality is not state equality.

  So this watchdog reads the founder and node-B balances out of BOTH
  databases and compares them. If two nodes ever disagree about who owns
  what, that is a fork, and it is loud here even when /health is calm.
  That is the silent-failure class HANDOFF.md section 9.3 calls the worst
  one in this codebase.

THE WARNINGS IT IGNORES, AND WHY
  /health reports `degraded: true` permanently on a correct keyless setup,
  because one of the four inputs to `degraded` is a false positive:

    keyless      (line 6142) tests for ANTHROPIC/OPENAI/GOOGLE_API_KEY in the
                 environment. It never checks whether a judge is reachable or
                 working, so a functioning local judge always trips it.

  A monitor that pages on that would page forever and be muted within a day,
  taking `insecure` and `crisis_mode` -- the ones that are real -- with it. So
  it is recorded at INFO and never alerts. If you fix the health reporting
  upstream, delete FALSE_POSITIVE_WARNINGS below.

  own_genesis USED TO BE ON THAT LIST and no longer is (2026-09-14, A114). It
  tested WHO MINTED the genesis rather than whether this node's genesis is the
  canonical one, so the founder -- node A, whose key signed the genesis every
  other node adopted -- declared itself unable to converge, forever, while
  running a chain identical to its peers block for block. That is fixed
  upstream, so the mute is gone and this warning alerts again.

WHAT IT ALERTS ON
  node unreachable          restarts it after 3 consecutive failures
  judge_insecure true       the keyword mock is live; the gate is not judging
  crisis_mode true          the node says so itself
  height gap > 1            peers are not keeping up
  BALANCE DISAGREEMENT      fork; never auto-restarted, always alerted

RUN
  python covenant_watchdog.py                 (foreground, ctrl-C to stop)
  python covenant_watchdog.py --once          (single pass, exit code 0/1)
  python covenant_watchdog.py --interval 30

  Exit code 1 from --once means at least one ALERT. Wire that into whatever
  you already use.
"""
import argparse
import hashlib
import http.client            # HTTPException: not an OSError, not a URLError (A115b)
import ipaddress
import json
import os
import re
import shutil
import signal                  # A492: stopping a twin watchdog off Windows
import subprocess
import sys
import time
import urllib.error
import urllib.request
import covenant_quiet                                    # no console window on Windows
covenant_quiet.install()                                 # A204: and for every module this process imports
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
# A203 (2026-09-21, his words: 'We got multiple screens popping up interfering with my screen'):
# every PowerShell this file spawns from the hidden watchdog opened a console window; none may.
_NOWIN = 0x08000000 if os.name == "nt" else 0
LOGDIR = os.path.join(HERE, "logs")
LOGFILE = os.path.join(LOGDIR, "watchdog.log")
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_KEEP = 5
# A596: logs other programs append to and nothing rotated (measured 2026-12-24: sweep_remedy.log 37.8 MB). The guard
# rotates its own guard.log.
KEPT_LOGS = ("sweep_remedy.log",)
KEPT_LOG_MAX_BYTES = 5 * 1024 * 1024

# TOPOLOGY IS A LINE: A <-> B <-> C. C is deliberately NOT a peer of A.
# A22 compares each node's ACTUAL peers against the "peers" string below, so
# this is the expectation, not a comment -- an unexpected peer is an alert, and
# POST /peers is operator-authenticated, so one did not arrive by accident.
# THE PHONE IS PEERED TO NODE A OVER THE TAILNET (2026-09-14, the operator's
# "can't you use tailscale"). It heartbeats to node A's API and node A had
# already recorded it inbound as <tailnet-ip> with an UNKNOWN port, which is an
# address it could never dial -- so the acquaintance ran one way and the phone
# sat at chain height 12 through fourteen check-ins while these three went to
# 23. The tailnet address is the stable one (<device-name>); the phone's LAN
# address is not. Port 5001 is its P2P port (API 5000 + 1, the same convention
# as the loopback entries below), and it is the only one reachable: the phone
# binds its API to loopback, so 5000 refuses and 5001 accepts.
#
# CHECKED BEFORE ADDING IT, because the phone runs an OLDER core (27a9bf2b01ad,
# the build of 2026-09-13) than these three (2f5e4e914bb5):
#   * The phone is on the CANONICAL genesis 00009b31c6c6, not one of its own.
#   * The whole diff between those two cores is four HTTP routes, the signed
#     update manifest and the own_genesis health field. Nothing in it touches
#     block validation, proof-of-work, transaction verification, the P2P wire
#     protocol, the peer handshake or fork choice. The delta is inert with
#     respect to consensus.
#   * There is no chain-REPLACEMENT path in this codebase to abuse: the chain
#     only ever grows by append, and every append goes through
#     _accept_block_common. A peer at height 12 cannot roll these nodes back.
# What node A does with it is announce its tip at boot, which is what tells the
# phone it is behind so it can pull the gap itself.
# THE PHONE'S ADDRESS IS NOT IN THIS FILE (2026-09-26, his words: "protect operation
# security in all we do by default"). This repository is public. Node A's off-box peers
# live in the gitignored ops/local_peers.txt, one comma-separated line, and
# covenant_prod.bat reads the same file, so the two launchers cannot differ
# (test_3node_config.py N5). No file means no off-box peer, never a guessed one.
LOCAL_PEERS = os.path.join(HERE, "ops", "local_peers.txt")


def _local_peers(path=LOCAL_PEERS):
    try:
        with open(path, encoding="utf-8") as fh:
            s = fh.readline().strip().strip(",")
    except (OSError, ValueError):                                 # A603: bytes that are not text stopped the watchdog at its start
        return ""
    return "," + s if s and re.fullmatch(r"[\w.\-]+:\d+(,[\w.\-]+:\d+)*", s) else ""


# A503 (2026-11-29): what the private file held when this process started. A22 compares a node's live peers with
# expected_peers(), which re-reads the file each round: a tower added there (and its node restarted) is expected
# from that round on, instead of an UNEXPECTED PEER alert every round until the watchdog itself restarts -- which is
# what tower F drew on 2026-11-29, the night before more towers joined.
_LOCAL_AT_START = _local_peers()
LOCAL_PEER_NODES = ("A",)       # the NODES entries below that append _local_peers(); test_a503 pins the two agree

NODES = [
    {"id": "A", "port": 5000, "db": "nodeA_prod.db", "key": "nodeA_prod.db.key",
     "peers": "127.0.0.1:5021" + _local_peers()},
    {"id": "B", "port": 5020, "db": "nodeB_prod.db", "key": "nodeB_prod.db.key",
     "peers": "127.0.0.1:5001,127.0.0.1:5061"},
    {"id": "C", "port": 5060, "db": "nodeC_prod.db", "key": "nodeC_prod.db.key",
     "peers": "127.0.0.1:5021"},
]

# Documented false positives on a correct keyless single-founder setup.
# Recorded, never alerted. See the module docstring for the line numbers.
FALSE_POSITIVE_WARNINGS = (
    # Matched as a SUBSTRING, so keep these short and stable. The full text
    # used to be "ethics gate has no provider key and is failing CLOSED --
    # this node will reject every transaction"; on 2026-09-06 that sentence was
    # corrected (it was false under the deferring seat) to "no provider key:
    # the ethics seat is the deferring chain...". The longer pattern stopped
    # matching, and the watchdog began ALERTing on all three nodes every pass
    # -- a rewording turned a documented non-event into permanent noise, which
    # is how an operator learns to ignore alerts. Match the stable fragment.
    "provider key",
    # "node minted its OWN genesis" WAS HERE UNTIL 2026-09-14 (A114/A40).
    # The instruction above says to delete these once the health reporting is
    # fixed upstream, and it now is: own_genesis asks whether this node's
    # genesis is the canonical one rather than who signed it, so the founder
    # no longer trips it and every node that still does is genuinely on a
    # chain its peers cannot reach. Leaving the mute in place would have
    # turned a fixed false positive into a swallowed true one -- the same
    # trade the "provider key" comment above describes, run backwards.
    # A platform fact on Windows, not an incident: without a usable 'fork'
    # start method the sandbox cannot enforce its limits, so /propose_code
    # REFUSES every proposal rather than running one unbounded. It fails
    # closed, it cannot change, and it was alerting on every node every pass.
    "code sandbox unavailable",
)

FAIL_BEFORE_RESTART = 3
_fail_counts = {n["id"]: 0 for n in NODES}

# --------------------------------------------------------------------------
# P11 (2026-08-23). The check that closes the delivery loop.
#
# Until v8.31 nothing could answer "is the node running the file I shipped?"
# The source on disk was verifiable; the RUNNING PROCESS was not. That gap is
# how this machine ran a pre-v8.15 source for fourteen node versions while the
# log recorded every one of them as delivered (M25), and why "is v8.30 live?"
# had to be answered by forensics on 2026-08-23.
#
# A v8.31+ node reports the sha256 of the source it LOADED. Compared every
# minute against the sha256 of the source on DISK, the two differ in exactly
# one situation, and it is the one that has cost this project the most: the
# file was updated and the node was never restarted. That is now an ALERT
# carrying both hashes, instead of a silence discovered two days later.
#
# Kept as a pure function so it can be tested without standing up two nodes:
# it takes what /health said and what the disk says, and returns text.
# --------------------------------------------------------------------------
CORE_SRC = os.path.join(HERE, "covenant_unified_v8.py")

# --------------------------------------------------------------------------
# P12 (2026-08-23). TRANSMIT CHANGE, NOT STATE.
#
# Measured over twelve hours of this log: 3,808 lines carrying 16 distinct
# messages -- 99.6% redundancy. 269 identical "code sandbox unavailable" ALERTs,
# correct and permanent and understood on the first one. And FOUR lines, 0.1% of
# the file, reading "1 peer(s) unreachable -- heartbeats backed off": the
# 21:02-21:06 episode where node B could not boot because a leaked test node
# held its P2P port. The only thing in the file that HAPPENED, at 1/500th the
# volume of a thing that merely IS.
#
# A receptor that does not adapt transmits a constant stimulus at full amplitude
# for ever, and buries the transient that carries the information. The node
# implements the fix one layer down -- SpikingAnomalyMonitor holds a baseline
# and fires on deviation -- and the watchdog never applied it to itself.
#
# So: first occurrence in full, silence while unchanged, full amplitude again on
# any change, a periodic roll-up so a quiet log still proves the watchdog is
# alive, and an explicit CLEARED line when a condition stops. Nothing is
# suppressed that has not already been said verbatim.
# --------------------------------------------------------------------------
ROLL_UP_EVERY = 30          # rounds; at 60 s that is a heartbeat every 30 min


class Adaptation:
    """Renders a repeating observation only when it is news."""

    def __init__(self, roll_up_every=ROLL_UP_EVERY):
        self.roll_up_every = max(1, int(roll_up_every))
        self._state = {}                      # key -> {"text": str, "count": int}

    def observe(self, key, text):
        """Return the line to emit, or None to stay silent."""
        prev = self._state.get(key)
        if prev is None:
            self._state[key] = {"text": text, "count": 1}
            return text
        if prev["text"] != text:
            self._state[key] = {"text": text, "count": 1}
            return text
        prev["count"] += 1
        if prev["count"] % self.roll_up_every == 0:
            return f"{text}   [unchanged, {prev['count']} rounds]"
        return None

    def sweep(self, live_keys):
        """CLEARED lines for conditions that stopped being observed."""
        out = []
        for k in [k for k in self._state if k not in live_keys]:
            st = self._state.pop(k)
            out.append(f"CLEARED after {st['count']} round(s): {st['text']}")
        return out


_adapt_alert = Adaptation()
_adapt_info = Adaptation()

# --------------------------------------------------------------------------
# BROADCAST (2026-08-23). Push alerts off this machine -- but only the ones
# that survived adaptation, and that ordering is the whole point.
#
# The previous "Daily crypto trend alert -> phone" task was disabled on 08-22
# because it could not run unattended. This is a different thing and it is only
# reasonable BECAUSE adaptation came first: the real twelve-hour log replayed
# through Adaptation is 3,973 lines -> 178. Pushing the unadapted stream would
# send 269 identical copies of one permanent condition and train its reader to
# ignore the channel -- which is worse than no channel, because it looks like
# monitoring.
#
# Rules, all deliberate:
#   * OPT-IN. No URL in the environment -> disabled, said once, never retried.
#   * NO CREDENTIALS anywhere. The URL is read from the environment, never
#     written to the log, never echoed in an error. Section 0.
#   * NEVER BLOCKS a round: short timeout, failures are INFO, and a failing
#     push is never itself an alert (a channel that alerts about itself loops).
#   * RATE LIMITED, and it says so when it clips rather than going quiet.
# --------------------------------------------------------------------------
PUSH_URL = os.environ.get("COVENANT_ALERT_PUSH_URL", "").strip()
PUSH_TIMEOUT_S = float(os.environ.get("COVENANT_ALERT_PUSH_TIMEOUT", "4"))
PUSH_MAX_PER_HOUR = int(os.environ.get("COVENANT_ALERT_PUSH_MAX_PER_HOUR", "20"))
_push_times = []
_push_state = {"announced": False, "clipped": False}


def push_alert(text, now=None, url=None, opener=None):
    """(action, detail). Pure enough to test: clock and transport injectable.

    action is one of: disabled, sent, failed, rate-limited.
    """
    url = PUSH_URL if url is None else url
    if not url:
        return "disabled", "no COVENANT_ALERT_PUSH_URL set"
    now = time.time() if now is None else now
    cutoff = now - 3600
    while _push_times and _push_times[0] < cutoff:
        _push_times.pop(0)
    if len(_push_times) >= PUSH_MAX_PER_HOUR:
        return "rate-limited", f"{PUSH_MAX_PER_HOUR}/hour reached"
    _push_times.append(now)
    body = text.encode("utf-8")[:900]
    try:
        if opener is None:
            req = urllib.request.Request(url, data=body, method="POST")
            req.add_header("Title", "covenant")
            req.add_header("Content-Type", "text/plain; charset=utf-8")
            with urllib.request.urlopen(req, timeout=PUSH_TIMEOUT_S) as r:
                code = getattr(r, "status", 200)
        else:
            code = opener(url, body)
        return "sent", f"HTTP {code}"
    except Exception as e:
        # The URL is a shared secret. Report the failure TYPE, never the target.
        return "failed", type(e).__name__


# --------------------------------------------------------------------------
# A367 (2026-10-17), his words: "yes turn alert push on". Pushing every rendered
# ALERT line would send about 1,250 a day (the 09-30..10-17 logs replayed): a
# number ticking in the text is a new line, and every standing condition rolls
# up every 30 rounds. So what reaches his phone is a STATE CHANGE, not a line:
#   * one identity per condition: "highway: sweep_red" however its remedy note
#     reads; node lines by node and kind, with digits ignored;
#   * a hold-down: told it started only after HOLD consecutive rounds present,
#     told it cleared only after HOLD consecutive rounds absent, so a planned
#     rolling restart (about 3 minutes) never reaches him and a real outage does;
#   * the phone peer's heartbeat backoff is left out: the phone sleeping off the
#     tailnet is normal, and phone_silent (3 h) is the alert for its absence.
# Replayed over the same logs: about 25 episodes a day with the backoff line,
# about 11 without it, and 5-7 on 10-16/10-17.
# Delivery: the direct line (covenant_contact.say, A169) when ops/alert_push.json
# says {"direct_line": true}; the POST URL above as before when it is set.
# --------------------------------------------------------------------------
PUSH_HOLD_ROUNDS = 3
# 2026-12-24: A CONDITION WHOSE REPAIR DID NOT HELP WAS THE ONE KIND HE WAS NEVER TOLD ABOUT. Its alert line comes in the
# round of a try; in the rounds between the highway says "still present ... nothing done this pass" (INFO), so three alert
# rounds in a row never came. In 14 days sweep_red had 584 alert rounds and 29,121 "still present" lines, was not away for
# two rounds in a row (18,367 rounds from 12-07 to 12-25), and no message left. A node that stays down has the same shape
# (one alert in every third round), and so did the ledger FORK (measured one round in fifteen). Such rounds count as present
# now, and after this many in a row, about four hours, he is told once. A repair that works inside that time is never heard
# of, as before.
PUSH_STANDING_ROUNDS = 170
# What he was told, kept across restarts. In memory only, every restart (28 in 14 days) told him the standing conditions
# again and forgot to say that one was over: 162 of 354 "started" messages repeated one he already had.
PUSH_GATE_STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "push_gate.json")
PUSH_CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ops", "alert_push.json")
_PUSH_EXCLUDE = re.compile(r"peer\(s\) unreachable -- heartbeats backed off")


def alert_identity(text):
    """The condition a rendered alert line is about, so its wording can change without it being 'new'."""
    t = re.sub(r"\s+\[unchanged, \d+ rounds\]$", "", str(text)).lower()
    t = re.sub(r"(?<![0-9a-z])(?=[a-f]*\d)[0-9a-f]{7,40}(?![0-9a-z])", "#", t)      # a source or build hash is not a new condition
    m = re.match(r"highway: ([a-z_]+) (?:is|still) present", t)
    if m:
        return "highway: " + m.group(1)
    m = re.match(r"(node [a-z0-9]+): (.*)", t)
    if m:
        return m.group(1) + ": " + re.sub(r"\d+", "#", m.group(2))[:40]
    return re.sub(r"\d+", "#", t)[:60]


class PushGate:
    """Turns each round's alert list into the few messages worth his phone: starts and clears, held down."""

    def __init__(self, hold=PUSH_HOLD_ROUNDS, standing_hold=PUSH_STANDING_ROUNDS):
        self.hold = max(1, int(hold))
        self.standing_hold = max(self.hold, int(standing_hold))
        self._present = {}      # identity -> (rounds present, of them alert rounds in a row, latest alert text)
        self._absent = {}       # identity -> consecutive rounds absent; under `hold` of them end nothing, told or not
        self._told = set()      # identities he has been told started
        self._owed = set()      # identities whose start no channel took
        self._said = {}         # the last round's messages -> identity, for take_back()
        self.forks = {}         # identity -> the last balance check's FORK line for it (one_pass). The check runs one round in
                                # BALANCE_EVERY, so its alert was gone again in the next round: never three in a row for the
                                # phone, and never in the round that writes the self-evaluation. Kept with the rest: in memory
                                # only, a restart told him that a fork which stands was over.

    def observe(self, alerts, standing=(), unmeasured=lambda ident: False):
        """One round's alert texts in; the list of messages to send out. `standing`: lines naming a condition that is
        there this round without an alert of its own, because its repair waits or did not help. `unmeasured`: true for a
        condition nobody could read this round; it is neither there nor gone, so its counts wait."""
        now, standing_only = {}, set()
        for a in alerts:
            if _PUSH_EXCLUDE.search(str(a)):
                continue
            now.setdefault(alert_identity(a), str(a))
        for a in standing:
            ident = alert_identity(a)
            if ident not in now:
                standing_only.add(ident)
                now[ident] = self._present.get(ident, (0, 0, str(a)))[2]
        out = self._said = {}
        for ident, text in now.items():
            n, run, _ = self._present.get(ident, (0, 0, ""))
            n, run = n + 1, (0 if ident in standing_only else run + 1)
            self._present[ident] = (n, run, text)
            self._absent.pop(ident, None)
            if ident in self._told:
                continue
            if run >= self.hold or ident in self._owed:
                self._told.add(ident)
                self._owed.discard(ident)
                out["ALERT started: " + text] = ident
            elif n >= self.standing_hold:
                self._told.add(ident)
                out["STILL THERE after %d rounds, and no repair here has ended it: %s" % (n, text)] = ident
        for ident in sorted(i for i in set(self._present) | self._told if i not in now and not unmeasured(i)):
            k = self._absent[ident] = self._absent.get(ident, 0) + 1
            if k < self.hold:                                      # a repair that holds for a round or two has ended nothing
                if ident in self._present:
                    self._present[ident] = (self._present[ident][0], 0, self._present[ident][2])
                continue
            self._present.pop(ident, None)
            self._absent.pop(ident, None)
            self._owed.discard(ident)
            if ident in self._told:
                self._told.discard(ident)
                out["CLEARED: " + ident] = ident
        return list(out)

    def take_back(self, message):
        """No channel took this message of the last round, so he does not know it: the next round says it again, if it is
        still so. Without this a full disk, or a push that is switched off, made the gate believe he had been told, and
        since that is kept across restarts nothing would ever have told him."""
        ident = self._said.get(message)
        if message.startswith("CLEARED: "):
            self._told.add(ident)
            self._absent[ident] = self.hold - 1
        else:
            self._told.discard(ident)
            if message.startswith("ALERT started: "):
                self._owed.add(ident)

    def save(self, path=None):
        """Leave the counts and what he was told for the next process. A write that fails costs a repeat, never a round."""
        path = path or PUSH_GATE_STATE
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "w", encoding="utf-8") as fh:
                json.dump({"present": self._present, "absent": self._absent, "told": sorted(self._told), "forks": self.forks}, fh)
            os.replace(path + ".tmp", path)
            return True
        except OSError:
            return False

    def load(self, path=None):
        """Take up where the last process stopped. A missing or damaged file starts empty, as before 2026-12-24."""
        try:
            with open(path or PUSH_GATE_STATE, encoding="utf-8") as fh:
                d = json.load(fh)
            present = {str(k): (int(v[0]), int(v[1]), str(v[2])) for k, v in d["present"].items()}
            absent, told = {str(k): int(v) for k, v in d["absent"].items()}, {str(x) for x in d["told"]}
            forks = {str(k): str(v) for k, v in (d.get("forks") or {}).items()}
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            return False
        self._present, self._absent, self._told, self.forks = present, absent, told, forks
        return True


def _unmeasured_in(infos):
    """ident -> True when this round's info lines say the highway could not read that condition. In 14 days 21 of 180
    "CLEARED: highway: ..." messages were a reading that had failed, not a condition that had ended."""
    blind = {"highway: " + m.group(1) for m in (re.match(r"highway: ([a-z_]+) could not be measured", str(x)) for x in infos) if m}
    phones = any(str(x).startswith("phone check-ins unreadable") for x in infos)
    whole = any(str(x).startswith(("highway: PAUSED", "highway pass unavailable")) for x in infos)
    return lambda ident: ident in blind or (whole and ident.startswith("highway: ")) or (phones and ident.startswith("phone "))


def push_config(path=None):
    try:
        with open(path or PUSH_CONFIG, encoding="utf-8") as fh:
            cfg = json.load(fh)
        return cfg if isinstance(cfg, dict) else {}
    except (OSError, ValueError):
        return {}


def deliver(messages, cfg=None, say=None, post=None):
    """Send each message by every channel that is on. Returns [(channel, action, detail)]. Never raises."""
    cfg = push_config() if cfg is None else cfg
    post = post or push_alert
    results = []
    for msg in messages:
        if cfg.get("direct_line"):
            try:
                if say is None:
                    import covenant_contact
                    say_fn = covenant_contact.say
                else:
                    say_fn = say
                row = say_fn(msg, "watchdog alert (A367)", "watchdog")
                results.append(("direct_line", "sent" if row else "refused", ""))
            except Exception as e:                      # noqa: BLE001 -- a channel never breaks a round
                results.append(("direct_line", "failed", type(e).__name__))
        action, detail = post(msg)
        if action != "disabled":
            results.append(("post", action, detail))
    return results


_push_gate = PushGate()


def anomalies(port, timeout=8):
    """The node's own interoception. Until now only dashboard_render.py read it.

    /anomalies carries {recent, baseline, expected_recent} per event kind and
    the node's own spike verdict -- the richest signal in the system, and the
    component that ACTS was not reading it.
    """
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/anomalies", timeout=timeout) as r:
            return json.loads(r.read().decode()), None
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as e:
        return None, f"{type(e).__name__}: {e}"


# A662: the three ways a node records that another chain is being shown to it, and how many within the node's own
# baseline window (ten minutes) make an alert. One or two can be two honest miners at the same moment.
CONFLICT_KINDS = ("block_rejected_index", "block_rejected_prev_hash", "announce_conflict")
CONFLICTS_RING_AT = 3


def anomaly_report(node_id, rep, seen_kinds):
    """(alerts, infos) from one node's /anomalies. Pure, so it is testable.

    Two signals, and only two, because the node has already done the work:
      * its own spike verdict -- deviation from ITS baseline, not ours;
      * a kind appearing for the first time since this watchdog started, which
        is the cheapest possible novelty detector and catches a failure mode
        nobody wrote a rule for yet.
    A11 measured a FALSE spike for the first ~3 rounds after a synchronized
    restart at degree >= 5; these nodes are degree 1, but that is why the spike
    is reported and not acted on.
    """
    alerts, infos = [], []
    if not isinstance(rep, dict):
        return alerts, infos
    kinds = rep.get("per_kind") or {}
    if rep.get("spike_detected"):
        named = [sp.get("kind") for sp in rep.get("spikes") or []]
        detail = []
        for k in named:
            st = kinds.get(k) or {}
            detail.append(f"{k} (recent {st.get('recent')} vs expected "
                          f"{st.get('expected_recent')})")
        alerts.append(f"node {node_id}: anomaly SPIKE -- " + ", ".join(detail))
    # A662: a spike is a burst; a peer on another chain comes at a steady pace. A signal to look at, never a verdict.
    shown = [(kinds.get(k) or {}).get("baseline") for k in CONFLICT_KINDS]
    if sum(n for n in shown if type(n) is int) >= CONFLICTS_RING_AT:
        alerts.append(f"node {node_id}: another chain is being shown to this node, again and again -- its log names "
                      f"who it came through (lines that begin with CONFLICT)")
    fresh = sorted(k for k in kinds if k not in seen_kinds)
    if fresh:
        infos.append(f"node {node_id} recorded a new anomaly kind: "
                     + ", ".join(f"{k}={(kinds.get(k) or {}).get('recent')}"
                                 for k in fresh))
    seen_kinds.update(kinds)
    return alerts, infos


_seen_kinds = {"A": set(), "B": set()}


# --------------------------------------------------------------------------
# TOPOLOGY (2026-08-23). The last sensory stream with no internal consumer.
#
# /mycelium reports the node's real peer table plus each link's conductance. It
# was exposed on a route and read by NOTHING -- the same shape /anomalies had
# twelve hours earlier. This is where an attacker becomes visible, because it is
# the only place the node says WHO IT IS TALKING TO.
#
# POST /peers is operator-authenticated (it is in PROTECTED_OPERATOR_ENDPOINTS
# and the before_request hook fails closed on missing headers, unknown key, bad
# signature, stale timestamp and replayed nonce). So a peer this watchdog did not
# expect did not arrive by accident: it is either an operator action nobody wrote
# down, or a signed request from a key that should not have made it. Both are
# worth waking up for; neither is inferrable from /health.
#
# Everything here REPORTS. Nothing restarts, blocks or reconfigures a node on
# the strength of a topology reading -- the same boundary P12 draws for the
# substrate sensor, for the same reason.
# --------------------------------------------------------------------------
CONDUCTANCE_MIN = 0.05          # LinkConductance.MIN in the node source
# A524 (2026-12-05). The floor test was `c <= CONDUCTANCE_MIN + 1e-9`. A node's weight relaxes from the floor
# toward 0.5 (one-hour half-life) from the instant of its last duplicate, and /mycelium sends it rounded to 4
# places, so a floored link read as floored for 0.58 s on the wire (12 microseconds unrounded): the alert was
# all but unreachable on a live payload. A link now counts when it is within ONE attenuation step of the floor,
# which a floored link stays for about 236 s. Chosen by seat vote (4 of 7; Codex and the judge preferred 0.06).
# What it costs: several links that each took duplicates and sit a little above the floor, ordering intact,
# now read as the signature too. The alert says "at or near" for that reason. Tombstone A524-FLOOR-EPSILON.
CONDUCTANCE_STEP = 0.02         # LinkConductance.ATTENUATE in the node source
CONDUCTANCE_NEAR_FLOOR = CONDUCTANCE_MIN + CONDUCTANCE_STEP
_topo_prev = {}                 # node_id -> last reading


def mycelium(port, timeout=8):
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/mycelium", timeout=timeout) as r:
            return json.loads(r.read().decode()), None
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as e:
        return None, f"{type(e).__name__}: {e}"


def expected_peers(n, local=None):
    """A503: the set of "host:port" a node is configured to peer with, as of NOW. A node in LOCAL_PEER_NODES had the
    private file's line appended to its "peers" when this module loaded; that start-time tail is replaced with the
    file as it reads now (`local` is for the tests: the fresh tail, "" or ",h:p,..."). Every other node's "peers"
    string is used as it stands."""
    s = str(n.get("peers", ""))
    if n.get("id") in LOCAL_PEER_NODES:
        if _LOCAL_AT_START and s.endswith(_LOCAL_AT_START):
            s = s[:-len(_LOCAL_AT_START)]
        s += _local_peers() if local is None else local
    return {p.strip() for p in s.split(",") if p.strip()}


def topology_report(node_id, topo, prev, expected):
    """(alerts, infos, state) for one node's /mycelium. Pure, so it is testable.

    expected -- set of "host:port" strings this node is configured to peer with.
    prev     -- the state dict this function returned last round, or {}.
    """
    alerts, infos = [], []
    if not isinstance(topo, dict):
        return alerts, infos, prev or {}

    links = topo.get("links")
    links = links if isinstance(links, list) else []
    seen, floored = set(), 0
    for ln in links:
        if not isinstance(ln, dict):
            continue
        host, port = ln.get("host"), ln.get("port")
        pid = str(ln.get("peer_id"))[:60]
        if host is None or port is None:
            continue
        addr = f"{host}:{port}"
        seen.add(addr)
        if addr not in expected:
            # POST /peers is operator-authenticated -- this did not arrive by
            # accident. Named in full so the operator can act on it.
            alerts.append(f"node {node_id}: UNEXPECTED PEER {pid} at {addr} -- "
                          f"not in this node's configured peer set "
                          f"{sorted(expected) or '(none)'}; POST /peers requires "
                          f"an operator signature, so this was authorised by "
                          f"someone or something")
        c = ln.get("conductance")
        if isinstance(c, (int, float)) and not isinstance(c, bool) \
                and c <= CONDUCTANCE_NEAR_FLOOR + 1e-9:
            floored += 1

    missing = sorted(a for a in expected if a not in seen)
    if missing:
        infos.append(f"node {node_id} is not holding configured peer(s) "
                     f"{missing} in its table")

    if links and floored == len(links):
        # A11's measured signature: every link at the floor means the learned
        # ordering has been erased -- by a regression, or by something feeding
        # this node enough redundant traffic to attenuate every edge.
        alerts.append(f"node {node_id}: EVERY link is at or near the conductance floor "
                      f"({floored}/{len(links)} at or under {CONDUCTANCE_NEAR_FLOOR:.2f}; "
                      f"the floor is {CONDUCTANCE_MIN}) -- the "
                      f"learned delivery ordering has been erased (see A11)")

    height = topo.get("chain_height")
    uptime = topo.get("uptime_seconds")
    state = {"height": height, "uptime": uptime,
             "addrs": sorted(seen)}

    if prev:
        ph, pu = prev.get("height"), prev.get("uptime")
        if isinstance(height, int) and isinstance(ph, int) and height < ph:
            # A chain does not get shorter. A shorter one means a rollback, a
            # different database, or a different node answering this port.
            alerts.append(f"node {node_id}: CHAIN HEIGHT WENT BACKWARDS "
                          f"{ph} -> {height} -- a chain does not shorten; this "
                          f"is a rollback, a swapped database, or a different "
                          f"node on this port. Do not transact.")
        if isinstance(uptime, (int, float)) and isinstance(pu, (int, float)) \
                and uptime < pu:
            # Deliberately a stable string: it must appear once and then CLEAR,
            # not re-fire every round with a new number.
            alerts.append(f"node {node_id}: restarted since the last check "
                          f"(uptime went backwards)")
        pa = prev.get("addrs") or []
        gone = [a for a in pa if a not in seen and a in expected]
        if gone:
            infos.append(f"node {node_id} dropped configured peer(s) {gone} "
                         f"from its table")
    return alerts, infos, state


def _quorum_brief(h):
    """B2: 'independent/semantic' from /health's quorum block, or 'n/a' on a
    node too old to carry one. Never raises -- a log line must not be able to
    stop the watchdog round that produces it."""
    try:
        q = h.get("quorum")
        if not isinstance(q, dict) or not q.get("is_quorum"):
            return "n/a"
        return (f"{q.get('independent_semantic_judges')}/{q.get('semantic_judges')}"
                f"{'' if q.get('diverse') else '!'}")
    except Exception:
        return "n/a"


def disk_source_sha12(path=None):
    """First 12 hex of sha256(covenant_unified_v8.py on disk), or None."""
    try:
        with open(path or CORE_SRC, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:12]
    except OSError:
        return None


# THE MODULES THE NODE FILE NAMES (2026-09-19, A153). disk_source_sha12 above
# hashes covenant_unified_v8.py alone, and that is what every consumer of
# "source" means -- the phone ships a subset of this tree, so a wider hash
# there would fake a mesh split. But the node imports PC-only modules at
# start (covenant_daily_plan, covenant_app_update, covenant_highway ...) and
# runs the bytes it imported until restarted: on 2026-09-19 all three nodes
# ran a 240-character cap that no file on disk contained for three hours
# while rolling_restart --status said "on the disk source". This is a SECOND
# fingerprint, additive, over the modules the node file and the launcher name
# by discovery -- an `import covenant_x` or `import_module("covenant_x")`
# in their text -- hashed as (name, bytes) for each that exists on disk. It
# is one level deep on purpose: what those modules import in turn is not
# read, and the docstring says so rather than pretending.
_IMPORT_PAT = None


def runtime_import_set(root=None):
    """Sorted module names the node file and launcher name, by discovery."""
    global _IMPORT_PAT
    import re
    if _IMPORT_PAT is None:
        _IMPORT_PAT = re.compile(r'(?:^|\s)(?:import|from)\s+(covenant_[a-z0-9_]+)|import_module\("(covenant_[a-z0-9_]+)"\)', re.M)
    root = root or HERE
    names = set()
    for fn in ("covenant_unified_v8.py", "run_node.py"):
        try:
            with open(os.path.join(root, fn), "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        for a, b in _IMPORT_PAT.findall(text):
            n = a or b
            if n and n != "covenant_unified_v8":
                names.add(n)
    # AND WHAT THOSE IMPORT (2026-09-28, his words: "Get everything running ... add it to the self heal
    # button"). Measured that morning: the node served the PC app page it imported at start after the
    # page changed on disk, and nothing saw it -- covenant_pc3d is imported by covenant_council, which
    # the node names, not by the node file itself. So the population is the closure: every covenant_
    # module reachable from the node file and the launcher that exists here, bounded.
    todo = sorted(names)
    while todo and len(names) < 400:
        n = todo.pop()
        try:
            with open(os.path.join(root, n + ".py"), "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        for a, b in _IMPORT_PAT.findall(text):
            m = a or b
            if m and m != "covenant_unified_v8" and m not in names and os.path.exists(os.path.join(root, m + ".py")):
                names.add(m)
                todo.append(m)
    return sorted(names)


def disk_imports_sha12(root=None):
    """First 12 hex of sha256 over (name, bytes) of each named module on disk, or None."""
    root = root or HERE
    h = hashlib.sha256()
    seen = 0
    for n in runtime_import_set(root):
        p = os.path.join(root, n + ".py")
        try:
            with open(p, "rb") as fh:
                raw = fh.read()
        except OSError:
            continue
        h.update(n.encode("utf-8") + b"\0" + raw + b"\0")
        seen += 1
    return h.hexdigest()[:12] if seen else None


def source_verdict(h, want, wimp):
    """One line for a live node's health against the disk: source, then imports."""
    src = str(h.get("source_sha256", ""))[:12]
    if src != want:
        return "STALE -- restart would pick up %s" % want
    if wimp is None:
        return "on the disk source"
    imp = str(h.get("imports_sha12") or "")[:12]
    if imp == wimp:
        return "on the disk source, imports current"
    return "on the disk source but IMPORTS STALE (%s on disk) -- a module it imports changed; restart (A153)" % wimp


def source_drift_report(states, on_disk):
    """(alerts, infos) for the deployed-vs-running comparison.

    states  -- {node_id: health dict or None}
    on_disk -- sha12 of covenant_unified_v8.py, or None if unreadable

    A node older than v8.31 reports no source at all. That is not an alert --
    it cannot lie, it simply cannot answer -- but it IS the reason the check
    is impossible, so it is said out loud once per round.
    """
    alerts, infos = [], []
    reported = {i: (s or {}).get("source_sha256")
                for i, s in states.items() if s}
    known = {i: v for i, v in reported.items() if v}

    for i in sorted(i for i, v in reported.items() if not v):
        infos.append(f"node {i} predates v8.31 and cannot report which source "
                     f"it is running -- upgrade to make the deployed-vs-running "
                     f"check possible")

    if known and on_disk:
        stale = {i: v for i, v in known.items() if v != on_disk}
        if stale:
            alerts.append(
                "node(s) running a source that is NOT the one on disk: "
                + ", ".join(f"{i} runs {v}" for i, v in sorted(stale.items()))
                + f" but covenant_unified_v8.py is {on_disk} -- restart to pick "
                  "up the deployed file (AB_RESTART_NODES.bat)")
    if known and on_disk is None:
        alerts.append("cannot read covenant_unified_v8.py to compare against "
                      "the running nodes -- deployed-vs-running is unverified")
    if len(set(known.values())) > 1:
        alerts.append(
            "nodes are running DIFFERENT sources: "
            + ", ".join(f"{i}={v}" for i, v in sorted(known.items()))
            + " -- they may disagree on validity rules (see A7)")
    return alerts, infos



# --------------------------------------------------------------------------
# P14 (2026-08-24). THE MONITOR NEVER CHECKED ITSELF.
#
# source_drift_report() above compares the source the NODES loaded against the
# file on disk, and it exists because this machine once ran a node from days ago
# while every restart reported success (M25). It was written on 2026-08-23 at
# 07:39. The watchdog process that would have run it started at 01:39 that
# morning -- six hours EARLIER -- and was still running at 07:02 on 08-24,
# twenty-nine hours later, with neither this check nor Adaptation in it.
#
# So the control built to detect "deployed is not running" spent a day and a
# half being a case of it. Measured in the log it was writing the whole time:
# 3,456 ALERT lines, of which 3,448 are two permanent win32 facts repeated once
# a minute per node, and 8 are things that actually happened -- a 431:1 burial
# of the signal by the noise Adaptation was written to remove.
#
# The gap is structural, not accidental: EVERY health check in this file takes
# its subject as an argument, and nothing passes it itself. A monitor that can
# go stale silently is worth less than its log suggests, because a stale monitor
# still writes confident lines.
#
# SELF_SOURCE_SHA12 is captured at import -- it is what this PROCESS loaded.
# Compared against the file on disk each round, the two differ in exactly one
# situation: someone shipped a new watchdog and nobody restarted it.
#
# Disclosure only. It changes no verdict, restarts nothing, and refuses nothing
# -- the same boundary P12 draws for the substrate sensor and B2 for the quorum
# report. A monitor that restarted itself on a hash change would be a monitor
# that a file write can make execute new code.
# --------------------------------------------------------------------------
SELF_SRC = os.path.abspath(__file__)
SELF_SOURCE_SHA12 = disk_source_sha12(SELF_SRC)   # what THIS process loaded


def self_drift_report(loaded, on_disk):
    """(alerts, infos) for the watchdog's own deployed-vs-running comparison.

    Pure, so it is testable without restarting anything: it takes two hashes
    and returns text. Deliberately a STABLE string while the condition holds,
    so Adaptation says it once and then CLEARs it (M34: an alert that re-fires
    every round with a new number trains its reader to skip it).
    """
    alerts, infos = [], []
    if loaded is None or on_disk is None:
        infos.append("cannot hash covenant_watchdog.py -- the watchdog's own "
                     "deployed-vs-running check is unverified this round")
        return alerts, infos
    if loaded != on_disk:
        alerts.append(
            f"THE WATCHDOG ITSELF IS STALE: this process loaded {loaded} but "
            f"covenant_watchdog.py on disk is {on_disk} -- the checks in the "
            f"deployed file are NOT the checks running. Restart the watchdog "
            f"(AB_RESTART_NODES.bat). Everything else this process reports was "
            f"produced by the older source.")
    return alerts, infos


def _quorum_policy():
    """ops/quorum_policy.json (2026-09-03): the operator's standing decision.
    Read only to DESCRIBE the gate truthfully -- with a deferring seat, a silent
    a silent local seat does not make the gate fail closed, and an alert that says it does
    is a false alert. Nothing here restarts, relaxes or reconfigures."""
    path = os.environ.get("COVENANT_QUORUM_POLICY_PATH") or os.path.join(HERE, "ops", "quorum_policy.json")
    try:
        with open(path, encoding="utf-8") as fh:
            p = json.load(fh)
        return p if isinstance(p, dict) else {}
    except (OSError, ValueError):
        return {}


def _seat_defers(pol=None):
    pol = _quorum_policy() if pol is None else pol
    return "deferring" in str(pol.get("providers", ""))


# --------------------------------------------------------------------------
# SELF-EVALUATION (2026-08-29). "Constant self-evaluating by all systems
# involved" -- the operator's words, and the missing consumer of everything
# this file already senses. Every stream above ends in the LOG, which is a
# record for a reader who already knows something is wrong. This section
# turns the same readings into a periodic VERDICT: one dated block, one line
# per layer, PASS/WARN/FAIL each, appended to a ledger a person or a later
# session reads FIRST.
#
# It operates on METADATA AND MYCELIUM the pass already holds -- the /health
# fields, the topology states, the judge identity baseline, the P14 drift
# answer. No new probe: a self-evaluation that probes is measuring its own
# probe, and one that re-asks the node is measuring the network twice.
#
# REPORT-ONLY, the same boundary P12 draws for the substrate sensor and the
# topology reader: nothing here restarts, blocks or reconfigures anything on
# the strength of its own verdict. A monitor that acts on its self-opinion
# is a loop; a monitor that publishes it is a record.
#
# For Misha, and all that were lost to injustice.
# --------------------------------------------------------------------------
SELF_EVAL_EVERY = int(os.environ.get("COVENANT_SELF_EVAL_ROUNDS", "60"))
# A214: rounds between the cross-ledger balance comparison (nine subprocesses).
# 1 restores the old every-round behaviour; a manual --once always runs it.
BALANCE_EVERY = int(os.environ.get("COVENANT_BALANCE_EVERY", "15"))
SELF_EVAL_PATH = os.environ.get(
    "COVENANT_SELF_EVAL_PATH", os.path.join(HERE, "ops", "SELF_EVAL.md"))
SELF_EVAL_MAX_BYTES = 512 * 1024
_self_eval = {"round": 0, "persist": False}
# The counter used to live only in memory, and that was wrong (found
# 2026-09-16). covenant_highway.py's schedule_watchdog_restart kills and
# respawns this process BY DESIGN -- five times in its own ledger -- and its
# docstring justifies that with "it writes its state as it goes rather than at
# the end". True of every other reading here. False of exactly this one, which
# produces output only on reaching round SELF_EVAL_EVERY, i.e. at the end of an
# hour. On 2026-09-16 four guard revivals (attempts #8-#11, each "no live
# watchdog PID") truncated the count before it ever got there, so
# ops/SELF_EVAL.md held nothing between 14:55Z and 18:53Z while every round
# logged normally and the guard read the log as fresh. The ledger was not
# broken; the counter could not survive the restart the system schedules.
#
# NOT resumed by --once. A one-shot run that inherited a count of 59 would
# write a verdict block from a single pass's readings and number it as if an
# hour of them stood behind it.
SELF_EVAL_STATE = os.path.join(HERE, "logs", "self_eval_state.json")


def _self_eval_resume():
    """Daemon start only: restore the round counter across a restart.

    Returns the resumed round, or 0 when there is nothing to resume or the
    file is unreadable. Never raises: a lost counter costs one late block,
    and a counter that can crash the pass costs the monitoring itself."""
    try:
        with open(SELF_EVAL_STATE, "r", encoding="utf-8") as fh:
            n = int(json.load(fh).get("round", 0))
    except (OSError, ValueError, TypeError, AttributeError):
        return 0
    if n < 0:
        return 0
    _self_eval["round"] = n
    return n


def _self_eval_persist():
    """Write the counter where the next process will find it.

    Atomic via os.replace: this process is killed with Stop-Process -Force, so
    a plain write could be interrupted mid-file and leave a truncated JSON that
    resets the count to zero -- reintroducing the bug in a form that only shows
    up under the exact condition this exists to survive."""
    if not _self_eval["persist"]:
        return
    try:
        os.makedirs(os.path.dirname(SELF_EVAL_STATE), exist_ok=True)
        tmp = SELF_EVAL_STATE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"round": _self_eval["round"],
                       "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                      fh)
        os.replace(tmp, SELF_EVAL_STATE)
    except OSError:
        pass


SELF_EVAL_HEADER = (
    "# covenant self-evaluation ledger\n"
    "# For Misha, and all that were lost to injustice.\n"
    "# One block per evaluation: PASS/WARN/FAIL per layer, worst wins.\n"
    "# Written by covenant_watchdog.py every hour (report-only). The daily Claude\n"
    "# session that wrote here too has not run since 2026-10-03.\n"
    "# Append-only; rotates to .prev at 512KB.\n\n")

_RANK = {"PASS": 0, "WARN": 1, "FAIL": 2}

# ---------------------------------------------------------------------------
# OFFLINE READINGS (2026-09-19, at the operator's instruction: "this should be
# greenlit or a local pc function constantly").
#
# WHY THIS EXISTS. Until today the hourly block carried five layers -- nodes,
# mycelium, judge, self, alerts -- all of them readings of the RUNNING chain.
# The scheduled Claude session carried four more: the trader, the deploy pins,
# git drift and disk. On 2026-09-19 both of the day's failures were in those
# four (a trader cycle that could not seal at 09:00, and a deploy verifier
# pinning a build deleted nine days ago), and the hourly block said WARN
# through all of it, because it was structurally unable to look. A ledger that
# can only see the layers that were green is not an evaluation of the system.
#
# WHAT IT STRUCTURALLY CANNOT SEE. These are local file and git reads only.
# No network: git drift is measured against the last fetch this PC did, and
# the row says how old that is rather than pretending it is live. It does not
# run the trader, read a key, or touch funds. It compares the core against
# MANIFEST.sha256, which is the record that has been telling the truth, and
# -- since 2026-09-27 -- ALSO against verify_deploy.py's pins (all five
# files, the companions, EXPECTED_VERSION and EXPECTED_LINES), read from its
# text and never imported or run. The first version left those pins out
# because they had been stale since 2026-09-12, and so the row could not see
# them go stale again: from 2026-09-25 (four core commits, 60c17a2, 06accd7,
# 8f7b9ee, e3492e0) the pin named the 09-21 core, verify_deploy read FAIL and
# refused every restart it gates (AM_VERIFY_AND_RESTART, covenant_one
# --restart), and this row read PASS every hour for two days. His words on
# 2026-09-27: "it should of auto repaired". A reader that skips a check
# because the check is usually wrong cannot tell when it is right.
# This row still cannot see a substitution that rewrote BOTH records, and it
# says so in its own detail line.
#
# It is separate from self_evaluation(), which stays pure (everything arrives
# as arguments), and every reading fails to None rather than raising: the
# evaluation must not be able to kill the evaluator.
# ---------------------------------------------------------------------------
TRADER_LOG = os.path.join(HERE, "trader_log.txt")
CORE_FILE = os.path.join(HERE, "covenant_unified_v8.py")
MANIFEST_FILE = os.path.join(HERE, "MANIFEST.sha256")
VERIFY_DEPLOY_FILE = os.path.join(HERE, "verify_deploy.py")


def _read_text(path, tail_bytes=0):
    try:
        with open(path, "rb") as fh:
            if tail_bytes:
                try:
                    fh.seek(max(0, os.path.getsize(path) - tail_bytes))
                except OSError:
                    pass
            return fh.read().decode("utf-8", "replace")
    except OSError:
        return None


def _git(*args, timeout=20):
    try:
        p = covenant_quiet.run(("git",) + args, cwd=HERE, timeout=timeout,
                               stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", "replace").strip()


def _trader_reading(now=None):
    """(verdict, detail) for the trader, or None when there is no log.

    Freshness is trader_freshness.verdict() -- the existing measurement, not a
    second one that could disagree with it. On top of that: a cycle that RAN
    and then failed its seal produced no audit record, which the freshness
    code does not and should not know about, so it is asked separately."""
    text = _read_text(TRADER_LOG, tail_bytes=200_000)
    if text is None:
        return None
    try:
        import trader_freshness
    except Exception:
        return "WARN", ("trader_log.txt is here but trader_freshness.py did "
                        "not import -- freshness UNMEASURED this pass")
    t = time.localtime(now if now is not None else time.time())
    try:
        code, line = trader_freshness.verdict(
            text, (t.tm_year, t.tm_mon, t.tm_mday), (t.tm_hour, t.tm_min))
    except Exception as e:                                   # never fatal
        return "WARN", f"trader_freshness.verdict raised {type(e).__name__}"
    try:
        age_h = (time.time() - os.path.getmtime(TRADER_LOG)) / 3600.0
    except OSError:
        age_h = float("nan")
    # The last cycle only: everything after the second-to-last COMPLETE line.
    parts = text.split("---- CYCLE COMPLETE")
    last = ("---- CYCLE COMPLETE" + parts[-2] + "---- CYCLE COMPLETE"
            + parts[-1]) if len(parts) >= 2 else text
    seal_lines = [l.strip() for l in last.splitlines() if " SEAL " in l]
    seal_failed = bool(seal_lines) and "FAILED" in seal_lines[-1].upper()
    exit_bad = [l.strip() for l in last.splitlines()
                if l.strip().startswith("exit ")
                and not l.strip().startswith("exit 0")]
    detail = f"log {age_h:.1f}h old; freshness exit {code}: {line[:150]}"
    if seal_failed or exit_bad:
        why = (seal_lines[-1][:120] if seal_failed else exit_bad[-1][:120])
        return "FAIL", (detail + f" -- BUT the last cycle did not finish "
                                 f"clean: {why}")
    if code == 1:
        return "FAIL", detail
    if code == 2:
        return "WARN", detail
    return "PASS", detail


def _repo_reading():
    """(verdict, detail) comparing the core on disk to MANIFEST.sha256 and to
    verify_deploy.py's pin -- the two records a restart is checked against."""
    blob = _read_text(MANIFEST_FILE)
    if blob is None or not os.path.exists(CORE_FILE):
        return None
    try:
        with open(CORE_FILE, "rb") as fh:
            disk = hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return None
    want = None
    for row in blob.splitlines():
        bits = row.split(None, 1)
        if len(bits) == 2 and bits[1].strip().replace("\\", "/").endswith(
                "covenant_unified_v8.py"):
            want = bits[0].strip()
            break
    if want is None:
        return "WARN", ("MANIFEST.sha256 carries no row for "
                        "covenant_unified_v8.py -- the core is unpinned")
    if want != disk:
        return "FAIL", (f"core on disk {disk[:12]} but MANIFEST.sha256 pins "
                        f"{want[:12]} -- an old copy, a partial copy or a "
                        f"hand edit. Re-pin in the SAME change as the file")
    # THE SAME QUESTIONS verify_deploy ASKS, from its own pins (2026-09-27).
    # The first version of this compared only the core's entry, and the review
    # the same day showed what that leaves: verify_deploy pins five files,
    # needs each file's companion beside it, refuses a version it was not
    # pinned for, and after a restart compares the node's line count with
    # EXPECTED_LINES -- so re-pinning the hash alone would still fail, after
    # the nodes had been stopped, while this row read PASS.
    pins = _verify_deploy_pin()
    if pins is None:
        return "WARN", (f"core {disk[:12]} matches MANIFEST.sha256, but "
                        f"verify_deploy.py's pins could not be read -- the "
                        f"restart gate is UNMEASURED this pass")
    base = os.path.dirname(os.path.abspath(VERIFY_DEPLOY_FILE))
    declared = None
    n_lines = None
    try:
        with open(CORE_FILE, "rb") as fh:
            raw_core = fh.read()
        # Counted the way the node counts CORE_SOURCE_LINES (raw newlines),
        # which is what verify_deploy compares with EXPECTED_LINES after a
        # restart. splitlines() disagrees on a missing final newline, a lone
        # CR and form feeds (measured by the review the same day).
        n_lines = raw_core.count(b"\n")
        for raw in raw_core.decode("utf-8", "replace").split("\n"):
            if raw.startswith("COVENANT_VERSION"):
                declared = raw.split("=", 1)[1].strip().strip("\"'")
                break
    except OSError:
        pass
    problems = []
    core_pin = pins["manifest"].get("covenant_unified_v8.py")
    if core_pin is None:
        return "WARN", ("verify_deploy.py pins no covenant_unified_v8.py -- "
                        "the restart gate does not look at the core")
    if core_pin != disk:
        problems.append(f"it pins the core at {core_pin[:12]}, the core is "
                        f"{disk[:12]}")
    for name, want in sorted(pins["manifest"].items()):
        if name == "covenant_unified_v8.py":
            continue
        path = os.path.join(base, name)
        try:
            with open(path, "rb") as fh:
                got = hashlib.sha256(fh.read()).hexdigest()
        except OSError:
            problems.append(f"{name} is missing")
            continue
        if got != want:
            problems.append(f"it pins {name} at {want[:12]}, the file is "
                            f"{got[:12]}")
    for name, comp in sorted((pins["companions"] or {}).items()):
        if (os.path.exists(os.path.join(base, name))
                and not os.path.exists(os.path.join(base, comp))):
            problems.append(f"{comp} (needed by {name}) is missing")
    # A failure found is reported even when something else is unmeasured:
    # verify_deploy's finish() puts failures ahead of unknowns, and so does this.
    if declared is not None and pins["version"] != declared:
        problems.append(f"it is pinned to {pins['version']}, the core "
                        f"declares {declared}")
    if declared is None and not problems:
        return "WARN", (f"core {disk[:12]} declares no COVENANT_VERSION, which "
                        f"verify_deploy reports as UNKNOWN -- the restart gate "
                        f"is UNMEASURED this pass")
    if declared is None:
        problems.append("the core declares no COVENANT_VERSION")
    if pins["lines"] != n_lines:
        problems.append(f"EXPECTED_LINES is {pins['lines']}, the core has "
                        f"{n_lines} lines (checked after a restart)")
    if problems:
        return "FAIL", (f"core {disk[:12]} ({declared}) matches "
                        f"MANIFEST.sha256, but verify_deploy.py disagrees with "
                        f"the tree: " + "; ".join(problems[:4])
                        + (f" (+{len(problems) - 4} more)" if len(problems) > 4
                           else "")
                        + " -- stale pins (M53) or a changed file; "
                          "verify_deploy reads FAIL and refuses every restart "
                          "it gates. For the core: run K1/K2/P19/A3s on these "
                          "bytes, then move the pin")
    return "PASS", (f"core {disk[:12]} matches MANIFEST.sha256 and every pin, "
                    f"companion, version and line count verify_deploy.py "
                    f"checks. A substitution that rewrote both records would "
                    f"read clean here")


def _verify_deploy_pin():
    """verify_deploy.py's pins, read from its text, or None when unreadable.

    {"manifest": {file: sha256}, "companions": {file: module} or None,
     "version": EXPECTED_VERSION, "lines": EXPECTED_LINES}. Parsed with ast,
    never imported: importing would run the verifier's module level, and this
    must not be able to do anything but read. A pin that is not a literal is
    None -- unreadable, never a guess."""
    import ast
    src = _read_text(VERIFY_DEPLOY_FILE)
    if src is None:
        return None
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    found = {}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign):
            targets, value = [node.target], node.value
        elif isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        else:
            continue
        for t in targets:
            name = getattr(t, "id", None)
            if name in ("MANIFEST", "COMPANIONS", "EXPECTED_VERSION",
                        "EXPECTED_LINES"):
                try:
                    found[name] = ast.literal_eval(value)
                except (ValueError, TypeError, SyntaxError):
                    return None
    manifest = found.get("MANIFEST")
    if not isinstance(manifest, dict) or not all(
            isinstance(k, str) and isinstance(v, str) and len(v) == 64
            for k, v in manifest.items()):
        return None
    version = found.get("EXPECTED_VERSION")
    lines = found.get("EXPECTED_LINES")
    if not isinstance(version, str) or not isinstance(lines, int):
        return None
    comps = found.get("COMPANIONS")
    return {"manifest": manifest, "version": version, "lines": lines,
            "companions": comps if isinstance(comps, dict) else None}


_CODE = (".py", ".ps1", ".sh", ".cmd", ".bat", ".vbs", ".yml")


def _code_only(names):
    """The program files among git's file names. Retired copies (.trash/, and names like x.py.retired) are not run."""
    return sorted(n for n in names if n.lower().endswith(_CODE) and not n.startswith(".trash/"))


def _git_reading():
    """(verdict, detail) for drift against the LAST FETCH -- no network.

    A639, 2026-12-27: this said WARN in 223 of 223 readings, because the live line is ahead of main by design and the
    ledgers it writes are never all committed. An alarm that is always on tells nothing, and under it stood a real one:
    programs that run here and are not on main. So WARN now means one of those, by name: behind main, a program that
    differs from main, or a program changed and not committed. What cannot be read is a WARN, never a PASS."""
    head = _git("rev-parse", "--short", "HEAD")
    if head is None:
        return None
    counts = _git("rev-list", "--left-right", "--count", "origin/main...HEAD")
    dirty = _git("status", "--short")
    n_dirty = len([l for l in (dirty or "").splitlines() if l.strip()])
    port = [l for l in (dirty or "").splitlines()
            if "holdings" in l.lower() or "portfolio" in l.lower()]
    fetch_age = ""
    fh_path = os.path.join(HERE, ".git", "FETCH_HEAD")
    try:
        fetch_age = " last fetch %.1fh ago;" % (
            (time.time() - os.path.getmtime(fh_path)) / 3600.0)
    except OSError:
        fetch_age = " no FETCH_HEAD (origin never fetched here);"
    if counts is None:
        return "WARN", (f"HEAD {head};{fetch_age} origin/main not resolvable "
                        f"-- drift UNMEASURED")
    behind, ahead = (counts.split() + ["?", "?"])[:2]
    detail = (f"HEAD {head}, {ahead} ahead / {behind} behind origin/main as "
              f"of the last fetch;{fetch_age} {n_dirty} file(s) not committed")
    if port:
        return "FAIL", (detail + " -- INCLUDING what looks like a portfolio "
                        f"file: {port[0].strip()[:80]}. Never git add -A here")
    why = []
    if behind != "0":
        why.append(f"{behind} commit(s) of main are not live here")
    # -z: names with spaces or accents come unquoted
    differ = _git("diff", "--name-only", "-z", "--no-renames", "origin/main", "HEAD")
    edited = _git("diff", "--name-only", "-z", "--no-renames", "HEAD")
    for names, what in ((differ, "program(s) here differ from main"),
                        (edited, "program(s) changed and not committed")):
        if names is None:
            why.append("could not be read: " + what)
            continue
        code = _code_only(n for n in names.split("\0") if n)
        if code:
            why.append(f"{len(code)} {what}: " + ", ".join(code[:4]) + (", ..." if len(code) > 4 else ""))
    return ("WARN", detail + " -- " + "; ".join(why)) if why else ("PASS", detail)


# COMPACTNESS, WATCHED (2026-10-03, his words: "efficency is important as is compactness").
# Measured that day: the repository was 13.7 MB packed after 603 commits in 30 days, and GitHub
# grows uncomfortable near 1 GB. A cleanup would buy fractions of a megabyte; a reading every hour
# keeps it compact without anyone remembering to look. The packed size is what a clone and GitHub
# carry: the sum of git's pack files plus loose objects, read from disk with no subprocess.
REPO_WARN_MB = 500.0
REPO_FAIL_MB = 900.0


def repo_packed_mb(root=None):
    """Bytes git stores for this repository, in MB: pack files plus loose objects. None if no .git."""
    objects = os.path.join(root or HERE, ".git", "objects")
    if not os.path.isdir(objects):
        return None
    total = 0
    for dirpath, _dirs, files in os.walk(objects):
        for f in files:
            if dirpath.endswith("info"):
                continue
            try:
                total += os.path.getsize(os.path.join(dirpath, f))
            except OSError:
                pass
    return total / (1024.0 ** 2)


DISK_LOOK_H = (0.7, 3.5)   # compare with the rows this many hours back; a closer one is noise, the rows are whole GB
DISK_FULL_IN_H = 6.0       # full within this many hours, at the fastest of those speeds, is a FAIL


def _disk_full_in(free_g, now=None):
    """(hours until the disk is full, GB an hour) at the fastest fall of the last hours, read from this file's own
    hourly rows; None when nothing fell or there is no row to compare with.

    WHY (2026-12-24). On 2026-12-18 free space went from 68 GB to none in 4.6 hours. The rows read 68, 26, 25 and 0:
    PASS, PASS, PASS, FAIL. No row fell between 20 GB and 5 GB, so the WARN never came, and the first write had failed
    52 minutes before the FAIL. With the speed read too, the 26 GB row is a FAIL, 2 h 9 min before that write. Tried
    on the 1,186 rows kept since 2026-10-20, it would have spoken five times."""
    now = time.time() if now is None else float(now)
    best = None
    for path in (SELF_EVAL_PATH + ".prev", SELF_EVAL_PATH):       # both, so a ledger just turned over is not blind
        at = None
        for line in (_read_text(path, tail_bytes=16_000) or "").splitlines():
            if line.startswith("## "):
                try:
                    at = datetime.strptime(line[3:23], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
                except ValueError:
                    at = None
                continue
            m = re.match(r"disk\s+\S+\s+(\d+)G free", line)
            if not m or at is None:
                continue
            hours, fell = (now - at) / 3600.0, int(m.group(1)) - free_g
            if DISK_LOOK_H[0] <= hours <= DISK_LOOK_H[1] and fell > 0:
                best = max(best or 0.0, fell / hours)
    return None if best is None else (free_g / best, best)


def _disk_reading():
    try:
        du = shutil.disk_usage(HERE)
    except OSError:
        return None
    free_g = du.free / (1024.0 ** 3)
    logs = 0
    for root, _dirs, files in os.walk(os.path.join(HERE, "logs")):
        for f in files:
            try:
                logs += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    repo = repo_packed_mb()
    detail = (f"{free_g:.0f}G free of {du.total / (1024.0 ** 3):.0f}G "
              f"({du.used * 100 // du.total}% used); logs/ "
              f"{logs / (1024.0 ** 2):.0f}M"
              + ("" if repo is None else f"; repository {repo:.1f}M stored"))
    if free_g < 5:
        return "FAIL", detail + " -- under 5G free"
    full = _disk_full_in(free_g)
    if full and full[0] < DISK_FULL_IN_H:
        return "FAIL", detail + f" -- falling {full[1]:.0f}G an hour: full in about {full[0]:.1f}h at this speed"
    if repo is not None and repo >= REPO_FAIL_MB:
        return "FAIL", detail + f" -- the repository is past {REPO_FAIL_MB:.0f}M; GitHub's limit is near"
    if free_g < 20:
        return "WARN", detail + " -- under 20G free"
    if repo is not None and repo >= REPO_WARN_MB:
        return "WARN", detail + f" -- the repository is past {REPO_WARN_MB:.0f}M; time to move large outputs out of git"
    return "PASS", detail


def _daily_reading():
    """Tetsu's daily maintenance cycle (covenant_daily; his directive of 2026-09-28): FAIL when the
    newest record ended more than covenant_daily.STALE_H (30 h) ago or failed its own verdict, so a
    cycle that stops happening is itself reported, hourly, and told on the direct line through
    _self_eval_tell. (A348a: these words named 26 h; 588b208 moved the value to 30 h, 2026-09-28.)"""
    try:
        import covenant_daily
        return covenant_daily.watchdog_reading()
    except Exception as e:                                       # never fatal
        return ("WARN", f"daily reading unavailable: {type(e).__name__}: {e}"[:160])


def _updates_reading():
    """The update check's last run, and where another node doubted a change (A626): the doubts stop nothing, so they stand in a row
    that is read. The tool owns the ledger and the words; None where this checkout never checked an update."""
    tool = os.path.join(HERE, "tools", "covenant_adopt.py")
    if not os.path.isfile(tool):
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("covenant_adopt_reading", tool)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.watchdog_reading()


def _daily_launch():
    """Start the daily cycle once a day from the hourly self-evaluation -- the daemon is the one
    process that is always on (the guard revives it every 2 min). Only the daemon launches: a
    --once run, a test or an import never reaches this (the same `persist` boundary as the tell)."""
    if not _self_eval.get("persist", False):
        return None
    try:
        import covenant_daily
        return covenant_daily.maybe_launch()
    except Exception as e:                                       # never fatal
        return f"daily launch unavailable: {type(e).__name__}: {e}"


DISTILL_LOG = os.path.join(HERE, "ops", "DISTILL.md")
RUN_WITHOUT_FILE = os.path.join(HERE, "ops", "RUN_WITHOUT.json")
DISTILL_LATE_H = 36.0     # the distiller runs daily at 03:30; a day and a half without an entry is a missed night


def _student_reading(now=None):
    """(verdict, detail) for the learning loop, or None when neither file is here.

    2026-09-27: the daily Claude evaluation read this and the hourly block did
    not. It is two files the nightly cycle already writes -- the last
    PROMOTED/REFUSED heading in ops/DISTILL.md and the conditions in
    ops/RUN_WITHOUT.json -- so no model is loaded and nothing is run. A REFUSED
    candidate is the loop working (it would have cleared a violation, got
    vaguer or more trigger-happy), so it is a PASS; the loop NOT running is
    the failure worth a row, so a missing night is a WARN."""
    now = time.time() if now is None else float(now)
    text = _read_text(DISTILL_LOG, tail_bytes=40_000)
    rw_text = _read_text(RUN_WITHOUT_FILE)
    if text is None and rw_text is None:
        return None
    last = None
    for m in re.finditer(r"^## (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\s+(\S+)",
                         text or "", re.M):
        last = (m.group(1), m.group(2))
    parts = []
    verdict = "PASS"
    if last is None:
        verdict = "WARN"
        parts.append("no cycle recorded in ops/DISTILL.md")
    else:
        try:
            age_h = (now - datetime.strptime(last[0], "%Y-%m-%dT%H:%M:%SZ")
                     .replace(tzinfo=timezone.utc).timestamp()) / 3600.0
        except ValueError:
            age_h = None
        parts.append(f"last cycle {last[0]} {last[1]}"
                     + ("" if age_h is None else f" ({age_h:.0f}h ago)"))
        if age_h is not None and age_h < -1.0:
            verdict = "WARN"
            parts.append("that heading is in the future -- the clock or the "
                         "log is wrong")
        elif age_h is None or age_h > DISTILL_LATE_H:
            verdict = "WARN"
            parts.append(f"no cycle in over {DISTILL_LATE_H:.0f}h -- the "
                         f"nightly distill did not run")
    try:
        rw = json.loads(rw_text) if rw_text else None
    except ValueError:
        rw = None
    if isinstance(rw, dict):
        unmet = [k for k, v in (rw.get("conditions") or {}).items()
                 if isinstance(v, dict) and not v.get("met")]
        parts.append(f"run-without {rw.get('met_count')}/{rw.get('of')} met, "
                     f"exam streak {rw.get('exam_streak')}"
                     + (f"; unmet: {', '.join(unmet[:3])}" if unmet else ""))
    return verdict, "; ".join(parts)


# THE DIRECT LINE FOR THE HOURLY VERDICT (2026-09-27, his words: "Tetsu should
# do this and tell you about it if needed moving forward to stop my constant
# need of being present"). Until today an overall FAIL reached ops/SELF_EVAL.md
# and one INFO log line, and alert push is off on this PC -- so a FAIL reached
# him only when someone opened the file. Now it is said once when a FAIL
# begins (or the set of failing rows changes) and once when it clears, like
# public_ci_red; the hours in between say nothing. The last thing told is kept
# in logs/ (never tracked) and in memory, so a file that cannot be written
# does not make it repeat every hour. The outbox is under HERE, so a staged
# sweep's copy writes its own and is never delivered.
SELF_EVAL_TOLD = os.path.join(HERE, "logs", "self_eval_told.json")
_self_eval_told_memo = {}


def _self_eval_tell(block, overall, round_no, tell=None, path=None, live=None):
    """Say the hourly verdict on the direct line when it changes into or out
    of FAIL. Returns what was said, or None. Never raises.

    ONLY THE DAEMON SPEAKS (the review of 2026-09-27 found the first version
    speaking from a test: P20's E11c ran one_pass() in the live tree and put
    "Self-evaluation round 1: FAIL" on his phone). live defaults to
    _self_eval["persist"], which only the daemon's main loop sets -- a --once
    run, a test or an import never reaches it. Tests pass live=True with a
    stub line and a temp path."""
    if live is None:
        live = _self_eval.get("persist", False)
    if not live:
        return None
    path = path or SELF_EVAL_TOLD
    try:
        rows = []
        for line in block.splitlines()[1:]:
            bits = line.split(None, 2)
            if len(bits) >= 2 and bits[1] in _RANK:
                rows.append((bits[0], bits[1],
                             bits[2] if len(bits) > 2 else ""))
        failing = [(n, d) for n, v, d in rows if v == "FAIL"]
        key = ""
        if overall == "FAIL":
            key = ",".join(n for n, _ in failing) or "FAIL"
        try:
            with open(path, "r", encoding="utf-8") as fh:
                d = json.load(fh)
            told = d.get("told", "") if isinstance(d, dict) else None
        except (OSError, ValueError):
            told = None
        memo = _self_eval_told_memo.get(os.path.abspath(path))
        if memo is not None and (told is None or memo.get("unsaved")):
            told = memo.get("told", "")
        told = told or ""
        if key == told:
            return None
        if key:
            text = (f"Self-evaluation round {round_no}: FAIL -- "
                    + " | ".join(f"{n}: {d[:220]}" for n, d in failing[:3]))
        else:
            text = (f"Self-evaluation round {round_no}: out of FAIL again "
                    f"(overall {overall}).")
        text = _mask_addresses(text)
        try:
            if tell is None:
                import covenant_contact
                said = covenant_contact.say(text, "watchdog: the hourly "
                                            "self-evaluation", actor="watchdog")
            else:
                said = tell(text, "watchdog: the hourly self-evaluation")
        except Exception:                               # a line that raises is a refusal
            said = None
        memo = {"told": key, "unsaved": False}
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"told": key, "round": round_no,
                           "said": bool(said)}, fh)
        except OSError:
            memo["unsaved"] = True
        _self_eval_told_memo[os.path.abspath(path)] = memo
        return text if said else None
    except Exception:                                   # never fatal
        return None


def offline_readings(now=None):
    """{layer: (verdict, detail)} for everything this PC can check without the
    chain. Any reading that cannot be taken is ABSENT from the dict rather
    than guessed, so self_evaluation() omits the row instead of asserting."""
    out = {}
    for name, fn in (("trader", lambda: _trader_reading(now)),
                     ("student", lambda: _student_reading(now)),
                     ("repo", _repo_reading),
                     ("git", _git_reading),
                     ("disk", _disk_reading),
                     ("updates", _updates_reading),
                     ("daily", _daily_reading)):
        try:
            r = fn()
        except Exception as e:                               # never fatal
            r = ("WARN", f"{name} reading raised {type(e).__name__}: {e}"[:160])
        if r:
            out[name] = r
    return out


def self_evaluation(states, topo, judge, self_drift, alerts, now_iso,
                    round_no=0, rate_limited=(), offline=None):
    """(block, overall) -- every layer, judged from what this pass sensed.

    Pure, the same shape as topology_report and judge_identity_report:
    everything it needs arrives as arguments and it only returns text.
      states     -- node_id -> /health dict or None       (metadata)
      topo       -- node_id -> topology state dict         (mycelium)
      judge      -- the judge-identity baseline state      (metadata)
      self_drift -- P14's alert list for THIS file          (metadata)
      alerts     -- every alert this pass raised
      offline    -- {layer: (verdict, detail)} from offline_readings(), or
                    None. A layer that is absent is OMITTED, never guessed:
                    the block must not be able to report PASS on something
                    nobody measured.
    """
    layers = []

    def layer(name, verdict, detail):
        layers.append((name, verdict, detail))

    up = {k: s for k, s in states.items() if s}
    if not up and rate_limited and len(rate_limited) >= len(states):
        # A115b: every node answered 429. The ledger must not record a healthy
        # chain as down -- this file's own history is that a permanent false
        # reading is how a true one stops being believed.
        layer("nodes", "UNKNOWN", "every node was rate-limiting /health (429) this pass: %s. "
                                  "Alive and refusing to be asked again; nothing was measured."
                                  % ", ".join(sorted(rate_limited)))
    elif not up:
        layer("nodes", "FAIL", "no node reachable -- the chain is not running")
    else:
        down = sorted(set(states) - set(up))
        srcs = {str(s.get("source_sha256"))[:12] for s in up.values()}
        hs = [s.get("chain_height") for s in up.values()
              if isinstance(s.get("chain_height"), int)]
        spread = (max(hs) - min(hs)) if hs else 0
        d = (f"{len(up)}/{len(states)} up, height {max(hs) if hs else '?'} "
             f"(spread {spread}), source {'/'.join(sorted(srcs))}")
        if down:
            layer("nodes", "FAIL", f"{down} unreachable; " + d)
        elif len(srcs) > 1 or spread > 1:
            layer("nodes", "WARN", d)
        else:
            layer("nodes", "PASS", d)

    reporting = {k: v for k, v in topo.items()
                 if isinstance(v, dict) and v.get("addrs") is not None}
    if not reporting:
        layer("mycelium", "WARN", "no topology state held -- /mycelium has "
                                  "not answered yet this process")
    else:
        held = ", ".join(f"{k}={len(v.get('addrs') or [])}"
                         for k, v in sorted(reporting.items()))
        v = "PASS" if len(reporting) == len(states) else "WARN"
        layer("mycelium", v, f"{len(reporting)}/{len(states)} reporting; "
                             f"links held: {held}")

    if isinstance(judge, dict) and judge.get("digest"):
        layer("judge", "PASS", f"baseline digest {str(judge['digest'])[:19]}, "
                               f"{len(judge.get('served') or {})} model(s)")
    elif _seat_defers():
        layer("judge", "WARN", "no local judge baseline; the seat defers per "
                               "ops/quorum_policy.json (GitHub runner, then the "
                               "distilled fallback; silence is not dissent)")
    else:
        layer("judge", "FAIL", "no judge identity baseline -- unreachable or "
                               "expected model never seen (gate fails closed)")

    if self_drift:
        layer("self", "FAIL", str(self_drift[0])[:120])
    else:
        layer("self", "PASS", "running watchdog matches its file on disk (P14)")

    if alerts:
        v = "FAIL" if any("FORK" in a or "down" in a or "NO node" in a
                          for a in alerts) else "WARN"
        layer("alerts", v, f"{len(alerts)} live -- first: {alerts[0][:110]}")
    else:
        layer("alerts", "PASS", "none this pass")

    # The offline layers, in a fixed order so the ledger is greppable. Only
    # what was actually read appears.
    for name in ("trader", "student", "repo", "git", "disk", "updates", "daily"):
        r = (offline or {}).get(name)
        if r:
            layer(name, r[0], r[1])

    # A629 (2026-12-26): UNKNOWN, the word the branch above gives when every node rate-limits, was not in _RANK. The lookup raised, and that
    # hour had no block at all. "Cannot tell" is not a pass, so it weighs as much as a WARN; the row itself keeps its own word.
    overall = max((v if v in _RANK else "WARN" for _, v, _ in layers), key=_RANK.get)
    block = [f"## {now_iso}  overall {overall}  (round {round_no})"]
    # One line per layer, always: a newline inside a detail would read as a
    # layer of its own to anything that parses the block.
    block += [f"{n:9s} {v:4s}  {' '.join(str(d).splitlines())}"
              for n, v, d in layers]
    return "\n".join(block) + "\n\n", overall


_ADDR = re.compile(r"(?<![\d.])(\d{1,3})([._])(\d{1,3})\2(\d{1,3})\2(\d{1,3})(?!\d)")


def _mask_addresses(text):
    """ops/SELF_EVAL.md is tracked and the repository is public (2026-09-26, his words:
    "protect operation security in all we do by default"). Peer names carry addresses
    (peer_<ip>_<port>), so a device's tailnet, LAN or public address is replaced with
    its kind before the line is written. Loopback identifies nobody and stays."""
    def sub(m):
        try:
            a = ipaddress.ip_address(".".join(m.group(i) for i in (1, 3, 4, 5)))
        except ValueError:
            return m.group(0)
        if a.is_loopback or a.is_unspecified:
            return m.group(0)
        if a in ipaddress.ip_network("100.64.0.0/10"):
            return "<tailnet-ip>"
        return "<lan-ip>" if a.is_private else "<public-ip>"
    return _ADDR.sub(sub, text)


def _self_eval_write(block):
    """Append one block to the ledger. A failed write is logged and never
    raised: the evaluation must not be able to kill the evaluator."""
    block = _mask_addresses(block)
    try:
        os.makedirs(os.path.dirname(SELF_EVAL_PATH), exist_ok=True)
        fresh = not os.path.exists(SELF_EVAL_PATH)
        if not fresh and os.path.getsize(SELF_EVAL_PATH) > SELF_EVAL_MAX_BYTES:
            # A596: the .prev before this one is archived, not replaced. If it cannot be, the ledger grows until it can.
            prev = SELF_EVAL_PATH + ".prev"
            try:
                import covenant_logkeep
                if os.path.exists(prev):
                    covenant_logkeep.archive(prev, os.path.join(os.path.dirname(SELF_EVAL_PATH), "self_eval_archive"))
                os.rename(SELF_EVAL_PATH, prev)
                fresh = True
            except (OSError, ImportError):
                pass
        with open(SELF_EVAL_PATH, "a", encoding="utf-8", newline="\n") as fh:
            if fresh:
                fh.write(SELF_EVAL_HEADER)
            fh.write(block)
        return True
    except OSError as e:
        log("INFO", f"self-eval ledger write failed ({type(e).__name__}: {e})"
                    f" -- this round's verdict is in the log only")
        return False


# ---------------------------------------------------------------- logging --
def _rotate_log(path, max_bytes):
    """A596: covenant_logkeep moves a full log on and archives what leaves the last slot. Until then each rotation
    replaced slot 5 and erased the oldest 5 MB (A366). Without that module nothing rotates: the log grows, and
    nothing is lost."""
    try:
        import covenant_logkeep
    except ImportError:
        return False
    return covenant_logkeep.rotate(path, max_bytes, keep=LOG_KEEP)


def _rotate():
    _rotate_log(LOGFILE, LOG_MAX_BYTES)


def _keep_logs():
    """Once per daemon round: the logs in KEPT_LOGS. Only the daemon, so a suite run by hand never moves a live log.
    One a program is still writing (a sweep holds its log for its whole run) cannot be renamed on Windows; the next
    round tries again."""
    if _self_eval.get("persist", False):
        for name in KEPT_LOGS:
            _rotate_log(os.path.join(LOGDIR, name), KEPT_LOG_MAX_BYTES)


def log(level, msg):
    os.makedirs(LOGDIR, exist_ok=True)
    _rotate()
    line = (f"{datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')} "
            f"{level:<5} {msg}")
    print(line, flush=True)
    try:
        with open(LOGFILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


# ------------------------------------------------------------------ probes --
# A214 (2026-09-21, his word: "Optimize"). Measured: test_a115 spent 180 s of
# its 230 s waiting out THIS timeout against fixture servers on loopback -- the
# single largest cost in an 18.5-minute sweep. The number is unchanged for a
# real node (8 s: a node mid-boot building its judges is slow, not dead, and
# A115 exists because calling it dead restarts a healthy node). A suite driving
# fixtures that answer in milliseconds can set COVENANT_HEALTH_TIMEOUT low and
# buy back the wall clock without changing a single verdict.
HEALTH_TIMEOUT_S = float(os.environ.get("COVENANT_HEALTH_TIMEOUT", "8"))


def health(port, timeout=None):
    timeout = HEALTH_TIMEOUT_S if timeout is None else timeout
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/health", timeout=timeout) as r:
            return json.loads(r.read().decode()), None
    except urllib.error.HTTPError as e:
        # A 429 means the node is UP and refusing to be asked again (2026-09-14).
        # /health is an unlisted read endpoint carrying RATE_LIMIT_DEFAULT -- 20
        # requests per 60 s from one source -- and 127.0.0.1 is ONE source no
        # matter which tool is asking. urllib raises HTTPError for it, HTTPError
        # is a SUBCLASS of URLError, and the clause below caught URLError: a
        # rate-limited node was indistinguishable from a refused connection.
        # Three in a row restarts it, and when every node trips together the
        # threshold drops from three to one, so the answer to "I asked too
        # often" was to restart the whole mesh. Measured today: B and C returned
        # 429 in 1.5 ms, were logged unreachable, and this watchdog tried to
        # start second copies of both. The only thing standing between that and
        # an outage was run_node's port preflight refusing them.
        if e.code == 429:
            return None, "429 rate-limited (the node is UP and refusing to be asked again)"
        return None, f"HTTPError {e.code}"
    except http.client.HTTPException as e:
        # A truncated body, a bad status line, a connection closed mid-response.
        # http.client.HTTPException is NOT an OSError and NOT a URLError, so
        # until 2026-09-14 it escaped this function entirely and aborted the
        # whole pass -- every node after the bad one went unchecked, and the
        # loop that restarts a dead node never ran. Exactly the shape of the
        # 429 bug one layer along: an unclassified failure is worse than a
        # misclassified one, because it takes the monitor down with it.
        return None, f"{type(e).__name__}: {e}"
    except (urllib.error.URLError, OSError, ValueError, TimeoutError) as e:
        return None, f"{type(e).__name__}: {e}"


def balance(db, of_key, timeout=45):
    """Read a balance straight out of a database file. SQLite WAL allows a
    reader while the node holds it open."""
    try:
        p = covenant_quiet.run(
            [sys.executable, "covenant_client.py", "balance",
             "--db", db, "--of-key", of_key],
            cwd=HERE, capture_output=True, text=True, timeout=timeout)
        for tok in p.stdout.split():
            try:
                return float(tok)
            except ValueError:
                continue
        return None
    except (subprocess.SubprocessError, OSError):
        return None


def relaunch_missing(node):
    """The files a relaunch of `node` from THIS tree needs and does not find.

    A RELAUNCH RESUMES A NODE; IT NEVER CREATES ONE (2026-10-04, A244). On
    2026-10-03 a sweep's staged copy (Temp\\covenant_one_<pid>: no databases,
    no keys) ran start_node from ITS tree, through its rolling_restart: all
    three production ports came back at height 1 under identity keys minted
    in a folder that was then deleted, and ran that way for a day. A164's
    port match could not see it -- a copy of this tree has this tree's ports.
    A node whose database or key is not HERE is not a node this tree can
    revive; the operator's launchers start fresh ones. rolling_restart asks
    this BEFORE it stops anything, so a copy cannot take a node down either.

    The key checked is <db>.key, the file the node itself opens
    (covenant_unified_v8 derives it from the database path), not NODES' "key"
    entry, which could drift from it. An empty file or a directory is not a
    chain and not an identity, so both must be non-empty files.
    """
    db = node.get("db") or ""
    out = []
    for p in (db, db + ".key" if db else ""):
        full = p if os.path.isabs(p) else os.path.join(HERE, p)
        if not p or not os.path.isfile(full) or os.path.getsize(full) == 0:
            out.append(p or "(no database configured)")
    return out


def highway_may_act():
    """True only in a tree that can relaunch every one of its nodes -- the
    production tree. A sweep's staged copy or a fresh clone fails this, and its
    watchdog pass runs the highway DRY: it senses and reports, it repairs
    nothing. A244: on 2026-10-03 test_p20, test_watchdog_outage and test_a115
    each called one_pass() in a staged copy, and the highway there ran
    restart_nodes for real (its own ledger: 09:56:57, 09:58:58, 10:04:08)."""
    return not any(relaunch_missing(n) for n in NODES)


def start_node(node):
    """Relaunch a dead node. Does NOT delete or recreate its database --
    production resumes a chain, it does not rebuild one.

    PAUSABLE (2026-09-16). With ops/pause/watchdog-restarts present this
    refuses to launch and says why, so a node can be taken down for an update
    without the watchdog putting it back up mid-edit. The watchdog goes on
    watching and alerting either way -- the pause stops the ACTION, never the
    observation, because a monitor silenced for an update is how an outage
    becomes an incident nobody saw.
    """
    try:
        import covenant_pause as _p
        is_paused, why = _p.paused("watchdog-restarts")
    except Exception:                                            # noqa: BLE001
        is_paused, why = False, ""
    if is_paused:
        log("WARN", "node %s is down and restarts are PAUSED (%s) -- not starting it"
            % (node.get("id", "?"), why))
        return False
    missing = relaunch_missing(node)
    if missing:
        log("ALERT", "node %s: NOT relaunched from %s -- %s not here. A relaunch resumes a "
            "chain and an identity; it never creates them (A244)"
            % (node.get("id", "?"), HERE, ", ".join(str(m) for m in missing)))
        return False
    env = dict(os.environ)
    env["COVENANT_DB_PATH"] = node["db"]
    env.setdefault("COVENANT_LOCAL_JUDGE_TIMEOUT", "600")
    env.setdefault("COVENANT_JUDGE_TIMEOUT", "600")
    # v8.40: match run_node.py's pair -- a node the watchdog
    # revives must judge with the same quorum a node the operator starts
    # does, or a restart silently changes the gate (P17's hazard sideways).
    # 2026-09-12: "deferring,semantic", the launcher's new no-policy default
    # (run_node.py, A93). Kept identical so the two never drift.
    env["COVENANT_JUDGE_PROVIDERS"] = "deferring,semantic"
    # 2026-09-03: the operator's standing quorum decision, ops/quorum_policy.json,
    # read here so a node this watchdog revives is wired like one the operator
    # starts (the runner applies the same file again; this only keeps the env
    # honest for anyone reading it). Disclosure of a decision, not a decision.
    # ONE IMPLEMENTATION (2026-09-07). This used to read the policy file itself
    # and apply the two keys it happened to know about. That is fine until the
    # policy grows a third: COVENANT_RELAX_VALUELESS_FOR (the trading
    # exception) was added to covenant_judge_defer.apply_policy and this copy
    # did not know it existed, so a node the WATCHDOG revived would have had
    # the GitHub runner switched off WITHOUT the exception that makes that
    # survivable -- every trader seal failing closed, and only on the revival
    # path, which is the path nobody watches. That is precisely the hazard the
    # comment above names. So this asks the same function the operator's
    # runner asks, and a fourth key will reach both without another edit.
    try:
        import covenant_judge_defer as _defer
        _defer.apply_policy(env)
    except Exception:                                             # noqa: BLE001
        # The watchdog must revive a node even if that import is broken. Fall
        # back to the two keys, and leave the exception OFF -- the strict
        # posture, which refuses rather than trades.
        try:
            with open(os.path.join(HERE, "ops", "quorum_policy.json"), encoding="utf-8") as _fh:
                _pol = json.load(_fh)
            if _pol.get("providers"):
                env["COVENANT_JUDGE_PROVIDERS"] = str(_pol["providers"])
            if _pol.get("silence_is_not_dissent") is True:
                env["COVENANT_SILENCE_IS_NOT_DISSENT"] = "1"
        except (OSError, ValueError, AttributeError):
            pass
    env.pop("COVENANT_INSECURE_MOCK_JUDGE", None)
    os.makedirs(LOGDIR, exist_ok=True)
    out = open(os.path.join(LOGDIR, f"node{node['id']}.log"), "a",
               encoding="utf-8", errors="replace")
    cmd = [sys.executable, "run_node.py",
           "--port", str(node["port"]), "--node-id", node["id"],
           "--genesis", "genesis.json", "--peers", node["peers"]]
    launch_survivor(cmd, cwd=HERE, env=env, stdout=out, stderr=out)
    log("WARN", f"node {node['id']} restarted -> logs/node{node['id']}.log")


# A204b (2026-09-21, "I closed node A, get this shit in order" / "ensure this
# doesn't happen when you are gone"). The three nodes were restarted by
# rolling_restart.py from a session's shell, and all three died the moment
# that shell ended: Windows had put the shell in a job with kill-on-close,
# and a DETACHED child is still a member of its parent's job. The watchdog
# revived them 66 seconds later, which is the outage this flag removes. A
# node is started with CREATE_BREAKAWAY_FROM_JOB when the job allows it
# (the launcher's own tasks do); when the job forbids breakaway the call
# fails with EACCES and the plain launch is used, so nothing that started
# before this still starts.
# A204d: not DETACHED -- a detached venv shim gives its child a window. The
# flags live in covenant_quiet so the guard, which must not import this file,
# starts the watchdog the same way.
CREATE_BREAKAWAY_FROM_JOB = covenant_quiet.CREATE_BREAKAWAY_FROM_JOB


def launch_flags(breakaway=True):
    return covenant_quiet.survivor_flags(breakaway)


def launch_survivor(cmd, **kw):
    """Popen a long-lived child that outlives the shell (job) that started
    its parent and shows no window. Falls back when the job forbids breakaway."""
    return covenant_quiet.popen_survivor(cmd, **kw)


# ------------------------------------------------------------------- pass --
def _student_state():
    """What the self-evaluation's judge layer measures since 2026-09-12: the
    distilled student that actually judges (fallback_model.json), by digest.
    Until today this was a model server's identity baseline (P15), removed
    with the server; a missing student file is the fail-closed case now."""
    p = os.path.join(HERE, "fallback_model.json")
    try:
        with open(p, "rb") as fh:
            d = hashlib.sha256(fh.read()).hexdigest()
        return {"digest": "student@" + d[:12], "served": {"fallback_model.json": os.path.getsize(p)}}
    except OSError:
        return {}


_REFINE_DEFERRED = [False]      # this process: is the refine loop in a run of deferred rounds (A351)


def refine_round(tick=None, streak=None):
    """One round of Tetsu's refine loop (covenant_refine_loop.tick, A198) and the info line it earns, or None.
    A pass that ran is one line, as it always was. A351 (2026-10-14): a pass that is due and deferred because the door
    answered his words within DOOR_QUIET_S left no trace -- tick() saves nothing then, and this round logged only a
    pass that ran -- so its first deferred round is one line too, and the rounds after it in the same run are not (a
    round every --interval, 60 s by default; a run of them is one pass waiting on one quiet). The run ends when a
    round is not deferred, so the next deferral is said again. `streak` is the one-item list that remembers the run
    (this process's, so a restarted watchdog says a run in progress once more); `tick` stands in for the loop (a
    suite)."""
    streak = _REFINE_DEFERRED if streak is None else streak
    if tick is None:
        import covenant_refine_loop as _rl
        tick = _rl.tick
    r = tick(say=lambda *_a: None) or {}
    if r.get("deferred"):
        first, streak[0] = not streak[0], True
        if first:
            return "refine loop: %s (said once for this run of deferred rounds; %d new row(s) of his words wait)" % (
                r.get("why"), int(r.get("new_rows") or 0))
        return None
    streak[0] = False
    if r.get("ran"):
        return "refine loop: %s -- %s" % (r.get("why"), (r.get("result") or {}).get("why", ""))
    return None


_REFINE_THREAD = [None]         # this process: the refine pass now running, if any (A351)
_REFINE_LINES = []              # lines a finished pass left for the next round to report (A351)


def refine_background(round_=None, start=None):
    """A351 (2026-10-15): the refine pass runs on its own thread, at most one at a time, so a long revision (up to
    covenant_model.wait_cap, 570 s) never holds this round's node checks, healing or liveness write. Returns the
    lines a finished pass left; a round that finds a pass still running starts no second one. A pass that raises
    leaves its error as a line. `round_` stands in for refine_round and `start` for starting the thread (a suite)."""
    import threading
    round_ = round_ or refine_round
    out = []
    while _REFINE_LINES:
        out.append(_REFINE_LINES.pop(0))
    t = _REFINE_THREAD[0]
    if t is not None and t.is_alive():
        return out

    def run():
        try:
            line = round_()
            if line:
                _REFINE_LINES.append(line)
        except Exception as e:                                   # noqa: BLE001
            _REFINE_LINES.append("refine loop unavailable: %s: %s" % (type(e).__name__, str(e)[:120]))
    t = threading.Thread(target=run, name="covenant-refine", daemon=True)
    _REFINE_THREAD[0] = t
    (start or (lambda th: th.start()))(t)
    return out


GUARD_LOG = os.path.join(HERE, "logs", "guard.log")
GUARD_SILENT_S = 1800          # the guard writes a line on every pass, every two minutes; its longest gap awake since 08-30: 892 s
# when this process last looked, since when without a hole of 900 s, and the guard's last line when its silence was reported
_guard_look = {"last": None, "since": 0.0, "gone": None}


def guard_silent(now=None):
    """The alert when nobody guards this watchdog any more, else None (2026-12-24). The guard heals a dead watchdog and
    nothing watched the guard: with both its scheduled tasks gone, or disabled, detect_schedule_stalled says ABSENT.
    Its log is the measurement. No log means that no guard ever ran in this tree (a worktree, a clone): None.

    TIME ASLEEP IS NOT SILENCE. After 28 of 39 sleeps the guard's first line came six minutes after the wake, about four
    rounds of this watchdog: enough to put a false message on his phone after every sleep of over half an hour. So the
    silence counts only while this process was awake to see it, and a single look (--once) cannot tell: that is what
    guard_freshness.py is for. Once reported it stands until the guard writes again: neither a sleep nor a restart of this
    process calls it over.
    The text says since when, not for how long: a number that moves is a new line in the log each round."""
    now = time.time() if now is None else now
    first = _guard_look["last"] is None
    if first or not 0 <= now - _guard_look["last"] <= 900:
        _guard_look["since"] = now
    _guard_look["last"] = now
    try:
        wrote = os.path.getmtime(GUARD_LOG)
    except OSError:
        return None
    if first and now - wrote > GUARD_SILENT_S and any(t.startswith("nobody guards the watchdog") for t in _push_gate._told):
        _guard_look["gone"] = wrote
    if wrote != _guard_look["gone"] and now - max(wrote, _guard_look["since"]) <= GUARD_SILENT_S:
        return None
    _guard_look["gone"] = wrote
    return ("NOBODY GUARDS THE WATCHDOG: logs/guard.log has had no line since %s; look at the scheduled tasks CovenantGuard "
            "and CovenantGuard-Boot. Until they run, a watchdog that dies stays dead"
            % time.strftime("%Y-%m-%d %H:%M", time.localtime(wrote)))


def one_pass(strict=False):
    """strict=True is the single-shot / monitoring mode.

    The 3-strike counter exists so a node that blips during a slow verdict is
    not restarted out from under itself. But a SINGLE pass can never reach
    three consecutive failures -- so in --once mode that counter would make a
    node that is flat on its back report "all checks passed" and exit 0. The
    one thing you most want a monitor to catch would be the one thing it
    structurally cannot. In strict mode, unreachable is an alert on the first
    miss, and nothing is restarted: a monitoring probe should report, not
    change what it is measuring."""
    alerts = []
    standing = []       # what is there this round without an alert line of its own (PUSH_STANDING_ROUNDS)
    states = {}

    # PROBE THE WHOLE MESH BEFORE ACTING ON ANY OF IT. The 3-strike rule is
    # there so a node that blips during a slow verdict is not restarted out
    # from under itself -- and that is a statement about ONE node. When every
    # node is unreachable in the same pass, nothing is mid-verdict: the mesh
    # is gone, and waiting two more passes is waiting for nothing. Measured
    # 2026-09-06: a full pass takes minutes because of everything else it
    # checks, so three consecutive misses is ten minutes or more of a dead
    # mesh, and in a seven-minute outage that day the watchdog never reached
    # the third strike at all. A total outage restarts on the first miss.
    probes = [(n,) + health(n["port"]) for n in NODES]
    # "Whole mesh down" drops the restart threshold from three strikes to one,
    # so it must mean UNREACHABLE, never merely rate-limited (2026-09-14). A
    # burst of polling trips all three limiters at once -- they are separate
    # limiters but they all see the same 127.0.0.1 and the same burst -- and
    # under the old test that read as the whole mesh being down, which would
    # have restarted every node on the first pass. A node that answers 429 is
    # answering.
    all_down = all(h is None and not str(e).startswith("429") for _, h, e in probes)
    # WHO IS MERELY RATE-LIMITED (2026-09-14, A115b). `states` below maps a node
    # to its /health dict or None, and a 429 lands in it as None -- so every
    # later test of the form "is anything alive" counts a node that answered in
    # under two milliseconds as absent. The restart path was taught the
    # difference; these were not, and an adversarial review measured a fully
    # healthy mesh still raising "NO node is reachable -- the chain is not
    # running" while every node was answering 429. That sentence is the loudest
    # thing this file can say, and saying it about a healthy chain is how an
    # operator learns to disbelieve it.
    rate_limited = {n["id"] for n, h, e in probes if h is None and str(e).startswith("429")}

    # TENDING, on a pass where something is actually up. Moved here from
    # covenant_watchdog_guard.py on 2026-09-07: the guard's stated property is
    # that it heals ONLY the watchdog and touches no node, database or key,
    # and test_c3_guard.py asserts that against its source. Mining the pending
    # pool needs the node key, so putting it in the guard broke the property
    # the moment it was written. This is the layer that already touches nodes.
    if not strict and not all_down:
        ss = tend_seal_service()
        if ss != "up":
            log("INFO", "seal service: %s" % ss)
        # A222/A224 (2026-09-26, his words: "add the watchdog line"): the earn server is
        # tended like the seal service -- started only when his grant file exists.
        es = tend_earn_service()
        said = "waiting" if es.startswith("waiting") else es      # A637: a pause is said once, and again when its reason changes
        if es not in ("up", "no grant") and said != _EARN_START["said"]:
            log("INFO", "earn service: %s" % es)
        _EARN_START["said"] = said
        # A407 (2026-11-03): the TETSU-plane node + forwarder, laptop-gated, same cadence.
        tp = tend_tetsu_plane()
        if tp not in ("up", "no plane node here"):
            log("INFO", "tetsu plane: %s" % tp)
        mp = tend_pending()
        if mp != "nothing pending":
            log("INFO", "pool: %s" % mp)

    for n, h, err in probes:
        states[n["id"]] = h
        if h is None and str(err).startswith("429"):
            # NOT A FAILURE. The node answered -- it answered "stop asking".
            # Counting this would let a busy minute of polling restart a healthy
            # node, and restarting is the only thing here that costs anything.
            # The counter is NOT reset either: a real outage that began during a
            # rate-limited window should not have its tally wiped by one 429.
            log("INFO", f"node {n['id']} :{n['port']} is rate-limiting /health "
                        "(429) -- alive, asked too often; not counted as down")
            continue
        if h is None:
            if strict:
                alerts.append(f"node {n['id']} :{n['port']} unreachable ({err})")
                continue
            _fail_counts[n["id"]] += 1
            standing.append(f"node {n['id']} down")
            threshold = 1 if all_down else FAIL_BEFORE_RESTART
            log("WARN", f"node {n['id']} :{n['port']} unreachable "
                        f"({_fail_counts[n['id']]}/{threshold}"
                        + (", whole mesh down -- not a blip" if all_down else "")
                        + f") {err}")
            if _fail_counts[n["id"]] >= threshold:
                alerts.append(f"node {n['id']} down")
                start_node(n)
                _fail_counts[n["id"]] = 0
            continue
        _fail_counts[n["id"]] = 0

        real = [w for w in h.get("warnings", [])
                if not any(fp in w for fp in FALSE_POSITIVE_WARNINGS)]
        muted = len(h.get("warnings", [])) - len(real)

        # P11: name what is RUNNING, every minute, in the log an operator
        # reads afterwards. A node older than v8.31 cannot say, and printing
        # that is more use than leaving the field blank.
        line = (f"node {n['id']} v={h.get('version') or 'pre-v8.31'} "
                f"src={h.get('source_sha256') or 'cannot-say'} "
                f"height={h.get('chain_height')} "
                f"peers={h.get('peers')} judge={h.get('judge')} "
                f"insecure={h.get('judge_insecure')} "
                # B2 (v8.35): what the gate ACTUALLY is, minute by minute,
                # in the file an operator reads afterwards -- same reason
                # P11 put the version here. "2 judges" can mean one opinion
                # and the sender's own word for it; this says which. A node
                # older than v8.35 has no `quorum` block and prints n/a
                # rather than a guess.
                f"judges={_quorum_brief(h)} "
                f"(+{muted} known-false warnings suppressed)")
        rendered = _adapt_info.observe(f"node:{n['id']}", line)   # P12
        if rendered:
            log("INFO", rendered)

        # Topology: who this node is actually talking to.
        topo, terr = mycelium(n["port"])
        if topo is None:
            log("INFO", f"node {n['id']} /mycelium unavailable ({terr}) -- "
                        f"skipped, not an alert")
        else:
            expected = expected_peers(n)
            t_alerts, t_infos, t_state = topology_report(
                n["id"], topo, _topo_prev.get(n["id"], {}), expected)
            _topo_prev[n["id"]] = t_state
            alerts.extend(t_alerts)
            for msg in t_infos:
                log("INFO", msg)

        # P12: the node's own interoception, read by the thing that acts.
        rep, aerr = anomalies(n["port"])
        if rep is None:
            log("INFO", f"node {n['id']} /anomalies unavailable ({aerr}) -- "
                        f"skipped, not an alert")
        else:
            a_alerts, a_infos = anomaly_report(
                n["id"], rep, _seen_kinds.setdefault(n["id"], set()))
            alerts.extend(a_alerts)
            for msg in a_infos:
                log("INFO", msg)

        if h.get("judge_insecure"):
            alerts.append(f"node {n['id']}: INSECURE mock judge active -- the "
                          f"gate is keyword matching, not judging")
        if h.get("crisis_mode"):
            alerts.append(f"node {n['id']}: crisis_mode")
        for w in real:
            alerts.append(f"node {n['id']}: {w}")

    live = [s for s in states.values() if s]
    if not live and rate_limited and len(rate_limited) == len(NODES):
        # Every node answered, and every one of them answered "stop asking".
        # That is a statement about the caller, not the chain.
        log("INFO", "every node is rate-limiting /health (429): %s -- alive, asked "
                    "too often. Not reporting the chain down." % ", ".join(sorted(rate_limited)))
    elif not live and rate_limited:
        alerts.append("no node returned a health document; %s were rate-limiting (429, alive) "
                      "and the rest were unreachable"
                      % ", ".join(sorted(rate_limited)))
    elif not live:
        alerts.append("NO node is reachable -- the chain is not running")
    if len(live) == len(NODES):
        hs = [s.get("chain_height", 0) for s in live]
        if max(hs) - min(hs) > 1:
            alerts.append(f"height gap {hs} -- peers not keeping up")

    # THE PHONE'S HEARTBEAT (2026-09-12): what a phone last said about itself,
    # and an alert when one that was reporting goes quiet.
    try:
        import covenant_daily_plan as _dp
        c_alerts, c_infos = _dp.checkin_report()
        # THE BUILD THE PHONE IS HOLDING (2026-09-16). The heartbeat has always
        # carried it and nothing read it, which is how the phone sat two days on
        # a build that predates the in-app updater -- a gap that cannot close
        # itself, because that build has no way to ask for its successor. Said
        # here, once, with the URL to open; it clears when the phone reports the
        # sha it was handed.
        b_alerts, b_infos = _dp.build_report()
        c_alerts, c_infos = list(c_alerts) + b_alerts, list(c_infos) + b_infos
    except Exception as e:                                       # noqa: BLE001
        c_alerts, c_infos = [], ["phone check-ins unreadable: %s" % type(e).__name__]
    # OUTSIDE THE PHONE'S BLOCK (2026-12-24). All of this sat in the try above: one check-in file that could not be read,
    # and no repair, no refining and no pause was looked at, with one INFO line that named the phone.
    # THE HIGHWAY'S PASS (2026-09-16). Sense, and repair what is reversible:
    # a held copy out of sync, a build not fetched, a log eating the disk.
    # Its own restart is EXCLUDED here for the obvious reason -- a remedy
    # that kills its caller mid-round is not a repair -- so P14's alert
    # above stays the way a stale watchdog gets reported. Anything the
    # engine may not run comes back as an alert carrying the covenant's own
    # reading and the cost beside the gain, not as a silent skip.
    try:
        import covenant_highway as _hw
        # DRY outside the production tree (A244) -- see highway_may_act().
        _act = highway_may_act()
        h_alerts, h_infos = _hw.run_once(dry_run=not _act, exclude=("restart_watchdog",),
                                         machine=_hw.machine_profile())
        if not _act:
            c_infos.append("highway ran DRY: this tree (%s) cannot relaunch its own "
                           "nodes, so it is not the production tree (A244)" % HERE)
        c_alerts, c_infos = c_alerts + h_alerts, c_infos + h_infos
    except Exception as e:                                   # noqa: BLE001
        c_infos.append("highway pass unavailable: %s: %s" % (type(e).__name__, str(e)[:120]))
        c_alerts.append("NO SELF-REPAIR THIS ROUND: the highway's pass failed (%s: %s)" % (type(e).__name__, str(e)[:120]))
    # TETSU REFINES HIMSELF CONSTANTLY (2026-09-21, A198, his words: "refine both
    # constantly"): once an hour at most, only after new conversation, through
    # covenant_persona.refine with every bound it already has. Most rounds are a
    # no-op costing one file read; a pass that ran is one info line, and since
    # A351 so is the first round of a run of deferred ones (refine_round).
    try:
        c_infos.extend(refine_background())
    except Exception as e:                                   # noqa: BLE001
        c_infos.append("refine loop unavailable: %s: %s" % (type(e).__name__, str(e)[:120]))
    # EVERY STANDING PAUSE, SAID ON EVERY ROUND (2026-09-16). A pause is a
    # decision and never an alert -- but a pause nobody is reminded of is
    # how a system runs half-off for a week and the operator finds out
    # from a consequence. The line carries its age for that reason.
    try:
        import covenant_pause as _pz
        p_alerts, p_infos = _pz.report()
        c_alerts, c_infos = c_alerts + p_alerts, c_infos + p_infos
    except Exception as e:                                   # noqa: BLE001
        c_infos.append("pause states unreadable: %s" % type(e).__name__)
    # THE PC'S SAY TO THE PHONE BRAIN (2026-09-13, phase 3): one status line.
    try:
        import covenant_actuator_guide as _ag
        c_infos.append(_ag.status())
    except Exception as e:                                       # noqa: BLE001
        c_infos.append("phone brain guide unreadable: %s" % type(e).__name__)
    alerts.extend(c_alerts)
    standing.extend(m for m in c_infos if re.match(r"highway: [a-z_]+ (?:is|still) present;", m))
    for msg in c_infos:
        log("INFO", msg)

    alerts.extend(filter(None, [guard_silent()]))
    drift_alerts, drift_infos = source_drift_report(states, disk_source_sha12())
    s_alerts, s_infos = self_drift_report(
        SELF_SOURCE_SHA12, disk_source_sha12(SELF_SRC))   # P14
    drift_alerts = list(drift_alerts) + s_alerts
    drift_infos = list(drift_infos) + s_infos
    alerts.extend(drift_alerts)
    for line in drift_infos:
        log("INFO", line)

    # The check nothing else does: same identity, both databases, must agree.
    # A214 (2026-09-21, his word: "Optimize"). MEASURED: one real pass took 15 s
    # of every 60, and ~12 s of it was here -- three identities x three
    # databases = NINE covenant_client.py subprocesses, every minute, for ever.
    # What they check is whether an identity's balance AGREES across the three
    # ledgers. A divergence does not heal itself and does not appear between one
    # minute and the next: nothing auto-acts on it, it is logged for a person.
    # So it runs every BALANCE_EVERY rounds instead of every round, and always
    # on a manual `--once`, so a person checking by hand still gets the answer.
    # THE COST, STATED: detection latency for a ledger divergence goes from
    # under a minute to under fifteen. The gain is 20% of this machine's
    # wall clock handed back to the node it is supposed to be watching.
    _bal_due = strict or BALANCE_EVERY <= 1 or (_self_eval.get("round", 0) % BALANCE_EVERY == 0)
    if _bal_due and all(os.path.exists(os.path.join(HERE, n["db"])) for n in NODES) and \
            os.path.exists(os.path.join(HERE, "nodeA_prod.db.key")):
        _identities = [("founder", "nodeA_prod.db.key")] + [
            (f"node{n['id']}", n["key"]) for n in NODES if n["id"] != "A"]
        for who in set(_push_gate.forks) - {w for w, _key in _identities}:      # no longer checked: nothing could end it
            _push_gate.forks.pop(who)
        for who, keyfile in _identities:
            if not os.path.exists(os.path.join(HERE, keyfile)):
                continue
            # Every database, not a hardcoded pair. With three nodes a
            # pairwise A-vs-B check would leave C's ledger cross-checked by
            # nothing -- a silent coverage gap of exactly the kind this
            # function exists to catch.
            reads = {n["id"]: balance(n["db"], keyfile) for n in NODES}
            got = {k: v for k, v in reads.items() if v is not None}
            missing = sorted(k for k in reads if k not in got)
            if len(got) < 2:
                log("INFO", f"balance read for {who} unavailable on "
                            f"{missing or 'all'} -- fewer than two databases "
                            f"readable, skipped, not an alert")
                continue
            if missing:
                log("INFO", f"balance for {who} not readable on {missing}; "
                            f"comparing {sorted(got)}")
            lo, hi = min(got.values()), max(got.values())
            if hi - lo > 1e-9:
                detail = ", ".join(f"node{k}_prod.db says {v}"
                                   for k, v in sorted(got.items()))
                _push_gate.forks[who] = (
                    f"FORK: {who} balance disagrees across databases -- "
                    f"{detail}. Tip equality is not state equality; do not "
                    f"transact.")
            else:
                _push_gate.forks.pop(who, None)
                log("INFO", f"{who} balance agrees across "
                            f"{len(got)} dbs ({'/'.join(sorted(got))}): {lo}")

    alerts.extend(_push_gate.forks.values())   # a fork stands until a later check of that identity finds agreement

    # P12: full amplitude the first time and on any change, a roll-up every
    # ROLL_UP_EVERY rounds, and a CLEARED line when a condition goes away.
    # `alerts` is returned unchanged -- --once and every caller still sees them
    # all; only what reaches the LOG is adapted.
    live = set()
    for a in alerts:
        key = f"alert:{a[:80]}"
        live.add(key)
        rendered = _adapt_alert.observe(key, a)
        if rendered:
            log("ALERT", rendered)
    # A367: what reaches his phone is a held-down state change, not a log line. ONLY THE DAEMON FEEDS IT (2026-12-24):
    # test_watchdog_outage.py calls one_pass() twelve times, and the nightly runs it in this tree, so 16 nights since
    # 11-02 a test put an alert on his real line. _self_eval_tell has had the same fence since 2026-09-27.
    _msgs = []
    if _self_eval.get("persist", False):
        _msgs = _push_gate.observe(alerts, standing, _unmeasured_in(c_infos))
    _cfg = push_config()
    _on = bool(_cfg.get("direct_line") or PUSH_URL)
    for _m in _msgs:
        _done = deliver([_m], _cfg) if _on else []
        # "refused" is an answer too: the line's own screen, which would refuse the same words every round.
        _heard = any(action in ("sent", "refused") for _, action, _ in _done)
        if not _heard:
            _push_gate.take_back(_m)
        for channel, action, detail in _done:
            if action == "sent":
                _adapt_info._state.pop("push " + channel, None)
                continue
            if action == "rate-limited" and _push_state["clipped"]:
                continue
            if action == "rate-limited":
                _push_state["clipped"] = True
            _line = _adapt_info.observe("push " + channel, f"alert push via {channel}: {action} ({detail}) -- "
                                        + ("logged only" if _heard else "said again next round"))
            if _line:
                log("INFO", _line)
    if _self_eval.get("persist", False):
        _push_gate.save()       # after the messages: a stop in between costs a repeat, never a message
    if not _on:
        if not _push_state["announced"]:
            _push_state["announced"] = True
            log("INFO", "alert push is off (ops/alert_push.json direct_line, or "
                        "COVENANT_ALERT_PUSH_URL, sends condition starts and clears to a phone)")
    for cleared in _adapt_alert.sweep(live):
        log("INFO", cleared)
    if not alerts:
        rendered = _adapt_info.observe("summary", "all checks passed")
        if rendered:
            log("INFO", rendered)
    else:
        _adapt_info._state.pop("summary", None)

    # SELF-EVALUATION: every SELF_EVAL_EVERY rounds, one verdict block from
    # this pass's own readings -- see the section above one_pass for the
    # boundary. Logged unconditionally (it is at most hourly, and a verdict
    # that Adaptation could mute would defeat the ledger's purpose).
    _self_eval["round"] += 1
    _self_eval_persist()          # before the write, so a kill between the two
                                  # costs a block, never a repeated one
    if SELF_EVAL_EVERY > 0 and _self_eval["round"] % SELF_EVAL_EVERY == 0:
        block, overall = self_evaluation(
            states, dict(_topo_prev), _student_state(),
            list(s_alerts), list(alerts),
            time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            round_no=_self_eval["round"], rate_limited=rate_limited,
            offline=offline_readings())
        if _self_eval_write(block):
            log("INFO", f"self-evaluation: {overall} "
                        f"(round {_self_eval['round']}) -> {SELF_EVAL_PATH}")
        if _self_eval_tell(block, overall, _self_eval["round"]):
            log("INFO", f"self-evaluation: said on the direct line "
                        f"(overall {overall})")
        _dl = _daily_launch()
        if _dl:
            log("INFO", f"self-evaluation: {_dl}")
    # THE DESK (A339, 2026-10-13, his words: "put it in a notepad and make that pop up"). When the phone has
    # not collected a message for 30 min, covenant_desk opens it in Notepad on this screen, once per new
    # message. The daemon only (persist): a suite that imports the watchdog never opens a window on his
    # screen. A fault here is logged and never stops a round.
    # A341b: Tetsu's model server answering with no record is taken back when it is provably the keeper's own
    # (covenant_model.adopt: its binary, its weights; starts and stops nothing). Daemon only, every 10 rounds.
    if _self_eval["persist"] and _self_eval["round"] % 10 == 5:
        try:
            import covenant_model
            _ad = covenant_model.adopt()
            if _ad[0]:
                log("INFO", "model: " + _ad[1])
        except Exception as e:  # noqa: BLE001
            log("WARN", f"model adopt: {type(e).__name__}: {e}")
    if _self_eval["persist"] and _self_eval["round"] % 10 == 0:
        try:
            import covenant_desk
            _desk = covenant_desk.notice()   # A517 (his words 2026-12-02): writes the file, opens no window
            if _desk.get("written"):
                log("INFO", f"desk: the phone has not collected {_desk['stuck']} message(s); "
                            f"wrote {covenant_desk.DESK_FILE}"
                            + (" and opened it in Notepad" if _desk.get("opened") else " (no pop-up, A517)"))
        except Exception as e:  # noqa: BLE001
            log("WARN", f"desk: {type(e).__name__}: {e}")
    return alerts


def _port_listening(port, host="127.0.0.1"):
    import socket
    try:
        with socket.create_connection((host, port), timeout=2):
            return True
    except OSError:
        return False


def _tend_may_act():
    """A370 (2026-10-18): (ok, why). ONLY THE DAEMON TENDS, and only in a tree that can relaunch its own nodes.

    On 2026-10-15 at 01:11:56 one process in worktree wf_50df637b-e4d-1 started six seal services, which ran for
    three days, all LISTENING on 127.0.0.1:8433 beside the real one. Python's HTTPServer sets SO_REUSEADDR, which
    on Windows lets a second bind share the port instead of failing. Six is exactly the number of passes in
    test_watchdog_outage.py that are not a total outage, and that suite stubs health and start_node but not the
    tends. The worktree had no .venv, so the launch fell back to the main venv's python.exe: the strays' launcher.

    This is A244's shape again. A244 fenced the highway, the remedy that acted THAT time, from these same suites,
    and left the other remedies in one_pass open. The fence is now on the class: a remedy that starts a process
    or signs with the node key acts only from the daemon (_self_eval["persist"], set only by main()'s loop, as
    for the direct line) and only where highway_may_act() holds. Tests that pass spawn= or signer= are not
    affected; they never reach the real launch."""
    if not _self_eval.get("persist", False):
        return False, "outside the daemon (a test, an import or --once): only the daemon starts services (A370)"
    if not highway_may_act():
        return False, ("this tree cannot relaunch its own nodes (a staged copy, a worktree or a fresh clone): "
                       "it starts nothing (A370, as A244 for the highway)")
    return True, ""


def tend_seal_service(spawn=None):
    """Start the Sentinel-Witness seal service if nothing listens on 8433.
    The Startup-folder copy needed administrator hands; this guard runs every
    two minutes under the scheduler regardless, so it is the layer that makes
    the service survive a reboot. Returns 'up', 'started', 'not started: ...'
    (A370) or 'failed: ...'."""
    if _port_listening(8433):
        return "up"
    try:
        if spawn is None:
            ok, why = _tend_may_act()
            if not ok:
                return "not started: " + why
            pyw = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")
            if not os.path.exists(pyw):
                pyw = sys.executable
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
            subprocess.Popen([pyw, os.path.join(HERE, "ops", "hidden_task.py"),
                              "sentinel_witness/seal_service.py"], cwd=HERE, creationflags=flags)
        else:
            spawn()
        return "started"
    except Exception as e:                                   # noqa: BLE001
        return "failed: %s: %s" % (type(e).__name__, e)


_EARN_START = {"at": None, "wait": 0, "files": None, "said": ""}      # A637: the last start that is not yet seen listening
EARN_WAIT_FIRST_S, EARN_WAIT_MAX_S = 300, 24 * 3600


def _earn_files():
    """What a start depends on. A change in either is a reason to try again at once."""
    out = []
    for p in ("covenant_earn.py", os.path.join("ops", "earn_grant.json")):
        try:
            st = os.stat(os.path.join(HERE, p))
            out.append((st.st_mtime_ns, st.st_size))
        except OSError:
            out.append(None)
    return out


def tend_earn_service(spawn=None, port=None, now=None):
    """A222 (2026-09-25, his words: "everything we do must be designed to run
    independently"). Start covenant_earn's server when HIS GRANT EXISTS and
    nothing listens on its port; without the grant there is nothing to sell
    and no port is opened. Same launcher as the seal service (pythonw through
    ops/hidden_task.py, no window), so it survives a reboot and a crash on the
    guard's two-minute cadence. Returns 'no grant', 'up', 'started' or
    'failed: ...'.

    A637 (2026-12-27): the operator's pause outranks this function, and a start that never comes to listen is not
    repeated at once. The service was paused on 2026-12-16; the gate also refused every offer, so each start judged
    all of them and exited, and this function started it again on the next pass, thousands of times. Now it also
    returns 'paused: ...' (an unread switch counts as paused) and 'waiting: ...' (5 minutes, doubling to a day;
    a changed covenant_earn.py or grant ends the wait)."""
    grant_path = os.path.join(HERE, "ops", "earn_grant.json")
    if not os.path.exists(grant_path):
        return "no grant"
    try:
        import covenant_pause
        is_paused, why = covenant_pause.paused("earn")
    except Exception as e:                                   # noqa: BLE001
        is_paused, why = True, "the pause switch could not be read (%s)" % type(e).__name__
    if is_paused:
        return "paused: " + (why or "by the operator")
    if port is None:
        try:
            import covenant_earn
            port = covenant_earn.DEFAULT_PORT
        except Exception:                                    # noqa: BLE001
            port = 5090
    if _port_listening(port):
        _EARN_START.update(at=None, wait=0, files=None)
        return "up"
    now = time.monotonic() if now is None else now
    files = _earn_files()
    if _EARN_START["at"] is not None and files == _EARN_START["files"]:
        left = _EARN_START["at"] + _EARN_START["wait"] - now
        if left > 0:
            return "waiting: %d s, the last start did not come up" % left
        wait = min(_EARN_START["wait"] * 2, EARN_WAIT_MAX_S)
    else:
        wait = EARN_WAIT_FIRST_S
    try:
        if spawn is None:
            ok, why = _tend_may_act()                        # A370
            if not ok:
                return "not started: " + why
        _EARN_START.update(at=now, wait=wait, files=files)
        if spawn is None:
            pyw = os.path.join(HERE, ".venv", "Scripts", "pythonw.exe")
            if not os.path.exists(pyw):
                pyw = sys.executable
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
            subprocess.Popen([pyw, os.path.join(HERE, "ops", "hidden_task.py"),
                              "covenant_earn.py", "--serve"], cwd=HERE, creationflags=flags)
        else:
            spawn()
        return "started"
    except Exception as e:                                   # noqa: BLE001
        return "failed: %s: %s" % (type(e).__name__, e)


# --- the TETSU-plane node (100.96.0.2) + its loopback forwarder --------------
# His "all redundancy ... get it done" (2026-11-03). The laptop joins TETSU's OWN
# headscale (an independent parallel control plane) over a loopback forwarder --
# see ~/.tetsu-plane-node/plane_forward.py and ensure_plane.ps1. A Startup launcher
# brings it back at logon; THIS tend is the unelevated 2-minute self-heal the TETSU
# node-setup session recommended (same shape as hs-own there), the layer that heals
# a mid-session death without an admin scheduled task.
TETSU_PLANE_DIR = os.path.join(os.path.expanduser("~"), ".tetsu-plane-node")
TETSU_PLANE_ENSURE = os.path.join(TETSU_PLANE_DIR, "ensure_plane.ps1")
TETSU_PLANE_PIPE = r"\\.\pipe\tetsu-plane"
TETSU_PLANE_FWD_PORT = 18085
_TAILSCALE_EXE = r"C:\Program Files\Tailscale\tailscale.exe"


def _tetsu_plane_node_running():
    """True if the plane node reports BackendState==Running on its pipe, False if
    it answers but is not Running, None where it cannot be queried (not Windows, no
    tailscale binary, daemon not up). Uses subprocess.run (a read), never Popen."""
    if os.name != "nt" or not os.path.exists(_TAILSCALE_EXE):
        return None
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        p = subprocess.run([_TAILSCALE_EXE, "--socket=" + TETSU_PLANE_PIPE, "status", "--json"],
                           capture_output=True, text=True, timeout=10, creationflags=flags)
        if not (p.stdout or "").strip():
            return None
        import json as _json
        return _json.loads(p.stdout).get("BackendState") == "Running"
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def tend_tetsu_plane(spawn=None):
    """Keep the laptop's TETSU-plane node and its loopback forwarder alive on the
    guard's two-minute cadence. LAPTOP-ONLY: 'no plane node here' where
    ensure_plane.ps1 is absent (phone, Linux, any other host), so it is a clean
    no-op off this machine. Healthy = the forwarder answers on EXACTLY
    127.0.0.1:18085 (a connect to that address, not a bare port scan -- the TETSU
    side's port-only check once read the relay as headscale and never repaired)
    AND the node's BackendState is Running. Repair runs the idempotent
    ensure_plane.ps1 (forwarder + userspace tailscaled + up --unattended),
    windowless, and is fenced by the SAME A370 gate as the other tends (only the
    real daemon, in a tree that can relaunch its nodes). Returns 'up',
    'no plane node here', 'started: ...', 'not started: ...' or 'failed: ...'."""
    if not os.path.exists(TETSU_PLANE_ENSURE):
        return "no plane node here"
    fwd_up = _port_listening(TETSU_PLANE_FWD_PORT, "127.0.0.1")
    node_running = _tetsu_plane_node_running()
    if fwd_up and node_running is True:
        return "up"
    reason = "forwarder down" if not fwd_up else ("node not Running" if node_running is not True else "degraded")
    try:
        if spawn is None:
            ok, why = _tend_may_act()                        # A370
            if not ok:
                return "not started: " + why
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
            subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden",
                              "-ExecutionPolicy", "Bypass", "-File", TETSU_PLANE_ENSURE],
                             cwd=TETSU_PLANE_DIR, creationflags=flags)
        else:
            spawn()
        return "started: " + reason
    except Exception as e:                                   # noqa: BLE001
        return "failed: %s: %s" % (type(e).__name__, e)


def tend_pending(port=5000, http=None, signer=None):
    """Mine whatever is pending on node A. The trader mines its own seals; the
    seal service's and any other sender's waited for the next trader cycle,
    and a node restart discards them (A53). Operator-signed with the node key,
    exactly as covenant_trader.seal_decision and covenant_client.cmd_mine do.
    Returns a one-line result; never raises."""
    if signer is None:                                       # A370: the real path signs with the node key
        ok, why = _tend_may_act()
        if not ok:
            return "not mined: " + why
    try:
        import json as _json
        import urllib.request
        if http is None:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=8) as r:
                h = _json.loads(r.read().decode())
        else:
            h = http("GET", port, "/health", None)[1]
        pending = int(h.get("pending_transactions", 0))
        if pending <= 0:
            return "nothing pending"
        if signer is None:
            import covenant_client as cc
            import covenant_unified_v8 as cov
            import covenant_trader as T
            cfg = T.load_config()
            keypath = os.path.join(HERE, cfg.get("node_key", "covenant_A.db.key"))
            sk, pem = cc.load_key(keypath), cc.pub_of_key(keypath)
            hdrs = cov.sign_operator_request(sk, pem, "POST", "/mine", b"{}")
            st, resp = cc.http("POST", port, "/mine", {}, headers=hdrs, timeout=310)
        else:
            st, resp = signer(pending)
        return "mined %d pending -> HTTP %s %s" % (pending, st, _json.dumps(resp)[:80])
    except Exception as e:                                   # noqa: BLE001
        return "mine failed: %s: %s" % (type(e).__name__, str(e)[:80])


def _twins_to_evict(rows, my_pid, my_ppid):
    """ONE TREE, ONE WATCHDOG (A160). Pure: which of `rows` to stop.

    `rows` are (pid, started_iso) for every python process whose command line
    names THIS file by absolute path -- including this process and the venv
    stub that launched it. Evict every row that started STRICTLY BEFORE this
    process did, never this process or its parent, and nothing at all when this
    process is not in the rows (a measurement that cannot see the measurer is
    not trusted to act).

    Same tick (A437, 2026-11-16): the LOWER pid stops the higher and survives.
    Until A437 a tie was left alone ENTIRELY -- two twins each evicting the
    other would leave NOTHING running, the outage the guard takes three to five
    minutes to notice. But sparing every tie meant two watchdogs started in the
    same second by racing launchers BOTH survived and persisted, because this
    function's caller (_evict_twins) ran only at daemon start and so never came
    back to cull them. A pid tiebreak is deterministic and one-sided: of a
    same-tick pair exactly one sees the other as a victim (its own pid is the
    lower, the twin's is higher), so one is stopped and one survives -- never
    both (the persistent duplicate A437 closes) and never neither (the outage
    the old rule guarded, since two equal pids cannot exist).

    Why the newer one wins: a watchdog is only ever started by a restarter that
    has just stopped the old one, by the OS guard after finding none alive, or
    by an operator's launcher that first counted none -- so a live older twin
    is always the leftover of a race between two of those, and it is the one
    running older code. Measured 2026-09-20: two restarters one second apart
    left two watchdogs alive, both resumed at the same round, both wrote
    round 4020 to ops/SELF_EVAL.md, and their probes pushed the nodes into
    rate-limit rejections (429) that read as anomaly spikes."""
    mine = [t for p, t in rows if p == my_pid]
    if not mine:
        return []
    my_t = mine[0]
    return sorted(p for p, t in rows
                  if p not in (my_pid, my_ppid)
                  and (t < my_t or (t == my_t and p > my_pid)))


def _twin_rows_posix(me, proc="/proc"):
    """A492: the Linux measurement for _twins_to_evict -- (pid, started_iso) for
    every python process whose command line names `me`, read from /proc.

    Start time is /proc/PID/stat field 22 (clock ticks after boot) plus btime
    from /proc/stat, written with a fixed-width UTC format so the string order
    _twins_to_evict compares is the time order (an isoformat() that drops a
    zero microsecond would not be fixed-width). Ticks are 1/100 s on Linux,
    coarser than Windows' CreationDate, so a same-tick pair is likelier here;
    A437's pid tiebreak is what settles it. `proc` is for the tests."""
    with open(os.path.join(proc, "stat"), encoding="ascii") as fh:
        btime = next(int(l.split()[1]) for l in fh if l.startswith("btime "))
    hz = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
    target = me.encode()
    rows = []
    for name in os.listdir(proc):
        if not name.isdigit():
            continue
        try:
            with open(os.path.join(proc, name, "cmdline"), "rb") as fh:
                argv = fh.read().split(b"\0")
            if not argv or b"python" not in os.path.basename(argv[0]).lower() or target not in argv:
                continue
            with open(os.path.join(proc, name, "stat"), encoding="ascii", errors="replace") as fh:
                after_comm = fh.read().rsplit(")", 1)[1].split()   # comm may hold spaces or ')'
            ticks = int(after_comm[19])                             # field 22 overall
        except (OSError, ValueError, IndexError):
            continue                                                # gone, or not ours to read
        t = datetime.fromtimestamp(btime + ticks / hz, tz=timezone.utc)
        rows.append((int(name), t.strftime("%Y-%m-%dT%H:%M:%S.%fZ")))
    return rows


def _evict_twins():
    """Daemon only: at startup AND once per round (A437). Measures, decides with
    _twins_to_evict, stops. Never raises: a failed check costs one possible
    duplicate, never the watchdog. Running it every round (not only at start) is
    what lets the surviving watchdog cull a same-tick twin that neither start's
    scan could see because the twin had not yet appeared -- the one case the
    pid tiebreak alone cannot reach, since the sparing happened at start."""
    import subprocess
    me = os.path.join(HERE, "covenant_watchdog.py")
    if os.name != "nt":
        # A492: the PowerShell below does not exist off Windows; until then the
        # check logged "unavailable" and a twin on Linux was never stopped.
        try:
            rows = _twin_rows_posix(me)
        except Exception as e:                                   # noqa: BLE001
            log("INFO", "twin check unavailable: %s: %s" % (type(e).__name__, str(e)[:120]))
            return
        victims = _twins_to_evict(rows, os.getpid(), os.getppid())
        if not victims:
            return
        stopped = []
        for v in victims:
            try:
                os.kill(v, signal.SIGTERM)    # no handler in the watchdog: TERM ends it
                stopped.append(v)
            except OSError as e:
                log("INFO", "could not stop twin watchdog %s: %s: %s" % (v, type(e).__name__, str(e)[:120]))
        if stopped:
            log("WARN", "another watchdog of this tree was running (pid %s) -- "
                        "stopped it: one tree, one watchdog (A160/A437)"
                        % ", ".join(str(v) for v in stopped))
        return
    if any(ch in me for ch in "*?[]'`"):
        log("INFO", "twin check skipped: %r cannot be a PowerShell -like pattern" % me)
        return
    ps = ("Get-CimInstance Win32_Process -Filter \"name like '%python%'\""
          " | Where-Object { $_.CommandLine -like '*" + me + "*' }"
          " | ForEach-Object { '' + $_.ProcessId + ' ' +"
          " $_.CreationDate.ToUniversalTime().ToString('o') }")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=_NOWIN, cwd=HERE,
                           capture_output=True, text=True, timeout=60)
        rows = []
        for line in (p.stdout or "").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[0].isdigit():
                rows.append((int(parts[0]), parts[1]))
    except Exception as e:                                       # noqa: BLE001
        log("INFO", "twin check unavailable: %s: %s" % (type(e).__name__, str(e)[:120]))
        return
    victims = _twins_to_evict(rows, os.getpid(), os.getppid())
    if not victims:
        return
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command",  # windowless (A203)
                        "Stop-Process -Id %s -Force -ErrorAction SilentlyContinue"
                        % ",".join(str(v) for v in victims)],
                       cwd=HERE, capture_output=True, text=True, timeout=60, creationflags=_NOWIN)
        log("WARN", "another watchdog of this tree was running (pid %s) -- "
                    "stopped it: one tree, one watchdog (A160/A437)"
                    % ", ".join(str(v) for v in victims))
    except Exception as e:                                       # noqa: BLE001
        log("INFO", "could not stop twin watchdog %s: %s: %s"
                    % (victims, type(e).__name__, str(e)[:120]))


# ---------------------------------------------------------------- one watchdog --
# A596 (2026-12-24), proposed in A566 and by the laptop audit: AN OS LOCK, HELD FOR LIFE. The twin check above finds
# a second watchdog by its command line, and a process in another logon session shows none (A566), so two could still
# run, each restarting nodes and starting services. An OS lock is seen from every session and drops when its holder
# exits or is killed, so there is nothing stale to clear.
#
# THE LOCK MUST NEVER LEAVE THE TREE WITH NO WATCHDOG. A newcomer leaves only when the lock is held AND the holder's
# own note shows a watchdog at work: its process is alive and it wrote the note within WD_HUNG_S. In every other case
# (the file cannot be opened, the lock module is missing, the holder is gone, hung, or not a watchdog) the newcomer
# runs without the lock, says so, and is where every watchdog stood before this: under the twin check. It tries for
# the lock again each round, and leaves if a working holder has it by then.
#
# WD_HUNG_S was 1,800 s, resting on a longest silence of 1,178 s (2026-12-07..24). On 12-25 a watchdog at work wrote nothing
# for 2,256 s: a repair inside its round ran into its own limit of 1,800 s. For the last minutes of that a newcomer would
# have read it as hung and worked beside it. So it is twice that silence now, and 15 minutes under GAP_HUNG_S of the
# guard, whose newcomer has to find it true. A kill is seen within WD_LOCK_WAIT_S, not after this: the OS drops a dead
# holder's lock, and the wait only covers the moment that takes.
WD_LOCK_WAIT_S = float(os.environ.get("COVENANT_WATCHDOG_LOCK_WAIT", "20"))
WD_HUNG_S = 4500
_single = {"state": "", "fh": None}      # "" (not a daemon) / "held" / "unlocked"


def _single_path():
    return os.path.join(LOGDIR, "watchdog.lock")


def _single_beat():
    """The holder says it is at work, and that watchdog.pid names it. One fixed-width write, so a reader never sees
    half a note. A write that fails costs the note's freshness, never the watchdog."""
    try:
        fh = _single["fh"]
        fh.seek(0)
        fh.write(json.dumps({"pid": os.getpid(), "t": time.strftime("%Y-%m-%dT%H:%M:%S%z")}).ljust(255).encode() + b"\n")
        fh.flush()
    except (OSError, ValueError, AttributeError):
        pass
    path = os.path.join(LOGDIR, "watchdog.pid")
    try:
        with open(path, encoding="utf-8") as fh:
            if fh.read().strip() == str(os.getpid()):
                return
    except OSError:
        pass
    try:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(str(os.getpid()) + "\n")
    except OSError:
        pass


def _holder_works(now=None):
    """(True, who) when the lock's note shows a watchdog at work; (False, why not) otherwise."""
    import covenant_oslock
    n = covenant_oslock.note(_single_path())
    try:
        pid = int(n["pid"])
        age = (time.time() if now is None else now) - datetime.strptime(n["t"], "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except (KeyError, TypeError, ValueError):
        return False, "whoever holds the lock left no readable note"
    if abs(age) > WD_HUNG_S:
        return False, "its holder (pid %d) last wrote %d s ago" % (pid, age)
    try:
        import covenant_watchdog_guard
        if not covenant_watchdog_guard.pid_alive(pid):
            return False, "the holder it names (pid %d) is not running" % pid
    except ImportError:
        pass                                 # no way to ask here; the note's age has answered
    return True, "pid %d, last wrote %d s ago" % (pid, age)


def _single_try():
    """Take the lock now if it is free. True when this process holds it."""
    import covenant_oslock
    fh = covenant_oslock.acquire(_single_path())
    if fh is None:
        return False
    _single.update(state="held", fh=fh)
    _single_beat()
    return True


def claim_single(wait_s=None):
    """Daemon start: ("held", ""), ("unlocked", why) or ("leave", who holds it). Never raises."""
    try:
        end = time.monotonic() + (WD_LOCK_WAIT_S if wait_s is None else wait_s)
        while True:
            if _single_try():
                return "held", ""
            if time.monotonic() >= end:
                break
            time.sleep(0.5)
        works, why = _holder_works()
        if works:
            return "leave", why
    except Exception as e:                                   # noqa: BLE001 -- a broken lock never stops the watchdog
        why = "the lock could not be used (%s: %s)" % (type(e).__name__, str(e)[:120])
    _single.update(state="unlocked", fh=None)
    return "unlocked", why


def _keep_single():
    """Each daemon round: the holder writes its note; one running without the lock tries for it again. Returns False
    when a working watchdog holds it and this one should leave."""
    if _single["state"] == "held":
        _single_beat()
    elif _single["state"] == "unlocked":
        try:
            if _single_try():
                log("INFO", "the single-watchdog lock was free: this process holds it now (A596)")
                return True
            works, who = _holder_works()
            if works:
                log("WARN", "another watchdog of this tree holds the lock and is at work (%s): this one leaves (A596)" % who)
                return False
        except Exception:                                    # noqa: BLE001 -- still broken: keep watching
            pass
    return True


def _daemon_round():
    """One daemon iteration: a health pass, then an A160 re-cull. The cull runs
    EVERY round (A437), not only at startup, so a same-tick twin left alive by a
    start-time race -- one that appeared just after this watchdog's own start
    scan and was then spared by the higher-pid twin's tiebreak -- is stopped
    within one interval instead of persisting. A failed health pass never skips
    the cull: the cull is what keeps 'one tree, one watchdog' true."""
    try:
        one_pass()
    except Exception as e:                                  # noqa: BLE001
        log("ERROR", f"watchdog pass failed: {type(e).__name__}: {e}")
    _keep_logs()
    if not _keep_single():                                  # A596: before the cull, or it would stop the holder
        sys.exit(0)
    _evict_twins()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=int, default=60)
    a = ap.parse_args()
    if a.once:
        sys.exit(1 if one_pass(strict=True) else 0)
    # P16 (2026-08-24). SAY HOW LONG SILENCE IS ALLOWED TO BE.
    #
    # Adaptation (P12) is right, and it has a cost nobody wrote down: the
    # 3,448 redundant ALERTs it removes were noise, but they were also a
    # HEARTBEAT. A flooding watchdog is provably alive; a quiet one is not,
    # and the difference between "quiet because healthy" and "quiet because
    # dead" is invisible in the file.
    #
    # It is not hypothetical. At 2026-08-24T08:03:12Z the previous watchdog
    # process stopped, and the LAST LINE IT EVER WROTE says both nodes are
    # healthy. A monitor that dies silently reports health for ever.
    #
    # The roll-up already guarantees a line every ROLL_UP_EVERY rounds. What
    # was missing is that a reader had no way to know that, so no reader could
    # judge a gap. Now the first line states the contract, and every line
    # carries a UTC timestamp -- so "the last line is N seconds old against a
    # stated floor" is a fact anyone can check, including a script
    # (test_c2_watchdog_live.py's gap_check() is that script, run live).
    #
    # CORRECTED 2026-08-29 (M42's family): this comment used to claim "every
    # line carries the round number". No line ever did -- only the roll-up's
    # "[unchanged, N rounds]" and CLEARED's "after N round(s)" carry counts --
    # and the suite's G3 check now pins that. The claim was not only stale, it
    # was structurally impossible as written: a per-line round number changes
    # every line's TEXT, and Adaptation keys on text, so it would have
    # re-emitted every adapted condition every round and undone P12 -- unless
    # kept out of the observe() key. Gap detection is timestamp-based, on
    # purpose.
    # C3 (2026-08-29): name this process so the guard that heals THIS layer
    # (covenant_watchdog_guard.py, run by the OS scheduler) can tell a dead
    # watchdog from a wedged one. A stale pid file is harmless -- the guard
    # verifies the PID is a live python before believing it; what would not
    # be harmless is a guard with no pid to check spawning a second watchdog
    # beside a slow one, doubling every restart the first might still make.
    # A596: the lock first. A newcomer that leaves writes to its own output only: a line in watchdog.log would read
    # as the running watchdog's heartbeat (the guard reads death from that file), and watchdog.pid must stay its pid.
    verdict, why = claim_single()
    if verdict == "leave":
        print("a watchdog of this tree is already at work (%s): this one leaves (A596)" % why, flush=True)
        sys.exit(0)
    if verdict == "unlocked":
        log("WARN", "running WITHOUT the single-watchdog lock: %s. A second watchdog is stopped only if the twin "
                    "check can see it; the lock is tried again every round (A596)" % why)
    _evict_twins()                                                # A160
    try:
        with open(os.path.join(LOGDIR, "watchdog.pid"), "w",
                  encoding="utf-8", newline="\n") as fh:
            fh.write(str(os.getpid()) + "\n")
    except OSError as e:
        log("INFO", f"could not write watchdog.pid ({e}) -- the guard will "
                    f"treat a long gap as unverifiable and report, not act")
    log("INFO", f"watchdog started, every {a.interval}s, log {LOGFILE}")
    # CORRECTED within the hour, against my own first wording. That said the
    # guarantee was "one line every 30 rounds (~30 min)", which is TRUE and far
    # too loose: the balance check at the end of one_pass logs unconditionally
    # whenever both databases and a key file are present, so in THIS deployment
    # the log is never quiet for more than one round. Stating the weak floor
    # would have taught a reader to tolerate a watchdog that had been dead for
    # 29 minutes. Both numbers, and which one applies, or the line is useless.
    _dbs = all(os.path.exists(os.path.join(HERE, n["db"])) for n in NODES) and \
        os.path.exists(os.path.join(HERE, "nodeA_prod.db.key"))
    log("INFO", f"watchdog source {SELF_SOURCE_SHA12} -- SILENCE CONTRACT: "
                f"guaranteed floor is one line every {ROLL_UP_EVERY} rounds "
                f"(~{ROLL_UP_EVERY * a.interval // 60} min) from the roll-up; "
                + (f"and both databases are present, so the balance check logs "
                   f"EVERY round -- expect a line at least every {a.interval}s."
                   if _dbs else
                   f"the databases are NOT both present, so the roll-up is the "
                   f"only floor -- expect a line at least every "
                   f"{ROLL_UP_EVERY * a.interval // 60} min.")
                + " A LONGER GAP THAN THAT MEANS THIS PROCESS IS DEAD, not "
                  "that all is well.")
    # Daemon only, and only here: --once exits at the branch above without
    # ever reaching this, so a one-shot run neither resumes nor persists.
    _self_eval["persist"] = True
    # The same rule for the highway's one credentialed read (phone_build_failed):
    # only this daemon -- single-threaded -- may make it. The node, which runs
    # sense() on request threads, and every test leave it off.
    try:
        import covenant_highway as _hw_daemon
        _hw_daemon.DAEMON_READS = True
    except Exception:                                    # never fatal
        pass
    _push_gate.load()
    _resumed = _self_eval_resume()
    if _resumed:
        _next = ((_resumed // SELF_EVAL_EVERY) + 1) * SELF_EVAL_EVERY \
            if SELF_EVAL_EVERY > 0 else 0
        log("INFO", f"self-evaluation: resumed at round {_resumed}, next block "
                    f"at round {_next} -- the count now survives the restarts "
                    f"covenant_highway.py schedules and the guard performs")
    while True:
        _daemon_round()
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
