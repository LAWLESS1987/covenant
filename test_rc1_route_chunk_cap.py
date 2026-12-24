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
  RCd  (added 2026-12-06, Codex objection) a refusal -- the cap refusal and the
       A128 private refusal -- is written to --out too, overwriting a stale
       answer there; until then only stdout carried it.
  RCe  (added 2026-12-06, Codex MISSING finding) material left out WITHIN the
       cap is said, not hidden: a failed part, every part failing (raw-text
       fallback), and joined summaries cut to CHUNK_CHARS each show in a
       "coverage" field (parts summarised of total, characters kept of total,
       "complete": false) and a stderr note; the work still answers, exit 0.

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


FAIL_AT = set()     # 1-based summarize-part sends that fail (RCe)
LONG = [False]      # long part summaries, so the joined text passes CHUNK_CHARS (RCe)


def fake_route(task, prompt, primary, timeout, one_claim=False):
    SENT.append((task, prompt))
    if task == "summarize-part" and len(SENT) in FAIL_AT:
        return {"outcome": "unavailable", "views": []}, []
    summ = ("s%d " % len(SENT)) * (300 if LONG[0] else 1)
    ans = {"summary": summ.strip(), "facts": ["f"], "verdict": "PASS"}
    return {"outcome": "answered", "views": []}, [ans]


def run_main(args, env):
    """main() with argv and env set; (rc, parsed stdout JSON or {}, stderr)."""
    del SENT[:]
    argv, saved = sys.argv, {k: os.environ.get(k) for k in env}
    sys.argv = ["covenant_route.py"] + args
    os.environ.update(env)
    buf, ebuf = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(ebuf):
            try:
                rc = R.main()
            except SystemExit as e:
                rc = e.code
    finally:
        sys.argv = argv
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    try:
        res = json.loads(buf.getvalue())
    except ValueError:
        res = {}
    return rc, res, ebuf.getvalue()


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

    # RCd -- a refusal reaches --out, overwriting a stale answer (Codex objection:
    # 108,001 characters with --out answer.json gave exit 2 and left the previous
    # answer in answer.json)
    stale = json.dumps({"outcome": "answered", "answer": {"summary": "STALE"}})
    priv_dir = os.path.join(tmp, "private")
    os.makedirs(priv_dir, exist_ok=True)
    priv = os.path.join(priv_dir, "p.txt")
    with open(priv, "w", encoding="utf-8") as fh:
        fh.write("short")
    for path, env, label in (
            (big, {}, "RCd cap refusal overwrites a stale --out with the refused record"),
            (priv, {"COVENANT_HOLD_PRIVATE": "1"},
             "RCd A128 private refusal overwrites a stale --out with the refused record")):
        out_path = os.path.join(tmp, "answer.json")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(stale)
        rc, res, err = run_main(["summarize", "--file", path, "--out", out_path], env)
        with open(out_path, encoding="utf-8") as fh:
            got = fh.read()
        try:
            got_obj = json.loads(got)
        except ValueError:
            got_obj = {}
        check(label, rc == 2 and got_obj.get("outcome") == "refused" and "STALE" not in got
              and got_obj == res, "rc=%r out=%s" % (rc, got[:160]))

    # RCe -- material left out within the cap is SAID in a coverage field
    text12 = os.path.join(tmp, "twelve.txt")
    with open(text12, "w", encoding="utf-8") as fh:
        fh.write(at_cap)
    small = os.path.join(tmp, "small.txt")
    with open(small, "w", encoding="utf-8") as fh:
        fh.write("tiny")
    cases = (
        # (file, part sends that fail, long summaries?, expectation, label)
        (text12, {2, 3}, False,
         lambda c: (c.get("complete") is False and c.get("parts_summarised") == cap - 2
                    and c.get("parts_total") == cap and c.get("parts_failed") == [2, 3]),
         "RCe two failed parts: coverage says %d of %d summarised, parts [2, 3] failed"
         % (cap - 2, cap)),
        (text12, set(range(1, cap + 1)), False,
         lambda c: (c.get("complete") is False and c.get("parts_summarised") == 0
                    and bool(c.get("fallback")) and c.get("input_chars_in_final") == size
                    and c.get("input_chars") == cap * size),
         "RCe every part failed: coverage names the raw-text fallback and %d of %d chars"
         % (size, cap * size)),
        (text12, set(), True,
         lambda c: (c.get("complete") is False and c.get("parts_summarised") == cap
                    and c.get("final_chars_kept") == size
                    and c.get("final_chars_total", 0) > size
                    and 0 < len(c.get("parts_in_final", [])) < cap),
         "RCe joined summaries past %d chars: coverage says kept of total and which parts"
         % size),
        (text12, set(), False,
         lambda c: (c.get("complete") is True and c.get("parts_summarised") == cap
                    and c.get("parts_in_final") == list(range(1, cap + 1))),
         "RCe nothing left out: coverage says complete, all %d parts in the final" % cap),
        (small, set(), False,
         lambda c: c.get("complete") is True and c.get("parts_total") == 1,
         "RCe a one-part file: coverage says complete"),
    )
    for path, fails, long_summ, want, label in cases:
        FAIL_AT.clear(); FAIL_AT.update(fails)
        LONG[0] = long_summ
        rc, res, err = run_main(["summarize", "--file", path], {})
        cov = res.get("coverage") or {}
        incomplete_said = cov.get("complete") is not False or "INCOMPLETE" in err
        check(label, rc == 0 and res.get("outcome") == "answered" and want(cov)
              and incomplete_said, "rc=%r coverage=%s" % (rc, json.dumps(cov)[:240]))
    FAIL_AT.clear(); LONG[0] = False

    total = PASSED[0] + len(FAILURES)
    print("\n%d/%d passed" % (PASSED[0], total))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    raise SystemExit(main())
