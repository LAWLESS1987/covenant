"""Shadow collector for an Isolation Forest baseline across the mesh. READ-ONLY, one sample per run.

Asked 2026-12-06 (operator: "Yes, shadow first", to: count the nodes, collect a week of their metrics on the laptop,
run an Isolation Forest there read-only, wire it to nothing, and compare what it flags with what the nodes' own
SpikingAnomalyMonitor flags). Pre-registration: docs/SHADOW_IFOREST.md.

What one run does:
  1. Walks the mesh by discovery (CLAUDE.md rule 2): starts at the three local API ports, reads each node's /peers,
     follows each peer (API port = P2P port - 1), and keeps going until no new address answers. A node is counted by
     the node_id its own /health gives, not by address.
  2. For each answering node, GETs /health, /anomalies and /mycelium once, timing each, and keeps every numeric or
     boolean leaf plus /anomalies per-kind counts.
  3. Appends one JSON line per node, and one "walk" line with the counts, to the day's file in the data directory.

What it never does: send anything but HTTP GET, write anywhere but the data directory, act on what it reads, or
keep an address in the clear (hosts are stored as a short hash).

What it cannot see: a node that does not serve its API to this machine (the phone's node, measured 2026-12-01),
anything the routes do not report (CPU, disk, process counts), and whatever happens between two runs.
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SEEDS = (("127.0.0.1", 5000), ("127.0.0.1", 5020), ("127.0.0.1", 5060))
ROUTES = ("/health", "/anomalies", "/mycelium")
TIMEOUT = 6
MAX_ADDRESSES = 64          # a bound on discovery: a peer list cannot make one run walk forever
DATA_DIR = os.environ.get("SHADOW_DATA_DIR") or os.path.join(os.path.expanduser("~"), "shadow-iforest-data")


def http_get(host, port, path, timeout=TIMEOUT):
    """(parsed JSON or None, milliseconds). GET only: the Request is built with method GET and no body."""
    req = urllib.request.Request("http://%s:%d%s" % (host, port, path), method="GET")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.loads(r.read().decode("utf-8"))
    except Exception:
        body = None
    return body, round((time.perf_counter() - t0) * 1000.0, 1)


def host_label(host):
    return hashlib.sha256(host.encode("utf-8")).hexdigest()[:8]


def walk(get=http_get, seeds=SEEDS):
    """({node_id: (host, port)}, silent_count, addresses_tried). One address per node: the first that answered."""
    tried, nodes, silent = set(), {}, 0
    frontier = list(seeds)
    while frontier and len(tried) < MAX_ADDRESSES:
        batch = []
        for a in frontier:
            if a not in tried and len(tried) + len(batch) < MAX_ADDRESSES:
                batch.append(a)
        tried.update(batch)
        frontier = []
        with ThreadPoolExecutor(8) as ex:
            got = list(ex.map(lambda a: (a, get(a[0], a[1], "/health")[0], get(a[0], a[1], "/peers")[0]), batch))
        for (host, port), health, peers in got:
            if not isinstance(health, dict) or not health.get("node_id"):
                silent += 1
                continue
            nodes.setdefault(str(health["node_id"]), (host, port))
            for entry in ((peers or {}).get("peers") or {}).values():
                try:
                    ip, p2p = entry[0], int(entry[1])
                except (TypeError, ValueError, IndexError):
                    continue
                # A loopback entry in a REMOTE node's list is that node's own tunnel: it answers nothing from here.
                if str(ip).startswith("127.") and not host.startswith("127."):
                    continue
                frontier.append((str(ip), p2p - 1))
    return nodes, silent, len(tried)


DOTTED_QUAD = re.compile(r"\d{1,3}(?:[._]\d{1,3}){3}")


def redact(key):
    """A key with an address in it (the mesh names peers 'peer_<ip>_<port>' or '<ip>:?') keeps a short hash instead.
    Underscore-separated quads are caught too, in case a peer name spells the address that way."""
    return DOTTED_QUAD.sub(lambda m: "h" + host_label(m.group(0).replace("_", ".")), str(key))


def flatten(obj, prefix=""):
    """Every numeric or boolean leaf as {path: float}, with any address in a key hashed. Lists and strings are
    skipped."""
    out = {}
    if isinstance(obj, bool):
        out[prefix] = 1.0 if obj else 0.0
    elif isinstance(obj, (int, float)):
        out[prefix] = float(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            out.update(flatten(v, "%s/%s" % (prefix, redact(k))))
    return out


def sample_node(node_id, host, port, get=http_get):
    row = {"node": node_id, "host": host_label(host), "features": {}, "latency_ms": {}, "missing": [],
           "anomaly_kinds": {}, "spike_detected": None}
    for route in ROUTES:
        body, ms = get(host, port, route)
        row["latency_ms"][route] = ms
        if not isinstance(body, dict):
            row["missing"].append(route)
            continue
        row["features"].update(flatten(body, route))
        if route == "/anomalies":
            row["spike_detected"] = bool(body.get("spike_detected"))
            for kind, st in (body.get("per_kind") or {}).items():
                if isinstance(st, dict) and isinstance(st.get("recent"), (int, float)):
                    row["anomaly_kinds"][redact(kind)] = st["recent"]
    return row


def run(get=http_get, clock=time.time, data_dir=None):
    data_dir = data_dir or DATA_DIR
    ts = clock()
    nodes, silent, tried = walk(get)
    rows = [dict(sample_node(n, h, p, get), ts=ts, kind="node") for n, (h, p) in sorted(nodes.items())]
    rows.append({"ts": ts, "kind": "walk", "answering": sorted(nodes), "silent_addresses": silent,
                 "addresses_tried": tried})
    os.makedirs(data_dir, exist_ok=True)
    day = time.strftime("%Y-%m-%d", time.gmtime(ts))
    with open(os.path.join(data_dir, "samples-%s.jsonl" % day), "a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    return rows


if __name__ == "__main__":
    out = run()
    if "-q" not in sys.argv:
        w = out[-1]
        print("answering %d (%s), silent addresses %d" % (len(w["answering"]), ",".join(w["answering"]),
                                                           w["silent_addresses"]))
