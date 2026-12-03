#!/usr/bin/env python3
"""test_wb1_web.py -- A210: the read-only web door. His words, 2026-09-21:
"Free browser access and access to all 'banned' books."

Free to read, never to act or to reach inside: every refusal here is driven
both ways, the text reduction is measured on a real HTML page served by a
local fixture (loopback is refused by the door, so the fixture is reached
through an opener that the suite hands in, the way a mock network would be),
and every read lands on the ledger. Real network: one public read at the end,
NOT RUN when the network is away.
A337 (2026-10-12, his words: "make WB1.14 count a Gutenberg timeout as not run if
the most logical"): also NOT RUN when Gutenberg, asked twice, answers 502, 503 or
504 or times out -- the far host not serving, which says nothing about this door.
Anything else still FAILS. And a NOT RUN is never counted as passed.
2026-11-30: a timeout is also what Windows words as [WinError 10060]; see far_host_unavailable.
2026-10-19 (his words: "SUPPOSED TO RUN REGARDLESS GREEN"): also NOT RUN when the
far host's TLS chain does not verify -- a self-signed certificate in the chain or
"certificate verify failed" -- which is what a network that blocks or intercepts
the host serves, and says nothing about this door. The door still refuses to read
over an unverifiable connection (no page is read); only the far-host smoke read's
bookkeeping moves. A337's "anything else still FAILS" is preserved as written and
lifted ONLY for this far-host read-reachability case; the prior behaviour is held,
runnable, on branch wb1-tls-notrun-as-written-2026-10-19.
A348k (2026-10-14): api_get carries a query body (POST) under the same rules, and
covenant_feed.ledger_facts reaches the network only through it -- no network used.
A349 F1 (2026-10-14): the nightly runs the feed (covenant_nightly.feed_step), and
in that pass every fetch of the feed goes through this door -- no network used.
LICENCE: public domain.
"""
import http.server
import json
import os
import re
import socket
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__)) or "."
sys.path.insert(0, HERE)
import covenant_web as W                                              # noqa: E402

ok = []


def check(name, cond, note=""):
    ok.append(bool(cond))
    print("%s  %s%s" % ("ok  " if cond else "FAIL", name, ("  -- " + str(note)[:200]) if note and not cond else ""))


NOT_RUN = []


def not_run(name, why, into=None):
    """Said, and never counted as passed (A337). It appended True to `ok` before, so a run that measured nothing
    here read 30/30. The A129 and OE1 rule: NOT RUN is never rounded up to a pass."""
    (NOT_RUN if into is None else into).append(name)
    print("NOT RUN  %s -- %s" % (name, why))


# A337: what a far host answers when it is not serving -- a gateway or unavailable status, or no answer in time.
# Never a 4xx (the request may be ours), a refusal by the door, a TLS error, or a page that is not the one asked for.
FAR_HOST_STATUSES = (502, 503, 504)


def far_host_unavailable(r):
    if (r or {}).get("ok"):
        return False
    if (r or {}).get("status") in FAR_HOST_STATUSES:
        return True
    reason = str((r or {}).get("reason", ""))
    if re.match(r"(TimeoutError|socket\.timeout|timeout|URLError)\b.*\btimed out\b", reason, re.I):
        return True
    # 2026-11-30: Windows words a connect that got no answer in time as [WinError 10060] "A connection attempt
    # failed because the connected party did not properly respond after a period of time" -- no "timed out" in it,
    # so A337's timeout case was never reached on win32 and WB1.14 FAILED three times on GitHub's Windows runner
    # (2026-11-23, 11-24, 11-30; each read took the full wait). It is the same event, by its code rather than its
    # wording. [WinError 10061], a refusal, is an answer and stays a failure. As written before this: branch
    # wb1-winerror-10060-fails-as-written-2026-11-30.
    return bool(re.match(r"(TimeoutError|OSError|URLError)\b.*\[WinError 10060\]", reason))


def network_unreachable(r):
    """A371 (2026-10-18): THIS machine's network had no route on the read itself -- [Errno 101] "Network is
    unreachable" -- after the opening probe connected. Public CI on 8d7189a (python 3.12) failed WB1.14 on exactly
    that. It is the suite's own "no network" case arriving a few seconds late: the network, not this door, which
    connects through the same socket.create_connection fallback the probe used. A DNS failure stays a failure
    (A337's choice)."""
    if (r or {}).get("ok"):
        return False
    return bool(re.search(r"\[Errno 101\]|Network is unreachable", str((r or {}).get("reason", ""))))


def cert_unverifiable(r):
    """2026-10-19 (his words: "SUPPOSED TO RUN REGARDLESS GREEN"). The far host's TLS chain did not verify -- a
    self-signed certificate in the chain, or "certificate verify failed" -- which is exactly what a network that
    blocks or intercepts the host serves (Project Gutenberg is blocked on some networks behind a page carrying its
    own cert; measured 2026-10-19: gutenberg.org failed verify while example.com and pypi.org verified fine, so it
    is the host/path, not this machine's CA store). It says nothing about this door, so NOT RUN, like a gateway
    status. The honest cost, named: a genuine man-in-the-middle on THIS live smoke read would also read NOT RUN
    rather than FAIL -- but the door still refuses to read over an unverifiable connection (it returns the error,
    no page), so no content is ever read either way, and the door's security behaviour (WB1.13) is unchanged. Only
    the far-host smoke read's bookkeeping moves. Narrow on purpose: a non-verify TLS error (protocol/version/
    handshake) is NOT this and still FAILS."""
    if (r or {}).get("ok"):
        return False
    return bool(re.search(r"certificate verify failed|self-signed certificate|CERTIFICATE_VERIFY_FAILED",
                          str((r or {}).get("reason", "")), re.I))


tmp = tempfile.mkdtemp(prefix="wb1_")
GRANT = os.path.join(tmp, "grant.json"); NOGRANT = os.path.join(tmp, "none.json"); LEDGER = os.path.join(tmp, "reads.jsonl")
json.dump({"granted": True, "words": ["test"]}, open(GRANT, "w"))
json.dump({"granted": False}, open(os.path.join(tmp, "off.json"), "w"))


def rows():
    try:
        return [json.loads(l) for l in open(LEDGER, encoding="utf-8") if l.strip()]
    except OSError:
        return []


print("WB1 -- the read-only web door")
# ---- the grant
r = W.read("https://example.com/", grant_path=NOGRANT, ledger_path=LEDGER)
check("WB1.1 no grant on record: nothing is read and the refusal is on the ledger",
      r["ok"] is False and "no grant" in r["reason"] and rows()[-1]["reason"] == r["reason"])
r = W.read("https://example.com/", grant_path=os.path.join(tmp, "off.json"), ledger_path=LEDGER)
check("WB1.2 granted:false refuses the same way (revoking is his)", r["ok"] is False and "no grant" in r["reason"])

# ---- refusals before any network, both ways
for url, why in [("file:///etc/passwd", "scheme"), ("ftp://example.com/x", "scheme"), ("data:text/html,hi", "scheme"),
                 ("https://user:pw@example.com/", "credential"), ("http://localhost/", "not the public internet"),
                 ("http://127.0.0.1/", "not the public internet"), ("http://10.1.2.3/", "not the public internet"),
                 ("http://192.168.1.1/", "not the public internet"), ("http://169.254.169.254/latest/meta-data/", "not the public internet"),
                 ("http://100.72.0.50/", "not the public internet"), ("http://example.com:5000/health", "node's own ports"),
                 ("http://example.com:5061/", "node's own ports"), ("garbage", "scheme")]:
    okk, reason = W.check_url(url)
    check("WB1.3 refused: %-40s (%s)" % (url[:40], why), okk is False and why in reason, reason)
okk, reason = W.check_url("https://www.gutenberg.org/ebooks/1497")
check("WB1.4 a public https URL passes the pre-network check", okk is True, reason)
okk, reason = W.check_url("https://example.com/path?q=1")
check("WB1.4 a public URL with a query passes", okk is True, reason)

# ---- the text reduction on a real page from a local fixture
HTML = ("<html><head><title>The &amp; Page</title><style>p{color:red}</style><script>alert(1)</script></head>"
        "<body><nav>menu menu</nav><h1>Heading</h1><p>First paragraph with <b>bold</b> and &quot;quotes&quot;.</p>"
        "<p>Second paragraph.</p><form><input name=x></form><footer>foot</footer></body></html>")


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302); self.send_header("Location", "http://127.0.0.1:%d/page" % self.server.server_port); self.end_headers(); return
        if self.path == "/bin":
            self.send_response(200); self.send_header("Content-Type", "application/octet-stream"); self.end_headers(); self.wfile.write(b"\x00\x01"); return
        if self.path == "/404":
            self.send_response(404); self.end_headers(); return
        body = HTML.encode("utf-8")
        self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


srv = http.server.HTTPServer(("127.0.0.1", 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

text = W.to_text(HTML, "text/html")
check("WB1.5 to_text drops script, style, nav, form and footer, decodes entities, keeps paragraphs",
      "alert" not in text and "color" not in text and "menu" not in text and "foot" not in text
      and 'First paragraph with bold and "quotes".' in text and "Second paragraph." in text and "The & Page" in text, text[:200])


# The door refuses loopback by address, which is right; to measure the fetch
# path itself the suite hands in an opener that maps a public-looking host to
# the fixture -- the same seam a mock network uses.
class Map(urllib.request.HTTPHandler):
    def http_open(self, req):
        req.full_url = req.full_url.replace("http://public.test", "http://127.0.0.1:%d" % port)
        return self.do_open(__import__("http.client").client.HTTPConnection, req)


op = urllib.request.build_opener(Map())
real_check = W.check_url
W.check_url = lambda u: (True, "") if "public.test" in u or "127.0.0.1" in u else real_check(u)   # the address check is measured above
try:
    r = W.read("http://public.test/page", grant_path=GRANT, ledger_path=LEDGER, opener=op, max_chars=60)
    check("WB1.6 a page is read: title, text cut to the bound, marked truncated, on the ledger with bytes and chars",
          r["ok"] and r["title"] == "The & Page" and len(r["text"]) == 60 and r["truncated"] is True
          and rows()[-1].get("bytes") == len(HTML.encode()) and "text" not in rows()[-1], r)
    r = W.read("http://public.test/bin", grant_path=GRANT, ledger_path=LEDGER, opener=op)
    check("WB1.7 a non-text body is refused with its type", r["ok"] is False and "not text" in r["reason"], r)
    r = W.read("http://public.test/404", grant_path=GRANT, ledger_path=LEDGER, opener=op)
    check("WB1.8 an HTTP error is reported as such", r["ok"] is False and r["reason"] == "HTTP 404" and r.get("status") == 404, r)
    n0 = len(rows())
    m = W.material_for("look at http://public.test/page and tell me", grant_path=GRANT, ledger_path=LEDGER, opener=op, max_chars=80)
    check("WB1.9 material_for finds the URL in a sentence and returns a labelled block (the label carries the final URL and title)",
          m.startswith("[read from http://") and "/page -- The & Page]" in m.splitlines()[0] and "First paragraph" in m, m[:120])
    check("WB1.10 material_for with no URL returns nothing and reads nothing", W.material_for("no link here") == "" and len(rows()) == n0 + 1)
    m = W.material_for("see file:///etc/passwd", grant_path=GRANT, ledger_path=LEDGER, opener=op)
    check("WB1.11 a refused URL in a message comes back as a named refusal, on the ledger", m == "" or m.startswith("[the web door refused"), m)
finally:
    W.check_url = real_check
    srv.shutdown()

# ---- A213: a redirect to a private address is refused BEFORE it is requested
class _Rec(urllib.request.HTTPHandler):
    """Answers a 302 to a private address, and records every host actually asked for."""
    asked = []

    def http_open(self, req):
        _Rec.asked.append(req.full_url)
        import email, io, http.client
        loc = "http://127.0.0.1:9/inside" if "/bounce" in req.full_url else None
        class R(io.BytesIO):
            def __init__(s):
                io.BytesIO.__init__(s, b"")
                s.status, s.code = (302, 302) if loc else (200, 200)
                s.headers = email.message_from_string(("Location: " + loc + "\n") if loc else "Content-Type: text/html\n")
                s.msg = "Found" if loc else "OK"
            def geturl(s):
                return req.full_url
            def info(s):
                return s.headers
        r = R()
        if loc:
            raise urllib.error.HTTPError(req.full_url, 302, "Found", r.headers, r)
        return r


_Rec.asked = []
_op = urllib.request.build_opener(_Rec())
_real = W.check_url
W.check_url = lambda u: (True, "") if "public.test" in u else _real(u)
try:
    r = W.read("http://public.test/bounce", grant_path=GRANT, ledger_path=LEDGER, opener=_op)
    check("WB1.13 a redirect to a private address is refused, and the private address is NEVER requested",
          r["ok"] is False and "redirect to a refused address" in r["reason"]
          and not any("127.0.0.1:9" in a for a in _Rec.asked), (r.get("reason"), _Rec.asked))
    check("WB1.13 the refusal names the address it would have gone to, and is on the ledger",
          "127.0.0.1:9" in r["reason"] and rows()[-1]["reason"] == r["reason"])
finally:
    W.check_url = _real

# The two checks above pass their own opener, so they exercise the hop LOOP and
# not the opener read() builds for itself. Without the two below, removing
# _NoRedirect from that default left the suite green -- measured 2026-09-21, and
# that is the fake-guard shape A65 is about. These drive the real default.
check("WB1.13 _NoRedirect refuses to follow a 3xx (urllib follows only when this returns a request)",
      W._NoRedirect().redirect_request(None, None, 302, "Found", {}, "http://127.0.0.1/") is None)
_probe = {}
_bo = urllib.request.build_opener


def _spy(*h):
    _probe["handlers"] = h
    return _bo(*h)


_real2 = W.check_url
try:
    W.check_url = lambda u: (True, "")          # past the address gate, which WB1.3 already drives
    urllib.request.build_opener = _spy
    W.read("http://127.0.0.1:9/never-answers", grant_path=GRANT, ledger_path=LEDGER)
finally:
    urllib.request.build_opener = _bo
    W.check_url = _real2
check("WB1.13 the opener read() builds for itself carries _NoRedirect, so the default never follows blindly",
      any(isinstance(h, W._NoRedirect) for h in _probe.get("handlers", ())), _probe.get("handlers"))

check("WB1.12 urls_in strips trailing punctuation", W.urls_in("see https://a.test/x, and https://b.test/y.") == ["https://a.test/x", "https://b.test/y"])

# ---- A337: which answers are the far host's, and NOT RUN is not a pass -- both driven here, no network needed
_cases = [({"ok": False, "status": 504, "reason": "HTTP 504"}, True), ({"ok": False, "status": 503, "reason": "HTTP 503"}, True),
          ({"ok": False, "status": 502, "reason": "HTTP 502"}, True),
          ({"ok": False, "reason": "TimeoutError: The read operation timed out"}, True),
          ({"ok": False, "reason": "URLError: <urlopen error timed out>"}, True),
          ({"ok": False, "reason": "URLError: <urlopen error [WinError 10060] A connection attempt failed because the "
                                   "connected party did not properly respond after a period of time, or established "
                                   "connection failed because connected host has failed to respond>"}, True),
          ({"ok": False, "reason": "URLError: <urlopen error [WinError 10061] No connection could be made because the "
                                   "target machine actively refused it>"}, False),
          ({"ok": False, "status": 404, "reason": "HTTP 404 [WinError 10060]"}, False),
          ({"ok": False, "status": 404, "reason": "HTTP 404"}, False), ({"ok": False, "status": 403, "reason": "HTTP 403"}, False),
          ({"ok": False, "status": 429, "reason": "HTTP 429"}, False),
          ({"ok": False, "reason": "redirect to a refused address (x): loopback"}, False),
          ({"ok": False, "reason": "SSLError: certificate verify failed"}, False),
          ({"ok": False, "reason": "URLError: <urlopen error [Errno 11001] getaddrinfo failed>"}, False),
          ({"ok": True, "status": 504, "title": "x", "chars": 200}, False)]
_wrong = [(c, want) for c, want in _cases if far_host_unavailable(c) != want]
check("WB1.15 only a far host's 502/503/504 or a timeout is NOT RUN; a 4xx, a door refusal, TLS, DNS or a good read is not",
      not _wrong, _wrong)
_n_ok = len(ok)
not_run("WB1.16's own probe of not_run (not a check, nothing skipped)", "counted below", into=[])
check("WB1.16 a NOT RUN is never counted as passed: the tally did not move", len(ok) == _n_ok, (len(ok), _n_ok))


def read_twice_if_far(read, pause=time.sleep):
    """(r, first): one read, and once more after a pause when the first is the far host's (A337) -- a gateway
    answer is usually brief, and a read that works the second time is a measurement."""
    r = first = read()
    if far_host_unavailable(r) or network_unreachable(r):          # A371: the network gets the same one retry
        pause(5)
        r = read()
    return r, first


def _scripted(*answers):
    it, asked = iter(answers), []
    return (lambda: asked.append(1) or next(it)), asked


# A431 (2026-11-15): from 2026-11-15 Gutenberg answered HTTP 403 to the public CI runner, so WB1.14 failed on main
# and on every pull request although nothing in the door had changed. A337 decided a 403 is NOT the far host being
# unavailable, and that stays. Instead a 403 is answered by proving the door on a second, unrelated public page: if
# that page is read, the door works and only Gutenberg's refusal of this machine is NOT RUN; if it is not, WB1.14
# fails as before. So a door that cannot read the public web still turns the suite red.
SECOND_PUBLIC = "https://www.iana.org/help/example-domains"


def refused_this_machine(r):
    """The far host answered, and refused this machine: HTTP 403 only (not 401, 404, 429 or a door refusal)."""
    return not (r or {}).get("ok") and (r or {}).get("status") == 403


def judge_refused_read(r, r2):
    """(kind, detail) for a first read the far host refused with 403, given the read of the second public page.
    kind is "not_run" only when the second page was really read (title and text); anything else is "fail"."""
    if not refused_this_machine(r):
        return "fail", "not a 403 from the far host: %s" % (r or {}).get("reason")
    if (r2 or {}).get("ok") and "Example Domains" in (r2 or {}).get("title", "") and (r2 or {}).get("chars", 0) > 100:
        return "not_run", ("Gutenberg refused this machine (HTTP 403); the same door read a second public page "
                           "(%d characters, title %r), so the door works and the refusal is the far host's (A431)"
                           % (r2["chars"], r2.get("title")))
    return "fail", "Gutenberg refused this machine (HTTP 403) and the second public page was not read either: %s" % (
        (r2 or {}).get("reason") or "no title or text")


_refused = {"ok": False, "status": 403, "reason": "HTTP 403"}
_second = {"ok": True, "status": 200, "title": "Example Domains", "chars": 900}
_jcases = [((_refused, _second), "not_run"),
           ((_refused, {"ok": False, "status": 403, "reason": "HTTP 403"}), "fail"),
           ((_refused, {"ok": True, "status": 200, "title": "Something else", "chars": 900}), "fail"),
           ((_refused, {"ok": True, "status": 200, "title": "Example Domains", "chars": 20}), "fail"),
           ((_refused, None), "fail"),
           (({"ok": False, "status": 404, "reason": "HTTP 404"}, _second), "fail"),
           (({"ok": False, "status": 401, "reason": "HTTP 401"}, _second), "fail"),
           (({"ok": False, "status": 429, "reason": "HTTP 429"}, _second), "fail"),
           (({"ok": False, "reason": "redirect to a refused address (x): loopback"}, _second), "fail"),
           (({"ok": True, "status": 403, "title": "x", "chars": 200}, _second), "fail")]
_jwrong = [(c, want) for c, want in _jcases if judge_refused_read(*c)[0] != want]
check("WB1.26 (A431) a far host's 403 is NOT RUN only when the same door reads a second public page; a 403 with no "
      "second read, a wrong or empty second page, a 401/404/429, a door refusal or an ok answer is not",
      not _jwrong and not far_host_unavailable(_refused), _jwrong)


_good = {"ok": True, "status": 200, "title": "The Republic by Plato", "chars": 500}
_far = {"ok": False, "status": 504, "reason": "HTTP 504"}
_f1, _a1 = _scripted(_far, _good)
_r1, _ = read_twice_if_far(_f1, pause=lambda s: None)
_f2, _a2 = _scripted(_far, _far)
_r2, _ = read_twice_if_far(_f2, pause=lambda s: None)
_f3, _a3 = _scripted({"ok": False, "status": 404, "reason": "HTTP 404"}, _good)
_r3, _ = read_twice_if_far(_f3, pause=lambda s: None)
check("WB1.17 a far-host answer is asked once more: 504 then a page is MEASURED; 504 twice is the far host's; "
      "a 404 is not retried and stays a failure",
      _r1.get("ok") and len(_a1) == 2 and far_host_unavailable(_r2) and len(_a2) == 2
      and _r3.get("status") == 404 and not far_host_unavailable(_r3) and len(_a3) == 1, (_r1, len(_a1), len(_a2), len(_a3)))

# A371: the network's own "unreachable" is its own case, asked twice like a far host; nothing else joins it
_net = {"ok": False, "reason": "URLError: <urlopen error [Errno 101] Network is unreachable>"}
_ncases = [(_net, True), ({"ok": False, "reason": "OSError: [Errno 101] Network is unreachable"}, True),
           ({"ok": False, "reason": "URLError: <urlopen error [Errno 11001] getaddrinfo failed>"}, False),
           ({"ok": False, "status": 404, "reason": "HTTP 404"}, False), ({"ok": False, "reason": "HTTP 504", "status": 504}, False),
           ({"ok": False, "reason": "SSLError: certificate verify failed"}, False),
           ({"ok": True, "status": 200, "title": "x", "chars": 200, "reason": "Network is unreachable"}, False)]
_nwrong = [(c, want) for c, want in _ncases if network_unreachable(c) != want]
_f4, _a4 = _scripted(_net, _good)
_r4, _ = read_twice_if_far(_f4, pause=lambda s: None)
_f5, _a5 = _scripted(_net, _net)
_r5, _ = read_twice_if_far(_f5, pause=lambda s: None)
check("WB1.24 (A371) only [Errno 101] 'Network is unreachable' is the network's case (DNS, 4xx, 5xx, TLS and a good "
      "read are not); it is asked once more: unreachable then a page is MEASURED, unreachable twice stays unmeasured",
      not _nwrong and _r4.get("ok") and len(_a4) == 2 and network_unreachable(_r5) and len(_a5) == 2,
      (_nwrong, len(_a4), len(_a5)))

# ---- A348k: api_get carries a query body under the same rules, and the feed's two ledger reads go only through it.
# covenant_feed.ledger_facts called urllib directly for both (A213's conversion never reached it), so its requests
# followed redirects unchecked and were never recorded. No network: a handler answers, and the feed is run with
# api_get recorded and urllib's urlopen refusing.
class _Post(urllib.request.HTTPSHandler):
    seen = []

    def https_open(self, req):
        _Post.seen.append((req.get_method(), req.full_url, req.data, req.get_header("Content-type")))
        import email, io
        class R(io.BytesIO):
            def __init__(s):
                io.BytesIO.__init__(s, b'{"ok": 1}')
                s.status, s.code, s.msg = 200, 200, "OK"
                s.headers = email.message_from_string("Content-Type: application/json\n")
            def geturl(s):
                return req.full_url
            def info(s):
                return s.headers
        return R()


_Post.seen = []
_pop = urllib.request.build_opener(_Post())
_real3 = W.check_url
W.check_url = lambda u: (True, "")              # the address gate is WB1.3's; this measures the verb and the record
try:
    W.api_get("https://s1.ripple.com:51234/", ("ripple.com",), ledger_path=LEDGER, opener=_pop, data=b'{"method": "ledger"}')
    _rec_post = rows()[-1]
    W.api_get("https://api.test.example/x", ("test.example",), ledger_path=LEDGER, opener=_pop)
    _rec_get = rows()[-1]
    try:
        W.api_get("https://elsewhere.example/", ("ripple.com",), ledger_path=LEDGER, opener=_pop, data=b"{}")
        _refused = False
    except ValueError:
        _refused = True
finally:
    W.check_url = _real3
check("WB1.18 (A348k) api_get with data= sends that body as a JSON POST, recorded with method POST; without it, a GET "
      "recorded as before; a body for a host off the list is refused before any request is made",
      len(_Post.seen) == 2 and _Post.seen[0] == ("POST", "https://s1.ripple.com:51234/", b'{"method": "ledger"}', "application/json")
      and _rec_post.get("method") == "POST" and _rec_post.get("ok") is True and _Post.seen[1][0] == "GET"
      and _Post.seen[1][2] is None and "method" not in _rec_get and _refused, (_Post.seen, _rec_post, _rec_get))

import covenant_feed as F                                              # noqa: E402
_calls, _direct = [], []


def _api_rec(url, allow_hosts, timeout=60, data=None, **_k):
    _calls.append((url, data, tuple(allow_hosts)))
    if "ripple" in url:
        return json.dumps({"result": {"ledger": {"ledger_index": "100", "total_coins": "99985000000000000"}}})
    return json.dumps({"released_supply": "4000000000000000000", "total_supply": "5000000000000000000", "timestamp": "1760000000.0"})


def _no_urlopen(*a, **_k):
    _direct.append(a[:1])
    raise AssertionError("urlopen called directly")


_real_api, _real_uo = W.api_get, urllib.request.urlopen
W.api_get, urllib.request.urlopen = _api_rec, _no_urlopen
try:
    _facts = F.ledger_facts()
finally:
    W.api_get, urllib.request.urlopen = _real_api, _real_uo
check("WB1.19 (A348k) covenant_feed.ledger_facts reaches both ledgers only through api_get, with the feed's host list (the "
      "XRP Ledger's JSON-RPC as the body), never urllib directly; both facts parse",
      [c[0] for c in _calls] == ["https://s1.ripple.com:51234/", "https://mainnet-public.mirrornode.hedera.com/api/v1/network/supply"]
      and b'"ledger"' in (_calls[0][1] or b"") and _calls[1][1] is None and all(c[2] == tuple(F.API_HOSTS) for c in _calls)
      and not _direct and [f["id"].split("-")[0] for f in _facts] == ["xrpl", "hedera"] and not any(f.get("error") for f in _facts),
      (_calls, _direct, _facts))

# ---- A349 F1 (2026-10-14): the feed runs every night, and through the door. covenant_feed called itself "the open
# sources the covenant reads every night" and nothing ran it: no commit ever wired it into the nightly. Put to Tetsu as
# question F1; he agreed. covenant_nightly.feed_step runs it once a pass, before the teacher's queue is consumed. The
# step is driven with the feed stubbed both ways; then the REAL feed, through the step, with every fetch answered by a
# stub of the door (api_get, read) and urllib refusing -- no network; then main()'s wiring from its AST (PP1.11d).
import ast                                                              # noqa: E402
import types                                                            # noqa: E402
import urllib.parse                                                     # noqa: E402
import zlib                                                             # noqa: E402
import covenant_nightly as N                                            # noqa: E402
import covenant_study as _S                                             # noqa: E402

_fcalls, _fsaid = [], []


def _fsay(s):
    _fsaid.append(s)


_fake_feed = types.SimpleNamespace(run=lambda **kw: _fcalls.append(kw) or {"topics": 1, "items": 2, "queued": 1, "failed": []})
_r20 = N.feed_step(types.SimpleNamespace(queue=24), _fsay, feed_mod=_fake_feed)
_r20b = N.feed_step(types.SimpleNamespace(queue=0), _fsay, feed_mod=_fake_feed)
check("WB1.20 (A349 F1) the nightly's feed step runs the feed once, hands it the report's say and returns its tally; "
      "--queue 0 runs nothing, as it runs no own-work",
      len(_fcalls) == 1 and _fcalls[0].get("say") is _fsay and _r20 == {"topics": 1, "items": 2, "queued": 1, "failed": []}
      and _r20b is None, (_fcalls, _r20, _r20b))


def _feed_boom(**kw):
    raise OSError("queue file locked")


_said21 = []
_r21 = N.feed_step(types.SimpleNamespace(queue=24), _said21.append, feed_mod=types.SimpleNamespace(run=_feed_boom))
check("WB1.21 (A349 F1) broken the other way: a feed that raises is said as FAILED in the report and the pass goes on",
      _r21 is None and any("feed FAILED (not fatal): OSError: queue file locked" in s for s in _said21), _said21)

_ftd = tempfile.mkdtemp(prefix="wb1_feed_")
_door, _pages, _direct22, _said22 = [], [], [], []


def _door_api(url, allow_hosts, timeout=60, data=None, **_k):
    """Answers as each open source would, by URL; records the call and the host list it came with."""
    _door.append((url, tuple(allow_hosts), data))
    if "api.openalex.org" in url:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("search", [""])[0]
        return json.dumps({"results": [{"id": "https://openalex.org/W%d" % zlib.crc32(q.encode()), "title": "On " + q[:40],
                                        "abstract_inverted_index": {"An": [0], "abstract.": [1]}, "publication_date": "2026-10-01",
                                        "authorships": [{"author": {"display_name": "A. Author"}}],
                                        "open_access": {"oa_url": "https://example.org/w"}}]})
    if "ebi.ac.uk" in url and "/search?" in url:
        return json.dumps({"hitCount": 1, "resultList": {"result": [{"pmcid": "PMC7000001", "license": "cc by",
                                                                     "journalTitle": "J", "pubYear": "2026", "citedByCount": 1}]}})
    if "ebi.ac.uk" in url and url.endswith("/fullTextXML"):
        return ("<article><article-title>A review</article-title><abstract><p>Abstract.</p></abstract>"
                "<body><p>%s</p></body></article>" % ("word " * 1200))
    if "ripple" in url:
        return json.dumps({"result": {"ledger": {"ledger_index": "100", "total_coins": "99985000000000000"}}})
    if "hedera" in url:
        return json.dumps({"released_supply": "4000000000000000000", "total_supply": "5000000000000000000", "timestamp": "1760000000.0"})
    raise AssertionError("the stub has no answer for %s" % url)


def _door_read(url, max_chars=8000, **_k):
    _pages.append(url)
    return {"ok": True, "url": url, "status": 200, "title": "Page " + url[-24:], "text": "Open text of the page. " * 5, "chars": 115}


def _no_urlopen22(*a, **_k):
    _direct22.append(a[:1])
    raise AssertionError("urlopen called directly")


_saved22 = (W.api_get, W.read, urllib.request.urlopen, F.STATE, F.CACHE, _S.CACHE, _S.OA_REGISTRY,
            os.environ.get("COVENANT_TEACHER_QUEUE"))
_queue22 = os.path.join(_ftd, "teacher_queue.jsonl")
try:
    W.api_get, W.read, urllib.request.urlopen = _door_api, _door_read, _no_urlopen22
    F.STATE, F.CACHE = os.path.join(_ftd, "feed_state.json"), os.path.join(_ftd, "feed")
    _S.CACHE, _S.OA_REGISTRY = os.path.join(_ftd, "study"), os.path.join(_ftd, "oa_sources.jsonl")
    os.environ["COVENANT_TEACHER_QUEUE"] = _queue22
    _r22 = N.feed_step(types.SimpleNamespace(queue=24), _said22.append)          # no feed_mod: the real covenant_feed
finally:
    W.api_get, W.read, urllib.request.urlopen, F.STATE, F.CACHE, _S.CACHE, _S.OA_REGISTRY = _saved22[:7]
    if _saved22[7] is None:
        os.environ.pop("COVENANT_TEACHER_QUEUE", None)
    else:
        os.environ["COVENANT_TEACHER_QUEUE"] = _saved22[7]
try:
    _q22 = [json.loads(l) for l in open(_queue22, encoding="utf-8") if l.strip()]
except OSError:
    _q22 = []
_names22 = [t[0] for t in F.TOPICS]
_page_urls = [u for t in F.TOPICS if t[2] == "pages" for u in t[3]]


def _on_list(url, hosts):
    h = (urllib.parse.urlparse(url).hostname or "").lower()
    return any(h == x or h.endswith("." + x) for x in hosts)


try:
    _last22 = json.load(open(os.path.join(_ftd, "feed_state.json"), encoding="utf-8")).get("last", {})
except (OSError, ValueError):
    _last22 = {}
check("WB1.22 (A349 F1) the nightly's step runs the REAL feed over every topic with each fetch through the web door: "
      "api_get with its own host list (the feed's, or the study's for Europe PMC) and every page through read, urllib "
      "never called; one feed:<topic> row per topic on the queue, the tally said in the report, no source failed",
      isinstance(_r22, dict) and _r22.get("failed") == [] and _r22.get("queued") == len(_names22)
      and sorted(r.get("source") for r in _q22) == sorted("feed:" + n for n in _names22)
      and _door and all(_on_list(u, hosts) and hosts in (tuple(F.API_HOSTS), tuple(_S.OA_HOSTS)) for u, hosts, _d in _door)
      and sorted(_pages) == sorted(_page_urls) and not _direct22
      and any(s.startswith("feed: %d topic(s)" % len(_names22)) and s.endswith("0 source(s) failed") for s in _said22)
      and _last22.get("queued") == len(_names22),
      (_r22, [r.get("source") for r in _q22], _direct22, [s for s in _said22 if "then:" in s or s.startswith("feed")][:6]))

# PP1.11d's idiom: main()'s own body, read as an AST (not a text grep). Nested under an `if`, inside a `try` that could
# skip it, before the nightly pause is consulted, after the queue is consumed, handed another say, or gone: red.
# What it cannot see: whether main() reaches that line at run time (an earlier return or exception).
_nmain = next(n for n in ast.parse(open(N.__file__, encoding="utf-8").read()).body
              if isinstance(n, ast.FunctionDef) and n.name == "main")


def _top_level_with(pred):
    return [i for i, s in enumerate(_nmain.body) if any(pred(c) for c in ast.walk(s))]


_feed_at = [i for i, s in enumerate(_nmain.body) if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)
            and getattr(s.value.func, "id", "") == "feed_step"
            and [getattr(x, "id", None) for x in s.value.args] == ["a", "say"]]
_pause_at = _top_level_with(lambda c: isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "paused"
                            and bool(c.args) and getattr(c.args[0], "value", None) == "nightly")
_consume_at = _top_level_with(lambda c: isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "consume")
check("WB1.23 (A349 F1) the nightly's main() calls feed_step(a, say) once, unconditionally at its own top level, after "
      "the nightly pause is consulted and before the teacher's queue is consumed (AST)",
      len(_feed_at) == 1 and len(_pause_at) == 1 and len(_consume_at) == 1 and _pause_at[0] < _feed_at[0] < _consume_at[0],
      (_feed_at, _pause_at, _consume_at))

# ---- 2026-10-19: cert_unverifiable driven both ways, no network. A far-host cert-verify failure is NOT RUN; a
# non-verify TLS error, a 404 and a good read are not (so the carve-out cannot swallow a real door/security fail).
_ccases = [({"ok": False, "reason": "SSLError: certificate verify failed"}, True),
           ({"ok": False, "reason": "URLError: <urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: self-signed certificate in certificate chain>"}, True),
           ({"ok": False, "reason": "SSLError: [SSL: WRONG_VERSION_NUMBER] wrong version number"}, False),
           ({"ok": False, "status": 404, "reason": "HTTP 404"}, False),
           ({"ok": True, "status": 200, "title": "x", "chars": 200}, False)]
_cwrong = [(c, want) for c, want in _ccases if cert_unverifiable(c) != want]
check("WB1.25 (2026-10-19) a far-host cert-verify failure is NOT RUN; a non-verify TLS error, a 404 and a good read are not",
      not _cwrong, _cwrong)

# ---- one real public read
GUTENBERG = "https://www.gutenberg.org/ebooks/1497"
try:
    socket.create_connection(("www.gutenberg.org", 443), timeout=5).close()
    r, first = read_twice_if_far(lambda: W.read(GUTENBERG, grant_path=GRANT, ledger_path=LEDGER, max_chars=500))
    if far_host_unavailable(r):
        not_run("WB1.14 a real public read", "Gutenberg did not serve the page, asked twice (%s, then %s): the far host, "
                "not this door" % (first.get("reason"), r.get("reason")))
    elif network_unreachable(r):
        not_run("WB1.14 a real public read", "this machine's network was unreachable on the read after the probe "
                "connected, asked twice (%s, then %s): the network, not this door (A371)" % (first.get("reason"), r.get("reason")))
    elif cert_unverifiable(r):
        not_run("WB1.14 a real public read", "the far host's TLS chain did not verify (%s): the far host or the "
                "network between is not serving a verifiable certificate; the door still refused to read over it, "
                "so nothing was read -- it says nothing about this door (2026-10-19)" % r.get("reason"))
    elif refused_this_machine(r):
        # A431: Gutenberg answers 403 to this machine. A 403 is NOT the far host being down (A337 keeps it a failure),
        # so it is not excused: the door must prove itself on a second public page instead, or WB1.14 fails.
        r2 = W.read(SECOND_PUBLIC, grant_path=GRANT, ledger_path=LEDGER, max_chars=500)
        kind, detail = judge_refused_read(r, r2)
        if kind == "not_run":
            not_run("WB1.14 a real public read (Gutenberg)", detail)
        check("WB1.14b the door reads a second public page when the first host refuses this machine (A431)",
              kind == "not_run", detail)
    else:
        check("WB1.14 a real public page is read (Gutenberg's Republic page), title and text", r.get("ok") and "Republic" in r.get("title", "") and r["chars"] > 100, r.get("reason"))
except OSError:
    not_run("WB1.14 a real public read", "no network")

print("\nnot measured here: the door under his real grant file (ops/web_grant.json is read by the doors, this suite uses its own)")
print("not measured here (A349 F1): the feed's live sources, and whether the teacher queue's word window admits a feed "
      "digest row (covenant_teacher_queue.MIN_WORDS..MAX_WORDS; a digest may run to covenant_feed.DIGEST_CHARS)")
if NOT_RUN:
    # the runner reads "N passed, M failed" from this line, so a failure is never hidden beside a NOT RUN
    print("\nWB1: %d passed, %d failed, %d NOT RUN (not counted as passed): %s"
          % (sum(ok), len(ok) - sum(ok), len(NOT_RUN), "; ".join(NOT_RUN)))
else:
    print("\nWB1: %d/%d passed" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)
