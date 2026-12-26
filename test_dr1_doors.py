"""DR1 (A574) -- the node's doors: a page it did not serve, a signature sent twice, and a peer's nonce.

Each check drives the real code: Flask's test client for the HTTP doors, _handle_peer and _handle_bridge over a
socketpair for the peer ones, a temporary database throughout. No port is bound and nothing leaves the process.

  OR  a POST from another site's page is refused, by Origin or by Sec-Fetch-Site; a caller that is not a browser, and the
      node's own page (plain, on another port, or behind the https front), is let through. On loopback a Host that is
      somebody else's name is refused for GET as well.
  NC  copies of one signed request that arrive together: exactly one is taken. A refused gift or confirmation gives its
      nonce back; one that broke in an unknown way does not.
  PN  a peer frame cannot write into the node's own keys, on the peer path or the bridge path, and a frame sent twice is
      still dropped the second time.
  HB  a heartbeat sent again, or dated ahead, is refused; a fresh one is recorded.
  AG  a replay record outlives the signature it guards: gifts, stake claims, unstakes.

What this cannot see: a real browser (the headers here are written by hand), and who can reach a port at all.
"""
import base64
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("COVENANT_NONCE_STORE", os.path.join(tempfile.mkdtemp(prefix="dr1_"), "nonces"))

from cryptography.hazmat.primitives import hashes, serialization      # noqa: E402
from cryptography.hazmat.primitives.asymmetric import padding, rsa    # noqa: E402

import covenant_heal                                                  # noqa: E402
import covenant_trading_bridge as bridge                              # noqa: E402
import covenant_unified_v8 as cov                                     # noqa: E402


def keypair():
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return k, k.public_key().public_bytes(serialization.Encoding.PEM,
                                          serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def sign(k, payload):
    return base64.b64encode(k.sign(payload, padding.PSS(mgf=padding.MGF1(hashes.SHA256()),
                                                        salt_length=padding.PSS.MAX_LENGTH), hashes.SHA256())).decode()


KEY, PEM = keypair()
M = cov.CovenantUnifiedMaster("dr1", host="127.0.0.1", port=18874, p2p_port=18875, db_path=tempfile.mktemp(suffix=".db"))
M.add_genesis_block()
M.node.rate_limiter.allow = lambda *a, **k: True        # the limiter has its own suite; here it would hide the replies
APP = M.api.app


def ask(method, path, host="127.0.0.1:5000", addr="127.0.0.1", headers=None, **kw):
    h = {"Host": host}
    h.update(headers or {})
    return APP.test_client().open(path, method=method, headers=h, environ_base={"REMOTE_ADDR": addr}, **kw)


def together(n, call):
    """Run call() on n threads released at once; the list of what each returned."""
    gate, out = threading.Barrier(n), []

    def one():
        gate.wait()
        out.append(call())
    ts = [threading.Thread(target=one) for _ in range(n)]
    [t.start() for t in ts]
    [t.join(30) for t in ts]
    return out


def deliver(handler, msg):
    a, b = socket.socketpair()
    a.sendall(json.dumps(msg).encode())
    a.shutdown(socket.SHUT_WR)
    t = threading.Thread(target=handler, args=(b, ("127.0.0.1", 40001)))
    t.start()
    a.settimeout(20)
    reply = b"".join(iter(lambda: a.recv(4096), b""))
    t.join(20)
    a.close()
    return json.loads(reply.decode()) if reply else None


class Origin(unittest.TestCase):
    def heal(self, **kw):
        ran = []
        with mock.patch.object(covenant_heal, "heal", lambda *a, **k: ran.append(k) or {"ok": True}):
            r = ask("POST", "/m/heal", data="x", content_type="text/plain", **kw)
        return r.status_code, len(ran)

    def test_or1_another_sites_page_cannot_start_the_self_heal(self):
        for h in ({"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}, {"Origin": "null"},
                  {"Origin": "http://127.0.0.1:9999", "Sec-Fetch-Site": "same-site"}):
            self.assertEqual(self.heal(headers=h), (403, 0), h)

    def test_or2_everyone_else_still_reaches_it(self):
        for host, h in (("127.0.0.1:5000", {}), ("127.0.0.1:5000", {"Origin": "http://127.0.0.1:5000", "Sec-Fetch-Site": "same-origin"}),
                        ("localhost:5000", {"Origin": "http://localhost:5000"}), ("[::1]:5000", {"Origin": "http://[::1]:5000"}),
                        ("node.tail0.ts.net", {"Origin": "https://node.tail0.ts.net"}),
                        ("127.0.0.1:5000", {"Origin": "https://front.example", "Sec-Fetch-Site": "same-origin"})):
            self.assertEqual(self.heal(host=host, headers=h), (200, 1), (host, h))

    def test_or3_a_borrowed_name_on_loopback_is_refused_for_reads_too(self):
        self.assertEqual(ask("GET", "/health", host="evil.example:5000").status_code, 403)
        for host in ("127.0.0.1:5000", "localhost", "laptop:5000", "[::1]:5000", "node.tail0.ts.net"):
            self.assertEqual(ask("GET", "/health", host=host).status_code, 200, host)
        with mock.patch.dict(os.environ, {"COVENANT_HOST_NAMES": "node.home.example"}):
            self.assertEqual(ask("GET", "/health", host="node.home.example").status_code, 200)

    def test_or5_on_a_node_bound_to_one_address_that_address_is_this_machine(self):
        """A browser on such a machine reaches the node from that address and never from loopback (2026-12-25)."""
        own, site = "100.64." + "0.7", {"Sec-Fetch-Site": "same-origin"}
        with mock.patch.dict(os.environ, {"COVENANT_API_HOST": own}):
            self.assertEqual(ask("GET", "/health", host="evil.example:5000", addr=own, headers=site).status_code, 403)
            self.assertEqual(self.heal(host="evil.example:5000", addr=own, headers=dict(site, Origin="http://evil.example:5000")), (403, 0))
            self.assertEqual(ask("GET", "/health", host=own + ":5000", addr=own, headers=site).status_code, 200)
            self.assertEqual(ask("GET", "/health", host="node.tail0.ts.net", addr=own).status_code, 200)
            self.assertEqual(ask("GET", "/health", host="evil.example:5000").status_code, 403)          # loopback as before
        with mock.patch.dict(os.environ, {"COVENANT_API_HOST": " "}):                                    # nothing set is not a match
            self.assertEqual(ask("GET", "/health", host="node.mesh.example:5000", addr="").status_code, 200)

    def test_or4_a_read_from_another_device_is_not_judged_by_its_name(self):
        r = ask("GET", "/health", host="node.mesh.example:5000", addr="100.64." + "0.9", headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(r.status_code, 200)


class Nonces(unittest.TestCase):
    def test_nc1_one_claim_wins(self):
        for i in range(10):
            self.assertEqual(sorted(together(8, lambda: M.db.claim_nonce("nc1:%d" % i))), [False] * 7 + [True])

    def test_nc2_an_expired_nonce_is_free_and_a_released_one_too(self):
        M.db.mark_nonce_seen("nc2", expiry=-5)
        self.assertEqual([M.db.claim_nonce("nc2"), M.db.claim_nonce("nc2")], [True, False])
        M.db.release_nonce("nc2")
        self.assertTrue(M.db.claim_nonce("nc2"))

    def test_nc3_one_signed_operator_request_sent_eight_times_at_once(self):
        M.node.operator_pubkeys.add(PEM)
        body = json.dumps({"peer_id": "p", "host": "127.0.0.1", "port": 1}).encode()
        for _ in range(4):
            h = cov.sign_operator_request(KEY, PEM, "POST", "/peers", body)
            codes = together(8, lambda: ask("POST", "/peers", data=body, content_type="application/json", headers=h).status_code)
            self.assertEqual(codes.count(401), 7, codes)

    def gift(self, outcome):
        with mock.patch.object(M.node.trading_bridge, "gift_stake_to_new_node", outcome):
            try:
                return ask("POST", "/trading/gift_node", json={"pool_pubkey": PEM, "recipient_pubkey": "r", "amount": 1.0,
                                                               "timestamp": self.ts, "signature": "s"}).status_code
            except RuntimeError:
                return 500

    def test_nc4_a_gift_is_taken_once_and_a_refused_one_can_be_tried_again(self):
        self.ts, paid = time.time(), []

        def pays(*a):
            time.sleep(0.05)
            paid.append(1)
            return {}

        def refuses(*a):
            raise cov.TradingBridgeError("no")

        def breaks(*a):
            raise RuntimeError("half done")
        self.assertEqual([self.gift(refuses), self.gift(refuses)], [400, 400])
        self.assertEqual(sorted(together(6, lambda: ask_gift(self, pays))), [200] + [400] * 5)
        self.assertEqual(len(paid), 1)
        self.ts += 1
        self.gift(breaks)
        paid.clear()
        self.gift(pays)
        self.assertEqual(paid, [], "a gift that broke in an unknown way was run again")


_GIFT_LOCK = threading.Lock()


def ask_gift(case, outcome):
    """mock.patch is not safe across threads, so the stand-in is set once and left for the group."""
    with _GIFT_LOCK:
        M.node.trading_bridge.gift_stake_to_new_node = outcome
    return ask("POST", "/trading/gift_node", json={"pool_pubkey": PEM, "recipient_pubkey": "r", "amount": 1.0,
                                                   "timestamp": case.ts, "signature": "s"}).status_code


class PeerNonces(unittest.TestCase):
    def announce(self, tx_id):
        with mock.patch.object(M, "_request_tx", create=True):
            return (deliver(M._handle_peer, {"type": "TX_ANNOUNCE", "tx_id": tx_id, "p2p_port": 1}) or {}).get("outcome")

    def test_pn1_a_peer_cannot_mark_a_transaction_as_seen(self):
        for i, handler in enumerate((M._handle_peer, M._handle_bridge)):
            tx_id = ("%d" % (i + 1)) * 64
            deliver(handler, {"type": "BLOCK_PROPAGATE" if i else "NOTHING", "nonce": "p2p_tx:" + tx_id, "block": {}})
            self.assertFalse(M.db.is_nonce_seen("p2p_tx:" + tx_id), handler.__name__)
            self.assertTrue(M.db.is_nonce_seen("peer:p2p_tx:" + tx_id), "the frame was not read at all")
            self.assertEqual(self.announce(tx_id), "novel")

    def test_pn2_control_a_transaction_the_node_has_seen_is_known(self):
        M.db.mark_nonce_seen("p2p_tx:" + "9" * 64)
        self.assertEqual(self.announce("9" * 64), "known")

    def test_pn3_a_frame_sent_twice_is_dropped_the_second_time(self):
        msg = {"type": "TX_ANNOUNCE", "tx_id": "8" * 64, "p2p_port": 1, "nonce": "frame-8"}
        self.assertIsNotNone(deliver(M._handle_peer, msg))
        self.assertIsNone(deliver(M._handle_peer, msg))


class Heartbeat(unittest.TestCase):
    def setUp(self):
        self.key, self.pem = keypair()
        self.S = M.node.succession
        ok, why = self.S.register(self.pem, keypair()[1], [keypair()[1], keypair()[1]], 2, 30.0, 15.0)
        self.assertTrue(ok, why)
        self.start = M.db.load_succession_config(self.pem).last_heartbeat

    def beat(self, ts):
        return self.S.heartbeat(self.pem, ts, sign(self.key, cov.succession_heartbeat_payload(self.pem, ts)))[0]

    def last(self):
        return M.db.load_succession_config(self.pem).last_heartbeat

    def test_hb1_an_old_heartbeat_does_not_open_a_succession(self):
        self.assertFalse(self.beat(self.start - 100 * 86400))
        self.assertEqual(self.last(), self.start)
        self.assertFalse(self.S.check_dead_mans_switch(self.pem)[0])

    def test_hb2_a_fresh_one_counts_once(self):
        ts = self.start + 1
        self.assertEqual([self.beat(ts), self.beat(ts)], [True, False])
        self.assertEqual(self.last(), ts)

    def test_hb3_one_dated_ahead_cannot_hold_the_switch_open(self):
        for ts in (time.time() + 365 * 86400, float("inf"), float("nan")):
            self.assertFalse(self.beat(ts), ts)

    def test_hb4_a_date_stored_ahead_before_this_check_does_not_lock_the_primary_out(self):
        cfg = M.db.load_succession_config(self.pem)
        cfg.last_heartbeat = time.time() + 365 * 86400
        M.db.save_succession_config(cfg)
        self.assertTrue(self.beat(time.time()))
        self.assertLess(self.last(), time.time() + 5)

    def test_hb5_it_still_cancels_a_pending_succession(self):
        self.assertTrue(self.S.check_dead_mans_switch(self.pem, now=self.start + 60 * 86400)[0])
        self.assertTrue(self.beat(self.start + 1))
        self.assertIsNone(M.db.load_succession_config(self.pem).pending_since)


class Ages(unittest.TestCase):
    def test_ag1_a_gifts_record_outlives_the_gift(self):
        self.assertGreater(cov.GIFT_NONCE_SECONDS, bridge.MAX_GIFT_AGE_SECONDS + bridge.MAX_FUTURE_SKEW_SECONDS)
        ts = time.time()
        with mock.patch.object(M.node.trading_bridge, "gift_stake_to_new_node", lambda *a: {}):
            r = ask("POST", "/trading/gift_node", json={"pool_pubkey": PEM, "recipient_pubkey": "ag1", "amount": 1.0,
                                                        "timestamp": ts, "signature": "s"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        with cov._db(M.db.db_path) as conn:
            left = conn.execute("SELECT expiry FROM seen_nonces WHERE nonce LIKE ?", ("node_gift:%:ag1:%",)).fetchone()[0] - time.time()
        self.assertGreater(left, bridge.MAX_GIFT_AGE_SECONDS)

    def test_ag2_a_claim_or_unstake_older_than_its_record_is_refused(self):
        self.assertLess(cov.STAKE_ACTION_MAX_AGE_SECONDS + cov.HEARTBEAT_SKEW_SECONDS, 86400)
        for path, act in (("/claim_rewards", "claim"), ("/unstake", "unstake")):
            for age, stale in ((2 * 86400, True), (-2 * 86400, True), (60, False)):
                ts = time.time() - age
                r = ask("POST", path, json={"pubkey": PEM, "timestamp": ts,
                                            "signature": sign(KEY, cov._domain_frame(b"COVENANT_STAKE_ACTION_V1", PEM, act, str(ts)))})
                said = r.get_json()["message"]
                self.assertEqual("too old" in said or "ahead of" in said, stale, (path, age, said))


if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    bad = len(r.failures) + len(r.errors)
    print("DR1: %d/%d passed" % (r.testsRun - bad, r.testsRun))
    sys.exit(1 if bad else 0)
