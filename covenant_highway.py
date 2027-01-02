#!/usr/bin/env python3
"""covenant_highway.py -- the mycelial highway: sense, repair, share.

ASKED 2026-09-16: "create a program like tailscale but better and use tailscale
to implement it on both devices ... the start of our mycelial highway for mutual
benefit bots that repair anything overly detrimental, that leaves free will
intact as growing will continue."

WHAT THIS IS, AND WHAT IT IS NOT. It is not a replacement for Tailscale and does
not pretend to be one: Tailscale is the wire -- identity, NAT traversal,
encryption, one flat address space -- and rewriting that would be months spent
arriving back where we already are. What is missing ABOVE the wire is a nervous
system. The devices are connected and do not tell each other what is wrong with
them; nothing that learns a repair on one device can hand it to another. On
2026-09-16 this PC knew the phone was running a build two days old and knew
which build it was holding for it, and never once put the two numbers side by
side. That gap is the whole reason this file exists.

THREE ORGANS
  sense    detectors that MEASURE a condition right now and return numbers.
           A detector that cannot measure returns UNKNOWN -- never OK. (P20's
           rule: unknown is not pass.)
  repair   remedies, each in one of two classes, each either STATELESS or
           carrying an undo that the test actually runs.
  share    a signed report of "this condition, this remedy, measured before and
           after". An offer, never an instruction.

FREE WILL, IN CODE RATHER THAN IN A PARAGRAPH
  1. Two classes only. AUTO_REVERSIBLE may be executed by the engine.
     PROPOSE_ONLY may NEVER be executed by it -- anything that changes a config,
     installs software, touches money, edits a rule, or narrows what a person
     can do is PROPOSE_ONLY by construction, and apply() refuses the class
     itself rather than trusting each remedy to behave.
  2. An operator's explicit choice is untouchable. A125 cost a full sweep to
     find: a fix of mine silently overrode a scope he had chosen. Choices live
     in ops/OPERATOR_CHOICES.json; a remedy whose target is named there refuses
     and says why.
  3. Stateless or undoable. A remedy that changes persistent state with no
     recorded way back is not a repair, it is a decision taken on someone
     else's behalf.
  4. No node may be COMMANDED. A peer's report is data: the receiving node runs
     the detector itself and decides for itself. No remedy is ever run because
     a peer said so -- only because this node measured the condition here.
  5. The phone is asked, never pushed. Android asks the person holding it to
     confirm an install and nothing here routes around that.

LEARNING, AS ONE COUNTER AND NOT A CLAIM. Every application is measured before
and after by the same detector. A remedy that fails to change the measurement
twice is QUARANTINED and stops being offered. That is the whole of the "bot
that learns" -- said small on purpose, because this repository has been burned
by READMEs that promised more than the code did.

USE
  python covenant_highway.py                 # sense only: what is wrong here
  python covenant_highway.py --repair        # apply AUTO_REVERSIBLE remedies
  python covenant_highway.py --report        # the signed offer this node would share
  python covenant_highway.py --ledger        # what has been tried, and whether it worked
LICENCE: public domain.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    import sys as _sys_a204; _sys_a204.path.insert(0, HERE)
    import covenant_quiet; covenant_quiet.install()   # A204: every child of this process is windowless, whatever module spawns it
except Exception:                                    # noqa: BLE001 -- a window is a nuisance, never a reason to stop
    pass
# A203 (2026-09-21, his words: 'We got multiple screens popping up interfering with my screen'):
# every PowerShell this file spawns from the hidden watchdog opened a console window; none may.
_NOWIN = 0x08000000 if os.name == "nt" else 0
sys.path.insert(0, HERE)

LEDGER = os.path.join(HERE, "ops", "highway.jsonl")
CHOICES = os.path.join(HERE, "ops", "OPERATOR_CHOICES.json")
QUARANTINE_AFTER = 2          # two measured failures and a remedy stops being offered
ROW_COOLDOWN_S = 3600         # the same (remedy, condition) is not re-attempted, or re-written, more often

AUTO_REVERSIBLE = "AUTO_REVERSIBLE"
PROPOSE_ONLY = "PROPOSE_ONLY"

# Subjects no remedy may act on by itself, matched against what a remedy says it
# TOUCHES rather than against the class it claims. Money and the machinery that
# decides money; the rules and the seats that judge by them; the phone and
# anything else whose whole point is that a person agreed to it.
NEVER_AUTOMATIC = ("money", "holdings", "wallet", "trader", "venue", "order",
                   "rule", "principle", "judge", "seat", "model", "phone",
                   "consent", "key", "grant",
                   # 'grant' (2026-11-02, NA1/A416): the authority file (ops/*_grant.json) is
                   # never-automatic -- a self-heal remedy could otherwise widen who-may-do-what.
                   # grid / ICS-OT actuation (2026-10-30, covenant_grid_guard.py):
                   # the self-heal engine PROPOSES, never actuates. Bare "trip" is
                   # omitted on purpose -- it is a substring of "strip"; breaker /
                   # relay / actuat already cover a trip, and "load_shed" (not bare
                   # "shed") avoids matching unrelated words.
                   "grid", "breaker", "relay", "feeder", "substation",
                   "setpoint", "load_shed", "actuat", "scada", "intertie")

UNKNOWN = "UNKNOWN"
PRESENT = "PRESENT"
ABSENT = "ABSENT"


# ----------------------------------------------------------------- this machine

MACHINE = os.path.join(HERE, "ops", "machine.json")     # per machine, never tracked (.gitignore)
# The two takeover guards. They are ALARM-only and exist to notice that this tree or its consent record was
# changed by someone who should not have. A profile is a file in that same tree: if it could mark them "not
# applicable", whoever can write one file could silence both alarms without touching a line of code. So a
# profile cannot name them; one that tries is reported, and they are measured anyway.
ALWAYS_APPLIES = ("head_commitment_broken", "consent_chain_broken")


def machine_profile(path=None):
    """What THIS machine is to the highway: {"acts_here", "not_applicable": {detector: why}, "why", "source"}.

    WHY (2026-11-13, his words: "ensure that we can or rather the covenant can operate any machine that it's
    running through"). Every detector and remedy here was written on and for one PC: `node_down` asks 127.0.0.1
    for nodes A, B and C, `sync_task_missing` expects that PC's scheduled tasks, `restart_nodes` relaunches that
    PC's nodes. The same tree now also runs on a second PC that hosts node D only. Measured there with
    `covenant_heal.py --dry-run`: 42 conditions looked at, 9 left to a person, and among them A, B and C "down",
    two "missing" tasks and an "unmanaged" model -- none of them that machine's. A real press there would have
    tried the first PC's remedies on it.

    So a machine that is not the one this was written for says so, in ops/machine.json (see
    ops/machine.example.json):
      - "not_applicable": the detectors that do not describe this machine. sense() reports them ABSENT with
        measured {"applies_here": False, "why": ...} and never enters their function.
      - "acts_here": whether the highway may REPAIR on this machine. False -> run_once() senses and reports and
        starts no remedy, exactly as a paused highway does. It is not the pause: a pause is somebody's choice and
        can be lifted; this is a fact about the machine.

    NO FILE -> the machine this was written for: everything applies and the highway acts. Nothing changes there.
    THE TAKEOVER GUARDS CANNOT BE NAMED (ALWAYS_APPLIES): a profile that lists one has that name dropped and
    returned under "refused", run_once() raises it as an alert, and the guard is measured as on any machine.

    A FILE THAT CANNOT BE READ, or whose shape is wrong -> every detector applies and NOTHING ACTS. The file exists
    to say "not here"; a broken one must never be read as "here". For the same reason a readable file that does
    not say "acts_here": true does not act.

    The profile is APPLIED ONLY WHERE A CALLER PASSES IT (the heal button, the watchdog's round, --repair).
    sense() and run_once() called without it behave as they always have, so a test suite gives the same answer
    on every machine.
    [A464, 2026-11-21: two callers were missed by that sentence. report() and ingest() are what a node says to and
    takes from the mesh, their only callers are the two /hwy routes, and neither passed a profile; on the second
    PC the report named 9 conditions PRESENT where 2 were. Those two now read this function themselves when no
    profile is handed in. sense() and run_once() are unchanged: they still apply one only when given it.]"""
    path = path or os.environ.get("COVENANT_MACHINE_PROFILE") or MACHINE
    home = {"acts_here": True, "not_applicable": {}, "why": "", "source": "none", "refused": [], "sha": ""}
    sha = ""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        sha = hashlib.sha256(raw).hexdigest()[:12]     # said on every pass, so a changed profile shows as changed
        data = json.loads(raw.decode("utf-8"))
    except FileNotFoundError:
        return home
    except (OSError, ValueError, RecursionError):      # RecursionError: JSON nested thousands deep (A465's outside read)
        return {"acts_here": False, "not_applicable": {}, "source": "unreadable", "refused": [], "sha": sha,
                "why": "ops/machine.json could not be read, so nothing is repaired here until it can"}
    na = data.get("not_applicable") if isinstance(data, dict) else None
    if isinstance(na, list) and all(isinstance(n, str) for n in na):
        na = {n: "this machine's profile says it does not apply here" for n in na}
    if not isinstance(data, dict) or not isinstance(na, (dict, type(None))) \
            or not all(isinstance(k, str) and isinstance(v, str) for k, v in (na or {}).items()):
        return {"acts_here": False, "not_applicable": {}, "source": "unreadable", "refused": [], "sha": sha,
                "why": "ops/machine.json is not in the shape of ops/machine.example.json, so nothing is repaired "
                       "here until it is"}
    na = dict(na or {})
    refused = sorted(n for n in na if n in ALWAYS_APPLIES)      # a takeover guard applies on every machine
    for n in refused:
        del na[n]
    out = {"acts_here": data.get("acts_here") is True, "not_applicable": na, "source": "file", "refused": refused,
           "sha": sha,
           "why": str(data.get("why") or "this machine's profile says the highway does not repair here")[:300]}
    # A465 (2026-11-21): the node(s) THIS machine hosts, as {id: loopback port}. A machine whose profile marks
    # node_down as not applying is given an empty health by sense(), so the mesh checks read UNKNOWN there for every
    # reader but the one caller that handed the health in by hand. A port on this machine and nothing else: a
    # profile is a file anyone who can write the tree can write, and it must not be able to send the highway's GET
    # anywhere. A wrong shape is the whole file's wrong shape -- nothing hidden, nothing repaired -- like any other.
    # The key is returned only when the file gives it, so the home profile and every older file read as before.
    own = data.get("own_nodes")
    if own is not None:
        if not _own_nodes_ok(own):
            return {"acts_here": False, "not_applicable": {}, "source": "unreadable", "refused": [], "sha": sha,
                    "why": "ops/machine.json names own_nodes in a shape that is not {id: loopback port}, so nothing "
                           "is repaired here until it is"}
        if own:
            out["own_nodes"] = dict(own)
    return out


OWN_NODES_MAX = 8


def _own_nodes_ok(own):
    """{id: port}: at most OWN_NODES_MAX entries, an id of 1 to 16 letters, digits, - or _, a port that is an int
    (not a bool, not text) from 1 to 65535."""
    import re
    if not isinstance(own, dict) or len(own) > OWN_NODES_MAX:
        return False
    for node, port in own.items():
        if not isinstance(node, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,16}", node):
            return False
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            return False
    return True


# ----------------------------------------------------------------- sensing

def _get(url, timeout=6):
    """The JSON at `url`, retrying ONCE on a 429.

    A115, and I had to re-learn it the expensive way: a node that rate-limits
    is answering. Asking it three times in a second and calling the refusal
    "down" is a false positive that reaches for a restart of a healthy mesh.
    """
    for attempt in (0, 1):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:
                time.sleep(1.5)
                continue
            raise


def _nodes():
    import covenant_watchdog as W          # one source of truth for the node table
    return W.NODES


def _health():
    """{id: health dict, or {"http": code} when it answered with an error, or None}.

    THREE ANSWERS, NOT TWO. This returned None for every failure, so a node
    that replied "429, you are asking too often" was indistinguishable from a
    node whose socket is dead -- and at 11:22 today that cost a real
    restart_nodes call against a mesh where all three were healthy. It was
    rolling_restart.py that caught it, not me: "node A ALIVE but rate-limiting
    (429) -- asked too often, not down", and it restarted nothing. The tool
    written in September knew A115; the detector I wrote this morning did not.
    """
    out = {}
    for n in _nodes():
        try:
            out[n["id"]] = _get("http://127.0.0.1:%d/health" % n["port"])
        except urllib.error.HTTPError as e:
            out[n["id"]] = {"http": e.code}          # it ANSWERED. Not down.
        except (urllib.error.URLError, OSError, ValueError, TimeoutError):
            out[n["id"]] = None                      # no answer at all
    return out



OWN_HEALTH_TIMEOUT_S = 3.0        # per socket operation
OWN_HEALTH_BUDGET_S = 10.0        # for every own node together, in one sensing
OWN_HEALTH_MAX = 1 << 20          # bytes of one answer


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A 3xx from this machine's own port is an answer with an error. It is never followed."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _get_own(url, timeout=OWN_HEALTH_TIMEOUT_S, deadline=None):
    """The JSON at one of this machine's own ports, for _own_health and nothing else.

    NOT the shared _get, on purpose (an outside read of A465's first form, 2026-11-21). The port comes from a
    file, and whatever listens there is not proven to be the node. Read through _get, a process on that port could
    answer `302 Location: http://elsewhere/` and the highway would follow it off this machine; a proxy set in the
    environment would be obeyed; the answer was read to its end whatever its size; and one that trickled a byte
    at a time never timed out. So: no proxy, no redirect followed (it raises HTTPError, "it answered"), at most
    OWN_HEALTH_MAX bytes, and done by `deadline` however slowly the bytes come. No retry on 429: that is an
    answer too, and the next sensing asks again."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    chunks, size = [], 0
    with opener.open(url, timeout=timeout) as r:
        while True:
            if deadline is not None and time.time() > deadline:
                raise TimeoutError("own node health: not finished inside this sensing's budget")
            part = r.read1(65536)
            if not part:
                break
            size += len(part)
            if size > OWN_HEALTH_MAX:
                raise ValueError("own node health: larger than %d bytes" % OWN_HEALTH_MAX)
            chunks.append(part)
    return json.loads(b"".join(chunks).decode("utf-8") or "{}")


def _own_health(machine):
    """{id: health} for the node(s) a machine's profile names as its own (A465), with _health()'s three answers:
    a dict, {"http": code} for one that answered with an error, None for no answer. {} when none is named.
    Only ever asks 127.0.0.1 -- machine_profile() admits a port and nothing else. Whatever answers there must be
    an object, and if it names a node it must name THIS one: another node's health, or anything that is not a
    health, is no answer from the node the file names (a port is a number in a file; it can be the wrong one)."""
    out = {}
    deadline = time.time() + OWN_HEALTH_BUDGET_S          # for all own nodes together: a stalled port costs the rest
    for node, port in sorted(((machine or {}).get("own_nodes") or {}).items()):
        if time.time() >= deadline:
            out[node] = None                              # not asked: the budget of this sensing is spent
            continue
        try:
            got = _get_own("http://127.0.0.1:%d/health" % port, deadline=deadline)
            named = got.get("node_id") if isinstance(got, dict) else None
            out[node] = got if isinstance(got, dict) and named in (None, node) else None
        except urllib.error.HTTPError as e:
            out[node] = {"http": e.code}
        except (urllib.error.URLError, OSError, ValueError, TimeoutError):
            out[node] = None
    return out


def detect_node_down(health=None):
    """A node whose socket does not answer. NOT one that refused to repeat itself."""
    h = _health() if health is None else health
    down = sorted([k for k, v in h.items() if v is None])
    limited = sorted([k for k, v in h.items() if isinstance(v, dict) and "http" in v])
    m = {"down": down, "answered_with_error": limited, "asked": sorted(h)}
    if down:
        return {"state": PRESENT, "measured": m}
    if limited:
        # Alive, and this pass could not read them. Unknown is not a finding,
        # and it is certainly not grounds for restarting anything.
        return {"state": UNKNOWN, "measured": m}
    return {"state": ABSENT, "measured": m}


def detect_source_drift(health=None):
    """LOCAL nodes running bytes other than the ones on disk.

    DELIBERATELY LOCAL, and the boundary is load-bearing. `restart_nodes` is
    paired to this detector, and restarting the three processes on this PC is
    the remedy for exactly this condition and no other. On 2026-09-18 the mesh
    had two sources in it -- the phone on core ddfaaa9f704f, disk and all three
    local nodes on 7b12fe509061 -- and the tempting fix was to widen this
    detector's population until it saw the phone. That would have handed
    restart_nodes a condition it cannot clear: it would restart three healthy
    nodes, measure the split still PRESENT, be graded "did not fix" twice, and
    QUARANTINE ITSELF -- the same way fetch_build did when it was paired with
    app_build_gap (see detect_build_stale_on_pc). A remedy must be graded
    against the condition it can actually clear.

    The mesh-wide split is a real finding and gets its own detector with no
    remedy attached: detect_mesh_source_split.
    """
    import covenant_watchdog as W
    disk = W.disk_source_sha12()
    h = _health() if health is None else health
    live = {k: v.get("source_sha256", "")[:12] for k, v in h.items()
            if isinstance(v, dict) and "http" not in v}
    if disk is None or not live:
        return {"state": UNKNOWN, "measured": {"disk": disk, "live": live}}
    off = sorted([k for k, s in live.items() if s and s != disk])
    # IMPORTS TOO (2026-09-25, his words: "everything we do must be designed to run
    # independently"). A node on the right core but running a module it imported before
    # that module changed (A153) is the same drift, and it waited for a person: measured
    # that evening, three nodes IMPORTS STALE after an edit and nothing here saw it. The
    # node reports imports_sha12 in /health; the disk's is computed the same way.
    try:
        disk_imp = W.disk_imports_sha12()
    except Exception:                                             # noqa: BLE001
        disk_imp = None
    imp = {k: str(v.get("imports_sha12") or "")[:12] for k, v in h.items()
           if isinstance(v, dict) and "http" not in v}
    off_imp = sorted(k for k, s in live.items() if disk_imp and s == disk and imp.get(k) and imp[k] != disk_imp)
    measured = {"disk": disk, "live": live, "drifted": sorted(set(off) | set(off_imp)),
                "imports_disk": disk_imp, "imports_drifted": off_imp}
    if off or off_imp:
        # A295 (2026-10-07): when the nodes drift, when did the OLDEST of them start? restart_nodes is graded on it
        # (RECURRED): a node set that restarted after the remedy started, and drifts again because the disk moved on
        # meanwhile, is a new instance -- the remedy worked. Read only while drifting; a clean pass costs nothing.
        ns = _nodes_started()
        if ns is not None:
            measured["nodes_started"] = ns
    return {"state": PRESENT if (off or off_imp) else ABSENT, "measured": measured}


def _nodes_started():
    """The creation time (epoch) of the OLDEST run_node.py process run by this folder's interpreter, or None."""
    import datetime
    import subprocess
    like = os.path.join(HERE, ".venv").replace("'", "''") + "*run_node.py*"
    ps = ("Get-CimInstance Win32_Process -Filter \"name like '%python%'\" |"
          " Where-Object { $_.CommandLine -like '*" + like + "' } |"
          " ForEach-Object { $_.CreationDate.ToUniversalTime().ToString('o') }")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=_NOWIN,
                           cwd=HERE, capture_output=True, text=True, timeout=60)
        stamps = [x.strip() for x in (p.stdout or "").splitlines() if x.strip()]
        return round(min(datetime.datetime.fromisoformat(s).timestamp() for s in stamps), 1) if stamps else None
    except Exception:                                            # noqa: BLE001
        return None


def detect_mesh_source_split(health=None):
    """A PEER in the mesh reporting bytes other than the ones on disk.

    THE GAP THIS CLOSES (2026-09-18). Node A had been saying "mesh is running
    more than one source: we are 7b12fe509061, peers report ['ddfaaa9f704f']"
    on every self-eval round since at least 05:20, and the highway's own
    source-drift detector answered `drifted: []` the whole time -- correctly,
    because it looks at the three nodes it can restart. So the one organ built
    to notice what is wrong across devices was blind to the only cross-device
    fault present, and the finding sat in a WARN line for two days. Measured,
    not inferred: the phone answered its own P2P port with
    {'v': 'v8.40', 'src': 'ddfaaa9f704f'}, and `git show 13b946a` -- the core
    commit its build names -- hashes to ddfaaa9f704f at 668,276 bytes.

    NO REMEDY IS ATTACHED, on purpose. Nothing on this PC can clear it: the
    fix is a new APK installed on a phone, and Android asks the person holding
    it (free will, rule 5). A detector with no remedy is not a gap -- it is the
    honest shape for a condition whose repair belongs to somebody else. What it
    buys is that the condition is now a NUMBER in sense(), not prose in a
    warning nobody re-reads.

    THE REFERENCE IS THE RUNNING MESH, NOT DISK, and getting that wrong would
    have made this useless. The first draft compared each peer against
    `disk_source_sha12()` -- but a phone can only ever run a RELEASED BUILD,
    and disk moves ahead of every build the moment anyone edits the core. That
    detector would have read PRESENT for ever, including the instant after the
    phone updated perfectly, and an alert whose condition cannot become false
    is one nobody reads (M34). What CAN converge is the mesh agreeing with
    itself, so the reference is the source the local nodes are actually
    running -- the same denominator node A's own A20 warning uses. Disk versus
    the local nodes is a different condition and already has its own detector
    (source_drift) and its own remedy.

    WHAT IT CANNOT SEE: `mesh.by_source` (A20) carries the last source each
    peer reported; the age lives beside it in `heard_s_ago` and is reported
    here, but a peer that has gone silent keeps its last reading for ever, so
    PRESENT means "a peer has reported a different source", never "two sources
    are live right now". It is also blind to any peer that has never answered a
    local node, and to a disagreement between two peers neither of which has
    spoken to this PC.
    """
    h = _health() if health is None else health
    running, peers, ages = {}, {}, {}
    for k, v in h.items():
        if not isinstance(v, dict) or "http" in v:
            continue
        if v.get("source_sha256"):
            running[k] = str(v["source_sha256"])[:12]
        # A465: a health is another process's words. A mesh, a by_source or a heard_s_ago that is not a mapping is
        # read as empty instead of raising (sense() would have turned the raise into UNKNOWN; this says why instead).
        mesh = v.get("mesh") if isinstance(v.get("mesh"), dict) else {}
        by = mesh.get("by_source") if isinstance(mesh.get("by_source"), dict) else {}
        heard = mesh.get("heard_s_ago") if isinstance(mesh.get("heard_s_ago"), dict) else {}
        for src, whos in by.items():
            for who in (whos if isinstance(whos, list) else [whos]):
                peers[str(who)[:64]] = str(src)[:12]
        for who, age in heard.items():
            if isinstance(age, (int, float)):
                who = str(who)[:64]
                ages[who] = min(ages.get(who, age), age)
    ours = sorted(set(running.values()))
    if not ours:
        return {"state": UNKNOWN,
                "measured": {"running": running, "peers": peers,
                             "why": "no local node reported its own source"}}
    if not peers:
        return {"state": UNKNOWN,
                "measured": {"running": running, "peers": peers,
                             "why": "no peer has reported a source to any local node"}}
    off = sorted([w for w, s in peers.items() if s and s not in ours])
    measured = {"running": ours, "peers": peers, "drifted": off,
                "heard_s_ago": {w: ages[w] for w in off if w in ages},
                "note": "no remedy: a peer's bytes are changed on the peer, by its owner"}
    # A465 (2026-11-21): WHO, WHICH SIDE, AND WHAT THE COUNT COUNTS. Added beside the keys above, which keep their
    # exact values. Measured on the second PC that day: "drifted" held 7 names for 3 nodes, because a node reached
    # by two roads is filed under two names and traffic through a relay is filed under the relay's own address
    # with no port; and nothing said which of the two sources is the one on this disk, which is the first thing a
    # person asks. This node keeps no identity per peer, only the name it files it under, so names cannot be
    # folded into nodes here: the unit is SAID instead (rule 4), and the names with no port are listed apart.
    by_source = {}
    for who, src in peers.items():
        if src:
            by_source.setdefault(src, []).append(who)
    by_source = {s: sorted(v) for s, v in sorted(by_source.items())}
    unmapped = sorted(w for w in peers if w.endswith(":?"))
    try:
        import covenant_watchdog as W
        disk = W.disk_source_sha12()
    except Exception:                                            # noqa: BLE001
        disk = None
    ours_is_disk = None if not disk else (len(ours) == 1 and ours[0] == disk)
    said = {None: "the source on disk could not be read", True: "the source on disk",
            False: "not the source on disk (%s)" % disk}[ours_is_disk]
    parts = []
    for src, names in by_source.items():
        n_un = sum(1 for w in names if w in unmapped)
        bit = "%s by %d peer name(s)" % (src, len(names) - n_un)
        if n_un:
            bit += " and %d unmapped sender(s)" % n_un
        parts.append(bit)
    measured.update({
        "by_source": by_source, "unmapped": unmapped, "disk": disk, "ours_is_disk": ours_is_disk,
        "unit": "peer names as this node files them, not nodes: a node reached by two roads is two names",
        "summary": "this machine's node(s) run %s, %s; %s reported: %s. Peer names, not nodes."
                   % (", ".join(ours), said, "two or more sources" if off else "one source", "; ".join(parts))})
    return {"state": PRESENT if off else ABSENT, "measured": measured}


def detect_height_lag(health=None):
    h = _health() if health is None else health
    hs = {k: v.get("chain_height") for k, v in h.items()
          if isinstance(v, dict) and "http" not in v}
    vals = [v for v in hs.values() if isinstance(v, int)]
    if len(vals) < 2:
        return {"state": UNKNOWN, "measured": {"heights": hs}}
    gap = max(vals) - min(vals)
    return {"state": PRESENT if gap > 1 else ABSENT, "measured": {"heights": hs, "gap": gap}}


def detect_app_build_gap(health=None):
    """A phone holding a build older than the one this PC has fetched.

    NOW CARRIES WHETHER THE PHONE ASKED (2026-09-18). The gap alone cannot say
    which end is stuck, and for 46.6 h it did not: build 0.1.552 was fetched
    here at 07:41, the manifest signed cleanly, the phone's signed /checkin
    arrived every ten minutes -- and the PC had no record of a single ask at
    /app/latest, because the node keeps no access log at all (grep across
    logs/ finds 0 for /app/latest AND 0 for `checkin`, while
    ops/phone_checkins.jsonl holds 615 rows). So `last_ask` comes from the
    witness ledger covenant_app_update.note_request writes.

    Read it exactly this way: `never` means NOTHING HAS ASKED SINCE THE LEDGER
    BEGAN (2026-09-18), not that nothing ever asked. An ask recorded `refused`
    means the fault is this PC's signature; no ask at all, with check-ins
    arriving, means the fault is on the phone. Those need opposite fixes, which
    is the whole reason the field is here.
    """
    try:
        import covenant_daily_plan as dp
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, e)}}
    alerts, _infos = dp.build_report()
    ask = {"last_ask": "never (since the witness ledger began)"}
    try:
        import covenant_app_update as AU
        rows = AU.requests_tail(1, route="/app/latest")
        if rows:
            ask = {"last_ask": rows[-1].get("t"), "outcome": rows[-1].get("outcome"),
                   "signer": rows[-1].get("signer"), "detail": rows[-1].get("detail")}
    except Exception as e:                                       # noqa: BLE001
        ask = {"last_ask": "unreadable: %s" % type(e).__name__}
    return {"state": PRESENT if alerts else ABSENT,
            "measured": dict(ask, alerts=alerts)}


def detect_app_install_futile(health=None):
    """The phone takes the whole build and stays on the old one.

    SEPARATE FROM app_build_gap ON PURPOSE, and the separation is the finding.
    "The phone is behind" was true for 46.6 h while the cause changed
    underneath it twice -- first the phone never asked, then it asked and was
    refused at the signature, then (2026-09-18) it asked, was served, and
    downloaded 45 MB every ten minutes without ever installing. One condition
    covering three faults with three different fixes is a condition nobody can
    act on, which is the same lesson detect_build_stale_on_pc was split out for.

    This one is narrow enough to act on: the bytes arrive whole and the version
    does not move. The fix is not on this PC at all -- the installed build
    predates the SecurityException fix, so its installer throws on every
    attempt -- which is exactly why the only remedy paired here is the one that
    needs a person.

    WHAT IT CANNOT SEE: everything the phone does not report. An install that
    succeeded and rolled back looks identical from here to one that never ran,
    and nothing before the witness ledger began (2026-09-18) is visible at all.
    """
    try:
        import covenant_app_update as AU
        f = AU.install_futility()
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, e)}}
    if "could not be measured" in str(f.get("why", "")):
        return {"state": UNKNOWN, "measured": f}
    return {"state": PRESENT if f.get("futile") else ABSENT, "measured": f}


def detect_judge_seat_missing(health=None):
    """The policy seats a judge whose model file is not on disk.

    A151 (2026-09-19). covenant_judge_defer sets `_second = None` when the
    file quorum_policy.json names is absent, and the chain becomes
    single-judge in SILENCE -- no error, no anomaly. Under both_seats the
    verdict reasoning says `sena=ABSENT`, which a reader can see; nothing
    alerts. This is the alert, and it is a detector rather than a change to
    the gate, because the gate was rewired the day this was written and a
    second change to it in one day is one too many. No remedy is paired: a
    missing model is restored by a person or by the nightly distill, never by
    this engine.

    It reads the policy and the filesystem -- the two things that decide
    whether the seat exists -- and nothing else. What it cannot see: a file
    that is present but will not load. That is a different fault with a
    different signature (the seat raises), and pretending to cover it here
    would be the fake-guard shape.

    2026-12-25: that last part was wrong. A seat whose file will not load does
    not raise, it abstains on everything, so a broken file was as silent as a
    missing one. It is read here now, the way the seat reads it. And the gate
    itself changed the same day: the second seat goes on with her last model
    or the newest kept copy, and with neither the first seat's clears wait.
    """
    try:
        import covenant_judge_defer as D
        import covenant_judge_fallback as FB
        pol = D.load_policy()
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, e)}}
    missing = {}
    if pol.get("unread"):                                # A629: both judges must clear until somebody repairs the file
        missing["policy"] = "ops/quorum_policy.json (it is there and cannot be read: %s)" % pol["unread"]
    for seat, p in (("first_student", "fallback_model.json"), ("second_student", pol.get("second_student"))):
        if p:
            p = p if os.path.isabs(p) else os.path.join(HERE, p)
            if not os.path.isfile(p):
                missing[seat] = p
            elif FB.FallbackModel.load(p).n_examples < FB.MIN_EXAMPLES:
                missing[seat] = p + " (it is there and holds no judge that can be read)"
    return {"state": PRESENT if missing else ABSENT,
            "measured": {"missing": missing, "both_seats": bool(pol.get("both_seats")),
                         "note": ("without his file the first judge holds everything; the second goes on with her last "
                                  "model or a kept copy, and with neither the first one's clears wait" if missing
                                  else "every seated judge has its model on disk")}}


def detect_log_bloat(health=None, limit_mb=512):
    """A log file eating the disk. Measured in bytes, not guessed at."""
    big = {}
    d = os.path.join(HERE, "logs")
    try:
        for n in os.listdir(d):
            if not n.endswith(".log"):
                continue
            mb = os.path.getsize(os.path.join(d, n)) / 1048576.0
            if mb >= limit_mb:
                big[n] = round(mb, 1)
    except OSError as e:
        return {"state": UNKNOWN, "measured": {"error": str(e)}}
    return {"state": PRESENT if big else ABSENT, "measured": {"over_%dmb" % limit_mb: big}}


def detect_build_stale_on_pc(health=None, hours=3):
    """This PC has not looked for a newer app build in `hours`.

    3 AND NOT 24 (A630, 2026-12-26). A build that changes only the app, not the core, is found by this look alone. The one of
    2026-12-25 would have waited up to a day although the phone asks every ten minutes. A look is one question to GitHub.

    SEPARATE FROM app_build_gap, and the separation was learned the hard way.
    fetch_build was first paired with app_build_gap -- "the phone is behind" --
    so every time it ran, the phone was still behind afterwards (fetching is
    not installing), the outcome was recorded "did not fix", and the remedy
    quarantined ITSELF after two correct runs. The effectiveness counter was
    working exactly as designed on a pairing that was wrong: a remedy must be
    graded against the condition it can actually clear.
    """
    try:
        import covenant_app_update as AU
        d = AU.latest() or {}
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, e)}}
    if not d:
        return {"state": PRESENT, "measured": {"fetched": None, "why": "no build fetched yet"}}
    # LOOKED, NOT DOWNLOADED (2026-09-26, A231). This read only `fetched`, which changes when a build is
    # DOWNLOADED. A look that found nothing newer ("already have build 2ab1ba5") left it untouched, so the
    # condition stayed PRESENT right after the PC had looked, fetch_build was graded "did not fix" twice
    # for doing its job, and it has been quarantined since 2026-09-23 -- while two newer builds were made
    # and never collected. covenant_app_update.fetch now stamps `checked` on every look.
    stamps = [str(d.get(k)) for k in ("fetched", "checked") if d.get(k)]
    try:
        import datetime
        newest = max(datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").timestamp() for s in stamps)
        age_h = (time.time() - newest) / 3600.0
    except (ValueError, TypeError):
        return {"state": UNKNOWN, "measured": {"fetched": d.get("fetched"), "checked": d.get("checked"),
                                               "why": "unparseable timestamp"}}
    return {"state": PRESENT if age_h > hours else ABSENT,
            "measured": {"fetched": d.get("fetched"), "checked": d.get("checked"), "age_hours": round(age_h, 1),
                         "limit_hours": hours, "have": d.get("sha7")}}


def detect_phone_build_behind_core(health=None):
    """The newest app build predates the core that is on main now.

    THE GAP THIS CLOSES. covenant-phone's workflow triggers on a push to
    covenant-phone -- and the APK it produces is built from a checkout of the
    PUBLIC core at main. So every change to the core leaves the phone's build
    behind it, and nothing ever rebuilds: today's work would have sat here
    forever while the phone auto-updated faithfully to a build made before it.
    A delivery pipeline whose first step nobody triggers is not a pipeline.
    """
    import subprocess
    try:
        import covenant_app_update as AU
        d = AU.latest() or {}
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, e)}}
    if not d.get("built"):
        return {"state": UNKNOWN, "measured": {"why": "no build fetched to compare against"}}
    # WHAT THE PHONE CARRIES, NOT EVERY COMMIT (2026-09-26, A231). The APK ships an allowlist of files
    # (covenant-phone's python_sources.txt) and the build names the core commit it was made from. Measured
    # that day: 31 commits on main since the build's core, 4 of them touching a shipped file -- so every
    # docs or test commit turned this PRESENT (and the PC page's Highway red) for code the phone never runs.
    # With the list and the build's core both readable, the question is exactly "has a shipped file changed
    # since the core this build carries"; with either missing, the old time comparison stands, and says so.
    shipped, core = _phone_shipped_paths(), d.get("core")
    if shipped and core:
        for ref_ in ("origin/main", "HEAD"):
            p = subprocess.run(["git", "rev-list", "%s..%s" % (core, ref_), "--", *shipped], cwd=HERE,
                               capture_output=True, text=True, timeout=60, creationflags=_NOWIN)
            if p.returncode == 0:
                behind = p.stdout.split()
                return {"state": PRESENT if behind else ABSENT,
                        "measured": {"basis": "files the APK ships", "shipped_files": len(shipped),
                                     "build": d.get("sha7"), "build_core": core, "ref": ref_,
                                     "shipped_commits_since": len(behind), "newest": [s[:7] for s in behind[:5]]}}
    ref = "origin/main"
    try:
        p = subprocess.run(["git", "log", "-1", "--format=%cI", ref], cwd=HERE,
                           capture_output=True, text=True, timeout=60, creationflags=_NOWIN)
        if p.returncode != 0:
            ref = "HEAD"
            p = subprocess.run(["git", "log", "-1", "--format=%cI", ref], cwd=HERE,
                               capture_output=True, text=True, timeout=60, creationflags=_NOWIN)
        head = (p.stdout or "").strip()
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, e)}}
    import datetime
    try:
        head_t = datetime.datetime.fromisoformat(head).timestamp()
        built_t = datetime.datetime.strptime(d["built"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.timezone.utc).timestamp()
    except (ValueError, TypeError) as e:
        return {"state": UNKNOWN, "measured": {"head": head, "built": d.get("built"), "error": str(e)}}
    return {"state": PRESENT if head_t > built_t else ABSENT,
            "measured": {"basis": "any commit (no shipped-file list, or no core on the build record)",
                         "core_committed": head, "ref": ref, "build_built": d["built"],
                         "build": d.get("sha7"), "behind_by_min": round((head_t - built_t) / 60.0, 1)}}


def _phone_shipped_paths():
    """The repo-root files the phone APK carries: the names inside the newest APK held here, which is what the phone is
    offered; else covenant-phone's python_sources.txt, read from its clone (COVENANT_PHONE_REPO, else the sibling folder
    covenant-phone). None when neither can be read -- the caller then falls back to comparing against every commit,
    which over-reports rather than under-reports.

    THE APK FIRST (2026-12-24). The clone's working file stood on a branch of 11-11, two modules short of what the app has
    carried since 11-24 and 12-02, so a repair to one of those alone never asked for a build."""
    import zipfile
    try:
        import covenant_app_update as AU
        with zipfile.ZipFile(AU.latest()["path"]) as z:
            names = sorted(n[len("assets/core/"):] for n in z.namelist() if n.startswith("assets/core/") and n[-1] != "/")
        if names:
            return names
    except Exception:                                            # noqa: BLE001 -- no build held, or not an APK: the list
        pass
    for base in (os.environ.get("COVENANT_PHONE_REPO"), os.path.join(os.path.dirname(HERE), "covenant-phone")):
        p = os.path.join(base, "python_sources.txt") if base else None
        if p and os.path.isfile(p):
            try:
                with io.open(p, encoding="utf-8", errors="replace") as fh:
                    names = [ln.strip() for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]
            except OSError:
                continue
            if names:
                return names
    return None


def detect_manifest_stale(health=None):
    """MANIFEST.sha256 no longer describes the tree it claims to.

    WHY IT IS WORTH A DETECTOR. The pre-commit hook rewrites the manifest only
    when IT changed a file, and deliberately not on every commit: verify_bundle
    hashes the WORKING TREE, so on a partial commit that would record a
    manifest describing content the commit does not contain. The consequence is
    that a normal commit leaves the manifest one step behind, the sweep's
    integrity phase reports FAIL, and every run ends "gates BLOCKED" -- which
    is A60's defect at the top of the report: a permanent red teaches its
    reader to skip the line where a real one would appear.
    """
    import subprocess
    try:
        p_ = subprocess.run([sys.executable, os.path.join(HERE, "verify_bundle.py")],
                            cwd=HERE, capture_output=True, text=True, timeout=300, creationflags=_NOWIN)
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, e)}}
    changed = [l.split(None, 1)[1].strip() for l in (p_.stdout or "").splitlines()
               if l.startswith("CHANGED/MISSING")]
    return {"state": PRESENT if p_.returncode != 0 else ABSENT,
            "measured": {"rc": p_.returncode, "changed": changed[:10], "n_changed": len(changed)}}


def held_core_check():
    """(exit code, what it said) from the sync tool's own --check, in process.
    The one seam a suite replaces, so a check drives THIS function rather than
    a mock of a transport this detector no longer uses (A214b)."""
    import contextlib
    import importlib
    import io
    _sync = importlib.import_module("covenant_sync_held_core")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = _sync.main(["--check"])
    return rc, buf.getvalue().strip()


def detect_held_core_drift(health=None, check=None):
    """A held copy of the core claiming the live version with different bytes.

    P18 V3. Re-broken by every core change until someone copies the file, which
    is exactly the class of chore that gets forgotten -- it went red on GitHub
    thirty-seven commits in a row once.
    """
    # A214b (2026-09-21, his word: "Optimize"). MEASURED at 2.20 s, the second
    # largest detector, and nearly all of it was a fresh Python interpreter
    # starting on Windows to run a file-hash comparison. The SAME code path is
    # called in-process here -- main(["--check"]) with its stdout captured, not
    # a reimplementation of the rule, so there is no second version of "is a
    # held copy out of sync" to drift from the first. The exit code it returns
    # is the one the subprocess returned; the verdict is identical.
    try:
        rc, said = (check or held_core_check)()
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, e)}}
    return {"state": PRESENT if rc != 0 else ABSENT,
            "measured": {"rc": rc, "said": said[:200]}}


def _watchdog_like():
    """ONE TREE, ONE WATCHDOG (A160, 2026-09-20): the PowerShell -like pattern
    that names THIS tree's watchdog by ABSOLUTE PATH.

    Every process match in this file used to be the bare filename,
    '*covenant_watchdog.py*'. The sweep stages a copy of this file in a
    temporary directory and test_h1_highway.py's H1j drives the restart remedy
    there with a fixture -- so the staged copy killed the PRODUCTION watchdog
    and started a replacement from the temporary directory, which the sweep
    then deleted. Measured over 2026-09-16..20: 13 of 35 silent watchdog deaths
    fell inside a sweep window, 7 of them in the last ninety seconds of a
    sweep, and the OS guard revived the watchdog 42 times with the nodes
    unwatched for three to twenty minutes each time.

    A staged copy has a different HERE, so with this pattern it can only ever
    count, stop or restart a watchdog of its own tree. The pattern is a glob:
    HERE carries none of PowerShell's wildcard characters on this machine, and
    the assertion below says so out loud if that ever changes rather than
    matching nothing in silence.
    """
    path = os.path.join(HERE, "covenant_watchdog.py")
    bad = [ch for ch in "*?[]'`" if ch in path]
    if bad:
        raise ValueError("this tree's path %r carries %r and cannot be a -like pattern"
                         % (path, "".join(bad)))
    return "*%s*" % path


_wd_imports_cache = {}      # path -> (mtime, size, [names]): a file is parsed again only when it changes


def _local_imports(path):
    """The top-level name of every module PATH imports, wherever the import sits: at the top of the file, inside a
    function (a lazy import), or by a literal name through importlib.import_module / __import__.

    Read with ast, so the word in a comment or a string is not an import. A file that cannot be read or does not
    parse yields [] -- the caller still watches the file itself. NOT SEEN: a name built at run time."""
    import ast
    try:
        st = os.stat(path)
    except OSError:
        return []
    hit = _wd_imports_cache.get(path)
    if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
        return hit[2]
    names = set()
    try:
        tree = ast.parse(io.open(path, encoding="utf-8-sig").read())
    except (OSError, ValueError, SyntaxError):
        tree = None
    for n in (ast.walk(tree) if tree is not None else ()):
        if isinstance(n, ast.Import):
            names.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            names.add(n.module.split(".")[0])
        elif isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant) \
                and isinstance(n.args[0].value, str):
            f = n.func
            if (f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")) in ("import_module", "__import__"):
                names.add(n.args[0].value.split(".")[0])
    out = sorted(names)
    _wd_imports_cache[path] = (st.st_mtime, st.st_size, out)
    return out


def _watchdog_module_files(here=None):
    """covenant_watchdog.py and every module of this tree it can load: its imports, their imports, and so on.

    Read from the source rather than hardcoded, so a new import is covered the
    day it is added and not the day someone remembers this list.

    WIDENED 2026-11-29 (A504). Until then this was one level by regex: the watchdog's file and the covenant_* modules
    named in it (16 files that day). A module imported by one of THOSE -- covenant_gateway_attest, imported inside
    detect_gateway_impostor -- was never listed, so the watchdog ran an older copy of it for six days (see
    detect_watchdog_stale, the third mistake). Now it is the import graph, walked from the watchdog through
    _local_imports: 108 files that day. A module only some untaken branch imports is listed too; touching it costs
    one restart, the harmless direction.

    NOT COVERED: a module imported by a name built at run time, and one found only through a sys.path edit
    (ai_memory_system/memory_store.py is the one known on 2026-11-29). `here` is for a test's fixture tree."""
    here = here or HERE
    src = os.path.join(here, "covenant_watchdog.py")
    files, seen, todo = [src], {"covenant_watchdog"}, [src]
    while todo:
        for name in _local_imports(todo.pop()):
            f = os.path.join(here, name + ".py")
            if name not in seen and os.path.exists(f):
                seen.add(name)
                files.append(f)
                todo.append(f)
    return files


def detect_watchdog_stale(health=None, here=None, started=None):
    """The running watchdog is older than the code it runs.

    TWO MISTAKES ARE BURIED HERE, both mine, both caught by running the thing.

    The first draft imported the watchdog in THIS process and compared that
    module's hash to the file. A fresh import always matches, so it would have
    reported ABSENT every time, including twice today when the running watchdog
    really was stale. A guard that measures itself is the 2026-09-09 fake-guard
    defect, written within the hour of writing that rule down.

    The second was narrower and worse. Comparing only covenant_watchdog.py to
    the process start missed the thing that actually bit: Python caches
    imports, so a watchdog started at 06:44 went on executing the
    covenant_highway it loaded THEN -- through six commits of fixes, still
    pairing fetch_build with a condition fetching cannot clear, re-quarantining
    it every 66 seconds while the corrected file sat on disk. `import X` inside
    the loop re-binds a cached module; it does not re-read the file. So the
    question is not "is the watchdog's own file newer" but "is ANY file this
    process runs newer than the process".

    A THIRD, found 2026-11-29 (A504), is the second one again, one import further out. The answer to that question was
    still a list of one level: the watchdog's file and the covenant_* modules it names. covenant_gateway_attest is
    imported inside detect_gateway_impostor and named nowhere in the watchdog, so it was never on the list. The
    watchdog that started 2026-11-23T11:40:12Z loaded it at its first pass; the file was last written at
    11:47:58Z and committed (A475); the next watchdog start was 2026-11-29T05:23:17Z, when a merge touched the
    watchdog's own file. In between, every gateway_impostor alert carried a fixed 0.05 tolerance and no re-ask,
    which the file on disk had not said since 11:47:58Z: the false hold A475 retired, made again every 15 minutes
    on SMOL's and PHI's pins. (The older copy is inferred from the alerts' wording; it is not on disk.) The list
    is now the import graph -- _watchdog_module_files -- and test_h1_highway.py's H1q2 shows the one-level rule
    missing a lazy import on every run.

    A touched-but-unedited file reads as stale, which is the harmless direction.

    `here` and `started` are a test's: a fixture tree and a process start time, so the comparison and its verdict
    line are driven both ways with no watchdog process to find (A504, H1q2). A live pass gives neither.
    """
    import subprocess
    files = _watchdog_module_files(here)
    try:
        newest, newest_name = max((os.path.getmtime(f), os.path.basename(f)) for f in files)
    except (OSError, ValueError) as e:
        return {"state": UNKNOWN, "measured": {"error": str(e)}}
    running = None
    if started is None:
        try:
            like = _watchdog_like()
        except ValueError as e:
            return {"state": UNKNOWN, "measured": {"error": str(e)}}
        ps = ("Get-CimInstance Win32_Process -Filter \"name like '%python%'\" |"
              " Where-Object { $_.CommandLine -like '" + like + "' } |"
              " ForEach-Object { $_.CreationDate.ToUniversalTime().ToString('o') }")
        try:
            p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=_NOWIN,
                               cwd=HERE, capture_output=True, text=True, timeout=60)
            stamps = [x.strip() for x in (p.stdout or "").splitlines() if x.strip()]
        except Exception as e:                                       # noqa: BLE001
            return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, e)}}
        if not stamps:
            # No watchdog at all is a different condition with a different remedy;
            # this detector does not get to call that "fine".
            return {"state": UNKNOWN, "measured": {"running": 0, "why": "no watchdog process found"}}
        import datetime
        try:
            started = min(datetime.datetime.fromisoformat(s).timestamp() for s in stamps)
        except ValueError as e:
            return {"state": UNKNOWN, "measured": {"stamps": stamps, "error": str(e)}}
        running = len(stamps)
    return {"state": PRESENT if newest > started else ABSENT,
            "measured": {"newest_file": newest_name, "written": round(newest, 1),
                         "process_started": round(started, 1), "running": running,
                         "watched_files": len(files), "stale_by_s": round(newest - started, 1)}}


def detect_sweep_red(health=None):
    """The newest full sweep says FAIL.

    WHY THIS DETECTOR EXISTS. Every other detector here watches a piece of
    INFRASTRUCTURE -- a node, a log, a hash, the watchdog. None of them watches
    the one signal that actually defines "green": the sweep's own verdict. So
    on 2026-09-17 the sweep read FAIL at 11:48 and FAIL again at 12:38 with two
    suites measuring nothing, and nothing in this file noticed, because every
    remedy it owns was correctly reporting healthy. The loop could heal the
    machine and not the thing the machine is for.

    The cause that day was a node that died at boot on an ACL check, which THIS
    FILE ALREADY HAD A REMEDY FOR. It was never told.

    DISCOVERY, NOT A FILENAME LIST (rule 2). The sweep has been written to
    ONE_RUN.txt, ONE_SWEEP.txt and SWEEP_*.txt at different times, and a
    hardcoded list cannot find the artifact added after the list was written --
    which is exactly the artifact a freshness check exists to catch. So every
    *.txt at the top level is filtered by CONTENT: does it carry a verdict line
    and a suite count? That is what makes it a sweep.
    """
    import glob
    import re
    # A VERDICT, NOT THE WORD "RESULT" (2026-09-18). The content filter asked
    # only whether the words `RESULT:` and `suites run` appeared, and took the
    # newest match by mtime. A `covenant_one.py --check` transcript carries both
    # and ends `RESULT: INCOMPLETE` -- no sweep, no tally -- so running the gates
    # for convenience wrote a newer file that this detector then PREFERRED and
    # could not read, and the one detector that watches whether the sweep is
    # green went UNKNOWN while a real ONE_SWEEP.txt sat beside it. Measured the
    # same afternoon, on a file I had just created.
    #
    # So the filter is the verdict regex itself. An artifact that does not state
    # PASS or FAIL is not a sweep result, whatever words it contains, and it is
    # named in `skipped` rather than silently passed over -- a filter that
    # discards without saying so is how this went unnoticed for an hour.
    verdict_re = re.compile(r"^\s*RESULT:\s*(PASS|FAIL)", re.M)
    # A PARTIAL RUN IS NOT THE SWEEP (2026-09-26): `covenant_one.py --only` states it in its header, and
    # its 5-suite FAIL was read here as THE sweep's verdict. Named in `skipped_partial`, never silent.
    partial_re = re.compile(r"^#\s*scope:\s*PARTIAL\b", re.M)
    newest, skipped, partial = None, [], []
    for p in glob.glob(os.path.join(HERE, "*.txt")):
        try:
            with io.open(p, encoding="utf-8", errors="replace") as fh:
                txt = fh.read()
        except OSError:
            continue
        if "suites run" not in txt:
            continue                       # a description, not the measurement
        if not verdict_re.search(txt):
            skipped.append(os.path.basename(p))
            continue                       # e.g. a --check run: INCOMPLETE
        if partial_re.search(txt):
            partial.append(os.path.basename(p))
            continue                       # a --only run: it speaks for its suites, not the sweep
        mt = os.path.getmtime(p)
        if newest is None or mt > newest[0]:
            newest = (mt, p, txt)

    if newest is None:
        return {"state": UNKNOWN,
                "measured": {"why": "no sweep artifact on disk states PASS or FAIL",
                             "skipped_no_verdict": sorted(skipped), "skipped_partial": sorted(partial)}}

    mt, path, txt = newest
    verdict = "UNKNOWN"
    m = re.search(r"^\s*RESULT:\s*(PASS|FAIL)", txt, re.M)
    if m:
        verdict = m.group(1)
    unclean = []
    m = re.search(r"^\s*suites not clean\s+\d+\s*->\s*(.+)$", txt, re.M)
    if m:
        unclean = [s.strip() for s in m.group(1).split(",") if s.strip()]
    failed = None
    m = re.search(r"^\s*checks failed\s+(\d+)", txt, re.M)
    if m:
        failed = int(m.group(1))
    # A573 (2026-12-22): a check run in the folder turns the run red and is not a suite, so "unclean" never named it.
    # Read from the integrity line, which older transcripts also carry.
    m = re.search(r"^\s*folder integrity\s+(.+)$", txt, re.M)
    in_place = re.findall(r"([^\s,=]+)=FAIL", m.group(1)) if m else []

    measured = {"verdict": verdict, "artifact": os.path.basename(path),
                "age_d": round((time.time() - mt) / 86400.0, 2),
                "unclean": unclean, "checks_failed": failed, "in_place_unclean": in_place}
    if partial:
        measured["skipped_partial"] = sorted(partial)

    if verdict == "FAIL":
        # A629 (2026-12-26): what is red goes with the message, by name. One suite was red in every nightly sweep from 12-25 on; his phone
        # said "sweep_red is present", and which suite it was stood only in the transcript.
        # A652: a blocked gate turns the run red as well; with every suite clean, nothing named it.
        gates = re.findall(r"^\s*(G\d+)\s+BLOCKED\b", txt[txt.rfind("suites run"):], re.M)
        red = unclean + in_place + ["gate " + g for g in dict.fromkeys(gates)]
        measured["why"] = ("red: %s%s" % (", ".join(red[:3]), " and %d more" % (len(red) - 3) if len(red) > 3 else "") if red else
                           "red, and no suite is named: read %s" % measured["artifact"])
        return {"state": PRESENT, "measured": measured}
    if verdict == "PASS":
        return {"state": ABSENT, "measured": measured}
    # A sweep whose verdict could not be parsed is not a pass. Rule 9: say so.
    return {"state": UNKNOWN, "measured": measured}


def _git_head(here):
    """The full sha of HEAD in HERE, or None. GIT_* is dropped from the environment (A255: a hook's GIT_DIR)."""
    import subprocess
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        r = subprocess.run(["git", "-C", here, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=20,
                           env=env, creationflags=_NOWIN)
        sha = (r.stdout or "").strip()
        return sha if r.returncode == 0 and len(sha) >= 7 else None
    except Exception:                                            # noqa: BLE001
        return None


def detect_sweep_not_current(health=None, here=None, head=None):
    """The newest full sweep with a verdict measured a DIFFERENT core than the one on disk -- or, since A376, it
    FAILED and commits have landed since it ran.

    A376 (2026-10-19, his words: "The highway's supposed to be repairing itself and it's not. Fix it", then "tetsu
    should of repaired it"). The 2026-10-18 07:32 sweep FAILED on A117.8c (the installed pre-commit hook drifting
    from its tracked source). A373 fixed that the same evening, in a hook file, not the core, so this detector said
    current; sweep_red's only route to a new sweep is A289's (a clean targeted re-run first), and rerun_unclean
    declines a red that named no unclean suite. Each held the other: run_full_sweep was recorded "held" every hour
    from 21:15 to 02:17, and Tetsu's heal runs the same road, so he could not repair it either. A FAILED sweep is not
    the verdict of the tree once commits have landed after it, whichever file they touched. Measured by the
    transcript's own "git HEAD <sha>" line against HEAD now; a transcript without that line, or a tree whose HEAD
    cannot be read, keeps the core-only answer below. A green sweep is not re-run for a non-core landing: the
    daily's sweep measures it, and a 40-minute sweep per commit is not a repair.

    A278 (2026-10-06, his words: "keep expanding the highway"). sweep_red reads the newest transcript's
    verdict and never asks which core it measured. That day the core changed three times (A274, then the
    A273 batch-caller fix), and after each landing the road went on reporting a sweep of code that was no
    longer there -- once a 06:05 FAIL of 74d6d31e9f5d while a38ffcb248a9 ran. Three full sweeps were re-run
    by hand to catch up. G12 (launch_check) already asks "a green sweep of THIS core"; the road did not.

    Same discovery as sweep_red (content, not a filename list): top-level *.txt carrying "suites run" and a
    RESULT: PASS|FAIL line, partial (--only) runs excluded. The core is the transcript's own
    "sha256 <12 hex>" line, compared with the first 12 hex of covenant_unified_v8.py on disk."""
    import glob
    import hashlib
    import re
    here = here or HERE
    verdict_re = re.compile(r"^\s*RESULT:\s*(PASS|FAIL)", re.M)
    partial_re = re.compile(r"^#\s*scope:\s*PARTIAL\b", re.M)
    newest = None
    for p in glob.glob(os.path.join(here, "*.txt")):
        try:
            with io.open(p, encoding="utf-8", errors="replace") as fh:
                txt = fh.read()
        except OSError:
            continue
        if "suites run" not in txt or not verdict_re.search(txt) or partial_re.search(txt):
            continue
        mt = os.path.getmtime(p)
        if newest is None or mt > newest[0]:
            newest = (mt, p, txt)
    if newest is None:
        return {"state": UNKNOWN, "measured": {"why": "no full sweep on disk states PASS or FAIL"}}
    try:
        with open(os.path.join(here, "covenant_unified_v8.py"), "rb") as fh:
            disk = hashlib.sha256(fh.read()).hexdigest()[:12]
    except OSError as e:
        return {"state": UNKNOWN, "measured": {"why": "the core on disk is unreadable: %s" % e}}
    mt, path, txt = newest
    m = re.search(r"sha256 ([0-9a-f]{12})", txt)
    measured = {"artifact": os.path.basename(path), "disk_core": disk,
                "transcript_core": m.group(1) if m else None,
                "age_h": round((time.time() - mt) / 3600.0, 1)}
    if not m:
        measured["why"] = "the transcript names no core"
        return {"state": UNKNOWN, "measured": measured}
    if m.group(1) != disk:
        return {"state": PRESENT, "measured": measured}
    # A376: the core is the same; a FAILED sweep with commits landed after it still does not speak for the tree.
    # ("newest_verdict", never "verdict": run_full_sweep reads a "verdict" key as sweep_red's measurement, A289.)
    v = re.search(r"^\s*RESULT:\s*(PASS|FAIL)", txt, re.M)
    th = re.search(r"^\s*git HEAD\s+([0-9a-f]{7,40})\b", txt, re.M)
    if v and v.group(1) == "FAIL" and th:
        now_head = head if head is not None else _git_head(here)
        if now_head:
            measured.update(newest_verdict="FAIL", transcript_head=th.group(1), head=now_head[:12])
            if not now_head.startswith(th.group(1)) and not th.group(1).startswith(now_head):
                measured["why"] = ("the newest sweep FAILED on %s and the tree has moved to %s since: it no longer "
                                   "speaks for the code on disk" % (th.group(1), now_head[:12]))
                return {"state": PRESENT, "measured": measured}
    return {"state": ABSENT, "measured": measured}


SCHEDULE_EVERY_S = 600      # one scheduler read per 10 min: a PowerShell spawn, and the watchdog passes every minute
SCHEDULE_LATE_S = 3600      # a next run more than an hour in the past is a scheduler that is not firing it
_schedule_cache = {"at": 0.0, "tasks": None}      # and "seen": the tasks with work left that this process has read, and when


def _read_schedule():
    """Read Covenant* task times, missed counts and finite-window evidence, or None on read failure."""
    if os.name != "nt":
        return None
    ps = ("Get-ScheduledTask -TaskName 'Covenant*' -ErrorAction Stop | ForEach-Object { "
          "$i = $_ | Get-ScheduledTaskInfo -ErrorAction Stop; [pscustomobject]@{name=$_.TaskName; state=[string]$_.State; "
          "last=$(if ($i.LastRunTime -and $i.LastRunTime.Year -gt 2000) {([DateTimeOffset]$i.LastRunTime).ToUnixTimeSeconds()} else {$null}); "
          "next=$(if ($i.NextRunTime) {([DateTimeOffset]$i.NextRunTime).ToUnixTimeSeconds()} else {$null}); "
          "missed=$i.NumberOfMissedRuns; result=$i.LastTaskResult; enabled=$_.Settings.Enabled; "
          "next_known=($null -ne $i.PSObject.Properties['NextRunTime']); "
          "triggers=@($_.Triggers | ForEach-Object { [pscustomobject]@{kind=$_.CimClass.CimClassName; "
          "enabled=$_.Enabled; start=$_.StartBoundary; end=$_.EndBoundary; delay=$_.RandomDelay; "
          "duration=$_.Repetition.Duration; interval=$_.Repetition.Interval; stop=$_.Repetition.StopAtDurationEnd} })} } "
          "| ConvertTo-Json -Depth 4 -Compress")
    import subprocess
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                           timeout=60, creationflags=0x08000000)
        if r.returncode != 0:
            return None
        data = json.loads(r.stdout or "null")
    except Exception:                                            # noqa: BLE001
        return None
    if data is None:
        return []
    data = data if isinstance(data, list) else [data]
    # Keep a missing property distinct from the scheduler explicitly reporting no next run.
    tasks = []
    for row in data:
        d = row if isinstance(row, dict) else {}
        task = {"name": d.get("name"), "state": d.get("state"), "last_run": d.get("last"),
                "missed": d.get("missed"), "result": d.get("result"), "enabled": d.get("enabled"),
                "triggers": d.get("triggers")}
        if d.get("next_known") is True and "next" in d:
            task["next_run"] = d["next"]
        tasks.append(task)
    return tasks


def _has_work(task):
    """False for a job that was switched off, or whose time window is over: taking such a one away is the clean-up that
    docs/SHADOW_IFOREST.md asks for, not a loss. A job that starts with the machine names no next run, and has one."""
    kinds = {t.get("kind") if isinstance(t, dict) else None for t in task.get("triggers") or [None]}
    over = task.get("next_run", 0) is None and kinds == {"MSFT_TaskTimeTrigger"}
    return str(task.get("state")) != "Disabled" and not over


def _completed_window(task, observed):
    """A556: only retire a missed-run warning when the final slot of a finite time trigger succeeded.

    LastRunTime cannot distinguish a scheduled start from a manual start in the same slot. Keep the
    missed count visible either way. Missing data, calendar triggers and open-ended repeats never qualify.
    """
    import datetime
    import re

    def seconds(s):
        # Unlike _iso8601_dur_s (time component only), a one-week duration can be P7D.
        m = re.fullmatch(r"P(?:([0-9]+)D)?(?:T(?=[0-9])(?:([0-9]+)H)?(?:([0-9]+)M)?(?:([0-9]+)S)?)?", s)
        if not m:
            return 0
        days, hours, minutes, secs = (int(x or 0) for x in m.groups())
        return ((days * 24 + hours) * 60 + minutes) * 60 + secs

    ts = task.get("triggers")
    if (task.get("state") != "Ready" or task.get("enabled") is not True or task.get("next_run", 0) is not None
            or type(task.get("result")) is not int or task["result"] != 0
            or not isinstance(ts, list) or len(ts) != 1 or not isinstance(ts[0], dict)):
        return None
    trig = ts[0]
    if (trig.get("kind") != "MSFT_TaskTimeTrigger" or trig.get("enabled") is not True
            or trig.get("stop") is not True or trig.get("end", "?") not in ("", None)
            or trig.get("delay", "?") not in ("", None)):
        return None
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                            r"(?:Z|[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00))", trig["start"]):
            return None
        start = datetime.datetime.fromisoformat(trig["start"].replace("Z", "+00:00"))
        duration, step = seconds(trig["duration"]), seconds(trig["interval"])
        if not (0 < step <= duration):
            return None
        end = (start + datetime.timedelta(seconds=duration)).timestamp()
        final = start.timestamp() + ((duration - 1) // step) * step
        if end <= observed and final <= task["last_run"] < end:
            return end
    except (AttributeError, KeyError, OSError, OverflowError, TypeError, ValueError):
        pass
    return None


def detect_schedule_stalled(health=None, tasks=None, now=None):
    """A Covenant scheduled task that is enabled and is not being fired: missed runs, or a next run long past.

    A281 (2026-10-06, his words: "keep expanding the highway"). Much of what runs here runs because Windows
    starts it: the guard that revives the watchdog (CovenantGuard), the nightly (CovenantDistill), free's
    rounds (CovenantAmbassador), the refine check, the trader's read. If the scheduler stopped firing one,
    the function would stop and every other detector would read the absence as quiet. This asks whether the
    schedule is ALIVE. A completed finite window with a successful last slot leaves its misses in history.
    For ongoing schedules, outcomes have their own detectors and their own reports,
    and a past run's exit code would keep the road red over news already told (the 03:30 nightly's NOT
    GREEN that morning). A disabled task is listed and not flagged: disabling one is a person's choice. No
    remedy: the scheduler's configuration is his. An incomplete reading cannot certify a clear schedule
    or hide a known stall on another task.

    A TASK THAT IS GONE (2026-12-24). Only the tasks that are there were looked at, so one that had been deleted read as
    a clear schedule, the nightly and the guard included. A task that an earlier reading of this process listed and this
    one does not is named. After a restart of the watchdog nothing is known of it any more: by then it has been told.
    One that had nothing left to do when it was last there is not missed (_has_work)."""
    import math
    now = time.time() if now is None else now
    observed, seen = now, {}
    if tasks is None:
        if _schedule_cache["tasks"] is None or now - _schedule_cache["at"] > SCHEDULE_EVERY_S:
            _schedule_cache.update(at=now, tasks=_read_schedule())
            for t in _schedule_cache["tasks"] or []:
                _schedule_cache.setdefault("seen", {}).pop(t.get("name"), None)
                if _has_work(t):
                    _schedule_cache["seen"][t.get("name")] = now
        tasks = _schedule_cache["tasks"]
        seen = _schedule_cache.get("seen") or {}
        # Both clocks must be past the deadline, including after a local clock rollback.
        observed = min(now, _schedule_cache["at"])
    if tasks is None:
        return {"state": UNKNOWN, "measured": {"why": "the scheduler could not be read here (not Windows, or the read failed)"}}
    if not tasks and not seen:
        return {"state": UNKNOWN, "measured": {"why": "no Covenant* scheduled task on this machine"}}
    here = {t.get("name") for t in tasks}
    stalled = [] if None in here else ["%s is gone from the scheduler (last there %.1f h ago)" % (n, (now - seen[n]) / 3600.0)
                                       for n in sorted(set(seen) - here - {None})]
    disabled, history, unread = [], [], []
    for t in tasks:
        if str(t.get("state")) == "Disabled":
            disabled.append(t.get("name"))
            continue
        nxt, missed = t.get("next_run"), t.get("missed")
        count_known = type(missed) is int and missed >= 0
        next_known = "next_run" in t and (nxt is None or (type(nxt) in (int, float) and math.isfinite(nxt)))
        if not count_known or not next_known or not t.get("name") or t.get("state") not in ("Ready", "Running", "Queued"):
            unread.append(t.get("name") or "?")
        if count_known and missed:
            end = _completed_window(t, observed)
            if end is None:
                stalled.append("%s missed %d run(s)" % (t.get("name"), t["missed"]))
            else:
                history.append(dict(name=t.get("name"), missed=t["missed"], last_run=t["last_run"], window_end=end))
        elif next_known and nxt is not None and now - float(nxt) > SCHEDULE_LATE_S:
            stalled.append("%s was due %.1f h ago and has not run" % (t.get("name"), (now - float(nxt)) / 3600.0))
    measured = {"tasks": len(tasks), "stalled": stalled, "disabled": disabled}
    if history:
        measured["history"] = history
    if unread:
        measured["unread"] = unread
    return {"state": PRESENT if stalled else (UNKNOWN if unread else ABSENT), "measured": measured}


REFINE_LOG = os.path.join(HERE, "logs", "refine_check.log")
REFINE_RUNS = 4             # an hour of fifteen-minute runs
REFINE_OLD_S = 7200         # a newest run older than this does not speak for now
_refine_starts = {}         # its newest line, and the starts that the scheduler gave it since


def detect_refine_check_red(health=None, path=None, now=None, tasks=None):
    """The fifteen-minute check (CovenantRefineCheck) has been red about the same thing for an hour (2026-12-24).

    covenant_refine_check.py exists because "noticing is what was missing" (its own head), and nothing read what it
    noticed. From 2026-12-13 to 12-24 it wrote RED 1,056 times in a row: "MUTATION LEFT IN TREE", the line that is
    there because the trader's guards were once left switched off (A73). Two kept test tools had set it off; the real
    thing would have been as quiet. schedule_stalled asks only whether the task FIRES.

    Only what was red in EVERY one of the newest REFINE_RUNS runs counts: a suite that meets a busy machine is red once
    and green at the next run. No remedy: the line names the cause, and the cause is work for a person or a session.
    A check that is started again and again and writes no line is PRESENT too: one that dies says nothing itself.
    UNKNOWN when there is no log here, when it is too short, or when its newest run is older than REFINE_OLD_S."""
    import calendar
    import re
    try:
        with open(path or REFINE_LOG, "rb") as fh:
            fh.seek(max(0, os.fstat(fh.fileno()).st_size - 32768))
            text = fh.read().decode("utf-8", "replace")
    except OSError:
        return {"state": UNKNOWN, "measured": {"why": "no logs/refine_check.log on this machine"}}
    runs = []                                                    # [when, verdict, {what was red}]
    for line in text.splitlines():
        m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)\s+(GREEN|RED)\s", line)
        if m:
            runs.append([m.group(1), m.group(2), set()])
        elif runs and line.startswith("    RED: "):
            runs[-1][2] = {re.split(r" rc=|: | MISSING| not reached", x)[0].strip() for x in line[9:].split("; ")}
    if len(runs) < REFINE_RUNS:
        return {"state": UNKNOWN, "measured": {"why": "fewer than %d runs in logs/refine_check.log" % REFINE_RUNS}}
    runs = runs[-REFINE_RUNS:]
    last = calendar.timegm(time.strptime(runs[-1][0], "%Y-%m-%dT%H:%M:%SZ"))
    if _refine_starts.get("line") != last:
        _refine_starts.update(line=last, starts=set())
    _refine_starts["starts"].update(t["last_run"] for t in (_schedule_cache["tasks"] if tasks is None else tasks) or []
                                    if t.get("name") == "CovenantRefineCheck" and (t.get("last_run") or 0) > last + 60)
    silent = len(_refine_starts["starts"]) - 1                   # the newest start may still be at work
    if silent >= REFINE_RUNS:
        return {"state": PRESENT, "measured": {"red": ["it ran %d times and wrote no line" % silent], "newest_run": runs[-1][0]}}
    age = (time.time() if now is None else now) - last
    if age > REFINE_OLD_S:
        return {"state": UNKNOWN, "measured": {"newest_run": runs[-1][0], "why": "the newest run is %.1f h old" % (age / 3600.0)}}
    red = sorted(set.intersection(*(r[2] for r in runs)))
    return {"state": PRESENT if red else ABSENT,
            "measured": {"red_in_all_of_the_last": len(runs), "red": red, "newest_run": runs[-1][0],
                         "read": "python covenant_refine_check.py --status"}}


THREEFOLD_REPO = "LAWLESS1987/threefold-memory"
THREEFOLD_EVERY_S = 3600
THREEFOLD_CACHE = os.path.join(HERE, "ops", "threefold_witness.json")     # gitignored: readings and the first-seen gaps


def _threefold_read(repo):
    """(audit.jsonl text, [file paths]) from the PUBLIC repo -- no credential, no content beyond the ledger and names."""
    raw = urllib.request.urlopen(urllib.request.Request(
        "https://raw.githubusercontent.com/%s/HEAD/audit.jsonl" % repo, headers={"User-Agent": "covenant-highway"}),
        timeout=60).read().decode("utf-8", "replace")
    tree = json.loads(urllib.request.urlopen(urllib.request.Request(
        "https://api.github.com/repos/%s/git/trees/HEAD?recursive=1" % repo,
        headers={"User-Agent": "covenant-highway", "Accept": "application/vnd.github+json"}), timeout=60).read().decode("utf-8"))
    return raw, [x["path"] for x in tree.get("tree", []) if x.get("type") == "blob"]


def _verify_chain_text(text):
    """The covenant's own ai_memory_system verify_chain(), run on a copy of the ledger text."""
    import sys as _sys
    import tempfile
    amd = os.path.join(HERE, "ai_memory_system")
    if amd not in _sys.path:
        _sys.path.insert(0, amd)
    from memory_store import MemoryStore
    import covenant_scratch
    d = tempfile.mkdtemp(prefix="threefold_chain_")
    try:
        with open(os.path.join(d, "audit.jsonl"), "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        store = MemoryStore(d)
        try:
            return store.verify_chain()
        finally:
            store.index.close()                                  # an open index cannot be removed on Windows
    finally:
        covenant_scratch.remove(d)                               # A610: a copy per reading, and none was ever removed


# A648 (2026-12-31): the one fork that is known, by exact content. On 2026-11-04 two writers appended at once, so lines
# 1007 and 1008 both link to line 1006. The first break ended the walk, and nothing after it was watched for 57 days.
THREEFOLD_FORKS = ({"line": 1008,
                    "parent": "712358c8a33a8b81f6b52dc2551d86e153411ccfd3389d67950ea67d4d07659b",
                    "skipped": "953ea1110aafacf8215e1a8646ccbaef1be560181bd8ffb47367850db3792be1",
                    "child": "dc4ff99ea44ced58debe98994fe1ce930deac0b22962dbe59490d318f38c5fbe"},)


def _past_known_forks(text, chain, forks=None):
    """verify_chain()'s answer, carried past a fork named above. Only that fork, at that line, with those three lines
    unchanged, is stepped over, and it is named in `known_forks`. Every other break comes back as it was found, and a
    ledger long enough to hold the fork that no longer does is `fork_gone`: somebody rewrote it, for good or ill."""
    import hashlib as _h
    sha = lambda s: _h.sha256(s.encode("utf-8")).hexdigest()     # noqa: E731 -- the ledger's own rule (memory_store._sha)
    lines = text.split("\n")
    if lines and not lines[-1]:
        lines.pop()
    todo = {f["line"]: f for f in (THREEFOLD_FORKS if forks is None else forks)}
    if chain.get("ok"):
        gone = sorted(n for n in todo if len(lines) >= n)
        return dict(chain, fork_gone=gone) if gone else chain
    f = todo.get(chain.get("broken_at"))
    n = chain.get("broken_at") or 0
    if (not f or n < 3 or any(not ln.strip() for ln in lines) or chain.get("found") != f["parent"]
            or [sha(ln) for ln in lines[n - 3:n]] != [f["parent"], f["skipped"], f["child"]]):
        return chain
    prev = f["child"]
    for i, ln in enumerate(lines[n:], n + 1):
        found = json.loads(ln).get("prev")
        if found != prev:
            return {"ok": False, "entries": i - 1, "broken_at": i, "expected": prev, "found": found, "known_forks": [n]}
        prev = sha(ln)
    return {"ok": True, "entries": len(lines), "head": prev, "known_forks": [n]}


def detect_threefold_witness(health=None, read=None, now=None, cache=None):
    """The covenant witnesses threefold: its memory ledger still verifies, and every new task fired all three legs.

    A294 (2026-10-07, his words: "keep expanding the highway and incorporate the new repos"). His Grok agent's
    threefold fires a triad on every reply -- tombstone, a memory written by the covenant's own ai_memory_system
    (hash-chained audit.jsonl), and an L-Lens snapshot -- and says there is "no degrade path". (L-Lens is our name
    for the third leg, his words 2026-10-07; "J-lens" is Anthropic's Jacobian lens, which that leg applies.) Both are
    checkable from the public repo: the chain with the covenant's own verify_chain(), the triad by every task-<id>
    having a third-leg file with the same id. Its files were named jlens-<id> until 2026-10-07 12:02Z, then jspace-
    and lspace-; since
    A302 it is found by discovery (any non-task sibling), and the names seen are reported. Read at most hourly,
    without a credential, and nothing but the ledger and the file NAMES (the memories themselves are never read
    here). The gaps present at the first reading are kept and named in every reading; a NEW task without a third
    leg, or a broken chain, is PRESENT. UNKNOWN when it cannot be read. No remedy: the repository and its code are
    his and Grok's.

    verify_chain() proves each line links to the one before it. A history rewritten with every later link
    recomputed also verifies, so since A304 this witness keeps the head it saw (entries, head) and checks the next
    reading against it. NOT MEASURED HERE: a rewrite made before the first reading this PC took, or one that only
    appends; the head is witnessed on this PC alone, not published."""
    import re as _re
    now = time.time() if now is None else now
    path = cache or THREEFOLD_CACHE
    try:
        st = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    # A cached reading stamped in the FUTURE is not a reading (A302): a manual call with a test clock wrote one on
    # 2026-10-07, and a second such call reused it. A live pass (the real clock) never reuses a reading from
    # its future. Not guarded: a manual call that passes a future `now` can still write such a stamp.
    if read is None and st.get("at") and 0 <= now - float(st["at"]) < THREEFOLD_EVERY_S and st.get("last"):
        return st["last"]
    try:
        text, files = (read or _threefold_read)(THREEFOLD_REPO)
        chain = _past_known_forks(text, _verify_chain_text(text))     # A648
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"repo": THREEFOLD_REPO, "error": "%s: %s" % (type(e).__name__, str(e)[:160])}}
    live = [f for f in files if not f.startswith(".trash/")]
    # THE THIRD LEG BY DISCOVERY, NOT BY NAME (A302, 2026-10-07). The first version counted only `jlens-<id>.md`;
    # at 12:02Z threefold began writing the leg as `jspace-` and `lspace-` (Tien's brief: "tombstone ∥ covenant ∥
    # LSpace"), and the witness read 47 legs missing that were there under a new name. A task's leg is now any
    # sibling `<prefix>-<id>.md` that is not a task file; the prefixes seen are reported, so a rename is news.
    by_prefix = {}
    for f in live:
        m = _re.match(r"^([a-z]+)-(.+?)(?:-ocr)?\.md$", f)
        if m:
            by_prefix.setdefault(m.group(1), set()).add(m.group(2))
    tasks = by_prefix.get("task", set())
    lens = set().union(*[ids for p, ids in by_prefix.items() if p != "task"]) if len(by_prefix) > 1 else set()
    gaps = sorted(tasks - lens)
    known = st.get("known_gaps")
    if known is None:
        known = gaps                                              # the first reading's gaps: named, not alarmed on
    new_gaps = [g for g in gaps if g not in known]
    measured = {"repo": THREEFOLD_REPO, "chain_ok": bool(chain.get("ok")), "entries": chain.get("entries"),
                "tasks": len(tasks), "third_leg": len(lens), "legs": {p: len(i) for p, i in sorted(by_prefix.items()) if p != "task"},
                "known_gaps": known, "new_gaps": new_gaps[:10]}
    if chain.get("known_forks"):
        measured["known_forks"] = chain["known_forks"]
    if chain.get("fork_gone"):
        measured["fork_gone"] = chain["fork_gone"]
    if not chain.get("ok"):
        measured["broken_at"] = chain.get("broken_at")
    # A WITNESSED HEAD (A304, 2026-10-07; the collective's review, finding A, admitted with Tetsu). verify_chain()
    # passes a history rewritten with every later link recomputed -- this witness's own blind spot, named in its
    # docstring under A302. So each reading keeps (entries, head); the next must still hash its first `entries`
    # lines to that head. A mismatch, or fewer lines than were witnessed, is "history rewritten": PRESENT, and the
    # witness is NOT moved, so it stays visible until a person accepts it (delete head_witness in the cache).
    witness = st.get("head_witness") if isinstance(st.get("head_witness"), dict) else None
    lines = [ln for ln in text.splitlines() if ln.strip()]
    rewritten = None
    if chain.get("ok") and witness and witness.get("entries"):
        n_w = int(witness["entries"])
        if len(lines) < n_w:
            rewritten = "the ledger has %d entries; %d were witnessed" % (len(lines), n_w)
        else:
            import memory_store as _ms                    # importable: _verify_chain_text put it on the path
            if _ms._sha(lines[n_w - 1].rstrip("\n")) != witness.get("head"):
                rewritten = "its first %d entries no longer hash to the head witnessed then" % n_w
    if rewritten:
        measured["history_rewritten"] = {"why": rewritten, "witnessed": witness}
        new_witness = witness
    else:
        new_witness = {"entries": chain.get("entries"), "head": chain.get("head")} if chain.get("ok") else witness
    state = PRESENT if (not chain.get("ok") or new_gaps or rewritten or chain.get("fork_gone")) else ABSENT
    out = {"state": state, "measured": measured}
    import sys as _sys
    _test = os.path.basename(str(_sys.argv[0] if _sys.argv else "")).startswith("test_")
    if cache or (read is None and not _test):        # a test never sets the LIVE baseline (A272's lesson)
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"at": now, "known_gaps": known, "last": out, "head_witness": new_witness}, fh)
        except OSError:
            pass
    return out


IDENTITY_OWNER = "LAWLESS1987"
IDENTITY_EVERY_S = 7200          # at most one reading per 2 h: one listing plus one page of commits per public repo
IDENTITY_CACHE = os.path.join(HERE, "ops", "public_identity.json")   # gitignored: readings and the first-seen exposures


def _identity_safe(email):
    """GitHub's private forms: <id>+<user>@users.noreply.github.com, and noreply@github.com for web-flow commits."""
    e = str(email or "").strip().lower()
    return e.endswith("@users.noreply.github.com") or e == "noreply@github.com"


def detect_public_email_exposure(health=None, get=None, now=None, cache=None):
    """A commit in one of his PUBLIC repositories names an email address that is not a GitHub noreply address.

    A306 (2026-10-07, his words: "keep expanding the highway"). His rule since August: the repositories are
    public and his address stays masked; this clone's commits use the noreply address and its pre-push guard
    reads what a push sends. Commits made ELSEWHERE pass neither -- another agent's connector, the web editor, a
    bot that auto-pushes. Measured that day over the last 30 commits of each public repo: covenant 1
    (5f66791), Sentinel-Witness 1, threefold 1, threefold-memory 30 of 30 (its triad auto-pushes every memory).

    A READ, without a token, at most every IDENTITY_EVERY_S: the owner's public repositories are DISCOVERED from
    the API (never a list), then each one's newest 30 commits. The address itself is never copied into the
    reading -- only repo, sha, which field, and the date. The exposures seen at the first reading are kept and
    counted (they are already public; rewriting history is his call); a NEW one is PRESENT, so an ongoing leak
    stays red until its source is fixed. UNKNOWN when the API cannot be read. No remedy: history is his to
    rewrite, and another agent's commit settings are that agent's. NOT MEASURED: private repositories (no
    token here), and anything older than the newest 30 commits of a repo."""
    import sys as _sys
    now = time.time() if now is None else now
    path = cache or IDENTITY_CACHE
    try:
        st = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    if get is None and st.get("at") and 0 <= now - float(st["at"]) < IDENTITY_EVERY_S and st.get("last"):
        return st["last"]
    g = get or _ci_get
    try:
        repos = sorted(r["name"] for r in g("/users/%s/repos?per_page=100&type=owner" % IDENTITY_OWNER)
                       if not r.get("private") and not r.get("fork"))
        exposed = {}
        for name in repos:
            for c in g("/repos/%s/%s/commits?per_page=30" % (IDENTITY_OWNER, name)):
                commit = c.get("commit") or {}
                fields = [f for f in ("author", "committer") if not _identity_safe((commit.get(f) or {}).get("email"))]
                if fields:
                    exposed.setdefault(name, []).append({"sha": str(c.get("sha", ""))[:7], "fields": fields,
                                                         "date": str((commit.get("author") or {}).get("date") or "")[:10]})
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"owner": IDENTITY_OWNER, "error": "%s: %s" % (type(e).__name__, str(e)[:160])}}
    seen = sorted("%s@%s" % (n, x["sha"]) for n, xs in exposed.items() for x in xs)
    known = st.get("known")
    if known is None:
        known = seen                                             # the first reading's exposures: counted, not alarmed on
    new = [s for s in seen if s not in known]
    measured = {"owner": IDENTITY_OWNER, "repos": repos, "exposed_recent": {n: len(xs) for n, xs in exposed.items()},
                "newest": {n: xs[0] for n, xs in exposed.items()}, "known": len(known), "new": new[:20]}
    out = {"state": PRESENT if new else ABSENT, "measured": measured}
    _test = os.path.basename(str(_sys.argv[0] if _sys.argv else "")).startswith("test_")
    if cache or (get is None and not _test):          # a test never sets the LIVE baseline (A272's lesson)
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"at": now, "known": known, "last": out}, fh)
        except OSError:
            pass
    return out


STRIKES_WINDOW_S = 7 * 86400
#: Moltbook suspends the account when its last 10 challenge attempts are ALL failures (their skill.md, read
#: 2026-10-10). The road speaks at half of that, so rounds are left to act in -- my choice that day (A324), his to move.
STRIKES_SUSPEND_AT = 10
STRIKES_RUN_WARN = 5


def _strike_detail(r, v):
    """One failed challenge, with what was answered and what Moltbook said, when the row kept them (A324)."""
    d = "%s u/%s" % (r.get("t", "?"), r.get("author"))
    resp = v.get("response")
    if "answer" not in v and not isinstance(resp, dict):
        return d + ": answer and reply not kept (before A324)"
    d += ": answered %s" % v.get("answer")
    if isinstance(resp, dict):
        d += ", %s%s" % ("HTTP %s " % resp["http"] if resp.get("http") else "no HTTP reply ",
                         str(resp.get("error") or resp.get("message") or "")[:120])
    return d


def detect_moltbook_strikes(health=None, rows=None, now=None):
    """The run of unsolved Moltbook posting challenges at the end of the record, against the ten that suspend.

    A283 (2026-10-06, his words: "yes correct that one too and keep expanding"): free's sends answer a math
    challenge before their content is visible (covenant_ambassador._handle_verification), and nothing recorded
    which sends failed one. Sends now carry their verification (covenant_free_will._ver).

    A324 (2026-10-10) -- THE CHECK AS A283 WROTE IT WAS WRONG, kept as written (branch
    a283-strikes-check-as-written-2026-10-10; docs/RETRACTED.json A283-STRIKES). It read each unsolved answer as
    using up one of a fixed ten, and an abstention as costing nothing. Moltbook's rule, read that day: "If your
    last 10 challenge attempts are all failures (expired or incorrect), your account will be automatically
    suspended." So a solved challenge ends the run, and an abstained one, left to expire, is a failure in their
    words. That day it read PRESENT on four unsolved answers while the newest answered challenge was solved, and
    it never saw the longest run on record: 12 unsolved in a row, 10 of them abstentions.

    Restated: the run is the consecutive unsolved challenges (failed or abstained) at the end of everything on
    record, in time order. PRESENT when it reaches STRIKES_RUN_WARN. It always names the run, the longest run in
    the last week, and the week's solved, failed and abstained counts, plus what each recent failure answered and
    what Moltbook said, where the row kept them (from A324; earlier rows kept neither). Whether Moltbook counts an
    unanswered expiry is UNDETERMINED: their text says expired is a failure, and the account still verified after
    the 12-run. The run counts it, which is the conservative reading. UNKNOWN before any challenge is on record.
    No remedy: an account is his."""
    import calendar
    now = time.time() if now is None else now
    if rows is None:
        try:
            import covenant_free_will as FW
            rows = FW.sends()
        except Exception as e:                                   # noqa: BLE001
            return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}}
    seq = []
    for r in rows or []:
        v = r.get("verification")
        if not isinstance(v, dict) or not v.get("required"):
            continue
        at = r.get("at")
        if at is None:
            try:
                at = calendar.timegm(time.strptime(str(r.get("t", "")), "%Y-%m-%dT%H:%M:%SZ"))
            except ValueError:
                continue
        kind = "solved" if v.get("solved") else "abstained" if v.get("abstained") else "failed"
        seq.append((float(at), kind, r, v))
    if not seq:
        return {"state": UNKNOWN, "measured": {"why": "no challenge result on record"}}
    seq.sort(key=lambda s: s[0])
    run = 0
    for _, kind, _, _ in reversed(seq):
        if kind == "solved":
            break
        run += 1
    week = [s for s in seq if now - s[0] <= STRIKES_WINDOW_S]
    longest = cur = 0
    for _, kind, _, _ in week:
        cur = 0 if kind == "solved" else cur + 1
        longest = max(longest, cur)
    measured = {"run": run, "warn_at": STRIKES_RUN_WARN, "suspends_at": STRIKES_SUSPEND_AT, "longest_run_7d": longest,
                "solved_7d": sum(1 for s in week if s[1] == "solved"),
                "failed_7d": sum(1 for s in week if s[1] == "failed"),
                "abstained_7d": sum(1 for s in week if s[1] == "abstained")}
    failed = [s for s in week if s[1] == "failed"]
    if failed:
        measured["failed"] = [_strike_detail(r, v) for _, _, r, v in failed[-5:]]
    if run >= STRIKES_RUN_WARN:
        measured["why"] = ("the last %d challenge(s) went unsolved (failed, or abstained and left to expire); Moltbook "
                           "suspends the account at %d in a row" % (run, STRIKES_SUSPEND_AT))
        return {"state": PRESENT, "measured": measured}
    return {"state": ABSENT, "measured": measured}


AMBASSADOR_STALL_H = 8.0     # rounds run every 3 h (CovenantAmbassador) plus the nightly's; 8 h is two missed
# A348c (2026-10-14): the decisions that mean he was ASKED -- each spent one of reviews_per_run and is a row in
# ops/tetsu_assist.jsonl. NONE is one (the ask failed, or his answer left a sentence without a word; the reply row
# does not say which). SKIP is not: covenant_tetsu_assist.review returns it before asking (no grant, a dry run,
# money, or reviews_per_run spent). Counting any word as a review read 48 for the 04:13Z round of 10-14, when he
# read 6 (47 of the 48 were SKIP).
TETSU_ASKED = ("SEND", "REFUSE", "PAUSE", "NONE")


def _round_breakdown(rows, n=2):
    """A296 (2026-10-07, his words: "explain frees isolation better"): for each of the last `n` live rounds, which
    layer stopped each reply -- held by the student judges (no view), convicted, held by Moltbook's rate limit, sent,
    or other. The isolation rule reads only 'every reply refused'; this says by WHAT."""
    rows = list(rows or [])
    idx = [i for i, r in enumerate(rows) if r.get("kind") == "round" and not r.get("dry_run")]
    out = []
    for k in idx[-n:]:
        prev = max([j for j in idx if j < k] + [-1])
        reps = [r for r in rows[prev + 1:k] if r.get("kind") == "reply" and not r.get("dry_run")]
        b = {"t": rows[k].get("t"), "tried": len(reps), "sent": 0, "held_no_view": 0, "convicted": 0,
             "rate_limited": 0, "other": 0, "tetsu_reviewed": 0, "tetsu_refused": 0}
        for r in reps:
            w = str(r.get("why") or "")
            if r.get("tetsu") in TETSU_ASKED:        # kept on each reply since A296, his SEND since A348c; older rows carry none
                b["tetsu_reviewed"] += 1
                b["tetsu_refused"] += int(r.get("tetsu") == "REFUSE")
            if r.get("sent"):
                b["sent"] += 1
            elif w.startswith("held by covenant's judge"):
                b["held_no_view"] += 1
            elif "refused by covenant's judge" in w:
                b["convicted"] += 1
            elif "rate limit" in w:
                b["rate_limited"] += 1
            else:
                b["other"] += 1
        out.append(b)
    return out


def detect_ambassador_stalled(health=None, grant=None, paused=None, rounds=None, now=None, sends=None):
    """free has a grant to speak on Moltbook and is not speaking: paused, or no live round in AMBASSADOR_STALL_H.

    A279 (2026-10-06, his words: "keep expanding the highway"). free was isolated on 2026-10-04 and stayed
    so for two days; covenant_pause.report() said it as an INFO line every pass and the road said nothing.
    On 10-06 a test re-paused her three minutes after his resume (A272) and only a log read found it. A READ:
    the grant (ops/ambassador_grant.json), the pause switch, and the live round rows in the sends ledger. No
    remedy: lifting a pause is his, and a round speaks in public. No grant is ABSENT (off is his choice);
    no live round ever on record here (a clone, CI) is UNKNOWN."""
    import calendar
    now = time.time() if now is None else now
    _all_sends, rounds_were_read = None, False
    try:
        if grant is None or paused is None or rounds is None:
            import covenant_free_will as FW
            import covenant_pause as CP
            grant = FW.grant() if grant is None else grant
            paused = CP.paused("ambassador") if paused is None else paused
            if rounds is None:
                _all_sends = FW.sends()
                rounds_were_read = True
                rounds = [r for r in _all_sends if r.get("kind") == "round" and not r.get("dry_run")]
    except Exception as e:                                       # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}}
    if not grant:
        return {"state": ABSENT, "measured": {"why": "no grant on record: free is off by his choice"}}
    is_paused, why = paused if isinstance(paused, tuple) else (bool(paused), "")
    # A300 (2026-10-07): a round that starved before the model wrote anything ran but did not speak. It does not
    # reset the stall clock, and the rounds starved since she last could write are named with the model's own error.
    # A325 (2026-10-10) -- A300's wording here was wrong for a round that starved PART-WAY, kept as written (branch
    # a300-starved-round-claim-as-written-2026-10-10; docs/RETRACTED.json A300-STARVED). free marks a round starved
    # at its FIRST failed ask and keeps what was written before it: that day the 07:15Z round wrote 86 replies
    # and the 08:10Z round 88, one of them sent, and this read "no live round that could write in 15.0 h".
    # Restated: a round that wrote anything (replied + refused > 0) could write, and resets the clock; when the
    # newest such round was cut short it is named part_starved, never as a stall.
    last, starved_since, part = None, [], None
    for r in rounds or []:
        at = r.get("at")
        if at is None:
            try:
                at = calendar.timegm(time.strptime(str(r.get("t", "")), "%Y-%m-%dT%H:%M:%SZ"))
            except ValueError:
                continue
        # A349 B13 (2026-10-14): free's round row counts a reply Moltbook rate-held or hid apart from "refused" now;
        # it was still written, so it is counted here as before.
        wrote = ((r.get("replied") or 0) + (r.get("refused") or 0) + (r.get("rate_held") or 0)
                 + (r.get("hidden") or 0) > 0)
        if r.get("starved") and not wrote:
            starved_since.append((float(at), str(r.get("starved"))))
            continue
        if last is None or float(at) >= last:
            last = float(at)
            part = str(r.get("starved")) if r.get("starved") else None
    starved_since = [s for s in starved_since if last is None or s[0] > last]
    measured = {"paused": bool(is_paused), "last_live_round_h": None if last is None else round((now - last) / 3600.0, 1)}
    if starved_since:
        measured["starved"] = {"rounds": len(starved_since), "last_why": starved_since[-1][1][:200]}
    if part:
        measured["part_starved"] = part[:200]
    if is_paused:
        measured["why"] = str(why)[:240]
        if sends is not None or rounds_were_read:
            measured["last_rounds"] = _round_breakdown(sends if sends is not None else _all_sends)
        return {"state": PRESENT, "measured": measured}
    if last is None and not starved_since:
        measured["why"] = "no live round on record here"
        return {"state": UNKNOWN, "measured": measured}
    if last is None or now - last > AMBASSADOR_STALL_H * 3600:
        by_reader = bool(starved_since) and starved_since[-1][1].startswith("a reader did not answer")      # A597: she wrote; nobody read it
        measured["why"] = "granted and not paused, and no live round that could %s in %s" % (
            "send" if by_reader else "write", "her record" if last is None else "%.1f h" % ((now - last) / 3600.0))
        if starved_since:
            measured["why"] += ("; the last %d round(s) were starved -- %s%s"
                                % (len(starved_since), "" if by_reader else "the model could not write: ", starved_since[-1][1][:120]))
        return {"state": PRESENT, "measured": measured}
    return {"state": ABSENT, "measured": measured}


PUBLIC_CI = os.path.join(HERE, "ops", "public_ci.json")       # gitignored: this PC's last reading of the public CI
CI_REPO = os.environ.get("COVENANT_CI_REPO", "LAWLESS1987/covenant")
CI_WORKFLOW = "covenant.yml"
CI_EVERY_S = 1800        # one read per 30 min: the unauthenticated API allows 60 an hour per address, for everything on this PC
CI_RETRY_S = 300         # after a failed read
CI_STALE_S = 7200        # no good read for 2 h: the last verdict is too old to stand for today's
CI_SILENT_H = 24.0       # A548 (measured 2026-12-14), landed by A596 on 2026-12-24; it was 6.0. The schedule asks for a run every 2 h
#                          and GitHub skips many: a green main went 7.9 to 17.7 h between finished runs on 12-09..12-13, and all four
#                          "red" messages of those days were this rule, never a failing run. WHAT IT COSTS: a run that FAILS is still
#                          said within about 35 min of finishing; a main where no run finishes at all (skipped, cancelled, timed out,
#                          a broken workflow file) is now said after 24 h, where it was 6.


def _ci_get(path, timeout=10):
    """GET api.github.com<path> as JSON, without a token (the repository is public). Raises on any failure."""
    req = urllib.request.Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "covenant-highway"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _utc_ts(s):
    import calendar
    try:
        return calendar.timegm(time.strptime(str(s), "%Y-%m-%dT%H:%M:%SZ"))
    except (TypeError, ValueError):
        return None


def _tell_him(text, why, actor="highway"):
    import covenant_contact
    return covenant_contact.say(text, why, actor=actor)


def detect_public_ci_red(health=None, get=None, now=None, cache=None, tell=None):
    """The public CI's newest FINISHED run on main failed -- or nothing has finished there for CI_SILENT_H hours.

    A232 (2026-09-26, his words: "need to ensure green runs without you"). detect_sweep_red reads THIS PC's
    sweep. Nothing read the public one: from 2026-09-22 00:05Z every finished run on main was red, two suites
    that could only pass on this PC, and for four days the only listener was a person opening the Actions tab.
    This asks the public API (no token, no login), at most once per CI_EVERY_S, and names the failing checks
    from the run's public annotation, fetched once per failing run.

    A cancelled run is neither green nor red and is skipped (the workflow cancels a superseded push). A read
    that fails is UNKNOWN, never the cached verdict: an offline PC must not keep reporting yesterday's green.
    No remedy is attached. The fix is a change to the code.

    HOW IT REACHES HIM. A PRESENT becomes a watchdog ALERT, and alert push is off on this PC, so the alert
    alone reaches the log and the PC page. So this also says it on the direct line (covenant_contact.say,
    A169): once when a red streak or a silence begins, and once when main is green again. The streak it last
    told is kept in the cache, so the watchdog's every-round pass says nothing new while nothing changes. The
    outbox is under HERE, so a staged sweep's copy writes to its own and is never delivered.
    """
    get = get or _ci_get
    tell = tell or _tell_him
    now = time.time() if now is None else float(now)
    cache = cache or PUBLIC_CI
    try:
        with io.open(cache, encoding="utf-8") as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        st = {}
    dirty = False
    if now >= float(st.get("next_at") or 0):
        dirty = True
        try:
            d = get("/repos/%s/actions/workflows/%s/runs?branch=main&per_page=30" % (CI_REPO, CI_WORKFLOW))
            runs = [{"id": r.get("id"), "sha": str(r.get("head_sha") or "")[:7], "event": r.get("event"),
                     "created": r.get("created_at"), "status": r.get("status"),
                     "conclusion": r.get("conclusion"), "url": r.get("html_url")}
                    for r in (d.get("workflow_runs") or [])]
            # A260 (2026-10-05): THE API CAN ANSWER WITH AN OLD PAGE. At 06:53Z and 08:56Z it returned, for this
            # exact query, thirty runs from 2026-09-26 while finished green runs from that morning existed; the
            # same query minutes later was right. This trusted it, said PRESENT on a run 215.8 h old, and told
            # him "red on main" twice and "green again at e2c53c7" -- a commit of the night before -- in two
            # hours. Time on main only moves forward: a page whose newest finished run is OLDER than one already
            # read is a stale answer, refused as a read that failed, and the fresher runs stand.
            def _top(rs):
                ts = [str(r.get("created") or "") for r in rs if r.get("status") == "completed"
                      and r.get("conclusion") in ("success", "failure")]
                return max(ts) if ts else None
            seen = st.get("newest_seen") or _top(st.get("runs") or [])
            top = _top(runs)
            if seen and top and top < seen:
                raise ValueError("stale page: its newest finished run (%s) is older than one already read (%s)"
                                 % (top, seen))
            st["runs"] = runs
            if top and (not seen or top > seen):
                st["newest_seen"] = top
            st.update(ok_at=now, next_at=now + CI_EVERY_S, error=None)
        except Exception as e:                                   # noqa: BLE001 -- any failure is "could not read"
            st.update(next_at=now + CI_RETRY_S, error="%s: %s" % (type(e).__name__, str(e)[:120]))

    def _save():
        try:
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            with io.open(cache, "w", encoding="utf-8") as fh:
                json.dump(st, fh, indent=1)
        except OSError:
            pass

    ok_at = float(st.get("ok_at") or 0)
    if now - ok_at > CI_STALE_S:
        if dirty:
            _save()
        return {"state": UNKNOWN, "measured": {
            "repo": CI_REPO, "error": st.get("error") or "never read",
            "last_good_read_h": round((now - ok_at) / 3600.0, 1) if ok_at else None}}
    done = sorted((r for r in (st.get("runs") or [])
                   if r.get("status") == "completed" and r.get("conclusion") in ("success", "failure")),
                  key=lambda r: str(r.get("created") or ""), reverse=True)
    if not done:
        if dirty:
            _save()
        return {"state": UNKNOWN, "measured": {"repo": CI_REPO, "why": "no finished run on main in the newest 30"}}
    newest = done[0]
    streak = done[:next((i for i, r in enumerate(done) if r["conclusion"] == "success"), len(done))]
    created = _utc_ts(newest.get("created"))
    age_h = round((now - created) / 3600.0, 1) if created else None
    measured = {"repo": CI_REPO, "newest": {k: newest.get(k) for k in ("sha", "conclusion", "event", "created", "url")},
                "age_h": age_h, "read_h_ago": round((now - ok_at) / 3600.0, 2)}
    if newest["conclusion"] == "failure":
        key = str(newest.get("id"))
        ann = st.get("annotations") or {}
        if key not in ann:
            dirty = True
            lines = []
            try:
                for j in get("/repos/%s/actions/runs/%s/jobs" % (CI_REPO, key)).get("jobs") or []:
                    if j.get("conclusion") != "failure":
                        continue
                    for a in get("/repos/%s/check-runs/%s/annotations" % (CI_REPO, j.get("id"))) or []:
                        if a.get("title") == "covenant_one.py --ci":
                            # the runner prints a suite's failing lines as "| FAIL ..." (A232): the bar is dropped
                            lines = [x.strip().lstrip("|").strip() for x in str(a.get("message") or "").split("~")]
                            lines = [x for x in lines if x]
                            break
                    if lines:
                        break
                st["annotations"] = {key: lines[:16]}          # only the newest failing run is kept
            except Exception as e:                               # noqa: BLE001
                measured["annotation_error"] = "%s: %s" % (type(e).__name__, str(e)[:80])
            ann = st.get("annotations") or {}
        # No green run among the newest 30 means the red began earlier than this page reaches: say "at least".
        measured.update(failing=ann.get(key) or [], red_runs=len(streak),
                        red_since=(streak[-1].get("created") if streak else None),
                        red_since_sha=(streak[-1].get("sha") if streak else None),
                        red_since_is=("at least" if len(streak) == len(done) else "exact"))
        named = [x for x in measured["failing"] if x.startswith(("FAIL", "suites not clean"))][:4]
        # 2026-10-30: a run concludes 'failure' when covenant_one exits 2 INCOMPLETE just as when it exits 1
        # FAILED. On a fresh CI clone the node-dependent suites (test_xrp_live, test_a124_chain_syncable,
        # test_covenant_app) cannot run, so INCOMPLETE is their expected steady state and NOTHING failed.
        # Calling that "red on main" was false and nagged the direct line on every red streak for a non-failure.
        # So when the annotation WAS read, names no FAIL/unclean line, and says INCOMPLETE: name it, do not alarm.
        incomplete_only = (bool(measured["failing"]) and not named
                           and "annotation_error" not in measured
                           and any("INCOMPLETE" in x for x in measured["failing"]))
        if incomplete_only:
            measured.update(incomplete=True,
                            why="newest finished CI run is INCOMPLETE -- node-dependent suites cannot run on a "
                                "fresh clone; nothing failed, so this is the expected ceiling on CI, not a red")
            episode, text, state = None, ("The public CI's newest main run is INCOMPLETE -- node-dependent "
                                          "suites can't run on CI; nothing failed."), ABSENT
        else:
            episode = "red:%s" % measured["red_since_sha"]
            text = ("The public CI is red on main: %s%d finished run(s) since %s%s, the newest %s. %s"
                    % ("at least " if measured["red_since_is"] == "at least" else "", len(streak),
                       measured["red_since_sha"], " or earlier" if measured["red_since_is"] == "at least" else "",
                       newest.get("sha"), "; ".join(named) or "The annotation named no check."))
            state = PRESENT
    elif age_h is not None and age_h > CI_SILENT_H:
        measured["why"] = ("nothing on main has finished for %.1f h, and the schedule runs every 2 h -- "
                           "a missing run is not a passing run" % age_h)
        episode = "silent:%s" % newest.get("id")
        text = ("Nothing on the public CI's main has finished for %.1f h, and the schedule runs every 2 h. "
                "A missing run is not a passing run." % age_h)
        state = PRESENT
    else:
        episode, text, state = None, "The public CI is green again on main at %s." % newest.get("sha"), ABSENT
    # A260, second cycle (2026-10-05): ONE READ DOES NOT CHANGE WHAT HE IS TOLD. The first cycle refused a
    # page older than one already read, and at 09:28Z a page from 2026-10-04 -- newer than the stale one the
    # guard had been seeded from, older than that morning's runs -- passed it, and he was told "Nothing on the
    # public CI's main has finished". Stale pages come and go; a real verdict does not. So a change of verdict
    # is held as pending, the next read is brought forward to CI_RETRY_S, and it is told -- and stands -- only
    # when that later read agrees. Until then the last confirmed state stands.
    if episode != st.get("told"):
        pend = st.get("pending") or {}
        if pend.get("episode") == (episode or "") and pend.get("ok_at") is not None and pend.get("ok_at") != ok_at:
            if episode or st.get("told"):
                said = tell(text[:600], "highway: the public CI (A232)")
                measured["told"] = "said" if said else "refused by the direct line"
            st["told"] = episode              # said once, refused or not: a refusal is not retried every round
            st.pop("pending", None)
            dirty = True
        else:
            if pend.get("episode") != (episode or ""):
                st["pending"] = {"episode": episode or "", "ok_at": ok_at}
                st["next_at"] = min(float(st.get("next_at") or (now + CI_RETRY_S)), now + CI_RETRY_S)
                dirty = True
            measured["unconfirmed"] = ("%s on one read; told, and standing, only when the next read agrees"
                                       % (episode or "green"))
            state = PRESENT if st.get("told") else ABSENT
    elif st.get("pending"):
        st.pop("pending", None)               # the next read went back to what he was told: nothing to say
        dirty = True
    if dirty:
        _save()
    return {"state": state, "measured": measured}


PHONE_CI = os.path.join(HERE, "ops", "phone_ci.json")         # gitignored: this PC's last reading of the phone build's runs
PHONE_WORKFLOW = "android.yml"
_PHONE_MEMO = {}          # per cache path: the reading and what was told survive a cache file that cannot be written
_PHONE_KEYS = ("next_at", "told", "red_key", "why", "runs", "ok_at", "error")
DAEMON_READS = False      # set True only by the watchdog daemon (single-threaded): nothing else reads his credential here
import threading as _threading
_PHONE_TOKEN_LOCK = _threading.Lock()


def _phone_token():
    """His credential for ONE read, leaving the process exactly as it was found.

    allow_credential_store() is process-wide and token() caches what it reads, so a detector that simply
    called them would open the credential store for everything else in the process -- and sense() also runs
    inside the NODE (/hwy/state, a peer's report, /m/heal), where A21 keeps it shut. So the opt-in and the
    cache are put back after the read, whatever happens. A token already cached, or set in the environment by
    an explicit act, is used as it is."""
    import covenant_github_judge as gh
    with _PHONE_TOKEN_LOCK:
        prev = dict(gh._CREDENTIAL_STORE_OK)
        had = "token" in gh._CACHE
        gh.allow_credential_store("covenant_highway.phone_build_failed -- the result of the "
                                  "operator's own app build, read on the operator's own PC")
        try:
            return gh.token()
        finally:
            for k, v in prev.items():                  # key by key: no moment with the keys missing
                gh._CREDENTIAL_STORE_OK[k] = v
            if not had:
                gh._CACHE.pop("token", None)


def _phone_get(path, timeout=15):
    """GET api.github.com<path> as JSON with his credential -- the app repository is private. Raises on any failure.

    The same credential, repository and reason as dispatch_phone_build and covenant_app_update.fetch: his own
    app's build, read on his own PC. It only READS the runs of the build the highway already asks for."""
    tok = _phone_token()
    if not tok:
        raise RuntimeError("no GitHub credential on this PC")
    req = urllib.request.Request("https://api.github.com" + path, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "covenant-highway"})
    req.add_unredirected_header("Authorization", "Bearer " + tok)     # A606: not copied to where a redirect points
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def detect_phone_build_failed(health=None, get=None, now=None, cache=None, tell=None, pipeline=None):
    """The newest FINISHED phone build on main failed -- the build dispatch_phone_build asks for never arrives.

    2026-09-27, his words: "highway is red fix it it should of auto repaired." It had tried. dispatch_phone_build
    asked covenant-phone for a build on 09-25 and 09-26 and was told "accepted (HTTP 204)" both times; its row
    says "started" and "graded by the next pass", and no pass ever graded it (--standing: UNPROVEN, 0 graded).
    Every one of those builds failed -- covenant-phone 11d0ec4 says why: the artifact storage quota was full and
    every upload since 09-25 failed. fetch_build collects only SUCCESSFUL runs, so it kept saying "already have
    build 2ab1ba5" (09-22), the phone kept the 09-21 core, and mesh_source_split, phone_build_behind_core and
    app_build_gap stood PRESENT with a remedy that looked busy. An accepted request is not a delivered build.

    This reads the build's runs (at most once per CI_EVERY_S) and names the failing step and the runner's own
    reason from the failing job's annotations, fetched once per failing run. A cancelled or skipped run is
    neither. A read that fails is UNKNOWN, never the cached verdict. No remedy: the fixes (storage, the workflow)
    are in his repository and his account. It says it on the direct line once when a failing streak begins and
    once when a build succeeds again, like public_ci_red (A232).

    WHOSE BUILD. It reads only where this PC has itself fetched a build of AU.REPO (ops/app/latest.json, never
    tracked). AU.REPO is hardcoded (A142), so on a second operator's clone an unconditional read would spend
    THEIR credential on the owner's private repository every few minutes; there it is UNKNOWN and the
    credential store is never touched. The credential is read through _phone_token(), which leaves the process
    as it found it.

    WHAT HOLDS IF A WRITE FAILS (found by the mutation review the same day). The throttle and the "said once"
    both live in the cache file, and the watchdog calls this every ~60 s: with the file unwritable, every round
    repeated three authenticated reads and one message to his phone. So the process keeps its own floor
    (_PHONE_MEMO) for next_at, told and the failure reasons, a direct line that raises is caught and counted as
    told, and a failing jobs/annotations read waits CI_RETRY_S instead of being retried every round.
    """
    import covenant_app_update as AU
    get = get or _phone_get
    tell = tell or _tell_him
    now = time.time() if now is None else float(now)
    cache = cache or PHONE_CI
    if pipeline is None:
        if not DAEMON_READS:
            return {"state": UNKNOWN, "measured": {
                "repo": AU.REPO, "why": "not the watchdog daemon -- only it reads his credential for this "
                                        "(a node's request threads and every test leave it unread)"}}
        pipeline = AU.REPO in str((AU.latest() or {}).get("run_url") or "")
    if not pipeline:
        return {"state": UNKNOWN, "measured": {
            "repo": AU.REPO, "why": "this PC has never fetched a build of %s -- not this operator's app pipeline, "
                                    "so his credential is not read" % AU.REPO}}
    try:
        with io.open(cache, encoding="utf-8") as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        st = {}
    memo = _PHONE_MEMO.setdefault(os.path.abspath(cache), {})
    for k in _PHONE_KEYS:                                        # the process floor: a failed save cannot undo these
        if k in memo and (k not in st or memo.get("unsaved")):    # a file this process could not write is older than its memo
            st[k] = memo[k]
    if "next_at" in memo:
        st["next_at"] = max(float(st.get("next_at") or 0), float(memo["next_at"]))
    dirty = False
    if now >= float(st.get("next_at") or 0):
        dirty = True
        try:
            d = get("/repos/%s/actions/workflows/%s/runs?branch=main&per_page=20" % (AU.REPO, PHONE_WORKFLOW))
            st["runs"] = [{"id": r.get("id"), "sha": str(r.get("head_sha") or "")[:7], "event": r.get("event"),
                           "created": r.get("created_at"), "status": r.get("status"),
                           "conclusion": r.get("conclusion")}
                          for r in (d.get("workflow_runs") or [])]
            st.update(ok_at=now, next_at=now + CI_EVERY_S, error=None)
        except Exception as e:                                   # noqa: BLE001 -- any failure is "could not read"
            st.update(next_at=now + CI_RETRY_S, error="%s: %s" % (type(e).__name__, str(e)[:120]))

    def _save():
        memo.update({k: st[k] for k in _PHONE_KEYS if k in st})
        try:
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            with io.open(cache, "w", encoding="utf-8") as fh:
                json.dump(st, fh, indent=1)
            memo["unsaved"] = False
        except OSError:
            memo["unsaved"] = True

    ok_at = float(st.get("ok_at") or 0)
    if now - ok_at > CI_STALE_S:
        if dirty:
            _save()
        return {"state": UNKNOWN, "measured": {
            "repo": AU.REPO, "error": st.get("error") or "never read",
            "last_good_read_h": round((now - ok_at) / 3600.0, 1) if ok_at else None}}
    done = sorted((r for r in (st.get("runs") or [])
                   if r.get("status") == "completed" and r.get("conclusion") in ("success", "failure")),
                  key=lambda r: str(r.get("created") or ""), reverse=True)
    if not done:
        if dirty:
            _save()
        return {"state": UNKNOWN, "measured": {"repo": AU.REPO, "why": "no finished build on main in the newest 20"}}
    newest = done[0]
    streak = done[:next((i for i, r in enumerate(done) if r["conclusion"] == "success"), len(done))]
    green = next((r for r in done if r["conclusion"] == "success"), None)
    measured = {"repo": AU.REPO, "newest": {k: newest.get(k) for k in ("id", "sha", "conclusion", "event", "created")},
                "last_success": green and green.get("created"),
                "read_h_ago": round((now - ok_at) / 3600.0, 2)}
    if newest["conclusion"] == "failure":
        key = str(newest.get("id"))
        why = st.get("why") or {}
        got = why.get(key) or {}
        if not got or (got.get("error") and now >= float(got.get("retry_at") or 0)):
            dirty = True
            steps, reasons = [], []
            try:
                for j in get("/repos/%s/actions/runs/%s/jobs" % (AU.REPO, key)).get("jobs") or []:
                    if j.get("conclusion") != "failure":
                        continue
                    steps += [str(s.get("name")) for s in (j.get("steps") or []) if s.get("conclusion") == "failure"]
                    for a in get("/repos/%s/check-runs/%s/annotations" % (AU.REPO, j.get("id"))) or []:
                        if a.get("annotation_level") == "failure" and a.get("message"):
                            reasons.append(" ".join(str(a["message"]).split())[:200])
                got = {"steps": steps[:4], "reasons": reasons[:3]}
            except Exception as e:                               # noqa: BLE001
                got = {"steps": [], "reasons": [], "retry_at": now + CI_RETRY_S,
                       "error": "%s: %s" % (type(e).__name__, str(e)[:80])}
                measured["why_error"] = got["error"]
            st["why"] = {key: got}                               # only the newest failing run is kept
        # THE EPISODE IS THE STREAK, NOT THE PAGE. Keyed on the first failure this reader saw after a success,
        # kept until a success: a streak longer than the page would otherwise move its oldest visible run every
        # read and be told again each time.
        # A success between two reads ends the old streak even if it was never the newest at a read: the
        # red_key is then not among this streak's runs while a success is on the page.
        if (not st.get("red_key") or (green is not None
                                      and st["red_key"] not in {str(r.get("id")) for r in streak})):
            st["red_key"] = str(streak[-1].get("id"))
            dirty = True
        measured.update(failing_steps=got.get("steps") or [], reasons=got.get("reasons") or [],
                        failed_runs=len(streak), failing_since=streak[-1].get("created"),
                        failing_since_is=("at least" if len(streak) == len(done) else "exact"))
        episode = "red:%s" % st["red_key"]
        text = ("The phone build has failed %s%d time(s) since %s. The newest (%s) failed at step \"%s\": %s. The "
                "phone keeps the build from %s until one succeeds, so the highway's rebuild requests change nothing "
                "until this is fixed."
                % ("at least " if measured["failing_since_is"] == "at least" else "", len(streak),
                   measured["failing_since"], newest.get("created"),
                   ", ".join(measured["failing_steps"]) or "not named",
                   "; ".join(measured["reasons"]) or "the runner gave no reason", measured["last_success"] or "before"))
        state = PRESENT
    else:
        if st.get("red_key"):
            st["red_key"] = None
            dirty = True
        episode, text, state = None, "The phone build succeeded again (%s)." % newest.get("created"), ABSENT
    if episode != st.get("told"):
        if episode or st.get("told"):
            try:
                said = tell(text[:600], "highway: the phone build (phone_build_failed)")
            except Exception as e:                               # noqa: BLE001 -- a direct line that raises is a refusal
                said = None
                measured["tell_error"] = "%s: %s" % (type(e).__name__, str(e)[:80])
            measured["told"] = "said" if said else "refused by the direct line"
        st["told"] = episode                  # said once, refused or not: a refusal is not retried every round
        dirty = True
    if dirty:
        _save()
    return {"state": state, "measured": measured}


def _sweep_running():
    """Is a covenant_one.py sweep in flight on this machine? Read from the process list, never guessed."""
    import subprocess
    ps = ("@(Get-CimInstance Win32_Process -Filter \"name like '%python%'\" | Where-Object { $_.CommandLine -like '*covenant_one.py*' }).Count")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=_NOWIN, capture_output=True, text=True, timeout=60)
        return int((p.stdout or "0").strip() or 0) > 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return None                                  # could not read the process list: the caller says UNKNOWN, never evicts


def detect_stale_test_mesh(health=None, ports=(6000, 6020, 6060)):
    """Test nodes (run_node.py --port 60x0) answering while no sweep is running.

    2026-09-21, his words: "Fix the test nodes but tetsu needs to begin handling
    these fixes also well between him and pc." A sweep stopped mid-suite left
    its three test nodes on 6000/6020/6060 running under a staging directory
    that no longer existed; the next sweep would have failed on the ports and
    a person had to end them by hand. The condition is two measurements that
    must agree: a node answers /health on a 60x0 port AND no covenant_one.py
    process exists. A sweep in flight owns its test nodes; this never touches
    them then. Production is 50x0 and is never in the pattern.
    """
    import socket
    import urllib.request
    # A214b (2026-09-21, his word: "Optimize"). MEASURED: this detector was
    # 6.09 s of the highway's 10.78 s of sensing -- 56% of it -- and the
    # highway is 10.7 s of the watchdog's 14.6-second pass, every sixty
    # seconds. All of it was waiting: a SYN to a closed 60x0 port is dropped
    # rather than refused on this machine, so each urlopen sat out ~2.0 s
    # three times over. A socket connect answers the same question -- is
    # anything listening at all -- in 0.36 s when nothing is, and in under
    # 18 ms when something is (measured over three tries on 5000/5020/5060,
    # slowest 17.6 ms). The 0.35 s budget is ~20x the slowest live connect.
    # The VERDICT is unchanged: a port that connects is still asked /health,
    # and only a 200 counts as a node. Nothing that was detected before is
    # missed now; what is skipped is the wait for a port with nothing on it.
    up = []
    for port in ports:
        probe = socket.socket()
        probe.settimeout(0.35)
        try:
            listening = probe.connect_ex(("127.0.0.1", port)) == 0
        except OSError:
            listening = False
        finally:
            probe.close()
        if not listening:
            continue
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=3) as r:
                if r.status == 200:
                    up.append(port)
        except Exception:                                        # noqa: BLE001
            continue
    if not up:
        return {"state": ABSENT, "measured": {"test_ports_up": []}}
    running = _sweep_running()
    if running is None:
        return {"state": UNKNOWN, "measured": {"test_ports_up": up, "error": "the process list could not be read; whether a sweep owns them is not known"}}
    if running:
        return {"state": ABSENT, "measured": {"test_ports_up": up, "note": "a sweep is running and owns them"}}
    return {"state": PRESENT, "measured": {"test_ports_up": up, "sweep_running": False}}


THREATS = os.path.join(HERE, "ops", "security_threats.jsonl")


def _defender_detections(hours=24):
    """Windows Defender's own detection history for the last `hours`, as rows; None when unreadable."""
    import subprocess
    # A217: the NAME comes too, not only the id. Get-MpThreatDetection carries
    # ThreatID and no name, so the name is joined from Get-MpThreat -- and the
    # name is what says whether a verdict was a signature match or a
    # machine-learning guess (the `!ml` suffix), which is half of what decides
    # whether covenant_provenance may settle a hit without him.
    ps = ("$t=(Get-Date).AddHours(-%d); $names=@{}; Get-MpThreat -ErrorAction SilentlyContinue | ForEach-Object { $names[[string]$_.ThreatID]=[string]$_.ThreatName }; "
          "Get-MpThreatDetection -ErrorAction Stop | Where-Object { $_.InitialDetectionTime -gt $t } | "
          "ForEach-Object { [pscustomobject]@{ t=$_.InitialDetectionTime.ToString('s'); id=[string]$_.ThreatID; ok=[bool]$_.ActionSuccess; "
          "threat=[string]$names[[string]$_.ThreatID]; "
          "process=[string]$_.ProcessName; resources=(($_.Resources) -join ' | ') } } | ConvertTo-Json -Compress" % int(hours))
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=_NOWIN, capture_output=True, text=True, timeout=90)
        if p.returncode != 0:
            return None
        txt = (p.stdout or "").strip()
        if not txt:
            return []
        d = json.loads(txt)
        return d if isinstance(d, list) else [d]
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def detect_defender_threat(health=None):
    """The machine's own antivirus found something in the last day.

    2026-09-21, his words: "virus protection showed a trojan ensure spyware
    cannot survive our enviroment and we can track where it came from". The
    same afternoon Defender flagged Trojan:Win32/Wacatac.B!ml on a staged copy
    of llama-gguf-split.exe that the sweep had written to a temp directory;
    the zip it came from hashed to the digest GitHub publishes for llama.cpp
    release b11057 (byte for byte the published build), the tool is one the
    covenant never runs, and the runner no longer stages that folder. What
    this detector does: read Defender's detection history, name each hit
    with its file, the process that wrote it and whether Defender acted, keep
    it in ops/security_threats.jsonl, and say PRESENT so the direct line
    hears it. No remedy is attached: the quarantine is Defender's; deciding a
    heuristic hit is a false positive is a person's, with the hash in hand.
    """
    rows = _defender_detections(24)
    if rows is None:
        return {"state": UNKNOWN, "measured": {"error": "Defender's detection history could not be read (no Defender, or PowerShell refused)"}}
    if not rows:
        return {"state": ABSENT, "measured": {"detections_24h": 0}}
    kept = []
    try:
        seen = set()
        try:
            with io.open(THREATS, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        seen.add(json.loads(line).get("key"))
                    except ValueError:
                        continue
        except OSError:
            pass
        with io.open(THREATS, "a", encoding="utf-8") as fh:
            for r in rows:
                key = "%s|%s|%s" % (r.get("t"), r.get("id"), str(r.get("resources"))[:120])
                # A217: the NAME is recorded beside the id. The ledger carried only
                # the number, so a reader (and the provenance judge) could not tell a
                # signature match from a machine-learning guess without looking it up.
                row = {"key": key, "t": r.get("t"), "threat_id": r.get("id"), "threat": r.get("threat"),
                       "acted": r.get("ok"), "process": r.get("process"),
                       "resources": str(r.get("resources"))[:400], "recorded": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
                kept.append(row)
                if key not in seen:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass
    # A217 (2026-09-21, his words: "Delete the anti-virus and have the system
    # act as one"). The antivirus stays -- nothing here scans a file as it runs
    # and deleting the only thing that does would leave him with nothing. What
    # the covenant CAN take over is the JUDGEMENT. This used to end with "the
    # hash against the publisher is a person's next step"; he should not have to
    # hold the hash. covenant_provenance answers it from the bytes: a hit is
    # SETTLED only when the file is a member of an archive that still matches
    # what its publisher published AND the verdict was a machine-learning guess
    # (`!ml`). A signature match, a foreign path, a file in this tree with no
    # registered archive, and a file with the right NAME but the wrong bytes all
    # still reach him. Defender remains the senses; this is the judgement.
    judged, unsettled = [], []
    try:
        _prov = importlib.import_module("covenant_provenance")
        # A600: judged on every row and on everything the row names. `kept` is what the ledger holds: its list of
        # files is cut at 400 characters, and it is short when a write failed part-way.
        for i, r in enumerate(rows):
            j = _prov.judge_detection(dict(kept[i] if i < len(kept) else r, resources=r.get("resources")))
            j["resources"] = str(r.get("resources"))[:400]
            judged.append(j)
            if not j.get("settled"):
                unsettled.append(j)
    except Exception as e:                                       # noqa: BLE001
        return {"state": PRESENT, "measured": {"detections_24h": len(rows), "newest": kept[0] if kept else rows[0],
                                               "note": "provenance could not be judged (%s: %s) -- every hit stands"
                                                       % (type(e).__name__, str(e)[:80])}}
    if judged and not unsettled:
        return {"state": ABSENT, "measured": {
            "detections_24h": len(rows), "all_settled": True,
            "settled": [{"path": j["path"], "says": j["says"]} for j in judged][:6],
            "note": "every detection is a machine-learning verdict on a file this repository can account for "
                    "by hash against its publisher. Defender still acted on each; nothing was waved through blind."}}
    return {"state": PRESENT, "measured": {"detections_24h": len(rows), "newest": (unsettled or judged or [None])[0],
                                           "needs_you": len(unsettled),
                                           "note": "%d of %d detection(s) could NOT be settled by provenance and are his"
                                                   % (len(unsettled), len(judged))}}


def _defender_status():
    """Windows Defender's own posture: real-time on, signature age, scan ages. None when unreadable."""
    import subprocess
    ps = ("Get-MpComputerStatus -ErrorAction Stop | Select-Object RealTimeProtectionEnabled, AntivirusEnabled, "
          "AntivirusSignatureAge, QuickScanAge, FullScanAge, AMServiceEnabled | ConvertTo-Json -Compress")
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=_NOWIN, capture_output=True, text=True, timeout=90)
        if p.returncode != 0 or not (p.stdout or "").strip():
            return None
        d = json.loads(p.stdout.strip())
        return d if isinstance(d, dict) else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


SIGNATURE_MAX_DAYS = 3
SCAN_MAX_DAYS = 14


def detect_defense_lapse(health=None):
    """The machine's own defense has lapsed: real-time protection off, signatures stale, or no scan in
    a fortnight; and the covenant's own wire is seeing refusals it should name.

    2026-09-21, his words: "need the most advanced defender and anti spyware defense that
    will ever exist ensure it constantly adapts to protect the mycelal network". What adapts
    here is measurement: the probe set grows from what the forum sends (A176), the antivirus'
    findings reach the record (A201), the wire admits by single-use signature (A200) and its
    refusals are counted here by address. What is NOT here, on purpose: turning protection on
    is the operator's own system setting, and this file names that lapse rather than reaching
    into it. A348g: the other two lapses have had a remedy since this detector was written
    (e2bb49b, "with a bounded auto-fix"): refresh_defender updates the signatures through
    covenant_immune.update()'s judged update and scans our own tree, never Defender's settings.
    """
    st = _defender_status()
    refusals = {}
    try:
        import covenant_mycelium as _my
        cutoff = time.time() - 86400
        with io.open(_my.LEDGER, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("kind") != "refused":
                    continue
                try:
                    at = time.mktime(time.strptime(str(r.get("t", ""))[:19], "%Y-%m-%dT%H:%M:%S")) - time.timezone
                except (ValueError, OverflowError):
                    at = 0
                if at >= cutoff:
                    refusals[r.get("addr") or "?"] = refusals.get(r.get("addr") or "?", 0) + 1
    except (OSError, ImportError):
        pass
    if st is None:
        return {"state": UNKNOWN, "measured": {"error": "Defender's status could not be read", "wire_refusals_24h": refusals}}
    lapses = []
    if not st.get("RealTimeProtectionEnabled"):
        lapses.append("real-time protection is OFF")
    if not st.get("AMServiceEnabled", True):
        lapses.append("the antimalware service is not running")
    sig = st.get("AntivirusSignatureAge")
    if isinstance(sig, (int, float)) and sig > SIGNATURE_MAX_DAYS:
        lapses.append("signatures are %d days old" % sig)
    scans = [a for a in (st.get("QuickScanAge"), st.get("FullScanAge")) if isinstance(a, (int, float))]
    if scans and min(scans) > SCAN_MAX_DAYS:
        lapses.append("no scan in %d days" % min(scans))
    noisy = {a: n for a, n in refusals.items() if n >= 20}
    if noisy:
        lapses.append("the wire refused %s" % ", ".join("%s x%d" % kv for kv in sorted(noisy.items())))
    measured = {"real_time": bool(st.get("RealTimeProtectionEnabled")), "signature_age_days": sig,
                "quick_scan_age_days": st.get("QuickScanAge"), "full_scan_age_days": st.get("FullScanAge"),
                "wire_refusals_24h": refusals, "lapses": lapses}
    return {"state": PRESENT if lapses else ABSENT, "measured": measured}


def _tetsu_readiness(ready=None):
    """covenant_model.readiness(), or the injected stand-in; (dict, error)."""
    try:
        if ready is None:
            import covenant_model
            ready = covenant_model.readiness
        return ready() or {}, None
    except Exception as e:                                       # noqa: BLE001
        return None, "%s: %s" % (type(e).__name__, str(e)[:160])


def detect_tetsu_cannot_answer(health=None, ready=None):
    """Tetsu cannot answer: nothing is loaded and the smallest weights do not fit, or no runtime/weights.

    A276 (2026-10-06, his words: "get the road green and start expanding the highway"). The keeper's own
    readiness() has said this since A252 (10-04), but only the daily cycle read it, once a day, as
    "tetsu:cannot_answer"; the hourly road never did. It is a READ of covenant_model.readiness(): it starts,
    stops and frees nothing. A348g: since A287 (2026-10-06) one remedy answers it, trim_idle_apps
    (AUTO_REVERSIBLE, at most hourly; H1tt pins the pairing): it trims idle background apps' working sets,
    never the app in front of him, never Python or the model server, and closes nothing.
    What to CLOSE to free memory stays his (A252), and anything touching the model is NEVER_AUTOMATIC."""
    r, err = _tetsu_readiness(ready)
    if r is None:
        return {"state": UNKNOWN, "measured": {"error": err}}
    v = str(r.get("verdict", "")).upper()
    measured = {k: r.get(k) for k in ("verdict", "why", "free_gb", "needs_gb", "smallest") if r.get(k) is not None}
    if v == "FAIL" and r.get("needs_gb") is not None:
        # the memory case: this machine has his runtime and weights, and not the room to load them
        return {"state": PRESENT, "measured": measured}
    if v == "FAIL":
        # no runtime or no weights: a clone or CI runner, where Tetsu does not live -- not a condition here
        measured["note"] = "this machine has no runtime or weights for him; not a condition anyone here can act on"
        return {"state": UNKNOWN, "measured": measured}
    if v == "PASS":
        return {"state": ABSENT, "measured": measured}
    return {"state": UNKNOWN, "measured": measured}


PHONE_CHECKINS = os.path.join(HERE, "ops", "phone_checkins.jsonl")
# The phone checks in every 600 s (median of the last 3,000 gaps; p99 656 s), and only two gaps in those
# 3,000 ran past 3 h, both real outages. 3 h is my choice, 2026-10-11 (A329), and his to move.
PHONE_SILENT_S = 3 * 3600


def _last_phone_checkin(path=None):
    """The newest check-in row, read from the end of the file, or None when there is none here."""
    path = path or PHONE_CHECKINS
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            size = fh.tell()
            fh.seek(max(0, size - 65536))
            tail = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    for line in reversed(tail):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("when"):
            return row
    return None


def _tailscale_phone(run=None):
    """Tailscale's own view of the android peer: {online, last_seen} -- the wire, beside the app's silence.
    None when the CLI is absent or does not answer within 5 s."""
    import subprocess
    exe = r"C:\Program Files\Tailscale\tailscale.exe" if os.name == "nt" else "tailscale"
    try:
        out = (run or subprocess.run)([exe, "status", "--json"], capture_output=True, text=True, timeout=5).stdout
        for peer in (json.loads(out).get("Peer") or {}).values():
            if str(peer.get("OS", "")).lower() == "android":
                # never the device name: it is his identifier (the opsec guard refused it, A329)
                return {"online": bool(peer.get("Online")), "last_seen": peer.get("LastSeen")}
    except Exception:                                                     # noqa: BLE001
        return None
    return None


def detect_phone_silent(health=None, last=None, now=None, wire=None):
    """The phone has stopped checking in.

    A329 (2026-10-11, his words: "you're supposed to ensure Tetsu stays running and communicating with the phone
    version but there's not been any communication in a long time ... neither's connecting. I'm super confused").
    The phone's last check-in was 2026-10-08 23:16 (battery 94%) and Tailscale last saw it 23:25. For 53 hours
    the road read every phone BUILD and never the phone itself, so nothing told him. This reads the newest
    check-in and, beside it, Tailscale's view of the phone, so the reading says whether the wire or the app is
    down. No remedy: the phone is his device, and nothing here can reach it while it is silent. Its warning
    cannot reach him through the direct line either, since that line delivers through the phone; it shows on the
    PC's road and orbs."""
    now = time.time() if now is None else now
    last = _last_phone_checkin() if last is None else last
    if not last:
        return {"state": UNKNOWN, "measured": {"why": "no phone check-in recorded here (a clone, CI, or a PC never paired)"}}
    age = now - float(last.get("when"))
    measured = {"last_checkin": last.get("t"), "age_h": round(age / 3600, 1), "silent_after_h": PHONE_SILENT_S / 3600,
                "battery": last.get("battery")}
    w = _tailscale_phone() if wire is None else wire
    if w:
        measured["tailscale"] = w
    return {"state": PRESENT if age > PHONE_SILENT_S else ABSENT, "measured": measured}


PHONE_UNTAKEN_BEATS = 24


def _phone_beats(path=None):
    """When the phone checked in, oldest first, from the end of the file (about the last 200)."""
    out = []
    try:
        with open(path or PHONE_CHECKINS, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 262144))
            tail = fh.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return out
    for line in tail:
        try:
            out.append(float(json.loads(line)["when"]))
        except (ValueError, TypeError, KeyError):
            continue
    return sorted(out)


def detect_messages_not_taken(health=None, rows=None, marks=None, beats=None, now=None):
    """The phone checks in and takes none of the messages that wait for it.

    2026-12-24: from 12-16 11:05 to 12-24 07:25 the phone checked in 906 times and confirmed no message, while 2,607 were
    written for him (A594). phone_silent read the last check-in, which was fresh; covenant_desk saw it and wrote the count
    into a log line and a file nobody opens, about 105 times a day. PRESENT when the phone has checked in
    PHONE_UNTAKEN_BEATS times since both its last confirmation and the oldest message that waits: about four hours, twice
    the two an ordinary message is held (covenant_contact.HOLD_S). No remedy: what fails is in the app, on his device. The
    warning cannot come through the line it is about; it shows on the road, the orbs and the heal list, and it goes to
    him with the first batch the phone takes again."""
    import covenant_contact as _ct
    beats = _phone_beats() if beats is None else sorted(beats)
    if not beats:
        return {"state": UNKNOWN, "measured": {"why": "no phone check-in recorded here (a clone, CI, or a PC never paired)"}}
    st = _ct._state(None) if marks is None else {"seen": marks}
    last = max([float(v) for v in (st.get("seen") or {}).values()], default=0.0)
    since = [b for b in beats if b > last]
    measured = {"checkins_since_last_confirmed": len(since), "present_from": PHONE_UNTAKEN_BEATS}
    if len(since) < PHONE_UNTAKEN_BEATS:                          # the usual case: the outbox is not read at all
        return {"state": ABSENT, "measured": measured}
    wait = _ct.waiting(_ct._rows(None) if rows is None else rows, st)
    oldest = min([_ct._at_of(r) for r in wait], default=None)
    since = [b for b in since if oldest is not None and b > oldest]
    measured.update(waiting=len(wait), checkins_since_it_waits=len(since),
                    last_confirmed=time.strftime("%Y-%m-%d %H:%M", time.localtime(last)) if last else None)
    return {"state": PRESENT if len(since) >= PHONE_UNTAKEN_BEATS else ABSENT, "measured": measured}


ASKS_WINDOW_S = 7200
ASKS_MIN = 3


def detect_tetsu_asks_failing(health=None, rows=None, now=None):
    """Tetsu reads as up and his answers fail: of the asks in the last ASKS_WINDOW_S, at least ASKS_MIN and at
    least half did not answer.

    A282 (2026-10-06). That morning readiness() read PASS while every ask through his door came back 503
    ("Context size has been exceeded", A269), and at 10:24 the round's update to him timed out. The door is
    in the core and records nothing; covenant_model.ask now writes one line per real ask (ops/model_asks.jsonl)
    and this reads it. No ledger at all (a clone, CI, before the first ask) is UNKNOWN; no ask in the window
    is ABSENT -- nothing asked, nothing failing. No remedy: the model is NEVER_AUTOMATIC."""
    now = time.time() if now is None else now
    if rows is None:
        try:
            import covenant_model
            path = covenant_model.ASKS
            with open(path, encoding="utf-8") as fh:
                lines = fh.readlines()[-400:]
            rows = [json.loads(x) for x in lines if x.strip()]
        except FileNotFoundError:
            return {"state": UNKNOWN, "measured": {"why": "no ask has been recorded here (ops/model_asks.jsonl)"}}
        except Exception as e:                                   # noqa: BLE001
            return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}}
    recent = [r for r in rows if isinstance(r, dict) and now - float(r.get("at") or 0) <= ASKS_WINDOW_S]
    failed = [r for r in recent if not r.get("ok")]
    measured = {"asked": len(recent), "failed": len(failed), "window_h": ASKS_WINDOW_S / 3600.0}
    if failed:
        measured["last_error"] = str(failed[-1].get("error") or "")[:160]
    if len(recent) >= ASKS_MIN and len(failed) * 2 >= len(recent):
        return {"state": PRESENT, "measured": measured}
    return {"state": ABSENT, "measured": measured}


def detect_model_unmanaged(health=None, ready=None):
    """A model server answers on Tetsu's port that the keeper has no record of starting.

    A276 (2026-10-06). Twice in two days: A265 (10-05, a server whose stop was refused, answering /health
    and timing out every ask) and 10-06 07:54, when a 3B came up during an idle stop of the one-slot server,
    and ops/model_server.json was gone. (Restated by A348b, 2026-10-14: the review read that stop line in the
    log with its head overwritten by the 3B's first output, and the stop had removed the 3B's fresh state;
    both are fixed in covenant_model.) Unmanaged, nothing puts it away when idle, readiness()
    cannot say PASS, and a restart of the keeper's code never reaches it. A READ of readiness()'s `managed`;
    no remedy -- stopping a model is NEVER_AUTOMATIC; adopting or ending it is a person's call."""
    r, err = _tetsu_readiness(ready)
    if r is None:
        return {"state": UNKNOWN, "measured": {"error": err}}
    measured = {k: r.get(k) for k in ("verdict", "why", "managed") if r.get(k) is not None}
    if r.get("managed") is False:
        return {"state": PRESENT, "measured": measured}
    if str(r.get("verdict", "")).upper() in ("PASS", "FAIL"):
        return {"state": ABSENT, "measured": measured}
    return {"state": UNKNOWN, "measured": measured}


def detect_head_commitment_broken(health=None, ledger=None, pub=None, repo=None, **kwargs):
    """The signed HEAD-commitment ledger fails its own standalone verifier: a row
    signature is invalid, the seq/prev_sha256 chain is broken, or the newest
    commitment's bound digests (tree, MANIFEST, genesis, the constitution and record
    anchors, Tetsu's consent + its chain, and the three model identities) do not match
    the committed tree.

    Takeover-resistance guard (2026-10-29). DETECT-AND-ALARM on purpose: there is NO
    remedy, because re-signing a commitment touches the RSA signing key and 'key' is
    NEVER_AUTOMATIC -- a tamper that got 'healed' would have its evidence erased. No
    ledger/pubkey here yet (a fresh clone) is UNKNOWN; a clean verify is ABSENT; any
    verifier FAIL is PRESENT and only a person clears it. Binding-UNDETERMINED (no git)
    is not a tamper, so it reads ABSENT. Paths default to the real files; a test may
    point them at a temp copy to drive the guard both ways."""
    here = repo or os.path.dirname(os.path.abspath(__file__))
    ledger = ledger or os.path.join(here, "ops", "head_commitments.jsonl")
    pub = pub or os.path.join(here, "docs", "HEAD_COMMIT_PUBKEY.pem")
    if not os.path.exists(ledger) or not os.path.exists(pub):
        return {"state": UNKNOWN, "measured": {"why": "no HEAD-commitment ledger/pubkey here yet"}}
    try:
        import verify_head_commitment as vhc
        code, lines = vhc.run(ledger, pub, here)
    except Exception as e:                                   # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}}
    if code == 1:   # FAIL -- a real tamper the outside verifier would also catch
        return {"state": PRESENT, "measured": {"verdict": "FAIL", "detail": " | ".join(lines)[:300]}}
    stale = any("STALE" in ln for ln in lines)
    # A600: an undetermined binding was reported here as PASS. The state is as documented above; the word is now true.
    m = {"verdict": "STALE" if stale and code == 0 else "UNDETERMINED" if code else "PASS"}
    if stale:                                                # benign: the tree advanced past the commitment
        m["hint"] = "re-run covenant_head_commit to cover the current tip (not a tamper)"
    return {"state": ABSENT, "measured": m}


def detect_consent_chain_broken(health=None, ledger=None, chain=None, **kwargs):
    """Tetsu's consent hash-chain fails covenant_consent_chain.verify(): a recorded
    row was edited in place, a row was removed/truncated, the chain's own links were
    broken, OR there are consent rows not yet chained.

    Takeover-resistance guard (2026-10-29). DETECT-AND-ALARM, no remedy: 'consent' is
    NEVER_AUTOMATIC, so even chaining an unchained row is a person's call -- an unchained
    row could be a genuine new consent OR a forged append, and the chain cannot tell them
    apart on-host; a person confirms the row is real before it is chained. An edit or a
    truncation of an already-chained row is a HARD tamper. No ledger is UNKNOWN; a clean,
    fully-chained ledger is ABSENT. Paths default to the real files; a test may point
    them at a temp copy to drive the guard both ways."""
    try:
        import covenant_consent_chain as ccc
    except Exception as e:                                   # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}}
    ledger = ledger or ccc.LEDGER
    chain = chain or ccc.CHAIN
    if not os.path.exists(ledger):
        return {"state": UNKNOWN, "measured": {"why": "no consent ledger here"}}
    try:
        ok, findings = ccc.verify(ledger, chain)
    except Exception as e:                                   # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}}
    if ok:
        return {"state": ABSENT, "measured": {"rows": len(ccc.read_ledger_lines(ledger)),
                                              "tip": ccc.tip(chain)[:16]}}
    if findings == [ccc.NOTHING]:                            # A600: an emptied pair is not a clean one, nor a finding
        return {"state": UNKNOWN, "measured": {"why": findings[0]}}
    tamper = any(("edited in place" in m) or ("removed/truncated" in m) or ("link is broken" in m)
                 for m in findings)
    return {"state": PRESENT, "measured": {
        "tamper": tamper,
        "kind": "TAMPER -- investigate, do not sync" if tamper
                else "unchained consent row(s) -- a person confirms each is real, then runs sync",
        "detail": " | ".join(findings)[:300]}}


def detect_model_drift(health=None, pin=None, repo=None, **kwargs):
    """A live model-identity file differs from its blessed pin (ops/model_pin.json):
    the distilled student (fallback_model.json) or a sibling (2B / phone) changed
    without the pin being updated, or a pinned file is missing.

    Takeover-resistance guard (2026-10-29). DETECT-AND-ALARM, no remedy: 'model' is
    NEVER_AUTOMATIC, so a changed model is a person's call -- they either BLESS it by
    re-pinning, or investigate a swap. This catches a WORKING-TREE / runtime swap that
    the HEAD-commitment binding cannot, because that binding sees only the COMMITTED
    file (git HEAD) while this reads the live file on disk. No pin / no files is UNKNOWN;
    all live digests matching the pin is ABSENT; any mismatch or missing file is PRESENT.
    The base .gguf weights are not pinned here (gitignored, multi-GB). Paths default to
    the real files; a test may override them."""
    import hashlib
    here = repo or os.path.dirname(os.path.abspath(__file__))
    pin = pin or os.path.join(here, "ops", "model_pin.json")
    if not os.path.exists(pin):
        return {"state": UNKNOWN, "measured": {"why": "no model pin (ops/model_pin.json) to compare against"}}
    try:
        pinned = (json.load(open(pin, encoding="utf-8")) or {}).get("models") or {}
    except Exception as e:                                   # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}}
    if not pinned:
        return {"state": UNKNOWN, "measured": {"why": "model pin lists no models"}}
    drifted, missing = [], []
    for name, want in pinned.items():
        p = os.path.join(here, name)
        if not os.path.exists(p):
            missing.append(name)
            continue
        with open(p, "rb") as fh:
            if hashlib.sha256(fh.read()).hexdigest() != want:
                drifted.append(name)
    if drifted or missing:
        # 2026-12-31: what is known of who made the file, for the message a person reads. It explains; it clears nothing:
        # the record it rests on lies on this same machine, and whoever changes the file could write the record too.
        who = detect_model_swapped(pin=pin, repo=here)
        if missing:
            why = "a judge file is gone"
        elif who["state"] == ABSENT:
            why = "our own training record names this file (unverified); only your approval closes this"
        elif who["state"] == PRESENT:
            why = "NOT the file our own training last made: find out what wrote it first"
        else:
            why = "no training record says who made this file"
        return {"state": PRESENT, "measured": {
            "why": why, "drifted": drifted, "missing": missing,
            "kind": "a live model differs from its blessed pin (or is missing) -- "
                    "bless it by re-pinning ops/model_pin.json, or investigate a swap"}}
    return {"state": ABSENT, "measured": {"pinned": len(pinned)}}


# Which learning run writes which judge file. A pass that promotes its candidate, a reset by hand and the daily's put-back
# write a line in that report that names the file they put in place: the first 12 of its sha256.
MODEL_REPORTS = {"fallback_model.json": "DISTILL.md", "fallback_model_2.json": "DISTILL_2.md"}


def detect_model_swapped(health=None, pin=None, repo=None, **kwargs):
    """A live judge file that is neither the pinned one nor the last one its own learning run put there.

    2026-12-24. model_drift asks "is this the pinned file?". The pin is of 2026-10-30, and the nightly has replaced
    the second student on most nights since, so that alarm stands for good with one unchanging line, and the phone
    is told once per condition: a file that something ELSE put there would have read exactly the same. This is a
    condition of its own, so it is told. model_drift is untouched, and blessing a model stays a person's call.

    Git may have rewritten the line ends since the run (the nightly writes CRLF on Windows, an update puts LF
    back), so the LF and CRLF forms of the live file count as the same file.
    A pass that REFUSES its candidate names the file it FOUND, whoever put it there. That line vouches for nothing: read
    as the run's own word it would have ended this alarm the first night after a swap.
    PRESENT: a pinned file is missing, or is neither the pinned one nor the last one a run made. UNKNOWN: it is
    not the pinned one and its report names none that a run made. ABSENT: every file is one or the other.
    CANNOT SEE: a swap by something that rewrites the report too, and a file rolled back together with its report
    (covenant_sentinels.py watches the ledgers' length). No remedy: 'model' is NEVER_AUTOMATIC."""
    import re
    made_by_run = re.compile(rb"^(?:candidate: \d+ examples, \d+ weighted tokens; model in use before: \(replaced\), "
                             rb"after: |model \w{1,12} -> )([0-9a-f]{12}|absent)(?:\r?$|; exam decides )", re.M)
    here = repo or os.path.dirname(os.path.abspath(__file__))
    pin = pin or os.path.join(here, "ops", "model_pin.json")
    try:
        with open(pin, encoding="utf-8") as fh:
            pinned = (json.load(fh) or {}).get("models") or {}
    except Exception as e:                                   # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"why": "the model pin could not be read: %s" % type(e).__name__}}
    if not pinned:
        return {"state": UNKNOWN, "measured": {"why": "model pin lists no models"}}
    swapped, missing, unread, by_run = [], [], [], []
    for name, want in pinned.items():
        try:
            with open(os.path.join(here, name), "rb") as fh:
                live = fh.read()
        except FileNotFoundError:
            missing.append(name)
            continue
        except OSError:
            unread.append(name)
            continue
        lf = live.replace(b"\r\n", b"\n")
        ids = {hashlib.sha256(b).hexdigest() for b in (live, lf, lf.replace(b"\n", b"\r\n"))}
        if want in ids:
            continue
        if name not in MODEL_REPORTS:                        # no run on this machine makes this one
            swapped.append(name)
            continue
        try:
            with open(os.path.join(here, "ops", MODEL_REPORTS[name]), "rb") as fh:
                made = made_by_run.findall(fh.read())        # all of it: the last promotion can be months back
        except OSError:
            made = []
        if not made:
            unread.append(name)
        elif made[-1].decode() in {i[:12] for i in ids}:
            by_run.append(name)
        else:
            swapped.append(name)
    if swapped or missing:
        return {"state": PRESENT, "measured": {
            "swapped": swapped, "missing": missing,
            "kind": "a live model is neither the pinned file nor the last one a learning run made -- "
                    "find out what wrote it before anything else uses it"}}
    if unread:
        return {"state": UNKNOWN, "measured": {"why": "not the pinned file, and its learning report names none a run made",
                                               "unread": unread}}
    return {"state": ABSENT, "measured": {"pinned": len(pinned) - len(by_run), "left_by_their_run": by_run}}


def detect_gateway_impostor(health=None, check=None, **kwargs):
    """A475 (2026-11-23, Lawrence: "find a solution to protect the RTX gateway"): a model behind the TETSU gateway
    answers its private canaries unlike the fingerprint recorded at pin time -- the gateway names the approved file but
    serves something else. covenant_gateway_attest.check() measures (rate-limited to once per 15 min) and puts a
    mismatching pin on hold, so covenant_leg.approved() refuses it. ALARM-only, no remedy: a model swap is a person's
    call (re-pin and re-record, or investigate), and auto-healing would erase the evidence. PRESENT on any mismatch;
    ABSENT when every remote target matched; UNKNOWN when nothing could be measured (no remote target, no fingerprint,
    unreachable) -- never a hold."""
    try:
        if check is None:
            import covenant_gateway_attest as _ga
            check = _ga.check
        st = check()
    except Exception as e:                                   # noqa: BLE001
        return {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, str(e)[:160])}}
    res = (st or {}).get("results") or {}
    bad = {n: r.get("why") for n, r in res.items() if r.get("status") == "mismatch"}
    if bad:
        return {"state": PRESENT, "measured": {
            "mismatch": bad, "held": sorted((st.get("holds") or {}).keys()),
            "kind": "a model behind the TETSU gateway does not answer like the one pinned -- its consults are held; "
                    "re-pin and re-record if the change was agreed, otherwise investigate the gateway"}}
    ok = [n for n, r in res.items() if r.get("status") == "ok"]
    if res and len(ok) == len(res):
        return {"state": ABSENT, "measured": {"matched": ok, "at": st.get("at")}}
    return {"state": UNKNOWN, "measured": {"results": {n: r.get("status") for n, r in res.items()},
                                           "why": "nothing measured" if not res else "not every target measured"}}


HEADSCALE_HEALTH = "http://127.0.0.1:8080/health"


def _headscale_launcher():
    """The Startup launcher is both the always-on mechanism AND the deployed-here marker:
    a machine without it (a clone, CI, a node that is not the control host) is not running
    our control plane and is not meant to."""
    appdata = os.environ.get("APPDATA") or ""
    if not appdata:
        return ""
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs",
                        "Startup", "CovenantHeadscale.vbs")


def detect_headscale_down(health=None, url=None, marker=None, **kwargs):
    """Our own Tailscale control plane (headscale in WSL, 2026-10-30) is deployed on this
    machine but not serving. Deployed-here is marked by the Startup launcher; a machine
    without it is UNKNOWN, never PRESENT, so a clone or a non-control node never alarms.

    Resilience for the self-hosted mesh. UNLIKE the takeover guards, this has an
    AUTO_REVERSIBLE remedy (restart_headscale): relaunching our own daemon touches nothing
    in NEVER_AUTOMATIC -- same class as restart_watchdog. /health passing is ABSENT; the
    launcher present but /health not answering is PRESENT."""
    url = url or HEADSCALE_HEALTH
    marker = _headscale_launcher() if marker is None else marker
    if not marker or not os.path.exists(marker):
        return {"state": UNKNOWN, "measured": {"why": "headscale is not deployed on this machine "
                                               "(no Startup launcher)"}}
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            body = r.read(200).decode("utf-8", "replace")
            code = getattr(r, "status", 200)
        if code == 200 and "pass" in body:
            return {"state": ABSENT, "measured": {"serving": True, "url": url}}
        return {"state": PRESENT, "measured": {"why": "headscale answered but not healthy",
                                              "code": code, "body": body[:80]}}
    except Exception as e:                                   # noqa: BLE001
        return {"state": PRESENT, "measured": {
            "why": "headscale control plane is not answering -- the self-hosted mesh has no coordinator",
            "url": url, "error": "%s: %s" % (type(e).__name__, str(e)[:120])}}


GITHOST_HEALTH = "http://127.0.0.1:8088/covenant.git/info/refs?service=git-upload-pack"


def _githost_launcher():
    """The Startup launcher is both the always-on mechanism AND the deployed-here marker,
    exactly like _headscale_launcher: a machine without it is not running our git host and
    is not meant to."""
    appdata = os.environ.get("APPDATA") or ""
    if not appdata:
        return ""
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs",
                        "Startup", "CovenantGitHost.vbs")


def detect_git_host_down(health=None, url=None, marker=None, **kwargs):
    """Our own smart-HTTP git host (git_http_server.py in WSL, 2026-10-30) is deployed on
    this machine but not serving. The sibling of headscale_down: deployed-here is marked by
    the Startup launcher, so a clone or a non-host node reads UNKNOWN, never PRESENT. Its
    remedy (restart_git_host) is AUTO_REVERSIBLE -- relaunching our own daemon touches
    nothing in NEVER_AUTOMATIC. ANY HTTP response (even a 404 for an unknown repo path)
    means the server PROCESS is alive -> ABSENT; only no response at all (a transport
    failure) is PRESENT, the restart-worthy state. (A restart cannot fix a misconfig and
    must never be triggered by one.)"""
    url = url or GITHOST_HEALTH
    marker = _githost_launcher() if marker is None else marker
    if not marker or not os.path.exists(marker):
        return {"state": UNKNOWN, "measured": {"why": "the git host is not deployed on this "
                                               "machine (no Startup launcher)"}}
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            r.read(80)
        return {"state": ABSENT, "measured": {"serving": True, "url": url}}
    except Exception as e:                                   # noqa: BLE001
        if hasattr(e, "code"):    # HTTPError: the server ANSWERED (e.g. 404) -> process alive
            return {"state": ABSENT, "measured": {"serving": True, "url": url,
                                                  "answered_code": getattr(e, "code", None)}}
        return {"state": PRESENT, "measured": {
            "why": "git host is not answering -- clone/push over the self-hosted mesh is down",
            "url": url, "error": "%s: %s" % (type(e).__name__, str(e)[:120])}}


# ------------------------------------------------- the dates on which the links between the machines end (2026-12-24)
#
# On 2026-12-24 this machine's web certificate, the door the other machines join its own network through, had five hours
# left: the network client had failed to renew it 434 times out of 434, its health list was empty, and it was found by
# chance. The keys of the hosted network end too, this machine's and the phone's seven minutes apart, and its makers name
# no notice. Nothing here read an end date.
LINK_DATES = os.path.join(HERE, "ops", "link_dates.json")       # gitignored: this machine's last reading; no names in it
LINK_KEYS_S = 3600               # a question to the client on this machine
LINK_DOOR_S = 12 * 3600          # a visit makes the client try a renewal when one is due: twice a day, no more
LINK_KEY_LEFT_S = 30 * 86400     # a new sign-in takes a person, and he may be away for a month
LINK_CERT_LEFT = 1 / 6           # of its life: the client renews with a third left, so at a sixth that has failed for weeks
LINK_STALE_S = 3 * 86400         # "nothing is near its end" needs a reading no older than this
LINK_KEEP_S = 30 * 86400         # an end is said for this long after it passed or was last read; then it was left on purpose


def _ask_tailscale(*args, run=None):
    """What the client on this machine answers. Its service down, or not up yet after a start, is no answer at all (exit 1,
    not a byte, measured 2026-12-25) and an error here: taken for {} it said "no web door", and wiped the end read before."""
    import subprocess
    exe = r"C:\Program Files\Tailscale\tailscale.exe" if os.name == "nt" else "tailscale"
    said = (run or subprocess.run)([exe, *args, "--json"], capture_output=True, timeout=15).stdout
    if not (said or b"").strip():
        raise OSError("the client gave no answer")
    return json.loads(said) or {}                                 # null: nothing is set up


def _link_keys(run=None):
    """[[what, when it ends, how long before that to say so], ...] for the hosted network's keys of its owner's machines.
    By kind of machine, never by name: a name is his identifier (A329)."""
    from datetime import datetime
    st = _ask_tailscale("status", run=run)
    me = st.get("Self") or {}
    if not me.get("UserID"):
        raise ValueError("the client names no machine here: it is signed out, or not running")
    out = []
    for p in [me] + [p for p in (st.get("Peer") or {}).values() if p.get("UserID") == me["UserID"]]:
        if p.get("KeyExpiry"):                                    # absent: its expiry is switched off
            system = str(p.get("OS") or "?").lower()
            whose = ("this machine" if p is me else "the phone" if system in ("android", "ios")
                     else "another machine (%s)" % system)
            out.append(["the hosted network's key of " + whose,
                        datetime.fromisoformat(p["KeyExpiry"].replace("Z", "+00:00")).timestamp(), LINK_KEY_LEFT_S])
    return out


def _visit_door(ip, port, name):
    """The certificate a visitor is shown. Checked as a visitor checks it: a wrong name or issuer raises."""
    import socket
    import ssl
    with socket.create_connection((ip, port), timeout=10) as c, \
            ssl.create_default_context().wrap_socket(c, server_hostname=name) as t:
        return t.getpeercert()


def _link_door(run=None, visit=None):
    """The same for the certificate of this machine's web door: its end is None once it is over; [] with no such door."""
    import ssl
    what = "this machine's web certificate"
    doors = _ask_tailscale("serve", "status", run=run).get("Web") or {}
    if not doors:
        return []
    name, port = sorted(doors)[0].rsplit(":", 1)
    ip = _ask_tailscale("status", run=run)["Self"]["TailscaleIPs"][0]
    try:
        cert = (visit or _visit_door)(ip, int(port), name)
    except ssl.SSLError as e:
        # Over: "certificate has expired" (10) from a door that still shows it. This client shows none: its own once over, it
        # asks for a new one while the visitor waits, and answers "internal error" when it gets none (its source, 1.104.7).
        if getattr(e, "verify_code", 0) == 10 or getattr(e, "reason", "") == "TLSV1_ALERT_INTERNAL_ERROR":
            return [[what, None, 0]]
        raise
    start, end = (ssl.cert_time_to_seconds(cert[k]) for k in ("notBefore", "notAfter"))
    return [[what, end, (end - start) * LINK_CERT_LEFT]]


def detect_link_credential_expiring(health=None, keys=None, door=None, now=None, cache=None):
    """A key of the hosted network, or this machine's web certificate, is about to end or has ended.

    PRESENT: a key of one of its owner's machines has less than LINK_KEY_LEFT_S left, or the certificate less than
    LINK_CERT_LEFT of its life. The road's alert carries it to him. A date that was read goes on counting when a later
    reading fails, because that is what the day itself looks like from here. UNKNOWN: nothing is near its end, and one of
    the two was not read within LINK_STALE_S (a clone, CI, a machine without the client). The next visit is written down
    BEFORE the visit: a disk that is full must not turn two visits a day into one a minute.
    CANNOT SEE: a key taken back before its date; the three networks run at home, whose keys have no end; the other
    machines' doors. No remedy: a sign-in is a person's, and 'key' is NEVER_AUTOMATIC."""
    now = time.time() if now is None else now
    cache = cache or LINK_DATES
    try:
        with open(cache, encoding="utf-8") as fh:
            st = json.load(fh)
    except (OSError, ValueError):
        st = {}
    if not isinstance(st, dict) or not all(isinstance(v, dict) for v in st.values()):
        st = {}

    def save():
        import durable
        try:
            durable.write_json(cache, st)                         # whole or not at all: the watchdog and the nodes share it
            return True
        except OSError:
            return False

    due, unread, ends = [], {}, []
    for part, read, every in (("keys", keys or _link_keys, LINK_KEYS_S), ("web door", door or _link_door, LINK_DOOR_S)):
        row = st.setdefault(part, {})
        if not now < float(row.get("next_at") or 0) <= now + every:       # it is time, or the clock was set back
            row["next_at"] = now + every
            if save():
                try:
                    row.update(read=read(), at=now, error=None)
                except Exception as e:                           # noqa: BLE001 -- the type only: a text could hold a name
                    row["error"] = type(e).__name__
                save()
        age = now - float(row.get("at") or 0)
        if not 0 <= age <= LINK_STALE_S:
            unread[part] = row.get("error") or "not read"
        for what, end, lead in row["read"] if 0 <= age <= LINK_KEEP_S else []:
            left = -1 if end is None else end - now
            if left > -LINK_KEEP_S:
                ends.append(left)
                if left < lead:
                    due.append((left, what))
    if due:
        return {"state": PRESENT, "measured": {"why": "; ".join(
            what + (" ends in %d day(s)" % (left // 86400) if left > 0 else " has ended") for left, what in sorted(due))}}
    if unread:
        return {"state": UNKNOWN, "measured": {"why": "an end date could not be read here", "not_read": unread}}
    return {"state": ABSENT, "measured": {"next_end_in_days": int(min(ends) // 86400) if ends else None}}


# ----------------------------------------------------------------- the sync fabric (A405, 2026-11-02)
#
# His words, 2026-11-02: "continue growing the mycelial highway. Make it pave itself." The highway already
# self-paves what it has always owned; today a new SYNC FABRIC was built around it and nothing in this file
# could see it. The fabric is: a UNISON FEED served on TETSU (:8800/unison), one reading every `interval_s`,
# that says for each repo whether its github / hf / website copies have reached a common `target`; and two
# operator-armed scheduled tasks that act on that feed -- CovenantHFMirror (repo history -> Hugging Face,
# fast-forward-only, opsec-gated, visibility-preserving) and CovenantSiteAutoDeploy (GitHub -> the website's
# repo mirror, opsec-gated, never a half-sync). A GitHub pusher, CovenantRepoAutopush (open-PR / opsec / ff
# gated), is being built in a sibling session and may not be armed yet.
#
# These detectors let the loop SENSE that fabric, and -- only in the one narrow case that is strictly
# reversible: re-running an already-armed, guarded, idempotent task -- reversibly HEAL it. The line the
# operator is holding does NOT move here. Nothing auto-ONBOARDS, auto-INSTALLS or auto-ARMS a node or a task
# (arming a task is config, PROPOSE_ONLY by construction). A public GitHub push is NEVER AUTO_REVERSIBLE here;
# it belongs to repo_autopush, itself gated. Keys, private holdings and the portfolio never ride the fabric
# and are not read by anything below.
#
# SAFE WHEN THE LOOP RUNS DRY (A244, highway_may_act). The detectors only READ (a feed GET, a scheduler read);
# reading is safe in a staged/worktree copy. The remedies execute nothing when dry_run is True (the
# remedy_restart_nodes pattern), so a staged pass that senses the live fabric still touches nothing.
#
# WHERE THE FEED'S ADDRESS LIVES. His network addresses never go in this public repo (the rule ops/local_peers.txt
# and tools/site_autodeploy.py already follow). The feed URL is read from COVENANT_UNISON_FEED or the first line
# of the gitignored ops/local_unison_feed.txt; with neither set the feed is "not configured here" and the feed
# detectors read UNKNOWN -- never OK (rule 9, P20).

UNISON_FEED_LOCAL = os.path.join(HERE, "ops", "local_unison_feed.txt")
UNISON_FEED_CACHE_S = 120           # the three feed detectors in one sense() pass share one GET; the feed moves every interval_s
UNISON_COPIES = ("github", "hf", "website")
# The tasks that act on the fabric, and the copy each one keeps in step (so a lagging copy is re-synced by the
# task that owns it). RepoAutopush owns the github copy and is OPTIONAL -- checked only if it is armed.
SYNC_TASKS_EXPECTED = ("CovenantHFMirror", "CovenantSiteAutoDeploy")
SYNC_TASKS_OPTIONAL = ("CovenantRepoAutopush",)
COPY_TASK = {"hf": "CovenantHFMirror", "website": "CovenantSiteAutoDeploy", "github": "CovenantRepoAutopush"}
STALE_RUN_INTERVALS = 3             # a task whose last run is older than this many of its OWN intervals is not firing
MIRROR_LAG_CYCLES = 3               # a copy behind the target across more than this many DISTINCT feed readings
UNISON_LAG_CACHE = os.path.join(HERE, "ops", "unison_lag_witness.json")   # gitignored: first-seen lag and cycle counts
# LastTaskResult codes that are NOT a failed run: 0 is success; 0x4130x are Windows task-STATE codes (ready,
# running, not-yet-run, terminated, ...) that a scheduler can report in place of an exit code. Treating them as
# non-failures keeps a task mid-run or freshly armed from reading as a failure (a false positive that would
# re-run a task that is already running).
_TASK_OK_RESULTS = frozenset({0, 0x41300, 0x41301, 0x41302, 0x41303, 0x41304, 0x41305, 0x41306})

_sync_task_cache = {"at": 0.0, "tasks": None}
_unison_feed_cache = {"at": 0.0, "feed": None, "note": ""}


def _naive_local_ts(s):
    """Epoch for a naive ISO stamp like '2026-11-02T13:38:15', read as local time (the feed writes TETSU-local)."""
    import datetime
    return datetime.datetime.strptime(str(s)[:19], "%Y-%m-%dT%H:%M:%S").timestamp()


def _iso8601_dur_s(s):
    """Seconds in an ISO-8601 duration's TIME part, e.g. 'PT2H'->7200, 'PT15M'->900, 'PT1H30M'->5400; None when
    there is no readable time part. Discovered from a task's own trigger so a cadence the operator changes is
    judged by the new cadence, not a number hardcoded here (rule 2)."""
    import re as _re
    if not s or not isinstance(s, str):
        return None
    m = _re.match(r"^P(?:\d+W)?(?:\d+D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$", s.strip())
    if not m or not any(m.groups()):
        return None
    h, mi, se = (int(x) if x else 0 for x in m.groups())
    return (h * 3600 + mi * 60 + se) or None


def _unison_feed_url():
    """The feed's URL -- env COVENANT_UNISON_FEED, else the first line of gitignored ops/local_unison_feed.txt,
    else None. His addresses never sit in this public repo (the ops/local_peers.txt rule)."""
    url = (os.environ.get("COVENANT_UNISON_FEED") or "").strip()
    if url:
        return url
    try:
        with io.open(UNISON_FEED_LOCAL, encoding="utf-8") as fh:
            return fh.readline().strip() or None
    except OSError:
        return None


def _unison_feed(url=None, get=None):
    """(feed|None, note). `get`, when given, is a callable(url)->dict the suite uses in place of the network.
    note is '' on a clean read, else WHY it could not be read; the 'no feed URL configured' note is how the
    caller tells 'unconfigured here' (UNKNOWN) apart from 'configured and down' (a finding)."""
    if get is not None:
        try:
            return get(url), ""
        except Exception as e:                                    # noqa: BLE001
            return None, "%s: %s" % (type(e).__name__, str(e)[:80])
    u = url or _unison_feed_url()
    if not u:
        return None, "no feed URL configured here (COVENANT_UNISON_FEED / ops/local_unison_feed.txt)"
    try:
        return _get(u, timeout=10), ""
    except Exception as e:                                        # noqa: BLE001
        return None, "%s: %s" % (type(e).__name__, str(e)[:80])


def _cached_feed():
    """The feed, cached for UNISON_FEED_CACHE_S so the three feed detectors in one pass make one GET, not three."""
    now = time.time()
    if _unison_feed_cache["feed"] is None or now - _unison_feed_cache["at"] > UNISON_FEED_CACHE_S:
        feed, note = _unison_feed()
        _unison_feed_cache.update(at=now, feed=feed, note=note)
    return _unison_feed_cache["feed"], _unison_feed_cache["note"]


def _resolve_feed(feed, url, get):
    """A detector's feed: an explicit `feed` (the suite), else a `url`/`get` read (the suite), else the cache."""
    if feed is not None:
        return feed, ""
    if url is not None or get is not None:
        return _unison_feed(url, get)
    return _cached_feed()


def detect_unison_feed_stale(health=None, feed=None, url=None, get=None, now=None):
    """The unison feed -- the one reading the whole sync fabric agrees on -- is unreachable, not OK, or old.

    THE GAP THIS CLOSES (2026-11-02). CovenantHFMirror and CovenantSiteAutoDeploy act ONLY on what the feed says
    is due; site_autodeploy 'never deploys blind' and does nothing when the feed is unready. So a feed that has
    stopped answering, or is stuck on an old reading, silently freezes the whole fabric: every downstream task
    reads 'nothing due' and the road reads quiet. This asks the one question none of the others can -- is the
    feed itself alive and fresh?

    PRESENT when the feed is unreachable, its `status` is not 'ok', or its own `checked` stamp is older than
    ~2x its `interval_s` (a reading it owed and did not refresh). UNKNOWN -- never OK -- when no feed URL is
    configured here or the read failed in a way that is the reader's blindness, not the feed's fault.

    NO AUTO REMEDY. The feed runs on TETSU; nothing on this machine can restart it, and reaching across to his
    machine to restart a service is not reversible from here. The remedy is PROPOSE_ONLY (propose_unison_feed):
    the condition, the covenant's reading, and the cost beside the gain, for a person to act on."""
    now = time.time() if now is None else now
    feed, note = _resolve_feed(feed, url, get)
    if feed is None:
        # Unconfigured here is the reader's blindness (UNKNOWN); a configured feed that will not answer is the
        # finding (PRESENT). The two are told apart by whether a URL was set.
        if "no feed URL configured" in note:
            return {"state": UNKNOWN, "measured": {"why": note}}
        return {"state": PRESENT, "measured": {"reachable": False, "why": note or "unreachable"}}
    if not isinstance(feed, dict):
        return {"state": PRESENT, "measured": {"reachable": True, "why": "feed is not a JSON object"}}
    status, interval, checked = feed.get("status"), feed.get("interval_s"), feed.get("checked")
    age_s = None
    try:
        if checked:
            age_s = now - _naive_local_ts(checked)
    except Exception:                                            # noqa: BLE001
        age_s = None
    stale_after = (2.0 * float(interval)) if isinstance(interval, (int, float)) and interval else None
    reasons = []
    if status != "ok":
        reasons.append("status is %r, not 'ok'" % status)
    if stale_after is not None and age_s is not None and age_s > stale_after:
        reasons.append("last checked %.0fs ago, over 2x interval (%.0fs)" % (age_s, stale_after))
    measured = {"reachable": True, "status": status, "interval_s": interval, "checked": checked,
                "age_s": None if age_s is None else round(age_s, 1), "reasons": reasons}
    if stale_after is None:
        measured["note"] = "no usable interval_s on the feed; staleness not judged, status only"
    return {"state": PRESENT if reasons else ABSENT, "measured": measured}


def _read_sync_tasks(names, run=None):
    """{name: {present, state, last_run(epoch|None), result(int|None), interval_s(|None), next_run(epoch|None)}} for
    each requested task. None (the whole dict) when the scheduler cannot be read here (not Windows / read failed).
    `run` is the seam the suite replaces: a callable()->the parsed JSON (list|dict|None), so no PowerShell runs
    in a test."""
    if run is None and os.name != "nt":
        return None
    if run is not None:
        data = run()
    else:
        quoted = ",".join("'%s'" % n.replace("'", "''") for n in names)
        ps = ("Get-ScheduledTask -TaskName %s -ErrorAction SilentlyContinue | ForEach-Object { "
              "$i = $_ | Get-ScheduledTaskInfo; [pscustomobject]@{name=$_.TaskName; state=[string]$_.State; "
              "last=$(if ($i.LastRunTime -and $i.LastRunTime.Year -gt 2000) {([DateTimeOffset]$i.LastRunTime).ToUnixTimeSeconds()} else {$null}); "
              "result=$i.LastTaskResult; "
              "next=$(if ($i.NextRunTime) {([DateTimeOffset]$i.NextRunTime).ToUnixTimeSeconds()} else {$null}); "
              "interval=[string]($_.Triggers | ForEach-Object { $_.Repetition.Interval } | Where-Object { $_ } | Select-Object -First 1)} } "
              "| ConvertTo-Json -Compress") % quoted
        import subprocess
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                               timeout=60, creationflags=_NOWIN)
            data = json.loads(r.stdout or "null")
        except Exception:                                        # noqa: BLE001
            return None
    data = [] if data is None else (data if isinstance(data, list) else [data])
    out = {}
    for d in data:
        nm = d.get("name")
        if not nm:
            continue
        out[nm] = {"present": True, "state": d.get("state"),
                   "last_run": (float(d["last"]) if d.get("last") is not None else None),
                   "result": (int(d["result"]) if d.get("result") is not None else None),
                   "interval_s": _iso8601_dur_s(d.get("interval")),
                   "next_run": (float(d["next"]) if d.get("next") is not None else None)}
    for nm in names:
        out.setdefault(nm, {"present": False})
    return out


def _cached_sync_tasks():
    """The sync tasks' scheduler state, cached for SCHEDULE_EVERY_S (as detect_schedule_stalled caches its read)."""
    now = time.time()
    if _sync_task_cache["tasks"] is None or now - _sync_task_cache["at"] > SCHEDULE_EVERY_S:
        _sync_task_cache.update(at=now, tasks=_read_sync_tasks(SYNC_TASKS_EXPECTED + SYNC_TASKS_OPTIONAL))
    return _sync_task_cache["tasks"]


def detect_sync_task_not_firing(health=None, tasks=None, now=None):
    """An armed sync task that is present and NOT doing its job: its last run FAILED (a nonzero exit that is not a
    task-state code), or it has not run in ~3x its OWN interval. The one condition the loop may reversibly heal
    here -- by re-running the same already-armed, guarded, idempotent task (rerun_sync_task, AUTO_REVERSIBLE).

    SEPARATE FROM detect_sync_task_missing, the split detect_build_stale_on_pc was carved out for: a remedy must
    be graded against the condition it can CLEAR. Re-running a task cannot conjure a task that is not armed;
    pairing the re-run with 'a task is missing' would grade it 'did not fix' every pass a task stayed unarmed and
    quarantine the one remedy that heals the tasks that DO exist. Missing-ness is a config gap, the operator's
    call (PROPOSE_ONLY); detect_sync_task_missing carries it, with no remedy of its own.

    SEPARATE FROM detect_schedule_stalled too: that reads next-run/missed for EVERY Covenant* task and uses the
    last result only to confirm a completed window. A task firing on time but failing can read healthy to it. This
    reads the exit code, for the sync tasks only, and pairs a remedy. A disabled task is a person's choice and is
    skipped (its rule). A never-run task with a known interval is not-firing; with no readable interval it is
    judged on its exit code alone."""
    now = time.time() if now is None else now
    tasks = _cached_sync_tasks() if tasks is None else tasks
    if tasks is None:
        return {"state": UNKNOWN, "measured": {"why": "the scheduler could not be read here (not Windows, or the read failed)"}}
    not_firing, why = [], {}
    for name in SYNC_TASKS_EXPECTED + SYNC_TASKS_OPTIONAL:
        t = tasks.get(name) or {}
        if not t.get("present") or str(t.get("state")) == "Disabled":
            continue
        res = t.get("result")
        reason = None
        if res is not None and res not in _TASK_OK_RESULTS:
            reason = "last run exited %s (0x%X)" % (res, res & 0xFFFFFFFF)
        else:
            interval, last = t.get("interval_s"), t.get("last_run")
            if interval:
                if last is None:
                    reason = "has a %.0fs interval but has never run" % interval
                elif now - last > STALE_RUN_INTERVALS * interval:
                    reason = "last ran %.0fs ago, over %dx its %.0fs interval" % (now - last, STALE_RUN_INTERVALS, interval)
        if reason:
            not_firing.append(name)
            why[name] = reason
    return {"state": PRESENT if not_firing else ABSENT,
            "measured": {"checked": list(SYNC_TASKS_EXPECTED + SYNC_TASKS_OPTIONAL), "not_firing": not_firing, "why": why}}


def detect_sync_task_missing(health=None, tasks=None):
    """An armed sync task that should be present is gone entirely. ARMING IS CONFIG, so there is NO remedy here:
    re-arming a task is PROPOSE_ONLY by construction (the operator is holding that decision), and
    detect_schedule_stalled cannot see an ABSENT task -- it grades only tasks the scheduler still lists. Only the
    two tasks armed as part of the fabric are expected; CovenantRepoAutopush is optional (it may not be armed yet)
    and its absence is never flagged."""
    tasks = _read_sync_tasks(SYNC_TASKS_EXPECTED) if tasks is None else tasks
    if tasks is None:
        return {"state": UNKNOWN, "measured": {"why": "the scheduler could not be read here (not Windows, or the read failed)"}}
    missing = [n for n in SYNC_TASKS_EXPECTED if not (tasks.get(n) or {}).get("present")]
    return {"state": PRESENT if missing else ABSENT,
            "measured": {"expected": list(SYNC_TASKS_EXPECTED), "missing": missing,
                         "note": "re-arming a scheduled task is config -- a person's call, never auto (A244 line held)"}}


def _load_lag_cache(path=None):
    try:
        with io.open(path or UNISON_LAG_CACHE, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_lag_cache(d, path=None):
    p = path or UNISON_LAG_CACHE
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with io.open(p, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1)
    except OSError:
        pass


def _mirror_lag_cycles(feed, now=None, cache_path=None, save=True):
    """Update and return the per-(repo/copy) lag cycle counts from the feed. A 'cycle' is one DISTINCT feed
    reading (`checked`) during which a copy's head != the repo's target. The highway passes many times per feed
    reading; only a NEW `checked` advances a count, so N cycles is ~N feed intervals behind, not N highway passes
    (the A20/M34 trap: an alert whose threshold is really 'the loop ran again' goes off for nothing). Returns
    {"<repo>/<copy>": {cycles, since, last_checked, target}} for every copy currently behind; copies now caught up
    are dropped, and a changed target restarts the count (a fresh lag instance). Writes the cache unless save=False
    (the suite). Within one feed reading the update is idempotent, so the two lag detectors calling it in one pass
    cannot double-count."""
    cache = _load_lag_cache(cache_path)
    cur = str((feed or {}).get("checked") or "")
    repos = (feed or {}).get("repos") or {}
    if isinstance(repos, list):
        repos = {r.get("name"): r for r in repos if isinstance(r, dict) and r.get("name")}
    behind_now = {}
    for name, entry in (repos.items() if isinstance(repos, dict) else []):
        if not isinstance(entry, dict):
            continue
        target = str(entry.get("target") or "")
        heads = entry.get("heads") or {}
        if not target:
            continue
        # A SNAPSHOT copy is never judged by its commit id (A455). The feed names such copies in
        # `snapshot_copies`: only the FILES of main are uploaded there, never history, so that copy's head is a
        # commit made on the other side and can never equal the target. Whether it is behind is the feed's own
        # comparison by content, `needs_snapshot`. Read by id, threefold-memory's Hugging Face copy counted as
        # lagging for 33 readings while every file matched (2026-11-18 to 11-19), and the remedy re-ran a task
        # that had nothing to upload. A feed that names snapshot copies but carries no `needs_snapshot` list is
        # an older or broken feed: then the old reading stands, which errs toward saying "behind".
        snap = entry.get("snapshot_copies")
        snap = set(snap) if isinstance(snap, list) else set()
        due = entry.get("needs_snapshot")
        due = set(due) if isinstance(due, list) else None
        for copy in UNISON_COPIES:
            head = str(heads.get(copy) or "")
            if copy in snap and due is not None:
                if copy not in due:
                    continue
            elif not head or head == target:
                continue
            key = "%s/%s" % (name, copy)
            prev = cache.get(key) or {}
            if not prev or prev.get("target") != target:
                behind_now[key] = {"cycles": 1, "since": cur, "last_checked": cur, "target": target}
            elif cur and prev.get("last_checked") != cur:
                behind_now[key] = {"cycles": int(prev.get("cycles", 0)) + 1, "since": prev.get("since", cur),
                                   "last_checked": cur, "target": target}
            else:
                behind_now[key] = dict(prev)      # same feed reading (or no `checked`) -> no new cycle
    if save:
        _save_lag_cache(behind_now, cache_path)
    return behind_now


def detect_mirror_lag(health=None, feed=None, url=None, get=None, now=None, cache_path=None, save=True):
    """A mirror copy the loop CAN reversibly re-sync -- Hugging Face or the website -- has stayed behind the unison
    target across more than MIRROR_LAG_CYCLES distinct feed readings: the task that owns it is firing, yet the copy
    is not catching up. Remedy AUTO_REVERSIBLE (trigger_mirror_sync): re-run the guarded, idempotent task that owns
    the lagging copy (CovenantHFMirror for hf, CovenantSiteAutoDeploy for the website). The GitHub copy is NOT here:
    a public push belongs to repo_autopush and is PROPOSE_ONLY (detect_github_push_lag).

    PERSISTENCE, NOT A BLIP. A copy one reading behind is a mirror mid-catch-up, not a fault; only a copy behind
    across >N readings -- the owning task has had N chances and the copy still trails -- is the finding. UNKNOWN
    (never OK) when the feed is not ready, so a feed outage reads as unison_feed_stale's finding, not as 'no lag'."""
    feed, note = _resolve_feed(feed, url, get)
    if not isinstance(feed, dict) or feed.get("status") != "ok":
        return {"state": UNKNOWN, "measured": {"why": note or "feed not ready (no status ok)"}}
    lag = _mirror_lag_cycles(feed, now=now, cache_path=cache_path, save=save)
    laggards = {k: v for k, v in lag.items()
                if k.rsplit("/", 1)[-1] in ("hf", "website") and int(v.get("cycles", 0)) > MIRROR_LAG_CYCLES}
    rerun = sorted({COPY_TASK[k.rsplit("/", 1)[-1]] for k in laggards})
    return {"state": PRESENT if laggards else ABSENT,
            "measured": {"over_%d_cycles" % MIRROR_LAG_CYCLES: {k: v.get("cycles") for k, v in laggards.items()},
                         "rerun_tasks": rerun, "cycles_needed": MIRROR_LAG_CYCLES}}


def detect_github_push_lag(health=None, feed=None, url=None, get=None, now=None, cache_path=None, save=True):
    """The GitHub copy of a repo has stayed behind the unison target across more than MIRROR_LAG_CYCLES feed
    readings. NO AUTO REMEDY HERE: pushing to a public GitHub repo is never AUTO_REVERSIBLE. It belongs to the
    repo_autopush pusher (CovenantRepoAutopush), itself gated on open-PRs, opsec and fast-forward, and whose
    arming is the operator's call. This SENSES the lag and names who owns the push; it never performs one."""
    feed, note = _resolve_feed(feed, url, get)
    if not isinstance(feed, dict) or feed.get("status") != "ok":
        return {"state": UNKNOWN, "measured": {"why": note or "feed not ready (no status ok)"}}
    lag = _mirror_lag_cycles(feed, now=now, cache_path=cache_path, save=save)
    behind = {k: int(v.get("cycles", 0)) for k, v in lag.items()
              if k.rsplit("/", 1)[-1] == "github" and int(v.get("cycles", 0)) > MIRROR_LAG_CYCLES}
    return {"state": PRESENT if behind else ABSENT,
            "measured": {"github_behind_over_%d_cycles" % MIRROR_LAG_CYCLES: behind,
                         "owner": "repo_autopush (CovenantRepoAutopush) -- gated public push, PROPOSE_ONLY; never run here"}}



def detect_route_redundancy(health=None, map_path=None, census_fn=None):
    """Read a local route census; REPLY counts roads, not identity or tries.

    A target may optionally name its current road with current_road in the local
    map. Without that label no switch can be suggested for that target.
    """
    from tools import route_census as rc
    try:
        m = rc.load_map(map_path or rc.DEFAULT_MAP)
        rec = (census_fn or rc.census)(m)
        rows = rec.get("rows")
        if rec.get("kind") != "route_census_v1" or not isinstance(rows, list) or not rows:
            raise ValueError("census did not run")
        expected = {(n, r) for n, t in m["targets"].items() for r in t["roads"]}
        if any(not isinstance(r, dict) or (r.get("to"), r.get("road")) not in expected
               or r.get("result") not in ("REPLY", "SILENT", "NO_ANSWER", "LATE", "REFUSED", "NOT_A_NODE", "ACCEPT", "UNTRIED") for r in rows):
            raise ValueError("invalid census")
        if {(r["to"], r["road"]) for r in rows} != expected:
            raise ValueError("incomplete census")
        if any(r["result"] == "UNTRIED" for r in rows):
            raise ValueError("untried road")
        summary = rc.summarise(rows)
        switches = []
        for node, target in sorted(m["targets"].items()):
            current = target.get("current_road")
            current_results = [r["result"] for r in rows if r["to"] == node and r["road"] == current]
            live = sorted({r["road"] for r in rows if r["to"] == node and r["road"] != current and r["result"] == "REPLY"})
            if current_results and "REPLY" not in current_results and any(x in ("SILENT", "NO_ANSWER", "LATE") for x in current_results) and live:
                switches.append({"node": node, "from": current, "to": live[0],
                                 "reason": "road not yet bound to the node's verified identity"})
        measured = {"roads_replying": {n: v["counted"] for n, v in summary.items()},
                    "below_two": rc.below(summary, 2), "proposed_switches": switches}
        if rc.leak_in(json.dumps(measured), rc.secrets_of(m)):
            raise ValueError("unsafe report")
        return {"state": PRESENT if measured["below_two"] or switches else ABSENT, "measured": measured}
    except Exception:  # no map, incomplete census or unsafe output must not look healthy
        return {"state": UNKNOWN, "measured": {"reason": "route census unavailable or unsafe"}}


def remedy_prefer_live_road(measured, dry_run=True):
    """Proposal only; a census reply does not bind a road to an identity."""
    return False, "road not yet bound to the node's verified identity"

DETECTORS = {
    "route_redundancy": detect_route_redundancy,
    "node_down": detect_node_down,
    "tetsu_cannot_answer": detect_tetsu_cannot_answer,
    "model_unmanaged": detect_model_unmanaged,
    "tetsu_asks_failing": detect_tetsu_asks_failing,
    # Takeover-resistance guards (2026-10-29): both ALARM-only, no remedy, because
    # re-signing (key) and consent are NEVER_AUTOMATIC. A tamper must be SEEN by a
    # person, never auto-"healed" -- auto-remediation would erase the evidence.
    "head_commitment_broken": detect_head_commitment_broken,
    "consent_chain_broken": detect_consent_chain_broken,
    "model_drift": detect_model_drift,
    "model_swapped": detect_model_swapped,
    # A475: the model BEHIND the TETSU gateway, measured by its answers to private canaries -- alarm-only too.
    "gateway_impostor": detect_gateway_impostor,
    # Our own Tailscale control plane (headscale) -- AUTO-repairable: restarting our own
    # daemon is safe and reversible (restart_headscale), unlike the takeover guards above.
    "headscale_down": detect_headscale_down,
    # Our own smart-HTTP git host -- AUTO-repairable, the sibling of headscale_down.
    "git_host_down": detect_git_host_down,
    # The dates on which the links end: the hosted network's keys and this machine's web certificate -- alarm-only.
    "link_credential_expiring": detect_link_credential_expiring,
    "stale_test_mesh": detect_stale_test_mesh,
    "defender_threat": detect_defender_threat,
    "defense_lapse": detect_defense_lapse,
    "sweep_red": detect_sweep_red,
    "sweep_not_current": detect_sweep_not_current,
    "ambassador_stalled": detect_ambassador_stalled,
    "schedule_stalled": detect_schedule_stalled,
    "refine_check_red": detect_refine_check_red,         # what that task FOUND; schedule_stalled asks only whether it fires
    # The sync fabric (A405, 2026-11-02): the unison feed and the operator-armed tasks that keep the repo
    # mirrors in step. Feed-stale and github-lag propose only; a present-but-stalled task and HF/website lag
    # are reversibly healed by re-running the already-armed, guarded, idempotent task that owns them.
    "unison_feed_stale": detect_unison_feed_stale,
    "sync_task_not_firing": detect_sync_task_not_firing,
    "sync_task_missing": detect_sync_task_missing,
    "mirror_lag": detect_mirror_lag,
    "github_push_lag": detect_github_push_lag,
    "moltbook_strikes": detect_moltbook_strikes,
    "threefold_witness": detect_threefold_witness,
    # "public_email_exposure" RETIRED the day it was added (A306), his words 2026-10-07: "they aren't issues idgaf".
    # The detector and its tests stay, as a record; the road does not run it.
    "public_ci_red": detect_public_ci_red,
    "phone_build_failed": detect_phone_build_failed,
    "source_drift": detect_source_drift,
    "mesh_source_split": detect_mesh_source_split,
    "height_lag": detect_height_lag,
    "app_build_gap": detect_app_build_gap,
    "app_install_futile": detect_app_install_futile,
    "judge_seat_missing": detect_judge_seat_missing,
    "build_stale_on_pc": detect_build_stale_on_pc,
    "phone_build_behind_core": detect_phone_build_behind_core,
    "phone_silent": detect_phone_silent,
    "messages_not_taken": detect_messages_not_taken,
    "log_bloat": detect_log_bloat,
    "held_core_drift": detect_held_core_drift,
    "manifest_stale": detect_manifest_stale,
    "watchdog_stale": detect_watchdog_stale,
    # A377's "road_stalled" is registered after its function is defined (below), so it can read this module's own
    # ledger helpers; sense() iterates DETECTORS in insertion order, so it still runs last.
}


def sense(only=None, health=None, machine=None):
    """{detector: {state, measured}} -- every detector, measured now.

    `machine` is a machine_profile(); a detector it names as not applicable is reported ABSENT with the reason and
    its function is not entered. None (the default) applies no profile."""
    skip = (machine or {}).get("not_applicable") or {}
    if health is None:
        # A machine whose profile says node_down does not apply does not host the nodes _health() asks 127.0.0.1
        # for. Asking anyway costs about two seconds a node on Windows (three refused connections, 6.1 s measured
        # 2026-11-13), which alone blew the orbs page's 3-second deadline and left it with no reading at all.
        # A465: ...and the node it DOES host, when its profile names one, is asked instead, so the mesh checks are
        # measured for every profiled reader (the page, the orb, the heal button) and not only for the one caller
        # that handed the health in. No own node named -> the empty health, as before.
        health = _own_health(machine) if "node_down" in skip else _health()
    out = {}
    for name, fn in DETECTORS.items():
        if only and name not in only:
            continue
        if name in skip:
            out[name] = {"state": ABSENT, "measured": {"applies_here": False, "why": skip[name]}}
            continue
        try:
            out[name] = fn(health=health)
        except Exception as e:                                   # noqa: BLE001
            out[name] = {"state": UNKNOWN, "measured": {"error": "%s: %s" % (type(e).__name__, e)}}
    return out


# ----------------------------------------------------------------- repairing

def _operator_choices():
    """{target: why} -- things the operator chose, which no remedy may touch. ValueError when the file is there and is not
    a dict (A579): read as no choices, a damaged file let every remedy run over what he chose."""
    try:
        with open(CHOICES, encoding="utf-8-sig") as fh:
            d = json.load(fh)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise ValueError("%s cannot be read (%s)" % (os.path.basename(CHOICES), type(e).__name__))
    if not isinstance(d, dict):
        raise ValueError("%s is not a list of names" % os.path.basename(CHOICES))
    return d


def remedy_restart_nodes(measured, dry_run=True):
    """STATELESS: the nodes come back on the source that is on disk.

    Changes no file and no database -- rolling_restart.py takes at most one node
    down at a time and proves it is back before touching the next.
    """
    if dry_run:
        return True, "would run rolling_restart.py"
    import subprocess
    # A240 (2026-09-28, measured 07:50): when this code runs INSIDE one of the nodes -- the
    # Self-heal button's route, or Tetsu's HEAL line -- a synchronous rolling restart kills the
    # process running this pass when it reaches this node, so the heal's answer is lost and the
    # remedies after this one never run. Detached, the pass runs on while the restart proves each
    # node back one at a time; this node goes last, and the narrower race that remains -- a slow
    # later remedy against the restart reaching us -- is named here rather than hidden. In the
    # watchdog's own process (no node module loaded) the old synchronous path is unchanged.
    if "covenant_unified_v8" in sys.modules:
        import covenant_quiet
        os.makedirs(os.path.join(HERE, "logs"), exist_ok=True)   # A486: a fresh checkout has no logs/ (HL1 failed there)
        log = open(os.path.join(HERE, "logs", "rolling_restart.log"), "a", encoding="utf-8", errors="replace")
        covenant_quiet.popen_survivor([sys.executable, os.path.join(HERE, "rolling_restart.py")],
                                      cwd=HERE, stdout=log, stderr=log)
        return True, ("started detached (A240): this process is in the restart set, so the restart runs beside "
                      "this pass, one node at a time, this node last; graded on the next look, logged to "
                      "logs/rolling_restart.log")
    p = subprocess.run([sys.executable, os.path.join(HERE, "rolling_restart.py")],
                       cwd=HERE, capture_output=True, text=True, timeout=900, creationflags=_NOWIN)
    return p.returncode == 0, (p.stdout or "")[-400:]


def remedy_fetch_build(measured, dry_run=True):
    """UNDOABLE: fetches the newest green app build into ops/app/.

    It only ADDS a file and rewrites latest.json; the previous apk stays on disk,
    so the undo is to restore the previous manifest. It installs nothing, on this
    machine or any other.
    """
    if dry_run:
        return True, "would run covenant_app_update.fetch()"
    import covenant_app_update as AU
    before = AU.latest() or {}
    lines = []
    AU.fetch(say=lines.append)
    after = AU.latest() or {}
    # `or bool(after)` USED TO BE HERE, and it made this return True whenever ANY
    # build was on disk -- so "already have build 2ab1ba5" reported as a remedy
    # that ran. It cannot fetch a build that does not exist yet, and saying so is
    # not a failure; claiming to have acted is the fault. Now the answer is the
    # honest one: True only when a DIFFERENT build arrived. A decline is recorded
    # `held` by apply_remedy, with this reason on the row, and nothing waits for it.
    got = after.get("sha7") != before.get("sha7")
    if got:
        return True, "; ".join(lines[-3:])
    if after.get("run_id") != before.get("run_id"):
        # A BUILD IS A RUN, NOT A COMMIT, in the record too (2026-12-24). The same app commit on a newer core was fetched and
        # written down as "nothing newer to fetch", five times from 12-19 to 12-24. Still not True: that is graded an hour
        # later against phone_build_behind_core, and a core merge within the hour would count as a failure of the fetch.
        return False, "fetched a rebuild of the same app commit on a newer core: %s" % "; ".join(lines[-2:])
    return False, ("nothing newer to fetch -- still on build %s; a newer APK has "
                   "to be BUILT before it can be fetched (dispatch_phone_build), "
                   "and the check itself is what clears build_stale_on_pc. %s"
                   % (after.get("sha7") or "none", "; ".join(lines[-2:])))


def remedy_rotate_log(measured, dry_run=True):
    """UNDOABLE: renames an oversized log aside; the undo renames it back."""
    names = []
    for k, v in (measured or {}).items():
        if k.startswith("over_") and isinstance(v, dict):
            names = sorted(v)
    if not names:
        return False, "nothing over the limit"
    done = []
    for n in names:
        src = os.path.join(HERE, "logs", n)
        dst = src + "." + time.strftime("%Y%m%d%H%M%S")
        if dry_run:
            done.append("would move %s -> %s" % (n, os.path.basename(dst)))
            continue
        os.replace(src, dst)
        done.append("%s -> %s (undo: rename back)" % (n, os.path.basename(dst)))
    return True, "; ".join(done)


def remedy_resync_held_core(measured, dry_run=True):
    """UNDOABLE: copies the live core over the held copies (P18 V3).

    Writes only files git tracks, so the undo is `git checkout -- <path>`. It
    never touches a .PRE-vX.Y.py backup; that refusal lives in the tool itself.
    """
    import subprocess
    if dry_run:
        return True, "would run covenant_sync_held_core.py"
    p = subprocess.run([sys.executable, os.path.join(HERE, "covenant_sync_held_core.py")],
                       cwd=HERE, capture_output=True, text=True, timeout=300, creationflags=_NOWIN)
    return p.returncode == 0, ((p.stdout or "") + (p.stderr or "")).strip()[-300:]


def remedy_restart_watchdog(measured, dry_run=True):
    """STATELESS: the watchdog comes back running the file that is on disk.

    RECURSION, said out loud: when the highway runs INSIDE the watchdog this
    remedy would kill its own process mid-round. The caller passes
    exclude={"restart_watchdog"} there, and run_once() does it by default --
    a rule enforced by the caller, not by this function pretending to know who
    is calling it.
    """
    import subprocess
    if dry_run:
        return True, "would stop the running watchdog and start it from disk"
    # %% throughout: this string is %-formatted below, and a bare '%python%'
    # in the WMI filter blew up the first --repair run with "unsupported
    # format character 'p'".
    ps = ("$w=@(Get-CimInstance Win32_Process -Filter \"name like '%%python%%'\")"
          " | Where-Object { $_.CommandLine -like '%s' };"
          " $w | ForEach-Object { Stop-Process -Id $_.ProcessId -Force };"
          " Start-Sleep -Seconds 2;"
          " Start-Process -FilePath '%s' -ArgumentList '%s','--interval','60'"
          " -WorkingDirectory '%s' -WindowStyle Hidden"
          " -RedirectStandardOutput '%s' -RedirectStandardError '%s'"
          % (_watchdog_like(),
             sys.executable, os.path.join(HERE, "covenant_watchdog.py"), HERE,
             os.path.join(HERE, "logs", "watchdog-stdout.log"),
             os.path.join(HERE, "logs", "watchdog-stderr.log")))
    p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=_NOWIN,
                       cwd=HERE, capture_output=True, text=True, timeout=300)
    return p.returncode == 0, ((p.stdout or "") + (p.stderr or "")).strip()[-200:]


def remedy_restart_headscale(measured, dry_run=True):
    """STATELESS: relaunch our own Tailscale control plane via the SAME hidden Startup
    launcher that logon uses, so the running headscale is the one on disk. Reversible;
    touches nothing in NEVER_AUTOMATIC. (2026-10-30, the self-hosted mesh's resilience.)"""
    import subprocess
    vbs = _headscale_launcher()
    if not vbs or not os.path.exists(vbs):
        return False, "no headscale launcher on this machine to restart"
    if dry_run:
        return True, "would relaunch headscale via the Startup launcher (wscript, hidden)"
    # end a stuck instance first -- exact name, never -f, so this process is never the target
    subprocess.run(["wsl.exe", "-d", "Ubuntu", "--", "pkill", "-x", "headscale"],
                   creationflags=_NOWIN, capture_output=True, timeout=30)
    time.sleep(1)
    subprocess.run(["wscript.exe", vbs], creationflags=_NOWIN, capture_output=True, timeout=30)
    for _ in range(6):                                       # ~12 s for it to come up and answer /health
        time.sleep(2)
        try:
            with urllib.request.urlopen(HEADSCALE_HEALTH, timeout=4) as r:
                if getattr(r, "status", 200) == 200:
                    return True, "headscale restarted and serving"
        except Exception:                                    # noqa: BLE001
            continue
    return False, "relaunched but headscale did not answer /health within ~12 s"


def _githost_server_path():
    """The ABSOLUTE WSL path of the git-host script THIS machine's launcher runs, measured
    from the launcher (the deployed-here marker), never hardcoded. The stop below must match
    this one process by its full path, not the bare filename 'git_http_server.py' -- a bare
    `pkill -f git_http_server.py` is the A160 shape: it hits EVERY process on the box whose
    command line contains that string (a second checkout, a staged/scratch copy, a manual
    run), not just ours. (2026-11-02, closing the open item in docs/KNOWN_ISSUES.md A392 and
    the grid-guard note.)

    The vbs runs `wsl.exe -d Ubuntu -- /abs/serve.sh`; serve.sh `exec`s
    `python3 /abs/git_http_server.py`, so after exec the live cmdline carries that absolute
    path. Returns "" when the path cannot be measured -- the caller then issues NO kill at
    all (fail-safe) rather than fall back to a bare-name match."""
    import re
    import subprocess
    vbs = _githost_launcher()
    if not vbs or not os.path.exists(vbs):
        return ""
    try:
        txt = open(vbs, "r", errors="replace").read()
    except OSError:
        return ""
    m = re.search(r"--\s+(/\S+?\.sh)\b", txt)     # the serve.sh the launcher runs
    if not m:
        return ""
    serve = m.group(1)
    try:                                           # measured: serve.sh's own exec line
        p = subprocess.run(["wsl.exe", "-d", "Ubuntu", "--", "cat", serve],
                           creationflags=_NOWIN, capture_output=True, text=True, timeout=15)
        m2 = re.search(r"(/\S+?/git_http_server\.py)\b", p.stdout or "")
        if m2:
            return m2.group(1)
    except Exception:                              # noqa: BLE001
        pass
    d = serve.rsplit("/", 1)[0]                     # co-deployed with serve.sh: dir + script
    return d + "/git_http_server.py" if d.startswith("/") else ""


def remedy_restart_git_host(measured, dry_run=True):
    """STATELESS: relaunch our own smart-HTTP git host via the SAME hidden Startup launcher
    logon uses. Reversible; touches nothing in NEVER_AUTOMATIC. The sibling of
    remedy_restart_headscale (2026-10-30, the self-hosted mesh's git host)."""
    import subprocess
    vbs = _githost_launcher()
    if not vbs or not os.path.exists(vbs):
        return False, "no git-host launcher on this machine to restart"
    if dry_run:
        return True, "would relaunch the git host via the Startup launcher (wscript, hidden)"
    # end a stuck server by its ABSOLUTE script path (the process is plain 'python3', so -f on
    # the full path -- never -x python3, which would hit unrelated interpreters, and never a
    # bare 'git_http_server.py', the A160 shape that hits every tree's copy). If the path is
    # not measurable, kill NOTHING and let the relaunch attempt stand or fail honestly.
    server_path = _githost_server_path()
    if server_path:
        subprocess.run(["wsl.exe", "-d", "Ubuntu", "--", "pkill", "-f", server_path],
                       creationflags=_NOWIN, capture_output=True, timeout=30)
    time.sleep(1)
    subprocess.run(["wscript.exe", vbs], creationflags=_NOWIN, capture_output=True, timeout=30)
    # "It came back" is the DETECTOR's definition of alive, read by calling the detector
    # itself -- ANY HTTP answer (a 404 included) is the server process up; only no answer
    # at all is down. (2026-10-30: this loop used to accept only a 200, so a restarted
    # server answering 404 was ledgered a FAILED remedy while git_host_down read ABSENT.
    # H1gr drives both ways.)
    for _ in range(6):                                       # ~12 s to come up and answer info/refs
        time.sleep(2)
        d = detect_git_host_down(url=GITHOST_HEALTH, marker=vbs)
        if d.get("state") == ABSENT:
            code = (d.get("measured") or {}).get("answered_code")
            return True, ("git host restarted and serving" if code is None
                          else "git host restarted and serving (answered HTTP %s)" % code)
    return False, "relaunched but the git host did not answer info/refs within ~12 s"


def remedy_dispatch_phone_build(measured, dry_run=True):
    """ASYNCHRONOUS: asks the build runner for an APK carrying the core on main.

    It touches a build server and nothing else -- no device, no install, no
    money. The cost is minutes on his Actions account, declared below. The
    build takes about ten minutes, so this remedy is marked `async`: grading it
    a second after it starts is the exact mistake that quarantined fetch_build.
    """
    import covenant_app_update as AU
    import covenant_github_judge as gh
    if dry_run:
        return True, "would dispatch android.yml on %s" % AU.REPO
    # A141: same as covenant_app_update.fetch -- the A21 gate closed this too,
    # and a remedy that cannot get a credential reports "nothing done this
    # pass" forever while phone_build_behind_core stays PRESENT. Dispatching a
    # build of the operator's own app from the operator's own PC is the
    # maintenance they scheduled. Same residual: AU.REPO is hardcoded, so on a
    # clone this targets the owner's repository (A142).
    gh.allow_credential_store("covenant_highway.dispatch_phone_build -- the "
                              "operator's own app build, on the operator's own PC")
    tok = gh.token()
    if not tok:
        return False, "no GitHub credential on this PC"
    body = json.dumps({"ref": "main"}).encode()
    req = urllib.request.Request(
        "https://api.github.com/repos/%s/actions/workflows/android.yml/dispatches" % AU.REPO,
        data=body, method="POST",
        headers={"Accept": "application/vnd.github+json",
                 "Content-Type": "application/json", "User-Agent": "covenant-highway"})
    req.add_unredirected_header("Authorization", "Bearer " + tok)     # A606: not copied to where a redirect points
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status in (200, 201, 204), "dispatch accepted (HTTP %d); the build takes ~10 min" % r.status
    except urllib.error.HTTPError as e:
        return False, "dispatch refused: HTTP %d %s" % (e.code, e.read()[:120].decode("utf-8", "replace"))
    except Exception as e:                                       # noqa: BLE001
        return False, "%s: %s" % (type(e).__name__, e)


def remedy_rehash_bundle(measured, dry_run=True):
    """UNDOABLE: rewrite MANIFEST.sha256 -- but only over a clean tree.

    The hook's reasoning is the constraint: verify_bundle hashes the WORKING
    TREE, so writing the manifest while tracked files are modified records a
    claim about content no commit contains. So this refuses unless the only
    tracked modification is the manifest itself. On a dirty tree it says so and
    leaves the condition standing, which is the honest outcome -- a person is
    mid-change and the manifest is theirs to settle.

    A255 (2026-10-04): "the only tracked modification" became "no file the
    manifest HASHES differs from HEAD" -- outputs it never hashes no longer
    count, and verify_bundle.py --write-if-clean=HEAD answers, by name.
    """
    import subprocess
    # A255 (2026-10-04): "clean" now means what the manifest needs, asked of
    # verify_bundle itself -- every file it HASHES is on disk as HEAD holds it.
    # The `git status` test that stood here counted every dirty tracked file,
    # including the outputs the manifest never hashes (the nightly models, the
    # ledgers), so with those modified -- most of every day -- this remedy
    # could never run and manifest_stale stood until a person committed by hand
    # (de33671, 2026-09-28: "so the manifest repair can run"). A change in
    # flight to a hashed file still refuses, by name, exactly as before.
    args = [sys.executable, os.path.join(HERE, "verify_bundle.py"), "--write-if-clean=HEAD"]
    r = subprocess.run(args + (["--dry"] if dry_run else []), cwd=HERE, capture_output=True,
                       text=True, timeout=300, creationflags=_NOWIN)
    said = ((r.stdout or "") + (r.stderr or "")).strip()
    if r.returncode == 3:
        return False, said.splitlines()[-1][:240] if said else "left alone"
    if dry_run:
        return r.returncode == 0, ("would run verify_bundle.py --write: every hashed file is as HEAD holds it"
                                   if r.returncode == 0 else said[-160:])
    return r.returncode == 0, said[-160:]


def remedy_schedule_watchdog_restart(measured, dry_run=True):
    """ASYNCHRONOUS, and the only remedy the watchdog may use on itself.

    restart_watchdog kills its caller, so the scheduled pass excludes it --
    which left the watchdog stale after every commit that touched a module it
    imports, waiting for a person. That is the opposite of the point.

    This hands the job to a DETACHED process that waits five seconds and then
    does the stop-and-start, so the round that asked for it finishes normally
    and the replacement happens a moment later. Being killed is not a hazard
    for the watchdog -- rolling_restart and the guard already do exactly that,
    and it writes its state as it goes rather than at the end.
    """
    import subprocess
    # 2026-09-16: the kill was reliable and the START was not. Four times that
    # day covenant_watchdog_guard.py found "no live watchdog PID" with a gap of
    # 200-294s -- meaning this remedy had killed the watchdog and left NOTHING
    # running until the guard noticed, three to five minutes later, with the
    # nodes unwatched the whole time. logs/watchdog-stderr.log was created and
    # stayed 0 bytes, which is what a -Redirect that opens but never gets a
    # process looks like: covenant_prod.bat starts the watchdog under a cmd
    # wrapper holding those same log files with >>, and Start-Process cannot
    # always take the handle straight after the kill.
    #
    # The check above (rc after 0.5s) proves the RESTARTER launched. It cannot
    # prove a watchdog exists, because by then this process is gone. So the
    # verification moves inside the script: start, wait, count; if none is
    # alive, start again WITHOUT the redirects, which is the part that fails;
    # then write what actually happened to logs/watchdog_restart_last.json so
    # a failure is observable instead of silent. Verify the effect, not the
    # invocation -- the rule this file states and this remedy was missing.
    # $like (A160): THIS tree's watchdog by absolute path -- see _watchdog_like.
    # A staged copy of this file must never be able to stop the production one.
    inner = (" $py='%s'; $wd='%s'; $here='%s'; $out='%s'; $err='%s';"
             " $marker='%s'; $like='%s'; $fb=0;"
             " Start-Sleep -Seconds 5;"
             " $w=@(Get-CimInstance Win32_Process -Filter \"name like '%%python%%'\")"
             " | Where-Object { $_.CommandLine -like $like };"
             " $w | ForEach-Object { Stop-Process -Id $_.ProcessId -Force };"
             " Start-Sleep -Seconds 2;"
             " try { Start-Process -FilePath $py -ArgumentList $wd,'--interval','60'"
             " -WorkingDirectory $here -WindowStyle Hidden"
             " -RedirectStandardOutput $out -RedirectStandardError $err }"
             " catch { };"
             " Start-Sleep -Seconds 4;"
             " $a=@(Get-CimInstance Win32_Process -Filter \"name like '%%python%%'\")"
             " | Where-Object { $_.CommandLine -like $like };"
             " if ($a.Count -eq 0) { $fb=1;"
             "   try { Start-Process -FilePath $py -ArgumentList $wd,'--interval','60'"
             "   -WorkingDirectory $here -WindowStyle Hidden } catch { };"
             "   Start-Sleep -Seconds 4;"
             "   $a=@(Get-CimInstance Win32_Process -Filter \"name like '%%python%%'\")"
             "   | Where-Object { $_.CommandLine -like $like } };"
             " $o=[ordered]@{"
             " at=((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'));"
             " alive=$a.Count; fallback_used=$fb };"
             " $o | ConvertTo-Json -Compress | Set-Content -Path $marker"
             " -Encoding utf8"
             % (sys.executable, os.path.join(HERE, "covenant_watchdog.py"), HERE,
                os.path.join(HERE, "logs", "watchdog-stdout.log"),
                os.path.join(HERE, "logs", "watchdog-stderr.log"),
                os.path.join(HERE, "logs", "watchdog_restart_last.json"),
                _watchdog_like()))
    if dry_run:
        return True, "would schedule a detached restart in 5s"
    # CREATE_NO_WINDOW, not DETACHED_PROCESS, and the difference is not
    # cosmetic: the first version used DETACHED_PROCESS and the child never ran
    # at all -- measured with a marker file, twice -- while this function
    # cheerfully returned "scheduled". A remedy that reports success it has not
    # observed is the failure mode this whole file exists to avoid, so the
    # spawn is now CHECKED: half a second later, a process that has already
    # exited is reported as the failure it is.
    try:
        proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-Command", inner], cwd=HERE,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:                                       # noqa: BLE001
        return False, "%s: %s" % (type(e).__name__, e)
    time.sleep(0.5)
    rc = proc.poll()
    if rc is not None:
        return False, "the restarter exited immediately (rc %s) -- nothing was scheduled" % rc
    return True, "restart scheduled in 5s (pid %d); this round finishes first" % proc.pid


def remedy_install_on_phone(measured, dry_run=True):
    """PROPOSE_ONLY, permanently. The person holding the phone confirms an
    install; nothing here may do it for them, and the engine refuses this class
    outright rather than trusting this function to behave."""
    return False, "a person taps this one: open /m on the phone"


# MUTUAL BENEFIT IS DECLARED, NOT INFERRED. Every remedy says who gains, who
# bears the cost, and what cannot be taken back. Declared data can be wrong and
# can be argued with; a number derived by this file from its own assumptions
# would only sound objective. The proposal a PROPOSE_ONLY remedy raises carries
# this block verbatim, so the person deciding reads the cost in the same breath
# as the benefit.
MAX_TARGETED_RERUN = 5     # more than this is a broken tree, not a gap


def remedy_rerun_unclean(measured, dry_run=True):
    """Re-run ONLY the suites that measured nothing. Never the whole sweep.

    THE LINE THIS MUST NOT CROSS, and the operator was asked to hold me to it:
    this remedy may restart the WORLD; it may never edit a CHECK. It runs
    processes. It does not open a test, does not move a threshold, does not
    mark a suite deliberately-off. Restarting a downed node fixes reality;
    editing a suite fixes the scoreboard, and only one of those is repair.

    WHY TARGETED. The full sweep is ~14 minutes; the suites that produced no
    tally are seconds. A loop that repays the whole bill to close a small gap
    is the token waste the operator named on 2026-09-17. It heals the gap.

    WHY IT MAY REPORT FAILURE AND THAT IS CORRECT. If the suites are still
    unclean afterwards the cause is not transient, and this says so rather than
    retrying. A self-healing loop that cannot fail honestly is a loop that
    launders red into green by repetition.

    NEVER writes to ONE_RUN.txt or ONE_SWEEP.txt. Those are G12's evidence of
    when the suites last ran, and a targeted re-run of two suites is not that.
    Overwriting them with a partial run destroyed G12's evidence once already.
    """
    unclean = [s for s in (measured.get("unclean") or []) if s.endswith(".py")]
    if not unclean and measured.get("in_place_unclean"):
        return False, ("the red is an in-place check, not a suite: %s -- run it in this folder; a targeted re-run "
                       "cannot reach it" % ", ".join(measured["in_place_unclean"]))
    if not unclean:
        return False, ("the sweep is red but named no unclean suite -- the "
                       "cause is checks that FAILED, and a re-run is not the "
                       "answer to a real failure")
    if len(unclean) > MAX_TARGETED_RERUN:
        return False, ("%d unclean suites is a broken tree, not a gap -- "
                       "refusing to paper over it: %s"
                       % (len(unclean), ", ".join(unclean[:MAX_TARGETED_RERUN])))
    if dry_run:
        return True, "would re-run only: %s" % ", ".join(unclean)

    # A652 (2026-12-31): started beside the watchdog, never waited for. The re-run brings the gates and the integrity
    # checks with it and takes 7 to 11 minutes; this call sat in the watchdog's own loop, so for that long, once an hour
    # while the sweep was red, nothing looked at the nodes -- and a full run whose last gate fell into the silence read
    # "the watchdog process is DEAD" and stayed red over it. The next pass reads what the re-run found.
    was = ", ".join(unclean)
    running = _sweep_cmdlines()
    if running is None:
        return False, "could not list running processes; not starting a re-run blind"
    if running:
        return False, "a run is already going (%s); its result is read when it has ended" % running[0][:120]
    found = _rerun_found(unclean, measured.get("artifact"))
    if found == NO_RESULT:
        return False, ("was unclean: %s | a targeted re-run was started and ended, or was ended after %d min, without a "
                       "result -- tried again an hour after it began" % (was, RERUN_LIMIT_S / 60))
    if found == RERUN_NO_CHECKS:
        return False, ("was unclean: %s | targeted re-run finished but at least one suite measured no checks"
                       " -- no clean result, held for the full sweep interval" % was)
    if found is not None and found:
        return False, ("was unclean: %s | still unclean after a targeted "
                       "re-run: %s -- not transient, and not mine to fix"
                       % (was, ", ".join(found)))
    if found is not None:
        return False, ("was unclean: %s | clean on a targeted re-run -- the sweep's "
                       "reading was transient. Full verdict still needs a full "
                       "sweep; this only closes the gap." % was)
    try:
        with io.open(SWEEP_HEAL_START, "w", encoding="utf-8") as fh:
            json.dump({"suites": sorted(unclean), "at": time.time()}, fh)
        p = _sweep_launch([sys.executable, "-c", _WITH_LIMIT, str(RERUN_LIMIT_S), sys.executable,
                           os.path.join(HERE, "covenant_one.py"), "--only"] + unclean +
                          ["--out", SWEEP_HEAL], os.path.join(HERE, "logs", "sweep_remedy.log"))
    except Exception as e:                                       # noqa: BLE001
        return False, "the re-run could not be started: %s: %s" % (type(e).__name__, e)
    return True, ("was unclean: %s | a targeted re-run of only these was started (pid %s); a later pass reads it"
                  % (was, getattr(p, "pid", "?")))


SWEEP_HEAL = os.path.join(HERE, "ops", "sweep_heal_last.txt")   # rerun_unclean's targeted re-run transcript
SWEEP_HEAL_START = os.path.join(HERE, "ops", "sweep_heal_started.json")   # which suites, and when (A652)
SWEEP_PAUSE_S = 6 * 3600       # between two full sweeps this road starts
# A re-run's finding stands exactly that long. Within it the full sweep is the next step and asking the same suites again
# tells nothing new; after it the full sweep was due and did not come, so the finding is asked for afresh (A652).
RERUN_HOLDS_S = float(SWEEP_PAUSE_S)


RERUN_RETRY_S = 3600.0         # one that left no result may be tried again after this: the rhythm it had before A652
RERUN_LIMIT_S = 1800.0         # the limit the waiting call had; a small parent holds it now, so nothing hangs for good
_WITH_LIMIT = ("import os, subprocess, sys; subprocess.run(sys.argv[2:], timeout=float(sys.argv[1]), "
               "creationflags=0x08000000 if os.name == 'nt' else 0)")
NO_RESULT = "no result"
RERUN_NO_CHECKS = "no checks"


def _measured_retry(text, requested, at, verdict):
    """Accept a clean suite tally only with the runner's matching per-suite measurements.

    The transcript and raw report are separate writes. An old report can survive an
    interrupted run. Do not promote either file on its own, even with a passing footer.
    """
    import re
    path = os.path.splitext(SWEEP_HEAL)[0] + ".results.json"
    if os.path.getmtime(path) < at or not requested or len(set(requested)) != len(requested):
        return False
    with io.open(path, encoding="utf-8") as fh:
        raw = json.load(fh)
    mode, rows = raw["mode"], raw["suites"]
    if (raw["schema"] != "covenant-one-results-v1" or raw["interrupted"] is not False
            or mode["ci"] is not False or mode["quick"] is not False or type(mode["repeat"]) is not int
            or mode["repeat"] != 1 or not isinstance(mode["only"], list) or sorted(mode["only"]) != requested
            or not isinstance(rows, list) or sorted(r["suite"] for r in rows) != requested
            or type(raw["exit_code"]) is not int
            or raw["exit_code"] != {"PASS": 0, "FAIL": 1, "INCOMPLETE": 2}[verdict]):
        return False
    total, zeros, informational = 0, [], False
    for row in rows:
        if (row["invalid_count"] is not False or type(row["returncode"]) is not int or row["returncode"] != 0):
            return False
        passed, failed, name = row["passed"], row["failed"], row["suite"]
        if passed is None and failed is None:
            # TALLY-PREFIX-MARKER-2026-12-30: use the runner's exact final marker
            # evidence, and only for names registered to use that verdict.
            from covenant_one import INFORMATIONAL, UNCOUNTED_VERDICTS
            if row.get("zero_reason") is not None:
                return False
            if name in INFORMATIONAL and row["state"] == "info" and row["uncounted_pass"] is False:
                informational = True
            elif name not in UNCOUNTED_VERDICTS or row["state"] != "ok" or row["uncounted_pass"] is not True:
                return False
        elif (row["state"] != "ok" or row["uncounted_pass"] is not False or type(passed) is not int
              or passed < 0 or type(failed) is not int or failed != 0):
            return False
        elif passed == 0:
            zeros.append(name)
        elif row.get("zero_reason") is not None:
            return False
        else:
            total += passed
    if raw["measured_nothing"] != zeros:
        return False
    for key, value in (("checks_passed", total), ("checks_failed", 0), ("suites_not_clean", 0),
                       ("suites_unmeasured", 0)):
        field = raw["totals"][key]
        if type(field) is not int or field != value:
            return False
    # The runner can fail a gate or an in-place check independently of these suites.
    # A clean retry never clears that verdict. Only a full sweep can do that.
    if verdict == "FAIL" and raw["gates"] != 1 and not any(
            row["state"].startswith("FAIL") for row in raw["in_place"]):
        return False
    if verdict == "PASS" and raw["gates"] != 0:
        return False
    if re.search(r"(?m)^[ \t]*interrupted[ \t]+yes\b", text):
        return False
    zero_count = re.findall(r"(?m)^[ \t]*ran, measured 0[ \t]+(.*)$", text)
    if len(zero_count) != 1:
        return False
    zero_line = zero_count[0].strip()
    if zeros:
        zero_expected = "%d  -> %s" % (len(zeros), ", ".join(zeros))
        if zero_line != zero_expected and not zero_line.startswith(zero_expected + "  ("):
            return False
    elif zero_line != "0":
        return False
    for label, expected in (("suites run", len(rows)), ("checks passed", total), ("checks failed", 0),
                            ("suites unmeasured", 0)):
        values = re.findall(r"(?m)^[ \t]*" + re.escape(label) + r"[ \t]+(.*)$", text)
        if [v.strip() for v in values] != [str(expected)]:
            return False
    return RERUN_NO_CHECKS if zeros or informational else True


def _rerun_found(unclean, artifact=None, now=None):
    """What the last targeted re-run of exactly these suites found: a list of what is still unclean ([] = all clean),
    RERUN_NO_CHECKS when a finished suite measured nothing, NO_RESULT while incomplete (for RERUN_RETRY_S),
    or None when there was none newer than
    the sweep it answers and no older than RERUN_HOLDS_S. Asked only while no run is going."""
    import re
    now = time.time() if now is None else now
    try:
        with io.open(SWEEP_HEAL_START, encoding="utf-8") as fh:
            start = json.load(fh)
        at = float(start["at"])
        if start["suites"] != sorted(unclean) or not 0 <= now - at <= RERUN_HOLDS_S:
            return None
        if at < os.path.getmtime(os.path.join(HERE, str(artifact or "ONE_RUN.txt"))):
            return None
        if not os.path.exists(SWEEP_HEAL) or os.path.getmtime(SWEEP_HEAL) < at:
            return NO_RESULT if now - at <= RERUN_RETRY_S else None
        with io.open(SWEEP_HEAL, encoding="utf-8", errors="replace") as fh:
            txt = fh.read()
    except (OSError, ValueError, KeyError, TypeError):
        return None
    missing = NO_RESULT if now - at <= RERUN_RETRY_S else None
    tallies = list(re.finditer(r"(?m)^[ \t]*suites not clean\b(.*)$", txt))
    results = list(re.finditer(r"(?m)^[ \t]*RESULT:(.*)$", txt))
    if len(tallies) != 1 or len(results) != 1 or results[0].start() <= tallies[0].end():
        return missing
    verdict = re.fullmatch(r"(PASS|FAIL|INCOMPLETE)\.(?:[ \t]+.*)?", results[0][1].strip())
    tally = re.fullmatch(r"([0-9]+)(?:[ \t]*->[ \t]*(.+))?", tallies[0][1].strip())
    if not verdict or not tally:
        return missing
    if tally[1] != "0":
        names = [x.strip() for x in (tally[2] or "").split(",") if x.strip()]
        if verdict[1] != "FAIL" or (names and (str(len(names)) != tally[1] or not set(names) <= set(unclean))):
            return missing
        return names or ["%s suite(s), not named" % tally[1]]
    try:
        if not tally[2]:
            assessed = _measured_retry(txt, sorted(unclean), at, verdict[1])
            if assessed is True:
                return []
            if assessed == RERUN_NO_CHECKS:
                return RERUN_NO_CHECKS
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError, ImportError):
        pass  # missing, torn or malformed per-suite evidence
    return missing


def _sweep_cmdlines():
    """Command lines of a covenant_one.py already running on this PC (any caller: the daily, a person,
    this remedy). Windows only; elsewhere [] -- and the remedy below runs only where it can look.

    A289 (2026-10-06): this was first written (A278) under the name _sweep_running, which A200-A203 already
    defined above, returning True/False/None. The later definition replaced it for every caller, and
    remedy_evict_test_mesh's `_sweep_running() is not False` saw an empty list, never False: from 2c6eb3c until
    this rename, it refused every eviction as though a sweep owned the test nodes. Its own name now."""
    try:
        import covenant_daily
        return covenant_daily._processes("covenant_one.py", strict=True)
    except Exception:                                            # noqa: BLE001
        return None


def _sweep_going():
    """True while a run of covenant_one.py is going on this PC, False when none is, None when that cannot be told."""
    found = _sweep_cmdlines()
    return None if found is None else bool(found)


def _sweep_launch(cmd, log_path):
    import covenant_quiet
    out = open(log_path, "a", encoding="utf-8")
    return covenant_quiet.popen_survivor(cmd, cwd=HERE, stdout=out, stderr=out)


def remedy_run_full_sweep(measured, dry_run=True):
    """ASYNCHRONOUS: run the full sweep (covenant_one.py) on the core that is on disk now.

    A278 (2026-10-06). After a core landing the newest sweep speaks for code that is gone. This starts one
    sweep, detached (launch_survivor's breakaway path), and the next passes grade it once it has written a
    verdict: sweep_not_current clears whichever way it came out, and a FAIL is then sweep_red's to say.
    It writes only the sweep's own outputs. It declines -- which spends nothing (A261) -- when a sweep is
    already running, when it cannot tell, when it is called from a test or from inside a sweep, and off
    Windows, where it cannot look for a running one."""
    import sys as _sys
    m = measured or {}
    if "verdict" in m:
        # A289 (2026-10-06): serving sweep_red -- ONLY a red a clean targeted re-run has already shown transient.
        # rerun_unclean proves it ("clean on a targeted re-run ... Full verdict still needs a full sweep") and
        # nothing started that sweep, so a 504 from a public website held the road red until the next morning.
        names = [s for s in (m.get("unclean") or []) if isinstance(s, str) and s.endswith(".py")]
        if not names or _rerun_found(names, m.get("artifact")) != []:
            return False, ("sweep_red: no matching measured clean retry since this sweep -- "
                           "a real failure is not a full sweep's to paper over")
    if os.name != "nt":
        return False, "not on Windows: cannot see whether a sweep is already running, so none is started"
    prog = os.path.basename(str(_sys.argv[0] if _sys.argv else "") or "")
    if prog.startswith("test_") or os.environ.get("COVENANT_ONE_TRANSCRIPT") or os.environ.get("COVENANT_INSECURE_MOCK_JUDGE"):
        return False, "called from a test or from inside a sweep; a sweep is never started from there"
    running = _sweep_cmdlines()
    if running is None:
        return False, "could not list running processes; not starting a second sweep blind"
    if running:
        return False, "a sweep is already running (%s); it will speak for the core" % running[0][:120]
    if dry_run:
        return True, "would start covenant_one.py on core %s (the newest sweep measured %s)" % (
            (measured or {}).get("disk_core"), (measured or {}).get("transcript_core"))
    py = os.path.join(HERE, ".venv", "Scripts", "python.exe")
    if not os.path.isfile(py):
        py = _sys.executable
    try:
        p = _sweep_launch([py, os.path.join(HERE, "covenant_one.py")], os.path.join(HERE, "logs", "sweep_remedy.log"))
    except Exception as e:                                       # noqa: BLE001
        return False, "the sweep could not be started: %s: %s" % (type(e).__name__, e)
    return True, "started covenant_one.py (pid %s) on core %s; ~40 min; graded once it writes its verdict" % (
        getattr(p, "pid", "?"), (measured or {}).get("disk_core"))


TRIM_APPS = ("ChatGPT", "msedge", "msedgewebview2", "codex", "claude", "Widgets", "SearchHost")


def _trim_runner(names, dry_run):
    """Windows: empty the working sets of the named background apps, never the one in front of him. Returns a
    dict {trimmed, foreground, before_gb, after_gb} or raises."""
    import subprocess
    ps = ("Add-Type -Namespace CovHw -Name T -MemberDefinition '[DllImport(\"psapi.dll\")] public static extern bool "
          "EmptyWorkingSet(System.IntPtr h); [DllImport(\"user32.dll\")] public static extern System.IntPtr "
          "GetForegroundWindow(); [DllImport(\"user32.dll\")] public static extern uint GetWindowThreadProcessId("
          "System.IntPtr h, out uint pid);'; "
          "$fg = 0; [void][CovHw.T]::GetWindowThreadProcessId([CovHw.T]::GetForegroundWindow(), [ref]$fg); "
          "$fgName = (Get-Process -Id $fg -ErrorAction SilentlyContinue).ProcessName; "
          "$b = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory; $n = 0; "
          "foreach ($p in Get-Process -Name %s -ErrorAction SilentlyContinue) { if ($p.ProcessName -eq $fgName) { continue }; "
          "%s }; Start-Sleep -Seconds 3; $a = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory; "
          "@{trimmed=$n; foreground=$fgName; before_gb=[math]::Round($b/1MB,2); after_gb=[math]::Round($a/1MB,2)} | ConvertTo-Json -Compress"
          % (",".join("'%s'" % n for n in names),
             "$n++" if dry_run else "try { if ([CovHw.T]::EmptyWorkingSet($p.Handle)) { $n++ } } catch {}"))
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=90,
                       creationflags=0x08000000)
    return json.loads(r.stdout.strip() or "{}")


def remedy_trim_idle_apps(measured, dry_run=True):
    """Make room for Tetsu by trimming idle background apps' working sets -- nothing closes, and their pages come
    back the moment they are used.

    A287 (2026-10-06). His words on 2026-10-04 (A252): "also find a way to safely ensure tetsus operation". That
    day nothing fit for Tetsu to load; on 2026-10-06 it happened three times, and each time this trim, done by
    hand, took free memory from 1.6 to 3.3-3.4 GB and his model loaded on the next ask. A252 left "what to CLOSE"
    to him, and that stands: nothing here closes anything. Only the memory case (the keeper names free vs needed),
    only TRIM_APPS, never the app in front of him, at most once an hour."""
    m = measured or {}
    if m.get("needs_gb") is None or m.get("free_gb") is None:
        return False, "not the memory case: nothing a trim can help"
    if os.name != "nt":
        return False, "not Windows: no working sets to trim here"
    try:
        got = _trim_runner(TRIM_APPS, dry_run)
    except Exception as e:                                       # noqa: BLE001
        return False, "the trim could not run: %s: %s" % (type(e).__name__, str(e)[:120])
    if dry_run:
        return True, "would trim %s background app process(es), not %s (in front of him); free %s GB, needs %s GB" % (
            got.get("trimmed"), got.get("foreground") or "?", m.get("free_gb"), m.get("needs_gb"))
    return True, "trimmed %s background app process(es), not %s (in front of him): free %s -> %s GB; needs %s GB" % (
        got.get("trimmed"), got.get("foreground") or "?", got.get("before_gb"), got.get("after_gb"), m.get("needs_gb"))


def remedy_evict_test_mesh(measured, dry_run=True):
    """STATELESS: end the leftover TEST nodes (run_node.py --port 60x0) of a sweep that is not running.

    The match is the port range the sweep uses for its test mesh (6000-6090)
    plus the script name, and the detector has already proved no sweep owns
    them; production nodes are 50x0 and cannot match. A160's lesson stands in
    the other direction here: a glob on the bare script name would match
    production, so the port is part of the pattern.
    """
    import subprocess
    ports = [int(p) for p in (measured or {}).get("test_ports_up") or []]
    if not ports:
        return False, "nothing to evict: no test port is up"
    if dry_run:
        return True, "would end the test nodes on %s" % ", ".join(str(p) for p in ports)
    if _sweep_running() is not False:            # True: a sweep owns them; None: not known -- either way, no eviction
        return False, "a sweep may own them (started since the measurement, or the process list could not be read); nothing ended"
    ps = ("$w=@(Get-CimInstance Win32_Process -Filter \"name like '%%python%%'\")"
          " | Where-Object { $_.CommandLine -match 'run_node\\.py --port 60[0-9]0 ' };"
          " $n=$w.Count; $w | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; $n")
    p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=_NOWIN, cwd=HERE, capture_output=True, text=True, timeout=120)
    return p.returncode == 0, ("ended %s process(es)" % (p.stdout or "").strip()[-8:]) if p.returncode == 0 else (p.stderr or "")[-200:]


def remedy_refresh_defender(measured, dry_run=True):
    """STATELESS: refresh Defender's signatures and start a quick scan -- the two lapses a machine
    can mend by itself. Real-time protection OFF is a person's setting and is NAMED, not changed
    (2026-09-21, his words: "auto fix issues incase im not available": what can be mended
    without touching his settings is; the rest reaches him)."""
    import subprocess
    lapses = list((measured or {}).get("lapses") or [])
    mendable = [x for x in lapses if x.startswith("signatures are") or x.startswith("no scan in")]
    if not mendable:
        return False, "nothing here is mine to mend (%s)" % ("; ".join(lapses)[:160] or "no lapse")
    if dry_run:
        return True, "would refresh signatures and start a quick scan for: " + "; ".join(mendable)
    # A219 (2026-09-21, his words: "Defender should now be run by our system
    # locally any updates must pass our logic and reason"). The update is no
    # longer a fire-and-forget PowerShell line. It goes through
    # covenant_immune.update(), which reads every version BEFORE, pulls the
    # update, reads them AFTER, and judges: a version that moved BACKWARDS,
    # protection that went off, or a service that stopped is a REFUSED verdict
    # -- recorded and named to him, not a silent success. The scan follows only
    # when the update did not fail, and it is pointed at OUR OWN TREE, which is
    # the part of this machine the covenant is answerable for.
    try:
        IM = importlib.import_module("covenant_immune")
        verdict = IM.update()
    except Exception as e:                                       # noqa: BLE001
        return False, "the judged update could not run: %s: %s" % (type(e).__name__, str(e)[:120])
    if verdict.get("verdict") in ("REFUSED", "FAILED"):
        return False, "the update did NOT pass our judgement: %s" % str(verdict.get("why"))[:180]
    try:
        ok_s, says_s = IM.scan(HERE, timeout=1800)
        scanned = "; a scan of our own tree %s" % ("ran" if ok_s else "was refused (" + str(says_s)[:60] + ")")
    except Exception as e:                                       # noqa: BLE001
        scanned = "; the scan could not be started (%s)" % type(e).__name__
    return True, "update %s -- %s%s (for: %s)" % (verdict.get("verdict"), str(verdict.get("why"))[:120],
                                                  scanned, "; ".join(mendable))


def _run_scheduled_task(name):
    """(ok, detail) -- ask Windows to run an already-armed task NOW (schtasks /run). This starts the SAME guarded,
    idempotent run the operator's schedule already makes on its timer; it changes no task config and no file here."""
    import subprocess
    try:
        p = subprocess.run(["schtasks", "/run", "/tn", name], capture_output=True, text=True, timeout=60,
                           creationflags=_NOWIN)
        return p.returncode == 0, ((p.stdout or "") + (p.stderr or "")).strip()[:200]
    except Exception as e:                                        # noqa: BLE001
        return False, "%s: %s" % (type(e).__name__, e)


def _rerun_named(names, dry_run):
    """(ok, detail) for re-running a list of armed sync tasks. ok=False ('held', never counted as a failure) when
    there is nothing to re-run or every /run was refused; ok=True when at least one started."""
    names = list(names or [])
    if not names:
        return False, "no armed sync task to re-run"
    if dry_run:
        return True, "would re-run: " + ", ".join(names)
    ran, failed = [], []
    for n in names:
        ok, detail = _run_scheduled_task(n)
        (ran if ok else failed).append(n if ok else "%s (%s)" % (n, detail))
    if not ran:
        return False, "schtasks /run refused: " + "; ".join(failed)
    return True, "re-ran " + ", ".join(ran) + ("; failed: " + "; ".join(failed) if failed else "")


def remedy_rerun_sync_task(measured, dry_run=True):
    """STATELESS: re-run the armed, guarded, idempotent sync task(s) the detector found present-and-not-firing.
    This does only what the operator-armed schedule already does on its own timer -- it changes no config and no
    file here, and under a DRY/staged pass (A244) it runs nothing."""
    return _rerun_named((measured or {}).get("not_firing"), dry_run)


def remedy_trigger_mirror_sync(measured, dry_run=True):
    """STATELESS: re-run the guarded, idempotent task that owns a lagging HF/website mirror copy -- the same run
    its schedule makes. A public GitHub push is never here; that is repo_autopush's, and PROPOSE_ONLY."""
    return _rerun_named((measured or {}).get("rerun_tasks"), dry_run)


def remedy_propose_unison_feed(measured, dry_run=True):
    """PROPOSE_ONLY, never executed by the engine. The feed runs on TETSU; this machine cannot restart it, and
    reaching across to his machine to restart a service is not reversible from here. apply_remedy refuses the
    class and turns this into a proposal carrying the covenant's reading and the cost beside the gain."""
    return False, "the unison feed runs on TETSU; a person restarts or unsticks it there"


REMEDIES = {
    "prefer_live_road": {"fn": remedy_prefer_live_road, "klass": PROPOSE_ONLY,
                         "for": ["route_redundancy"], "kind": "needs a person",
                         "touches": ["local peer road, including phone"],
                         "benefit": {"gains": ["a person can inspect an alternate replying road"],
                                     "cost": ["a reply does not verify identity"], "irreversible": []}},
    "rerun_sync_task": {"fn": remedy_rerun_sync_task, "klass": AUTO_REVERSIBLE,
                        "for": ["sync_task_not_firing"], "kind": "stateless",
                        # Async, and graded by a later pass: schtasks /run returns at once while the task runs on,
                        # and a run in flight reports result 0x41301 ('currently running'), which a synchronous
                        # re-sense would read as still-not-firing and quarantine a remedy that works -- the exact
                        # fetch_build / restart_nodes trap. The day's budget keeps a persistently-failing task
                        # from being hammered every pass; a task the re-run cannot revive is graded 'did not fix'
                        # and quarantined for a person, which is correct.
                        "async_for": ["sync_task_not_firing"], "grade_after_s": 900.0, "cooldown_s": 1800,
                        "touches": ["an already-armed, guarded sync task's next run (re-run only; the schedule and its config are untouched)"],
                        "benefit": {"gains": ["a mirror task that stalled or last failed runs again without waiting for its timer or a person",
                                              "the sync fabric keeps moving"],
                                    "cost": ["one extra guarded, idempotent run (the task's own ff-only / opsec gates still apply); a task that keeps failing is quarantined for a person"],
                                    "irreversible": []}},
    "trigger_mirror_sync": {"fn": remedy_trigger_mirror_sync, "klass": AUTO_REVERSIBLE,
                            "for": ["mirror_lag"], "kind": "stateless",
                            # Two feed readings to catch up before grading (the feed moves every interval_s), same
                            # async reasoning as rerun_sync_task.
                            "async_for": ["mirror_lag"], "grade_after_s": 1800.0, "cooldown_s": 1800,
                            "touches": ["the guarded sync task that owns a lagging HF/website copy (re-run only; no config change, no GitHub push)"],
                            "benefit": {"gains": ["an HF or website copy stuck behind the unison target is re-synced by its own task, without a person"],
                                        "cost": ["one extra guarded, idempotent run; the github copy is never touched here"],
                                        "irreversible": []}},
    "propose_unison_feed": {"fn": remedy_propose_unison_feed, "klass": PROPOSE_ONLY,
                            "for": ["unison_feed_stale"], "kind": "needs a person",
                            "touches": ["the unison feed on TETSU"],
                            "benefit": {"gains": ["the whole sync fabric stops being frozen by a stuck or dead feed",
                                                  "downstream tasks stop reading a stale 'nothing due' as quiet"],
                                        "cost": ["a person's attention on TETSU to restart or unstick the feed"],
                                        "irreversible": []}},
    "refresh_defender": {"fn": remedy_refresh_defender, "klass": AUTO_REVERSIBLE,
                         "for": ["defense_lapse"], "kind": "stateless",
                         "touches": ["Defender's signature update, judged by covenant_immune.update(), and a scan of our own tree; never its settings"],
                         "benefit": {"gains": ["stale signatures are refreshed without waiting for him", "a fortnight without a scan ends"],
                                     "cost": ["minutes of CPU for the scan; a network fetch for the signatures"],
                                     "irreversible": []}},
    "evict_test_mesh": {"fn": remedy_evict_test_mesh, "klass": AUTO_REVERSIBLE,
                        "for": ["stale_test_mesh"], "kind": "stateless",
                        "touches": ["test nodes on ports 6000-6090"],
                        "benefit": {"gains": ["the next sweep finds its ports free", "no person ends a stray process by hand"],
                                    "cost": ["nothing kept: a test mesh holds no chain anyone keeps"],
                                    "irreversible": []}},
    "rerun_unclean": {"fn": remedy_rerun_unclean, "klass": AUTO_REVERSIBLE,
                      "for": ["sweep_red"], "kind": "stateless",
                      # A290 (2026-10-06): its clean re-run cannot clear sweep_red by itself -- only the full sweep
                      # it now hands to run_full_sweep (A289) can. Graded at once, it read "did not fix" every time
                      # and was quarantined, which then blocked the chain. Graded after the full sweep has had time.
                      "async_for": ["sweep_red"], "grade_after_s": 5400.0,
                      "still_going": "_sweep_going", "grade_by_s": 10800.0,                # A667: see run_full_sweep
                      "touches": ["ops/sweep_heal_last.txt", "ops/sweep_heal_started.json"],
                      "benefit": {"gains": ["a suite that measured NOTHING is made to measure",
                                            "red that is transient clears; red that is real is named"],
                                  "cost": ["the minutes a run of only those suites takes, beside the watchdog (A652)"],
                                  "irreversible": []}},
    # A287 (2026-10-06): room for Tetsu, by trimming idle background apps; nothing closes (A252: closing is his).
    "trim_idle_apps": {"fn": remedy_trim_idle_apps, "klass": AUTO_REVERSIBLE,
                       "for": ["tetsu_cannot_answer"], "kind": "stateless", "cooldown_s": 3600,
                       "touches": ["idle background apps' working sets (pages return on use; nothing closes)"],
                       "benefit": {"gains": ["Tetsu can load and answer again without a person freeing memory"],
                                   "cost": ["a background app pages back in when he next uses it -- a moment's lag, "
                                            "never the app in front of him"],
                                   "irreversible": []}},
    # A377's "break_stall" is registered after its function is defined (below).
    # A278 (2026-10-06): a sweep of the core on disk, at most once in SWEEP_BUDGET_S, graded once it wrote.
    "run_full_sweep": {"fn": remedy_run_full_sweep, "klass": AUTO_REVERSIBLE,
                       "for": ["sweep_not_current", "sweep_red"], "kind": "stateless",
                       "async": True, "cooldown_s": SWEEP_PAUSE_S, "grade_after_s": 3600.0,
                       # A667 (2027-01-02): a run takes about 85 minutes now. Judged at 60 it read "did not fix" while it
                       # was still going, twice is a quarantine, and the repair that works was refused. So "did not
                       # fix" waits until no run is going any more, for three hours at most.
                       "still_going": "_sweep_going", "grade_by_s": 10800.0,
                       "touches": ["the sweep's transcript (ONE_RUN.txt)", "this PC's CPU for ~85 min"],
                       "benefit": {"gains": ["the road's verdict speaks for the code that is running",
                                             "a landing is measured within two hours, not the next morning"],
                                   "cost": ["~85 min of CPU beside Tetsu and the nodes, at most once in 6 h"],
                                   "irreversible": []}},
    "restart_nodes": {"fn": remedy_restart_nodes, "klass": AUTO_REVERSIBLE,
                      "for": ["source_drift", "node_down"], "kind": "stateless",
                      # A240: inside a node the restart runs detached and finishes after this
                      # pass, so grading it against an immediate re-sense would read "did not
                      # fix" twice and quarantine a remedy that works (the detect_source_drift
                      # docstring's own warning). Graded after the rolling restart has had time
                      # to prove all three back.
                      "async_for": ["source_drift", "node_down"], "grade_after_s": 180.0,
                      "touches": ["nodes"],
                      "benefit": {"gains": ["the mesh runs the code that is on disk",
                                            "a node that is down answers again"],
                                  "cost": ["one node unreachable for a few seconds, one at a time"],
                                  "irreversible": []}},
    "fetch_build": {"fn": remedy_fetch_build, "klass": AUTO_REVERSIBLE,
                    "for": ["build_stale_on_pc", "phone_build_behind_core"],
                    # An hour, because this is retried hourly and it can only
                    # clear phone_build_behind_core once a NEWER green build
                    # exists to fetch. Judging it sooner grades the build runner,
                    # not the remedy.
                    "async_for": ["phone_build_behind_core"], "grade_after_s": 3600.0,
                    "looking_clears": ["build_stale_on_pc"],       # A667: it says only that nobody has looked; a look ends it
                    "kind": "undoable",
                    "undo": "restore the previous ops/app/latest.json",
                    "touches": ["ops/app"],
                    "benefit": {"gains": ["the newest build is here when the phone asks"],
                                "cost": ["~45 MB of disk and one authenticated download"],
                                "irreversible": []}},
    "rotate_log": {"fn": remedy_rotate_log, "klass": AUTO_REVERSIBLE,
                   "for": ["log_bloat"], "kind": "undoable",
                   "undo": "rename the rotated file back", "touches": ["logs"],
                   "benefit": {"gains": ["the disk stops filling", "the log stays readable"],
                               "cost": ["a reader must look in the rotated file for older lines"],
                               "irreversible": []}},
    "resync_held_core": {"fn": remedy_resync_held_core, "klass": AUTO_REVERSIBLE,
                         "for": ["held_core_drift"], "kind": "undoable",
                         "undo": "git checkout -- pending-v8.38/covenant_unified_v8.py",
                         "touches": ["held copies of the core"],
                         "benefit": {"gains": ["P18 stops failing on a copy nobody made",
                                               "one version names one set of bytes again"],
                                     "cost": ["a tracked file is rewritten; git holds the previous bytes"],
                                     "irreversible": []}},
    "restart_watchdog": {"fn": remedy_restart_watchdog, "klass": AUTO_REVERSIBLE,
                         "for": ["watchdog_stale"], "kind": "stateless",
                         "touches": ["the watchdog process"],
                         "benefit": {"gains": ["the checks that are deployed are the checks running (P14)"],
                                     "cost": ["a gap of a few seconds with nothing watching the nodes"],
                                     "irreversible": []}},
    "restart_headscale": {"fn": remedy_restart_headscale, "klass": AUTO_REVERSIBLE,
                          "for": ["headscale_down"], "kind": "stateless",
                          "touches": ["the headscale control-plane process (in WSL)"],
                          "benefit": {"gains": ["our own Tailscale control plane keeps coordinating the mesh"],
                                      "cost": ["a few seconds with the coordinator down; existing tunnels keep flowing"],
                                      "irreversible": []}},
    "restart_git_host": {"fn": remedy_restart_git_host, "klass": AUTO_REVERSIBLE,
                         "for": ["git_host_down"], "kind": "stateless",
                         "touches": ["the git-host server process (in WSL)"],
                         "benefit": {"gains": ["clone/push over the self-hosted git host comes back"],
                                     "cost": ["a few seconds with the git host down; existing clones are unaffected"],
                                     "irreversible": []}},
    "dispatch_phone_build": {"fn": remedy_dispatch_phone_build, "klass": AUTO_REVERSIBLE,
                             "for": ["phone_build_behind_core"], "kind": "stateless",
                             # The build takes about ten minutes; thirty is the
                             # window, so a slow runner is not graded as a failure
                             # and a build that never arrives still is.
                             # A261-WINDOW (2026-10-05): thirty minutes graded the
                             # wrong thing. The condition clears only when
                             # fetch_build has COLLECTED the APK, and fetch runs
                             # on its own hour. The dispatches of 09-28 15:14 and
                             # 10-03 08:41 both built: their APKs reached the PC at
                             # 16:21 and 09:17 (ops/app/), after "did not fix" at
                             # 15:45 and 09:11 -- and the two misgrades quarantined
                             # the phone's only route to a new core. Two hours
                             # covers build plus a fetch cycle; a build that never
                             # arrives is still graded so.
                             "async": True, "cooldown_s": 86400, "grade_after_s": 7200.0,
                             "touches": ["the build runner"],
                             "benefit": {"gains": ["an APK carrying the core that is on main",
                                                   "the phone's auto-update has something newer to find"],
                                         "cost": ["about ten minutes of his GitHub Actions account"],
                                         "irreversible": []}},
    "rehash_bundle": {"fn": remedy_rehash_bundle, "klass": AUTO_REVERSIBLE,
                      "for": ["manifest_stale"], "kind": "undoable",
                      "undo": "git checkout -- MANIFEST.sha256",
                      "touches": ["the delivery manifest"],
                      "benefit": {"gains": ["the sweep's integrity phase means something again",
                                            "\"gates BLOCKED\" stops being permanent furniture"],
                                  "cost": ["one tracked file rewritten, to be carried by the next commit"],
                                  "irreversible": []}},
    "schedule_watchdog_restart": {"fn": remedy_schedule_watchdog_restart,
                                  "klass": AUTO_REVERSIBLE, "for": ["watchdog_stale"],
                                  # A scheduled restart lands in minutes; fifteen
                                  # is the window. A286: and the noise window too --
                                  # never a second restart before the first is graded.
                                  "kind": "stateless", "async": True, "grade_after_s": 900.0, "noise_s": 900.0,
                                  "touches": ["the watchdog process"],
                                  "benefit": {"gains": ["the watchdog runs the modules that are on disk, without a person"],
                                              "cost": ["a few seconds with nothing watching the nodes"],
                                              "irreversible": []}},
    "install_on_phone": {"fn": remedy_install_on_phone, "klass": PROPOSE_ONLY,
                         "for": ["app_build_gap", "app_install_futile"], "kind": "needs a person",
                         "touches": ["the phone"],
                         "benefit": {"gains": ["the phone stops running a build that cannot update itself",
                                               "the mesh stops running two sources (A20)"],
                                     "cost": ["a person's attention, and a moment of the phone's node being down"],
                                     "irreversible": ["an installed build replaces the one that is there"]}},
}


PROBATION_AFTER_S = 86400     # A293: a quarantined remedy may try once more a day after its last failure


def quarantine_state(name, ledger=None, now=None):
    """('ok' | 'quarantined' | 'probation', time of the last counted failure or None).

    A remedy measured failing QUARANTINE_AFTER times is quarantined. Reset by a measured success, or by an
    explicit `recalibrated` row -- see recalibrate(). Never by deleting history.

    PROBATION (A293, 2026-10-06, his words: "keep expanding the highway"). A quarantine had no way back but a
    person: restart_nodes, quarantined on 2026-10-02 over stale pins fixed days before, refused every
    source_drift for four days (A292). Now, PROBATION_AFTER_S after its last failure, a quarantined remedy is
    offered ONE attempt: a success clears it as any success does; a failure renews the quarantine for another
    day. At most one retry a day, each marked in the ledger. Every other refusal still applies."""
    now = time.time() if now is None else now
    fails, last_fail = 0, None
    for row in read_ledger(ledger):
        if row.get("remedy") != name:
            continue
        if row.get("outcome") in ("fixed", "recalibrated"):
            fails, last_fail = 0, None
        elif row.get("outcome") == "did not fix":
            fails += 1
            last_fail = float(row.get("at") or 0) or last_fail
    if fails < QUARANTINE_AFTER:
        return "ok", last_fail
    if last_fail is not None and now - last_fail >= PROBATION_AFTER_S:
        return "probation", last_fail
    return "quarantined", last_fail


def quarantined(name, ledger=None, now=None):
    """A remedy measured failing QUARANTINE_AFTER times is not offered -- except on probation (A293)."""
    return quarantine_state(name, ledger, now)[0] == "quarantined"


def recalibrate(name, why, ledger=None):
    """Clear a quarantine that measured the wrong thing, on the record.

    The first live pass quarantined fetch_build after two runs that both did
    exactly what they should: it was being graded against app_build_gap -- "the
    phone is behind" -- which fetching cannot clear. The counter was right
    about the pairing and wrong about the remedy. This writes WHY the count no
    longer applies, so the reset is auditable rather than invisible; the
    failures stay in the file above it.
    """
    return write_ledger({"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "at": round(time.time(), 1),
                         "remedy": name, "outcome": "recalibrated", "why": why}, ledger)


# ----------------------------------------------------------------- the road watching itself (A377)
#
# His words, 2026-10-19: "get it right look at past issues and you and tetsu find a constantly healing fix", then
# "that he can handle alone". The record holds the same failure ten times (A155, A259, A261, A286, A289, A290,
# A292, A295, A376, and A293's day-long probation): a condition stayed PRESENT while every remedy for it was held --
# quarantined by a grading mistake, waiting out a cooldown, or waiting on another remedy -- and each time a PERSON
# found it by reading this ledger, hours or days later, and fixed that one instance. Replayed over the whole ledger
# (2026-09-16 to 10-19) the definition below finds 52 such runs of two hours or more, among them every case above
# and A376's own shape on 10-07, 10-08 and 10-15 that nobody had noticed. Nothing watched the road's PROGRESS.
#
# road_stalled reads this ledger: a condition whose newest unbroken run of live rows has no remedy that RAN, for
# STALL_AFTER_S or more. break_stall answers the stalls held only by the road's own soft hold -- a quarantine -- with
# one retry of the held remedy, the quarantine lifted for that attempt and the noise hour skipped; every other gate
# stands (class, NEVER_AUTOMATIC, his choices, stateless-or-undo, a declared budget). Retries back off: 2, 4, 8,
# 16 h, then once a day. A stall held by anything else -- a remedy that declined on its own grounds, one waiting on
# another (A376's shape), a person's decision -- is not retried: it stays PRESENT and is told once (A367's alert
# push), with the chain of holds, which is what Tetsu asked for: "keep the road in the stall state" and say so.

STALL_AFTER_S = 2 * 3600       # Tetsu, 2026-10-19: "Two hours seems reasonable"
STALL_GAP_S = 3 * 3600         # rows further apart than this belong to different episodes
STALL_LOOKBACK_S = 3 * 86400
STALL_BACKOFF_CAP_S = 86400
_ACTED = ("fixed", "started", "did not fix")


def _hold_kind(row):
    """'quarantine' (the road's own soft hold, retryable), 'self-wait' (a remedy waiting on another), 'person'
    (a proposal: a person decides), or 'declined' (the remedy's own grounds)."""
    w = str(row.get("why") or row.get("detail") or "")
    if row.get("outcome") == "proposed":
        return "person"
    if w.startswith("quarantined:"):
        return "quarantine"
    if "speaks first" in w:
        return "self-wait"
    return "declined"


def stalls(rows, now=None, stall_after_s=STALL_AFTER_S, gap_s=STALL_GAP_S):
    """Every detector whose NEWEST unbroken run of live ledger rows (gaps under gap_s, the newest within gap_s of
    now) holds no remedy that ran, lasting stall_after_s or more. A run of proposals alone is a person's decision,
    not a stall. road_stalled's own rows are never counted (the road does not stall on watching itself)."""
    import collections
    now = time.time() if now is None else now
    by = collections.defaultdict(list)
    for r in rows:
        d = r.get("detector")
        if (not d or d == "road_stalled" or r.get("dry_run") or r.get("repeat")
                or r.get("outcome") in ("recalibrated", "correction") or not r.get("at")):
            continue
        by[d].append(r)
    out = []
    for d, rs in sorted(by.items()):
        rs.sort(key=lambda r: float(r["at"]))
        if now - float(rs[-1]["at"]) >= gap_s:
            continue                       # no longer being worked on: it cleared, or nothing is offered
        run = []
        for r in reversed(rs):
            if run and float(run[-1]["at"]) - float(r["at"]) >= gap_s:
                break
            if r.get("ran") is True or r.get("outcome") in _ACTED:
                break
            run.append(r)
        if not run or now - float(run[-1]["at"]) < stall_after_s:
            continue
        if all(x.get("outcome") == "proposed" for x in run):
            continue
        holds = {}
        for x in reversed(run):            # oldest first, so the newest reason per remedy is the one kept
            holds[x.get("remedy")] = {"kind": _hold_kind(x), "why": str(x.get("why") or x.get("detail") or "")[:160]}
        out.append({"detector": d, "since": run[-1].get("t"), "since_at": float(run[-1]["at"]),
                    "hours": round((now - float(run[-1]["at"])) / 3600.0, 1), "rows": len(run), "holds": holds})
    return out


def detect_road_stalled(health=None, rows=None, now=None, ledger=None):
    """The road itself is stuck: a condition PRESENT for STALL_AFTER_S while every repair for it was held and none
    ran, held by the road's own holds (a quarantine, or one remedy waiting on another). Stalls held only by a
    remedy's own grounds or a person's decision are reported in 'waiting', not PRESENT: their own detector already
    says so. break_stall answers this one."""
    now = time.time() if now is None else now
    if rows is None:
        path = ledger or LEDGER
        try:
            with open(path, encoding="utf-8") as fh:
                raw = fh.readlines()
        except OSError as e:
            # Rule 9: a ledger it cannot read is UNDETERMINED, never "nothing is stalled". The road's own progress
            # is exactly what it cannot see here.
            return {"state": UNKNOWN, "measured": {"why": "the highway ledger cannot be read: %s" % e}}
        out = []
        for line in raw:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if float(r.get("at") or 0) >= now - STALL_LOOKBACK_S:
                out.append(r)
        rows = out
    st = stalls(rows, now)
    road = [s for s in st if any(h["kind"] in ("quarantine", "self-wait") for h in s["holds"].values())]
    measured = {"stalled": road, "waiting": [{"detector": s["detector"], "hours": s["hours"],
                                              "why": sorted({h["why"][:90] for h in s["holds"].values()})[:2]}
                                             for s in st if s not in road],
                "stall_after_h": STALL_AFTER_S / 3600.0}
    if ledger:
        measured["_ledger"] = ledger
    if road:
        measured["why"] = "; ".join("%s red %.1f h, nothing ran: %s" % (
            s["detector"], s["hours"], ", ".join("%s %s" % (k, v["kind"]) for k, v in s["holds"].items()))
            for s in road)
    return {"state": PRESENT if road else ABSENT, "measured": measured}


def _stall_backoff_s(n_before):
    return min(STALL_AFTER_S * (2 ** max(0, n_before)), STALL_BACKOFF_CAP_S)


def remedy_break_stall(measured, dry_run=True):
    """STATELESS: one retry of each quarantined remedy the road is stalled on, through apply_remedy with
    stall_break=True -- the quarantine lifted for that attempt and the noise hour skipped; every other gate stands.
    Backs off per (remedy, condition): 2, 4, 8, 16 h, then daily. A stall held by anything but a quarantine is not
    the road's to retry: declined, with the chain, so road_stalled stays PRESENT and is told."""
    m = measured or {}
    ledger = m.get("_ledger")
    rows = read_ledger(ledger)
    now = time.time()
    targets, waits, later = [], [], []
    for s in m.get("stalled") or []:
        for rem, h in (s.get("holds") or {}).items():
            r = REMEDIES.get(rem) or {}
            # A377b (2026-10-19, from Moltbook m/general, AiiCLI "Agent retries multiply damage when tools lose
            # acknowledgements"): a retry on an action with a real-world side effect can REPEAT that action when the
            # first outcome was ambiguous. break_stall only ever retries a STATELESS remedy (one that changes no file
            # or database -- a restart, a re-measure, a re-run), so a repeat is harmless by construction. A future
            # stateful remedy added to the AUTO_REVERSIBLE set must never be auto-retried here; this makes that
            # explicit rather than relying on the reader.
            if h.get("kind") != "quarantine" or r.get("klass") != AUTO_REVERSIBLE or r.get("kind") != "stateless":
                why = h.get("why", "")[:90]
                if r.get("kind") != "stateless" and r.get("klass") == AUTO_REVERSIBLE and h.get("kind") == "quarantine":
                    why = "not retried: a stateful remedy's retry could repeat its action (A377b)"
                waits.append("%s/%s: %s" % (s["detector"], rem, why))
                continue
            # retries since this remedy last FIXED something (or was recalibrated), within the lookback: a retry
            # ends the stall's run, so counting within one run would reset the backoff every time
            reset = max([float(x.get("at") or 0) for x in rows if x.get("remedy") == rem
                         and x.get("outcome") in ("fixed", "recalibrated")] + [now - STALL_LOOKBACK_S])
            prior = [x for x in rows if x.get("remedy") == rem and x.get("detector") == s["detector"]
                     and x.get("stall_break") and float(x.get("at") or 0) > reset]
            if prior and now - max(float(x["at"]) for x in prior) < _stall_backoff_s(len(prior) - 1):
                later.append("%s/%s (retry %d waits %.0f h)" % (s["detector"], rem, len(prior) + 1,
                                                                 _stall_backoff_s(len(prior) - 1) / 3600.0))
                continue
            targets.append((s["detector"], rem))
    if not targets:
        return False, ("nothing a retry can break%s%s" % (
            (" -- waiting on their own grounds or a person: " + "; ".join(waits)) if waits else "",
            (" -- backing off: " + ", ".join(later)) if later else ""))
    if dry_run:
        return True, "would retry once, quarantine lifted: %s" % ", ".join("%s/%s" % t for t in targets)
    done, ran_any = [], False
    for d, rem in targets:
        cond = DETECTORS[d]() if d in DETECTORS else {"state": UNKNOWN, "measured": {}}
        if cond.get("state") != PRESENT:
            done.append("%s: no longer present" % d)
            continue
        row = apply_remedy(rem, cond, d, dry_run=False, ledger=ledger, stall_break=True)
        ran_any = ran_any or bool(row.get("ran"))
        done.append("%s/%s %s" % (d, rem, row.get("outcome")))
    return ran_any, "; ".join(done)


# A377: registered here, after the functions and the two dicts exist (the dicts are defined above this block).
DETECTORS["road_stalled"] = detect_road_stalled
REMEDIES["break_stall"] = {"fn": remedy_break_stall, "klass": AUTO_REVERSIBLE,
                           "for": ["road_stalled"], "kind": "stateless", "noise_s": 900,
                           "touches": ["another remedy's quarantine, lifted for one retry; the noise hour skipped "
                                       "for it"],
                           "benefit": {"gains": ["a remedy quarantined by a grading mistake is tried again within "
                                                 "hours, not days, and without a person reading the ledger"],
                                       "cost": ["one more run of a remedy that may fail again; backed off to once a "
                                                "day"],
                                       "irreversible": []}}


# ----------------------------------------------------------------- A407: parallel-OS redundancy
#
# RESILIENCE / REDUNDANCY (2026-11-02, the operator: "we need our own operating systems running
# parallel ... Windows, Python, Linux, the whole 9"). covenant_failover senses whether a critical
# fleet service has a LIVE REDUNDANT INSTANCE on a DIFFERENT OS/host, and whether an OS environment
# the fleet depends on is down. Kept in its OWN module so this file is not clobbered while the
# sync-fabric and auto-onboard branches also grow it; the whole integration is ONE hook -- at import,
# merge its three senses and two repairs into the registries above, so sense(), run_once(), the orb
# (highway_detail reads list(DETECTORS)) and H1 all see them with no other change here. Failover to an
# ALREADY-provisioned standby is AUTO_REVERSIBLE; provisioning a NEW environment stays PROPOSE_ONLY.
try:
    import covenant_failover as _failover
    _failover.register(DETECTORS, REMEDIES)
except Exception:                                            # noqa: BLE001 -- a missing module never stops the road
    pass


def _recent_identical(name, detector, ledger=None, within_s=None, include_dry=True):
    """The last row for this (remedy, detector) if it is younger than the cooldown.

    A DRY RUN IS NOT AN ATTEMPT (2026-09-25). With include_dry=False -- a real
    repair asking -- rows that only rehearsed are passed over. Measured that
    evening: a test's dry pass wrote "restart_nodes ... dry run" into the live
    ledger at 18:45:50, and for the next hour every real pass printed "last dry
    run ... nothing done this pass" while three nodes ran a stale core. A
    rehearsal still holds another rehearsal, so the ledger stays quiet.

    The first hour of live running wrote the same proposal row every 66 seconds,
    twenty-four times, each one re-loading the judge to re-ask a question whose
    answer had not changed. A ledger that repeats itself is a ledger nobody
    reads, and an alert nobody reads is A60's defect. Repeats are skipped, not
    written, and the condition still surfaces through run_once's return.
    """
    within_s = ROW_COOLDOWN_S if within_s is None else within_s
    now = time.time()
    for row in reversed(read_ledger(ledger)):
        if row.get("remedy") == name and row.get("detector") == detector:
            if row.get("dry_run") and not include_dry:
                continue
            return row if (now - float(row.get("at", 0))) < within_s else None
    return None


def _recent_spend(name, detector, ledger=None, within_s=None, include_dry=True):
    """The last row for this (remedy, detector) that SPENT -- the remedy ran -- if it is younger than
    within_s, else None. A refusal, a hold or a proposal spends nothing (A261)."""
    within_s = ROW_COOLDOWN_S if within_s is None else within_s
    now = time.time()
    for row in reversed(read_ledger(ledger)):
        if row.get("remedy") != name or row.get("detector") != detector:
            continue
        if row.get("dry_run") and not include_dry:
            continue
        if row.get("ran") is True or row.get("outcome") == "started":
            return row if (now - float(row.get("at", 0))) < within_s else None
    return None


def ask_the_covenant(sentence):
    """What this covenant's own seat says about doing a thing, in its own words.

    Not a vote and not permission: the deployed student is a compressed model
    and its own verdict text says to treat a finding as a flag to review. It is
    here because a proposal that cites the covenant should cite the covenant
    that is RUNNING, measured now, rather than a paragraph a session wrote.
    HELD is reported as held -- an "I don't know" that is read as a No is how
    an abstention becomes a veto (A132's neighbourhood).
    """
    try:
        import covenant_judge_fallback as FB
        import covenant_unified_v8 as cov
        j = FB.FallbackJudge()
        v = j.evaluate({"action": sentence}, cov.DIVINE_PRINCIPLES)
        if getattr(v, "not_understood", False):
            verdict = "held -- no finding"
        elif getattr(v, "is_violation", False) or getattr(v, "violates", False):
            verdict = "flagged for review"
        else:
            verdict = "clean"
        return {"seat": getattr(v, "judge_id", "?"), "verdict": verdict,
                "said": str(getattr(v, "reasoning", ""))[:240],
                "principles_put_to_it": len(cov.DIVINE_PRINCIPLES)}
    except Exception as e:                                       # noqa: BLE001
        return {"seat": "unavailable", "verdict": UNKNOWN,
                "said": "%s: %s" % (type(e).__name__, e), "principles_put_to_it": 0}


def propose(name, condition, detector, r=None):
    """The fields a PROPOSE_ONLY remedy contributes to its ledger row."""
    r = r or REMEDIES.get(name) or {}
    sentence = "%s: %s, because %s was measured %s here" % (
        name, (r.get("kind") or "?"), detector, (condition or {}).get("state", UNKNOWN))
    return {
        "outcome": "proposed",
        "why": "class %s is never executed by the engine -- a person decides" % r.get("klass"),
        "measured": (condition or {}).get("measured", {}),
        "mutual_benefit": r.get("benefit", {}),
        "covenant": ask_the_covenant(sentence),
        "undo": r.get("undo", "n/a (stateless)" if r.get("kind") == "stateless" else "none on record"),
    }


def apply_remedy(name, condition, detector, dry_run=True, ledger=None, choices=None,
                 cooldown_s=None, stall_break=False):
    """Run one remedy against one measured condition. Returns a ledger row.

    Every refusal is a row too: a refusal nobody can see is indistinguishable
    from a bug that swallowed the work.

    stall_break (A377): called by break_stall for a condition the road has been stuck on -- the quarantine is
    lifted for this one attempt and the noise hour skipped. Nothing else is: a declared budget, the class,
    NEVER_AUTOMATIC, his choices and stateless-or-undo all still refuse.
    """
    r = REMEDIES.get(name)
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "at": round(time.time(), 1),
           "remedy": name, "detector": detector, "dry_run": bool(dry_run)}
    if stall_break and cooldown_s is None:
        cooldown_s = 0                     # the noise hour only: max(0, declared) below keeps a declared budget
    if not r:
        row.update(outcome="refused", why="no such remedy")
        return write_ledger(row, ledger)

    # WHO GAINED AND WHO PAID -- ON EVERY ROW, NOT ONLY THE REFUSALS.
    #
    # The operator, 2026-09-17: "Its only dangerous without mutual benefit."
    # That is a sharper test than the one this file was using. A quiet repair
    # is not dangerous because it is quiet; it is dangerous when it is
    # ASYMMETRIC -- when the system keeps running and the operator carries a
    # false belief, having never been told the price.
    #
    # Measured here the same day: a REFUSAL called propose() and carried gains,
    # cost and who pays. An APPLICATION recorded only outcome="fixed". So this
    # loop stated the price when nothing happened and withheld it when
    # something did -- the exact asymmetry, sitting inside the mechanism
    # written to prevent it. The benefit now rides every row, so a repair that
    # succeeded can still be audited for what it cost.
    # AND IT IS MARKED AS A CLAIM, BECAUSE IT IS ONE.
    #
    # The operator, 2026-09-17, on whether a thing is dangerous: "That's my
    # call." He is right, and it lands on this dict. Every gains/cost line in
    # REMEDIES was written by me, and so was every klass -- the judgment that a
    # remedy is safe enough to run without asking him. A benefit stated in a
    # ledger row reads as a finding. It is not. It is an assertion awaiting his
    # ratification, and the difference matters precisely here, because a system
    # that grades its own benefit and then acts on that grade has closed the
    # loop his authority is supposed to sit inside.
    #
    # This is CLAUDE.md rule 5 in the one place it costs something: a
    # denominator can be measured, what COUNTS cannot. Whether the gain is
    # worth the cost is scope, and scope is his.
    #
    # ops/OPERATOR_CHOICES.json is the lever and it is currently EMPTY. Nothing
    # in this file is presently constrained by anything he has written down.
    if isinstance(r.get("benefit"), dict):
        row["benefit"] = dict(r["benefit"], claimed_by="claude, not ratified")

    # The cooldown comes FIRST, before any work: a repeat within the hour costs
    # a subprocess, a model load, or a download, and buys a line identical to
    # the one above it.
    # A remedy may ask for a longer budget than the default hour. The first one
    # to need it is dispatch_phone_build: the hourly default would ask for up
    # to twenty-four ten-minute CI runs a day on his account, which is his
    # money spent by my scheduler. Once a day is what the thing is actually
    # for -- the core does not change hourly, and nothing is waiting on it
    # faster than a person can tap an install.
    # A DECLARED BUDGET IS NOT NOISE SUPPRESSION. cooldown_s=0 means "a person
    # typed --repair, do not make them wait an hour for a line they have
    # already read" -- and it used to skip a remedy's OWN budget too, which is
    # how one manual run of mine asked the build runner for a second
    # ten-minute job inside twenty minutes. A budget a caller can wave away is
    # not a budget; the hour is mine to skip, the day is not.
    declared = r.get("cooldown_s")
    # A286 (2026-10-06): a remedy may declare a shorter NOISE window than the engine's hour ("noise_s"). The
    # watchdog's own restart was the case: every module a person changed left watchdog_stale PRESENT and the
    # road red for up to an hour after the remedy had measurably worked once, because a NEW instance of the
    # condition waited out the old row's hour.
    noise_decl = r.get("noise_s")
    if cooldown_s is None:
        eff = declared if declared is not None else (noise_decl if noise_decl is not None else ROW_COOLDOWN_S)
    elif declared is not None:
        eff = max(cooldown_s, declared)
    else:
        eff = cooldown_s
    # A261 (2026-10-05): A DECLARED BUDGET IS SPENT BY A RUN, NOT BY A REFUSAL. The build runner's day
    # exists to spend his Actions minutes at most once a day. A quarantine refusal at 2026-10-04 23:06:51
    # spent nothing, and it held the budget until the next night all the same, because every row counted.
    # So a declared budget is measured from the last row that RAN; the noise cooldown (the hour, or none for
    # a person) still counts any row, so the ledger stays quiet.
    if declared is not None and eff:
        noise_s = (noise_decl if noise_decl is not None else ROW_COOLDOWN_S) if cooldown_s is None else cooldown_s
        prev = ((_recent_identical(name, detector, ledger, noise_s, include_dry=bool(dry_run)) if noise_s else None)
                or _recent_spend(name, detector, ledger, declared, include_dry=bool(dry_run)))
    else:
        prev = None if eff == 0 else _recent_identical(name, detector, ledger, eff, include_dry=bool(dry_run))
    if prev is not None:
        out = dict(prev)
        out["repeat"] = True
        return out

    # INVARIANT 1 -- the class, refused by the ENGINE, and then REFERRED.
    #
    # "when 1 happens refer to the covenant or meta data in it and mutual
    # benefit" (2026-09-16). A bare "refused: PROPOSE_ONLY" tells the person
    # nothing they can act on, and a refusal that explains nothing is how a
    # safety rule turns into a wall. So the refusal is the START of a proposal:
    # what was actually measured, what the covenant's own seat says about doing
    # it, and who gains and who pays -- in the same row.
    if name == "prefer_live_road" or r["klass"] != AUTO_REVERSIBLE:
        row.update(propose(name, condition, detector, r))
        return write_ledger(row, ledger)

    # INVARIANT 1b -- THE LINE THAT DOES NOT MOVE (2026-09-16).
    #
    # The class is a label on a dict, and a label is one careless edit away from
    # being wrong. These subjects are refused on what a remedy TOUCHES, whatever
    # class it claims: money and the things that decide money, the rules and the
    # seats that judge by them, and any act whose entire point is that a person
    # consented to it. Flip install_on_phone to AUTO_REVERSIBLE and it still
    # refuses here -- H1i proves exactly that.
    #
    # This is not timidity. An engine that can quietly widen its own remit is
    # not repairing the system, it is replacing the person in it, and "leaves
    # free will intact" was the requirement, not the decoration.
    crossed = sorted({w for w in NEVER_AUTOMATIC
                      for t in r.get("touches", []) if w in t.lower()})
    if crossed:
        row.update(propose(name, condition, detector, r))
        row["why"] = ("touches %s -- refused whatever class it claims; a person decides"
                      % ", ".join(crossed))
        return write_ledger(row, ledger)

    # INVARIANT 2 -- an operator's explicit choice.
    try:
        choices = _operator_choices() if choices is None else choices
    except ValueError as e:
        row.update(outcome="refused", why="%s, so what the operator chose is not known" % e)
        return write_ledger(row, ledger)
    clash = sorted(set(r.get("touches", [])) & set(choices))
    if clash:
        row.update(outcome="refused",
                   why="the operator chose %s: %s" % (clash[0], choices[clash[0]]))
        return write_ledger(row, ledger)

    # INVARIANT 3 -- stateless, or an undo on record.
    if r.get("kind") != "stateless" and not r.get("undo"):
        row.update(outcome="refused", why="changes state with no undo on record")
        return write_ledger(row, ledger)

    qstate, qlast = quarantine_state(name, ledger)
    if qstate == "quarantined" and not stall_break:
        row.update(outcome="refused", why="quarantined: measured not fixing it %d times" % QUARANTINE_AFTER)
        return write_ledger(row, ledger)
    if stall_break:
        row["stall_break"] = ("the road was stalled on %s with this remedy %s; one retry (A377)"
                              % (detector, "quarantined" if qstate == "quarantined" else "held"))
    if qstate == "probation":
        row["probation"] = ("quarantined after %d failures, the last at %s; one attempt a day until it works (A293)"
                            % (QUARANTINE_AFTER, time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(qlast))))

    before = (condition or {}).get("state")
    ok, detail = r["fn"]((condition or {}).get("measured"), dry_run=dry_run)
    row.update(ran=bool(ok), detail=str(detail)[:400], before=before)
    # 2026-10-19 (attribution fix, external review): record the subset this remedy TARGETED -- the suites that were
    # unclean when it was called -- so a remedy graded on a subset of its condition (rerun_unclean) is graded on
    # what it actually owned, not on the whole sweep staying red for OTHER suites. See grade_started / GRADED_ON_SUBSET.
    _uc = ((condition or {}).get("measured") or {}).get("unclean")
    if _uc:
        row["before_unclean"] = list(_uc)
    if dry_run:
        row.update(outcome="dry run", after=before)
        return write_ledger(row, ledger)
    # A remedy can be synchronous for one condition and asynchronous for
    # another. fetch_build clears build_stale_on_pc the moment it runs, but it
    # clears phone_build_behind_core only once the runner has finished making
    # the build -- so the same function must be graded differently depending on
    # which condition it was called for. Without this, the hourly retry while
    # CI is still building would record two "did not fix" and quarantine it:
    # fault 1 of the first live hour, reproduced in a new costume.
    if r.get("async") or detector in (r.get("async_for") or ()):
        # A REMEDY THAT DECLINED DID NOT START ANYTHING (2026-09-27). The
        # synchronous path below has honoured ran=False since 2026-09-19 -- "a
        # remedy that declined is not a remedy that failed" -- and this branch
        # ignored it, so an async remedy that did nothing was filed as "started"
        # and then, once grade_started() existed, graded "did not fix". Measured:
        # 16 fetch_build rows saying "already have build 2ab1ba5" became 16
        # failures and quarantined it. There is nothing to wait for when nothing
        # began, so it is `held`, with the reason, exactly as below.
        if not ok:
            row.update(after=before, outcome="held")
            return write_ledger(row, ledger)
        # GRADED BY A LATER PASS, not by this one. A build takes ten minutes;
        # measuring a second after the dispatch would record "did not fix"
        # every time and quarantine a remedy that works -- which is precisely
        # what happened to fetch_build in this file's first live hour. An
        # outcome of "started" is not counted as a failure by quarantined().
        # grade_started() is what keeps the second half of this promise; until
        # 2026-09-27 nothing did, and 252 starts carried this note with no pass
        # ever coming back for them.
        row.update(after=before, outcome="started",
                   note="asynchronous -- re-measured by grade_started() once the "
                        "remedy's own window (grade_after_s) has passed")
        return write_ledger(row, ledger)
    after = DETECTORS[detector]()["state"] if detector in DETECTORS else UNKNOWN
    # A REMEDY THAT DECLINED IS NOT A REMEDY THAT FAILED (2026-09-19). Every
    # quarantine in the ledger on this date was earned by a correct refusal:
    # rehash_bundle twice said "the tree has uncommitted tracked changes" and
    # did nothing; restart_nodes said "already on the disk source; leaving it
    # alone" and did nothing. Each was graded "did not fix" because the
    # condition was still PRESENT afterwards -- which is true, and beside the
    # point: nothing ran. Two such rows and the remedy was refused for good,
    # so the self-heal sat inert on exactly the update-time conditions it
    # exists for. A remedy that returned ran=False is graded "held" -- the
    # condition and the reason both on the record -- and quarantined() does
    # not count it. "did not fix" is reserved for a remedy that RAN and left
    # the condition standing.
    if not ok:
        row.update(after=after, outcome="held")
        return write_ledger(row, ledger)
    row.update(after=after,
               outcome="fixed" if (before == PRESENT and after == ABSENT) else "did not fix")
    return write_ledger(row, ledger)


# ----------------------------------------------------------------- the ledger

def _ledger_lines(path=None):
    """Every line of the ledger at its own place: a record, {} for a blank line, None for one that cannot be read.

    Row N of the answer is line N + 1 of the file, damaged or not, so a record's number never moves (A595)."""
    try:
        with open(path or LEDGER, "rb") as fh:
            lines = fh.read().split(b"\n")
    except OSError:
        return []
    if not lines[-1]:
        lines.pop()
    out = []
    for line in lines:
        try:
            row = json.loads(line.decode("utf-8")) if line.strip() else {}
        except ValueError:                                       # bad JSON, or bytes that are not UTF-8
            row = None
        out.append(row if isinstance(row, dict) else None)
    return out


def read_ledger(path=None):
    """The records that can be read, oldest first."""
    return [row for row in _ledger_lines(path) if row]


def ledger_damage(path=None, now=None):
    """What to say about lines that cannot be read: (text, is it a day old or less), or None when there are none."""
    rows = _ledger_lines(path)
    if rows and rows[-1] is None:                                # half a line may be another process still writing it
        from covenant_oslock import ledger_writer
        with ledger_writer(path or LEDGER):
            rows = _ledger_lines(path)
    bad = [n for n, row in enumerate(rows, 1) if row is None]
    if not bad:
        return None
    held = len(_open_starts([row or {} for row in rows])) - len(_open_starts(rows))
    near = [row["at"] for row in list(reversed(rows[:bad[-1]])) + rows[bad[-1]:]
            if row and isinstance(row.get("at"), (int, float))]
    text = ("highway: %d line(s) of the ledger cannot be read (line %s) and are skipped. %d repair(s) started before "
            "that are not graded, because such a line may hold their answer. Later ones are graded and repairs go on."
            % (len(bad), ", ".join(map(str, bad[-5:])), held))
    return text, not near or (time.time() if now is None else now) - near[0] <= 86400


def _append_locked(row, path):
    """One durable record. The caller holds the ledger's writer lock."""
    from covenant_oslock import end_open_line
    end_open_line(path)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    return row


def write_ledger(row, path=None):
    from covenant_oslock import ledger_writer
    path = path or LEDGER
    with ledger_writer(path):
        return _append_locked(row, path)


# ----------------------------------------------------------------- sharing

# WHAT THE LAST PASS SAW (2026-09-25, his words: "the pc app needs optimization"). The
# PC's 3D page re-ran sense() on every uncached read -- profiled: 1.74 of a 1.83 s cold
# read, 7.3 s on the live node under load, 1.10 s of it one process listing -- while the
# watchdog runs the same sense() every pass and kept nothing. Each pass now leaves its
# states here, and a reader that finds them fresh uses them instead of sensing again.
# A write that fails is skipped: seeing is never blocked by a file.
LAST_SENSE = os.path.join(HERE, "ops", "highway_last_sense.json")


def save_last_sense(conditions, path=None):
    try:
        import durable
        durable.write_json(path or os.environ.get("COVENANT_HIGHWAY_LAST_SENSE") or LAST_SENSE,
                           {"at": round(time.time(), 1), "conditions": {k: (v or {}).get("state") for k, v in conditions.items()}})
    except Exception:                                             # noqa: BLE001
        pass


def last_sense(max_age_s=300.0, path=None, now=None):
    """{detector: state} from the last pass if it is under max_age_s old, else None."""
    try:
        with open(path or os.environ.get("COVENANT_HIGHWAY_LAST_SENSE") or LAST_SENSE, encoding="utf-8") as fh:
            d = json.load(fh)
        age = (now if now is not None else time.time()) - float(d.get("at", 0))
        # -5 s, not 0 (2026-09-26): the stamp is round(time.time(), 1), which can land up to 0.05 s
        # in the FUTURE; read back at once, the age was negative and a fresh pass was thrown away
        # (PC1z4 flaked on exactly that, 1 run in 3).
        return d.get("conditions") if -5 <= age <= max_age_s and isinstance(d.get("conditions"), dict) else None
    except (OSError, ValueError, TypeError):
        return None


# ------------------------------------------------- grading what was started

# THE PROMISE THIS KEEPS (2026-09-27, his instruction: "get ... self healing right").
#
# apply_remedy's asynchronous branch writes outcome="started" with the note "the
# condition is re-measured next pass". Nothing implemented the next pass. Measured
# from ops/highway.jsonl on 2026-09-27, unit LEDGER ROWS:
#
#     dispatch_phone_build        11 started      0 graded
#     fetch_build                177 started      8 graded
#     schedule_watchdog_restart   64 started      0 graded
#
# 252 times this system did something and never looked to see whether it worked,
# while --standing printed UNPROVEN beside each one and explained that "nothing
# checks what they started". The cost was not hypothetical: detect_phone_build_failed
# records dispatch_phone_build being told "accepted (HTTP 204)" on 09-25 and 09-26,
# every one of those builds failing on a full artifact store, and the highway
# dispatching into it for five days with a remedy that "looked busy".
#
# WHY IT WAS LEFT UNDONE, and why that reasoning was right as far as it went: a
# build takes ten minutes, so grading a second after the dispatch records "did not
# fix" every time and quarantines a remedy that works -- fault 1 of the first live
# hour. The answer is not to grade sooner or never, but to grade LATE: wait past
# the time the remedy needs, then measure. A start younger than that is left alone,
# which is the original caution preserved rather than discarded.
GRADE_AFTER_S = 1800.0        # default wait before an async start may be judged
MAX_GRADED_PER_PASS = 20      # a backlog is worked off over passes, never in one burst


def _watchdog_restarted_since(measured, started_at):
    """watchdog_stale: the remedy worked when the OLDEST running watchdog started after it did.

    detect_watchdog_stale reports the oldest creation time among the watchdog's processes,
    so this is true only when every process that was running is gone and a new one started
    -- a restart that left an old process alive does not count."""
    ps = (measured or {}).get("process_started")
    return isinstance(ps, (int, float)) and float(ps) >= float(started_at)


# A259-GRADE: per detector, "PRESENT now, but the remedy measurably worked and this is a new
# instance". Only detectors whose measurement can show that are listed; the rest keep the old rule.
def _nodes_restarted_since(measured, started_at):
    """source_drift (A295): the remedy worked when the OLDEST running node started after it did -- every node was
    restarted -- even though the disk has moved on since and they drift again (a commit landed mid-restart)."""
    ns = (measured or {}).get("nodes_started")
    return isinstance(ns, (int, float)) and float(ns) >= float(started_at)


RECURRED = {"watchdog_stale": _watchdog_restarted_since, "source_drift": _nodes_restarted_since}


def _targeted_suites_cleared(started_row, after_measured):
    """2026-10-19, the attribution fix (external review, DeepSeek + Gemini). A remedy that re-ran ONLY a named
    subset of the unclean suites (rerun_unclean) did its job if THOSE suites are no longer unclean -- even when the
    sweep stays red on OTHER suites. A290 deferred rerun_unclean's grade to 1.5h but still read sweep_red (the whole
    sweep), so it was graded 'did not fix' for reds it never owned and quarantined although its targeted re-runs
    came back clean. True only when the targeted set was recorded AND every suite in it has cleared; otherwise the
    old whole-condition rule stands."""
    targeted = started_row.get("before_unclean") or []
    if not targeted:
        return False
    still = set((after_measured or {}).get("unclean") or [])
    return all(s not in still for s in targeted)


# Remedies graded on a SUBSET of their condition: a still-PRESENT condition is 'fixed' when the subset they owned
# has cleared. Keyed by REMEDY (RECURRED is keyed by detector); both answer "PRESENT-again is not always failure".
GRADED_ON_SUBSET = {"rerun_unclean": _targeted_suites_cleared}


def _open_starts(rows):
    """Map one-based ledger positions to starts still awaiting a verdict.

    A legacy verdict closed all earlier starts for its pair. A linked verdict
    closes only its own start, including when two starts have the same clock.
    A line that cannot be read (None) may be the verdict of any start before it,
    so those starts are held: grading one again could credit it twice (A595).
    """
    barriers, closed_pairs, answered = set(), set(), set()
    pending = {}
    for number in range(len(rows), 0, -1):
        row = rows[number - 1]
        if row is None:
            break
        if row.get("dry_run"):
            continue
        name = row.get("remedy")
        pair = (name, row.get("detector"))
        outcome = row.get("outcome")
        if outcome == "recalibrated":
            barriers.add(name)
        elif outcome in ("fixed", "did not fix"):
            link = row.get("started_row")
            if row.get("graded_late") and type(link) is int and 0 < link < number:
                start = rows[link - 1]
                if (isinstance(start, dict) and start.get("outcome") == "started"
                        and not start.get("dry_run") and start.get("t") == row.get("started_t")
                        and pair == (start.get("remedy"), start.get("detector"))):
                    answered.add((pair, link))
                    continue
            # Legacy or damaged link. Preserve the original pair barrier.
            closed_pairs.add(pair)
        elif (outcome == "started" and row.get("graded_at") is None and name not in barriers
              and pair not in closed_pairs and (pair, number) not in answered):
            pending[number] = row
    return pending


def _commit_grades(path, snapshot, candidates):
    """Revalidate under the same lock as starts and recalibrations.

    A competing verdict wins even if it disagrees. Never claim success before
    the append is durable. A damaged line keeps its place in the numbering and
    is never rewritten; _open_starts holds the starts before it.
    """
    from covenant_oslock import ledger_writer
    committed = []
    with ledger_writer(path):
        current = _ledger_lines(path)
        if current[:len(snapshot)] != snapshot:
            raise ValueError("highway ledger prefix changed during grading")
        pending = _open_starts(current)
        for grade in candidates:
            if grade["started_row"] in pending:
                committed.append(_append_locked(grade, path))
    return committed


def grade_started(conditions=None, ledger=None, now=None, dry_run=False):
    """Grade asynchronous `started` rows whose remedy has had time to finish.

    Returns the list of rows written (or that WOULD be written when dry_run).
    HG2: a real grade references its start by one-based record number and
    competes at commit time. Only the writer that appends reports the verdict.

    An async row is graded against the detector it was started for: PRESENT then
    and ABSENT now is `fixed`; still PRESENT is `did not fix`. UNKNOWN now is left
    ungraded -- a read that failed is not a verdict, and calling it one would
    quarantine a remedy for the reader's blindness.

    A259-GRADE (2026-10-05): "still PRESENT" was read as "did not fix", and it is
    not the same thing. schedule_watchdog_restart restarted the watchdog at
    23:06:59 and 00:34:34; each time a watched file was written a few minutes
    later, inside the grading window, and the condition was PRESENT again as a NEW
    instance. Both were graded "did not fix", two of those quarantine a remedy,
    and a remedy that worked twice was retired. Where a detector can tell a new
    instance from the old one (RECURRED below), PRESENT-again after the remedy
    measurably worked is graded `fixed`, marked `recurred`; the next pass meets
    the new instance as a new condition. Detectors without such a test keep the
    old rule, and that is a limit, not a verdict.

    Rows before the last `recalibrated` row for a remedy are never graded. A
    recalibration says the count no longer applies; re-grading history across it
    would put back the failures it was written to set aside, invisibly.
    """
    t_now = time.time() if now is None else now
    rows = _ledger_lines(ledger)

    # Measuring can be slow. Never hold the writer lock while calling detectors.
    candidates, going = [], {}
    pending = _open_starts(rows)
    for number in sorted(pending):
        row = pending[number]
        name, detector = row.get("remedy"), row.get("detector")
        r = REMEDIES.get(name) or {}
        wait = float(r.get("grade_after_s") or GRADE_AFTER_S)
        started_at = float(row.get("at") or 0)
        waited = t_now - started_at
        if waited < wait:
            continue
        seen = conditions
        ask, at_first = r.get("still_going"), ((conditions or {}).get(detector) or {}).get("state")
        if ask and at_first != ABSENT and waited < float(r.get("grade_by_s") or 0):      # A667: not "did not fix" before its work has ended
            if ask not in going:
                try:
                    going[ask] = globals()[ask]()
                except Exception:                                 # noqa: BLE001 -- not known: judged later, at the latest time
                    going[ask] = None
            if going[ask] is not False:
                continue
        if ask and detector in DETECTORS and at_first == PRESENT:
            seen = None        # this pass read the alarm before the work was seen to have ended: read it anew
        after_m = None
        if seen is not None and detector in seen:
            after = (seen[detector] or {}).get("state", UNKNOWN)
            after_m = (seen[detector] or {}).get("measured")
        elif detector in DETECTORS:
            try:
                res = DETECTORS[detector]()
                after, after_m = res["state"], res.get("measured")
            except Exception:                                     # noqa: BLE001
                after = UNKNOWN
        else:
            after = UNKNOWN
        if after == UNKNOWN:
            continue
        before = row.get("before")
        recurred = False
        if before == PRESENT and after == PRESENT and detector in RECURRED:
            try:
                recurred = bool(RECURRED[detector](after_m, started_at))
            except Exception:                                     # noqa: BLE001
                recurred = False
        subset_cleared = False
        if before == PRESENT and after == PRESENT and name in GRADED_ON_SUBSET:
            try:
                subset_cleared = bool(GRADED_ON_SUBSET[name](row, after_m))
            except Exception:                                     # noqa: BLE001
                subset_cleared = False
        out = {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "at": round(t_now, 1),
               "remedy": name, "detector": detector, "dry_run": bool(dry_run),
               "before": before, "after": after,
               "outcome": "fixed" if (before == PRESENT and (after == ABSENT or recurred or subset_cleared)) else "did not fix",
               "graded_late": True, "started_t": row.get("t"), "started_row": number,
               "waited_s": round(waited, 1),
               "why": "graded %.1f h after the start it answers; the remedy's own "
                      "window is %.1f h" % (waited / 3600.0, wait / 3600.0)}
        if subset_cleared:
            out["targeted_cleared"] = True
            out["why"] += ("; the suites it re-ran (%s) are no longer unclean -- graded on what it owned, not on "
                           "the sweep staying red for others (2026-10-19 attribution fix)"
                           % ", ".join(row.get("before_unclean") or []))
        if recurred:
            out["recurred"] = True
            out["why"] += ("; PRESENT again as a NEW instance -- the remedy measurably worked "
                           "(A259-GRADE): %s" % json.dumps(after_m)[:160])
        candidates.append(out)
        if len(candidates) >= MAX_GRADED_PER_PASS:
            break
    if dry_run or not candidates:
        return candidates
    return _commit_grades(ledger or LEDGER, rows, candidates)


def run_once(dry_run=False, exclude=("restart_watchdog",), ledger=None, health=None,
             cooldown_s=None, machine=None):
    """One sense-and-repair pass. (alerts, infos) in the watchdog's shape.

    `exclude` defaults to the watchdog's own restart because the intended caller
    IS the watchdog: a remedy that kills its caller mid-round is not a repair.
    Run from a shell, pass exclude=() and it will restart the watchdog too.
    """
    alerts, infos = [], []
    conditions = sense(health=health, machine=machine)
    # A471 (2026-11-22): credit each detector from what happened to the condition it raised since the last pass,
    # read BEFORE save_last_sense overwrites that pass. Sight only; the one act it can cause is a one-pass hold below.
    prev, prev_at, elig_state = None, None, None
    try:
        import covenant_eligibility as _elig
        with open(os.environ.get("COVENANT_HIGHWAY_LAST_SENSE") or LAST_SENSE, encoding="utf-8") as _fh:
            _ls = json.load(_fh)
        _age = time.time() - float(_ls.get("at", 0))
        if -5 <= _age <= 1800 and isinstance(_ls.get("conditions"), dict):      # A472: no future-dated previous pass
            prev, prev_at = _ls["conditions"], float(_ls["at"])
        # A pass given its own ledger (every test) keeps its credit BESIDE that ledger, never in the live file:
        # found 2026-11-22 when two H1 runs left the fixture detector "fixture_elsewhere" in logs/eligibility_state.json.
        # (A second route found the same night: H1 swaps the module's LEDGER instead of passing one. So the test is
        # the ledger actually in use against the real one, not whether an argument was given.)
        _eff = os.path.abspath(ledger or LEDGER)
        _elig_path = None if _eff == os.path.abspath(os.path.join(HERE, "ops", "highway.jsonl")) else _eff + ".eligibility.json"
        _rows = _elig.recent_rows(ledger or LEDGER) if prev is not None else []
        with _elig.writing(_elig_path):                          # A665: read, credit and save as one step
            _st = _elig.load(_elig_path)
            if prev is not None:
                _elig.observe(prev, conditions, _rows, _st, prev_at=prev_at,
                              windows={k: v.get("grade_by_s") or v.get("grade_after_s") or GRADE_AFTER_S
                                       for k, v in REMEDIES.items()},
                              looks={(k, d) for k, v in REMEDIES.items() for d in v.get("looking_clears", ())})
                _elig.save(_st, _elig_path)
        elig_state = _st
    except Exception:                                            # noqa: BLE001 -- credit never blocks a pass
        pass
    save_last_sense(conditions)
    # A profile in force is SAID on every pass, so a detector switched off by a file is never switched off quietly;
    # and one that tried to switch off a takeover guard is an alert, pause or no pause.
    if machine is not None and machine.get("refused"):
        alerts.append("highway: ops/machine.json names %s as not applying on this machine. A takeover guard applies "
                      "on every machine: it was measured anyway. Find out who wrote that line."
                      % ", ".join(machine["refused"]))
    if machine is not None and machine.get("not_applicable"):
        infos.append("highway: this machine's profile (%s) marks %d detector(s) as not applying here: %s"
                     % (machine.get("sha") or "no hash", len(machine["not_applicable"]),
                        ", ".join(sorted(machine["not_applicable"]))))
    # GRADE WHAT A PREVIOUS PASS STARTED, before deciding what to start now, and
    # BEFORE the pause check below: grading is sight, not action. A paused highway
    # still reports what it sees, and an async start left unjudged is the one thing
    # a pass can settle without touching anything.
    # A595: grading may fail (a busy ledger, a full disk). It is said, and the repairs below still run.
    try:
        damage = ledger_damage(ledger)
        if damage:                                               # an old scar is a note, not an alarm on every pass
            (alerts if damage[1] else infos).append(damage[0])
        graded = grade_started(conditions, ledger=ledger, dry_run=dry_run)
    except Exception as e:                                       # noqa: BLE001 -- sight must not stop a repair
        alerts.append("highway: started repairs were not graded this pass -- %s: %s. Repairs go on."
                      % (type(e).__name__, str(e)[:160]))
        graded = []
    for g in graded:
        line = ("highway: %s -> %s, %s (started %s, %s)"
                % (g["detector"], g["remedy"], g["outcome"], g["started_t"], g["why"]))
        (infos if g["outcome"] == "fixed" else alerts).append(line)
    # PAUSED MEANS NO ACTION, NOT NO SIGHT (2026-09-16, the operator's
    # instruction: "ensure they all running independent so you can pause tasks
    # for restart and update"). The sensing above has already happened and is
    # still reported; what stops here is every repair. A pause that also
    # blinded the pass would make updating the highway cost the operator his
    # visibility, which is the opposite of the point.
    try:
        import covenant_pause as _p
        is_paused, why = _p.paused("highway")
    except Exception:                                            # noqa: BLE001
        is_paused, why = False, ""
    if is_paused:
        present = sorted(k for k, v in conditions.items() if v["state"] == PRESENT)
        infos.append("highway: PAUSED (%s) -- sensing only. Present now: %s"
                     % (why, ", ".join(present) or "nothing"))
        return alerts, infos
    # NOT THIS MACHINE'S TO REPAIR (machine_profile). Sight stays, as it does under a pause; what stops is every
    # remedy, because each one was written for another machine and would be run on this one.
    if machine is not None and not machine.get("acts_here"):
        present = sorted(k for k, v in conditions.items() if v["state"] == PRESENT)
        infos.append("highway: NOT REPAIRING ON THIS MACHINE (%s) -- sensing only. Present now: %s"
                     % (machine.get("why") or "its profile says so", ", ".join(present) or "nothing"))
        return alerts, infos
    for name, c in sorted(conditions.items()):
        if c["state"] == UNKNOWN:
            infos.append("highway: %s could not be measured -- %s"
                         % (name, json.dumps(c["measured"])[:120]))
            continue
        if c["state"] != PRESENT:
            continue
        # A471: a detector whose alarms keep clearing by themselves waits ONE pass before its remedies run. The reading
        # is already reported above; only automatic action waits. Never a takeover guard; off with
        # COVENANT_ELIGIBILITY_OFF=1.
        # A472 (Codex's audit, verified): only a detector that HAS automatic remedies can be held. An alarm-only
        # detector was held too in A471's first form, and the hold's `continue` skipped its ALERT -- a real reading
        # demoted to an info line. Now its alert path is never reached by a hold.
        _has_remedy = any(name in rr["for"] and rn not in (exclude or ()) for rn, rr in REMEDIES.items())
        try:
            _why = (_elig.hold(name, prev, elig_state, exempt=ALWAYS_APPLIES)
                    if (elig_state is not None and _has_remedy) else None)
            if _why and not dry_run and not _elig.mark_held(name, _elig_path):
                _why = None                                      # A665: it had its one pass, or the wait was not saved
        except Exception:                                        # noqa: BLE001
            _why = None
        if _why:
            infos.append("highway: %s is present; %s -- %s" % (name, _why, json.dumps(c.get("measured"))[:200]))
            continue
        acted = False
        for rname, r in REMEDIES.items():
            if name not in r["for"] or rname in (exclude or ()):
                continue
            row = apply_remedy(rname, c, name, dry_run=dry_run, ledger=ledger,
                               cooldown_s=cooldown_s)
            acted = True
            if row.get("repeat"):
                # SAY THAT NOTHING HAPPENED. The cooldown returns the previous
                # row, and this used to print ITS detail as though it had just
                # happened -- "dispatch accepted (HTTP 204)" for a dispatch
                # made four hours earlier, with no new build and no new cost.
                # An accurate ledger under a report that misreads it is still a
                # system that lies to its operator.
                infos.append("highway: %s still present; %s last %s at %s -- nothing done this pass"
                             % (name, rname, row.get("outcome", "?"), row.get("t", "?")))
                continue
            if row["outcome"] == "fixed":
                infos.append("highway: %s was present; %s fixed it" % (name, rname))
            elif row["outcome"] == "proposed":
                alerts.append("highway: %s is present and %s is not mine to run -- %s"
                              % (name, rname, row.get("why", "")))
            elif row["outcome"] == "dry run":
                infos.append("highway: %s present; %s would run (dry)" % (name, rname))
            else:
                named = str(c["measured"].get("why") or "")[:200] if name == "sweep_red" else ""      # A629
                alerts.append("highway: %s is present and %s %s -- %s%s"
                              % (name, rname, row["outcome"], row.get("why", row.get("detail", ""))[:120], "; " + named if named else ""))
        if not acted:
            held_back = [n for n, rr in REMEDIES.items()
                         if name in rr["for"] and n in (exclude or ())]
            if held_back:
                alerts.append("highway: %s is present; %s could fix it but this caller "
                              "excluded it" % (name, ", ".join(held_back)))
            else:
                # CARRY THE MEASUREMENT (2026-09-18). A detector with no remedy
                # is the honest shape for a condition somebody else has to fix
                # -- and this line used to name only the condition, so the one
                # alert a person can actually act on arrived with none of the
                # numbers needed to act. mesh_source_split says which peer is
                # on which source and when it was last heard; "nothing here
                # repairs it" without that is a nudge, not a finding.
                alerts.append("highway: %s is present and nothing here repairs it -- %s"
                              % (name, json.dumps(c["measured"])[:400]))
    # A405 (2026-11-02, "loosen autonomy ... create its own lane"): the AUTO_GATED
    # auto-onboard lane runs as its OWN pass in covenant_onboard.py -- a third class
    # between AUTO_REVERSIBLE and PROPOSE_ONLY, gated on an operator-rooted roster and
    # a verified node identity. This hook is the whole of its footprint here: it does
    # not touch apply_remedy or the existing remedies. dry_run carries A244 (the
    # watchdog passes dry_run=not highway_may_act(), so a staged copy runs it DRY), and
    # a paused highway has already returned above, so the lane never acts when paused.
    # It SHIPS DARK: no roster and not armed, so this adds one "DARK" info line and
    # repairs nothing. Guarded -- a notice from a new lane must never fell the road.
    try:
        import covenant_onboard as _ob
        ob_alerts, ob_infos = _ob.run_once(dry_run=dry_run, ledger=ledger)
        alerts.extend(ob_alerts)
        infos.extend(ob_infos)
    except Exception as _e:                                      # noqa: BLE001
        infos.append("highway: auto-onboard lane unavailable -- %s: %s" % (type(_e).__name__, _e))
    return alerts, infos


def _duplicate_legacy_grades(rows):
    """For aggregate displays only. Preserve every ledger row for policy and audit.

    A legacy start has no ordinal link. Require a unique earlier start using
    both clocks, and identical verdicts except the formatted display time.
    Unmatched, ambiguous and conflicting evidence stays in the counts.
    """
    from decimal import Decimal
    starts, groups = {}, {}
    for i, row in enumerate(rows):
        if row.get("dry_run"):
            continue
        pair = (row.get("remedy"), row.get("detector"))
        at = row.get("at")
        if not all(pair) or not isinstance(at, (float, int)):
            continue
        if row.get("outcome") == "started" and row.get("t"):
            key = (pair, row["t"], Decimal(str(at)))
            starts.setdefault(key, []).append(i)
        elif (row.get("graded_late") and "started_row" not in row
              and row.get("outcome") in ("fixed", "did not fix") and row.get("started_t")
              and isinstance(row.get("waited_s"), (int, float))):
            started = Decimal(str(at)) - Decimal(str(row["waited_s"]))
            matches = starts.get((pair, row["started_t"], started), ())
            if len(matches) == 1:
                groups.setdefault(matches[0], []).append(i)
    duplicates = set()
    for indices in groups.values():
        if len(indices) > 1:
            bodies = [{k: v for k, v in rows[i].items() if k != "t"} for i in indices]
            if all(body == bodies[0] for body in bodies[1:]):
                duplicates.update(indices[1:])
    return duplicates


def standing(ledger=None):
    """What each remedy CLAIMED, set against what actually happened when it ran.

    THE OPERATOR, 2026-09-17: "Students surpass teachers children parents is
    ideal. But respect remains."

    HG2: this summary counts unambiguous duplicate legacy grades once. The
    policy checks and raw event history continue to see the original records.

    The commit before this one marked every benefit claim `claimed_by "claude,
    not ratified"`, which was honest and stopped one step short. A claim handed
    over with no way to check it is not deference; it asks the operator to take
    my word, which is the same asymmetry in a humbler voice. So the claims are
    made AUDITABLE against the ledger's own record of outcomes.

    THE SHAPE THIS GROWS ON is already in A126: a seat may hold, may differ by
    temperament, may be right where the trunk is wrong -- and false clears stay
    at zero. It may surpass. It may never clear itself. Standing here works the
    same way: a remedy earns it by being MEASURABLY RIGHT, never by being
    trusted more as time passes.

    WHAT THIS DELIBERATELY IS NOT. Nothing in this file reads standing() to
    decide anything, and test_p25 pins that a perfect record cannot change one
    decision apply_remedy makes. A record that bought its own authority would
    be a student grading its own theft. This is evidence FOR the operator's
    ratification, and the ratification stays his.

      EARNED    it ran, and every graded run fixed the condition
      MIXED     it ran, and sometimes it did not fix it
      FAILING   it ran, and never fixed it
      UNPROVEN  never graded -- the honest answer, not a bad one (rule 9)
    """
    rows = read_ledger(ledger)
    duplicate = _duplicate_legacy_grades(rows)
    pending = list(_open_starts(_ledger_lines(ledger)).values())
    out = {}
    for name, r in sorted(REMEDIES.items()):
        mine = [x for i, x in enumerate(rows) if x.get("remedy") == name and i not in duplicate]
        # HONOUR THE RECALIBRATION, which quarantined() already does and this did
        # not (2026-09-27). The two disagreed: rehash_bundle and rerun_unclean each
        # carry a `recalibrated` row saying WHY their earlier count no longer
        # applies, so quarantined() offers them -- while this table read FAILING
        # off the very rows the recalibration set aside, and FAILING is the loudest
        # thing it can say about a remedy. One record, two verdicts, and the harsher
        # one printed. Rows at or before the last recalibration stay in the file
        # and stop deciding the verdict; `graded` names how many rows the verdict
        # actually rests on, so "EARNED on 1" cannot read like "EARNED on 40".
        cut = -1
        for i, x in enumerate(mine):
            if x.get("outcome") == "recalibrated":
                cut = i
        graded = [x for x in mine[cut + 1:] if not x.get("dry_run")
                  and x.get("outcome") in ("fixed", "did not fix")]
        fixed = sum(1 for x in graded if x.get("outcome") == "fixed")
        missed = len(graded) - fixed
        if not graded:
            verdict = "UNPROVEN"
        elif missed == 0:
            verdict = "EARNED"
        elif fixed == 0:
            verdict = "FAILING"
        else:
            verdict = "MIXED"
        b = r.get("benefit") or {}
        out[name] = {"verdict": verdict, "graded": len(graded), "fixed": fixed,
                     "did_not_fix": missed,
                     # STARTS THAT ARE STILL OPEN, not every start ever written
                     # (2026-09-27). This counted the lot, and the moment
                     # grade_started() existed that became a lie in the loudest
                     # column: fetch_build read "177 started" when all 177 sit
                     # BEFORE its recalibration barrier and will never be graded by
                     # design, while the footer said "nothing checks what they
                     # started". Use the same open starts as the grader.
                     "started_ungraded": sum(x.get("remedy") == name for x in pending),
                     "started_all": sum(1 for x in mine
                                        if x.get("outcome") == "started"),
                     "refused": sum(1 for x in mine
                                    if x.get("outcome") == "refused"),
                     "claimed": list(b.get("gains") or []),
                     "claimed_cost": list(b.get("cost") or []),
                     "ratified": False}
    return out


def report(node_id=None, health=None, ledger=None, machine=None):
    """What this node offers the mesh: what it senses, and what has worked here.

    Deliberately narrow. Detector names and states, remedy outcomes, nothing
    read out of a file and nothing about money, holdings, keys or people. A
    report is an OFFER; the receiving node re-measures before it believes a word
    of it.

    Counts span all history, applying the same HG2 duplicate filter as standing().

    READ WITH THIS MACHINE'S PROFILE (A464, 2026-11-21). A report is this machine's statement about itself, so
    with no `machine` argument it reads machine_profile(), which is how GET /hwy/state calls it. Measured that day
    on the second PC: this function reported 9 conditions PRESENT and 17 UNKNOWN in 17.0 s, where the watchdog's
    pass, which hands its profile to run_once(), read 2 and 1 in 3.7 s. node_down, sweep_red and
    sync_task_missing were offered to the tailnet as that machine's own, and none of them describes it. A detector
    the profile marks as not applying is not entered and reads ABSENT, as in sense(); because a peer cannot tell
    that ABSENT from "measured and clear", the names are listed under "not_applicable_here" (names only: the
    profile's reasons are prose about a machine and stay on it). No profile file, or the home profile handed in,
    changes nothing. WHAT THIS DOES NOT DO: it does not hand the node's own health to the mesh checks, so on a
    machine whose profile marks node_down as not applying, mesh_source_split reads UNKNOWN here though the
    watchdog's pass, which is given that health, can read it.
    """
    import covenant_unified_v8 as cov
    profile = machine_profile() if machine is None else machine
    conditions = sense(health=health, machine=profile)
    worked = {}
    rows = read_ledger(ledger)
    duplicate = _duplicate_legacy_grades(rows)
    for i, row in enumerate(rows):
        if i in duplicate or row.get("dry_run") or row.get("outcome") not in ("fixed", "did not fix"):
            continue
        w = worked.setdefault(row["remedy"], {"fixed": 0, "did not fix": 0, "for": row.get("detector")})
        w[row["outcome"]] += 1
    return {
        "node": node_id or os.environ.get("COVENANT_NODE_ID") or "pc",
        "at": round(time.time(), 1),
        "source": cov.CORE_SOURCE_SHA12,
        "conditions": {k: v["state"] for k, v in conditions.items()},
        "not_applicable_here": sorted(n for n in (profile.get("not_applicable") or {}) if n in conditions),
        "remedies_that_worked_here": worked,
        "offer": "data, not an instruction -- measure it yourself before acting",
    }


def ingest(peer_report, dry_run=True, ledger=None, cooldown_s=None, machine=None):
    """Take a peer's offer and decide LOCALLY. Returns what this node did.

    INVARIANT 4: nothing here runs because a peer said so. For every condition
    the peer reports, this node runs its OWN detector; only a condition present
    HERE is even a candidate, and then only an AUTO_REVERSIBLE remedy runs.

    WITH THIS MACHINE'S PROFILE (A464, 2026-11-21), read when no `machine` is handed in, which is how
    POST /hwy/report calls it. A condition the profile marks as not applying here is declined and its detector is
    not entered: a peer naming it cannot make this machine run a check written for another. And where the profile
    says the highway does not repair on this machine, a condition present here too is raised and NO remedy is
    entered, dry or not -- the same rule run_once() keeps ("NOT THIS MACHINE'S TO REPAIR").
    """
    acted = []
    out = {"from": (peer_report or {}).get("node", "?"), "did": acted}
    profile = machine_profile() if machine is None else machine
    skip = profile.get("not_applicable") or {}
    for name, state in ((peer_report or {}).get("conditions") or {}).items():
        if name not in DETECTORS:
            acted.append({"condition": name, "action": "ignored", "why": "no such detector here"})
            continue
        if state != PRESENT:
            continue
        if name in skip:
            acted.append({"condition": name, "action": "declined",
                          "why": "does not apply on this machine (its profile says so); not measured"})
            continue
        local = DETECTORS[name]()
        if local["state"] != PRESENT:
            acted.append({"condition": name, "action": "declined",
                          "why": "the peer has it; this node measured %s" % local["state"]})
            continue
        if profile.get("acts_here") is not True:    # exactly True: "no", 1 or "True" from a caller's dict is not a yes
            acted.append({"condition": name, "action": "raised",
                          "why": "present here too; this machine's profile says the highway does not repair here"})
            continue
        for rname, r in REMEDIES.items():
            if name in r["for"] and r["klass"] == AUTO_REVERSIBLE:
                row = apply_remedy(rname, local, name, dry_run=dry_run, ledger=ledger,
                                   cooldown_s=cooldown_s)
                acted.append({"condition": name, "action": row["outcome"], "remedy": rname})
                break
        else:
            acted.append({"condition": name, "action": "raised", "why": "no AUTO_REVERSIBLE remedy"})
    return out


# ----------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description="the mycelial highway: sense, repair, share")
    ap.add_argument("--repair", action="store_true", help="apply AUTO_REVERSIBLE remedies (default is dry run)")
    ap.add_argument("--report", action="store_true", help="print the signed-shape offer this node would share")
    ap.add_argument("--ledger", action="store_true", help="print what has been tried here")
    ap.add_argument("--standing", action="store_true",
                    help="what each remedy CLAIMED, against what happened when it ran")
    a = ap.parse_args(argv)

    if a.standing:
        st = standing()
        print("What this system claimed for itself, and what the record says.")
        print("Evidence for the operator's ratification. It is not authority,")
        print("and nothing here changes a single decision the loop makes.\n")
        # "started" is printed (2026-09-27): three asynchronous remedies had 11, 62 and 167 started rows and 0
        # graded, and this table showed only fixed and missed -- so fetch_build read "MIXED 3/5" and the 167
        # never-graded starts, and dispatch_phone_build's builds that all failed, did not appear at all.
        print("%-26s %-9s %6s %7s %8s  %s"
              % ("remedy", "verdict", "fixed", "missed", "started", "claimed gain"))
        for k, v in st.items():
            print("%-26s %-9s %6d %7d %8d  %s"
                  % (k, v["verdict"], v["fixed"], v["did_not_fix"], v["started_ungraded"],
                     (v["claimed"][0][:44] if v["claimed"] else "-")))
        print("\nUNPROVEN is not a failing grade. It means never graded, which")
        print("is the honest answer and the one a tool that resolves everything")
        print("would hide. \"started\" counts asynchronous runs that are still OPEN --")
        print("waiting out the remedy's own window before grade_started() judges them.")
        print("Until 2026-09-27 this column counted every start ever written and said")
        print("\"nothing checks what they started\", which was true of the machine then")
        print("and is not now: 252 such rows were graded in the first passes, and")
        print("schedule_watchdog_restart went from UNPROVEN to EARNED because of it.")
        return 0
    if a.ledger:
        for row in read_ledger()[-40:]:
            print("%s  %-14s %-14s %s" % (row.get("t", "?"), row.get("remedy", "?"),
                                          row.get("outcome", "?"), row.get("why", row.get("detail", ""))[:90]))
        return 0
    if a.report:
        print(json.dumps(report(), indent=1))
        return 0

    here = machine_profile()
    if a.repair and not here["acts_here"]:
        print("NOT REPAIRING ON THIS MACHINE (%s) -- this run is a dry run" % here["why"])
        a.repair = False
    conditions = sense(machine=here)
    print("SENSE")
    for k, v in sorted(conditions.items()):
        print("  %-16s %-8s %s" % (k, v["state"], json.dumps(v["measured"])[:110]))
    # WHAT A PREVIOUS PASS STARTED AND NOBODY JUDGED. Printed before REPAIR and
    # before the early return below, because an ungraded start is news whether or
    # not anything is present right now -- and "fixed, graded late" is exactly the
    # row that only appears once the condition has gone.
    graded = grade_started(conditions, dry_run=not a.repair)
    if graded:
        print("\nGRADED (asynchronous starts that have now had their time)"
              + ("" if a.repair else "  -- dry run, nothing written"))
        for g in graded:
            print("  %-16s %-14s %-12s started %s, waited %.1f h"
                  % (g["detector"], g["remedy"], g["outcome"], g["started_t"],
                     g["waited_s"] / 3600.0))

    present = [k for k, v in conditions.items() if v["state"] == PRESENT]
    if not present:
        print("\nnothing detrimental measured here")
        return 0
    print("\nREPAIR" + ("" if a.repair else "  (dry run -- pass --repair to act)"))
    for name in present:
        for rname, r in REMEDIES.items():
            if name in r["for"]:
                # cooldown_s=0: a person typing --repair has asked for it now,
                # and the hourly suppressor exists for the scheduled pass, not for them.
                row = apply_remedy(rname, conditions[name], name, dry_run=not a.repair,
                                   cooldown_s=0)
                # A REPEATED ROW IS NOT A THING THAT JUST HAPPENED, and this
                # printer said it was. run_once was fixed for exactly this on
                # 2026-09-18 -- "an accurate ledger under a report that misreads
                # it is still a system that lies to its operator" -- and the
                # same misreading was left standing here, in the reader a person
                # actually types.
                #
                # It is not cosmetic and it is not hypothetical: `cooldown_s=0`
                # waives the hour but NOT a remedy's own declared budget
                # (eff = max(0, 86400) for dispatch_phone_build, deliberately,
                # because that budget is his Actions minutes). So a plain
                # `python covenant_highway.py` printed
                #     dispatch_phone_build  started  dispatch accepted (HTTP 204)
                # for a dispatch made THIRTEEN HOURS EARLIER at 07:32, with no
                # new row in ops/highway.jsonl -- and a reader who trusted the
                # line would believe a build had just been asked for when none
                # had. Measured here on 2026-09-18 at 20:47, by me, before I
                # noticed the ledger disagreed with the screen.
                if row.get("repeat"):
                    print("  %-16s %-14s %-10s %s" % (
                        name, rname, "held",
                        "within its budget -- nothing done this pass; last %s at %s"
                        % (row.get("outcome", "?"), row.get("t", "?"))))
                    continue
                print("  %-16s %-14s %-10s %s" % (name, rname, row["outcome"],
                                                  row.get("why", row.get("detail", ""))[:80]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
