#!/usr/bin/env python3
"""
PL3 -- the both-ways guard for public_ledger.py (written 2026-11-03, on main since A656, 2027-01-01).

Written as PL1 on a branch that was never merged; that name belongs to the phone message line here. Five checks at the
end are new: three for faults of the November limits themselves, two for safeguards no check noticed (A656).

The artifact for finding C4 (cross-system security review, 2026-11-02 divvy):
ChatGPT (area 9, High effort) raised three findings on public_ledger.py and
Claude confirmed all three against the real code. This suite pins each fix and,
for each, drives the guard BOTH ways -- with the guard, the flaw is gone; remove
the guard (a dummy lock, a redirect-following opener, an exhausted permit pool)
and the flaw returns. A green that was never observed turning red is not a check
(rule 8).

  C4a  slowloris / unbounded client wait  -> Handler.timeout drops a stalled client
  C4b  cache stampede + stale timestamp    -> single-flight lock; timestamp after fetch
  C4c  upstream redirect escapes the origin -> _NoRedirect opener refuses to follow 3xx

A second cross-system round (DeepSeek, 2026-11-03; Claude confirmed against the
code) found that the C4a fix was partial and two more amplifiers remained:

  F1   unbounded threads / slow-drip        -> _BoundedServer caps live connections
  F2   /root re-parses up to 8 MiB each hit -> derived head cached per chain fill
  F3   upstream status echoed to the public -> generic 502, code not relayed

Pure stdlib, loopback only, ephemeral ports. No node required.
"""
from __future__ import annotations

import http.client
import importlib.util
import json
import os
import socket
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import public_ledger as pl


# --- tiny controllable upstream ------------------------------------------------

class _Upstream:
    """A throwaway HTTP server on an ephemeral loopback port.

    mode: "ok"       -> 200 with a small JSON body, counting each hit
          "redirect" -> 302 Location: http://127.0.0.1:<other>/private
          "slow"     -> 200 after `delay` seconds, counting each hit
    """

    def __init__(self, mode="ok", other_port=None, delay=0.0, body=b'{"chain":[]}'):
        self.mode = mode
        self.other_port = other_port
        self.delay = delay
        self.body = body
        self.hits = 0
        self._lock = threading.Lock()
        up = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                return

            def do_GET(self):               # noqa: N802
                with up._lock:
                    up.hits += 1
                if up.mode == "redirect":
                    self.send_response(302)
                    self.send_header(
                        "Location",
                        "http://127.0.0.1:%d/private" % up.other_port)
                    self.end_headers()
                    return
                if up.mode == "teapot":
                    self.send_error(418)
                    return
                if up.mode == "slow":
                    time.sleep(up.delay)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(up.body)))
                self.end_headers()
                self.wfile.write(up.body)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_address[1]
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.t.start()

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


def _clear_cache():
    pl._cache.clear()
    pl._head_cache = None


# --- C4c: redirects must not escape the fixed origin --------------------------

def test_redirect_not_followed():
    """The _NoRedirect opener refuses a 302; the 'private' target is never hit."""
    secret = _Upstream(mode="ok", body=b'{"chain":["SECRET"]}')
    front = _Upstream(mode="redirect", other_port=secret.port)
    try:
        pl.NODE_PORT = front.port
        _clear_cache()
        code, body = pl._fetch_chain()
        assert code == 502, "a redirect should surface as 502, got %d" % code
        assert b"SECRET" not in body, "relay followed the redirect and leaked the target"
        assert secret.hits == 0, "the redirect target was fetched (hits=%d)" % secret.hits
    finally:
        front.stop()
        secret.stop()


def test_redirect_WOULD_follow_without_guard():
    """RED direction: a redirect-following opener DOES reach the private target --
    proving the _NoRedirect guard is what closes it, not the fixed URL alone."""
    secret = _Upstream(mode="ok", body=b'{"chain":["SECRET"]}')
    front = _Upstream(mode="redirect", other_port=secret.port)
    saved = pl._OPENER
    try:
        pl.NODE_PORT = front.port
        pl._OPENER = urllib.request.build_opener()   # stock opener FOLLOWS 3xx
        _clear_cache()
        code, body = pl._fetch_chain()
        assert code == 200 and b"SECRET" in body, \
            "stock opener should have followed to the target (got %d)" % code
        assert secret.hits == 1, "expected the target to be hit once, got %d" % secret.hits
    finally:
        pl._OPENER = saved
        front.stop()
        secret.stop()


# --- C4b: single-flight + timestamp-after-fetch -------------------------------

def test_single_flight_collapses_concurrent_misses():
    """N concurrent misses open exactly ONE upstream connection."""
    up = _Upstream(mode="slow", delay=0.4)
    try:
        pl.NODE_PORT = up.port
        _clear_cache()
        results = []

        def go():
            results.append(pl._fetch_chain())

        threads = [threading.Thread(target=go) for _ in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert all(c == 200 for c, _ in results), "every caller should get 200"
        assert up.hits == 1, "single-flight expected 1 upstream hit, got %d" % up.hits
    finally:
        up.stop()


def test_WITHOUT_lock_stampedes():
    """RED direction: replace the lock with a no-op and the N misses all fetch --
    proving the lock is load-bearing."""
    class _NoLock:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    up = _Upstream(mode="slow", delay=0.4)
    saved = pl._cache_lock
    try:
        pl.NODE_PORT = up.port
        pl._cache_lock = _NoLock()
        _clear_cache()
        threads = [threading.Thread(target=pl._fetch_chain) for _ in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert up.hits > 1, "without the lock the misses should stampede, got %d" % up.hits
    finally:
        pl._cache_lock = saved
        up.stop()


def test_timestamp_recorded_after_fetch():
    """A slow fetch is cached with a post-fetch timestamp, not the pre-fetch one."""
    up = _Upstream(mode="slow", delay=0.5)
    try:
        pl.NODE_PORT = up.port
        _clear_cache()
        t0 = time.time()
        pl._fetch_chain()
        ts = pl._cache["chain"][0]
        assert ts - t0 >= 0.4, \
            "cache timestamp must be recorded after the ~0.5s fetch (delta=%.3f)" % (ts - t0)
    finally:
        up.stop()


# --- C4a: slowloris / client timeout ------------------------------------------

def test_production_handler_has_timeout():
    assert pl.Handler.timeout is not None, "Handler.timeout must be set (slowloris)"
    assert 0 < pl.Handler.timeout, "Handler.timeout must be positive"


def test_slow_client_is_dropped():
    """A client that sends a partial request and stalls is dropped within the
    handler timeout, instead of holding a thread open indefinitely."""
    class Slow(pl.Handler):
        timeout = 1.0

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        s.sendall(b"GET /chain HTTP/1.1\r\nHost: x\r\n")   # no terminating blank line
        s.settimeout(5)
        start = time.time()
        data = s.recv(65536)      # server closes (b'') or errors when it times out
        elapsed = time.time() - start
        s.close()
        assert elapsed < 4.0, "slow client was not dropped promptly (%.1fs)" % elapsed
        # b'' = clean close on timeout; a 408-style response also counts as "dropped".
        assert data == b"" or b"HTTP/1." in data, "unexpected server behaviour"
    finally:
        srv.shutdown()
        srv.server_close()


# --- C4a defence-in-depth: concurrency cap ------------------------------------

def test_concurrency_cap_sheds_load():
    """With every in-flight permit held, a new request gets 503; freed, it is served."""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), pl.Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    acquired = 0
    try:
        while pl._inflight.acquire(blocking=False):
            acquired += 1
        assert acquired == pl.MAX_INFLIGHT, \
            "expected to drain %d permits, drained %d" % (pl.MAX_INFLIGHT, acquired)

        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/")          # "/" is static, needs no upstream
        busy = conn.getresponse().status
        conn.close()
        assert busy == 503, "exhausted permits should shed with 503, got %d" % busy

        pl._inflight.release()
        acquired -= 1
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/")
        ok = conn.getresponse().status
        conn.close()
        assert ok == 200, "with a permit free, / should serve 200, got %d" % ok
    finally:
        for _ in range(acquired):
            pl._inflight.release()
        srv.shutdown()
        srv.server_close()


# --- F1: connection cap bounds threads (slow-drip / fan-out) ------------------

def test_connection_cap_refuses_past_limit():
    """_BoundedServer refuses connections past its cap instead of spawning an
    unbounded number of threads: with the cap filled by idle connections, the
    next connection is closed promptly by the server."""
    srv = pl._BoundedServer(("127.0.0.1", 0), pl.Handler)
    srv._conns = threading.BoundedSemaphore(2)       # small cap for the test
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    held = []
    try:
        for _ in range(2):                           # fill both permits, idle
            held.append(socket.create_connection(("127.0.0.1", port), timeout=5))
        time.sleep(0.4)                              # let the accept loop take them
        s3 = socket.create_connection(("127.0.0.1", port), timeout=5)
        s3.settimeout(3)
        start = time.time()
        data = s3.recv(65536)                        # refused -> prompt clean close
        elapsed = time.time() - start
        s3.close()
        assert data == b"" and elapsed < 2.0, \
            "a connection past the cap should be closed promptly (got %r in %.1fs)" % (data, elapsed)
    finally:
        for s in held:
            s.close()
        srv.shutdown()
        srv.server_close()


def test_WITHOUT_cap_connection_not_refused():
    """RED direction: a plain ThreadingHTTPServer does NOT refuse the extra
    connection -- it spawns another thread and the socket stays open, which is the
    unbounded-threads flaw. Proves the connection cap is load-bearing, not the
    per-request _inflight gate."""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), pl.Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    held = []
    try:
        for _ in range(2):
            held.append(socket.create_connection(("127.0.0.1", port), timeout=5))
        time.sleep(0.4)
        s3 = socket.create_connection(("127.0.0.1", port), timeout=5)
        s3.settimeout(1.5)
        start = time.time()
        try:
            data = s3.recv(65536)                    # stays open -> recv blocks
            closed = (data == b"")
        except socket.timeout:
            closed = False
        elapsed = time.time() - start
        s3.close()
        assert not closed and elapsed >= 1.4, \
            "plain server should leave the extra connection open, not refuse it"
    finally:
        for s in held:
            s.close()
        srv.shutdown()
        srv.server_close()


# --- F2: /root derives the head once per cache fill, not per request ----------

def _count_head_parses(reset_each_call):
    up = _Upstream(mode="ok", body=b'{"chain":[{"index":1,"hash":"h"}]}')
    saved_loads = pl.json.loads
    calls = {"n": 0}

    def counting(*a, **k):
        calls["n"] += 1
        return saved_loads(*a, **k)
    try:
        pl.NODE_PORT = up.port
        _clear_cache()
        pl.json.loads = counting
        for _ in range(10):
            if reset_each_call:
                pl._head_cache = None                # defeat the cache (pre-fix)
            code, _ = pl._head()
            assert code == 200
        return calls["n"]
    finally:
        pl.json.loads = saved_loads
        pl._head_cache = None
        up.stop()


def test_root_parses_once_per_window():
    """With the derived-head cache, 10 /root calls in one cache window parse once."""
    n = _count_head_parses(reset_each_call=False)
    assert n == 1, "head parsed %d times; expected once per cache window" % n


def test_WITHOUT_head_cache_reparses_every_call():
    """RED direction: without a persistent head cache, each /root re-parses the
    whole ledger -- the F2 amplifier. Proves the cache is load-bearing."""
    n = _count_head_parses(reset_each_call=True)
    assert n == 10, "without the head cache each call should parse; got %d" % n


# --- A656: faults of the November limits themselves ----------------------------

def _limit_used_for(size):
    """The time limit the real handler sets while it writes an answer of `size` bytes."""
    seen = []

    class H(pl.Handler):
        def setup(self):
            super().setup()
            real, conn = self.wfile, self.connection

            class W:
                def write(self, b):
                    if len(b) == size:
                        seen.append(conn.gettimeout())
                    return real.write(b)

                def flush(self):
                    return real.flush()

                def __getattr__(self, name):
                    return getattr(real, name)
            self.wfile = W()

    up = _Upstream(body=b"x" * size)
    srv = pl._BoundedServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        pl.NODE_PORT = up.port
        _clear_cache()
        conn = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
        conn.request("GET", "/chain")
        got = len(conn.getresponse().read())
        conn.close()
        assert got == size and len(seen) == 1, "got %d bytes, writes seen %r" % (got, seen)
        return seen[0]
    finally:
        srv.shutdown()
        srv.server_close()
        up.stop()


def test_time_limit_grows_with_the_answer():
    """A slow but honest reader of a large ledger is not cut off in the middle; a small answer keeps a short limit."""
    big, small = _limit_used_for(4 * 1024 * 1024), _limit_used_for(1000)
    need = 4 * 1024 * 1024 / pl.MIN_READ_RATE
    assert big >= need, "4 MB must be allowed %.0f s, got %.0f" % (need, big)
    assert small < pl.CLIENT_TIMEOUT + 1, "a small answer must not get a long limit (%.0f s)" % small


def test_head_keeps_the_time_of_its_own_body():
    """A refresh while the head is being read must not leave the old head under the new time."""
    def chain(n):
        return json.dumps({"chain": [{"index": i, "hash": "h%d" % i} for i in range(n)]}).encode()
    saved, now = pl.json.loads, time.time()

    def refresh_meanwhile(b, *a, **k):
        pl._cache["chain"] = (now, 200, chain(2))
        return saved(b, *a, **k)
    _clear_cache()
    pl._cache["chain"] = (now - 1, 200, chain(1))
    try:
        pl.json.loads = refresh_meanwhile
        first = saved(pl._head()[1])["head"]
    finally:
        pl.json.loads = saved
    second = json.loads(pl._head()[1])["head"]
    _clear_cache()
    assert (first, second) == ("h0", "h1"), "heads read: %r" % ((first, second),)


def test_a_worker_that_cannot_start_gives_its_place_back():
    srv = pl._BoundedServer(("127.0.0.1", 0), pl.Handler)
    saved = threading.Thread.start

    def cannot(self):
        raise RuntimeError("can't start new thread")
    refused = 0
    try:
        threading.Thread.start = cannot
        for _ in range(3):
            a, b = socket.socketpair()
            try:
                srv.process_request(a, ("127.0.0.1", 1))
            except RuntimeError:
                refused += 1
            a.close()
            b.close()
    finally:
        threading.Thread.start = saved
        srv.server_close()
    left = 0
    while srv._conns.acquire(blocking=False):
        left += 1
    assert (refused, left) == (3, pl.MAX_CONN), "refused %d, places left %d of %d" % (refused, left, pl.MAX_CONN)


def test_upstream_status_is_not_told():
    """What the node answered is internal: a reader gets a plain 502 and no number."""
    up = _Upstream(mode="teapot")
    try:
        pl.NODE_PORT = up.port
        _clear_cache()
        code, body = pl._fetch_chain()
        assert code == 502 and b"418" not in body, "got %d %r" % (code, body)
    finally:
        up.stop()


def test_a_proxy_setting_does_not_send_the_ledger_elsewhere():
    """The module is loaded afresh with a proxy in the environment: the node is asked, the proxy is not."""
    names = ("http_proxy", "HTTP_PROXY", "no_proxy", "NO_PROXY")
    saved = {n: os.environ.get(n) for n in names}
    up, proxy = _Upstream(body=b'{"chain":["node"]}'), _Upstream(body=b'{"chain":["proxy"]}')
    try:
        for n in names:
            os.environ.pop(n, None)
        os.environ["http_proxy"] = "http://127.0.0.1:%d" % proxy.port
        spec = importlib.util.spec_from_file_location("pl_fresh", pl.__file__)
        fresh = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fresh)
        fresh.NODE_PORT = up.port
        code, body = fresh._fetch_chain()
        assert (code, up.hits, proxy.hits) == (200, 1, 0), "code %d, node asked %d, proxy asked %d" % (
            code, up.hits, proxy.hits)
    finally:
        for n, v in saved.items():
            os.environ.pop(n, None)
            if v is not None:
                os.environ[n] = v
        up.stop()
        proxy.stop()


TESTS = [
    test_redirect_not_followed,
    test_redirect_WOULD_follow_without_guard,
    test_single_flight_collapses_concurrent_misses,
    test_WITHOUT_lock_stampedes,
    test_timestamp_recorded_after_fetch,
    test_production_handler_has_timeout,
    test_slow_client_is_dropped,
    test_concurrency_cap_sheds_load,
    test_connection_cap_refuses_past_limit,
    test_WITHOUT_cap_connection_not_refused,
    test_root_parses_once_per_window,
    test_WITHOUT_head_cache_reparses_every_call,
    test_time_limit_grows_with_the_answer,
    test_head_keeps_the_time_of_its_own_body,
    test_a_worker_that_cannot_start_gives_its_place_back,
    test_upstream_status_is_not_told,
    test_a_proxy_setting_does_not_send_the_ledger_elsewhere,
]


def main() -> int:
    passed = 0
    failed = 0
    for fn in TESTS:
        try:
            fn()
            passed += 1
        except Exception as e:                               # noqa: BLE001
            failed += 1
            print("  FAIL %s: %s" % (fn.__name__, e))
    total = passed + failed
    print("PL3: %d/%d passed" % (passed, total))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
