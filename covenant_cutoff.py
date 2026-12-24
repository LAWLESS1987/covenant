#!/usr/bin/env python3
"""covenant_cutoff.py -- "heard 5 of 8": how many of the machines this one should hear from it has heard from lately,
and "cut off" or "partly cut off" when that is so. It reports and does nothing else.

WHY (A593, 2026-12-24). A node says how many peers it HAS, never how many it SHOULD have, so a node that lost half of
the network, or never had it, looks healthy. The idea was written and tested on 2026-08-24 and never brought in.

WHERE THE NUMBERS COME FROM. Two pages this machine's own nodes already publish on 127.0.0.1: /health (`mesh.heard_s_ago`,
the seconds since each peer last answered or spoke) and /mycelium (the links set up, and how long the node has been up).
No other machine is asked, nothing is sent to a peer, no peer is added and nothing is written. It is never an input to a
verdict, a gate, a link weight or a prompt.

THE LIST is ops/expected_machines.txt, written by the operator, kept on this machine (gitignored: it holds addresses).
ops/expected_machines.example.txt is the pattern. Without it the answer is "unknown: no list", never "all heard".

"HEARD" is an answer or a greeting from that address in the last LIMIT_S seconds. Being on the peer list is not enough.
LIMIT_S is 180. Nodes greet each other every 120 s; one side's answer can take 15 s more (three tries of 5 s). MEASURED:
on 2026-12-24 the longest silence between two answers was 134 s, in 45 minutes of the real nodes (1,385 of them, 42 pairs),
and 120 s in 21,697 readings the watchdog kept from 13 to 24 December. A cut must be said within two rounds, 240 s.

WHAT IT CANNOT SEE
  * Which half is the main one. Half a network sees the other half missing, and the other half sees the same.
  * Who answered. "Heard" means a node answered at that address, not that its identity was checked.
  * Why a machine is silent: switched off, asleep, stopped or unplugged all look the same from here.
  * For up to one round (two minutes) after this machine sleeps or its clock is set forward, a loss that is not there:
    every reading is old until the next greeting. Where this machine runs several nodes that hear each other, that is
    noticed and said as "cannot tell".
  * That the road is back, at once: a node waits longer and longer before it tries a silent peer again, up to an hour
    (simulated: 24 minutes in the middle case). Until then it really has not heard, and says so.
Ask once a minute at most: a node answers 20 questions a minute from this computer, all askers together.

Run:  python covenant_cutoff.py            the sentence, with the machines' names
      python covenant_cutoff.py --count    numbers only, no names
      python covenant_cutoff.py --json     everything, for a page to draw
Exit code: 0 all heard, 1 cut off or partly cut off, 2 unknown.   Public domain, stdlib only.
"""
import argparse
import datetime
import ipaddress
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIST = os.environ.get("COVENANT_EXPECTED_MACHINES") or os.path.join(HERE, "ops", "expected_machines.txt")
MACHINE = os.environ.get("COVENANT_MACHINE_PROFILE") or os.path.join(HERE, "ops", "machine.json")
OWN_PORTS = (5000, 5020, 5060)      # the PC this was written for; another machine names its own in ops/machine.json

LIMIT_S = 180.0                     # one greeting round is 120 s; two rounds are 240 s
CLOCK_SLACK_S = 5.0                 # an age below minus this means this machine's clock was set back
MAX_LIST_BYTES = 64 * 1024
MAX_ANSWER_BYTES = 4 << 20
READ_BUDGET_S = 10.0

ALL, PART, CUT, UNKNOWN = "all heard", "partly cut off", "cut off", "unknown"

WHY = {
    "no_list": "no list of machines on this computer, so I cannot say who is missing",
    "list_unreadable": "the list of machines is there and could not be opened",
    "list_damaged": "the list of machines is damaged, so I do not use any of it",
    "all_off": "every machine on the list is marked off on purpose, so there is nobody to listen for",
    "own_nodes_unreadable": "ops/machine.json does not say which nodes are mine in a way I can read",
    "own_node_silent": "a node of mine on this computer does not answer me; that says nothing about the others",
    "own_node_busy": "a node of mine on this computer is up and too busy to answer me; ask again in a minute",
    "own_node_old": "a node of mine on this computer does not publish when it last heard each peer",
    "just_started": "a node of mine on this computer started a moment ago and has not had time to hear everyone",
    "clock": "this computer's clock was set back, so I cannot tell how old some answers are",
    "not_listening": "my nodes have not even heard each other on this computer, so the fault is here: it slept, its "
                     "clock jumped or they stopped listening",
}
ONE_SIDE = ("This is one side only: from here I cannot tell which part of the network is the main one, and the machines "
            "I do not hear may be saying the same about me.")
WAITING = ("My node waits longer before each new try at a silent machine, up to an hour, so this can last a while after "
           "the road is back.")


# ------------------------------------------------------------------------------------------------ the list

def is_loopback(host):
    if str(host).lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(str(host)).is_loopback
    except ValueError:
        return False


def _address(text):
    """(host, port or None), or None when it is not an address."""
    m = re.fullmatch(r"([A-Za-z0-9](?:[A-Za-z0-9.\-]*[A-Za-z0-9])?)(?::(\d{1,5}))?", text.strip())
    if not m:
        return None
    host, port = m.group(1).lower(), m.group(2)
    if re.fullmatch(r"[\d.]+", host):
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return None
    if port is not None and not 1 <= int(port) <= 65535:
        return None
    return host, (None if port is None else int(port))


def parse_list(text):
    """(entries, problems). One problem anywhere and the caller must use none of it: half a list would call a cut-off
    node whole. A problem names the line NUMBER and never repeats the line, which may hold an address."""
    entries, problems, count, names = [], [], None, set()
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        name, eq, rest = line.partition("=")
        name, rest = " ".join(name.split()), rest.strip()
        if not eq or not rest or not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _\-]{0,39}", name):
            problems.append("line %d is not 'name = address'" % n)
            continue
        if name.lower() == "count":
            if count is not None or not re.fullmatch(r"\d{1,4}", rest):
                problems.append("line %d: 'count' must be one number, given once" % n)
            else:
                count = int(rest)
            continue
        where, semi, mark = rest.partition(";")
        off_until = None
        if semi:
            m = re.fullmatch(r"off\s+until\s+(\d{4}-\d{2}-\d{2})", mark.strip().lower())
            try:
                off_until = datetime.date.fromisoformat(m.group(1)) if m else None
            except ValueError:
                off_until = None
            if off_until is None:
                problems.append("line %d: after ';' only 'off until YYYY-MM-DD' is understood" % n)
        addrs = [_address(a) for a in where.split(",")]
        if None in addrs:
            problems.append("line %d has an address that cannot be read" % n)
            continue
        if any(is_loopback(h) and p is None for h, p in addrs):
            problems.append("line %d: an address on this same computer needs its port" % n)
        if all(is_loopback(h) for h, _p in addrs):
            problems.append("line %d has only addresses on this same computer, which cannot show that the outside is "
                            "reachable" % n)
        if name.lower() in names:
            problems.append("line %d repeats a name" % n)
        names.add(name.lower())
        entries.append({"name": name, "addrs": addrs, "off_until": off_until})
    ports = {}
    for i, e in enumerate(entries):
        for h, p in e["addrs"]:
            ports.setdefault(h, []).append((p, i))
    for used in ports.values():                   # one host may carry two machines only if every port says which
        if len({i for _p, i in used}) > 1 and (any(p is None for p, _i in used) or len({p for p, _i in used}) < len(used)):
            problems.append("two machines share an address, so one would be taken for the other")
    if count is None:
        problems.append("there is no 'count = N' line, so a list cut short could not be noticed")
    elif count != len(entries):
        problems.append("it says count = %d and %d machine(s) could be read" % (count, len(entries)))
    if not entries:
        problems.append("it names no machine")
    return entries, problems


def load_list(path=None):
    """(entries, why, problems). `why` is None when the list can be used."""
    try:
        with open(path or LIST, "rb") as fh:
            raw = fh.read(MAX_LIST_BYTES + 1)
    except FileNotFoundError:
        return [], "no_list", []
    except OSError as e:
        return [], "list_unreadable", [type(e).__name__]
    if len(raw) > MAX_LIST_BYTES:
        return [], "list_damaged", ["it is larger than %d bytes" % MAX_LIST_BYTES]
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], "list_damaged", ["it is not plain UTF-8 text"]
    entries, problems = parse_list(text)
    return ([], "list_damaged", problems) if problems else (entries, None, [])


# ------------------------------------------------------------------------------------------------ my own nodes

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _get_own(port, page, deadline):
    """The JSON at this computer's own port. No proxy, no redirect: whatever listens there cannot send this elsewhere."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    got = b""
    with opener.open("http://127.0.0.1:%d%s" % (port, page), timeout=5) as r:
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("not finished in time")
            part = r.read1(65536)
            if not part:
                return json.loads(got.decode("utf-8"))
            got += part
            if len(got) > MAX_ANSWER_BYTES:
                raise ValueError("answer too large")


def _number(x):
    return not isinstance(x, bool) and isinstance(x, (int, float)) and math.isfinite(x)


def reading_of(health, topology):
    """What one node publishes, in the shape judge() reads: {"rows": [(host, port, age)], "links": [(host, port)],
    "uptime", "waiting"}, or {"fault": ...}. A port of None is a caller whose port the node does not know (host:?)."""
    mesh = health.get("mesh") if isinstance(health, dict) else None
    ages = mesh.get("heard_s_ago") if isinstance(mesh, dict) else None
    if not isinstance(ages, dict):
        return {"fault": "own_node_old"}
    if not isinstance(topology, dict) or not _number(topology.get("uptime_seconds")):
        return {"fault": "own_node_old"}
    links = {}
    for ln in topology.get("links") if isinstance(topology.get("links"), list) else []:
        if isinstance(ln, dict) and _number(ln.get("port")):
            links[str(ln.get("peer_id"))] = (str(ln.get("host")).lower(), int(ln["port"]))
    rows = []
    for key, age in ages.items():
        if not _number(age):
            continue
        where = links.get(str(key))
        if where is None:
            m = re.fullmatch(r"peer_(.+)_(\d+)", str(key)) or re.fullmatch(r"(.+):(\d+|\?)", str(key))
            if not m:
                continue
            where = (m.group(1).lower(), None if m.group(2) == "?" else int(m.group(2)))
        rows.append((where[0], where[1], float(age)))
    waiting = health.get("dead_peers")
    return {"rows": rows, "links": sorted(set(links.values())), "uptime": float(topology["uptime_seconds"]),
            "waiting": int(waiting) if _number(waiting) else 0}


def own_ports(path=None):
    """The ports of this machine's own nodes, or None when the file that should say so cannot be read."""
    try:
        with open(path or MACHINE, encoding="utf-8-sig") as fh:
            own = json.load(fh).get("own_nodes")
    except FileNotFoundError:
        return list(OWN_PORTS)
    except (OSError, ValueError, AttributeError, RecursionError):
        return None
    if not isinstance(own, dict) or not own:
        return None
    ports = list(own.values())
    return ports if all(type(p) is int and 1 <= p <= 65535 for p in ports) else None


def read_nodes(ports):
    out, deadline = {}, time.monotonic() + READ_BUDGET_S
    for p in ports:
        try:
            out[p] = reading_of(_get_own(p, "/health", deadline), _get_own(p, "/mycelium", deadline))
        except urllib.error.HTTPError as e:
            out[p] = {"fault": "own_node_busy" if e.code == 429 else "own_node_silent"}
        except (OSError, ValueError, RecursionError):      # URLError and TimeoutError are OSErrors
            out[p] = {"fault": "own_node_silent"}
    return out


# ------------------------------------------------------------------------------------------------ the judgement

def _is_at(entry, host, port, alone):
    """Does an address belong to this machine on the list? `alone`: hosts that only one machine on the list uses."""
    for h, p in entry["addrs"]:
        if h != host:
            continue
        if p == port:
            return True
        if not is_loopback(h) and (p is None or (port is None and h in alone)):
            return True
    return False


def judge(entries, nodes, limit_s=LIMIT_S, today=None):
    """entries from load_list, nodes from read_nodes. Pure: no clock but `today`, no network, no file."""
    today = today or datetime.date.today()
    users = {}
    for e in entries:
        for h in {h for h, _p in e["addrs"]}:
            users[h] = users.get(h, 0) + 1
    alone = {h for h, n in users.items() if n == 1}
    good = {k: v for k, v in nodes.items() if "fault" not in v}
    faults = [v["fault"] for v in nodes.values() if "fault" in v]
    machines, beside = [], []
    for e in entries:
        ages = [a for v in good.values() for h, p, a in v["rows"] if _is_at(e, h, p, alone)]
        known = [max(0.0, a) for a in ages if a >= -CLOCK_SLACK_S]
        age = min(known) if known else None
        status = ("heard" if age is not None and age <= limit_s else "clock" if len(known) < len(ages)
                  else "silent" if ages else "never")
        machines.append({"name": e["name"], "status": status, "age_s": None if age is None else round(age, 1),
                         "linked": any(_is_at(e, h, p, alone) for v in good.values() for h, p in v["links"]),
                         "off_until": e["off_until"].isoformat() if e["off_until"] else None,
                         "off": bool(e["off_until"] and today <= e["off_until"])})
    for v in good.values():                       # the nodes on this same computer: they show that mine is listening
        beside += [a for h, p, a in v["rows"] if is_loopback(h) and not any(_is_at(e, h, p, alone) for e in entries)]
    counted = [m for m in machines if not m["off"]]
    missing = [m for m in counted if m["status"] != "heard"]
    heard = len(counted) - len(missing)
    out = {"state": UNKNOWN, "why": None, "heard": heard, "of": len(counted), "machines": machines, "limit_s": limit_s,
           "own_nodes": len(nodes), "own_nodes_read": len(good), "waiting": sum(v["waiting"] for v in good.values())}
    if not counted:
        out.update(why="all_off", heard=None, of=None)
    elif not good:
        out.update(why=next((f for f in ("own_node_silent", "own_node_busy", "own_node_old") if f in faults),
                            "own_node_silent"), heard=None)
    elif not missing:
        out["state"] = ALL
    elif faults:
        out["why"] = faults[0]                    # the node that did not answer may be the one that hears them
    elif any(v["uptime"] < 0 for v in good.values()):
        out["why"] = "clock"                      # "up since later than now"
    elif any(v["uptime"] < limit_s for v in good.values()):
        out["why"] = "just_started"
    elif beside and all(not -CLOCK_SLACK_S <= a <= limit_s for a in beside):
        out["why"] = "not_listening"
    elif all(m["status"] == "clock" for m in missing):
        out["why"] = "clock"
    else:
        out["state"] = PART if heard or any(m["status"] == "clock" for m in missing) else CUT
    return out


def read(list_path=None, ports=None, limit_s=LIMIT_S, today=None):
    """The whole reading. Without a usable list no node is even asked."""
    entries, why, problems = load_list(list_path)
    if why is None and ports is None:
        ports = own_ports()
        why = "own_nodes_unreadable" if ports is None else None
    if why is not None:
        return {"state": UNKNOWN, "why": why, "problems": problems, "heard": None, "of": None, "machines": [],
                "limit_s": limit_s}
    return judge(entries, read_nodes(ports), limit_s, today)


# ------------------------------------------------------------------------------------------------ in words

def _ago(s):
    return "%d s" % s if s < 120 else "%d min" % (s // 60) if s < 7200 else "%d h" % (s // 3600)


def headline(r):
    """One line, no names: safe to show anywhere."""
    if r["state"] == UNKNOWN and r["heard"] is None:
        return "unknown: " + WHY[r["why"]]
    n = "heard %d of %d" % (r["heard"], r["of"])
    if r["state"] == UNKNOWN:
        return n + ", the rest unknown: " + WHY[r["why"]]
    return n if r["state"] == ALL else n + " -- " + r["state"]


def say(r):
    lines = [headline(r)] + ["  " + p for p in r.get("problems") or []]
    for m in r["machines"]:
        if m["off"]:
            lines.append("  %s: marked off until %s, not counted%s" % (m["name"], m["off_until"], (
                "; but it answers, so the mark should go") if m["status"] == "heard" else ""))
        elif m["status"] != "heard":
            what = ("last heard %s ago" % _ago(m["age_s"]) if m["age_s"] is not None else
                    "not known when it was last heard" if m["status"] == "clock" else
                    "not heard since my nodes started" if m["linked"] else
                    "never heard, and no link to it is set up here")
            if m["off_until"]:
                what += "; its off mark ended on " + m["off_until"]
            lines.append("  %s: %s" % (m["name"], what))
    if r["state"] in (PART, CUT):
        lines.append(ONE_SIDE)
        if r.get("waiting"):
            lines.append(WAITING)
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description="How many of the machines I should hear from have I heard from lately?")
    ap.add_argument("--list", default=None, help="another list than ops/expected_machines.txt")
    ap.add_argument("--ports", default="", help="this machine's own node ports, comma separated")
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--count", action="store_true", help="numbers only, no names")
    how.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        ports = [int(p) for p in a.ports.split(",")] if a.ports else None
    except ValueError:
        ap.error("--ports takes numbers, comma separated")
    r = read(a.list, ports)
    print(json.dumps(r, indent=1) if a.json else headline(r) if a.count else say(r))
    return {ALL: 0, UNKNOWN: 2}.get(r["state"], 1)


if __name__ == "__main__":
    sys.exit(main())
