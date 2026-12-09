"""Break tools/route_census.py on purpose, one way at a time, in a temp copy, and see which RC1 checks go red.
A mutation that leaves RC1 green is a hole in the test. Usage: python tools/rc1_mutate.py   (a few minutes;
writes only to temp folders; loopback only)
"""
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mod = io.open(os.path.join(SRC, "tools", "route_census.py"), encoding="utf-8").read()

MUTATIONS = [
    ("a port that only accepts is counted as a road",
     'COUNTED = ("REPLY",)', 'COUNTED = ("REPLY", "ACCEPT")'),
    ("a connection that said nothing is counted as a road",
     'COUNTED = ("REPLY",)', 'COUNTED = ("REPLY", "SILENT")'),
    ("tries are counted, not roads",
     '        if any(x in COUNTED for x in results):\n            s["counted"] += 1\n',
     '        if any(x in COUNTED for x in results):\n            s["counted"] += sum(1 for x in results if x in COUNTED)\n'),
    ("a health request that got nothing back reads as a reply",
     '    if not raw:\n        return out("SILENT")\n    head, sep, body',
     '    if not raw:\n        return out("REPLY", height=0)\n    head, sep, body'),
    ("a height that is `true` passes as a height",
     ' \\\n            or isinstance(d.get("chain_height"), bool) or d["chain_height"] < 0 or not d.get("node_id"):',
     ' \\\n            or d["chain_height"] < 0 or not d.get("node_id"):'),
    ("a negative height passes as a height (health)",
     ' or d["chain_height"] < 0 or not d.get("node_id"):', ' or not d.get("node_id"):'),
    ("a negative height passes as a height (peer port)",
     ' or isinstance(h, bool) or h < 0 or not isinstance(d.get("blocks"), list):', ' or isinstance(h, bool) or not isinstance(d.get("blocks"), list):'),
    ("the block frame carries p2p_port again (a node files it as contact)",
     'BLOCK_FRAME = {"type": "BLOCK_REQUEST", "from_index": BLOCK_FROM}', 'BLOCK_FRAME = {"type": "BLOCK_REQUEST", "from_index": BLOCK_FROM, "p2p_port": 0}'),
    ("the block frame carries a nonce (a node stores it)",
     'BLOCK_FRAME = {"type": "BLOCK_REQUEST", "from_index": BLOCK_FROM}', 'BLOCK_FRAME = {"type": "BLOCK_REQUEST", "from_index": BLOCK_FROM, "nonce": "x"}'),
    ("a label may be the machine's host name",
     '        if str(lab).lower() in hosts:', '        if False:'),
    ("a node answering 500 passes as a reply",
     '    if status != 200 or not isinstance(d, dict)', '    if not isinstance(d, dict)'),
    ("any JSON on the health door passes as a node",
     '    if status != 200 or not isinstance(d, dict) or not isinstance(d.get("chain_height"), int) \\\n'
     '            or isinstance(d.get("chain_height"), bool) or d["chain_height"] < 0 or not d.get("node_id"):\n        return out("NOT_A_NODE")\n',
     '    if status != 200 or not isinstance(d, dict):\n        return out("NOT_A_NODE")\n    d.setdefault("chain_height", 0)\n'),
    ("a peer port that hung up without a word reads as a reply",
     '    if not buf:\n        return out("SILENT")\n    if late:',
     '    if not buf:\n        return out("REPLY", height=0)\n    if late:'),
    ("anything on the peer port passes as a node",
     '    except (ValueError, UnicodeDecodeError):\n        return out("NOT_A_NODE")\n    h = d.get("height") if isinstance(d, dict) else None\n',
     '    except (ValueError, UnicodeDecodeError):\n        return out("REPLY", height=0)\n    h = d.get("height") if isinstance(d, dict) else None\n'),
    ("the block request carries an index a node records as an anomaly",
     'BLOCK_FROM = 2 ** 62 ', 'BLOCK_FROM = -1      '),
    ("the block request is not the node's message",
     'BLOCK_FRAME = {"type": "BLOCK_REQUEST", "from_index": BLOCK_FROM}', 'BLOCK_FRAME = {"type": "PING", "from_index": BLOCK_FROM}'),
    ("the report is never checked for addresses",
     '    if IPV4.search(text):\n        return "something shaped like an IPv4 address"\n    return None',
     '    if False:\n        return "x"\n    return None'),
    ("a short host name in a report is not noticed",
     '        if s and (s in text if len(s) >= 6 else', '        if len(s) >= 6 and (s in text if len(s) >= 6 else'),
    ("an address may be a road's name",
     '            if not NAME_OK.match(str(road)) or IPV4.search(str(road)):', '            if False:'),
    ("no map reads as a clean run",
     '    except MapError as e:\n        print("NOT MEASURED: %s" % e)\n        return 2\n',
     '    except MapError as e:\n        print("NOT MEASURED: %s" % e)\n        return 0\n'),
    ("unknown peers read as zero",
     '    api = m.get("self_api")\n    if not isinstance(api, str) or not api.strip():\n        return None\n',
     '    api = m.get("self_api")\n    if not isinstance(api, str) or not api.strip():\n        return 0\n'),
    ("peers off the map are not counted",
     '    return len({a for a in seen if a not in known and a not in ("127.0.0.1", "localhost", "::1")})',
     '    return 0'),
    ("a pair nobody measured reads as zero",
     '            v = "-" if t == f else pairs[f].get(t, "?")', '            v = "-" if t == f else pairs[f].get(t, 0)'),
    ("--require never fails",
     '    if a.require and below(rec["summary"], a.require):\n        return 1\n', ''),
    ("a far end that trickles bytes for ever holds the tool (no deadline on the exchange)",
     '        left = deadline - time.perf_counter()\n        if left <= 0:\n            return buf, True\n',
     '        left = 0.4\n'),
    ("a far end still sending at the deadline counts as a node",
     '    if late:                                   # it was still sending at the deadline: not an answer in time\n        return out("LATE")\n',
     ''),
    ("the read gets the whole limit again after the connect used some",
     '        buf, late = _read_all(s, t0 + timeout)', '        buf, late = _read_all(s, time.perf_counter() + 30 * timeout)'),
    ("a merged record may name a machine by an address",
     '            if not isinstance(name, str) or not NAME_OK.match(name) or IPV4.search(name):', '            if False:'),
    ("a file that is not a census record is merged",
     '        if not isinstance(rec, dict) or rec.get("kind") != "route_census_v1":\n            raise MapError("a merged file is not a route_census_v1 record")\n',
     '        if not isinstance(rec, dict):\n            raise MapError("a merged file is not a route_census_v1 record")\n'),
]

# The unbroken suite must be GREEN first. On 2026-12-05 the test file had a syntax error, every run printed nothing
# this script reads as red, and all 22 breaks were reported as surviving: a broken suite is not 22 holes, and it
# is not 22 catches either. No baseline, no reading.
base = subprocess.run([sys.executable, "test_rc1_route_census.py"], cwd=SRC, capture_output=True, text=True, timeout=300)
if base.returncode != 0 or not re.search(r"RC1: (\d+)/\1 passed", base.stdout):
    print("NOT MEASURED: the unbroken suite is not green here (exit %d); fix that first" % base.returncode)
    print((base.stdout + base.stderr).strip().splitlines()[-1][:200] if (base.stdout + base.stderr).strip() else "")
    sys.exit(2)

survived = 0
for label, old, new in MUTATIONS:
    assert mod.count(old) == 1, (label, mod.count(old))
    d = tempfile.mkdtemp(prefix="rc1mut_")
    try:
        os.makedirs(os.path.join(d, "tools"))
        io.open(os.path.join(d, "tools", "route_census.py"), "w", encoding="utf-8", newline="\n").write(mod.replace(old, new))
        shutil.copy(os.path.join(SRC, "test_rc1_route_census.py"), d)
        try:
            r = subprocess.run([sys.executable, "test_rc1_route_census.py"], cwd=d, capture_output=True, text=True, timeout=240)
            out = r.stdout + r.stderr
            rc = r.returncode
        except subprocess.TimeoutExpired:
            out, rc = "FAIL  RC1.0 the suite did not finish\n", 1
        red = sorted(set(re.findall(r"FAIL\s+(RC1\.\d+b?)", out)), key=lambda x: float(re.sub("[^0-9.]", "", x.split("RC1.")[1])))
        crash = "Traceback" in out or "SyntaxError" in out
        caught = bool(red) or (crash and rc != 0)
        if not caught:
            survived += 1
        print("%s  %-62s -> red: %s%s" % ("caught  " if caught else "SURVIVED", label, ", ".join(red) or "none",
                                           " (crashed)" if crash else ""))
    finally:
        shutil.rmtree(d, ignore_errors=True)
print("\n%d mutations, %d survived" % (len(MUTATIONS), survived))
