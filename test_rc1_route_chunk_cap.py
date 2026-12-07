#!/usr/bin/env python3
"""RC1-route -- a summarize input too long for the chunk cap is REFUSED before
any part is sent, instead of being silently cut to its first twelve parts.

The defect (Codex R2 finding, 2026-12): covenant_route.reduce_chunks split the
text into CHUNK_CHARS parts and kept parts[:12], so everything after the first
12 x CHUNK_CHARS characters was dropped with no notice and the summary read as
if it covered the whole file. Codex's vote: keep the dispatch cap and refuse
oversized input before sending any part.

  RCa  12 parts (exactly at the cap): every part is sent, in order, and the
       partial summaries come back joined.
  RCb  13 parts (one character past the cap): reduce_chunks raises the refusal,
       naming the part count and the cap, and NOTHING is sent.
  RCc  through main(): an oversized --file is refused with exit 2 and an
       "outcome": "refused" record on stdout, and nothing is sent; a file at the
       cap still answers with exit 0.

No model is called: covenant_route.route is replaced by a recorder.
"""
import contextlib
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__)) or "."
sys.path.insert(0, HERE)

import covenant_route as R   # noqa: E402

FAILURES = []
PASSED = [0]
SENT = []


def check(label, ok, detail=""):
    print("  %-76s %s%s" % (label, "OK" if ok else "*** FAIL ***",
                             ("  " + str(detail)[:300]) if detail and not ok else ""))
    if ok:
        PASSED[0] += 1
    else:
        FAILURES.append(label)


def fake_route(task, prompt, primary, timeout):
    SENT.append((task, prompt))
    ans = {"summary": "s%d" % len(SENT), "facts": ["f"], "verdict": "PASS"}
    return {"outcome": "answered", "views": []}, [ans]


class A:
    timeout = 1
    max_words = 50


def main():
    R.route = fake_route
    cap = getattr(R, "MAX_CHUNKS", 12)
    size = R.CHUNK_CHARS
    refusal = getattr(R, "ChunkCapRefused", None)

    # RCa -- exactly at the cap
    del SENT[:]
    at_cap = "".join(chr(ord("a") + (i % 26)) * size for i in range(cap))
    try:
        out = R.reduce_chunks(at_cap, A())
        err = None
    except BaseException as e:                                   # noqa: BLE001
        out, err = "", e
    check("RCa %d parts (at the cap) are all sent, none refused" % cap,
          err is None and len(SENT) == cap, "sent=%d err=%r" % (len(SENT), err))
    check("RCa the partial summaries come back joined, one per part",
          out.count("PART ") == cap, out[:200])

    # RCb -- one character past the cap
    del SENT[:]
    over = at_cap + "z"
    raised = None
    try:
        R.reduce_chunks(over, A())
    except BaseException as e:                                   # noqa: BLE001
        raised = e
    check("RCb %d parts (one char past the cap) is refused, not truncated" % (cap + 1),
          raised is not None and refusal is not None and isinstance(raised, refusal),
          "raised=%r sent=%d" % (raised, len(SENT)))
    check("RCb nothing is sent for an oversized input", len(SENT) == 0, "sent=%d" % len(SENT))
    msg = str(raised or "")
    check("RCb the refusal names the part count and the cap",
          str(cap + 1) in msg and str(cap) in msg, msg)

    # RCc -- through main()
    tmp = tempfile.mkdtemp(prefix="rc1route_")
    big = os.path.join(tmp, "big.txt")
    ok_file = os.path.join(tmp, "ok.txt")
    with open(big, "w", encoding="utf-8") as fh:
        fh.write(over)
    with open(ok_file, "w", encoding="utf-8") as fh:
        fh.write(at_cap)
    for path, want_rc, want_outcome, want_sent, label in (
            (big, 2, "refused", 0, "RCc main() refuses an oversized --file: exit 2, nothing sent"),
            (ok_file, 0, "answered", cap + 1, "RCc main() still answers a --file at the cap: exit 0")):
        del SENT[:]
        argv = sys.argv
        sys.argv = ["covenant_route.py", "summarize", "--file", path]
        buf, ebuf = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(ebuf):
                try:
                    rc = R.main()
                except SystemExit as e:
                    rc = e.code
        finally:
            sys.argv = argv
        try:
            outcome = json.loads(buf.getvalue()).get("outcome")
        except ValueError:
            outcome = None
        check(label, rc == want_rc and outcome == want_outcome and len(SENT) == want_sent,
              "rc=%r outcome=%r sent=%d stderr=%s" % (rc, outcome, len(SENT), ebuf.getvalue()[-200:]))

    total = PASSED[0] + len(FAILURES)
    print("\n%d/%d passed" % (PASSED[0], total))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    raise SystemExit(main())
