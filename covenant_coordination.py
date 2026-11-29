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
  LOG        append every reading to one local file. Everything below is a pure function of that file.
  COMPARE    six plain rules. A rule that fires writes one local line. Nothing is sent, repaired or decided.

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
SCHEMA = 1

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


def read_all(peers, cadence, now, fetch=get_health):
    """One reading per target. `fetch` is injected so the tests never touch a network."""
    out = []
    for t in peers["targets"]:
        r = {"v": SCHEMA, "t": int(now), "cadence": int(cadence), "device": t["device"], "node": t["node"], "path": t["path"]}
        try:
            doc = fetch(t["host"], t["port"], t["socks"])
            r["ok"] = True
            r["summary"] = summarize(doc, spiking=t["device"] in peers["opted"])
        except Exception as e:                                      # noqa: BLE001 -- every failure becomes a code
            r["ok"] = False
            r["err"] = _err_code(e)
        out.append(r)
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
                if isinstance(r, dict) and r.get("v") == SCHEMA and isinstance(r.get("cadence"), int):
                    rows.append(r)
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


def findings_at(readings, cadence, self_device):
    """The findings that hold at `cadence`, from the readings up to and including it. Deterministic."""
    by = _by_cadence([r for r in readings if r["cadence"] <= cadence])
    if cadence not in by:
        return []
    cads = sorted(by)
    last = lambda n: cads[-n:] if len(cads) >= n else None           # noqa: E731
    now = by[cadence]
    out = []
    remote = lambda rows: [r for r in rows if r["device"] != self_device]            # noqa: E731

    # 1. cannot see out / silent device
    run = last(SILENT_AFTER)
    blind = False
    if run:
        devs = sorted({r["device"] for r in remote(now)})
        dark = [d for d in devs if all(any(r["device"] == d for r in by[c]) and
                                       not any(r["ok"] for r in by[c] if r["device"] == d) for c in run)]
        if len(devs) >= 2 and dark == devs:
            blind = True
            out.append({"rule": "cannot_see_out", "devices": devs, "cadences": SILENT_AFTER})
        else:
            out += [{"rule": "silent_device", "device": d, "cadences": SILENT_AFTER} for d in dark]

    # 2. path split: the same path of a node fails while another path of it answers
    run = last(SPLIT_AFTER)
    if run and not blind:
        for key in sorted({(r["device"], r["node"], r["path"]) for r in now if not r["ok"]}):
            d, n, p = key
            if all(any(r["ok"] for r in by[c] if (r["device"], r["node"]) == (d, n)) and
                   any((r["device"], r["node"], r["path"]) == key and not r["ok"] for r in by[c]) for c in run):
                out.append({"rule": "path_split", "device": d, "node": n, "path": p, "cadences": SPLIT_AFTER})

    # 3. layer disagreement: one node, two paths, one cadence, a different answer
    nodes = {}
    for r in now:
        if r["ok"]:
            nodes.setdefault((r["device"], r["node"]), []).append(r)
    for (d, n), rows in sorted(nodes.items()):
        rows = sorted(rows, key=lambda r: r["path"])
        srcs = sorted({r["summary"]["source"] for r in rows if _known(r["summary"]["source"])})
        hs = [r["summary"]["height"] for r in rows if _known(r["summary"]["height"])]
        ids = sorted({r["summary"]["node"] for r in rows if _known(r["summary"]["node"])})
        if len(rows) >= 2 and (len(srcs) > 1 or len(ids) > 1 or (hs and max(hs) - min(hs) > LAYER_HEIGHT_GAP)):
            out.append({"rule": "layer_disagree", "device": d, "node": n, "paths": [r["path"] for r in rows],
                        "sources": srcs, "heights": hs, "nodes": ids})

    # 4 and 5. height split and source split between devices, held for SPLIT_AFTER cadences
    def per_device(rows, field, pick):
        got = {}
        for r in rows:
            if r["ok"] and _known(r["summary"][field]):
                got.setdefault(r["device"], []).append(r["summary"][field])
        return {d: pick(v) for d, v in got.items()}

    if run:
        hh = [per_device(by[c], "height", max) for c in run]
        if all(len(h) >= 2 and max(h.values()) - min(h.values()) > HEIGHT_GAP for h in hh):
            out.append({"rule": "height_split", "heights": dict(sorted(hh[-1].items())), "cadences": SPLIT_AFTER})
        ss = [per_device(by[c], "source", lambda v: sorted(set(v))) for c in run]
        if all(len({x for v in s.values() for x in v}) > 1 for s in ss):
            out.append({"rule": "source_split", "sources": dict(sorted(ss[-1].items())), "cadences": SPLIT_AFTER})

    # 6. the same anomaly kind on two or more devices
    seen = {}
    for r in now:
        if r["ok"] and isinstance(r["summary"]["kinds"], list):
            for k in r["summary"]["kinds"]:
                seen.setdefault(k, set()).add(r["device"])
    out += [{"rule": "corroborated_anomaly", "kind": k, "devices": sorted(v)} for k, v in sorted(seen.items()) if len(v) >= 2]
    return out


def _key(f):
    return json.dumps(f, sort_keys=True)


def changes(readings, cadence, self_device):
    """(new, cleared) findings at `cadence` against the cadence before it in the log."""
    cads = sorted({r["cadence"] for r in readings if r["cadence"] <= cadence})
    cur = {_key(f): f for f in findings_at(readings, cadence, self_device)}
    prev = {_key(f): f for f in findings_at(readings, cads[-2], self_device)} if len(cads) >= 2 else {}
    return [cur[k] for k in sorted(cur) if k not in prev], [prev[k] for k in sorted(prev) if k not in cur]


def line(t, word, f):
    """One local line for a finding: its rule and its typed values, nothing else."""
    rest = " ".join("%s=%s" % (k, json.dumps(v, sort_keys=True, separators=(",", ":"))) for k, v in sorted(f.items()) if k != "rule")
    return "%s COORD %s %s %s" % (time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)), word, f["rule"], rest)


def imbalance(readings):
    """The stage-1 measurement: cadences in which some device shows NEED while a DIFFERENT device shows SPARE."""
    total = hit = 0
    needy_count = {}
    for c, rows in sorted(_by_cadence(readings).items()):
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
    rows = read_all(peers, cadence, now, fetch)
    for r in rows:
        _append(LOG, json.dumps(r, sort_keys=True, separators=(",", ":")))
    log = load_log()
    new, cleared = changes(log, cadence, peers["self"])
    for f in new:
        _append(FINDINGS, line(now, "NEW", f))
    for f in cleared:
        _append(FINDINGS, line(now, "CLEARED", f))
    return rows, findings_at(log, cadence, peers["self"]), new, cleared


def report(rows, findings):
    out = []
    for r in rows:
        if not r["ok"]:
            out.append("  %-10s %s  %-12s NO ANSWER (%s)" % (r["device"], r["node"], r["path"], r["err"]))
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
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
