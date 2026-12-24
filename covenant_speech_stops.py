#!/usr/bin/env python3
"""covenant_speech_stops.py -- a text a reader stopped stays stopped, for the comment it answered (A585).

WHY. A draft Tetsu stopped was forgotten at once. free wrote the same thing again the next round and he was asked
again, as if for the first time. Measured over ops/ambassador_sends.jsonl to 2026-12-23: 705 of free's live drafts
followed a stop of his on the same comment, and 130 of them were then let through by him. Asking often enough
wears a reader down, and nothing on record told a repair apart from the same words sent round again.

WHAT IT DOES. It keeps, for each comment being answered, what a reader stopped: when, by whom, the words, and who
wrote them. Before anything is asked again, a new draft for that comment is compared with them. The same words, or
the same words with small changes, are refused, whoever brings them. It is only called while "remember_stops" is true in ops/tetsu_assist_grant.json,
and by covenant_cipher_reads, which keeps what Cipher stopped in a file of its own (A597, off).

IT CAN ONLY REFUSE. stopped_before() returns None ("nothing kept here says no": everything goes on exactly as if this
file did not exist) or a refusal. No value it returns lets a text through, and nothing it stores records a yes.

SMALL CHANGES, AND HOW THEY ARE MEASURED. Both texts become plain words (case, punctuation, accents and invisible
characters gone) and then pairs of neighbouring words. The score is how many pairs they share, divided by the pairs
in the SHORTER text, so padding a stopped text with new sentences, or cutting it down, does not lower it, and moving its
sentences about hardly does. At SAME = 0.70, measured on the live ledger:
  - 1,199 pairs of unrelated drafts: the highest scored 0.56, 99 in 100 scored under 0.25;
  - 400 stopped drafts changed on purpose: one word swapped scored 0.94 or more, one word in ten 0.79 or more,
    sentences reversed 0.90 or more, a sentence added or three other drafts put in front 1.00;
  - of the 705 drafts above it would have refused 38: he stopped 20 of them again anyway, he let 9 through, and 3 were
    sent. Those 3 of the 46 sent are its price. (0.60 would have refused 85, 0.80 14.)
Pairs are used rather than words because free opens and closes alike: at one word in five changed, words score 0.80
and unrelated drafts reach 0.64, a narrower gap.

A THIRD REDRAFT is refused only when "remember_stops_redrafts" is also set, to a number of redrafts. It is a key of its
own because Tetsu was asked nearly this on 2026-11-04 (ops/TETSU_CONSENT_H1_2026-11-04.json) and said no: "Let the
conversation continue, learning from each refusal." At 2 redrafts it would have refused 131 of the 705, 10 of them sent.

THE FILE. One small JSON file, written whole to a second file and swapped in, under a lock the operating system holds
(covenant_oslock), so a crash leaves the old file and two writers cannot lose each other's stop. It holds MAX_STOPS at
most; the comments stopped longest ago are dropped first, and a dropped one is asked about again. A missing, unreadable
or damaged file means ASK AS TODAY, and the log beside it says so. A damaged one is moved aside, not deleted.

WHAT IT CANNOT SEE. A stopped text rewritten in new words, translated, or misspelled throughout is a new text here.
So is one bad sentence carried into a new draft. The same words under another comment are asked about there.
LICENCE: public domain.
"""
import json
import os
import re
import time
import unicodedata
from collections import Counter

import covenant_oslock as OSL

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.environ.get("COVENANT_SPEECH_STOPS") or os.path.join(HERE, "ops", "speech_stops.json")
SAME = 0.70                   # measured: see the top of this file
MIN_PAIRS = 8                 # a very short text must be the very same words: "I agree." is inside almost anything
MAX_STOPS = 2000              # about four months of stops at the rate of 2026 (1,460 in 87 days)
MAX_PER_COMMENT = 50
MAX_WORDS = 400               # kept per stop
MAX_BYTES = 32 * 1024 * 1024  # a file larger than this was not written here
LOG_BYTES = 1024 * 1024
LOCK_WAIT_S = 10.0
OWN_POSTS = "own-posts"


def plain(text):
    """Letters and accents folded, invisible characters gone: what a reader sees, however it was typed."""
    t = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in t if unicodedata.category(c) not in ("Cf", "Mn")).casefold()


def words(text):
    t = plain(text)
    got = re.findall(r"[^\W_]+", re.sub(r"['’]", "", t))[:MAX_WORDS]
    return " ".join(got) or t.strip()[:MAX_WORDS]                 # a text of signs only is compared as it is


def _pairs(w):
    w = w.split()
    return Counter(zip(w, w[1:]))


def likeness(a, b):
    """0 to 1 for two texts already through words(): 1 for the very same, else the share of the shorter one's word
    pairs that the other has too."""
    if a == b:
        return 1.0
    pa, pb = _pairs(a), _pairs(b)
    return sum((pa & pb).values()) / max(MIN_PAIRS, min(sum(pa.values()), sum(pb.values())))


def comment_key(post_id=None, parent_id=None):
    return "%s/%s" % (post_id, parent_id or "") if post_id else OWN_POSTS


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log(event, path=None, **more):
    """One line beside the store. Two files of LOG_BYTES at most. A log that cannot be written stops nothing."""
    p = (path or STORE) + ".log"
    try:
        if os.path.exists(p) and os.path.getsize(p) > LOG_BYTES:
            os.replace(p, p + ".1")
        with open(p, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(dict({"t": _now(), "event": event}, **more), ensure_ascii=False) + "\n")
    except (OSError, ValueError):
        pass


def _load(path):
    """(stops, problem). problem: "" | "missing" | "unreadable: ..." (it may be fine: never written over) | "damaged: ..." """
    for tries in range(5):
        try:
            if os.path.getsize(path) > MAX_BYTES:
                return {}, "damaged: larger than anything written here"
            with open(path, encoding="utf-8") as fh:
                raw = fh.read()
            break
        except FileNotFoundError:
            return {}, "missing"
        except UnicodeDecodeError as e:
            return {}, "damaged: %s" % type(e).__name__
        except OSError as e:                                      # Windows, for the instant another process swaps it in
            if tries == 4:
                return {}, "unreadable: %s" % type(e).__name__
            time.sleep(0.05)
    try:
        stops = json.loads(raw)["stops"]
        for rows in stops.values():
            if not isinstance(rows, list):
                raise TypeError
            for r in rows:
                if not all(isinstance(r[k], str) for k in ("t", "reader", "author", "words")):
                    raise TypeError
        return stops, ""
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
        return {}, "damaged: %s" % type(e).__name__


def stopped_before(text, post_id=None, parent_id=None, redrafts=None, path=None):
    """None, or {"decision": "STOPPED", "why": ...} when a reader already stopped this text for this comment.
    None is not a yes: it says nothing here objects, and every judge and reader is asked as before."""
    path = path or STORE
    stops, problem = _load(path)
    if problem:
        log("asked as before: the record of stops is " + problem, path)
        return None
    key = comment_key(post_id, parent_id)
    rows = stops.get(key) or []
    new = words(text)
    best = max(rows, key=lambda r: likeness(r["words"], new), default=None)
    why = ""
    if best is not None and likeness(best["words"], new) >= SAME:
        why = ("%s stopped these words (written by %s) for this comment at %s (likeness %.2f), and a stop stands (A585)"
               % (best["reader"], best["author"], best["t"], likeness(best["words"], new)))
    elif (isinstance(redrafts, int) and not isinstance(redrafts, bool) and redrafts >= 0 and key != OWN_POSTS
          and len(rows) > redrafts):
        why = ("a reader has stopped %d drafts for this comment, last at %s, and the grant allows %d redrafts (A585)"
               % (len(rows), rows[-1]["t"], redrafts))
    if not why:
        return None
    log("refused, nobody asked", path, comment=key, why=why)
    return {"decision": "STOPPED", "why": why}


def _write(path, stops):
    tmp = path + ".tmp"                                           # one name: only the holder of the lock writes it
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"v": 1, "stops": stops}, fh, ensure_ascii=False)
        fh.flush()
        os.fsync(fh.fileno())
    for tries in range(40):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:                                   # Windows: a reader has it open this instant
            if tries == 39:
                raise
            time.sleep(0.05)


def _bounded(stops):
    stops = {k: v[-MAX_PER_COMMENT:] for k, v in stops.items()}
    n = sum(map(len, stops.values()))
    for k in sorted(stops, key=lambda k: stops[k][-1]["t"] if stops[k] else ""):
        if n <= MAX_STOPS:
            break
        n -= len(stops.pop(k))
    return stops


def remember(text, reader, post_id=None, parent_id=None, path=None, author=None):
    """Keep one stop, with who stopped it and who wrote it ("unknown" when nobody says). True when it is on disk. Never raises: a stop that could not be kept is a line in the log, and the
    refusal it came with stands either way."""
    path = path or STORE
    held = None
    try:
        end = time.monotonic() + LOCK_WAIT_S
        while held is None:
            held = OSL.acquire(path + ".lock")
            if held is None:
                if time.monotonic() >= end:
                    raise OSError("another process held the lock for %gs" % LOCK_WAIT_S)
                time.sleep(0.05)
        stops, problem = _load(path)
        if problem.startswith("unreadable"):
            raise OSError(problem)                                # it may be whole: not written over
        if problem.startswith("damaged"):
            aside = "%s.damaged-%s" % (path, time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
            os.replace(path, aside)
            log("the record of stops was %s; moved to %s and begun again" % (problem, os.path.basename(aside)), path)
        stops.setdefault(comment_key(post_id, parent_id), []).append(
            {"t": _now(), "reader": str(reader)[:60], "author": str(author or "unknown")[:60], "words": words(text)})
        _write(path, _bounded(stops))
        return True
    except Exception as e:                                        # noqa: BLE001 -- the refusal must reach its caller
        log("a stop was NOT kept (%s: %s)" % (type(e).__name__, str(e)[:160]), path, comment=comment_key(post_id, parent_id))
        return False
    finally:
        OSL.release(held)
