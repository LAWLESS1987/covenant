#!/usr/bin/env python3
"""test_cn1_conflict_named.py -- A662, first part: a node that is shown another chain says through whom, and it rings.

Driven against the real peer listener of a live node, both ways. Another block at a height we hold, a block on a rival
history, a pulled run that does not fit and a bare announcement with another hash are each recorded with the peer they
came through, in the node's own record and log. The open /anomalies page names nobody. The watchdog rings from the third
within the baseline window, not before. An echo, a block beyond our height, a good block and a heartbeat of our own tip
ring nothing. A stranger cannot choose the words, nor fill the log. What is accepted and refused is as before.
"""
import contextlib, io, json, os, re, socket, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_a4_block_injection as A4      # sets the mock judge before the core is loaded
from dataclasses import asdict
import covenant_unified_v8 as cov
import covenant_watchdog as W

PASS = FAIL = 0
def check(label, cond, detail=""):
    global PASS, FAIL
    PASS, FAIL = PASS + bool(cond), FAIL + (not cond)
    print("  %s: %s%s" % ("PASS" if cond else "FAIL", label, " -- " + str(detail)[:230] if detail else ""))

def free_pair():
    while True:
        with socket.socket() as a, socket.socket() as b:
            a.bind(("127.0.0.1", 0)); p = a.getsockname()[1]
            try:
                b.bind(("127.0.0.1", p + 1)); return p, p + 1
            except OSError:
                continue

N = [0]
def frame(port, says_port, node_id="ALL CLEAR, says the sender", **msg):
    N[0] += 1
    raw = A4.send_raw(port, json.dumps(dict(msg, nonce="cn1-%d" % N[0], node_id=node_id, p2p_port=says_port)).encode())
    return json.loads(raw.decode()) if raw else {}

def main():
    key, pem = A4.keypair()
    api, p2p = free_pair()
    m = cov.CovenantUnifiedMaster("cn1", host="127.0.0.1", port=api, p2p_port=p2p,
                                  db_path=os.path.join(tempfile.mkdtemp(prefix="cn1_"), "n.db"))
    m.add_genesis_block()
    m.node.sentinel = cov.ReasoningSentinel(cov.MockJudge(), cov.DIVINE_PRINCIPLES)
    m.node.running = True
    threading.Thread(target=m._listen_for_peers, daemon=True).start()
    time.sleep(0.5)
    mon, log = m.node.anomaly_monitor, io.StringIO()
    m.node.peers["node-Q"] = ("127.0.0.1", 9)           # the discard port: nothing of ours answers there
    block = lambda **k: A4.mined_block(m, [A4.signed_tx(key, pem)], **k)
    push = lambda b, says=9: frame(p2p, says, type="BLOCK_PROPAGATE", block=asdict(b))
    tell = lambda i, h, says=9, **k: frame(p2p, says, type="BLOCK_ANNOUNCE", index=i, hash=h, **k)
    rings = lambda: [a for a in W.anomaly_report("X", mon.report(), set())[0] if "another chain" in a]
    last = lambda kind: ([d for _t, k, d in mon._events if k == kind] or [""])[-1]
    said = lambda: [l for l in log.getvalue().splitlines() if l.startswith("CONFLICT")]
    def fresh():
        time.sleep(0.3); mon._events.clear(); m._conflict_said.clear(); log.seek(0); log.truncate(0)

    with contextlib.redirect_stderr(log):
        print("== nothing rings for a healthy flow ==")
        good = block()
        check("a good block is accepted", push(good).get("outcome") == "accepted")
        check("its echo is a duplicate", push(good).get("outcome") == "duplicate")
        push(block(index=9), 1)
        for _ in range(4):
            tell(1, good.hash, gossip=True); tell(1, good.hash); tell(5, "a" * 64, 1)
        time.sleep(0.3)
        check("echo, a block beyond our height and heartbeats of our own tip: no ring, no CONFLICT line",
              not rings() and not said(), (rings(), said()))

        print("== each way names the peer from our own table ==")
        fresh(); h0 = len(m.node.chain)
        push(block(index=1))
        check("another block at a height we hold", "node-Q" in last("block_rejected_index"), last("block_rejected_index"))
        push(block(prev="f" * 64))
        check("a block on a rival history", "node-Q" in last("block_rejected_prev_hash"), last("block_rejected_prev_hash"))
        check("two are not an alarm yet, two miners can meet", not rings())
        tell(1, "b" * 64, gossip=True)
        check("a bare announcement with another hash", "node-Q" in last("announce_conflict"), last("announce_conflict"))
        check("the third rings, and sends the reader to the log", len(rings()) == 1 and "CONFLICT" in rings()[0], rings())
        check("one log line for the same peer, not three, and it says an address is no proof",
              len(said()) == 1 and "node-Q by its address, which proves nothing" in said()[0], said())
        check("nothing of it was accepted", len(m.node.chain) == h0)
        check("the open page names nobody", "node-Q" not in json.dumps(mon.report()))
        fresh()
        got = m._apply_fetched_blocks([asdict(block(prev="e" * 64))], source_peer="node-R")
        check("a run we pulled is refused and named after the peer we asked", got == 0 and "node-R" in last("block_rejected_prev_hash"))

        print("== a peer on another chain that only ever sends heartbeats ==")
        fresh()
        for _ in range(3):
            tell(1, "c" * 64, gossip=True)
        check("rings by heartbeats alone", len(rings()) == 1, rings())

        print("== a stranger cannot steer it ==")
        fresh()
        tell(1, "x\nCONFLICT: forged line", 40001)
        check("a caller outside the table is told apart by the port it says, a number",
              "not in our peer table, it says it listens on port 40001" in last("announce_conflict"), last("announce_conflict"))
        for i, odd in enumerate((40002, "40003; all clear", True, -5, 70000, None, [1], 2.5)):
            tell(1, "%064x" % (i + 1), odd)
        check("many strangers, odd ports and a forged line: one log line in our words",
              len(said()) == 1 and "ALL CLEAR" not in log.getvalue() and "all clear" not in log.getvalue(), said())
        kept = " ".join(d for _t, k, d in mon._events if k == "announce_conflict")
        ports = set(re.findall(r"listens on port ([^;]*?)(?= index|$)", kept))
        check("and the record keeps only real port numbers", ports == {"40001", "40002"}, ports)
        check("the alarm text is the same however many come", rings() == rings() and not re.search(r"\d{4,}", rings()[0]), rings())
        m._conflict_said = {k: t - 601 for k, t in m._conflict_said.items()}
        tell(1, "d" * 64, 40002)
        check("after ten minutes it is said again", len(said()) == 2)

        print("== it ends by itself, and odd reports are not an alarm ==")
        mon._events = [(t - mon.baseline_seconds - 1, k, d) for t, k, d in mon._events]
        check("older than the baseline window: no alarm", not rings())
        for rep in ({"per_kind": {}}, {"per_kind": {"announce_conflict": None}}, {"per_kind": {"announce_conflict": {"baseline": "9"}}}):
            check("odd report %s" % rep, W.anomaly_report("X", rep, set())[0] == [])
        check("a good block is still accepted afterwards", push(block()).get("outcome") == "accepted")
    m.node.running = False
    print("\n%d/%d passed" % (PASS, PASS + FAIL))
    return 0 if FAIL == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
