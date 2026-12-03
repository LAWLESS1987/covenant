#!/usr/bin/env python3
"""covenant_coordination.py -- A505: each device reads what the others already publish, logs it, and says,
locally, where the readings disagree. Stages 1 and 2 of the cross-device coordination layer.

The bars this was built to are in ops/COORDINATION_PREREG_2026-11-29.md, sealed before this file existed.

WHAT IT DOES
  READ       one HTTP GET of /health per configured device, node and network path. Paths are separate networks
             (the hosted tailnet; a self-hosted one reached through a local SOCKS port), so a network outage can be
             told from a device outage and one layer can be checked against another.
  SUMMARISE  keep only typed, bounded values from what was read. Anything else is UNKNOWN. No free text is kept:
             not a warning string, not an error message, not a peer name.
  LOG        append every reading to one local file, after one record of the slots the sweep expected to read.
             Everything below is a pure function of that file.
  COMPARE    plain rules. A rule that fires writes one local line. Nothing is sent, repaired or decided.

A516 (2026-12-01; four gaps found by John6666 on Hugging Face topic 192925, post 2, against main 7bc815ce):
  * each sweep records its expected (device, node, path) slots. A slot with no reading is MISSING evidence: it
    neither continues a run nor ends one, and is never read as recovery. A held finding whose scope went unread
    says evidence=missing. A finding that ends because its slot left the device list is written UNWATCHED.
  * every reading has three statuses: transport (OK, TIMEOUT, REFUSED, SOCKS, STATUS, OTHER), report (VALID,
    PARTIAL, INVALID, UNKNOWN) and identity (MATCH, MISMATCH, UNKNOWN). It is evidence (`ok`) only when it arrived,
    reports something, and names the node it was asked of. `{}` and `[]` are INVALID; a wrong node is wrong_node.
  * an incident is its rule and its scope (incident_key); heights and sources are details beside the key.
  * node_lag: a node behind another node of its own device, which the device's highest height hides.

A519 (2026-12-02): beside silent_device's count of sweeps that tried, each device gets a graded suspicion (phi
accrual, Hayashibara et al. 2004, as Akka computes it) from the intervals between its own good answers. Informational:
it is printed by --once and --report, writes nothing, and no finding reads it. See suspicion().

WHAT IT WILL NOT DO, and what holds each refusal (test_xd1_cross_device.py, by syntax-tree scan and mutation):
  * listen            -- it opens no listening socket; it only reaches out.
  * act               -- it starts no process and evaluates no code.
  * reach a model     -- it imports nothing but the standard library, so nothing it reads can enter a prompt.
  * write elsewhere   -- one function writes, and only to the log and the findings file.
  * cross a machine with spiking state -- it reads two numbers a node already publishes, and only for devices
    listed as opted in; for any other device they are recorded as WITHHELD.

WHAT IT CANNOT SEE. A /health document is self-reported: a device that lies about its own numbers is believed,
except where two paths or two devices contradict each other. A device this machine is not configured to read does
not exist to it. Clocks are this machine's only. The anomaly vocabulary is discovered from the core's source by
its literal names; a kind recorded under a computed name would be dropped as unknown.

  python covenant_coordination.py --once      read every path once, log, compare, write new lines, print a report
  python covenant_coordination.py --report    no reads: findings and the stage-1 measurement from the log
"""
import argparse
import ast
import ipaddress
import json
import os
import re
import socket
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
UNKNOWN = "UNKNOWN"
WITHHELD = "WITHHELD"
SCHEMA = 2                 # A516: rows carry observer, transport, report, identity; each sweep records its slots
SCHEMAS = (1, 2)           # a row written before A516 is still read, and given the same three statuses (_norm)
TRANSPORT = ("OK", "TIMEOUT", "REFUSED", "SOCKS", "STATUS", "OTHER")
REPORT = ("VALID", "PARTIAL", "INVALID", UNKNOWN)
IDENTITY = ("MATCH", "MISMATCH", UNKNOWN)
_TRANSPORT_OF = {"timeout": "TIMEOUT", "refused": "REFUSED", "socks": "SOCKS", "status": "STATUS",
                 "parse": "OK", "other": "OTHER"}   # a body that did not parse still answered: its REPORT is INVALID

LOG = os.environ.get("COVENANT_COORD_LOG") or os.path.join(HERE, "ops", "coordination_log.jsonl")
FINDINGS = os.environ.get("COVENANT_COORD_FINDINGS") or os.path.join(HERE, "logs", "coordination.log")
PEERS = os.environ.get("COVENANT_COORD_PEERS") or os.path.join(HERE, "ops", "coordination_peers.json")
CORE = os.path.join(HERE, "covenant_unified_v8.py")

CADENCE_S = 600            # one cadence per ten minutes: readings in the same bucket are compared with each other
SILENT_AFTER = 3           # cadences in a row with no answer on any path before a device is called silent
SPLIT_AFTER = 3            # cadences in a row before a path, height or source split is reported
HEIGHT_GAP = 3             # blocks apart, between devices, before it is a height split
LAYER_HEIGHT_GAP = 1       # blocks apart, same node over two paths in one cadence (the reads are seconds apart)
MAX_BODY = 262144          # bytes of a /health answer read before giving up
MAX_KINDS = 5

_HEX12 = re.compile(r"^[0-9a-f]{12}$")
_VERSION = re.compile(r"^v\d{1,3}\.\d{1,3}$")
_NODE = re.compile(r"^[A-Z]$")
_NAME = re.compile(r"^[a-z][a-z0-9-]{0,23}$")
_ERRORS = ("refused", "timeout", "socks", "status", "parse", "other")


# ---------------------------------------------------------------- the typed boundary

def _int(v, hi):
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi else UNKNOWN


def _bool(v):
    return v if isinstance(v, bool) else UNKNOWN


def _match(v, rx):
    return v if isinstance(v, str) and rx.match(v) else UNKNOWN


_kinds_cache = {}


def known_anomaly_kinds(core=None):
    """The names the core can record as an anomaly, discovered from its source: every string literal passed first
    to a `...anomaly_monitor.record(` call. A name the core computes at run time is not found (named above)."""
    core = core or CORE
    if core not in _kinds_cache:
        found = set()
        try:
            with open(core, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for n in ast.walk(tree):
                if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "record"
                        and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "anomaly_monitor"
                        and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)):
                    found.add(n.args[0].value)
        except (OSError, SyntaxError, ValueError):
            found = set()
        _kinds_cache[core] = frozenset(found)
    return _kinds_cache[core]


def _mem_bucket(mb):
    if mb is UNKNOWN:
        return UNKNOWN
    return 0 if mb < 1024 else 1 if mb < 2048 else 2 if mb < 4096 else 3


def summarize(health, spiking=False, kinds=None):
    """The typed, bounded summary of one /health document. Every value is an int within its bound, a bool, a string
    of a fixed shape, a list of known anomaly names, or UNKNOWN / WITHHELD. Nothing else gets through. The three
    long field names are shortened (kinds, spike, pulses) so that no string of the input, not even one of its key
    names, appears in the summary: bar P1 is then true by its letter."""
    h = health if isinstance(health, dict) else {}
    vocab = known_anomaly_kinds() if kinds is None else kinds
    raw = h.get("anomaly_kinds")
    got = sorted({k for k in raw if isinstance(k, str) and k in vocab})[:MAX_KINDS] if isinstance(raw, list) else UNKNOWN
    q = h.get("quorum") if isinstance(h.get("quorum"), dict) else {}
    sub = h.get("substrate") if isinstance(h.get("substrate"), dict) else {}
    s = {
        "node": _match(h.get("node_id"), _NODE),
        "height": _int(h.get("chain_height"), 10 ** 9),
        "source": _match(h.get("source_sha256"), _HEX12),
        "version": _match(h.get("version"), _VERSION),
        "peers": _int(h.get("peers"), 10 ** 4),
        "dead_peers": _int(h.get("dead_peers"), 10 ** 4),
        "pending": _int(h.get("pending_transactions"), 10 ** 6),
        "peer_ahead": _int(h.get("peer_ahead_seen"), 10 ** 9),
        "degraded": _bool(h.get("degraded")),
        "judgeless": _bool(h.get("judgeless")),
        "seats": _int(q.get("independent_semantic_judges"), 64),
        "mem_bucket": _mem_bucket(_int(sub.get("available_memory_mb"), 10 ** 7)),
        "kinds": got,
        "spike": _bool(h.get("spike_detected")) if spiking else WITHHELD,
        "pulses": _int(h.get("octopus_pulses"), 10 ** 9) if spiking else WITHHELD,
    }
    flag = lambda v: UNKNOWN if v is UNKNOWN else int(bool(v))                      # noqa: E731
    trouble = UNKNOWN if UNKNOWN in (s["degraded"], s["judgeless"]) else int(s["degraded"] or s["judgeless"])
    s["need"] = [s["pending"], s["dead_peers"], flag(s["peer_ahead"]), trouble]
    s["spare"] = [s["seats"], s["mem_bucket"]]
    return s


# ---------------------------------------------------------------- reading (out only)

def _recvn(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise OSError("socks: closed")
        buf += chunk
    return buf


def get_health(host, port, socks=None, timeout=8.0):
    """One HTTP GET of /health from a literal address, directly or through a loopback SOCKS5 port."""
    addr = ipaddress.ip_address(host)
    if socks:
        sh, sp = socks.rsplit(":", 1)
        if not ipaddress.ip_address(sh).is_loopback:
            raise ValueError("socks: not loopback")
        s = socket.create_connection((sh, int(sp)), timeout)
        s.sendall(b"\x05\x01\x00")
        if _recvn(s, 2) != b"\x05\x00":
            raise OSError("socks: no method")
        s.sendall(b"\x05\x01\x00" + (b"\x01" if addr.version == 4 else b"\x04") + addr.packed + struct.pack(">H", int(port)))
        rep = _recvn(s, 4)
        if rep[1] != 0:
            raise OSError("socks: connect refused")
        _recvn(s, (_recvn(s, 1)[0] if rep[3] == 3 else 4 if rep[3] == 1 else 16) + 2)
    else:
        s = socket.create_connection((str(addr), int(port)), timeout)
    try:
        s.settimeout(timeout)
        s.sendall(("GET /health HTTP/1.0\r\nHost: %s:%d\r\nAccept: application/json\r\n\r\n" % (addr, int(port))).encode("ascii"))
        buf = b""
        while len(buf) < MAX_BODY:
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    finally:
        s.close()
    head, _, body = buf.partition(b"\r\n\r\n")
    if b" 200" not in head.split(b"\r\n", 1)[0][:16]:
        raise OSError("http status")
    return json.loads(body.decode("utf-8"))


def _err_code(e):
    """A reading that failed keeps a code from a fixed list, never the message (a message is free text)."""
    m = str(e)
    if isinstance(e, socket.timeout) or isinstance(e, TimeoutError):
        return "timeout"
    if isinstance(e, ConnectionRefusedError):
        return "refused"
    if m.startswith("socks"):
        return "socks"
    if m.startswith("http status"):
        return "status"
    if isinstance(e, (ValueError, UnicodeDecodeError)):
        return "parse"
    return "other"


def load_peers(path=None):
    """The private device list. {self, spiking_opted_in: [device], devices: {device: {NODE: [{path, host, port,
    socks?}]}}}. Names are short identifiers, hosts are literal addresses, a SOCKS port is loopback."""
    with open(path or PEERS, encoding="utf-8") as fh:
        cfg = json.load(fh)
    out = {"self": cfg["self"], "opted": set(cfg.get("spiking_opted_in", [])), "targets": []}
    for dev, nodes in sorted(cfg["devices"].items()):
        for node, paths in sorted(nodes.items()):
            for p in paths:
                if not (_NAME.match(dev) and _NODE.match(node) and _NAME.match(p["path"])):
                    raise ValueError("coordination_peers: a device, node or path name is not a short identifier")
                ipaddress.ip_address(p["host"])
                out["targets"].append({"device": dev, "node": node, "path": p["path"], "host": p["host"],
                                       "port": int(p["port"]), "socks": p.get("socks")})
    if not _NAME.match(out["self"]):
        raise ValueError("coordination_peers: self is not a short identifier")
    return out


def _report_of(s):
    """VALID: the three values that say what a node is (its id, height and source) are all read. PARTIAL: some are.
    INVALID: none is -- an empty document, a list, a string, a number. A document is never an OK read for parsing."""
    n = sum(1 for k in ("node", "height", "source") if _known(s.get(k, UNKNOWN)))
    return "VALID" if n == 3 else "PARTIAL" if n else "INVALID"


def _identity_of(s, target_node):
    """MATCH or MISMATCH when the document names a node; UNKNOWN when it names none. UNKNOWN is not MATCH."""
    got = s.get("node", UNKNOWN)
    return UNKNOWN if not _known(got) else "MATCH" if got == target_node else "MISMATCH"


def _statuses(r):
    """Fill transport, report and identity, and set `ok` from them: a reading is evidence about its target only if it
    arrived, carries a report, and the report names the node it was asked of."""
    if "summary" in r:
        r["transport"] = "OK"
        r["report"] = _report_of(r["summary"])
        r["identity"] = _identity_of(r["summary"], r["node"])
    else:
        r["transport"] = _TRANSPORT_OF.get(r.get("err"), "OTHER")
        r["report"] = "INVALID" if r["transport"] == "OK" else UNKNOWN
        r["identity"] = UNKNOWN
    r["ok"] = r["transport"] == "OK" and r["report"] in ("VALID", "PARTIAL") and r["identity"] == "MATCH"
    return r


def _norm(r):
    """A reading as A516 reads it. A row written before A516 said ok=True for any parsed document; its summary is
    re-read here, so a pre-A516 `{}` or wrong-node row is not evidence either. A sweep record passes through."""
    if r.get("sweep") or "transport" in r:
        return r
    r = dict(r)
    if not r.get("ok"):
        r.pop("summary", None)
    elif not isinstance(r.get("summary"), dict):
        r["err"] = "other"
        r.pop("summary", None)
    return _statuses(r)


def sweep_record(peers, cadence, now):
    """What one sweep expected to read: every (device, node, path) slot, written to the log before any reading. A
    slot with no reading in its cadence is then MISSING evidence, never an answer and never a failure."""
    return {"v": SCHEMA, "t": int(now), "cadence": int(cadence), "observer": peers["self"], "sweep": True,
            "expected": [[t["device"], t["node"], t["path"]] for t in peers["targets"]]}


def read_all(peers, cadence, now, fetch=get_health):
    """One reading per target. `fetch` is injected so the tests never touch a network."""
    out = []
    for t in peers["targets"]:
        r = {"v": SCHEMA, "t": int(now), "cadence": int(cadence), "observer": peers["self"],
             "device": t["device"], "node": t["node"], "path": t["path"]}
        try:
            doc = fetch(t["host"], t["port"], t["socks"])
            r["summary"] = summarize(doc, spiking=t["device"] in peers["opted"])
        except Exception as e:                                      # noqa: BLE001 -- every failure becomes a code
            r["err"] = _err_code(e)
        out.append(_statuses(r))
    return out


# ---------------------------------------------------------------- the one writer

def _append(path, line):
    """The only place this module writes, and only to the log or the findings file."""
    if os.path.abspath(path) not in (os.path.abspath(LOG), os.path.abspath(FINDINGS)):
        raise ValueError("coordination: refusing to write outside the log and the findings file")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def load_log(path=None):
    rows = []
    try:
        with open(path or LOG, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if not (isinstance(r, dict) and r.get("v") in SCHEMAS and isinstance(r.get("cadence"), int)):
                    continue
                if r.get("sweep"):
                    exp = r.get("expected")
                    if isinstance(exp, list) and all(isinstance(s, list) and len(s) == 3 and _NAME.match(str(s[0]))
                                                     and _NODE.match(str(s[1])) and _NAME.match(str(s[2])) for s in exp):
                        rows.append(r)
                    continue
                rows.append(_norm(r))
    except OSError:
        pass
    return rows


# ---------------------------------------------------------------- compare: a pure function of the log

def _by_cadence(readings):
    out = {}
    for r in readings:
        out.setdefault(r["cadence"], []).append(r)
    return out


def _known(v):
    return v is not UNKNOWN and v != UNKNOWN and v != WITHHELD


def _split(rows):
    """Readings (each as A516 reads it) and, per cadence, the slots a sweep recorded as expected."""
    reads, sweeps = [], {}
    for r in rows:
        if r.get("sweep"):
            sweeps.setdefault(r["cadence"], set()).update(tuple(s) for s in r.get("expected", []))
        else:
            reads.append(_norm(r))
    return reads, sweeps


def _expected(by, sweeps, cads):
    """The slots expected at each cadence: its sweep record, plus any slot read. A cadence with no sweep record (a
    log written before A516, or a lost line) expects what the cadence before it expected: a slot once read is not
    forgotten because one sweep's record is gone."""
    exp, prev = {}, set()
    for c in cads:
        got = {(r["device"], r["node"], r["path"]) for r in by.get(c, [])}
        exp[c] = (sweeps[c] | got) if c in sweeps else (prev | got)
        prev = exp[c]
    return exp


# Each rule judges one SCOPE per cadence, as one of three observations. A finding holds while the last N observations
# of its scope that were not MISSING are all FIRE. So a missing reading neither keeps a run going nor ends one, and
# it never reads as recovery: an incident clears only when its scope is seen again, and seen well.
FIRE, QUIET, MISSING = "fire", "quiet", "missing"
SCOPE = {"cannot_see_out": (), "silent_device": ("device",), "path_split": ("device", "node", "path"),
         "layer_disagree": ("device", "node"), "wrong_node": ("device", "node", "path"), "height_split": (),
         "source_split": (), "node_lag": ("device", "node"), "corroborated_anomaly": ("kind",)}
HOLD = {"silent_device": SILENT_AFTER, "path_split": SPLIT_AFTER, "height_split": SPLIT_AFTER,
        "source_split": SPLIT_AFTER, "node_lag": SPLIT_AFTER, "layer_disagree": 1, "wrong_node": 1,
        "corroborated_anomaly": 1}
ORDER = ("cannot_see_out", "silent_device", "path_split", "layer_disagree", "wrong_node", "height_split",
         "source_split", "node_lag", "corroborated_anomaly")


def incident_key(f):
    """An incident is its rule and its scope. Everything else in a finding (heights, sources, devices) is a detail
    beside the key: a held split whose gap moves is the same incident, not a new one and a cleared one."""
    return json.dumps([f["rule"]] + [f[k] for k in SCOPE[f["rule"]]])


def _observe(rows, slots, self_device, kinds_known):
    """Every scope's observation in one cadence: {(rule, scope): (FIRE, details) | (QUIET, None) | (MISSING, None)}."""
    have = {}
    for r in rows:
        have.setdefault((r["device"], r["node"], r["path"]), []).append(r)
    good = lambda s: [r for r in have.get(s, []) if r["ok"]]                      # noqa: E731
    devices = sorted({s[0] for s in slots})
    nodes = sorted({(s[0], s[1]) for s in slots})
    of_dev = {d: [s for s in slots if s[0] == d] for d in devices}
    of_node = {n: sorted(s for s in slots if (s[0], s[1]) == n) for n in nodes}
    obs = {}

    # 1. silent device (the remote ones): FIRE when every expected slot of it was read and none was usable
    for d in devices:
        if d == self_device:
            continue
        ss = of_dev[d]
        obs[("silent_device", (d,))] = ((QUIET, None) if any(good(s) for s in ss) else
                                        (FIRE, {}) if all(s in have for s in ss) else (MISSING, None))

    # 2. path split: this path fails while another path of the same node answers
    for s in sorted(slots):
        others = [x for x in of_node[(s[0], s[1])] if x != s]
        rs = have.get(s)
        if not others:
            o = (QUIET, None)
        elif rs is None:
            o = (MISSING, None)
        elif any(r["ok"] or r["identity"] == "MISMATCH" for r in rs):
            o = (QUIET, None)                               # it answered; a wrong node is rule 3b's, not a path's
        elif any(good(x) for x in others):
            o = (FIRE, {})
        elif all(x in have for x in others):
            o = (QUIET, None)                               # every path dark: the device's rule, not a split
        else:
            o = (MISSING, None)
        obs[("path_split", s)] = o

    # 3. layer disagreement: one node, two paths, one cadence, a different answer
    for n in nodes:
        ss = of_node[n]
        if len(ss) < 2:
            continue
        rs = sorted((r for s in ss for r in good(s)), key=lambda r: r["path"])
        srcs = sorted({r["summary"]["source"] for r in rs if _known(r["summary"]["source"])})
        hs = [r["summary"]["height"] for r in rs if _known(r["summary"]["height"])]
        if len(rs) >= 2 and (len(srcs) > 1 or (hs and max(hs) - min(hs) > LAYER_HEIGHT_GAP)):
            o = (FIRE, {"paths": [r["path"] for r in rs], "sources": srcs, "heights": hs})
        else:
            o = (QUIET, None) if all(good(s) for s in ss) else (MISSING, None)
        obs[("layer_disagree", n)] = o

    # 3b. wrong node: the document read on a slot names another node
    for s in sorted(slots):
        rs = have.get(s, [])
        wrong = [r for r in rs if r["identity"] == "MISMATCH"]
        obs[("wrong_node", s)] = ((FIRE, {"reported": wrong[0]["summary"]["node"]}) if wrong else
                                  (QUIET, None) if any(r["identity"] == "MATCH" for r in rs) else (MISSING, None))

    # 4 and 5. height split and source split between devices. QUIET needs every expected device read.
    def per_device(field, pick):
        got = {}
        for d in devices:
            for s in of_dev[d]:
                for r in good(s):
                    if _known(r["summary"][field]):
                        got.setdefault(d, []).append(r["summary"][field])
        return {d: pick(v) for d, v in got.items()}

    h = per_device("height", max)
    if len(h) >= 2 and max(h.values()) - min(h.values()) > HEIGHT_GAP:
        obs[("height_split", ())] = (FIRE, {"heights": dict(sorted(h.items()))})
    else:
        obs[("height_split", ())] = (MISSING, None) if len(h) < len(devices) else (QUIET, None)
    src = per_device("source", lambda v: sorted(set(v)))
    if len({x for v in src.values() for x in v}) > 1:
        obs[("source_split", ())] = (FIRE, {"sources": dict(sorted(src.items()))})
    else:
        obs[("source_split", ())] = (MISSING, None) if len(src) < len(devices) else (QUIET, None)

    # 4b. node lag: a node behind another node of its own device, which the device's highest height hides
    nh = {}
    for n in nodes:
        hs = [r["summary"]["height"] for s in of_node[n] for r in good(s) if _known(r["summary"]["height"])]
        if hs:
            nh[n] = max(hs)
    for n in nodes:
        mates = [m for m in nodes if m[0] == n[0] and m != n]
        if not mates:
            continue
        theirs = [nh[m] for m in mates if m in nh]
        if n in nh and theirs and max(theirs) - nh[n] > HEIGHT_GAP:
            o = (FIRE, {"height": nh[n], "device_max": max(theirs)})
        else:
            o = (QUIET, None) if n in nh and len(theirs) == len(mates) else (MISSING, None)
        obs[("node_lag", n)] = o

    # 6. the same anomaly kind on two or more devices
    seen, read = {}, set()
    for d in devices:
        for s in of_dev[d]:
            for r in good(s):
                if isinstance(r["summary"]["kinds"], list):
                    read.add(d)
                    for k in r["summary"]["kinds"]:
                        seen.setdefault(k, set()).add(d)
    for k in sorted(set(seen) | kinds_known):
        v = seen.get(k, set())
        obs[("corroborated_anomaly", (k,))] = ((FIRE, {"devices": sorted(v)}) if len(v) >= 2 else
                                               (MISSING, None) if len(read) < len(devices) else (QUIET, None))
    return obs


def _held(obs, hist, exp_c, self_device):
    """The findings that hold, given one cadence's observations and every scope's history up to it."""
    held = []
    for key, (o, _det) in obs.items():                  # only the scopes that exist at this cadence: a slot no
        h = hist.get(key, [])                           # longer expected is no longer watched (see changes)
        if len(h) == HOLD[key[0]] and all(x is not None for x in h):
            f = {"rule": key[0]}
            f.update(zip(SCOPE[key[0]], key[1]))
            f.update(h[-1])
            if HOLD[key[0]] > 1:
                f["cadences"] = HOLD[key[0]]
            if o == MISSING:
                f["evidence"] = "missing"
            held.append(f)

    # everything remote dark at once is one finding, this machine's: it cannot see out
    remote = sorted({s[0] for s in exp_c} - {self_device})
    dark = sorted(f["device"] for f in held if f["rule"] == "silent_device")
    if len(remote) >= 2 and dark == remote:
        blind = {"rule": "cannot_see_out", "devices": remote, "cadences": SILENT_AFTER}
        if any(f.get("evidence") for f in held if f["rule"] == "silent_device"):
            blind["evidence"] = "missing"
        held = [blind] + [f for f in held if f["rule"] not in ("silent_device", "path_split")]
    return sorted(held, key=lambda f: (ORDER.index(f["rule"]), incident_key(f)))


def _walk(readings, cadence, self_device):
    """One forward pass over the log up to `cadence`: each scope keeps its last N observations that were not
    MISSING. Returns (cadences, expected slots per cadence, {cadence: findings} for the last two cadences)."""
    reads, sweeps = _split([r for r in readings if r["cadence"] <= cadence])
    by = _by_cadence(reads)
    cads = sorted(set(by) | set(sweeps))
    exp = _expected(by, sweeps, cads)
    hist, kinds_known, out = {}, set(), {}
    for c in cads:
        obs = _observe(by.get(c, []), exp[c], self_device, kinds_known)
        for key, (o, det) in obs.items():
            if o != MISSING:
                hist[key] = (hist.get(key, []) + [det if o == FIRE else None])[-HOLD[key[0]]:]
            if o == FIRE and key[0] == "corroborated_anomaly":
                kinds_known.add(key[1][0])
        if c in cads[-2:]:
            out[c] = _held(obs, hist, exp[c], self_device)
    return cads, exp, out


def findings_at(readings, cadence, self_device):
    """The findings that hold at `cadence`, from the readings up to and including it. Deterministic."""
    _cads, _exp, out = _walk(readings, cadence, self_device)
    return out.get(cadence, [])


def changes(readings, cadence, self_device):
    """(new, cleared) incidents at `cadence` against the cadence before it in the log, compared by incident key. A
    finding that ends because its scope is no longer expected (taken out of the device list) is not a recovery: it
    comes back among `cleared` marked ended=unwatched, and once() writes it as UNWATCHED, not CLEARED."""
    cads, exp, out = _walk(readings, cadence, self_device)
    if cadence not in out:
        return [], []
    cur = {incident_key(f): f for f in out[cadence]}
    prev = {incident_key(f): f for f in out[cads[-2]]} if len(cads) >= 2 else {}
    watched = {(s[0],) for s in exp[cadence]} | {(s[0], s[1]) for s in exp[cadence]} | set(exp[cadence])
    cleared = []
    for k in sorted(prev):
        if k in cur:
            continue
        f = dict(prev[k])
        scope = tuple(f[x] for x in SCOPE[f["rule"]] if x in ("device", "node", "path"))
        if scope and scope not in watched:
            f["ended"] = "unwatched"
        cleared.append(f)
    return [cur[k] for k in sorted(cur) if k not in prev], cleared


def line(t, word, f):
    """One local line for a finding: its rule and its typed values, nothing else."""
    rest = " ".join("%s=%s" % (k, json.dumps(v, sort_keys=True, separators=(",", ":"))) for k, v in sorted(f.items()) if k != "rule")
    return "%s COORD %s %s %s" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)), word, f["rule"], rest)


# ---------------------------------------------------------------- A519: a graded suspicion beside the counted rule
#
# silent_device counts sweeps that tried (observed). John6666 asked on Hugging Face topic 192925 whether "three"
# means three observed or three scheduled, and A516 left it open. This answers by reporting BOTH, and changes no
# rule: beside the count, the phi accrual failure detector (Hayashibara, Defago, Yared, Katayama, SRDS 2004) as Akka
# implements it -- how unlikely the present silence is, given the intervals between this device's own good answers.
# A device whose answers have always been irregular earns a longer silence before it looks suspect than one that
# always answers on time. Informational: it writes nothing, and no finding reads it.
#
# Akka's logistic approximation of the normal tail, so that this module stays on the imports XD1 allows (no math):
#   y = (elapsed - mean) / sd;  a = y * (1.5976 + 0.070566 * y * y);  phi = log10(1 + e**a)
# What it cannot see: a heartbeat here is a sweep of THIS reader, so the intervals are the reader's schedule as much
# as the device's. While nothing schedules the reader (A505, A516), phi measures the two together.
PHI_MIN_INTERVALS = 3      # fewer intervals than this and phi is UNKNOWN, never 0
PHI_MIN_SD_FRAC = 0.25     # sd floor, as a fraction of the mean interval (Akka's min-std-deviation, made relative)
PHI_SUSPECT = 8.0          # Akka's default threshold; shown in the report, acted on by nothing
PHI_CAP = 99.0
_E = 2.718281828459045
_LN10 = 2.302585092994046


def _ln1p_small(u):
    """ln(1 + u) for 0 <= u <= 1 by the atanh series (z <= 1/3, so 30 terms are far past double precision)."""
    z = u / (2.0 + u)
    s, p, z2 = 0.0, z, z * z
    for k in range(30):
        s += p / (2 * k + 1)
        p *= z2
    return 2.0 * s


def _phi(elapsed, mean, sd):
    sd = max(sd, PHI_MIN_SD_FRAC * mean, 1e-9)
    y = (elapsed - mean) / sd
    a = y * (1.5976 + 0.070566 * y * y)
    soft = (a + _ln1p_small(_E ** -a)) if a >= 0 else _ln1p_small(_E ** a)     # ln(1 + e**a), without overflow
    return min(PHI_CAP, round(soft / _LN10, 3))


def suspicion(readings, now):
    """Per device: phi, the seconds since its last good answer, the sweeps that expected it since then, and how many
    intervals phi rests on. A pure function of the log and the clock."""
    reads, sweeps = _split(readings)
    beats, devices = {}, set()
    for r in reads:
        devices.add(r["device"])
        if r["ok"]:
            beats.setdefault(r["device"], {})
            beats[r["device"]][r["cadence"]] = max(beats[r["device"]].get(r["cadence"], 0), int(r["t"]))
    tried = {}
    for c, slots in sweeps.items():
        for d in {s[0] for s in slots}:
            devices.add(d)
            tried.setdefault(d, set()).add(c)
    out = {}
    for d in sorted(devices):
        ts = [t for _c, t in sorted(beats.get(d, {}).items())]
        last_c = max(beats[d]) if d in beats else None
        attempts = sum(1 for c in tried.get(d, ()) if last_c is None or c > last_c)
        iv = [b - a for a, b in zip(ts, ts[1:]) if b > a]
        s = {"phi": UNKNOWN, "since_ok_s": UNKNOWN, "attempts_since_ok": attempts, "intervals": len(iv)}
        if ts:
            s["since_ok_s"] = max(0, int(now) - ts[-1])
        if ts and len(iv) >= PHI_MIN_INTERVALS:
            mean = sum(iv) / len(iv)
            sd = (sum((x - mean) ** 2 for x in iv) / len(iv)) ** 0.5
            s["phi"] = _phi(s["since_ok_s"], mean, sd)
        out[d] = s
    return out


def suspicion_lines(readings, now):
    out = ["suspicion (phi accrual; %s and above is suspect; informational, no finding reads it):" % PHI_SUSPECT]
    for d, s in suspicion(readings, now).items():
        out.append("  %-10s phi %s  last good answer %s s ago  sweeps tried since %d  (%d intervals)" % (
            d, s["phi"], s["since_ok_s"], s["attempts_since_ok"], s["intervals"]))
    return out


def imbalance(readings):
    """The stage-1 measurement: cadences in which some device shows NEED while a DIFFERENT device shows SPARE."""
    total = hit = 0
    needy_count = {}
    for c, rows in sorted(_by_cadence(_split(readings)[0]).items()):
        needy, spare = set(), set()
        for r in rows:
            if not r["ok"]:
                continue
            s = r["summary"]
            if (_known(s["pending"]) and s["pending"] > 0) or s["degraded"] is True or s["judgeless"] is True:
                needy.add(r["device"])
            if _known(s["seats"]) and s["seats"] >= 1 and _known(s["mem_bucket"]) and s["mem_bucket"] >= 2:
                spare.add(r["device"])
        total += 1
        for d in needy:
            needy_count[d] = needy_count.get(d, 0) + 1
        if any(d2 != d1 for d1 in needy for d2 in spare):
            hit += 1
    return {"cadences": total, "imbalanced": hit, "needy_cadences_by_device": dict(sorted(needy_count.items()))}


# ---------------------------------------------------------------- the two commands

def once(now=None, fetch=get_health, peers=None):
    now = time.time() if now is None else now
    peers = peers or load_peers()
    cadence = int(now) // CADENCE_S
    _append(LOG, json.dumps(sweep_record(peers, cadence, now), sort_keys=True, separators=(",", ":")))
    rows = read_all(peers, cadence, now, fetch)
    for r in rows:
        _append(LOG, json.dumps(r, sort_keys=True, separators=(",", ":")))
    log = load_log()
    new, cleared = changes(log, cadence, peers["self"])
    for f in new:
        _append(FINDINGS, line(now, "NEW", f))
    for f in cleared:
        _append(FINDINGS, line(now, "UNWATCHED" if f.get("ended") == "unwatched" else "CLEARED", f))
    return rows, findings_at(log, cadence, peers["self"]), new, cleared


def report(rows, findings):
    out = []
    for r in rows:
        if r.get("sweep"):
            continue
        if not r["ok"]:
            out.append("  %-10s %s  %-12s NOT USABLE: transport %s, report %s, identity %s" % (
                r["device"], r["node"], r["path"], r["transport"], r["report"], r["identity"]))
            continue
        s = r["summary"]
        gaps = sorted(k for k, v in s.items() if v == UNKNOWN or v == WITHHELD or (isinstance(v, list) and UNKNOWN in v))
        out.append("  %-10s %s  %-12s height %s source %s need %s spare %s%s" % (
            r["device"], r["node"], r["path"], s["height"], s["source"], s["need"], s["spare"],
            ("  not read: " + ",".join("%s=%s" % (k, s[k] if not isinstance(s[k], list) else "partly") for k in gaps)) if gaps else ""))
    out.append("findings now: %d" % len(findings))
    out += ["  " + line(time.time(), "HOLDS", f).split(" COORD ", 1)[1] for f in findings]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="read what the other devices publish, log it, compare it; local lines only")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args(argv)
    if a.once:
        rows, findings, _new, _cleared = once()
        print(report(rows, findings))
        print("\n".join(suspicion_lines(load_log(), time.time())))
        return 0
    if a.report:
        peers = load_peers()
        log = load_log()
        cads = sorted({r["cadence"] for r in log})
        if not cads:
            print("no readings logged yet")
            return 0
        print(report([r for r in log if r["cadence"] == cads[-1]], findings_at(log, cads[-1], peers["self"])))
        print("stage-1 measurement:", json.dumps(imbalance(log), sort_keys=True))
        print("\n".join(suspicion_lines(log, time.time())))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
