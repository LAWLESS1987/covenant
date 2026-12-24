"""SH1: the shadow collector reads by discovery, only by GET, and writes no address. Run: python test_sh1_shadow_collect.py"""
import json
import os
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import shadow_collect as S  # noqa: E402

# A fake mesh. Seed A (loopback) knows B; B knows C (reachable only through B) and lists its own tunnel on
# loopback; C is reachable at two addresses; 10.0.0.9 is in a list but silent.
MESH = {
    ("127.0.0.1", 5000): ("A", [("10.0.0.2", 5001)]),
    ("10.0.0.2", 5000): ("B", [("10.0.0.3", 5001), ("127.0.0.1", 9001), ("10.0.0.9", 5001)]),
    ("10.0.0.3", 5000): ("C", [("10.0.0.4", 5001)]),
    ("10.0.0.4", 5000): ("C", []),
    ("127.0.0.1", 9000): ("TUNNEL", []),
}


def fake_get(host, port, path):
    n = MESH.get((host, port))
    if n is None:
        return None, 6000.0
    nid, peers = n
    if path == "/health":
        # the live mesh names peers by address inside keys (2026-12-06, first live run): both shapes seen
        return {"node_id": nid, "chain_height": 7, "degraded": False, "note": "text",
                "mesh": {"heard_s_ago": {"peer_10.0.0.3_5001": 4, "10.0.0.4:?": 9, "peer_10_0_0_9_5001": 2}}}, 3.0
    if path == "/peers":
        return {"peers": {"p%d" % i: [h, p] for i, (h, p) in enumerate(peers)}}, 2.0
    if path == "/anomalies":
        return {"spike_detected": nid == "B", "per_kind": {"auth_failure": {"recent": 4}}}, 2.0
    return None, 1.0


def main():
    fails, total = [], 0

    def check(cond, what):
        nonlocal total
        total += 1
        if not cond:
            fails.append(what)

    nodes, silent, tried = S.walk(fake_get, seeds=(("127.0.0.1", 5000),))
    check(sorted(nodes) == ["A", "B", "C"], "discovery finds C through B, and counts C once: %s" % sorted(nodes))
    check("TUNNEL" not in nodes, "a remote node's loopback tunnel is not followed")
    check(silent == 1, "the silent address is counted, not dropped: %d" % silent)

    def endless(host, port, path):   # every node lists a fresh peer: the bound must stop the walk
        if path == "/health":
            return {"node_id": "%s:%d" % (host, port)}, 1.0
        return {"peers": {"x": ["10.1.%d.%d" % (port // 250, port % 250), port + 2]}}, 1.0
    n2, _, tried2 = S.walk(endless, seeds=(("10.1.0.1", 5000),))
    check(tried2 <= S.MAX_ADDRESSES and len(n2) <= S.MAX_ADDRESSES, "discovery is bounded: tried %d" % tried2)

    f = S.flatten({"a": 1, "b": {"c": True, "d": "s", "e": [1, 2]}, "f": 2.5})
    check(f == {"/a": 1.0, "/b/c": 1.0, "/f": 2.5}, "flatten keeps numbers and bools only: %r" % f)

    row = S.sample_node("B", "10.0.0.2", 5000, fake_get)
    check(row["missing"] == ["/mycelium"], "a route that does not answer is named missing: %r" % row["missing"])
    check(row["spike_detected"] is True and row["anomaly_kinds"] == {"auth_failure": 4}, "spike and kinds kept")
    check(row["host"] != "10.0.0.2" and len(row["host"]) == 8, "the host is stored hashed")

    seen = []

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"ok": 1}'

    real = urllib.request.urlopen
    urllib.request.urlopen = lambda req, timeout=None: (seen.append(req), FakeResp())[1]
    try:
        body, _ = S.http_get("10.0.0.2", 5000, "/health")
    finally:
        urllib.request.urlopen = real
    check(body == {"ok": 1} and seen and seen[0].get_method() == "GET" and seen[0].data is None,
          "every request is a GET with no body")
    src = Path(S.__file__).read_text(encoding="utf-8")
    check(not re.search(r"method=\"(?!GET)|data=|\.post\(|urlopen\([^)]*data", src), "no other method in the source")

    with tempfile.TemporaryDirectory() as d:
        rows = S.run(lambda h, p, path: fake_get(h, p, path), clock=lambda: 1765000000.0, data_dir=d)
        files = os.listdir(d)
        text = "".join(Path(d, x).read_text(encoding="utf-8") for x in files)
    check(len(files) == 1 and files[0].startswith("samples-"), "one day file in the data directory: %r" % files)
    # run() seeds from SEEDS (5000/5020/5060): A answers on 5000, so A, B and C are reached
    check(rows[-1]["kind"] == "walk" and rows[-1]["answering"] == ["A", "B", "C"], "walk line: %r" % rows[-1])
    check(not re.search(r"\d+[._]\d+[._]\d+[._]\d+", text), "no address is written in the clear")
    keys = [k for k in rows[0]["features"] if "heard_s_ago" in k]
    check(len(keys) == 3 and len(set(keys)) == 3, "address keys are hashed, not dropped or merged: %r" % keys)
    check(all(json.loads(l) for l in text.splitlines()), "every line is JSON")

    for w in fails:
        print("FAIL", w)
    print("SH1: %d/%d passed" % (total - len(fails), total))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
