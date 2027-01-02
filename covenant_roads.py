#!/usr/bin/env python3
"""covenant_roads.py -- this machine finds its own network roads to the other covenant nodes, and keeps them (A661).

Asked for on 2027-01-02: "every individual node should be able to communicate with every other individual node",
"Directly as well as through a chain", "Multiple chains", "That should all just be auto."

A ROAD is one loopback port on this machine that is passed on, unread, to one port of one machine on one of OUR
private networks, through that network's local SOCKS door or a real adapter. Every 10 minutes the program reads each
listed network's member list from the local tailscale client, asks the candidate ports for one block, opens a road
where the answer is our chain, and tells the local node about it.

  ops/roads.json          private: our networks, candidate ports, the node(s) to feed. No file = nothing is done.
                          ops/roads.example.json shows the form. Never a guessed address, never a scanned range.
  ops/roads_state.json    private: which loopback port belongs to which road, so it stays the same after a restart.
  ops/roads_report.txt    private: the last round, with machine names and masked addresses only.

  python covenant_roads.py                 run until stopped
  python covenant_roads.py --once --dry    say what it would do; change nothing

WHAT IT NEVER DOES. It opens nothing to the outside: every listener is on 127.0.0.1. It changes no firewall, no
shields-up setting and no router, makes no key, joins no network and installs nothing.

WHAT IT CANNOT DO.
  - It cannot open a door that the other machine keeps closed.
  - The chain check is not a login. A hacked machine of ours that holds our chain passes it, and so does anything that
    can copy one block hash from a node. What keeps strangers out is membership of a listed network.
  - It cannot say WHICH node answers. A P2P reply carries blocks, height, version and core hash (the core's _reply), no
    node id, so the report says "unknown". It can say whether the answer comes from one of this machine's OWN nodes:
    see leads_home().
  - The node has no way to forget a peer before it restarts. A dropped road's listener is closed, but its entry stays in
    the private files while the node still holds it: taken out earlier, the watchdog would report an UNEXPECTED PEER
    every round.
LICENCE: public domain.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import http.client
import ipaddress
import json
import os
import random
import re
import secrets
import selectors
import shutil
import socket
import subprocess
import sys
import threading
import time

import covenant_oslock
from covenant_legpaths import _mask_host

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "ops", "roads.json")

EVERY_S = 600               # between two rounds, +/- 15 %, so that our machines do not all ask at once
RETRY_BIND_S = 60           # a road whose own port was still busy is tried again sooner
FAILS = 3                   # failed checks in a row before a road is dropped
MAX_PER_TARGET = 4          # roads to one far machine and port
MAX_ROADS = 32              # roads in all, dropped ones that still hold a port included
MAX_OPEN = 32               # connections at one time on one road
IDLE_S = 300                # a connection on which nothing moves in either direction is closed
DIAL_S = 8
ASK_S = 15                  # one whole question and answer, however slowly the bytes come
MAX_REPLY = 16 * 1024 * 1024
FAR_AHEAD = 10 ** 9         # a block number nobody has: the answer is the height alone
POSTS, WINDOW_S = 4, 65     # the node allows 5 POST /peers in 60 s (RATE_LIMIT["add_peer"])
# covenant_prod.bat reads local_peers.txt with `set /p`, which stops at 1023 characters (measured 2027-01-02) and
# would cut the last address in half without a word.
MAX_PEER_LINE = 1000
LOOP_AGAIN_S = 86400        # a candidate that led back to this machine is asked again after a day
MEMBERS = ipaddress.ip_network("100.64.0.0/10")     # where tailscale and headscale give out addresses
MARK = "(written by covenant_roads.py)"             # only a line that ends so is ever changed or removed
DOWN = frozenset({"not running"})
ENTRY = re.compile(r"[\w.\-]+:\d+")                 # covenant_watchdog's grammar for one peer
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class NoRoad(Exception):
    """Not a road. The text is for the report and never holds an address."""


class Silent(NoRoad):
    """It took the question and closed without a word."""


class Unjudged(Exception):
    """Our own node gave no block to compare with. That says nothing about the far side."""


def why_not(e):
    if isinstance(e, NoRoad):
        return str(e)
    if isinstance(e, TimeoutError):
        return "no answer in time"
    if isinstance(e, ConnectionRefusedError):
        return "refused"
    return type(e).__name__


def clean(name):
    """A machine's name comes from that machine. As text in a file or a report it may not bring a line, a blank or a
    comma of its own."""
    return re.sub(r"[^A-Za-z0-9_.\-]", "_", str(name or ""))[:40] or "unnamed"


# ------------------------------------------------------------------ the private config

def _port(v, what, low=1):
    if isinstance(v, bool) or not isinstance(v, int) or not low <= v <= 65535:
        raise ValueError("%s is not a port number" % what)
    return v


def load_config(path=CONFIG):
    """(config, "") or (None, why). Anything missing or odd means the program does nothing."""
    try:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
    except FileNotFoundError:
        return None, "no %s: nothing to do" % os.path.basename(path)
    except (OSError, ValueError) as e:
        return None, "%s cannot be read (%s)" % (os.path.basename(path), type(e).__name__)
    try:
        cfg = {"networks": [], "nodes": [], "tailscale": raw.get("tailscale") or (
            r"C:\Program Files\Tailscale\tailscale.exe" if os.name == "nt" else "tailscale")}
        for n in raw["networks"]:
            if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,40}", n["name"]) or n["name"] in [x["name"] for x in cfg["networks"]]:
                raise ValueError("a network needs a name of its own: letters, digits, - _ .")
            sock = n.get("socket") or ""                    # empty = the client's usual socket
            if not isinstance(sock, str) or "<" in sock:
                raise ValueError("network %s: the socket is not filled in" % n["name"])
            cfg["networks"].append({"name": n["name"], "socket": sock,
                                    "socks": None if n["socks"] is None else _port(n["socks"], "socks")})
        cfg["p2p_ports"] = sorted({_port(p, "p2p_ports") for p in raw["p2p_ports"]})
        low, high = (_port(p, "listen_range", 1024) for p in raw["listen_range"])
        taken = set()
        for n in raw["nodes"]:
            if "<" in n["key"] + n["peer_file"]:
                raise ValueError("node %s: key or peer_file is not filled in" % clean(n["name"]))
            node = {"name": clean(n["name"]), "api": _port(n["api"], "api"), "p2p": _port(n["p2p"], "p2p"),
                    "key": os.path.join(HERE, n["key"]), "peer_file": os.path.join(HERE, n["peer_file"])}
            cfg["nodes"].append(node)
            taken |= {node["api"], node["api"] + 11, node["p2p"]}
        cfg["own_p2p_ports"] = sorted({_port(p, "own_p2p_ports") for p in raw["own_p2p_ports"]}
                                      | {n["p2p"] for n in cfg["nodes"]})
        for p in cfg["own_p2p_ports"]:
            taken |= {p - 1, p, p + 10}                     # API, P2P and bridge: test_3node_config.py N1 and N2
        cfg["listen"] = [p for p in range(low, high + 1) if p not in taken]
        cfg["relay_file"] = os.path.join(HERE, raw["relay_file"])
        if not (cfg["networks"] and cfg["nodes"] and cfg["p2p_ports"] and cfg["listen"]):
            raise ValueError("networks, nodes, p2p_ports and listen_range may not be empty")
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        return None, "%s is not usable: %s" % (os.path.basename(path), e if isinstance(e, ValueError) else repr(e))
    return cfg, ""


# ------------------------------------------------------------------ who is on our networks

def read_members(cfg, net):
    """([{id, name, host, online}], "") from the local tailscale client, or (None, why). Members of this network only: a
    machine shared in from somebody else's network, or an exit node for hire, is left out."""
    tool = cfg["tailscale"]
    cmd = (list(tool) if isinstance(tool, list) else [tool]) + (["--socket=" + net["socket"]] if net["socket"] else [])
    try:
        out = subprocess.run(cmd + ["status", "--json"], capture_output=True, encoding="utf-8", errors="replace",
                             timeout=20, creationflags=NO_WINDOW).stdout
        d = json.loads(out)
        if d.get("BackendState") != "Running":
            return None, "the local client is not connected"
        suffix = str((d.get("CurrentTailnet") or {}).get("MagicDNSSuffix") or "").strip(".").lower()
        mine = set((d.get("Self") or {}).get("TailscaleIPs") or ())
        members = []
        for p in (d.get("Peer") or {}).values():
            dns = str(p.get("DNSName") or "").strip(".").lower()
            if p.get("ShareeNode") or (suffix and dns and not dns.endswith("." + suffix)):
                continue
            host = next((ip for ip in p.get("TailscaleIPs") or () if _member_address(ip)), None)
            if host and host not in mine:
                members.append({"id": clean(p.get("ID") or p.get("HostName")), "name": clean(p.get("HostName")).lower(),
                                "host": host, "online": p.get("Online") is True})
        return members, ""
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError, TypeError) as e:
        return None, "the member list cannot be read (%s)" % type(e).__name__


def _member_address(ip):
    try:
        return isinstance(ip, str) and ipaddress.ip_address(ip) in MEMBERS
    except ValueError:
        return False


# ------------------------------------------------------------------ one connection

def _exactly(s, n):
    buf = b""
    while len(buf) < n:
        part = s.recv(n - len(buf))
        if not part:
            raise NoRoad("the local door closed")
        buf += part
    return buf


def dial(net, host, port):
    """A connection to host:port on this network: through its SOCKS door, or straight when it has a real adapter."""
    if net["socks"] is None:
        return socket.create_connection((host, port), timeout=DIAL_S)
    s = socket.create_connection(("127.0.0.1", net["socks"]), timeout=DIAL_S)
    try:
        s.sendall(b"\x05\x01\x00")
        if _exactly(s, 2) != b"\x05\x00":
            raise NoRoad("the local door wants a login")
        s.sendall(b"\x05\x01\x00\x01" + socket.inet_aton(host) + port.to_bytes(2, "big"))
        _, code, _, kind = _exactly(s, 4)
        if code:
            raise NoRoad("refused")
        # The rest of the door's answer is read to its end: one byte left over would sit in front of the node's answer.
        _exactly(s, {1: 4, 4: 16}.get(kind) or _exactly(s, 1)[0])
        _exactly(s, 2)
        return s
    except BaseException:
        s.close()
        raise


def ask(connect, from_index, nonce=None):
    """One BLOCK_REQUEST, one answer. p2p_port is left out on purpose: the core takes it as news about a peer and clears
    that peer's backoff, and over a road the sender's address is not ours."""
    msg = {"type": "BLOCK_REQUEST", "from_index": from_index, "node_id": "road-finder"}
    if nonce:
        msg["nonce"] = nonce
    end = time.monotonic() + ASK_S
    buf = bytearray()
    with connect() as s:
        s.sendall(json.dumps(msg).encode())
        s.shutdown(socket.SHUT_WR)
        while True:
            left = end - time.monotonic()
            if left <= 0:
                raise TimeoutError
            s.settimeout(left)
            part = s.recv(65536)
            if not part:
                break
            buf += part
            if len(buf) > MAX_REPLY:
                raise NoRoad("the answer is too long")
    if not buf:
        raise Silent("closed without an answer")
    try:
        reply = json.loads(buf)
    except (ValueError, RecursionError):
        raise NoRoad("the answer is not a node's") from None
    if not isinstance(reply, dict) or not isinstance(reply.get("blocks"), list):
        raise NoRoad("the answer is not a node's")
    return reply


def _height(reply):
    h = reply.get("height")
    return h if isinstance(h, int) and not isinstance(h, bool) and h > 0 else 0


def _first(reply, index):
    """The hash of block `index`, which has to be the first block of this answer."""
    b = reply["blocks"][0] if reply["blocks"] else None
    if not isinstance(b, dict) or isinstance(b.get("index"), bool) or b.get("index") != index \
            or not isinstance(b.get("hash"), str) or not b["hash"]:
        raise NoRoad("the answer is not a node's")
    return b["hash"]


class Chain:
    """Our own chain, as the local node gives it out. The measure for everybody else."""

    def __init__(self, port):
        self.connect = lambda: socket.create_connection(("127.0.0.1", port), timeout=DIAL_S)
        self.height = _height(ask(self.connect, FAR_AHEAD))
        if not self.height:
            raise NoRoad("the local node gives no height")
        self._hash = {}

    def hash(self, index):
        if index not in self._hash:
            try:
                self._hash[index] = _first(ask(self.connect, index), index)
            except (OSError, NoRoad) as e:
                raise Unjudged(why_not(e)) from None
        return self._hash[index]


def prove(connect, chain):
    """PROOF BEFORE USE. The last block that both sides have must be the same one; its hash stands on every block
    before it. Returns what the answer says about the far node, or raises."""
    top = chain.height - 1
    reply = ask(connect, top)
    if not reply["blocks"]:                                 # the far node is behind us: compare its own last block
        far = _height(reply)
        if not 0 < far <= top:
            raise NoRoad("the answer is not a node's")
        top = far - 1
        reply = ask(connect, top)
    if _first(reply, top) != chain.hash(top):
        raise NoRoad("another chain")
    return {"height": _height(reply), "version": clean(reply.get("v")), "core": clean(reply.get("src"))[:12]}


def leads_home(connect, own_ports):
    """True when the node behind `connect` is one of this machine's own. A node takes one nonce once: every own node is
    asked with a fresh nonce, then the road with the same one. No answer now, but an answer to a question without the
    nonce, means that the far end had seen it already. It costs one short row in each asked node for a day."""
    nonce = secrets.token_hex(16)
    for p in own_ports:
        try:
            ask(lambda: socket.create_connection(("127.0.0.1", p), timeout=DIAL_S), FAR_AHEAD, nonce)
        except (OSError, NoRoad):
            pass                                            # an own node that is down is not behind any road either
    try:
        ask(connect, FAR_AHEAD, nonce)
        return False
    except Silent:
        ask(connect, FAR_AHEAD)                             # silent here too = a failed check, and it raises
        return True


# ------------------------------------------------------------------ a road

def relay(a, b, idle):
    """Pass bytes both ways until both sides are done or nothing has moved for `idle` seconds."""
    other = {a: b, b: a}
    with selectors.DefaultSelector() as sel:
        for s in other:
            s.settimeout(idle)
            sel.register(s, selectors.EVENT_READ)
        while len(sel.get_map()):
            ready = sel.select(idle)
            if not ready:
                return
            for k, _ in ready:
                data = k.fileobj.recv(65536)
                if data:
                    other[k.fileobj].sendall(data)
                else:
                    sel.unregister(k.fileobj)
                    other[k.fileobj].shutdown(socket.SHUT_WR)


class Road:
    def __init__(self, net, host, port, listen):
        self.net, self.host, self.port, self.listen = net, host, port, listen
        self.room = threading.BoundedSemaphore(MAX_OPEN)
        self.live, self.lock, self.closed = set(), threading.Lock(), False
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):      # Windows: nobody may share the port
                self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:                                           # elsewhere a second listener is refused anyway
                self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.srv.bind(("127.0.0.1", listen))
            self.srv.listen(MAX_OPEN)
        except BaseException:
            self.srv.close()
            raise
        threading.Thread(target=self._accept, daemon=True).start()

    def connect(self):
        return dial(self.net, self.host, self.port)

    def _accept(self):
        while not self.closed:
            try:
                c, _ = self.srv.accept()
            except OSError:
                time.sleep(0.1)
                continue
            if self.room.acquire(blocking=False):
                threading.Thread(target=self._carry, args=(c,), daemon=True).start()
            else:
                c.close()

    def _carry(self, c):
        pair = {c}
        try:
            pair.add(self.connect())
            with self.lock:
                if self.closed:
                    return
                self.live |= pair
            relay(*pair, IDLE_S)
        except (OSError, NoRoad, ValueError):               # ValueError: close() took the socket away under select
            pass
        finally:
            with self.lock:
                self.live -= pair
            for s in pair:
                s.close()
            self.room.release()

    def close(self):
        with self.lock:
            self.closed = True
            live = list(self.live)
        for s in [self.srv] + live:
            try:
                s.shutdown(socket.SHUT_RDWR)                # on Linux close() alone does not wake accept()
            except OSError:
                pass
        self.srv.close()


# ------------------------------------------------------------------ the two private files

def _read(path):
    try:
        with open(path, encoding="utf-8", newline="") as fh:
            return fh.read()
    except FileNotFoundError:
        return None


def write_over(path, was, text):
    """Replace a file in one step, and only if it still holds what was read. What stood there before this program first
    wrote is kept as .before-roads, the version before this one as .prev-roads."""
    if text == (was or ""):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp-roads"
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    if _read(path) != was:
        raise ValueError("somebody else wrote it just now")
    if was is not None:
        if not os.path.exists(path + ".before-roads"):
            shutil.copy2(path, path + ".before-roads")
        shutil.copy2(path, path + ".prev-roads")
    for left in range(9, -1, -1):                           # Windows: a reader may have it open for a moment
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if not left:
                raise
            time.sleep(0.2)


def read_peer_line(path):
    """(text, entries). Raises ValueError for a file that is not one line of host:port: read as empty, the next write
    would wipe what a person put there (A579)."""
    text = _read(path)
    lines = (text or "").splitlines()
    if any(ln.strip() for ln in lines[1:]):
        raise ValueError("it holds more than its one line")
    entries = [p for p in (lines[0].strip().split(",") if lines else []) if p]
    if not all(ENTRY.fullmatch(p) for p in entries):
        raise ValueError("it holds something that is not host:port")
    return text, entries


def _is_mine(line):
    return line.rstrip().endswith(MARK) and line.startswith("127.0.0.1:")


def my_entries(cfg):
    return {ln.split()[0] for ln in (_read(cfg["relay_file"]) or "").splitlines() if _is_mine(ln)}


def write_files(cfg, want):
    """Make the files say `want` ({"127.0.0.1:port": note}) for the roads, and leave every other entry as it is.
    Returns (entries per peer file that now stand there, problems). Order: a relay is declared before a peer line names
    it and undeclared after, because an undeclared port is a fault to test_3node_config.py N2."""
    relay_file, problems, stand = cfg["relay_file"], [], {}
    try:
        was = _read(relay_file)
        lines = (was or "").splitlines()
        mine = {ln.split()[0] for ln in lines if _is_mine(ln)}
        others = [ln for ln in lines if not _is_mine(ln)]
        declared = {ln.split()[0] for ln in others if ln.strip() and not ln.lstrip().startswith("#")}

        def text(entries):
            return "".join(ln + "\n" for ln in others + ["%s  %s %s" % (e, want.get(e, "closed"), MARK)
                                                         for e in sorted(entries) if e not in declared])
        both = text(mine | set(want))
        write_over(relay_file, was, both)
    except (OSError, ValueError) as e:
        return {}, ["%s is left as it is: %s" % (os.path.basename(relay_file), _said(e))]
    for path in {n["peer_file"] for n in cfg["nodes"]}:
        try:
            old, entries = read_peer_line(path)
            new = [p for p in entries if p not in mine or p in want]
            for e in sorted(want):
                if e not in new:
                    if len(",".join(new + [e])) > MAX_PEER_LINE:
                        problems.append("%s is full (%d characters): %s is not added" % (
                            os.path.basename(path), MAX_PEER_LINE, e))
                    else:
                        new.append(e)
            if new != entries:
                write_over(path, old, ",".join(new) + "\n")
            stand[path] = set(new) & set(want)
        except (OSError, ValueError) as e:
            problems.append("%s is left as it is: %s" % (os.path.basename(path), _said(e)))
    if not problems:                                        # an entry that could not be taken out stays declared
        try:
            write_over(relay_file, both, text(want))
        except (OSError, ValueError) as e:
            problems.append("%s: %s" % (os.path.basename(relay_file), _said(e)))
    return stand, problems


def _said(e):
    return str(e) if type(e) is ValueError else type(e).__name__


# ------------------------------------------------------------------ telling the node

def held_by(node):
    """The "host:port" set in the node's own peer table; DOWN when nothing listens there (it is not running); None when
    it cannot be told."""
    try:
        c = http.client.HTTPConnection("127.0.0.1", node["api"], timeout=10)
        try:
            c.request("GET", "/peers")
            r = c.getresponse()
            return {"%s:%s" % (h, p) for h, p in json.loads(r.read())["peers"].values()} if r.status == 200 else None
        finally:
            c.close()
    except ConnectionRefusedError:
        return DOWN
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return None


def tell(node, ports):
    """Signed POST /peers for up to POSTS ports: {port: status}. It runs in a child process, so that the core's memory
    and the operator key are gone again when it ends."""
    job = json.dumps({"api": node["api"], "key": node["key"], "ports": ports})
    try:
        out = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.abspath(__file__), "--tell"], input=job,
                             capture_output=True, encoding="utf-8", errors="replace", timeout=180, cwd=HERE,
                             creationflags=NO_WINDOW).stdout
        said = [ln for ln in out.splitlines() if ln.startswith("ROADS ")]
        return {int(k): v for k, v in json.loads(said[-1][6:]).items()} if said else {}
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}


def _tell_child():
    job, done = json.load(sys.stdin), {}
    import covenant_client
    import covenant_unified_v8 as cov
    key, pem = covenant_client.load_key(job["key"]), covenant_client.pub_of_key(job["key"])
    for port in job["ports"]:
        raw = json.dumps({"peer_id": "peer_127.0.0.1_%d" % port, "host": "127.0.0.1", "port": port}).encode()
        try:
            c = http.client.HTTPConnection("127.0.0.1", job["api"], timeout=15)
            c.request("POST", "/peers", raw, dict(cov.sign_operator_request(key, pem, "POST", "/peers", raw),
                                                  **{"Content-Type": "application/json"}))
            done[port] = c.getresponse().status
            c.close()
        except (OSError, http.client.HTTPException) as e:
            done[port] = type(e).__name__
        if done[port] != 200:                               # 429, 401 or gone: the others would fare no better
            break
    print("ROADS " + json.dumps(done), flush=True)


# ------------------------------------------------------------------ the rounds

class Finder:
    def __init__(self, cfg, state_path, dry=False):
        self.cfg, self.state_path, self.dry = cfg, state_path, dry
        self.roads, self.home, self.posted, self.facts, self.busy_port = {}, {}, {}, {}, False
        try:
            self.state = json.loads(_read(state_path) or "{}")
            self.known = self.state.setdefault("roads", {})
            self.events = self.state.setdefault("events", [])
            for v in self.known.values():
                _port(v["listen"], "listen")
                v["fails"] + v["dropped_at"] + v["port"], v["machine"], v["network"], v["member"]["id"]
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise SystemExit("%s cannot be read (%s). Move it aside to start afresh." % (
                os.path.basename(state_path), type(e).__name__)) from None

    def note(self, text):
        self.events.append(time.strftime("%Y-%m-%d %H:%M ") + text)
        del self.events[:-50]

    @staticmethod
    def title(r):
        return "%s port %d over %s" % (r["machine"], r["port"], r["network"])

    def drop(self, key, why):
        r = self.known[key]
        if key in self.roads:
            self.roads.pop(key).close()
        if not r["dropped_at"]:
            r["dropped_at"] = time.time()
            self.note("dropped: %s (%s)" % (self.title(r), why))

    def candidates(self, out):
        """{key: (net, member, port)} to ask this round, from the member lists and nowhere else."""
        found = {}
        for net in self.cfg["networks"]:
            members, why = read_members(self.cfg, net)
            if members is None:
                out.append("network %s: %s" % (net["name"], why))
                for key, road in self.roads.items():        # what is open is still checked at its known address
                    if road.net["name"] == net["name"]:
                        found[key] = (net, dict(self.known[key]["member"], host=road.host), road.port)
                continue
            for m in members:
                for port in self.cfg["p2p_ports"]:
                    key = "%s|%s|%d" % (net["name"], m["id"], port)
                    if m["online"] or not self.known.get(key, {"dropped_at": 1})["dropped_at"]:
                        found[key] = (net, m, port)
            here = {m["id"] for m in members}
            for key, r in self.known.items():               # taken off the network = closed now, not after 3 checks
                if r["network"] == net["name"] and r["member"]["id"] not in here:
                    self.drop(key, "no longer a member of the network")
        names = {n["name"] for n in self.cfg["networks"]}
        for key, r in self.known.items():
            if r["network"] not in names or r["port"] not in self.cfg["p2p_ports"]:
                self.drop(key, "no longer in ops/roads.json")
        return found

    def pick_port(self, key):
        """(loopback port, road to forget or None): the road's own port if it had one, else a free one, else that of the
        road that has been down longest (the node already holds that port as a peer, so nothing new has to be told)."""
        if key in self.known:
            return self.known[key]["listen"], None
        foreign = set()
        for path in [self.cfg["relay_file"]] + [n["peer_file"] for n in self.cfg["nodes"]]:
            for ln in (_read(path) or "").splitlines():
                if not _is_mine(ln):
                    foreign |= {int(p) for p in re.findall(r"127\.0\.0\.1:(\d{1,5})\b", ln)}
        used = {r["listen"] for r in self.known.values()}
        if len(used) < MAX_ROADS:
            # A port that any line names and this program does not know is left alone, whoever wrote it.
            for p in self.cfg["listen"]:
                if p not in used and p not in foreign and _is_free(p):
                    return p, None
        down = sorted((r["dropped_at"], k) for k, r in self.known.items() if r["dropped_at"] and k not in self.facts)
        return (self.known[down[0][1]]["listen"], down[0][1]) if down else (None, None)

    def round(self):
        """One pass. Returns the report as lines."""
        out, self.busy_port, self.facts = [], False, {}
        found = self.candidates(out)
        chain = None
        for n in self.cfg["nodes"]:
            try:
                chain = Chain(n["p2p"])
                break
            except (OSError, NoRoad) as e:
                out.append("node %s here gives no chain to compare with: %s" % (n["name"], why_not(e)))
        if chain is None:
            out.append("nothing is judged this round; open roads stay as they are")
        else:
            self.judge(found, chain, out)
        if not self.dry:
            self.save()
            self.tell_nodes(out)
            self.save()
        return self.report(out)

    def judge(self, found, chain, out):
        def one(key):
            net, m, port = found[key]
            try:
                return key, prove(lambda: dial(net, m["host"], port), chain), ""
            except (OSError, NoRoad) as e:
                return key, None, why_not(e)
            except Unjudged:
                return key, None, None
        good, silent = self.facts, {}
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            for key, facts, why in pool.map(one, sorted(found)):
                net, m, port = found[key]
                r = self.known.get(key)
                if facts:
                    good[key] = facts
                    continue
                if why is None:
                    out.append("not judged: %s port %d over %s: no block of our own to compare" % (m["name"], port,
                                                                                                net["name"]))
                    continue
                silent.setdefault((m["name"], net["name"], why), []).append(port)
                if r and not r["dropped_at"]:
                    r["fails"] += 1
                    if r["fails"] >= FAILS:
                        self.drop(key, "%d failed checks in a row, last: %s" % (FAILS, why))
        for (name, net, why), ports in sorted(silent.items()):
            out.append("no road: %s over %s, port %s: %s" % (name, net, ", ".join(map(str, ports)), why))

        def target(key):
            return found[key][1]["name"], found[key][2]
        count, rank, queue = {}, {}, []
        for key, r in self.known.items():
            if not r["dropped_at"]:
                count[(r["machine"], r["port"])] = count.get((r["machine"], r["port"]), 0) + 1
        for key in sorted(good, key=lambda k: (k not in self.known, k)):
            if key in self.roads:                           # it stands and it answered
                self.known[key]["fails"] = 0
                self.roads[key].host = found[key][1]["host"]
                continue
            rank[target(key)] = rank.get(target(key), count.get(target(key), 0)) + 1
            r = self.known.get(key)
            queue.append((not (r and not r["dropped_at"]), rank[target(key)], key))
        for new, _, key in sorted(queue):                   # every far port gets a first road before one gets a second
            net, m, port = found[key]
            if new and count.get(target(key), 0) >= MAX_PER_TARGET:
                out.append("not opened: %s port %d over %s: %d roads there already" % (m["name"], port, net["name"],
                                                                                      MAX_PER_TARGET))
                continue
            if self.open(key, net, m, port, out) and new:
                count[target(key)] = count.get(target(key), 0) + 1

    def open(self, key, net, m, port, out):
        what = "%s port %d over %s" % (m["name"], port, net["name"])
        if time.time() - self.home.get(key, 0) < LOOP_AGAIN_S:
            out.append("no road: %s: it leads back to this machine" % what)
            return False
        if not self.dry:
            try:
                if leads_home(lambda: dial(net, m["host"], port), self.cfg["own_p2p_ports"]):
                    self.home[key] = time.time()
                    out.append("no road: %s: it leads back to this machine" % what)
                    if key in self.known:
                        self.drop(key, "it leads back to this machine")
                    return False
            except (OSError, NoRoad) as e:
                out.append("no road: %s: %s on the second question" % (what, why_not(e)))
                return False
        try:
            listen, forget = self.pick_port(key)
        except (OSError, ValueError) as e:
            out.append("not opened: %s: a private file cannot be read (%s)" % (what, type(e).__name__))
            return False
        if listen is None:
            out.append("not opened: %s: no loopback port left (at most %d roads)" % (what, MAX_ROADS))
            return False
        if self.dry:
            out.append("would open: 127.0.0.1:%d -> %s (not asked in a dry run: whether it leads back here)" % (
                listen, what))
            self.known.setdefault(key, {"listen": listen, "dropped_at": 0, "machine": m["name"], "port": port,
                                        "network": net["name"], "member": m, "fails": 0})
            return True
        before = self.known.get(key)
        try:
            road = Road(net, m["host"], port, listen)
        except OSError as e:
            self.busy_port = True
            out.append("not opened: %s: port %d here is busy (%s)" % (what, listen, type(e).__name__))
            return False
        self.known.pop(forget, None)
        self.roads[key] = road
        self.known[key] = {"listen": listen, "machine": m["name"], "port": port, "network": net["name"], "fails": 0,
                           "dropped_at": 0, "member": {"id": m["id"], "name": m["name"]}}
        if before is None or before["dropped_at"]:
            self.note("%s: %s" % ("opened" if before is None else "back", what))
        return True

    def tell_nodes(self, out):
        """Files first, then the node: a peer that no file names is an UNEXPECTED PEER to the watchdog."""
        held = {n["name"]: held_by(n) for n in self.cfg["nodes"]}
        by_entry = {"127.0.0.1:%d" % r["listen"]: r for r in self.known.values()}
        want = {e: self.title(r) for e, r in by_entry.items() if not r["dropped_at"]}
        try:
            for e in my_entries(self.cfg) - set(want):      # down, or from a lost state file: kept while a node holds it
                if any(h is None or e in h for h in held.values()):
                    want[e] = (self.title(by_entry[e]) if e in by_entry else "an earlier road") + " (down now)"
        except (OSError, ValueError):
            pass                                            # write_files says so below
        stand, problems = write_files(self.cfg, want)
        out += problems
        open_now = {"127.0.0.1:%d" % r.listen for r in self.roads.values()}
        for n in self.cfg["nodes"]:
            have = held[n["name"]]
            if have is None or have is DOWN:
                out.append("node %s is not told now: %s" % (n["name"], "it is not running" if have is DOWN else
                                                            "its peer list cannot be read"))
                continue
            todo = sorted(int(e.rsplit(":", 1)[1]) for e in (stand.get(n["peer_file"], set()) & open_now) - have)
            while todo:
                last = self.posted.get(n["name"])
                if last is not None:
                    time.sleep(max(0.0, last + WINDOW_S - time.monotonic()))
                batch, todo = todo[:POSTS], todo[POSTS:]
                done = tell(n, batch)
                self.posted[n["name"]] = time.monotonic()
                ok = [p for p in batch if done.get(p) == 200]
                out.append("node %s told of %d new road(s)" % (n["name"], len(ok)))
                if len(ok) < len(batch):
                    bad = [v for v in done.values() if v != 200]
                    out.append("node %s did not take %d: %s; asked again next round" % (
                        n["name"], len(batch) - len(ok), bad[0] if bad else "the signing step gave no answer"))
                    break

    def save(self):
        write_over_state(self.state_path, json.dumps(self.state, indent=1, sort_keys=True))

    def report(self, out):
        lines = ["%s: %d road(s) open, %d down" % (time.strftime("%Y-%m-%d %H:%M"), len(self.roads), sum(
            1 for r in self.known.values() if r["dropped_at"]))]
        for key, road in sorted(self.roads.items(), key=lambda kv: kv[1].listen):
            r, f = self.known[key], self.facts.get(key)
            lines.append("open: 127.0.0.1:%d -> %s (%s); which node: unknown; %s" % (
                road.listen, self.title(r), _mask_host("%s:%d" % (road.host, road.port)),
                "height %(height)d, version %(version)s, core %(core)s" % f if f
                else "no answer this round, %d failed check(s)" % r["fails"]))
        return lines + out + ["lately: " + e for e in self.events[-5:]]


def _is_free(port):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False


def write_over_state(path, text):
    """This program's own two files: one step, no older copy."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text + "\n")
    os.replace(path + ".tmp", path)


def say(lines):
    if sys.stdout is not None:                              # pythonw has none
        print("\n".join(lines), flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description="find and keep this machine's roads to the other covenant nodes")
    ap.add_argument("--config", default=CONFIG)
    ap.add_argument("--once", action="store_true", help="one round, then stop (with --dry)")
    ap.add_argument("--dry", action="store_true", help="say what it would do; change nothing (with --once)")
    ap.add_argument("--tell", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if a.tell:
        _tell_child()
        return 0
    if a.once != a.dry:
        ap.error("--once and --dry go together: roads end with the program, so a real single round would tell the node "
                 "about roads that are already gone")
    cfg, why = load_config(a.config)
    if cfg is None:
        say([why])
        return 0 if not os.path.exists(a.config) else 2
    folder = os.path.dirname(os.path.abspath(a.config))
    state = os.path.join(folder, "roads_state.json")
    if a.dry:
        say(["DRY RUN: nothing is changed"] + Finder(cfg, state, dry=True).round())
        return 0
    lock = covenant_oslock.acquire(os.path.join(folder, "roads.lock"))
    if lock is None:
        say(["another copy is running"])
        return 1
    finder = Finder(cfg, state)
    try:
        while True:
            try:
                lines = finder.round()
                write_over_state(os.path.join(folder, "roads_report.txt"), "\n".join(lines))
                say(lines)
            except Exception as e:                          # noqa: BLE001 -- the open roads must outlive one bad round
                say(["this round broke off: %s" % type(e).__name__])
            time.sleep(RETRY_BIND_S if finder.busy_port else EVERY_S * random.uniform(0.85, 1.15))
    except KeyboardInterrupt:
        return 0
    finally:
        for road in finder.roads.values():
            road.close()
        covenant_oslock.release(lock)


if __name__ == "__main__":
    sys.exit(main())
