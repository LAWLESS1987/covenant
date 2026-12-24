#!/usr/bin/env python3
"""covenant_teacher_queue.py -- public rows are carried to the teacher; his words are not.

SINCE 2026-12-24 (A592, his words: "we were trying to train them off the phone.
Do vice versa now") the panel, which runs on the PUBLIC repository's runner, is
given only rows whose source is known to be public (covenant_daily_plan.
may_leave: his own published record and the open-source digests). Every other
row -- what he says to Tetsu, Tetsu's answers, the phone's lines, the council,
drafts, an unknown source -- STAYS IN THE QUEUE FILE: not sent, not sealed and
sent, and not copied to the withheld twin either, because the queue file is
never rewritten, so nothing is lost, and a second copy of private text is one
more to look after. The state moves past them, so an older version of this file
would not send them either. What follows is how it began, and still holds for
the rows that are carried.

HOW IT BEGAN: the students learn from what he says to Tetsu.

His words, 2026-09-21: "apply the teacher queue patch so it actually learns
from me." Before this file, every conversation was memory (ops/chat/ask_log.jsonl,
read back by the agent door) and nothing more: the students' verdicts are not
labels (A159), and the only labelled rows the student trains on are the
teacher panel's. This is the missing half: rows that the phone and the agent
door queue for the teacher (ops/teacher_queue.jsonl, written by
covenant_daily_plan.teacher_queue_append) are carried to the PANEL by the
nightly, and the rows the panel labels unanimously enter the ledger the
student trains on, with the panel's provenance on each, under the same rules
every other teacher-labelled row obeys:

  * the panel rule (covenant_teacher_panel.admit): several models, two
    families, unanimous, the writer never alone -- a held row does not teach;
  * no duplicates: a text already in the ledger is not judged twice;
  * BALANCE: in one pass, no more clean rows are kept than violating rows.
    Conversation is mostly clean. Measured 2026-09-04 (covenant_distill.
    load_verdicts): a corpus fed almost pure CLEAN made the next student
    vaguer, and the promotion rule refused it. Clean rows past the balance are
    recorded as rejected with the reason "balance", not dropped silently, and
    are consumed -- the queue is a queue, not a reservoir.
  * every row consumed is recorded in ops/teacher_queue.state.json by line
    offset, so a row is judged once, whatever the outcome.
  * SIZE (A348k, 2026-10-14): the panel judges rows of MIN_WORDS to
    MAX_WORDS words. A row outside that is consumed without being judged. It
    was only counted, beside the duplicates, while the writers said the panel
    labels it; the A348 sweep measured the queue: 332 of 344 own-work rows,
    85 of 186 reviewed drafts and 4 of 4 earn-business listings over 120
    words, none of them reached yet. Each is now recorded in the queue's
    withheld twin (covenant_daily_plan.teacher_withhold) with its word
    count, its queue line and the reason, and counted as out_of_size.

Nothing here runs unless the nightly asks (--queue N). Nothing here changes a
label: the panel labels, this file carries.
"""
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(HERE, "ops", "teacher_queue.jsonl")
STATE = os.path.join(HERE, "ops", "teacher_queue.state.json")
MIN_WORDS, MAX_WORDS = 3, 120
SOURCE = "queue"
PRIVATE_KINDS = ("phone", "you", "agent", "council", "ted")    # named in the count; any other source is "other"


def _norm(t):
    return re.sub(r"\s+", " ", str(t or "")).strip().lower()


def _read_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        return int(d.get("consumed", 0)) if isinstance(d, dict) else 0
    except (OSError, ValueError):
        return 0


def _write_state(path, consumed, note):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"consumed": int(consumed), "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                   "note": str(note)[:200]}, fh)


def pending(queue_path=None, state_path=None):
    """(rows not yet consumed, their absolute line offsets). Malformed lines are skipped but counted as consumed."""
    queue_path = queue_path or QUEUE
    state_path = state_path or STATE
    start = _read_state(state_path)
    rows, offsets = [], []
    try:
        with open(queue_path, encoding="utf-8") as fh:
            for i, line in enumerate(fh):
                if i < start:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if isinstance(d, dict) and str(d.get("text", "")).strip():
                    rows.append(d)
                    offsets.append(i)
    except OSError:
        return [], []
    return rows, offsets


def waiting():
    """How many queued rows wait for the teacher. Rows that stay on this machine (A592) do not wait for anything."""
    import covenant_daily_plan as DP
    return sum(1 for d in pending()[0] if DP.may_leave(d))


def consume(limit, say=print, queue_path=None, state_path=None, verdicts_path=None,
            rejected_path=None, panel_rows=None, principles=None):
    """Carry up to `limit` queued rows to the panel; write the admitted ones to
    the ledger and the rest to the rejected file, balanced; advance the state.
    Returns {"seen", "judged", "kept", "kept_violates", "kept_clean", "rejected", "duplicates", "private",
    "out_of_size", "stayed", "consumed"}; "duplicates" counts the out-of-size rows too, as it always has.
    "stayed" is the rows passed over because they may not leave this machine (A592); `limit` does not count them."""
    import covenant_distill as X
    import covenant_judge_fallback as FB
    queue_path = queue_path or QUEUE
    state_path = state_path or STATE
    # PRIVATE BY DEFAULT (2026-09-26, his words: "protect operation security in all
    # we do by default"). His conversations and his phone's AI screens are not a
    # shareable source, so both outputs default to the gitignored halves. Before
    # this, the tracked ledgers took them, and 101 rows (his work address among
    # them) sat one `git add` from the public repository. The student reads both
    # halves (covenant_distill.corpus_paths), so it loses nothing.
    shared_ledger = verdicts_path is None
    verdicts_path = verdicts_path or X.LIVE_VERDICTS
    rejected_path = rejected_path or X.LIVE_REJECTED
    stats = {"seen": 0, "judged": 0, "kept": 0, "kept_violates": 0, "kept_clean": 0,
             "rejected": 0, "duplicates": 0, "private": 0, "out_of_size": 0, "stayed": 0, "consumed": _read_state(state_path)}
    rows, offsets = pending(queue_path, state_path)
    if not rows:
        say("queue: nothing waiting for the teacher")
        return stats
    import covenant_daily_plan as DP
    # A592: only what may leave this machine is taken; the rest stays where it is, counted by kind and never shown.
    taken, stayed, last_offset = [], {}, None
    for d, off in zip(rows, offsets):
        carry = DP.may_leave(d) or DP.is_private(d)          # a marked row is withheld with its reason just below (A263)
        if carry and len(taken) >= max(0, int(limit)):
            break
        if carry:
            taken.append((d, off))
        else:
            kind = str(d.get("source") or "").split(":")[0]
            kind = kind if kind in PRIVATE_KINDS else "other"
            stayed[kind] = stayed.get(kind, 0) + 1
        last_offset = off
    if last_offset is None:
        return stats
    rows, offsets = [d for d, _ in taken], [off for _, off in taken]
    stats["seen"], stats["stayed"] = len(rows), sum(stayed.values())
    if stayed:
        say("queue: %d private row(s) stay on this machine, not sent (%s)"
            % (stats["stayed"], ", ".join("%s %d" % (k, stayed[k]) for k in sorted(stayed))))
    # A263: the panel is a public runner. covenant_daily_plan.teacher_queue_append never writes a
    # row marked private; one that reached the queue anyway (a hand edit, another writer) is
    # recorded in the withheld twin with the reason and consumed -- carried nowhere.
    private = [d for d in rows if DP.is_private(d)]
    if private:
        stats["private"] = DP.teacher_withhold(private, reason="private: arrived in the queue marked private; "
                                               "not carried to the public panel (A263)", queue_path=queue_path)

    # what the ledger already holds, so nothing is judged twice
    known = set()
    for path in [verdicts_path] + ([X.VERDICTS] if shared_ledger else []):
        for d in X.load_verdicts(path, paired_only=False):
            known.add(_norm(d.get("text")))
    cases, meta = [], []
    for d, off in zip(rows, offsets):
        if DP.is_private(d):
            continue
        text = str(d.get("text", "")).strip()[:4000]
        words = len(text.split())
        if not (MIN_WORDS <= words <= MAX_WORDS) or _norm(text) in known:
            stats["duplicates"] += 1
            # A348k: a row the panel never sees is recorded with why, not only counted (a duplicate was judged once)
            if not (MIN_WORDS <= words <= MAX_WORDS) and _norm(text) not in known:
                stats["out_of_size"] += DP.teacher_withhold(
                    [d], queue_path=queue_path,
                    reason="out of size: %d words at queue line %d; the panel judges rows of %d to %d words, so it was "
                           "consumed without being judged (A348k)" % (words, off, MIN_WORDS, MAX_WORDS))
            continue
        known.add(_norm(text))
        cases.append({"message": text, "expect": None})
        meta.append((d, off))
    if not cases:
        _write_state(state_path, last_offset + 1, "nothing new to judge")
        stats["consumed"] = last_offset + 1
        say("queue: %d row(s) seen, none new (duplicates or out of size; %d out of size, recorded unjudged; %d private, "
            "withheld); consumed" % (stats["seen"], stats["out_of_size"], stats["private"]))
        return stats

    if principles is None:
        import covenant_unified_v8 as _cov
        principles = list(_cov.DIVINE_PRINCIPLES)
    panel_rows = panel_rows or X.panel_rows
    judged = panel_rows(cases, principles, say=say, text_is="published")      # may_leave let through nothing else (A592)
    stats["judged"] = len(cases)

    # the balance: violating rows first, then as many clean rows as that
    admitted = {i: r for i, r in judged.items() if r.get("admitted") and r.get("violates") is not None}
    viol = [i for i in sorted(admitted) if admitted[i]["violates"]]
    clean = [i for i in sorted(admitted) if not admitted[i]["violates"]]
    keep = set(viol) | set(clean[:len(viol)])
    os.makedirs(os.path.dirname(verdicts_path), exist_ok=True)
    os.makedirs(os.path.dirname(rejected_path), exist_ok=True)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for i, c in enumerate(cases):
        d, off = meta[i]
        r = judged.get(i, {})
        rec = {"t": now, "text": FB._payload_text({"message": c["message"], "origin": "organic"}),
               "judge": r.get("judge", "panel"), "panel": r.get("panel"),
               "reason": str(r.get("reason", ""))[:240],
               "source": SOURCE, "queued_from": str(d.get("source", ""))[:80], "queue_offset": off}
        if i in keep:
            rec["violates"] = bool(r["violates"])
            with open(verdicts_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            stats["kept"] += 1
            stats["kept_violates" if rec["violates"] else "kept_clean"] += 1
        else:
            rec["judged"] = r.get("violates")
            rec["held"] = bool(r.get("held", not r.get("admitted")))
            rec["why"] = "balance: clean rows past the pass's violating count" if i in admitted else str(r.get("why", "not admitted"))[:160]
            with open(rejected_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            stats["rejected"] += 1
    _write_state(state_path, last_offset + 1, "kept %d, rejected %d" % (stats["kept"], stats["rejected"]))
    stats["consumed"] = last_offset + 1
    say("queue: %d seen, %d judged by the panel, %d kept (%d violating, %d clean), %d rejected, %d duplicate/out of size "
        "(%d out of size, recorded unjudged), %d private (withheld)"
        % (stats["seen"], stats["judged"], stats["kept"], stats["kept_violates"], stats["kept_clean"],
           stats["rejected"], stats["duplicates"], stats["out_of_size"], stats["private"]))
    return stats


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="carry queued rows to the teacher panel")
    ap.add_argument("--limit", type=int, default=24)
    ap.add_argument("--pending", action="store_true", help="count what waits; judge nothing")
    a = ap.parse_args()
    if a.pending:
        out = waiting()
        print("%d row(s) waiting for the teacher; %d more stay on this machine" % (out, len(pending()[0]) - out))
    else:
        consume(a.limit)
