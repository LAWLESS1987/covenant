"""covenant_roads.py, driven both ways on loopback (A661, 2027-01-02).

Real sockets, a made-up world: fake private networks with a fake member list (a small program standing in for the
tailscale client), a fake SOCKS door each, fake nodes and a fake node API. No live node, no real network, no operator
key. The last class puts two things beside the real core: what its P2P handler does with our questions, and whether it
accepts our signature (with a throwaway key).

    python test_roads_finder.py
"""
import contextlib
import http.server
import io
import json
import os
import random
import re
import shutil
import socket
import socketserver
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch

import covenant_roads as R
import test_3node_config as N3

HERE = os.path.dirname(os.path.abspath(__file__))
PACE = R.POSTS, R.WINDOW_S                              # as shipped; the made-up world below shortens the wait


def addr(n):
    return ".".join(("100", "64", "0", str(n)))         # assembled, so that no such address stands in this file


def chain_of(n, tag="ours"):
    return [{"index": i, "hash": "%s-%d" % (tag, i), "transactions": []} for i in range(n)]


class Server(socketserver.ThreadingTCPServer):
    daemon_threads, allow_reuse_address, request_queue_size = True, False, 64

    def __init__(self, handle, port=0):
        self.todo = handle
        super().__init__(("127.0.0.1", port), None)
        self.port = self.server_address[1]
        threading.Thread(target=self.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def finish_request(self, request, client_address):
        with contextlib.suppress(OSError, ValueError):      # ValueError: closed again before it asked anything
            self.todo(request)

    def stop(self):
        self.shutdown()
        self.server_close()


def read_all(s):
    s.settimeout(10)
    return b"".join(iter(lambda: s.recv(65536), b""))


class Node:
    """Answers BLOCK_REQUEST the way covenant_unified_v8.P2PNode does, or says `raw` whatever it is asked."""

    def __init__(self, blocks, raw=None):
        self.blocks, self.raw, self.nonces, self.asked = blocks, raw, set(), []
        self.server = Server(self.answer)
        self.port = self.server.port

    def answer(self, s):
        msg = json.loads(read_all(s))
        self.asked.append(msg)
        if self.raw is not None:
            return self.raw(s) if callable(self.raw) else s.sendall(self.raw)
        if msg.get("nonce"):
            if msg["nonce"] in self.nonces:
                return
            self.nonces.add(msg["nonce"])
        start = msg["from_index"]
        s.sendall(json.dumps({"blocks": self.blocks[start:start + 64], "height": len(self.blocks), "v": "8.99",
                              "src": "abcdef123456"}).encode())


class Door:
    """A SOCKS5 door. `to` maps (address, port) to a local port; what it does not know is refused."""

    def __init__(self, to):
        self.to, self.seen = to, []
        self.server = Server(self.serve)
        self.port = self.server.port

    def serve(self, s):
        R._exactly(s, 3)
        s.sendall(b"\x05\x00")
        q = R._exactly(s, 10)
        at = (socket.inet_ntoa(q[4:8]), int.from_bytes(q[8:], "big"))
        self.seen.append(at)
        if at not in self.to:
            return s.sendall(b"\x05\x05\x00\x01" + b"\0" * 6)
        with socket.create_connection(("127.0.0.1", self.to[at]), timeout=5) as up:
            s.sendall(b"\x05\x00\x00\x03\x04name\x00\x01")      # a name as the bound address: a longer answer than usual
            R.relay(s, up, 10)


class Api:
    """The node's HTTP side: a peer table, and for each POST whether the private files named the peer already."""

    def __init__(self, world):
        self.peers, self.posts, self.status = {"old": ["127.0.0.1", 9]}, [], 200
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def send(self, code, body):
                raw = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                self.send(200, {"peers": outer.peers})

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                outer.raw, outer.headers = raw, dict(self.headers)
                d = json.loads(raw)
                entry = "%s:%d" % (d["host"], d["port"])
                outer.posts.append((time.monotonic(), entry, all(
                    entry in world.text(f) for f in ("local_peers.txt", "local_relays.txt"))))
                if outer.status == 200:
                    outer.peers[d["peer_id"]] = [d["host"], d["port"]]
                self.send(outer.status, {})

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def post(self, node, ports):
        """Stands in for covenant_roads.tell, without a signature."""
        done = {}
        for p in ports:
            c = R.http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            c.request("POST", "/peers", json.dumps({"peer_id": "peer_127.0.0.1_%d" % p, "host": "127.0.0.1", "port": p}))
            done[p] = c.getresponse().status
            c.close()
            if done[p] != 200:
                break
        return done

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


PERSON = "# a person's own list\n127.0.0.1:15082  a relay made by hand\n"


class World(unittest.TestCase):
    """One machine with two nodes of its own (a feeds the roads, b is only there), on two networks."""
    real_client = False

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="roads_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        for name, value in (("DIAL_S", 3), ("ASK_S", 1.5), ("WINDOW_S", 0.3)):
            p = patch.object(R, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.finders = []
        self.addCleanup(lambda: [r.close() for f in self.finders for r in list(f.roads.values())])
        self.a, self.b = self.node(chain_of(10)), self.node(chain_of(10))
        self.doors = {n: self.keep(Door({})) for n in ("net1", "net2")}
        self.api = Api(self)
        self.addCleanup(self.api.stop)
        p = patch.object(R, "tell", lambda node, ports: self.api.post(node, ports))
        p.start()
        self.addCleanup(p.stop)
        self.tool = self.path("client.py")
        with open(self.tool, "w", encoding="utf-8") as fh:
            fh.write("import sys\nprint(open(sys.argv[1][9:], encoding='utf-8').read())\n")
        if not self.real_client:                            # the same answer without starting a program each time
            p = patch.object(R.subprocess, "run", lambda cmd, **k: types.SimpleNamespace(
                stdout=self.text(os.path.basename(cmd[3][9:]))))
            p.start()
            self.addCleanup(p.stop)
        self.members = {"net1": [], "net2": []}
        self.low = random.randrange(20000, 29000, 50)
        self.raw = {"tailscale": [sys.executable, "-I", self.tool], "p2p_ports": [5001],
                    "networks": [{"name": n, "socket": self.path(n + ".json"), "socks": d.port}
                                 for n, d in self.doors.items()],
                    "listen_range": [self.low, self.low + 49], "own_p2p_ports": [self.b.port],
                    "nodes": [{"name": "A", "api": self.api.port, "p2p": self.a.port, "key": "none",
                               "peer_file": self.path("local_peers.txt")}],
                    "relay_file": self.path("local_relays.txt")}
        self.write("local_peers.txt", addr(77) + ":5081,127.0.0.1:15082")
        self.write("local_relays.txt", PERSON)

    # -- small tools
    def path(self, name):
        return os.path.join(self.dir, name)

    def text(self, name):
        with open(self.path(name), encoding="utf-8") as fh:
            return fh.read()

    def raw_bytes(self, name):
        with open(self.path(name), "rb") as fh:
            return fh.read()

    def write(self, name, text):
        with open(self.path(name), "w", encoding="utf-8", newline="") as fh:
            fh.write(text)

    def keep(self, thing):
        self.addCleanup(thing.server.stop)
        return thing

    def node(self, blocks, raw=None):
        return self.keep(Node(blocks, raw))

    def join(self, net, n, name, node, port=5001, **more):
        """Machine `name` is on `net` with address n; its `port` leads to `node` (a Node, a port, or None = refused)."""
        if not any(m["ID"] == "id%d" % n for m in self.members[net]):
            self.members[net].append(dict({"ID": "id%d" % n, "HostName": name, "DNSName": name + "." + net + ".test.",
                                           "TailscaleIPs": ["fd7a::1", addr(n)], "Online": True}, **more))
        if node is not None:
            self.doors[net].to[(addr(n), port)] = getattr(node, "port", node)

    def config(self, **more):
        self.write("roads.json", json.dumps(dict(self.raw, **more)))
        for net, members in self.members.items():
            self.write(net + ".json", json.dumps({
                "BackendState": "Running", "Self": {"TailscaleIPs": [addr(1)]},
                "CurrentTailnet": {"MagicDNSSuffix": net + ".test"}, "Peer": {str(i): m for i, m in enumerate(members)}}))
        cfg, why = R.load_config(self.path("roads.json"))
        self.assertIsNotNone(cfg, why)
        return cfg

    def finder(self, dry=False, **more):
        f = R.Finder(self.config(**more), self.path("roads_state.json"), dry)
        self.finders.append(f)
        return f

    def through(self, listen, msg=None):
        with socket.create_connection(("127.0.0.1", listen), timeout=5) as s:
            s.sendall(json.dumps(msg or {"type": "BLOCK_REQUEST", "from_index": 0}).encode())
            s.shutdown(socket.SHUT_WR)
            return read_all(s)

    def only(self, f):
        self.assertEqual(len(f.roads), 1)
        return next(iter(f.roads.values()))

    def entries(self):
        return self.text("local_peers.txt").strip().split(",")


class Config(World):
    def test_no_file_does_nothing(self):
        before = sorted(os.listdir(self.dir))
        with patch.object(R, "Finder", side_effect=AssertionError("it started")), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(R.main(["--config", self.path("roads.json")]), 0)
        self.assertIn("nothing to do", said.getvalue())
        self.assertEqual(sorted(os.listdir(self.dir)), before)

    def test_the_example_is_refused_until_it_is_filled_in(self):
        example = os.path.join(HERE, "ops", "roads.example.json")
        cfg, why = R.load_config(example)
        self.assertIsNone(cfg)
        self.assertIn("not filled in", why)
        with open(example, encoding="utf-8") as fh:
            text = fh.read()
        raw = json.loads(text)
        for n in raw["networks"]:
            n["socket"] = "x"
        for n in raw["nodes"]:
            n["key"] = "x"
        self.write("filled.json", json.dumps(raw))
        cfg, why = R.load_config(self.path("filled.json"))
        self.assertIsNotNone(cfg, why)

    def test_odd_values_are_refused(self):
        self.config()
        for bad in ({"networks": []}, {"p2p_ports": ["5001"]}, {"p2p_ports": [True]}, {"listen_range": [80, 90]},
                    {"nodes": []}, {"networks": [dict(self.raw["networks"][0])] * 2},
                    {"networks": [{"name": "x", "socket": ""}]}):
            self.write("bad.json", json.dumps(dict(self.raw, **bad)))
            cfg, why = R.load_config(self.path("bad.json"))
            self.assertIsNone(cfg, bad)
            self.assertTrue(why)

    def test_a_road_never_gets_a_port_of_our_own_nodes(self):
        low = self.low
        cfg = self.config(own_p2p_ports=[low + 1], listen_range=[low, low + 20])
        self.assertFalse({low, low + 1, low + 11} & set(cfg["listen"]))
        self.assertIn(low + 2, cfg["listen"])

    def test_once_needs_dry(self):
        for args in (["--once"], ["--dry"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                R.main(args)

    def test_a_second_copy_stops(self):
        self.config()
        lock = R.covenant_oslock.acquire(self.path("roads.lock"))
        try:
            with patch.object(R, "Finder", side_effect=AssertionError("it started")), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(R.main(["--config", self.path("roads.json")]), 1)
        finally:
            R.covenant_oslock.release(lock)


class Members(World):
    real_client = True

    def test_only_members_of_a_listed_network_are_ever_asked(self):
        far = self.node(chain_of(10))
        self.join("net1", 11, "tower", far)
        self.join("net1", 12, "shared", far, ShareeNode=True)
        self.join("net1", 13, "hired", far, DNSName="exit.elsewhere.test.")
        self.join("net1", 14, "asleep", far, Online=False)
        self.join("net1", 15, "outside", far, TailscaleIPs=["127.0.0.1", "8.8.8.8", 1681915904])
        f = self.finder()
        f.round()
        self.assertEqual({a for a, _ in self.doors["net1"].seen}, {addr(11)})
        self.assertEqual(self.doors["net2"].seen, [])
        self.assertEqual(self.only(f).host, addr(11))

    def test_a_name_cannot_write_a_line_of_its_own(self):
        self.join("net1", 11, "x\n127.0.0.1:9999  y, z", self.node(chain_of(10)), DNSName="")
        f = self.finder()
        report = "\n".join(f.round())
        entry = "127.0.0.1:%d" % self.only(f).listen
        lines = self.text("local_relays.txt").splitlines()
        self.assertEqual(lines[:2], PERSON.splitlines())
        self.assertEqual([ln.split()[0] for ln in lines[2:]], [entry])
        self.assertEqual(self.entries(), [addr(77) + ":5081", "127.0.0.1:15082", entry])
        self.assertNotIn("\n127.0.0.1:9999", report)

    def test_a_client_that_gives_no_list_leaves_open_roads_alone(self):
        self.join("net1", 11, "tower", self.node(chain_of(10)))
        f = self.finder()
        f.round()
        for junk in ("", "[]", '{"BackendState": "Stopped"}'):
            self.write("net1.json", junk)
            out = "\n".join(f.round())
            self.assertIn("network net1:", out)
            self.assertEqual(len(f.roads), 1)
            self.assertEqual(next(iter(f.known.values()))["fails"], 0)


class Proof(World):
    def verdict(self, node):
        chain = R.Chain(self.a.port)
        connect = lambda: socket.create_connection(("127.0.0.1", node.port), timeout=3)    # noqa: E731
        try:
            return R.prove(connect, chain)
        except (OSError, R.NoRoad) as e:
            return R.why_not(e)

    def test_our_chain_passes_at_any_height(self):
        for n in (1, 4, 10, 11, 200):
            self.assertEqual(self.verdict(self.node(chain_of(n)))["height"], n)

    def test_another_chain_does_not(self):
        late = chain_of(8) + chain_of(12, "other")[8:]                  # the same start, split after block 7
        for blocks in (chain_of(10, "other"), chain_of(1, "other"), late):
            self.assertEqual(self.verdict(self.node(blocks)), "another chain")

    def test_rubbish_does_not(self):
        ok = {"index": 9, "hash": "ours-9"}
        for raw in (b"HTTP/1.1 400 Bad Request\r\n\r\n", b"{}", b"[]", b"[" * 100000, b'{"blocks": {}}',
                    b'{"blocks": [1], "height": 10}', b'{"blocks": [], "height": true}', b'{"blocks": [], "height": 99}',
                    b'{"blocks": [], "height": -3}', b'{"blocks": []}',
                    json.dumps({"blocks": [dict(ok, index=8)], "height": 10}).encode(),
                    json.dumps({"blocks": [dict(ok, hash=None)], "height": 10}).encode()):
            self.assertEqual(self.verdict(self.node([], raw)), "the answer is not a node's", raw[:40])

    def test_silence_slowness_and_floods_do_not(self):
        self.assertEqual(self.verdict(self.node([], b"")), "closed without an answer")

        def drip(s):
            for _ in range(60):
                s.sendall(b" ")
                time.sleep(0.1)
        began = time.monotonic()
        self.assertEqual(self.verdict(self.node([], drip)), "no answer in time")
        self.assertLess(time.monotonic() - began, 4)
        with patch.object(R, "MAX_REPLY", 100000):
            self.assertEqual(self.verdict(self.node([], b" " * 300000)), "the answer is too long")

    def test_the_question_carries_nothing_a_node_acts_on(self):
        far = self.node(chain_of(10))
        self.verdict(far)
        self.assertEqual({k for m in far.asked for k in m}, {"type", "from_index", "node_id"})

    def test_no_road_for_any_of_them(self):
        self.join("net1", 11, "good", self.node(chain_of(10)))
        self.join("net1", 12, "fork", self.node(chain_of(10, "other")))
        self.join("net1", 13, "mute", self.node([], b""))
        self.join("net1", 14, "shut", None)
        f = self.finder()
        out = "\n".join(f.round())
        self.assertEqual(self.only(f).host, addr(11))
        for name, why in (("fork", "another chain"), ("mute", "closed without an answer"), ("shut", "refused")):
            self.assertIn("no road: %s over net1, port 5001: %s" % (name, why), out)

    def test_a_road_back_to_our_own_node_is_left_out(self):
        self.join("net1", 11, "tower", self.b)              # the far machine passes this port on to our own node b
        self.join("net1", 12, "other", self.node(chain_of(10)))
        f = self.finder()
        self.assertIn("tower port 5001 over net1: it leads back to this machine", "\n".join(f.round()))
        self.assertEqual(self.only(f).host, addr(12))
        asked = len(self.b.nonces)
        f.round()
        self.assertEqual(len(self.b.nonces), asked)         # not asked again every ten minutes


class Roads(World):
    def one_road(self, **more):
        self.far = self.node(chain_of(10))
        self.join("net1", 11, "tower", self.far)
        f = self.finder(**more)
        f.round()
        return f, self.only(f)

    def test_it_carries_and_listens_on_loopback_only(self):
        f, road = self.one_road()
        self.assertEqual(json.loads(self.through(road.listen))["blocks"][0]["hash"], "ours-0")
        self.assertEqual(self.far.asked[-1], {"type": "BLOCK_REQUEST", "from_index": 0})
        self.assertEqual(road.srv.getsockname()[0], "127.0.0.1")

    def test_a_real_adapter_needs_no_door(self):
        self.far = self.node(chain_of(10))
        self.join("net1", 11, "tower", None)
        real, asked = socket.create_connection, []

        def straight(at, timeout=None):
            asked.append(at)
            return real(("127.0.0.1", self.far.port) if at == (addr(11), 5001) else at, timeout=timeout)
        nets = [dict(self.raw["networks"][0], socks=None)]
        with patch.object(R.socket, "create_connection", straight):
            f = self.finder(networks=nets)
            f.round()
            self.assertIn(b"ours-0", self.through(self.only(f).listen))
        self.assertIn((addr(11), 5001), asked)
        self.assertEqual(self.doors["net1"].seen, [])

    def test_the_port_is_ours_alone(self):
        f, road = self.one_road()
        with self.assertRaises(OSError):
            R.Road(road.net, road.host, road.port, road.listen)
        s = socket.socket()
        self.addCleanup(s.close)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)        # on Windows this would share an open port
        with self.assertRaises(OSError):
            s.bind(("127.0.0.1", road.listen))

    def test_connections_are_capped_and_idle_ones_closed(self):
        with patch.object(R, "MAX_OPEN", 3), patch.object(R, "IDLE_S", 1.0):
            f, road = self.one_road()
            held = [socket.create_connection(("127.0.0.1", road.listen), timeout=5) for _ in range(3)]
            for s in held:
                self.addCleanup(s.close)
            time.sleep(0.3)
            with self.assertRaises((OSError, ValueError)):             # one too many is closed at once, unanswered
                json.loads(self.through(road.listen))
            began = time.monotonic()
            self.assertEqual(held[0].recv(1), b"")
            self.assertLess(time.monotonic() - began, 3)
            time.sleep(0.3)
            self.assertIn(b"ours-0", self.through(road.listen))        # and the room is free again

    def test_the_port_stays_after_a_restart(self):
        self.join("net2", 21, "second", self.node(chain_of(10)))
        self.far = self.node(chain_of(10))
        self.join("net1", 11, "tower", self.far)
        f = self.finder()
        f.round()
        was = {k: r.listen for k, r in f.roads.items()}
        self.assertEqual(len(was), 2)
        for r in f.roads.values():
            r.close()
        posts = len(self.api.posts)
        g = self.finder()
        g.round()
        self.assertEqual({k: r.listen for k, r in g.roads.items()}, was)
        self.assertEqual(len(self.api.posts), posts)        # the node holds them already

    def test_dropped_after_three_failures_and_back_on_the_same_port(self):
        f, road = self.one_road()
        listen, entry = road.listen, "127.0.0.1:%d" % road.listen
        self.doors["net1"].to.clear()
        f.round()
        f.round()
        self.assertEqual(len(f.roads), 1)                   # two are not enough
        self.doors["net1"].to[(addr(11), 5001)] = self.far.port
        f.round()                                           # one good check starts the count again
        self.doors["net1"].to.clear()
        f.round()
        f.round()
        self.assertEqual(len(f.roads), 1)
        f.round()
        self.assertEqual(f.roads, {})
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", listen), timeout=3)
        self.assertIn(entry, self.entries())                # the node still holds it: taken out now, the watchdog alerts
        self.assertIn("(down now)", self.text("local_relays.txt"))
        self.doors["net1"].to[(addr(11), 5001)] = self.far.port
        f.round()
        self.assertEqual(self.only(f).listen, listen)
        self.assertNotIn("(down now)", self.text("local_relays.txt"))
        self.assertEqual(len(self.api.posts), 1)

    def test_a_dropped_entry_goes_when_the_node_lets_go_and_no_other_does(self):
        f, road = self.one_road()
        entry = "127.0.0.1:%d" % road.listen
        self.write("local_peers.txt", self.text("local_peers.txt").strip() + ",added-later:5001\n")
        self.write("local_relays.txt", self.text("local_relays.txt") + "127.0.0.1:1234  a person again\n")
        self.doors["net1"].to.clear()
        for _ in range(3):
            f.round()
        self.assertIn(entry, self.entries())
        self.api.peers.clear()
        f.round()
        self.assertEqual(self.entries(), [addr(77) + ":5081", "127.0.0.1:15082", "added-later:5001"])
        self.assertEqual(self.text("local_relays.txt"), PERSON + "127.0.0.1:1234  a person again\n")

    def test_off_the_network_is_closed_at_once(self):
        f, road = self.one_road()
        c = socket.create_connection(("127.0.0.1", road.listen), timeout=5)
        self.addCleanup(c.close)
        time.sleep(0.3)
        self.members["net1"].clear()
        self.config()
        f.round()
        self.assertEqual(f.roads, {})
        with contextlib.suppress(ConnectionError):
            self.assertEqual(c.recv(1), b"")                # a connection that was open is cut too

    def test_our_own_node_down_means_nobody_is_judged(self):
        f, road = self.one_road()
        with patch.object(R, "Chain", side_effect=ConnectionRefusedError()):
            for _ in range(4):
                out = "\n".join(f.round())
        self.assertIn("nothing is judged", out)
        self.assertEqual(len(f.roads), 1)

    def test_at_most_four_roads_to_one_port_and_every_port_gets_one_first(self):
        far = self.node(chain_of(10))
        for n in range(11, 17):
            self.join("net1", n, "tower", far)              # six ways to one machine
        self.join("net2", 30, "late", far)
        f = self.finder()
        out = "\n".join(f.round())
        names = [r["machine"] for r in f.known.values()]
        self.assertEqual((names.count("tower"), names.count("late")), (4, 1))
        self.assertIn("4 roads there already", out)
        with patch.object(R, "MAX_ROADS", 2):
            os.replace(self.path("roads_state.json"), self.path("aside.json"))
            g = self.finder(listen_range=[self.low + 50, self.low + 99])
            g.round()
        self.assertEqual(sorted(r["machine"] for r in g.known.values()), ["late", "tower"])

    def test_at_most_32_and_a_road_long_down_gives_up_its_port(self):
        far, ports = self.node(chain_of(10)), list(range(6001, 6035))
        for p in ports:
            self.join("net1", 11, "tower", far, port=p)
        with patch.object(R, "WINDOW_S", 0):
            f = self.finder(p2p_ports=ports)
            out = "\n".join(f.round())
            self.assertEqual(len(f.roads), 32)
            self.assertIn("no loopback port left", out)
            left = [p for p in ports if p not in {r.port for r in f.roads.values()}]
            gone = f.roads["net1|id11|6003"].listen
            del self.doors["net1"].to[(addr(11), 6003)]
            posts = len(self.api.posts)
            for _ in range(3):
                f.round()
            self.assertEqual(len(f.roads), 32)
            taken_over = [r for r in f.roads.values() if r.listen == gone]
            self.assertEqual([r.port in left for r in taken_over], [True])
            self.assertEqual(len(self.api.posts), posts)    # the node held that port already
            self.assertEqual(len(self.entries()), 2 + 32)


class Files(World):
    def setUp(self):
        super().setUp()
        self.join("net1", 11, "tower", self.node(chain_of(10)))

    def test_what_a_person_wrote_stays_and_a_copy_is_kept(self):
        peers = self.text("local_peers.txt")
        f = self.finder()
        f.round()
        entry = "127.0.0.1:%d" % self.only(f).listen
        self.assertEqual(self.text("local_peers.txt"), peers + "," + entry + "\n")
        self.assertTrue(self.text("local_relays.txt").startswith(PERSON + entry + "  tower port 5001 over net1 "))
        for name, was in (("local_peers.txt", peers), ("local_relays.txt", PERSON)):
            self.assertEqual(self.text(name + ".before-roads"), was)
            self.assertEqual(self.text(name + ".prev-roads"), was)
        self.assertEqual([p for _, p, named in self.api.posts if named], [entry])
        # and the two readers of these files take them: N2's relay list, and the watchdog's one-line grammar
        self.assertEqual(N3.local_relays(self.path("local_relays.txt")), {"127.0.0.1:15082", entry})
        self.assertRegex(self.text("local_peers.txt").strip(), r"^[\w.\-]+:\d+(,[\w.\-]+:\d+)*$")

    def test_the_files_come_before_the_node_hears_of_it(self):
        f = self.finder()
        f.round()
        self.assertEqual([named for _, _, named in self.api.posts], [True])

    def test_a_port_a_person_has_named_is_not_taken(self):
        self.write("local_relays.txt", PERSON + "127.0.0.1:%d  mine\n" % self.low)
        f = self.finder()
        f.round()
        self.assertNotEqual(self.only(f).listen, self.low)

    def test_files_that_cannot_be_understood_are_left_and_the_node_is_not_told(self):
        for name, text in (("local_peers.txt", "a:1\nb:2\n"), ("local_peers.txt", "no port here"),
                           ("local_relays.txt", b"\xff\xfe\x00")):
            with self.subTest(name=name, text=text):
                keep = {n: self.raw_bytes(n) for n in ("local_peers.txt", "local_relays.txt")}
                with open(self.path(name), "wb") as fh:
                    fh.write(text if isinstance(text, bytes) else text.encode())
                was = self.raw_bytes(name)
                f = self.finder()
                out = "\n".join(f.round())
                self.assertEqual(self.raw_bytes(name), was)
                self.assertEqual(self.api.posts, [])
                self.assertRegex(out, "left as it is|cannot be read")
                for r in list(f.roads.values()):
                    r.close()
                f.roads.clear()
                for n, raw in keep.items():
                    with open(self.path(n), "wb") as fh:
                        fh.write(raw)

    def test_the_line_never_outgrows_what_the_launcher_reads(self):
        long = ",".join("%s:%d" % (addr(77), 50000 + i) for i in range(55))
        self.assertLess(len(long), R.MAX_PEER_LINE)
        self.write("local_peers.txt", long)
        f = self.finder()
        out = "\n".join(f.round())
        self.assertIn("is full", out)
        self.assertEqual(self.text("local_peers.txt"), long)
        self.assertEqual(self.api.posts, [])

    def test_somebody_elses_change_in_between_is_not_overwritten(self):
        path, real = self.path("local_peers.txt"), os.fsync

        def meanwhile(fd):
            real(fd)
            self.write("local_peers.txt", "theirs:1\n")
        with patch.object(R.os, "fsync", meanwhile), self.assertRaises(ValueError):
            R.write_over(path, self.text("local_peers.txt"), "ours:1\n")
        self.assertEqual(self.text("local_peers.txt"), "theirs:1\n")

    def test_a_lost_state_file_does_not_strand_what_the_node_holds(self):
        f = self.finder()
        f.round()
        old = "127.0.0.1:%d" % self.only(f).listen
        os.replace(self.path("roads_state.json"), self.path("aside.json"))
        g = self.finder()
        g.round()
        self.assertIn(old, self.entries())
        self.api.peers.pop("peer_127.0.0.1_" + old.rsplit(":", 1)[1])
        g.round()
        self.assertNotIn(old, self.entries())


class Telling(World):
    def many(self, n):
        far = self.node(chain_of(10))
        for i in range(n):
            self.join("net1", 11, "tower", far, port=6001 + i)
        return self.finder(p2p_ports=[6001 + i for i in range(n)])

    def test_paced_under_the_nodes_limit(self):
        with patch.object(R, "WINDOW_S", 1.0):
            self.many(9).round()
        at = [t for t, _, _ in self.api.posts]
        self.assertEqual(len(at), 9)
        for i in range(len(at) - R.POSTS):
            self.assertGreaterEqual(at[i + R.POSTS] - at[i], 0.95)

    def test_a_refusal_ends_the_asking_until_the_next_round(self):
        f = self.many(6)
        self.api.status = 429
        out = "\n".join(f.round())
        self.assertEqual(len(self.api.posts), 1)
        self.assertIn("did not take", out)
        self.api.status = 200
        f.round()
        self.assertEqual(len({e for _, e, _ in self.api.posts[1:]}), 6)

    def test_a_node_without_any_peer_is_told_and_one_that_is_down_is_not(self):
        f = self.many(1)
        with patch.object(R, "held_by", return_value=R.DOWN):
            self.assertIn("it is not running", "\n".join(f.round()))
        self.assertEqual(self.api.posts, [])
        self.api.peers.clear()
        f.round()
        self.assertEqual(len(self.api.posts), 1)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            free = s.getsockname()[1]
        self.assertIs(R.held_by({"api": free}), R.DOWN)


class DryAndReport(World):
    def test_a_dry_run_changes_nothing(self):
        far = self.node(chain_of(10))
        self.join("net1", 11, "tower", far)
        self.config()
        before = {n: self.raw_bytes(n) for n in os.listdir(self.dir)}
        with patch.object(R, "Road", side_effect=AssertionError("it opened a road")), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(R.main(["--config", self.path("roads.json"), "--once", "--dry"]), 0)
        self.assertIn("would open: 127.0.0.1:", said.getvalue())
        self.assertEqual({n: self.raw_bytes(n) for n in os.listdir(self.dir)}, before)
        self.assertEqual(self.api.posts, [])
        self.assertEqual(far.nonces | self.a.nonces | self.b.nonces, set())

    def test_reports_mask_every_address(self):
        self.join("net1", 11, "tower", self.node(chain_of(10)))
        self.join("net1", 222, "shut", None)
        f = self.finder()
        report = "\n".join(f.round())
        self.assertIn("tower port 5001 over net1", report)
        self.assertIn("which node: unknown; height 10, version 8.99, core abcdef123456", report)
        for text in (report, self.text("roads_state.json"), self.text("local_relays.txt")):
            self.assertNotIn(addr(11), text)
            self.assertNotIn(addr(222), text)

    def test_the_shipped_range_takes_no_port_of_our_tests(self):
        """A663: roads on 18101-18302 made test_a9_relay_race.py fail for hours. Read is every five-digit number in the
        code, each taken with the 99 ports behind it, because a test counts up from the number it names. A port that is
        worked out from a smaller number is not seen here."""
        import glob
        with open(os.path.join(HERE, "ops", "roads.example.json"), encoding="utf-8") as fh:
            low, high = json.load(fh)["listen_range"]
        named, files = {}, glob.glob(os.path.join(HERE, "*.py")) + glob.glob(os.path.join(HERE, "tools", "*.py"))
        for path in files:
            with open(path, encoding="utf-8", errors="replace") as fh:
                for n in re.findall(r"(?<![\w.])\d{5}(?![\w.])", fh.read()):
                    named.setdefault(int(n), os.path.basename(path))
        self.assertIn(18200, named)                         # the reading works: test_a9 names this one
        self.assertEqual({n: f for n, f in named.items() if low - 99 <= n <= high}, {})

    def test_the_shipped_files_hold_no_address(self):
        for name in ("covenant_roads.py", "test_roads_finder.py", os.path.join("ops", "roads.example.json")):
            with open(os.path.join(HERE, name), encoding="utf-8") as fh:
                found = set(re.findall(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", fh.read()))
            self.assertLessEqual(found, {"127.0.0.1", "8.8.8.8", addr(0)}, name)   # addr(0): the range as a whole
        self.assertTrue(re.findall(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", "x " + addr(11)))


class BesideTheCore(World):
    """Everything above rests on how the core behaves. Here the core itself answers."""

    @classmethod
    def setUpClass(cls):
        with contextlib.redirect_stdout(io.StringIO()):
            import covenant_unified_v8 as cov
        cls.cov = cov

    def test_the_cores_handler_answers_and_a_used_nonce_gets_silence(self):
        cov = self.cov
        handler = next(c for c in vars(cov).values() if isinstance(c, type) and "_handle_peer" in vars(c))
        blocks = []
        for i in range(10):
            b = cov.Block(i, [], "p")
            b.hash = "ours-%d" % i
            blocks.append(b)
        wrong = []
        me = types.SimpleNamespace(db=cov.Database(self.path("core.db")), node=types.SimpleNamespace(
            crisis_mode=False, chain=blocks, chain_lock=threading.Lock(), _note_peer_contact=lambda *a: wrong.append(a),
            anomaly_monitor=types.SimpleNamespace(record=lambda *a: wrong.append(a))))
        me._reply = types.MethodType(handler._reply, me)
        server = Server(lambda s: handler._handle_peer(me, s, ("127.0.0.1", 1)))
        self.addCleanup(server.stop)
        connect = lambda: socket.create_connection(("127.0.0.1", server.port), timeout=3)       # noqa: E731
        facts = R.prove(connect, R.Chain(self.a.port))
        self.assertEqual((facts["height"], facts["core"]), (10, cov.CORE_SOURCE_SHA12[:12]))
        self.assertTrue(R.leads_home(connect, [server.port]))
        self.assertFalse(R.leads_home(connect, [self.b.port]))
        self.assertEqual(wrong, [])                         # no anomaly, no peer's backoff touched

    def test_the_signing_step_is_accepted_by_the_cores_check(self):
        cov = self.cov
        key, pem = cov.sig_keygen()                         # a throwaway key, in this test's own folder
        ser = cov.serialization
        with open(self.path("throwaway.key"), "wb") as fh:
            fh.write(key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
        patch.stopall()                                     # the real tell(), in its real child process
        port = self.low
        self.assertEqual(R.tell({"api": self.api.port, "key": self.path("throwaway.key")}, [port]), {port: 200})
        h = self.api.headers
        self.assertEqual(json.loads(self.api.raw), {"peer_id": "peer_127.0.0.1_%d" % port, "host": "127.0.0.1",
                                                    "port": port})
        good = [h["X-Operator-Nonce"], float(h["X-Operator-Timestamp"]), h["X-Operator-Signature"]]
        self.assertTrue(cov.verify_operator_signature(pem, "POST", "/peers", self.api.raw, *good))
        self.assertFalse(cov.verify_operator_signature(pem, "POST", "/peers", self.api.raw + b" ", *good))

    def test_our_pace_is_under_its_limit(self):
        self.assertLess(PACE[0], self.cov.RATE_LIMIT["add_peer"])
        self.assertGreater(PACE[1], 60)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromModule(
        sys.modules["__main__"]))
    bad = len(result.failures) + len(result.errors) + len(result.skipped)
    print("roads: %d/%d checks" % (result.testsRun - bad, result.testsRun))
    sys.exit(0 if result.testsRun and not bad else 1)
