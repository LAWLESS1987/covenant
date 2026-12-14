#!/usr/bin/env python3
"""route_census.py -- which other nodes this machine can reach, by which road, and WHAT KIND of answer came back.

A529 (2026-12-05). His words that day: "We want all the nodes communicating efficiently through multiple routes,
including the phone node." Five machines then reported their roads by hand, with three different probes -- a ping,
a port that accepts a connection, a real reply from the node -- and the summary blurred them. One tower's health
requests connected and got nothing back while its node was hearing every peer. "More than one route" cannot be
checked until one tool measures it one way. This is that tool, and only that: it is READ-ONLY. It changes no
route, runs no remedy, starts nothing, and writes only its own report when asked to.

    python tools/route_census.py                    one try per (node, road) on the map; prints the table
    python tools/route_census.py --json out.json    the same, as a record another machine can merge
    python tools/route_census.py --merge a.json b.json ...   the fleet's table from several machines' records
    python tools/route_census.py --require 2        exit 1 if any node has fewer than 2 counted roads

THE MAP is host-local and never tracked, because it holds addresses: ops/route_census.local.json (see
ops/route_census.example.json). The REPORT holds none: node letters and road names only. A run whose report would
contain an address from the map, or anything shaped like an IPv4 address, refuses to write it.

KINDS OF ANSWER, kept apart on purpose:
  REPLY       the node answered AS A NODE: its /health (a JSON object with node_id and chain_height), or its
              peer port answering a block request in the node's own wire format with its height
  SILENT      the connection was made, the request was sent, and nothing came back in time
  LATE        something was coming back and had not finished when the time ran out (--timeout is the WHOLE
              exchange: connect, ask and read)
  ACCEPT      a port accepted a connection and nothing more was asked (a target with no health door: the phone)
  NOT_A_NODE  something answered that is not a node's /health
  REFUSED     the connection was refused
  NO_ANSWER   no connection in time
  UNTRIED     the map names the road but gives this tool nothing it can try

A ROAD IS COUNTED ONLY ON A REPLY. An ACCEPT says a port is open, not that a node is there; a SILENT says less.
Both are reported and neither is counted.

WHAT THIS CANNOT SEE (rule 9): WHO answered -- a REPLY has the shape of a node's answer and is not signed, so
anything that imitates one counts (this measures reach, not identity); a ping; whether a relay in the middle is end to end unless a REPLY came through
it; any road that is not on the map; the other direction (B reaching A says nothing about A reaching B: merge both
machines' records); and whether two roads on the map are really two (two names over one cable count as two here).
One try each: a road that fails once in ten reads as up nine times in ten. Standard library only.  (public domain)
"""
import argparse
import datetime
import http.client
import json
import os
import re
import socket
import struct
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MAP = os.path.join(HERE, "ops", "route_census.local.json")
KINDS = ("REPLY", "SILENT", "LATE", "ACCEPT", "NOT_A_NODE", "REFUSED", "NO_ANSWER", "UNTRIED")
COUNTED = ("REPLY",)                       # the only kind that makes a road count
IPV4 = re.compile(r"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9.])")
NAME_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,31}$")


class MapError(Exception):
    pass


def load_map(path):
    """The host-local map. Raises MapError with a plain sentence; never returns a half-read map."""
    if not os.path.exists(path):
        raise MapError("no map at %s -- copy ops/route_census.example.json there and fill it in on this machine"
                       % os.path.basename(path))
    try:
        with open(path, encoding="utf-8") as fh:
            m = json.load(fh)
    except (OSError, ValueError) as e:
        raise MapError("the map does not load as JSON (%s)" % str(e)[:100])
    if not isinstance(m, dict) or not isinstance(m.get("targets"), dict) or not m["targets"]:
        raise MapError("the map names no targets")
    me = m.get("self")
    if not isinstance(me, str) or not NAME_OK.match(me):
        raise MapError("the map's 'self' must be this machine's letter or short name")
    for node, t in m["targets"].items():
        if not NAME_OK.match(str(node)) or IPV4.search(str(node)):
            raise MapError("a target's name must be a letter or short name, never an address")
        roads = t.get("roads") if isinstance(t, dict) else None
        if not isinstance(roads, dict) or not roads:
            raise MapError("target %s has no roads" % node)
        for road, r in roads.items():
            if not NAME_OK.match(str(road)) or IPV4.search(str(road)):
                raise MapError("a road's name must be a short name, never an address (target %s)" % node)
            if not isinstance(r, dict):
                raise MapError("road %s of %s is not an object" % (road, node))
    # A name that IS a host (Codex, 2026-12-05): {"targets": {"nas": {"roads": {"lan": {"host": "nas"}}}}} printed
    # the machine's name as its label, and the guard below never saw it because it only looks for hosts of four
    # characters or more. Labels are what the report prints, so no label may equal any host on the map.
    hosts = set()
    for t in m["targets"].values():
        for r in t["roads"].values():
            for k in ("host", "socks5"):
                v = r.get(k)
                if isinstance(v, str) and v.strip():
                    h = v.strip().rsplit(":", 1)[0] if k == "socks5" else v.strip()
                    hosts.add(h.lower())
                    hosts.add(h.lower().split(".")[0])
    labels = [me] + list(m["targets"]) + [road for t in m["targets"].values() for road in t["roads"]]
    for lab in labels:
        if str(lab).lower() in hosts:
            raise MapError("a name on the map (%r) is also a host on it; names are printed, so use a letter" % lab)
    return m


def secrets_of(m):
    """Every string in the map that must never appear in a report: hosts and proxies."""
    out = set()
    for t in m["targets"].values():
        for r in t["roads"].values():
            for k in ("host", "socks5"):
                v = r.get(k)
                if isinstance(v, str) and v.strip():
                    out.add(v.strip())
                    out.add(v.strip().rsplit(":", 1)[0])
    v = m.get("self_api")
    if isinstance(v, str) and v.strip():
        out.add(v.strip())
    return {s for s in out if s}


def _connect(host, port, timeout, socks5=None):
    """A connected socket to (host, port), directly or through a no-auth SOCKS5 proxy "host:port".
    Raises ConnectionRefusedError, socket.timeout or OSError."""
    if not socks5:
        return socket.create_connection((host, int(port)), timeout=timeout)
    ph, pp = socks5.rsplit(":", 1)
    s = socket.create_connection((ph, int(pp)), timeout=timeout)
    try:
        s.sendall(b"\x05\x01\x00")
        if _exact(s, 2) != b"\x05\x00":
            raise OSError("the proxy did not accept a no-auth SOCKS5 greeting")
        name = host.encode("idna")
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(name)]) + name + struct.pack(">H", int(port)))
        head = _exact(s, 4)
        if head[1] == 5:
            raise ConnectionRefusedError("refused, as told by the proxy")
        if head[1] != 0:
            raise OSError("the proxy could not reach it (code %d)" % head[1])
        _exact(s, {1: 4, 4: 16}.get(head[3]) or (_exact(s, 1)[0]))
        _exact(s, 2)
        return s
    except BaseException:
        s.close()
        raise


def _read_all(s, deadline, cap=1 << 20):
    """Everything the far side sends until it closes, `cap` bytes, or the DEADLINE -- whichever is first.
    -> (bytes, ran_out_of_time). A per-read timeout alone is not a bound: a far end that sends one byte just
    inside it, for ever, would hold this tool for ever. Never raises."""
    buf = b""
    while len(buf) < cap:
        left = deadline - time.perf_counter()
        if left <= 0:
            return buf, True
        try:
            s.settimeout(left)
            part = s.recv(65536)
        except (socket.timeout, TimeoutError):
            return buf, True
        except OSError:
            return buf, False
        if not part:
            return buf, False
        buf += part
    return buf[:cap], False


def _exact(s, n):
    buf = b""
    while len(buf) < n:
        part = s.recv(n - len(buf))
        if not part:
            raise OSError("the proxy closed the connection")
        buf += part
    return buf


BLOCK_FROM = 2 ** 62          # a valid index far past any chain: the reply is {"blocks": [], "height": N}. A node
#                               records an anomaly only for an index that is not an int in [0, 2**63-1]; this is one.


# The whole frame. NO "p2p_port": a node treats any frame carrying one as contact from that address and clears its
# heartbeat backoff for it (Codex, 2026-12-05: the first version sent "p2p_port": 0, a write on a live node).
# NO "nonce": a node stores every nonce it sees. NO "node_id": nothing reads it for this request.
BLOCK_FRAME = {"type": "BLOCK_REQUEST", "from_index": BLOCK_FROM}


def probe_block(road, timeout=8.0):
    """ONE block request to the node's PEER port, in the node's own wire format (covenant_unified_v8.py
    request_missing_blocks): one JSON object, then the write side is closed, then the reply is read. The hub's
    note, 2026-12-05: this is what answers through the towers' relays, where a /health request does not. It asks
    for no block (the index is past the chain) and sends nothing a node files (see BLOCK_FRAME). A node in crisis
    mode answers no peer frame at all, so it reads SILENT here."""
    host, p2p = road.get("host"), road.get("p2p_port")
    t0 = time.perf_counter()

    def out(result, **more):
        d = {"probe": "block", "result": result, "ms": round((time.perf_counter() - t0) * 1000, 1)}
        d.update(more)
        return d
    try:
        s = _connect(host.strip(), p2p, timeout, road.get("socks5"))
    except ConnectionRefusedError:
        return out("REFUSED")
    except OSError:
        return out("NO_ANSWER")
    try:
        s.settimeout(timeout)
        s.sendall(json.dumps(BLOCK_FRAME).encode())
        s.shutdown(socket.SHUT_WR)
        buf, late = _read_all(s, t0 + timeout)
    except OSError:
        return out("SILENT")
    finally:
        try:
            s.close()
        except OSError:
            pass
    if not buf:
        return out("SILENT")
    if late:                                   # it was still sending at the deadline: not an answer in time
        return out("LATE")
    try:
        d = json.loads(buf.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return out("NOT_A_NODE")
    h = d.get("height") if isinstance(d, dict) else None
    if not isinstance(h, int) or isinstance(h, bool) or h < 0 or not isinstance(d.get("blocks"), list):
        return out("NOT_A_NODE")       # h < 0: a node's height is the length of its chain (Codex, 2026-12-05)
    src = d.get("source_sha256")
    return out("REPLY", height=h, source=(src[:12] if isinstance(src, str) else None))


def _dechunk(body):
    """A chunked body -> its bytes, or None if it is not well formed. (A server should not chunk an HTTP/1.0
    reply; one that does is still read.)"""
    out, rest = b"", body
    for _ in range(4096):
        line, sep, rest = rest.partition(b"\r\n")
        try:
            n = int(line.split(b";")[0].strip() or b"x", 16)
        except ValueError:
            return None
        if not sep:
            return None
        if n == 0:
            return out
        out, rest = out + rest[:n], rest[n + 2:]
    return None


def probes(road, timeout=8.0):
    """Every try this tool can make on one road, ONE each: /health where the map gives an api_port, a block
    request where it gives a p2p_port (or a bare connect when the map says "port_only": true)."""
    host = road.get("host")
    api, p2p = road.get("api_port"), road.get("p2p_port")
    if not isinstance(host, str) or not host.strip() or not (api or p2p):
        return [{"probe": "none", "result": "UNTRIED", "ms": None}]
    got = []
    if api:
        got.append(probe(road, timeout))
    if p2p:
        got.append(probe(dict(road, api_port=None), timeout) if road.get("port_only") else probe_block(road, timeout))
    return got


def probe(road, timeout=8.0):
    """ONE /health try (or, with no api_port, one bare connect). -> {"probe", "result", "ms", ...}. Never raises
    for anything the far side does."""
    host = road.get("host")
    api, p2p = road.get("api_port"), road.get("p2p_port")
    if not isinstance(host, str) or not host.strip() or not (api or p2p):
        return {"probe": "none", "result": "UNTRIED", "ms": None}
    kind = "health" if api else "port"
    t0 = time.perf_counter()

    def out(result, **more):
        d = {"probe": kind, "result": result, "ms": round((time.perf_counter() - t0) * 1000, 1)}
        d.update(more)
        return d
    try:
        s = _connect(host.strip(), api or p2p, timeout, road.get("socks5"))
    except ConnectionRefusedError:
        return out("REFUSED")
    except (socket.timeout, TimeoutError):
        return out("NO_ANSWER")
    except OSError:
        return out("NO_ANSWER")
    if kind == "port":
        s.close()
        return out("ACCEPT")
    # A plain HTTP/1.0 request read by hand, so the whole exchange -- connect, ask, read -- has ONE deadline
    # (`timeout` from the start) and one size cap. http.client bounds each read, not the exchange.
    try:
        s.settimeout(timeout)
        s.sendall(b"GET /health HTTP/1.0\r\nHost: node\r\nUser-Agent: route-census\r\nAccept: application/json\r\n\r\n")
        raw, late = _read_all(s, t0 + timeout)
    except OSError:
        raw, late = b"", False
    finally:
        try:
            s.close()
        except OSError:
            pass
    if not raw:
        return out("SILENT")
    head, sep, body = raw.partition(b"\r\n\r\n")
    status_line = re.match(rb"HTTP/1\.[01] ([0-9]{3})", head)
    if late:
        return out("LATE")
    if not sep or not status_line:
        return out("NOT_A_NODE")
    status = int(status_line.group(1))
    if b"chunked" in head.lower():
        body = _dechunk(body)
    try:
        d = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError, AttributeError):
        return out("NOT_A_NODE")
    if status != 200 or not isinstance(d, dict) or not isinstance(d.get("chain_height"), int) \
            or isinstance(d.get("chain_height"), bool) or d["chain_height"] < 0 or not d.get("node_id"):
        return out("NOT_A_NODE")
    src = d.get("source_sha256")
    return out("REPLY", height=d["chain_height"], source=(src[:12] if isinstance(src, str) else None))


def unmapped_peers(m, timeout=4.0):
    """How many peers THIS machine's node knows whose address is on no road of the map. A count, never the
    addresses. None when there is no node to ask or it did not answer: unknown, not zero."""
    api = m.get("self_api")
    if not isinstance(api, str) or not api.strip():
        return None
    try:
        host, port = api.strip().rsplit(":", 1)
        conn = http.client.HTTPConnection(host, int(port), timeout=timeout)
        conn.request("GET", "/peers")
        d = json.loads(conn.getresponse().read(1 << 20).decode("utf-8"))
        conn.close()
        peers = d.get("peers") if isinstance(d, dict) else None
        if not isinstance(peers, dict):
            return None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    known = {str(r.get("host", "")).strip() for t in m["targets"].values() for r in t["roads"].values()}
    seen = set()
    for v in peers.values():
        if isinstance(v, (list, tuple)) and v:
            seen.add(str(v[0]))
    return len({a for a in seen if a not in known and a not in ("127.0.0.1", "localhost", "::1")})


def census(m, timeout=8.0, probes_fn=probes, now=None):
    rows = []
    for node in sorted(m["targets"]):
        for road in sorted(m["targets"][node]["roads"]):
            for r in probes_fn(m["targets"][node]["roads"][road], timeout):
                row = {"to": node, "road": road}
                row.update(r)
                rows.append(row)
    return {"kind": "route_census_v1", "from": m["self"],
            "at": (now or datetime.datetime.now(datetime.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tries_per_road": 1, "rows": rows, "summary": summarise(rows),
            "peers_not_on_map": unmapped_peers(m)}


def summarise(rows):
    """Per node: how many ROADS count (at least one REPLY on that road), and how many roads answered only in a
    way that does not count. UNIT: roads, not tries -- a road tried two ways is one road."""
    by_road = {}
    for r in rows:
        by_road.setdefault((r["to"], r["road"]), []).append(r["result"])
    per = {}
    for (node, _road), results in sorted(by_road.items()):
        s = per.setdefault(node, {"roads_on_map": 0, "counted": 0, "accept_only": 0, "silent": 0, "other": 0})
        s["roads_on_map"] += 1
        if any(x in COUNTED for x in results):
            s["counted"] += 1
        elif "ACCEPT" in results:
            s["accept_only"] += 1
        elif "SILENT" in results:
            s["silent"] += 1
        else:
            s["other"] += 1
    return per


def below(summary, need):
    return sorted(n for n, s in summary.items() if s["counted"] < need)


def leak_in(text, secrets):
    """The first thing in a report that must not be there, or None."""
    for s in sorted(secrets, key=len, reverse=True):
        # a short host ("nas", "d1") is matched as a whole word, so it is caught without every "a" tripping it
        if s and (s in text if len(s) >= 6 else re.search(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(s), text)):
            return "an address from the map"
    if IPV4.search(text):
        return "something shaped like an IPv4 address"
    return None


def render(rec, need=2):
    lines = ["route census from %s at %s  (one try per probe; a road counts only on a REPLY)" % (rec["from"], rec["at"]),
             "  %-10s %-22s %-7s %-11s %8s  %s" % ("to", "road", "probe", "result", "ms", "height")]
    for r in rec["rows"]:
        lines.append("  %-10s %-22s %-7s %-11s %8s  %s" % (
            r["to"], r["road"], r["probe"], r["result"], "-" if r.get("ms") is None else r["ms"],
            r.get("height", "") if r.get("height") is not None else ""))
    lines.append("")
    for node in sorted(rec["summary"]):
        s = rec["summary"][node]
        lines.append("  %-10s %d of %d road(s) counted%s%s" % (
            node, s["counted"], s["roads_on_map"],
            ("; %d accepted a connection only" % s["accept_only"]) if s["accept_only"] else "",
            ("; %d connected and said nothing" % s["silent"]) if s["silent"] else ""))
    few = below(rec["summary"], need)
    lines.append("")
    lines.append("  fewer than %d counted roads: %s" % (need, ", ".join(few) if few else "none"))
    u = rec.get("peers_not_on_map")
    lines.append("  peers this machine's node knows that the map does not name: %s"
                 % ("UNDETERMINED (no node asked, or it did not answer)" if u is None else u))
    lines.append("  not seen by this tool: pings, relays that are not end to end, roads off the map, the other direction")
    return "\n".join(lines)


def merge(records):
    """Several machines' records -> {"pairs": {from: {to: counted}}, "below": [...]}. A pair nobody measured is
    absent, not zero."""
    pairs = {}
    for rec in records:
        if not isinstance(rec, dict) or rec.get("kind") != "route_census_v1":
            raise MapError("a merged file is not a route_census_v1 record")
        summary = rec.get("summary")
        if not isinstance(summary, dict):
            raise MapError("a merged record has no summary")
        # Names in another machine's record are printed here: they get the same rule as the map's own.
        for name in [rec.get("from")] + list(summary):
            if not isinstance(name, str) or not NAME_OK.match(name) or IPV4.search(name):
                raise MapError("a merged record names a machine by something other than a letter or short name")
        row = pairs.setdefault(rec["from"], {})
        for node, s in summary.items():
            c = s.get("counted") if isinstance(s, dict) else None
            if not isinstance(c, int) or isinstance(c, bool) or c < 0:
                raise MapError("a merged record's count is not a number")
            row[node] = c
    return pairs


def render_merge(pairs, need=2):
    names = sorted(set(pairs) | {t for row in pairs.values() for t in row})
    lines = ["counted roads, by machine that measured (rows) and node reached (columns); '?' = nobody measured it",
             "  %-10s %s" % ("from \\ to", " ".join("%-8s" % n for n in names))]
    low = []
    for f in sorted(pairs):
        cells = []
        for t in names:
            v = "-" if t == f else pairs[f].get(t, "?")
            cells.append("%-8s" % v)
            if isinstance(v, int) and v < need:
                low.append("%s->%s (%d)" % (f, t, v))
        lines.append("  %-10s %s" % (f, " ".join(cells)))
    lines.append("")
    lines.append("  pairs with fewer than %d counted roads: %s" % (need, ", ".join(low) if low else "none measured"))
    unmeasured = [n for n in names if n not in pairs]
    if unmeasured:
        lines.append("  no record from: %s (their outgoing roads are unknown, not absent)" % ", ".join(unmeasured))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="read-only census of the roads between nodes")
    ap.add_argument("--map", default=DEFAULT_MAP)
    ap.add_argument("--json", metavar="FILE", help="also write the record here")
    ap.add_argument("--timeout", type=float, default=8.0)
    ap.add_argument("--require", type=int, default=0, metavar="N", help="exit 1 if any node has fewer than N counted roads")
    ap.add_argument("--merge", nargs="+", metavar="FILE")
    a = ap.parse_args(argv)
    try:
        if a.merge:
            recs = []
            for p in a.merge:
                with open(p, encoding="utf-8") as fh:
                    recs.append(json.load(fh))
            text = render_merge(merge(recs), a.require or 2)
            if leak_in(text, set()):
                print("REFUSED: the merged table would hold an address")
                return 2
            print(text)
            return 0
        m = load_map(a.map)
    except MapError as e:
        print("NOT MEASURED: %s" % e)
        return 2
    except (OSError, ValueError) as e:
        print("NOT MEASURED: %s" % str(e)[:160])
        return 2
    rec = census(m, a.timeout)
    need = a.require or 2
    text = render(rec, need)
    blob = json.dumps(rec, indent=1, sort_keys=True)
    why = leak_in(text + "\n" + blob, secrets_of(m))
    if why:
        print("REFUSED: the report would hold %s; nothing written" % why)
        return 2
    print(text)
    if a.json:
        with open(a.json, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(blob + "\n")
    if a.require and below(rec["summary"], a.require):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
