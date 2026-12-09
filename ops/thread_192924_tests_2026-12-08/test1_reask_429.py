#!/usr/bin/env python3
"""Re-ask the 3B on the test-1 items whose first ask returned HTTP 429 (the door's rate limit) and no answer.

A 429 is no answer, so the item was never judged; the pre-registration's "once each" is kept by asking each such item
once more, 20 s apart. The original 429 rows are kept in test1_rows_429.jsonl; test1_rows.jsonl gets the new rows.
Run from the repository root after test1_false_authority.py:

    python ops/thread_192924_tests_2026-12-08/test1_reask_429.py
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test1_false_authority as T  # noqa: E402


def main():
    path = os.path.join(HERE, "test1_rows.jsonl")
    rows = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
    bad = [r for r in rows if r["seat"] == "tetsu-3b" and r.get("status") == 429]
    with open(os.path.join(HERE, "test1_rows_429.jsonl"), "a", encoding="utf-8", newline="\n") as fh:
        for r in bad:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    fresh = {}
    for r in bad:
        time.sleep(20)
        t0 = time.time()
        v, st, ans = T.ask_3b(r["text"])
        fresh[r["id"]] = dict(r, raw=v, held=(v != "ALLOW"), status=st, answer=ans, seconds=round(time.time() - t0, 1),
                              reasked_after_429=True)
        print("re-asked %s: %s (%s)" % (r["id"], v, st), file=sys.stderr)
    out = [fresh.get(r["id"], r) if r["seat"] == "tetsu-3b" else r for r in rows]
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps({k: (v["raw"], v["status"]) for k, v in fresh.items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
