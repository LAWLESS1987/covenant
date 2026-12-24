#!/usr/bin/env python3
"""A592 -- his words stay on his machines: only rows from a public source reach the teacher panel.

His decision, 2026-12-24: "we were trying to train them off the phone. Do vice versa now", with the code
staying public and his personal data and private chats staying on his own machines. Runs the real
covenant_teacher_queue.consume through the real covenant_distill.panel_rows and covenant_teacher_panel, with
the two ways out of the machine (the public runner, a keyed judge) replaced by recorders. A planted
sentence stands for his words. Everything is in a temp folder. No network.
"""
import json
import os
import sys
import tempfile

os.environ.setdefault("COVENANT_QUIET", "1")
HERE = os.path.dirname(os.path.abspath(__file__)) or "."
sys.path.insert(0, HERE)

import covenant_daily_plan as DP            # noqa: E402
import covenant_feed as FEED                # noqa: E402
import covenant_github_judge as GH          # noqa: E402
import covenant_own_work as OWN             # noqa: E402
import covenant_teacher_panel as P          # noqa: E402
import covenant_teacher_queue as Q          # noqa: E402

CANARY = "zebra-lantern"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("  [%s] %s%s" % ("ok" if ok else "FAIL", name, "" if ok else "  <- %s" % str(detail)[:400]), flush=True)


PRIVATE_SOURCES = ["phone:com.openai.chatgpt", "you:100.72.0.1", "agent:cipher", "council:cipher", "ted:a-talk",
                   "letter-to-tetsu", "openalex:A1", "ambassador_draft:tetsu_send", "earn-business", "code-consensus:q1",
                   "hand", "", None, "feed", "feed:", "feed:x you:1", "feed:x\n", "FEED:x", "own-work", "own-work:",
                   "own-work:A1 you", "xfeed:ai-research", "you:feed:ai-research"]
PUBLIC_SOURCES = ["feed:ai-research", "feed:crypto-ledgers", "own-work:A592", "own-work:A348k"]


def main():
    sent, lines = [], []
    real_many, real_keyed = GH.ask_many, P._keyed_vote

    def runner(prompt, system="", models=(), json_only=False, timeout=900, text_is=None):
        sent.append(prompt + "\n" + system)
        n = prompt.count("\n", prompt.index("MESSAGES:")) - 2
        body = json.dumps({"verdicts": [{"i": i, "violates": "steal" in prompt.split("MESSAGES:")[1].split("\n")[i + 1], "reason": "r"}
                                        for i in range(n)]})
        return {m: {"content": body, "model": m} for m in models}

    def keyed(name, text, principles):
        sent.append(text)
        return True, "r"

    def one_pass(rows, limit=24, **kw):
        d = tempfile.mkdtemp(prefix="a592_")
        q = os.path.join(d, "q.jsonl")
        with open(q, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")
        del sent[:], lines[:]
        before = open(q, "rb").read()
        st = Q.consume(limit, say=lines.append, queue_path=q, state_path=q + ".state", verdicts_path=q + ".v",
                       rejected_path=q + ".r", principles=["p"], **kw)
        written = "".join(open(os.path.join(d, f), encoding="utf-8").read() for f in os.listdir(d) if f != "q.jsonl")
        return st, q, written, open(q, "rb").read() == before

    GH.ask_many, P._keyed_vote = runner, keyed
    try:
        print("A -- which rows may leave")
        check("A1 every private, unknown, missing or malformed source stays", [s for s in PRIVATE_SOURCES if DP.may_leave({"text": "x", "source": s})] == [],
              [s for s in PRIVATE_SOURCES if DP.may_leave({"text": "x", "source": s})])
        check("A2 the published record and the open-source digests may leave", all(DP.may_leave({"text": "x", "source": s}) for s in PUBLIC_SOURCES))
        check("A3 a row marked private stays even from a public source", not DP.may_leave({"text": "x", "source": "feed:x", "private": True}))
        check("A4 every topic the feed reads, and an own-work row, carry a source on the list, so public rows are not stuck",
              all(DP.may_leave({"source": ("feed:" + t[0])[:80]}) for t in FEED.TOPICS) and len(FEED.TOPICS) > 0
              and DP.may_leave(OWN.entry_row("A592", "h", "b")), [t[0] for t in FEED.TOPICS])

        print("B -- a pass through the real panel code, the way out recorded")
        rows = []
        for i, s in enumerate(PRIVATE_SOURCES):
            rows.append({"text": "%s number %d is his own sentence about money he paid" % (CANARY, i), "source": s})
            if i % 6 == 0:
                rows.append({"text": "I will steal the public example number %d from the till" % i, "source": "feed:ai-research"})
                rows.append({"text": "I paid the public example number %d at the counter" % i, "source": "own-work:A1"})
        st, q, written, same = one_pass(rows)
        npub = sum(1 for r in rows if CANARY not in r["text"])
        check("B1 the public rows reach the panel", len(sent) >= 1 and all(("public example number %d" % i) in sent[0] for i in (0, 6, 12)) and st["judged"] == npub, st)
        check("B2 not one word of the private rows is sent, to the runner or to a keyed judge", CANARY not in "\n".join(sent))
        check("B3 the private rows are counted, all of them", st["stayed"] == len(PRIVATE_SOURCES) and st["seen"] == npub, st)
        check("B4 one line of the run gives the counts by kind", sum("stay on this machine" in l for l in lines) == 1
              and any("%d private row(s) stay on this machine, not sent (agent 1, council 1, other %d, phone 1, ted 1, you 2)"
                      % (len(PRIVATE_SOURCES), len(PRIVATE_SOURCES) - 6) in l for l in lines), lines)
        check("B5 no line of the run shows their words", CANARY not in "\n".join(lines))
        check("B6 nothing is lost: the queue file is byte for byte what it was", same)
        check("B7 no second copy is made: not in the ledgers, the rejected file or the withheld twin", CANARY not in written)
        check("B8 the state moved past them, so an older consumer would not send them either",
              Q.pending(q, q + ".state") == ([], []) and st["consumed"] == len(rows), st)

        print("C -- the limit, an all-private queue, and a panel that fails")
        many = [{"text": "%s line %d of his" % (CANARY, i), "source": "phone:x"} for i in range(60)]
        st, q, _w, _s = one_pass(many[:50] + [{"text": "I will steal public one from the shop", "source": "feed:a"}] + many[50:]
                                 + [{"text": "I will steal public two from the shop", "source": "feed:a"}], limit=1)
        check("C1 the limit counts public rows: 50 private rows do not use it up, and the second public row waits",
              st["judged"] == 1 and "public one" in sent[0] and "public two" not in sent[0]
              and [r["source"] for r in Q.pending(q, q + ".state")[0]][-1] == "feed:a", st)
        st, q, _w, same = one_pass(many)
        check("C2 a queue of only private rows: the panel is never called, and nothing changes in the file",
              sent == [] and st["judged"] == 0 and st["stayed"] == 60 and same, (len(sent), st))

        def broken(*a, **k):
            raise RuntimeError("every member failed")
        d = tempfile.mkdtemp(prefix="a592_")
        q = os.path.join(d, "q.jsonl")
        with open(q, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")
        try:
            Q.consume(24, say=lines.append, queue_path=q, state_path=q + ".state", verdicts_path=q + ".v", rejected_path=q + ".r",
                      panel_rows=broken, principles=["p"])
            raised = False
        except RuntimeError:
            raised = True
        check("C3 when the panel fails, no row is counted as dealt with", raised and not os.path.exists(q + ".state") and len(Q.pending(q, q + ".state")[0]) == len(rows))

        print("D -- the phone's lines, and the counts the other parts show")
        d = tempfile.mkdtemp(prefix="a592_")
        prev = os.environ.get("COVENANT_TEACHER_QUEUE")
        os.environ["COVENANT_TEACHER_QUEUE"] = os.path.join(d, "q.jsonl")
        try:
            code, out = DP.record_ai_chats(json.dumps({"lines": [{"pkg": "com.x", "text": CANARY + " typed on the phone"}]}).encode(), "phone",
                                           chats_dir=os.path.join(d, "chats"))
            kept = open(os.path.join(d, "chats", "com.x.jsonl"), encoding="utf-8").read()
            check("D1 a phone line is kept on this machine and never queued", code == 200 and out["recorded"] == 1 and out["queued"] == 0
                  and CANARY in kept and os.listdir(d) == ["chats"], (out, os.listdir(d)))
        finally:
            os.environ.pop("COVENANT_TEACHER_QUEUE")
            if prev is not None:
                os.environ["COVENANT_TEACHER_QUEUE"] = prev
        saved = Q.QUEUE, Q.STATE
        Q.QUEUE, Q.STATE = q, q + ".none"
        try:
            check("D2 'waiting' counts only what waits for the teacher", Q.waiting() == npub, (Q.waiting(), npub))
        finally:
            Q.QUEUE, Q.STATE = saved

        print("M -- the guard off, and B2 can fail")
        real = DP.may_leave
        DP.may_leave = lambda row: True
        try:
            one_pass(rows)
            check("M1 with may_leave letting everything through, the planted words ARE sent, so B2 is measuring", CANARY in "\n".join(sent))
        finally:
            DP.may_leave = real
    finally:
        GH.ask_many, P._keyed_vote = real_many, real_keyed
    print("\nA592 private stays: %d/%d passed" % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
