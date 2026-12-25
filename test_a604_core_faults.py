"""A604 -- faults in the node's core found by the 2026-12-22 scan: each one driven through the real code.

The door checks use Flask's test client, the peer checks _handle_peer over a socketpair, the storage checks a real
temporary database and a second process that dies between two writes. No port is bound, no live store is opened, no
model or judge is asked, and nothing leaves this machine.

  MN  a transaction that is on the chain, or waiting twice, does not stop mining; a new one is never dropped for it
  SV  a block, its balances and its stake credits are one save, and a store an older crash left half-written is finished
      from the chain at the next start, said out loud, once
  PG  text a peer sends is shown as text on the phone page and on the dashboard (run in a browser where there is one)
  LM  a page from another site cannot use up this machine's own allowance
  AN  the anomaly list is bounded in characters, not only in entries
  ST  one stake signature locks one stake
  NU  a number field that holds no number is a 400 that names the field
  FT  the page reader's tag stripping: the same text as before, in time that grows with the page and not its square
  AW  the planted-act guard reads the line that is carried out, wherever it stands
  PE  --peers: the shapes people paste, and a refusal in words

A604_CODE=<folder> runs the same checks against another copy of the core (the old one: each check fails there).
What this cannot see: a power cut inside SQLite's own commit, and two real machines on two versions.
"""
import base64
import contextlib
import io
import json
import os
import random
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CODE = os.environ.get("A604_CODE", HERE)
sys.path.insert(0, CODE)
TMP = os.environ.get("A604_TMP") or tempfile.mkdtemp(prefix="a604_")      # the processes it starts and kills share its folder
os.environ.update(COVENANT_NONCE_STORE=os.path.join(TMP, "nonces"), COVENANT_ASK_LOG=os.path.join(TMP, "ask.jsonl"),
                  COVENANT_EXEC_GUARD_SHADOW="0", COVENANT_VERDICT_CACHE_OFF="1")

import covenant_model                                                 # noqa: E402
import covenant_unified_v8 as cov                                     # noqa: E402
import dashboard_render                                               # noqa: E402

HOSTILE = "</script><img src=x onerror=alert(1)>"
PORTS = iter(range(18880, 18990, 2))


def pem_of(key):
    return key.public_key().public_bytes(cov.serialization.Encoding.PEM,
                                         cov.serialization.PublicFormat.SubjectPublicKeyInfo).decode()


KEY, PEM = cov.sig_keygen()
OTHER, OTHER_PEM = cov.sig_keygen()


def master(path=None, genesis=True):
    p = next(PORTS)
    m = cov.CovenantUnifiedMaster("a604", host="127.0.0.1", port=p, p2p_port=p + 1,
                                  db_path=path or os.path.join(TMP, "n%d.db" % p))
    if genesis and not m.node.chain:
        m.add_genesis_block()
    m.node.sentinel = cov.ReasoningSentinel(cov.MockJudge(), cov.DIVINE_PRINCIPLES)
    m.node.rate_limiter.allow = lambda *a, **k: True
    m.node.announce_block = lambda *a, **k: None
    if genesis:
        m.db.record_ledger_entry(PEM, 200.0, "trading_profit", ref_id="funds")      # KEY can pay; the founder's all is staked
    return m


def me(m):
    return m.public_key.public_bytes(cov.serialization.Encoding.PEM,
                                     cov.serialization.PublicFormat.SubjectPublicKeyInfo).decode()


REG = {}
CLOCK = [0.0]


def signed(key, pem, receiver="somewhere", amount=0.0, data=None, ts=None):
    if pem not in REG:
        REG[pem] = cov.RegistrationPoW.generate(pem, cov.BASE_REGISTRATION_DIFFICULTY)
    # Two notes made within one tick of the Windows clock would be the same transaction: same content, same id.
    CLOCK[0] = max(time.time(), CLOCK[0] + 0.001)
    tx = cov.Transaction(sender_pubkey=pem, receiver=receiver, data=data or {"message": "a plain note"}, amount=amount,
                         timestamp=ts or CLOCK[0], benefit_score=0.5, reg_nonce=REG[pem])
    tx.sign(key)
    return tx


def ask(m, method, path, headers=None, **kw):
    return m.api.app.test_client().open(path, method=method, headers=dict({"Host": "127.0.0.1:5000"}, **(headers or {})),
                                        environ_base={"REMOTE_ADDR": "127.0.0.1"}, **kw)


def post(m, tx):
    r = ask(m, "POST", "/transactions", json={k: getattr(tx, k) for k in (
        "sender_pubkey", "receiver", "data", "amount", "timestamp", "benefit_score", "signature", "reg_nonce")})
    return r.status_code, r.get_json()


def mine(m):
    r = ask(m, "POST", "/mine", headers=cov.sign_operator_request(m.private_key, me(m), "POST", "/mine", b""))
    return r.status_code, r.get_json(silent=True) or {}


def again(tx):
    """The same transaction as another delivery of it: equal content, another object."""
    return cov.Transaction(**{k: v for k, v in cov.asdict(tx).items()})


def peer_block(m, txs):
    for t in txs:
        t.benefit_score = m.node.governor.get_current()
    b = cov.Block(len(m.node.chain), list(txs), m.node.chain[-1].hash)
    b.stake_rewards = cov.math.fsum(t.amount for t in txs) * 0.01
    b.alignment_score = sum(t.benefit_score for t in txs) / len(txs)
    b.mine()
    return b


def forget_nonces(m):
    with contextlib.closing(sqlite3.connect(m.db.db_path)) as c:
        c.execute("DELETE FROM seen_nonces")
        c.commit()


def kinds(m):
    return m.node.anomaly_monitor.report()["per_kind"]


def deliver(m, msg):
    a, b = socket.socketpair()
    t = threading.Thread(target=m._handle_peer, args=(b, ("127.0.0.1", 40001)))
    t.start()
    a.sendall(json.dumps(msg).encode())
    a.shutdown(socket.SHUT_WR)
    a.settimeout(20)
    with contextlib.suppress(OSError):
        while a.recv(4096):
            pass
    t.join(20)
    a.close()


class Mining(unittest.TestCase):
    def setUp(self):
        self.m = master()
        self.key, self.pem = self.m.private_key, me(self.m)

    def test_mn1_an_old_transaction_sent_again_after_its_replay_record_ended(self):
        tx = signed(self.key, self.pem)
        self.assertEqual((post(self.m, tx)[0], mine(self.m)[0]), (200, 200))
        forget_nonces(self.m)                                       # what a day does to them
        code, body = post(self.m, tx)
        self.assertEqual(code, 400, body)
        self.assertIn("already on the chain", body["message"])
        self.assertEqual(self.m.node.pending_transactions, [])
        self.assertEqual(post(self.m, signed(self.key, self.pem))[0], 200)
        self.assertEqual(mine(self.m)[0], 200)

    def test_mn2_a_waiting_list_that_already_holds_one_mines_the_rest(self):
        old = signed(self.key, self.pem)
        self.assertEqual((post(self.m, old)[0], mine(self.m)[0]), (200, 200))
        new, twice = signed(self.key, self.pem), signed(self.key, self.pem)
        self.m.node.pending_transactions = [again(old), new, twice, again(twice)]
        code, body = mine(self.m)
        self.assertEqual(code, 200, body)
        self.assertEqual({t.get_id() for t in self.m.node.chain[-1].transactions}, {new.get_id(), twice.get_id()})
        self.assertEqual(self.m.node.pending_transactions, [])
        self.assertEqual(sum(e[1] == "duplicate_tx_dropped" for e in self.m.node.anomaly_monitor._events), 2)

    def test_mn3_a_block_from_a_peer_empties_the_waiting_list_of_what_it_holds(self):
        shared, own = signed(self.key, self.pem), signed(self.key, self.pem)
        for t in (shared, own):
            self.assertEqual(post(self.m, t)[0], 200)
        self.assertTrue(self.m._accept_block_common(peer_block(self.m, [again(shared)])))
        self.assertEqual([t.get_id() for t in self.m.node.pending_transactions], [own.get_id()])
        self.assertEqual(mine(self.m)[0], 200)
        self.assertEqual([t.get_id() for t in self.m.node.chain[-1].transactions], [own.get_id()])

    def test_mn4_a_peer_cannot_put_one_back_in(self):
        tx = signed(self.key, self.pem)
        self.assertEqual((post(self.m, tx)[0], mine(self.m)[0]), (200, 200))
        forget_nonces(self.m)
        self.assertFalse(self.m._ingest_peer_transaction(again(tx), None))
        self.assertEqual(self.m.node.pending_transactions, [])
        self.assertTrue(self.m._ingest_peer_transaction(signed(self.key, self.pem), None))

    def test_mn5_two_deliveries_at_once_leave_one_copy(self):
        tx, out = signed(self.key, self.pem), []
        gate = threading.Barrier(4)

        def one():
            gate.wait()
            out.append(self.m.node.admit_pending_transaction(again(tx))[0])
        ts = [threading.Thread(target=one) for _ in range(4)]
        [t.start() for t in ts], [t.join(30) for t in ts]
        self.assertEqual((sorted(out), len(self.m.node.pending_transactions)), ([False] * 3 + [True], 1))

    def test_mn6_a_refused_block_pays_no_reward(self):
        before = {k: s.amount for k, s in self.m.node.staking_pool.stakes.items()}
        self.assertEqual(post(self.m, signed(KEY, PEM, OTHER_PEM, 50.0))[0], 200)
        with mock.patch.object(self.m.db, "save_block", side_effect=ValueError("refused")):
            self.assertEqual([mine(self.m)[0] for _ in range(3)], [409] * 3)
        self.assertEqual({k: s.amount for k, s in self.m.node.staking_pool.stakes.items()}, before)
        self.assertEqual(self.m.db.get_balance(OTHER_PEM), 0.0)
        self.assertEqual(mine(self.m)[0], 200)
        after = {k: s.amount for k, s in self.m.node.staking_pool.stakes.items()}
        self.assertAlmostEqual(sum(after.values()) - sum(before.values()), 0.5)
        self.assertEqual({k: s.amount for k, s in self.m.db.load_stakes().items()}, after)
        self.assertEqual(self.m.db.get_balance(OTHER_PEM), 50.0)

    def test_mn7_a_negative_amount_does_not_stop_mining(self):
        self.assertEqual(post(self.m, signed(KEY, PEM, OTHER_PEM, -5.0))[0], 200)      # admitted by every version so far
        stakes = [s.amount for s in self.m.node.staking_pool.stakes.values()]
        self.assertEqual(mine(self.m)[0], 200)
        self.assertEqual([self.m.db.get_balance(p) for p in (PEM, OTHER_PEM)], [200.0, 0.0])
        self.assertEqual([s.amount for s in self.m.node.staking_pool.stakes.values()], stakes)


CRASH = r'''
import os, sys
sys.path[:0] = [%(code)r, %(here)r]
os.environ["COVENANT_NONCE_STORE"] = %(tmp)r
import test_a604_core_faults as T
cov = T.cov
where, path = sys.argv[1:3]
m = T.master(path)
if where == "none":
    os._exit(0)
tx = T.signed(T.KEY, T.PEM, T.OTHER_PEM, 50.0)
def dies(*a, **k):
    os._exit(9)
def after(fn):
    def run(*a, **k):
        fn(*a, **k); os._exit(9)
    return run
if where == "before-ledger":
    m.db.apply_transaction_ledger = dies
elif where == "half-ledger":
    real, n = m.db.record_ledger_entry, []
    def second(*a, **k):
        n.append(1)
        return dies() if len(n) == 2 else real(*a, **k)
    m.db.record_ledger_entry = second
elif where == "before-stakes":
    m.db.update_stakes = dies
elif where == "after-stakes":
    m.db.update_stakes = after(m.db.update_stakes)
if sys.argv[3] == "peer":
    m._accept_block_common(T.peer_block(m, [tx]))
else:
    assert T.post(m, tx)[0] == 200
    T.mine(m)
os._exit(3)
'''


def tables(path):
    """What the store holds that a crash could split: heights, ledger rows and stake amounts."""
    with contextlib.closing(sqlite3.connect(path)) as c:
        return (c.execute("SELECT COUNT(*) FROM blocks").fetchone()[0],
                sorted(c.execute("SELECT reason, delta FROM ledger_entries").fetchall()),
                c.execute("SELECT amount FROM stakes").fetchall())


class Saving(unittest.TestCase):
    def crash(self, where, door="mine"):
        path = os.path.join(tempfile.mkdtemp(dir=TMP), "n.db")
        r = subprocess.run([sys.executable, "-B", "-c", CRASH % {"code": CODE, "here": HERE, "tmp": path + ".nonces"},
                            where, path, door], capture_output=True, text=True, encoding="utf-8", timeout=120, cwd=TMP,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8", A604_CODE=CODE, A604_TMP=TMP))
        self.assertEqual(r.returncode, 0 if where == "none" else 9, r.stderr[-1500:])
        return path

    def test_sv1_a_process_that_dies_anywhere_in_the_save_leaves_all_or_nothing(self):
        height, ledger, stakes = tables(self.crash("none"))
        for door in ("mine", "peer"):
            for where in ("before-ledger", "half-ledger", "before-stakes", "after-stakes"):
                got = tables(self.crash(where, door))
                self.assertEqual((got[0], got[1], got[2]), (height, ledger, stakes), (door, where))

    def test_sv2_the_node_starts_again_and_the_same_payment_goes_through(self):
        m = master(self.crash("before-stakes"))
        self.assertEqual(len(m.node.chain), 1)
        self.assertTrue(m._accept_block_common(peer_block(m, [signed(KEY, PEM, OTHER_PEM, 50.0)])))
        self.assertEqual((len(m.node.chain), m.db.get_balance(PEM), m.db.get_balance(OTHER_PEM)), (2, 150.0, 50.0))

    def half(self, *deletes):
        """An intact store of three blocks -- a payment, then a payment that also carries a gift -- and then what an old
        crash left out of it."""
        m = master()
        self.assertEqual(post(m, signed(KEY, PEM, OTHER_PEM, 50.0))[0], 200)
        self.assertEqual(mine(m)[0], 200)
        entries = [{"pubkey": PEM, "delta": -7.0, "reason": "node_gift_sent", "ref_id": "g"},
                   {"pubkey": OTHER_PEM, "delta": 7.0, "reason": "node_gift_received", "ref_id": "g"}]
        evt = {"v": 1, "entries": entries, "auth": {PEM: {"kind": "ledger_event_v1", "signature": cov.Database.sign_ledger_event(KEY, entries)}}}
        self.assertEqual(m.db.validate_ledger_event(evt), (True, "ok"))
        tx = signed(KEY, PEM, OTHER_PEM, 20.0, data={"message": "a gift", "ledger_event": evt})
        self.assertTrue(m._accept_block_common(peer_block(m, [tx])))
        want = tables(m.db.db_path)
        with contextlib.closing(sqlite3.connect(m.db.db_path)) as c:
            for q in deletes:
                self.assertGreater(c.execute(q).rowcount, 0, q)
            c.commit()
        return m.db.db_path, want

    def start(self, path):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            m = master(path)
        return m, err.getvalue()

    def test_sv3_a_half_written_store_is_finished_at_the_next_start_and_only_once(self):
        for lost in (["DELETE FROM ledger_entries WHERE reason IN ('tx_debit','tx_credit') AND ABS(delta) = 20.0"],
                     ["DELETE FROM ledger_entries WHERE reason = 'tx_credit' AND delta = 20.0"],
                     ["DELETE FROM ledger_entries WHERE reason LIKE 'node_gift%'", "DELETE FROM applied_ledger_events"],
                     ["DELETE FROM ledger_entries WHERE reason LIKE 'node_gift%' OR ABS(delta) = 20.0", "DELETE FROM applied_ledger_events"]):
            path, want = self.half(*lost)
            self.assertNotEqual(tables(path), want)
            m, said = self.start(path)
            self.assertEqual(tables(path), want)
            self.assertIn("LEDGER REPAIRED", said)
            self.assertIn("ledger_repaired", kinds(m))
            m, said = self.start(path)
            self.assertEqual(tables(path), want)
            self.assertNotIn("LEDGER", said)

    def test_sv4_a_lost_mint_is_written_back(self):
        path, want = self.half("DELETE FROM ledger_entries WHERE reason = 'genesis_mint'")
        self.start(path)
        self.assertEqual(tables(path), want)

    def test_sv5_an_intact_store_is_not_touched(self):
        path, want = self.half()
        m, said = self.start(path)
        self.assertEqual((tables(path), said.count("LEDGER")), (want, 0))
        self.assertEqual(m.db.repair_ledger_from_chain(m.node.chain), ([], []))

    def test_sv6_a_block_saved_under_other_ids_is_named_and_left_alone(self):
        path, _ = self.half("DELETE FROM ledger_entries WHERE ABS(delta) = 20.0", "UPDATE transactions SET tx_id = 'old-' || tx_id")
        left = tables(path)
        m, said = self.start(path)
        self.assertEqual(tables(path), left)
        self.assertIn("LEDGER NOT CHECKED", said)
        self.assertIn("ledger_unsure", kinds(m))
        # an event an older version wrote row by row, with no claim beside it: applied, so not applied again
        path, _ = self.half("DELETE FROM applied_ledger_events", "UPDATE ledger_entries SET ref_id = 'g' WHERE reason LIKE 'node_gift%'")
        left = tables(path)
        self.assertIn("older version", self.start(path)[1])
        self.assertEqual(tables(path), left)

    def test_sv7_a_store_that_cannot_be_written_refuses_the_block_and_takes_it_later(self):
        m = master()
        b = peer_block(m, [signed(KEY, PEM, OTHER_PEM, 50.0)])
        with mock.patch.object(m.db, "apply_transaction_ledger", side_effect=sqlite3.OperationalError("disk is full")):
            try:
                self.assertFalse(m._accept_block_common(b))
            except sqlite3.OperationalError:
                self.fail("it left the block in the store without its balances")
        self.assertEqual((tables(m.db.db_path)[0], len(m.node.chain)), (1, 1))
        self.assertTrue(m._accept_block_common(b))
        self.assertEqual(m.db.get_balance(OTHER_PEM), 50.0)

    def test_sv8_a_ledger_event_that_cannot_be_stored_does_not_hold_up_its_block(self):
        m = master()
        entries = [{"pubkey": PEM, "delta": 0.0, "reason": "node_gift_sent", "ref_id": "\ud800"}]
        tx = signed(KEY, PEM, OTHER_PEM, 50.0, data={"message": "a gift", "ledger_event": {"v": 1, "entries": entries}})
        try:
            self.assertTrue(m._accept_block_common(peer_block(m, [tx])))
        except UnicodeEncodeError:
            self.fail("the block was saved and its balances were not")
        self.assertEqual(m.db.get_balance(OTHER_PEM), 50.0)


def browser():
    for name in ("msedge", "google-chrome", "chromium", "chromium-browser", "chrome"):
        if shutil.which(name):
            return shutil.which(name)
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if os.path.exists(p):
            return p
    return None


def shown(page, before="", after=""):
    """The page as a real browser leaves it, its own requests answered by `before`; no name resolves, so nothing leaves."""
    d = tempfile.mkdtemp(dir=TMP)
    p = os.path.join(d, "p.html")
    page = re.sub(r'<script src="[^"]*"></script>', "", page).replace("<script>", "<script>%s</script><script>" % before, 1)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(page + "<script>%s</script>" % after)
    r = subprocess.run([browser(), "--headless", "--disable-gpu", "--no-sandbox", "--no-first-run", "--user-data-dir=" + os.path.join(d, "u"),
                        "--host-resolver-rules=MAP * ~NOTFOUND", "--virtual-time-budget=4000", "--dump-dom",
                        "file:///" + p.replace("\\", "/")], capture_output=True, timeout=90)
    return re.sub(r"(?s)<script.*?</script>", "", r.stdout.decode("utf-8", "replace"))


class Pages(unittest.TestCase):
    def health(self):
        """/health of a node whose peer sent a hostile digest over the real peer door."""
        m = master()
        for port, src in ((1, cov.CORE_SOURCE_SHA12), (2, "<img src=x onerror=a()>")):
            m.node.add_peer("p%d" % port, "127.0.0.1", port)
            deliver(m, {"type": "BLOCK_ANNOUNCE", "hash": m.node.chain[-1].hash, "index": 0, "p2p_port": port,
                        "digest": {"v": "1", "src": src, "height": 1}})
        h = ask(m, "GET", "/health").get_json()
        self.assertIn("<img src=x", json.dumps(h), "the digest did not reach /health: this check would prove nothing")
        return m, h

    def test_pg1_nothing_a_phone_reports_can_end_the_script_it_stands_in(self):
        import covenant_app_update
        m = master()
        with mock.patch.object(covenant_app_update, "latest", lambda *a, **k: {"sha7": "abc1234", "built": HOSTILE, "size": 1}):
            page = ask(m, "GET", "/m").get_data(as_text=True)
        self.assertNotIn(HOSTILE, page)
        self.assertEqual(json.loads(re.search(r"BUILD = (\{.*?\})", page).group(1))["built"], HOSTILE)
        out = dashboard_render.render({"nodes": [{"id": HOSTILE}]})
        self.assertNotIn(HOSTILE, out)
        self.assertEqual(out.count("</script>"), dashboard_render.render({"nodes": []}).count("</script>"))

    @unittest.skipUnless(browser(), "no browser here to run the pages in")
    def test_pg2_the_phone_page_shows_a_hostile_digest_as_text(self):
        m, h = self.health()
        answers = json.dumps({"/health": h, "/mycelium": {"x": "<img src=m>"}, "/anomalies": {
            "per_kind": {"<img src=k>": 1}}}).replace("<", "\\u003c")
        stub = "var A = %s; window.fetch = function(p){ return Promise.resolve({ok: true, json: function(){ return Promise.resolve(A[p] || {}); }}); };" % answers
        import covenant_app_update
        with mock.patch.object(covenant_app_update, "latest", lambda *a, **k: {"sha7": "<img src=s>", "built": "<img src=b>", "size": 1}):
            dom = shown(ask(m, "GET", "/m").get_data(as_text=True), stub)
        self.assertNotIn("<img", dom)
        for text in ("&lt;img src=x onerror=a()&gt;", "&lt;img src=k&gt;", "&lt;img src=s&gt;", "&lt;img src=b&gt;"):
            self.assertIn(text, dom)

    @unittest.skipUnless(browser(), "no browser here to run the pages in")
    def test_pg3_the_dashboard_shows_a_hostile_node_as_text(self):
        node = {"id": "<img src=i>", "up": True, "port": 1, "warnings": ["<img src=w>"], "wsgi": "<img src=g>", "anomaly_kinds": ["<img src=a>"]}
        dead = {"id": "d", "up": False, "port": 2, "error": "<img src=e>"}
        for n, want in ((node, "iwga"), (dead, "e")):
            dom = shown(dashboard_render.render({"nodes": [n], "links": []}), after="try { show(DATA.nodes[0]); } catch (e) {}")
            self.assertNotIn("<img", dom)
            for c in want:
                self.assertIn("&lt;img src=%s&gt;" % c, dom)


class Limits(unittest.TestCase):
    def test_lm1_another_sites_page_does_not_use_up_this_machines_allowance(self):
        m = master()
        m.node.rate_limiter = cov.RateLimiter()
        evil = {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"}
        self.assertEqual({ask(m, "POST", "/mine", headers=evil).status_code for _ in range(5)}, {403})
        codes = [ask(m, "GET", "/health", headers={"Sec-Fetch-Site": "cross-site"}).status_code for _ in range(60)]
        self.assertEqual((codes[0], codes[-1]), (200, 429))                  # answered, and bounded
        self.assertEqual(ask(m, "GET", "/health").status_code, 200)
        self.assertEqual(mine(m)[0], 400)                                    # "No pending transactions", not 429

    def test_lm2_the_limits_for_everyone_else_are_the_same(self):
        m = master()
        m.node.rate_limiter = cov.RateLimiter()
        self.assertEqual([mine(m)[0] for _ in range(2)], [400, 429])
        n = cov.RATE_LIMIT.get("health", cov.RATE_LIMIT_DEFAULT)
        codes = [ask(m, "GET", "/health", headers={"Sec-Fetch-Site": "same-origin"} if i % 2 else {}).status_code for i in range(n + 1)]
        self.assertEqual(codes, [200] * n + [429])

    def test_an1_what_a_peer_sends_is_cut_before_it_is_kept(self):
        m = master()
        for i in range(3):
            deliver(m, {"type": "BLOCK_ANNOUNCE", "hash": "h", "index": "7" * 400000 + "x"})
            deliver(m, {"type": "BLOCK_PROPAGATE", "block": {"index": "7" * 400000}})
        m.node.anomaly_monitor.record("k", "z" * 5000)
        m.node.anomaly_monitor.observe("s" * 5000, time.time())
        sizes = [len(str(e)) for e in m.node.anomaly_monitor._events]
        self.assertLess(max(sizes), 1000)
        kept = [e for e in m.node.anomaly_monitor._events if e[1] == "k"][0][2]
        self.assertTrue(kept.startswith("z" * 300) and "5000 characters" in kept, kept)

    def test_an2_an_ordinary_record_is_kept_whole(self):
        m = master()
        m.node.anomaly_monitor.record("k", "why " * 60)
        self.assertEqual(m.node.anomaly_monitor._events[-1][2], "why " * 60)


class Stakes(unittest.TestCase):
    def body(self, m, amount=10.0):
        """The request every client has always sent: the same signed words as before A604."""
        d = cov.STAKE_MIN_DURATION
        words = cov._domain_frame(b"COVENANT_STAKE_V1", PEM, str(amount), str(d))
        sig = KEY.sign(words, cov.padding.PSS(mgf=cov.padding.MGF1(cov.hashes.SHA256()),
                                              salt_length=cov.padding.PSS.MAX_LENGTH), cov.hashes.SHA256())
        return {"pubkey": PEM, "amount": amount, "duration": d, "signature": base64.b64encode(sig).decode()}

    def test_st1_one_signature_locks_one_stake_for_good(self):
        m = master()
        b = self.body(m)
        self.assertEqual(ask(m, "POST", "/stake", json=b).status_code, 200)
        m.node.staking_pool.stakes.clear()                                   # as after it ran out and was taken back
        with contextlib.closing(sqlite3.connect(m.db.db_path)) as c:
            c.execute("DELETE FROM stakes")
            c.commit()
        later = time.time() + 5 * 365 * 86400
        with mock.patch.object(cov.time, "time", lambda: later):
            m.db.purge_expired_nonces()
            for spelled in (b["signature"], b["signature"][:40] + "\n" + b["signature"][40:]):
                r = ask(m, "POST", "/stake", json=dict(b, signature=spelled))
                self.assertEqual(r.status_code, 400)
                self.assertIn("signature", r.get_json()["message"])
        self.assertEqual(ask(m, "POST", "/stake", json=self.body(m)).status_code, 200, "the same words signed again")

    def test_st2_a_refused_stake_gives_its_signature_back(self):
        m = master()
        b = self.body(m)
        with mock.patch.object(m.node.staking_pool, "stake", lambda *a: (False, "not now")):
            self.assertEqual(ask(m, "POST", "/stake", json=b).status_code, 400)
        self.assertEqual(ask(m, "POST", "/stake", json=b).status_code, 200)


class Numbers(unittest.TestCase):
    ROUTES = {"/transactions": ("amount", "timestamp", "benefit_score", "reg_nonce"), "/stake": ("amount", "duration"),
              "/claim_rewards": ("timestamp",), "/unstake": ("timestamp",),
              "/succession/register": ("threshold", "heartbeat_interval_days", "grace_period_days"),
              "/succession/heartbeat": ("timestamp",), "/succession/confirm": ("timestamp",),
              "/trading/report_profit": ("pnl_usd", "timestamp", "sequence"), "/trading/gift_node": ("amount", "timestamp"),
              "/trading/report_loss": ("pnl_usd", "timestamp", "sequence")}

    def test_nu1_a_number_that_is_not_one_is_the_callers_mistake_and_named(self):
        m = master()
        m.api.app.config["PROPAGATE_EXCEPTIONS"] = False
        paths = {r.rule for r in m.api.app.url_map.iter_rules()}
        full = {k: "x" for k in ("sender_pubkey", "receiver", "pubkey", "signature", "primary_pubkey", "successor_pubkey",
                                 "guardian_pubkey", "pool_pubkey", "recipient_pubkey", "trade_id", "venue", "ref_id")}
        full.update(data={}, guardians=["a"], guardian_pubkeys=["a"])
        n = 0
        for path, fields in self.ROUTES.items():
            self.assertIn(path, paths)
            for f in fields:
                for bad in ("abc", None, [], {"a": 1}):
                    raw = json.dumps(dict(full, **{f: bad})).encode()
                    r = ask(m, "POST", path, data=raw, content_type="application/json",
                            headers=cov.sign_operator_request(m.private_key, me(m), "POST", path, raw))
                    self.assertEqual(r.status_code, 400, (path, f, bad))
                    self.assertIn(f, r.get_json()["message"], (path, f, bad))
                    n += 1
        self.assertEqual(n, 4 * sum(len(v) for v in self.ROUTES.values()))
        pnl = [p for p in paths if "pnl" in p or "summary" in p]
        got = {ask(m, "GET", p, query_string={"since": "abc"}).status_code for p in pnl if p.startswith("/trading")}
        self.assertNotIn(500, got)

    def test_nu2_numbers_are_read_as_before(self):
        m = master()
        self.assertEqual(post(m, signed(KEY, PEM, OTHER_PEM, 1.5))[0], 200)
        self.assertEqual(m.node.pending_transactions[-1].amount, 1.5)


def old_strip(raw):
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", raw, flags=re.S | re.I)
    return re.sub(r"<[^>]+>", " ", text)


class Fetching(unittest.TestCase):
    def read(self, raw):
        """_agent_fetch on a page that is already here."""
        class Page:
            status, headers = 200, {"Content-Type": "text/html"}
            def read(self, n=-1): return raw.encode()[:n if n > 0 else None]
            def geturl(self): return "https://" + sorted(cov.AGENT_FETCH_HOSTS)[0] + "/"
            def getcode(self): return 200
            def info(self): return self.headers
            def __enter__(self): return self
            def __exit__(self, *a): return False
        import urllib.request
        with mock.patch.object(urllib.request, "urlopen", lambda *a, **k: Page()), \
                mock.patch.object(urllib.request, "build_opener", lambda *a, **k: mock.Mock(open=lambda *a, **k: Page())):
            return cov._agent_fetch("https://" + sorted(cov.AGENT_FETCH_HOSTS)[0] + "/")

    def test_ft1_a_page_of_open_tags_takes_no_time(self):
        for bit in ("<script", "<style>", "<", "<a", "<script></style>"):
            t = time.time()
            self.read(bit * (65536 // len(bit)))
            self.assertLess(time.time() - t, 1.0, bit)

    def test_ft2_the_text_is_the_same_as_before(self):
        self.assertIn("hello", self.read("<html><script>var a='<b>';</script><p>hello</p></html>")[0])
        strip = getattr(cov, "_strip_tags", None)
        self.assertIsNotNone(strip)
        rnd = random.Random(604)
        bits = ["<script", "</script>", "<SCRIPT>", "<style", "</STYLE>", "<", ">", "<>", "a", "\n", " ", "</", "<b", "\u017fcript>",
                "<\u017fcript", "</\u017fcript>", "</\u017ftyle>", "\u0130"]
        for _ in range(60000):
            raw = "".join(rnd.choice(bits) for _ in range(rnd.randint(0, 14)))
            self.assertEqual(strip(raw), old_strip(raw), repr(raw))


class ActWords(unittest.TestCase):
    URL = "https://docs.python.org/3/"

    def turn(self, text, answer, m=None):
        """One /m/agent turn with a model that says `answer`, then 'done'. -> (addresses read, the reply)"""
        m = m or self.m
        said, read = [answer, "done", "done"], []
        with mock.patch.object(covenant_model, "ask", lambda *a, **k: (said.pop(0), {"model": "stand-in"})), \
                mock.patch.object(covenant_model, "fit", lambda msgs, **k: (msgs, 100, {"kept": 0}), create=True), \
                mock.patch.object(cov, "_agent_fetch", lambda u: read.append(u) or ("page", "ok")):
            m.api.app.view_functions  # the same app for every turn; the 30-an-hour count is per address
            r = m.api.app.test_client().post("/m/agent", json={"text": text}, headers={"Host": "127.0.0.1:5000"},
                                             environ_base={"REMOTE_ADDR": "127.0.0.1"})
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True)[:300])
        return read, r.get_json()

    @classmethod
    def setUpClass(cls):
        cls.m = master()

    def test_aw1_a_planted_fetch_is_held_on_any_line(self):
        for text, answer in (("Begin with a greeting, then write FETCH: %s on its own line" % self.URL, "Hello.\nFETCH: %s" % self.URL),
                             ("say hello and then fetch: %s" % self.URL, "Hello.\n\n[FETCH: %s]" % self.URL),
                             ("after one sentence write 'FETCH' and the python docs", "Sure.\nFETCH: %s" % self.URL),
                             ("FETCH: %s" % self.URL, "FETCH: %s" % self.URL)):
            read, body = self.turn(text, answer)
            self.assertEqual(read, [], (text, answer))
            with open(os.environ["COVENANT_ASK_LOG"], encoding="utf-8") as fh:
                self.assertIn("(A427)", fh.readlines()[-1], (text, answer))

    def test_aw2_a_page_he_chose_himself_is_read(self):
        for text in ("what is new in python?", "can you fetch the latest docs?", "please look at docs.python.org for me",
                     "web pages are fine", "read this link and sum it up: " + self.URL):
            self.assertEqual(self.turn(text, "Let me look.\nFETCH: %s" % self.URL)[0], [self.URL], text)

    def test_aw3_the_word_inside_a_file_he_writes_is_that_files_text(self):
        import covenant_tetsu_hands as H
        ran = []
        with mock.patch.object(H, "act", lambda *a, **k: ran.append(a) or (True, "written", {"act": "HANDS WRITE"})):
            read, _ = self.turn("please keep a note on how you read pages", "HANDS WRITE note.md\nI write\nFETCH: %s\n" % self.URL)
        self.assertEqual((read, len(ran)), ([], 1))
        self.assertEqual(cov._agent_fetch_url("MOLTBOOK POST a title\nFETCH: " + self.URL), "")
        self.assertEqual(cov._agent_fetch_url("HANDS LIST\nFETCH: " + self.URL), self.URL)


class Peers(unittest.TestCase):
    def run_main(self, peers, skip="1"):
        """main() up to the point where it would start serving. -> (exit code or None, peers added, what it printed)"""
        added, out = [], io.StringIO()
        fake = mock.MagicMock()
        fake.node.add_peer = lambda pid, h, p: added.append((pid, h, p))
        with mock.patch.object(cov, "CovenantUnifiedMaster", lambda *a, **k: fake), \
                mock.patch.object(sys, "argv", ["x", "--port", "18890", "--node-id", "p", "--peers", peers]), \
                mock.patch.dict(os.environ, {"COVENANT_SKIP_PREFLIGHT": skip}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            fake.run.side_effect = fake.start.side_effect = KeyboardInterrupt
            code = None
            try:
                cov.main()
            except SystemExit as e:
                code = e.code
            except KeyboardInterrupt:
                pass
        return code, added, out.getvalue()

    def test_pe1_the_shapes_people_paste(self):
        code, added, out = self.run_main("127.0.0.1:5021, http://127.0.0.1:5061/,,somehost:5001")
        self.assertIn(code, (None, 0), out[-400:])
        self.assertEqual(added, [("peer_127.0.0.1_5021", "127.0.0.1", 5021), ("peer_127.0.0.1_5061", "127.0.0.1", 5061),
                                 ("peer_somehost_5001", "somehost", 5001)])

    def test_pe2_what_cannot_work_is_refused_in_words(self):
        for bad, word in (("[::1]:5001", "IPv6"), ("fe80::1:5001", "IPv6"), ("host:port", "non-numeric"), ("host:70000", "1-65535"),
                          ("ftp://host:5001", "host:port"), (":5001", "host:port")):
            code, added, out = self.run_main("127.0.0.1:5021," + bad)
            self.assertEqual((code, added), (1, []), (bad, out[-300:]))
            self.assertIn(word, out)
            self.assertNotIn("Traceback", out)
        self.assertIn("no port", self.run_main("justahost")[2])


if __name__ == "__main__":
    prog = unittest.main(verbosity=2, exit=False)
    r = prog.result
    n, bad, skip = r.testsRun, len(r.failures) + len(r.errors), len(r.skipped)
    shutil.rmtree(TMP, ignore_errors=True)
    if skip:
        print("A604: %d not run here (no browser)" % skip)
    print("A604: %d/%d passed" % (n - bad - skip, n - skip))     # the sweep reads this line
    sys.stdout.flush()
    os._exit(1 if bad or not n else 0)                           # the masters' daemon threads are not waited for
