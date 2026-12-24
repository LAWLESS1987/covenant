#!/usr/bin/env python3
"""A593 (2026-12-24): "heard 5 of 8" -- a node that says when it is cut off (covenant_cutoff.py).

  C1  eight nodes: a full network never says cut off; three cut away and both sides say so within two rounds
  C2  one node alone says "cut off", the other seven say "partly"; the road back is noticed
  C3  a slow node is not a lost one; one that comes and goes is said while it is gone and not after
  C4  off on purpose is not a loss, does not hide one, ends by itself, and is contradicted when the machine answers
  C5  no list, a damaged list, a cut-short list: "unknown", never "all heard", and no node is asked
  C6  clocks that disagree change nothing; a clock set back, or a sleep, is not called a cut
  C7  "nobody answers me", "my own node is silent / busy / just started" and "I cannot read my list" stay apart
  C8  names: several roads to one machine, a caller with no port, two machines behind one address
  C9  it asks this computer only, writes nothing, and says no address
  C10 two real node processes: heard, stopped, heard again

C1 to C6 are a SIMULATION of the wire only. The nodes are the core's own P2PNode: its peer table, its record of who was
heard (PeerStateTable), its waiting after a failed try (A12) and its two published pages. What is made up is time, and
whether a greeting arrives. C10 is real processes on spare ports with throw-away keys.

Run:  python test_a593_cutoff.py
"""
import contextlib
import datetime
import http.server
import io
import json
import os
import random
import socket
import subprocess
import sys
import tempfile
import threading
import time

os.environ.setdefault("COVENANT_QUIET", "1")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_cutoff as K  # noqa: E402
import covenant_unified_v8 as cov  # noqa: E402

n_ok = n_bad = 0


def check(name, ok, detail=""):
    global n_ok, n_bad
    n_ok, n_bad = n_ok + bool(ok), n_bad + (not ok)
    print(("  ok   " if ok else "  FAIL ") + name + ("" if ok or detail == "" else "  -- %s" % (detail,)), flush=True)


ROUND = cov.TIP_GOSSIP_INTERVAL_S
TODAY = datetime.date(2026, 12, 24)
LIMIT = K.LIMIT_S


class Clock:
    """The core's `time` module with the wall clock taken over. `skew` is the clock error of the node now acting."""
    def __init__(self):
        self.now, self.skew = 1.8e9, 0.0

    def time(self):
        return self.now + self.skew

    def __getattr__(self, name):
        return getattr(time, name)


class Net:
    """N real P2PNode objects, everybody linked to everybody, and a wire that is only a rule about who can reach whom."""
    def __init__(self, n=8, seed=1, skew=None, slow=None, late=None):
        self.clock = cov.time = Clock()
        self.rnd, self.n = random.Random(seed), n
        self.skew = skew or [0.0] * n
        self.slow = slow or {}                      # node -> seconds before its answer or greeting is in
        self.late = late or {}                      # node -> seconds between its own rounds
        self.down, self.parts, self.queue = set(), None, []
        self.nodes = []
        for i in range(n):
            self.act(i)
            p = cov.P2PNode("N%d" % i, self.host(i), 5001, None, None, None)
            for j in range(n):
                if j != i:
                    p.add_peer("peer_%s_5001" % self.host(j), self.host(j), 5001)
            self.nodes.append(p)
        self.t0 = self.clock.now
        self.next = [self.t0 + self.rnd.uniform(0, ROUND) for _ in range(n)]
        for i in range(n):
            self.greet(i, boot=True)
        self.clock.now += K.LIMIT_S + 1

    @staticmethod
    def host(i):
        return "192.0.2.%d" % (11 + i)

    def act(self, i):
        self.clock.skew = self.skew[i]

    def open(self, i, j):
        return not ({i, j} & self.down) and (self.parts is None or (i in self.parts) == (j in self.parts))

    def greet(self, i, boot=False):
        for pid, (h, port) in list(self.nodes[i].peers.items()):
            self.act(i)
            j = int(h.rsplit(".", 1)[1]) - 11
            if not boot and self.nodes[i].heartbeat_suppressed(h, port):
                continue
            wait = self.slow.get(i, 0) + self.slow.get(j, 0)
            self.queue.append((self.clock.now + wait, i, j, self.open(i, j)))

    def arrive(self, i, j, reached):
        a, b = self.nodes[i], self.nodes[j]
        self.act(i)
        if not reached:
            return a._note_send_failed(self.host(j), 5001)
        digest = a.build_digest()
        a._note_send_ok(self.host(j), 5001)
        a.peer_state.observe(a.resolve_peer_id(self.host(j), 5001), {"height": 1, "v": "t", "src": "s"})
        self.act(j)
        b._note_peer_contact(self.host(i), 5001)
        b.peer_state.observe(b.resolve_peer_id(self.host(i), 5001), digest)

    def run(self, seconds, each=None, step=10.0):
        end = self.clock.now + seconds
        while self.clock.now < end:
            self.clock.now += step
            for i in range(self.n):
                if self.clock.now >= self.next[i]:
                    self.next[i] += self.late.get(i, ROUND)
                    if i not in self.down:
                        self.greet(i)
            due = [q for q in self.queue if q[0] <= self.clock.now]
            self.queue = [q for q in self.queue if q[0] > self.clock.now]
            for _t, i, j, reached in due:
                self.arrive(i, j, reached)
            if each and each():
                return

    def say(self, i, off=(), until=datetime.date(2027, 1, 1), limit=LIMIT):
        self.act(i)
        p = self.nodes[i]
        health = {"mesh": p.peer_state.summary(), "dead_peers": p.dead_peer_count()}      # as /health builds them
        page = json.loads(json.dumps([health, p.mycelium.topology()]))
        entries = [{"name": "m%d" % j, "addrs": [(self.host(j), None)], "off_until": until if j in off else None}
                   for j in range(self.n) if j != i]
        return K.judge(entries, {5000: K.reading_of(*page)}, limit, TODAY)

    def states(self, who=None, **kw):
        return [self.say(i, **kw)["state"] for i in (range(self.n) if who is None else who) if i not in self.down]


def first_time(net, done, most):
    """Seconds until done() holds, or None."""
    t0, hit = net.clock.now, []
    net.run(most, lambda: done() and not hit.append(net.clock.now - t0))
    return hit[0] if hit else None


# ---------------------------------------------------------------------------------------------- C1
print("C1. eight nodes, everybody linked to everybody")
two = 2 * ROUND
worst, false_alarms, looks = {"seven": 0, "both": 0}, 0, 0
for seed in range(1, 6):
    net, bad = Net(seed=seed), []
    net.run(4 * 3600, lambda: bad.extend(s for s in net.states() if s != K.ALL), step=30.0)
    looks += 4 * 3600 // 30 * 8
    false_alarms += len(bad)
    net.parts = {5, 6, 7}
    took = first_time(net, lambda: all(s == K.PART for s in net.states()), two)
    worst["both"] = max(worst["both"], took if took is not None else 10 ** 9)
    a, b = net.say(0), net.say(7)
check("C1.1 a full network never says cut off (%d looks, 5 networks of 4 simulated hours)" % looks, false_alarms == 0,
      false_alarms)
check("C1.2 three cut away: every node on BOTH sides says so within two rounds (slowest %d s of %d)" % (
    min(worst["both"], 99999), two), worst["both"] <= two, worst)
check("C1.3 the five hear 4 of 7, the three hear 2 of 7", (a["heard"], a["of"], b["heard"], b["of"]) == (4, 7, 2, 7),
      (K.headline(a), K.headline(b)))
check("C1.4 in words", K.headline(a) == "heard 4 of 7 -- partly cut off" and K.headline(b) == "heard 2 of 7 -- partly cut off")
check("C1.5 both sides say that they cannot tell which half is the main one", all(K.ONE_SIDE in K.say(x) for x in (a, b)))
net, short = Net(seed=3), []
net.run(3600, lambda: short.extend(s for s in net.states(limit=60.0) if s != K.ALL), step=30.0)
check("C1.6 a full network says only its number", K.say(net.say(0)) == "heard 7 of 7", K.say(net.say(0)))
check("C1.7 a limit under one round does raise false alarms, so the limit is doing the work", len(short) > 0)
check("C1.8 the limit is more than a round and a slow answer, and less than two rounds", ROUND + 15 < LIMIT < two, LIMIT)

# ---------------------------------------------------------------------------------------------- C2
print("C2. one node alone, and the road back")
net = Net(seed=5)
net.run(600)
net.parts = {2}
took = first_time(net, lambda: net.say(2)["state"] == K.CUT and all(s == K.PART for s in net.states([0, 1, 3, 4, 5, 6, 7])), two)
check("C2.1 the lonely one says 'cut off', the seven say 'partly', within two rounds", took is not None, net.states())
r = net.say(2)
check("C2.2 'heard 0 of 7 -- cut off'", K.headline(r) == "heard 0 of 7 -- cut off", K.headline(r))
check("C2.3 the seven name the one and when it was last heard", K.say(net.say(0)).count("last heard") == 1
      and "m2: last heard" in K.say(net.say(0)), K.say(net.say(0)))
net.parts = None
back = first_time(net, lambda: all(s == K.ALL for s in net.states()), 3 * 3600)
check("C2.4 the road back after a short cut is noticed", back is not None and back <= 3600, back)
net.parts = {2}
net.run(4000)                                               # the core's tries fall near 3700 s and 7300 s: just after one
check("C2.5 while it is cut it says that its next try can be late", K.WAITING in K.say(net.say(2)), K.say(net.say(2)))
net.parts = None
slow_back = first_time(net, lambda: all(s == K.ALL for s in net.states()), 3 * 3600)
print("       after a cut of 67 minutes every node hears everybody again in %s min" % (slow_back and round(slow_back / 60)))
check("C2.6 after a long cut it can take up to the core's longest wait, and no longer", slow_back is not None
      and 1800 < slow_back <= cov.DEAD_PEER_BACKOFF_MAX_S + ROUND, slow_back)
net.down = {4}
net.run(two)
check("C2.7 a stopped machine is one missing: 6 of 7", (net.say(0)["heard"], net.say(0)["state"]) == (6, K.PART))
net.down = set()
net.greet(4, boot=True)                                     # a node that starts greets everybody at once
net.run(20)
check("C2.8 and heard again as soon as it starts", net.states() == [K.ALL] * 8, net.states())

# ---------------------------------------------------------------------------------------------- C3
print("C3. slow, and coming and going")
for label, kw in (("answers take 15 s, the longest the core waits", {"slow": {3: 15}}),
                  ("its rounds come every 5 minutes", {"late": {3: 300}}),
                  ("both", {"slow": {3: 15}, "late": {3: 300}})):
    net, bad = Net(seed=7, **kw), []
    net.run(3 * 3600, lambda: bad.extend(s for s in net.states() if s != K.ALL), step=30.0)
    check("C3.1 a slow node is not a lost one: %s" % label, not bad, len(bad))
net, wrong, seen = Net(seed=8), [], set()
net.run(600)
for turn in range(12):                                      # ten minutes stopped, ten minutes back, twelve times
    net.down = {6}
    net.run(two)
    net.run(600 - two, lambda: wrong.extend(s for s in net.states() if s != K.PART))
    net.down = set()
    net.greet(6, boot=True)
    net.run(30)
    net.run(570, lambda: wrong.extend(s for s in net.states() if s != K.ALL))
check("C3.2 one that comes and goes: 'partly' while it is gone, 'all heard' while it is back, twelve times", not wrong, len(wrong))
bad = []
for turn in range(30):                                      # gone for a minute in every five
    net.down = {6}
    net.run(60, lambda: bad.extend(s for s in net.states() if s != K.ALL))
    net.down = set()
    net.greet(6, boot=True)
    net.run(240, lambda: bad.extend(s for s in net.states() if s != K.ALL))
check("C3.3 a minute away is not said", not bad, len(bad))

# ---------------------------------------------------------------------------------------------- C4
print("C4. off on purpose")
net = Net(seed=9)
net.down = {5, 6}
net.run(1200)
r = net.say(0, off={5, 6})
check("C4.1 two marked off: 'heard 5 of 5', and both are still shown", K.headline(r) == "heard 5 of 5"
      and K.say(r).count("marked off until 2027-01-01, not counted") == 2, K.say(r))
check("C4.2 without the marks the same reading is a loss", net.say(0)["state"] == K.PART and net.say(0)["heard"] == 5)
net.down = {4, 5, 6}
net.run(two)
r = net.say(0, off={5, 6})
check("C4.3 a mark does not hide another machine's loss", K.headline(r) == "heard 4 of 5 -- partly cut off"
      and "m4: last heard" in K.say(r), K.say(r))
check("C4.4 on its last day the mark still counts", net.say(0, off={4, 5, 6}, until=TODAY)["state"] == K.ALL)
r = net.say(0, off={4, 5, 6}, until=TODAY - datetime.timedelta(days=1))
check("C4.5 the day after, the machine is counted again and the ended mark is said", r["state"] == K.PART
      and (r["heard"], r["of"]) == (4, 7) and K.say(r).count("its off mark ended on 2026-12-23") == 3, K.say(r))
net.down = set()
net.greet(5, boot=True)
net.run(20)
check("C4.6 a machine marked off that answers: the mark is contradicted", "m5: marked off until 2027-01-01, not counted; but it answers, so the mark should go"
      in K.say(net.say(0, off={5})))
r = net.say(0, off=set(range(1, 8)))
check("C4.7 everybody marked off is unknown, not 'all heard'", (r["state"], r["why"]) == (K.UNKNOWN, "all_off") and K.say(r))

# ---------------------------------------------------------------------------------------------- C5
print("C5. the list")
T = tempfile.mkdtemp(prefix="a593_")
GOOD = "# mine\ncount = 3\noak = 192.0.2.11\nbirch box = 192.0.2.12:5001, 127.0.0.1:15999  # two roads\nhazel=192.0.2.14 ; off until 2027-01-15\n"
asked = []
real_read_nodes, K.read_nodes = K.read_nodes, lambda ports: asked.append(ports) or {}


def with_list(data):
    p = os.path.join(T, "list.txt")
    with open(p, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    return K.read(p, [1])


entries, why, problems = K.load_list(os.path.join(HERE, "ops", "expected_machines.example.txt"))
check("C5.1 the example file is a list that can be used", why is None and len(entries) == 4, problems)
entries, problems = K.parse_list(GOOD)
check("C5.2 names, two roads, a port, a comment and an off mark are read", not problems and [e["name"] for e in entries] ==
      ["oak", "birch box", "hazel"] and entries[1]["addrs"] == [("192.0.2.12", 5001), ("127.0.0.1", 15999)]
      and entries[2]["off_until"] == datetime.date(2027, 1, 15), (entries, problems))
r = K.read(os.path.join(T, "absent.txt"), [1])
check("C5.3 no list: 'unknown: no list', and no node is asked", r["state"] == K.UNKNOWN and r["why"] == "no_list"
      and K.headline(r).startswith("unknown: no list") and not asked, K.headline(r))
r = K.read(T, [1])
check("C5.4 a list that cannot be opened is its own answer", r["why"] == "list_unreadable" and not asked, r)
bad_lists = {
    "empty": "", "only comments": "# nothing\n", "cut short": GOOD.split("hazel")[0], "no count": GOOD.replace("count = 3\n", ""),
    "count twice": GOOD.replace("count = 3", "count = 3\ncount = 3"), "a line of noise": GOOD + "%%%%\n",
    "an address of noise": GOOD.replace("192.0.2.11", "192.0.2.999"), "a port too big": GOOD.replace(":5001", ":99999"),
    "a missing address": GOOD.replace("= 192.0.2.11", "="), "the same name twice": GOOD.replace("hazel", "OAK"),
    "one address, two machines": GOOD.replace("192.0.2.11", "192.0.2.14"),
    "one address and port, two machines": GOOD.replace("192.0.2.11", "192.0.2.12:5001"),
    "one host, one port not said": GOOD.replace("192.0.2.11", "192.0.2.12"),
    "only this computer": GOOD.replace("192.0.2.11", "127.0.0.1:5021"), "this computer with no port": GOOD.replace(":15999", ""),
    "a mark with no date": GOOD.replace("off until 2027-01-15", "off"), "a date that is none": GOOD.replace("01-15", "02-30"),
    "not text": b"\xff\xfe" + GOOD.encode("utf-16-le"), "zero bytes in it": GOOD.encode() + b"\x00\x00\x00",
    "far too long": GOOD + "#" * 70000,
}
for label, data in bad_lists.items():
    r = with_list(data)
    check("C5.5 damaged (%s): unknown, nothing counted, no node asked" % label, (r["state"], r["why"], r["heard"]) ==
          (K.UNKNOWN, "list_damaged", None) and r["problems"] and not asked, r)
    check("C5.6   ... and it says no address", "192.0" not in K.say(r) and "127.0" not in K.say(r), K.say(r))
check("C5.6b the reason names the line", "line 3 has an address that cannot be read" in K.say(with_list(bad_lists["an address of noise"])))
r = with_list(GOOD.replace("192.0.2.11", "192.0.2.12:5002"))
check("C5.7 one host with a port for each machine is fine, and then the node IS asked", r["why"] != "list_damaged" and asked == [[1]], r)
check("C5.8 a byte-order mark from Notepad is fine", with_list(b"\xef\xbb\xbf" + GOOD.encode())["why"] != "list_damaged")
K.read_nodes = real_read_nodes

# ---------------------------------------------------------------------------------------------- C6
print("C6. clocks")
wild = [0, 3600, -3600, 86400, -86400, 7, -400, 1e6]
net, bad = Net(seed=11, skew=wild), []
net.run(3 * 3600, lambda: bad.extend(s for s in net.states() if s != K.ALL), step=30.0)
check("C6.1 clocks that disagree by up to eleven days: a full network never says cut off", not bad, len(bad))
net.parts = {5, 6, 7}
took = first_time(net, lambda: all(s == K.PART for s in net.states()), two)
check("C6.2 and a real cut is still said on both sides within two rounds", took is not None, net.states())
net = Net(seed=12)
net.run(2 * 3600)
net.skew[0] -= 3600
r = net.say(0)
check("C6.3 my clock set back an hour: 'unknown, my clock', not a cut", (r["state"], r["why"]) == (K.UNKNOWN, "clock"), K.say(r))
net.run(ROUND + 20)
check("C6.4 and one round later all is heard", net.say(0)["state"] == K.ALL, K.say(net.say(0)))
net.parts = {0}
net.run(two)
check("C6.5 a cut after that is still a cut", net.say(0)["state"] == K.CUT, K.say(net.say(0)))
net = Net(seed=14)
net.run(600)
net.skew[0] -= 3600
check("C6.8 set back by more than the node has been up: 'my clock', not 'just started'", net.say(0)["why"] == "clock", K.say(net.say(0)))
net = Net(seed=13)
net.run(600)
net.skew[0] += 8 * 3600                                     # what eight hours asleep looks like from inside
check("C6.6 KNOWN LIMIT, said in the module: just after a sleep a lone node says 'cut off'", net.say(0)["state"] == K.CUT)
gone = first_time(net, lambda: net.say(0)["state"] == K.ALL, two)
check("C6.7 ... for one round at most", gone is not None and gone <= ROUND + 10, gone)

# ---------------------------------------------------------------------------------------------- C7
print("C7. one fault does not look like another")
ONE, TWO = K.parse_list("count=1\noak=192.0.2.11\n")[0], K.parse_list("count=2\noak=192.0.2.11\nelm=192.0.2.12\n")[0]


def node(rows, uptime=9999.0, links=(), waiting=0):
    return {"rows": rows, "uptime": uptime, "links": list(links), "waiting": waiting}


OLD, NEW = 5000.0, 20.0
f = lambda e, **n: K.judge(e, n, LIMIT, TODAY)                                           # noqa: E731
r = f(ONE, a={"fault": "own_node_silent"})
check("C7.1 my own node silent: unknown, not cut off", (r["state"], r["why"], r["heard"]) == (K.UNKNOWN, "own_node_silent", None), r)
check("C7.2 my own node busy: its own answer", f(ONE, a={"fault": "own_node_busy"})["why"] == "own_node_busy")
check("C7.3 a node too old to say: its own answer", f(ONE, a={"fault": "own_node_old"})["why"] == "own_node_old")
r = f(TWO, a={"fault": "own_node_silent"}, b=node([("192.0.2.11", 5001, NEW)]))
check("C7.4 one of my nodes silent and somebody missing: the rest is unknown, not lost", (r["state"], r["why"], r["heard"]) ==
      (K.UNKNOWN, "own_node_silent", 1) and "heard 1 of 2, the rest unknown" in K.headline(r), K.headline(r))
r = f(ONE, a={"fault": "own_node_silent"}, b=node([("192.0.2.11", 5001, NEW)]))
check("C7.5 one of my nodes silent and nobody missing: all heard", r["state"] == K.ALL)
check("C7.6 just started: unknown", f(ONE, a=node([], uptime=30.0))["why"] == "just_started")
check("C7.7 started and already heard: all heard", f(ONE, a=node([("192.0.2.11", 5001, 1.0)], uptime=30.0))["state"] == K.ALL)
check("C7.8 up long enough and nobody: cut off", f(ONE, a=node([], uptime=LIMIT))["state"] == K.CUT)
r = f(ONE, a=node([], uptime=30.0), b=node([]))
check("C7.8b one of my nodes just started, perhaps the one that hears the outside: unknown", r["why"] == "just_started", r)
r = f(ONE, a=node([("192.0.2.11", 5001, OLD), ("127.0.0.1", 5021, OLD)]))
check("C7.9 not even the node beside mine heard: the fault is here", (r["state"], r["why"]) == (K.UNKNOWN, "not_listening"), r)
r = f(ONE, a=node([("192.0.2.11", 5001, OLD), ("127.0.0.1", 5021, NEW)]))
check("C7.10 the node beside mine heard, the outside not: cut off", r["state"] == K.CUT)
r2 = f(ONE, a=node([("192.0.2.11", 5001, OLD), ("127.0.0.1", 5021, NEW), ("127.0.0.1", 5061, OLD)]))
check("C7.10b one of two nodes beside mine heard is enough to know that I am listening", r2["state"] == K.CUT, r2)
check("C7.11 nodes on this same computer are never counted as machines heard", (r["heard"], r["of"]) == (0, 1))
r = f(TWO, a=node([("192.0.2.11", 5001, OLD)]), b=node([("192.0.2.12", None, NEW), ("192.0.2.11", 5001, NEW)]))
check("C7.12 what any of my nodes hears, this machine hears", r["state"] == K.ALL)
check("C7.13 exactly at the limit is heard, a second over is not", f(ONE, a=node([("192.0.2.11", 1, LIMIT)]))["state"] == K.ALL
      and f(ONE, a=node([("192.0.2.11", 1, LIMIT + 1)]))["state"] == K.CUT)
a, b = K.say(f(ONE, a=node([]))), K.say(f(ONE, a=node([], links=[("192.0.2.11", 5001)])))
check("C7.14 no link set up and a link that is silent read differently", "no link to it is set up here" in a
      and "not heard since my nodes started" in b, (a, b))
r = f(TWO, a=node([("192.0.2.11", 1, -900.0), ("192.0.2.12", 1, OLD)]))
check("C7.15 one unreadable age beside a real loss: partly, not unknown and not 'cut off'", r["state"] == K.PART, r)
check("C7.16 a hair below zero is only rounding", f(ONE, a=node([("192.0.2.11", 1, -1.0)]))["state"] == K.ALL)
texts = [K.headline({"state": K.UNKNOWN, "why": w, "heard": None}) for w in K.WHY]
check("C7.17 every reason has its own sentence", len(set(texts)) == len(K.WHY) >= 11)

# ---------------------------------------------------------------------------------------------- C8
print("C8. which name belongs to which machine")
H = lambda ages: {"mesh": {"heard_s_ago": ages}, "dead_peers": 2}                        # noqa: E731
TOP = {"uptime_seconds": 9999, "links": [{"peer_id": "odd name", "host": "192.0.2.12", "port": 5001}]}
r = K.reading_of(H({"peer_192.0.2.11_5001": 1, "odd name": 2, "192.0.2.13:7": 3, "192.0.2.14:?": 4, "nonsense": 5,
                    "192.0.2.15:1": "x", "192.0.2.16:1": True, "192.0.2.17:1": float("nan")}), TOP)
check("C8.1 the four ways a node files a peer are read, and what is not a number is dropped", sorted(r["rows"], key=str) == [
    ("192.0.2.11", 5001, 1.0), ("192.0.2.12", 5001, 2.0), ("192.0.2.13", 7, 3.0), ("192.0.2.14", None, 4.0)], r["rows"])
check("C8.2 the links and the waiting count come along", r["links"] == [("192.0.2.12", 5001)] and r["waiting"] == 2)
for label, h, t in (("no health", None, TOP), ("no mesh", {}, TOP), ("ages not a table", {"mesh": {"heard_s_ago": []}}, TOP),
                    ("no topology", H({}), None), ("no uptime", H({}), {"links": []}), ("uptime not a number", H({}), {"uptime_seconds": "9"})):
    check("C8.3 a page that is not what it should be (%s) is 'does not publish', not 'nobody'" % label,
          K.reading_of(h, t) == {"fault": "own_node_old"})
BOTH = K.parse_list("count=2\noak=192.0.2.11:5001\nelm=192.0.2.11:5101\n")[0]
r = f(BOTH, a=node([("192.0.2.11", None, NEW)]))
check("C8.4 two machines behind one address: a caller with no port is neither", r["heard"] == 0)
check("C8.5 with the port it is the right one", [m["status"] for m in f(BOTH, a=node([("192.0.2.11", 5101, NEW)]))["machines"]] == ["never", "heard"])
ROAD = K.parse_list("count=1\noak=192.0.2.11:5001,127.0.0.1:15999\n")[0]
check("C8.6 a road through this computer counts for its machine", f(ROAD, a=node([("127.0.0.1", 15999, NEW)]))["state"] == K.ALL)
check("C8.6b that road gone quiet is a cut, not 'I am not listening'", f(ROAD, a=node([("127.0.0.1", 15999, OLD)]))["state"] == K.CUT)
check("C8.7 another port on this computer does not", f(ROAD, a=node([("127.0.0.1", 5021, NEW)]))["state"] == K.CUT)
check("C8.8 nor a caller from this computer with no port", f(ROAD, a=node([("127.0.0.1", None, NEW)]))["state"] == K.CUT)
check("C8.9 a listed address with a port is met by a caller whose port is unknown, when nobody shares it",
      f(ROAD, a=node([("192.0.2.11", None, NEW)]))["state"] == K.ALL)
check("C8.10 a listed port is not met by another port there", f(ROAD, a=node([("192.0.2.11", 6001, NEW)]))["state"] == K.CUT)
check("C8.11 a stranger who greets is not on the list and is not counted", f(ONE, a=node([("192.0.2.99", 5001, NEW)]))["state"] == K.CUT)

# ---------------------------------------------------------------------------------------------- C9
print("C9. it asks this computer only")


class Page(http.server.BaseHTTPRequestHandler):
    mode, seen = "ok", []

    def do_GET(self):                                                                    # noqa: N802
        Page.seen.append((self.command, self.path, self.client_address[0]))
        body = json.dumps(H({"192.0.2.11:5001": 3.0}) if self.path == "/health" else TOP).encode()
        if Page.mode == "busy":
            self.send_response(429)
            body = b"{}"
        elif Page.mode == "away":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:%d/elsewhere" % self.server.server_port)
            body = b""
        else:
            self.send_response(200)
            body = b"[1" if Page.mode == "broken" else body
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


srv = http.server.HTTPServer(("127.0.0.1", 0), Page)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port, mine = srv.server_port, os.path.join(T, "mine.txt")
with open(mine, "w", encoding="utf-8") as fh:
    fh.write("count = 1\noak = 192.0.2.11\n")
os.environ["http_proxy"] = "http://192.0.2.1:9"             # a proxy in the environment must not be obeyed
before = sorted((e.name, e.stat().st_size, e.stat().st_mtime_ns) for d in (HERE, os.path.join(HERE, "ops"), T) for e in os.scandir(d))
r = K.read(mine, [port])
check("C9.1 a node on this computer is read, past a proxy setting", r["state"] == K.ALL, r)
check("C9.2 two pages read with GET and nothing else", [s[:2] for s in Page.seen] == [("GET", "/health"), ("GET", "/mycelium")], Page.seen)
for mode, want in (("busy", "own_node_busy"), ("broken", "own_node_silent"), ("away", "own_node_silent")):
    Page.mode, Page.seen = mode, []
    r = K.read(mine, [port])
    check("C9.3 %s: %s" % (mode, want), r["why"] == want and all(s[1] != "/elsewhere" for s in Page.seen), (r, Page.seen))
Page.mode = "ok"
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    free = s.getsockname()[1]
check("C9.4 nothing listening: my own node is silent", K.read(mine, [free])["why"] == "own_node_silent")
del os.environ["http_proxy"]
said = {}
for how in ([], ["--count"], ["--json"]):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = K.main(["--list", mine, "--ports", str(port)] + how)
    said[" ".join(how)] = (code, buf.getvalue())
check("C9.5 no way of asking prints an address", all("192.0.2" not in v[1] for v in said.values()), said)
check("C9.6 --count prints no name", said["--count"][1].strip() == "heard 1 of 1", said["--count"])
codes = [said[""][0]]
with open(mine, "w", encoding="utf-8") as fh:
    fh.write("count = 1\noak = 192.0.2.77\n")
with contextlib.redirect_stdout(io.StringIO()) as buf:
    K.main(["--list", mine, "--ports", str(port), "--count"])
check("C9.7b --count names nobody in a loss either", buf.getvalue().strip() == "heard 0 of 1 -- cut off", buf.getvalue())
with contextlib.redirect_stdout(io.StringIO()):
    codes += [K.main(["--list", mine, "--ports", str(port)]), K.main(["--list", os.path.join(T, "none")])]
check("C9.8 exit codes: 0 all heard, 1 cut off, 2 unknown", codes == [0, 1, 2], codes)
os.remove(mine)
after = sorted((e.name, e.stat().st_size, e.stat().st_mtime_ns) for d in (HERE, os.path.join(HERE, "ops"), T) for e in os.scandir(d))
check("C9.10 it wrote no file", [x for x in after if x not in before and x[0] != "__pycache__"] == [], [x for x in after if x not in before])
srv.shutdown()
prof = os.path.join(T, "machine.json")
check("C9.11 no machine file: this PC's three nodes", K.own_ports(os.path.join(T, "nope")) == [5000, 5020, 5060])
for text, want in (('{"own_nodes": {"D": 15080}}', [15080]), ('{"own_nodes": {}}', None), ("{}", None), ("[", None), ("[]", None),
                   ('{"own_nodes": {"D": "15080"}}', None), ('{"own_nodes": {"D": true}}', None), ('{"own_nodes": {"D": 99999}}', None)):
    with open(prof, "w", encoding="utf-8") as fh:
        fh.write(text)
    check("C9.12 machine file %s -> %s" % (text, want), K.own_ports(prof) == want, K.own_ports(prof))
gi = os.path.join(HERE, ".gitignore")
if os.path.isfile(gi):
    with open(gi, encoding="utf-8") as fh:
        check("C9.13 the real list can never be committed by accident", "ops/expected_machines.txt" in {x.strip() for x in fh})
else:
    print("  NOT RUN C9.13 -- this copy has no .gitignore (the staged sweep); it runs in a checkout")

# ---------------------------------------------------------------------------------------------- C10
print("C10. two real node processes")
cov.time = time


def spare():
    """An API port whose next one (P2P) and the one ten above that (bridge) are free too."""
    while True:
        base = random.randint(20000, 45000)
        try:
            with contextlib.ExitStack() as st:
                for p in (base, base + 1, base + 11):
                    s = st.enter_context(socket.socket())
                    s.bind(("127.0.0.1", p))
            return base
        except OSError:
            continue


if "--no-processes" in sys.argv:
    print("  NOT RUN C10 -- left out on request")
else:
    X, Y = spare(), spare()
    env = dict(os.environ, COVENANT_JUDGE_PROVIDERS="mock", COVENANT_INSECURE_MOCK_JUDGE="1", COVENANT_TIP_GOSSIP_INTERVAL="5",
               PYTHONUNBUFFERED="1")
    env.pop("COVENANT_GENESIS", None)
    core, genesis, procs = os.path.join(HERE, "covenant_unified_v8.py"), os.path.join(T, "genesis.json"), {}
    subprocess.run([sys.executable, core, "--export-genesis", genesis], cwd=T, timeout=120, capture_output=True,
                   env=dict(env, COVENANT_DB_PATH=os.path.join(T, "g.db")))

    def start(api, other):
        with open(os.path.join(T, "%d.log" % api), "ab") as log:
            procs[api] = subprocess.Popen([sys.executable, core, "--real", "--port", str(api), "--node-id", "T%d" % api, "--genesis",
                                           genesis, "--peers", "127.0.0.1:%d" % (other + 1)], cwd=T, stdout=log, stderr=log,
                                          env=dict(env, COVENANT_DB_PATH=os.path.join(T, "%d.db" % api)))

    def until(api, other, want, most):
        """A round here is 5 s, the limit 8 s; the list is made directly because both are on this computer (a list refuses that)."""
        t0, e = time.time(), [{"name": "other", "addrs": [("127.0.0.1", other + 1)], "off_until": None}]
        while True:
            r = K.judge(e, K.read_nodes([api]), 8.0)
            if r["state"] == want or time.time() - t0 > most:
                return r["state"] == want, round(time.time() - t0, 1), K.headline(r)
            time.sleep(3.5)                                 # a node answers 429 beyond 20 questions a minute

    try:
        start(X, Y)
        ok, took, line = until(X, Y, K.CUT, 90)
        check("C10.1 one node alone says 'cut off' once it has been up long enough", ok, line)
        start(Y, X)
        ok, took, line = until(X, Y, K.ALL, 90)
        ok2, _t, line2 = until(Y, X, K.ALL, 30)
        check("C10.2 the other starts: both hear 1 of 1", ok and ok2, (line, line2))
        steady = [K.judge([{"name": "other", "addrs": [("127.0.0.1", Y + 1)], "off_until": None}], K.read_nodes([X]), 8.0)["state"]
                  for _ in range(6) if not time.sleep(3.5)]
        check("C10.3 four rounds of looking: never a false alarm", steady == [K.ALL] * 6, steady)
        procs[Y].kill()
        procs[Y].wait(20)
        ok, took, line = until(X, Y, K.CUT, 30)
        check("C10.4 the other is stopped: said within two rounds and a reading (%.1f s)" % took, ok and took <= 10 + 3.5 + 1, (took, line))
        check("C10.5 asking the stopped one: its own node is silent, not cut off", K.judge(ONE, K.read_nodes([Y]))["why"] == "own_node_silent")
        start(Y, X)
        ok, took, line = until(X, Y, K.ALL, 90)
        check("C10.6 it starts again: heard again", ok, line)
    finally:
        for p in procs.values():
            if p.poll() is None:
                p.kill()
                p.wait(20)

print("\nA593: %d passed, %d failed" % (n_ok, n_bad))
sys.exit(1 if n_bad else 0)
