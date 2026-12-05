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
     '        except (socket.timeout, TimeoutError, http.client.RemoteDisconnected, ConnectionResetError):\n            return out("SILENT")\n',
     '        except (socket.timeout, TimeoutError, http.client.RemoteDisconnected, ConnectionResetError):\n            return out("REPLY", height=0)\n'),
    ("a height that is `true` passes as a height",
     ' \\\n            or isinstance(d.get("chain_height"), bool) or not d.get("node_id"):',
     ' \\\n            or not d.get("node_id"):'),
    ("a node answering 500 passes as a reply",
     '    if resp.status != 200 or not isinstance(d, dict)', '    if not isinstance(d, dict)'),
    ("any JSON on the health door passes as a node",
     '    if resp.status != 200 or not isinstance(d, dict) or not isinstance(d.get("chain_height"), int) \\\n'
     '            or isinstance(d.get("chain_height"), bool) or not d.get("node_id"):\n        return out("NOT_A_NODE")\n',
     '    if resp.status != 200 or not isinstance(d, dict):\n        return out("NOT_A_NODE")\n    d.setdefault("chain_height", 0)\n'),
    ("a peer port that hung up without a word reads as a reply",
     '    if not buf:\n        return out("SILENT")\n    try:\n        d = json.loads(buf.decode("utf-8"))\n    except (ValueError, UnicodeDecodeError):\n        return out("NOT_A_NODE")\n    h = d.get("height")',
     '    if not buf:\n        return out("REPLY", height=0)\n    try:\n        d = json.loads(buf.decode("utf-8"))\n    except (ValueError, UnicodeDecodeError):\n        return out("NOT_A_NODE")\n    h = d.get("height")'),
    ("anything on the peer port passes as a node",
     '    except (ValueError, UnicodeDecodeError):\n        return out("NOT_A_NODE")\n    h = d.get("height") if isinstance(d, dict) else None\n',
     '    except (ValueError, UnicodeDecodeError):\n        return out("REPLY", height=0)\n    h = d.get("height") if isinstance(d, dict) else None\n'),
    ("the block request carries an index a node records as an anomaly",
     'BLOCK_FROM = 2 ** 62 ', 'BLOCK_FROM = -1      '),
    ("the block request is not the node's message",
     '{"type": "BLOCK_REQUEST", "from_index": BLOCK_FROM', '{"type": "PING", "from_index": BLOCK_FROM'),
    ("the report is never checked for addresses",
     '    for s in sorted(secrets, key=len, reverse=True):\n        if s and s in text:\n            return "an address from the map"\n    if IPV4.search(text):\n        return "something shaped like an IPv4 address"\n    return None',
     '    return None'),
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
    ("a file that is not a census record is merged",
     '        if not isinstance(rec, dict) or rec.get("kind") != "route_census_v1":\n            raise MapError("a merged file is not a route_census_v1 record")\n',
     '        if not isinstance(rec, dict):\n            raise MapError("a merged file is not a route_census_v1 record")\n'),
]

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
        crash = "Traceback" in out
        caught = bool(red) or (crash and rc != 0)
        if not caught:
            survived += 1
        print("%s  %-62s -> red: %s%s" % ("caught  " if caught else "SURVIVED", label, ", ".join(red) or "none",
                                           " (crashed)" if crash else ""))
    finally:
        shutil.rmtree(d, ignore_errors=True)
print("\n%d mutations, %d survived" % (len(MUTATIONS), survived))
