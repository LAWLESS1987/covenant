"""A503 -- the watchdog's A22 topology check reads the private peer file each round, not once at start.

Tower F was added to ops/local_peers.txt and node A restarted (2026-11-29). Node A then held F, as intended, and the
running watchdog alerted "UNEXPECTED PEER" on it every round, because NODES appended the file's line when the
watchdog process started, before F was in it. More towers were to join the next day; each would have drawn the same
false alert until someone restarted the watchdog -- and an alert that is always on trains its reader to skim (M34).

Driven both ways, with no file and no process touched: covenant_watchdog.expected_peers is given the start-time tail
and the file's current tail directly.
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_watchdog as W  # noqa: E402

TOWER = "100.64.0.7:5101"          # an example tailnet address, not a real node
STRANGER = "100.64.0.9:5001"


def links(*addrs):
    out = []
    for i, a in enumerate(addrs):
        h, p = a.rsplit(":", 1)
        out.append({"host": h, "port": int(p), "peer_id": "p%d" % i, "conductance": 0.5})
    return {"links": out, "height": 5, "uptime_s": 100.0}


class ExpectedPeers(unittest.TestCase):
    def setUp(self):
        self._saved = W._LOCAL_AT_START

    def tearDown(self):
        W._LOCAL_AT_START = self._saved

    def node_a(self, start_tail):
        W._LOCAL_AT_START = start_tail
        return {"id": "A", "peers": "127.0.0.1:5021" + start_tail}

    def test_a_tower_added_after_start_is_expected(self):
        n = self.node_a(",100.64.0.1:5081")
        got = W.expected_peers(n, local=",100.64.0.1:5081," + TOWER)
        self.assertEqual(got, {"127.0.0.1:5021", "100.64.0.1:5081", TOWER})

    def test_the_start_time_list_alone_would_miss_it(self):
        # the pre-A503 reading: the "peers" string as loaded, split
        n = self.node_a(",100.64.0.1:5081")
        old = {p for p in n["peers"].split(",") if p}
        self.assertNotIn(TOWER, old)

    def test_a_peer_removed_from_the_file_is_no_longer_expected(self):
        n = self.node_a(",100.64.0.1:5081," + TOWER)
        self.assertEqual(W.expected_peers(n, local=",100.64.0.1:5081"), {"127.0.0.1:5021", "100.64.0.1:5081"})

    def test_no_file_at_start_then_a_file(self):
        n = self.node_a("")
        self.assertEqual(W.expected_peers(n, local="," + TOWER), {"127.0.0.1:5021", TOWER})

    def test_nodes_without_the_file_are_untouched(self):
        W._LOCAL_AT_START = ",100.64.0.1:5081"
        b = {"id": "B", "peers": "127.0.0.1:5001,127.0.0.1:5061"}
        self.assertEqual(W.expected_peers(b, local="," + TOWER), {"127.0.0.1:5001", "127.0.0.1:5061"})

    def test_the_alert_both_ways(self):
        n = self.node_a(",100.64.0.1:5081")
        exp = W.expected_peers(n, local=",100.64.0.1:5081," + TOWER)
        alerts, _i, _s = W.topology_report("A", links("127.0.0.1:5021", TOWER), {}, exp)
        self.assertFalse([a for a in alerts if "UNEXPECTED PEER" in a], alerts)
        alerts, _i, _s = W.topology_report("A", links("127.0.0.1:5021", TOWER, STRANGER), {}, exp)
        self.assertEqual(len([a for a in alerts if "UNEXPECTED PEER" in a and STRANGER in a]), 1, alerts)


class Drift(unittest.TestCase):
    def test_local_peer_nodes_matches_the_nodes_that_append_the_file(self):
        src = open(os.path.join(HERE, "covenant_watchdog.py"), encoding="utf-8").read()
        block = src[src.index("NODES = ["):]
        block = block[:block.index("\n]") + 2]
        appends = set(re.findall(r'\{"id":\s*"(\w)"[^{}]*?"peers":\s*"[^"]*"\s*\+\s*_local_peers\(\)', block))
        ids = set(re.findall(r'\{"id":\s*"(\w)"', block))
        self.assertEqual(ids, {n["id"] for n in W.NODES})
        self.assertEqual(appends, set(W.LOCAL_PEER_NODES))


if __name__ == "__main__":
    res = unittest.main(exit=False, verbosity=2).result
    run, bad = res.testsRun, len(res.failures) + len(res.errors)
    print("A503: %d/%d passed" % (run - bad, run))
    sys.exit(1 if bad else 0)
