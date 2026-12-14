#!/usr/bin/env python3
"""RC1 -- tools/route_census.py keeps the KINDS of answer apart and counts a road only on a real reply (A529).

WHY. On 2026-12-05 five machines reported their roads by hand with three different probes (a ping, a port that
accepts, a real reply) and the summary blurred them; one tower's health requests connected and got nothing while
its node heard every peer. This suite builds each of those far ends on loopback and checks the census names each
for what it is. Nothing here leaves this machine: every server binds 127.0.0.1 on a port the OS picks.

Driven both ways by tools/rc1_mutate.py. Standard library only.  (public domain)
"""
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import route_census as RC  # noqa: E402

R = []
T = 1.0                                     # seconds; every far end here answers at once or never


def check(name, ok, detail=""):
    R.append(bool(ok))
    print("  %s  %s%s" % ("ok  " if ok else "FAIL", name, ("  -- %s" % (detail,)) if (detail != "" and not ok) else ""))


def serve(handler):
    """A listener on a free loopback port running handler(conn) per connection. -> port"""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(16)

    def loop():
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=handler, args=(c,), daemon=True).start()
    threading.Thread(target=loop, daemon=True).start()
    return srv.getsockname()[1]


def http_server(status, body, ctype="application/json"):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            if self.path == "/peers" and isinstance(body, dict) and "peers" in body:
                data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass
    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1]


def reserve_closed_port():
    """Keep a loopback port bound without listening until the suite tears down."""
    s = socket.socket()
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    s.bind(("127.0.0.1", 0))
    KEEP.append(s)
    return s.getsockname()[1]


KEEP = []                                   # reserved port and fixture connections held through the suite
SEEN = []                                   # block requests a node-like far end received


def silent(conn):
    KEEP.append(conn)
    try:
        conn.recv(4096)
    except OSError:
        pass


def block_node(height):
    def h(conn):
        buf = b""
        try:
            while True:
                part = conn.recv(65536)
                if not part:
                    break
                buf += part
            SEEN.append(buf)
            conn.sendall(json.dumps({"blocks": [], "height": height, "source_sha256": "f" * 64}).encode())
        except OSError:
            pass
        finally:
            conn.close()
    return h


def hangs_up(conn):
    try:
        while conn.recv(65536):
            pass
    except OSError:
        pass
    conn.close()


def trickle(conn):
    """One byte every 0.3 s, for ever: inside any per-read limit, and never finished."""
    KEEP.append(conn)
    try:
        conn.recv(4096)
        for _ in range(400):
            conn.sendall(b"x")
            time.sleep(0.3)
    except OSError:
        pass


def chunked(conn):
    try:
        conn.recv(4096)
        body = json.dumps({"node_id": "n1", "chain_height": 11}).encode()
        conn.sendall(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n" + ("%x" % len(body)).encode()
                     + b"\r\n" + body + b"\r\n0\r\n\r\n")
    except OSError:
        pass
    finally:
        conn.close()


def socks5(conn):
    """A minimal no-auth SOCKS5 CONNECT proxy, loopback only."""
    try:
        conn.recv(3)
        conn.sendall(b"\x05\x00")
        head = conn.recv(4)
        name = conn.recv(conn.recv(1)[0]).decode()
        port = struct.unpack(">H", conn.recv(2))[0]
        try:
            up = socket.create_connection((name, port), timeout=2)
        except ConnectionRefusedError:
            conn.sendall(b"\x05\x05\x00\x01" + b"\0" * 6)
            conn.close()
            return
        conn.sendall(b"\x05\x00\x00\x01" + b"\0" * 6)

        def pump(a, b):
            try:
                while True:
                    d = a.recv(65536)
                    if not d:
                        break
                    b.sendall(d)
                b.shutdown(socket.SHUT_WR)
            except OSError:
                pass
        threading.Thread(target=pump, args=(conn, up), daemon=True).start()
        pump(up, conn)
        _ = head
    except OSError:
        pass
    finally:
        try:
            conn.close()
        except OSError:
            pass


def main():
    node = {"node_id": "n1", "chain_height": 7, "source_sha256": "a" * 64}
    p_node = http_server(200, node)
    p_page = http_server(200, b"<html>hello</html>", "text/html")
    p_notnode = http_server(200, {"status": "ok"})
    p_boolh = http_server(200, {"node_id": "n1", "chain_height": True})
    p_500 = http_server(500, node)
    p_silent = serve(silent)
    p_closed = reserve_closed_port()
    p_block = serve(block_node(9))
    p_hang = serve(hangs_up)
    p_socks = serve(socks5)
    L = "127.0.0.1"

    def one(**road):
        return RC.probe(dict(road, host=L), T)["result"]

    # ---- 1. each kind of far end is named for what it is ----
    check("RC1.1 a node's /health is a REPLY, with its height", RC.probe({"host": L, "api_port": p_node}, T).get("height") == 7
          and one(api_port=p_node) == "REPLY")
    check("RC1.2 connected, asked, nothing came back: SILENT (tower F's case), never REPLY", one(api_port=p_silent) == "SILENT",
          one(api_port=p_silent))
    # Windows retries a refused loopback connect for about 2 s before saying so; under a 1 s limit the same port
    # reads NO_ANSWER (measured on the laptop, first run of this suite). Both are "no road"; the name needs the time.
    refused = RC.probe({"host": L, "api_port": p_closed}, 5.0)["result"]
    check("RC1.3 a closed port is REFUSED (given the few seconds Windows takes to say so)", refused == "REFUSED", refused)
    check("RC1.4 a web page that is not a node is NOT_A_NODE", one(api_port=p_page) == "NOT_A_NODE", one(api_port=p_page))
    check("RC1.5 JSON that is not a node's health is NOT_A_NODE", one(api_port=p_notnode) == "NOT_A_NODE")
    check("RC1.6 a height that is `true` is not a height: NOT_A_NODE", one(api_port=p_boolh) == "NOT_A_NODE")
    check("RC1.7 a node answering 500 is NOT_A_NODE", one(api_port=p_500) == "NOT_A_NODE", one(api_port=p_500))
    check("RC1.8 a bare port that accepts is ACCEPT and nothing more (the phone's case)",
          one(p2p_port=p_silent) == "ACCEPT", one(p2p_port=p_silent))
    check("RC1.9 a road the map gives no port for is UNTRIED", RC.probes({"host": L}, T)[0]["result"] == "UNTRIED")

    # ---- 2. the block request: the node's own wire format, answered by a node-like far end ----
    b = RC.probe_block({"host": L, "p2p_port": p_block}, T)
    check("RC1.10 a peer port answering a block request is a REPLY, with its height", b["result"] == "REPLY" and b.get("height") == 9, b)
    try:
        sent = json.loads(SEEN[-1].decode())
    except (IndexError, ValueError):
        sent = {}
    check("RC1.11 what was sent is the node's BLOCK_REQUEST with an index a node accepts without an anomaly",
          sent.get("type") == "BLOCK_REQUEST" and isinstance(sent.get("from_index"), int)
          and not isinstance(sent.get("from_index"), bool) and 0 <= sent.get("from_index", -1) <= 2 ** 63 - 1, sent)
    check("RC1.11b ...and it carries nothing a node files: no p2p_port (a node clears its backoff for a frame "
          "that has one), no nonce (a node stores each one), nothing but type and from_index",
          sorted(sent) == ["from_index", "type"], sorted(sent))
    check("RC1.12 a peer port that takes the request and hangs up without a word is SILENT",
          RC.probe_block({"host": L, "p2p_port": p_hang}, T)["result"] == "SILENT")
    check("RC1.13 a peer port that never answers is SILENT, never REPLY",
          RC.probe_block({"host": L, "p2p_port": p_silent}, T)["result"] == "SILENT")
    check("RC1.14 a closed peer port is REFUSED", RC.probe_block({"host": L, "p2p_port": p_closed}, 5.0)["result"] == "REFUSED")
    check("RC1.14b under a limit too short to hear the refusal it is NO_ANSWER or REFUSED, never anything that counts",
          RC.probe_block({"host": L, "p2p_port": p_closed}, 0.3)["result"] in ("NO_ANSWER", "REFUSED"))
    check("RC1.15 a web server on the peer port is NOT_A_NODE",
          RC.probe_block({"host": L, "p2p_port": p_page}, T)["result"] == "NOT_A_NODE")

    # ---- 2b. a far end cannot hold the tool, and an unfinished answer is not an answer ----
    p_trickle = serve(trickle)
    t0 = time.perf_counter()
    r_h = RC.probe({"host": L, "api_port": p_trickle}, T)["result"]
    r_b = RC.probe_block({"host": L, "p2p_port": p_trickle}, T)["result"]
    took = time.perf_counter() - t0
    # The first version of this check asked for NOT_A_NODE within 8 s; the limit was then 2 x timeout per probe.
    # Codex, 2026-12-05: --timeout must bound the WHOLE exchange, and "still sending" is its own kind (LATE).
    check("RC1.15b a far end that trickles one byte at a time for ever is cut off at the limit (two probes of 1 s "
          "each finish in under 3 s) and is LATE, never a REPLY", took < 3 and r_h == "LATE" and r_b == "LATE",
          (round(took, 1), r_h, r_b))

    def slow_node(conn):                                   # a true answer, delivered too slowly for the limit
        try:
            while conn.recv(65536):
                pass
            for part in (b'{"blocks":', b'[],', b'"height":', b'7}'):
                time.sleep(0.25)
                conn.sendall(part)
        except OSError:
            pass
        finally:
            conn.close()
    p_slow = serve(slow_node)
    t0 = time.perf_counter()
    r_s = RC.probe_block({"host": L, "p2p_port": p_slow}, 0.6)
    check("RC1.15d a true answer that takes longer than the limit is LATE and not counted; the same far end "
          "given time is a REPLY", r_s["result"] == "LATE" and time.perf_counter() - t0 < 1.5
          and RC.probe_block({"host": L, "p2p_port": p_slow}, 5.0)["result"] == "REPLY", r_s)

    def neg_block(conn):
        try:
            while conn.recv(65536):
                pass
            conn.sendall(b'{"blocks":[],"height":-1}')
        except OSError:
            pass
        finally:
            conn.close()
    check("RC1.15e a height below zero is not a node's height, on either door: NOT_A_NODE",
          RC.probe_block({"host": L, "p2p_port": serve(neg_block)}, T)["result"] == "NOT_A_NODE"
          and one(api_port=http_server(200, {"node_id": "n1", "chain_height": -1})) == "NOT_A_NODE")
    r_c = RC.probe({"host": L, "api_port": serve(chunked)}, T)
    check("RC1.15c a node that answers in chunks is still read: REPLY with its height",
          r_c["result"] == "REPLY" and r_c.get("height") == 11, r_c)

    # ---- 3. through a relay: only a REPLY from the node says the relay is end to end ----
    check("RC1.16 through a SOCKS5 relay a node's /health is a REPLY",
          RC.probe({"host": L, "api_port": p_node, "socks5": "%s:%d" % (L, p_socks)}, T)["result"] == "REPLY")
    r = RC.probe({"host": L, "api_port": p_closed, "socks5": "%s:%d" % (L, p_socks)}, T)["result"]
    check("RC1.17 a relay that is up in front of nothing is not a REPLY", r in ("REFUSED", "NO_ANSWER"), r)

    # ---- 4. the census: roads are counted, tries are not ----
    m = {"self": "T", "self_api": "%s:%d" % (L, http_server(200, {"peers": {
        "p1": [L, 1], "p2": ["node-x.invalid", 2], "p3": ["node-y.invalid", 3]}})),
        "targets": {
            "A": {"roads": {"road1": {"host": L, "api_port": p_node}, "road2": {"host": L, "p2p_port": p_block}}},
            "B": {"roads": {"road1": {"host": L, "api_port": p_node}, "road2": {"host": L, "api_port": p_silent}}},
            "F": {"roads": {"relay": {"host": L, "api_port": p_silent, "p2p_port": p_block}}},
            "D": {"roads": {"lan": {"host": L, "api_port": p_node, "p2p_port": p_block}}},
            "phone": {"roads": {"road1": {"host": L, "p2p_port": p_silent, "port_only": True},
                                "road2": {"host": L, "api_port": p_closed}}}}}
    rec = RC.census(m, T)
    s = rec["summary"]
    check("RC1.18 two roads that each REPLY count as 2", s["A"]["counted"] == 2 and s["A"]["roads_on_map"] == 2, s["A"])
    check("RC1.19 a REPLY and a SILENT count as 1, and the silent road is reported", s["B"]["counted"] == 1 and s["B"]["silent"] == 1, s["B"])
    check("RC1.20 one road tried two ways (health SILENT, block REPLY) is ONE counted road, not two and not none",
          s["F"]["counted"] == 1 and s["F"]["roads_on_map"] == 1 and len([r for r in rec["rows"] if r["to"] == "F"]) == 2, s["F"])
    check("RC1.20b one road that REPLIES two ways (health and block) is still ONE road: the unit is roads, not tries",
          s["D"]["counted"] == 1 and s["D"]["roads_on_map"] == 1, s["D"])
    check("RC1.21 an ACCEPT and a REFUSED count as 0; the accept is reported as accept-only",
          s["phone"]["counted"] == 0 and s["phone"]["accept_only"] == 1, s["phone"])
    check("RC1.22 the nodes with fewer than two counted roads are named: B, D, F, phone",
          RC.below(s, 2) == ["B", "D", "F", "phone"], RC.below(s, 2))
    check("RC1.23 peers the node knows that the map does not name are COUNTED (2), never listed",
          rec["peers_not_on_map"] == 2, rec["peers_not_on_map"])
    check("RC1.24 with no node to ask, that count is None (unknown), not 0",
          RC.unmapped_peers(dict(m, self_api=None)) is None and "UNDETERMINED" in RC.render(dict(rec, peers_not_on_map=None)))

    # ---- 5. the report holds no address ----
    text = RC.render(rec) + "\n" + json.dumps(rec)
    check("RC1.25 the table and the record hold no address from the map and nothing shaped like one",
          RC.leak_in(text, RC.secrets_of(m)) is None and L not in text, RC.leak_in(text, RC.secrets_of(m)))
    check("RC1.26 a planted address is caught, by value and by shape",
          RC.leak_in("to A via " + L, set()) and RC.leak_in("via node-x.invalid", {"node-x.invalid"})
          and RC.leak_in("height 192 in 22.5 ms", {"node-x.invalid"}) is None)
    d = tempfile.mkdtemp(prefix="rc1_")
    bad = dict(m, targets={"A": {"roads": {"10.0.0.9": {"host": L, "api_port": p_node}}}})
    nas = {"self": "T", "targets": {"nas": {"roads": {"lan": {"host": "nas"}}}}}
    nas2 = {"self": "T", "targets": {"D": {"roads": {"box7": {"host": "box7.lan.example", "api_port": 1}}}}}
    check("RC1.26b a short host name in a report is caught as a whole word, and a letter inside other words is not",
          RC.leak_in("to nas by lan", {"nas"}) is not None and RC.leak_in("to D by lan: nasal", {"nas"}) is None)
    for name, mm, want in (("an address used as a road's name", bad, "never an address"),
                           ("a target named by its own host name", nas, "also a host"),
                           ("a road named by its host's first label", nas2, "also a host"),
                           ("no targets", dict(m, targets={}), "no targets"),
                           ("no self", {"targets": m["targets"]}, "'self'")):
        path = os.path.join(d, "m.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(mm, fh)
        try:
            RC.load_map(path)
            said = "(loaded)"
        except RC.MapError as e:
            said = str(e)
        check("RC1.27 a map with %s is refused in words" % name, want in said, said)

    # ---- 6. the command line: never a crash, never an empty table that reads as fine ----
    tool = os.path.join(HERE, "tools", "route_census.py")
    r0 = subprocess.run([sys.executable, tool, "--map", os.path.join(d, "absent.json")], capture_output=True, text=True)
    check("RC1.28 with no map: exit 2, NOT MEASURED, no traceback, no table",
          r0.returncode == 2 and "NOT MEASURED" in r0.stdout and "Traceback" not in r0.stderr and "counted" not in r0.stdout,
          (r0.returncode, r0.stdout[-200:], r0.stderr[-200:]))
    mp, out = os.path.join(d, "map.json"), os.path.join(d, "t.json")
    with open(mp, "w", encoding="utf-8") as fh:
        json.dump(m, fh)
    r1 = subprocess.run([sys.executable, tool, "--map", mp, "--timeout", str(T), "--json", out, "--require", "2"],
                        capture_output=True, text=True)
    saved = open(out, encoding="utf-8").read() if os.path.exists(out) else ""
    check("RC1.29 --require 2 exits 1 when a node has fewer, prints the table, and the saved record holds no address",
          r1.returncode == 1 and "fewer than 2 counted roads: B, D, F, phone" in r1.stdout and L not in r1.stdout
          and L not in saved and '"kind": "route_census_v1"' in saved, (r1.returncode, r1.stdout[-300:], r1.stderr[-200:]))
    only_a = dict(m, targets={"A": m["targets"]["A"]})
    with open(mp, "w", encoding="utf-8") as fh:
        json.dump(only_a, fh)
    r2 = subprocess.run([sys.executable, tool, "--map", mp, "--timeout", str(T), "--require", "2"], capture_output=True, text=True)
    check("RC1.30 ...and exits 0 when every node has two", r2.returncode == 0 and "fewer than 2 counted roads: none" in r2.stdout,
          (r2.returncode, r2.stdout[-200:]))

    # ---- 7. merging machines' records: a pair nobody measured is unknown, not zero ----
    other = {"kind": "route_census_v1", "from": "A", "at": "x", "rows": [],
             "summary": {"T": {"roads_on_map": 1, "counted": 1, "accept_only": 0, "silent": 0, "other": 0}}}
    pairs = RC.merge([rec, other])
    table = RC.render_merge(pairs, 2)
    check("RC1.31 the merged table holds both directions, and each is its own measurement",
          pairs["T"]["A"] == 2 and pairs["A"]["T"] == 1 and "A->T (1)" in table, table)
    check("RC1.32 a pair nobody measured is '?', and a machine with no record is named as unknown, not absent",
          # the row for A, not the legend above it (the first version read the "?" in the legend: found by
          # tools/rc1_mutate.py, where a pair nobody measured read as 0 and this check stayed green)
          [ln for ln in table.splitlines() if ln.startswith("  A ")][0].count("?") == 4 and "A->B" not in table
          and "no record from: B, D, F, phone" in table, table)
    try:
        # a record that is whole in every other way: found by tools/rc1_mutate.py, where the bare {"kind": ...}
        # this used was refused for having no summary, and the check on `kind` itself could be removed unnoticed
        RC.merge([dict(other, kind="something else")])
        refused = False
    except RC.MapError:
        refused = True
    check("RC1.33 a file that is not a census record is refused, not merged", refused)
    named = []
    for bad_name in ("10.1.2.3", "node-d.lan.example", ""):
        try:
            RC.merge([dict(other, summary={bad_name: other["summary"]["T"]})])
            named.append("merged %r" % bad_name)
        except RC.MapError:
            pass
    check("RC1.34 a merged record that names a machine by an address or host name is refused", named == [], named)

    for c in KEEP:
        try:
            c.close()
        except OSError:
            pass
    print("\nRC1: %d/%d passed" % (sum(R), len(R)))
    return 0 if all(R) else 1


if __name__ == "__main__":
    sys.exit(main())
