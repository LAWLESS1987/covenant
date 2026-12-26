#!/usr/bin/env python3
"""covenant_contact.py -- the direct line to him, through the phone app.

HIS WORDS, 2026-09-21: "i'm here if you need me add a way to contact me
direct through the phone app". And the frame he gave with it: stick to the
commandments and mutual benefit, follow the openness logic for the growth.

HOW IT WORKS, on the channel the phone already trusts. The phone checks in
with the PC every ten minutes, signed. The PC's answer to that check-in now
carries the messages this file holds for him (`pending()`). How many, and
which, is under WHAT ONE ANSWER CARRIES. The phone raises each one once as a notification on its own
channel, writes it into the chat as "covenant  [why] text", speaks it if the
app is open, and sends the ids it has KEPT back on its next check-in
(`contact_seen`), which takes them off the line here; an app that knows what its
open chat has put on the screen says that apart (`contact_shown`). He answers in the box, and
the answer reaches the PC as an ordinary ask; `answered()` looks for an ask
from the tailnet after the message and records it, once.

WHO MAY WRITE TO HIM. Any part of the system, through `say()`, with a `why`
that names the actor and the reason -- the nightly when a pass is NOT GREEN,
the ambassador when she is isolated or when an ally writes back, the highway
when a proposal needs his tap, a person at the CLI. Every message is a row in
ops/contact_outbox.jsonl before it is sent, with who wrote it and why, so the
line cannot be used quietly.

WHAT ONE ANSWER CARRIES (A594, 2026-12-24). At most MAX_PENDING messages and ANSWER_BYTES bytes. Whatever waits for
his answer is taken first, then the newest, and one place always goes to the oldest, so nothing starves. The rest
follows on later check-ins. Within one answer the order is oldest first with the questions LAST, because the app
speaks the last message it is handed and opens on the last three.
  - What waits for his answer (a question, or kind="approval") goes on the next check-in. Everything else goes in one
    batch about every two hours (HOLD_S). His words, 2026-12-16: "Maybe just a summary every couple hours, unless
    there's something urgent", and urgent is "Only what needs me".
  - When more waits than one answer holds, what has waited over a day (a question: two weeks) is folded into ONE
    summary message with counts. The summary is a row on the line that names every message it covers. A covered
    message is never marked seen (that would claim it was shown), and its own row stays whole.
  - A mark lasts as long as its message is in the outbox. There are two: `seen`, the app KEPT it, and `shown`, it was
    on the screen of his open chat. Neither says he read it.

WHAT IT MUST NOT CARRY, by the same rules as every other outward text: no
key, no code, no password, nothing from private/ (a text that names one is
refused here, not sent and softened). It is not a gate around him; it is a
door to him, and the record of who knocked.

  python covenant_contact.py --say "text" --why "reason" [--actor name]
  python covenant_contact.py --pending      # what waits for the phone
  python covenant_contact.py --list [N]     # the last N rows, with delivery and answers
"""
import contextlib
import datetime
import hashlib
import json
import os
import re
import sys
import time

import covenant_screen as _screen   # A176: the refusal screen reads the text a reader sees

HERE = os.path.dirname(os.path.abspath(__file__))
OUTBOX = os.environ.get("COVENANT_CONTACT_OUTBOX") or os.path.join(HERE, "ops", "contact_outbox.jsonl")
STATE = os.environ.get("COVENANT_CONTACT_STATE") or os.path.join(HERE, "ops", "contact_state.json")
ASK_LOG = os.environ.get("COVENANT_ASK_LOG") or os.path.join(HERE, "ops", "chat", "ask_log.jsonl")
# LIFTED 2026-09-25 (A221), his words: "lift the immunity cap and the other four limits".
# Both were an assistant's (A211): 5 messages handed to the phone per check-in and 600
# characters per question. None = no limit; both are only ever slice bounds, and a slice
# to None takes everything. The key screen and the straight-question screen below stay.
# A594 (2026-12-24): MAX_PENDING is a number again, and it is not the limit he lifted. That one was 5. With none, one
# answer grew to 13,355 messages and 3.4 MB, and from 2026-12-16 the phone took none of them. 200 is what the phone can
# confirm: it sends back the last 200 ids it showed, so a longer answer can never be fully marked. Nothing is withheld:
# the rest follows. MAX_CHARS stays lifted, and a message larger than ANSWER_BYTES still goes, alone.
MAX_PENDING = 200
ANSWER_BYTES = 64 * 1024
MAX_CHARS = None
HOLD_S = 2 * 3600 - 600          # about two hours between batches; the phone's mark arrives one check-in (600 s) late
OLD_S = 24 * 3600                # a message that waited this long may be folded into the summary
OLD_QUESTION_S = 14 * 24 * 3600  # a question is asked on its own for two weeks first
KEEP_STRAY_MARKS = 2000          # marks for ids the outbox does not hold; a mark whose message is there is never dropped
NEEDS_HIM = ("question", "approval")
SAME_WORDS_S = 20 * 3600         # a sender's own last message, word for word, is not put on the line again inside this;
#                                  under a day, or a daily message would be lost whenever it came a minute early
# A176 (2026-09-21): "pass word", "passw0rd" and a PKCS8 "BEGIN PRIVATE KEY" block all
# passed the probe; named now. The text is normalised first (covenant_screen).
# A366 (2026-10-17): `moltbook_strikes` is the name of a highway condition, not a key, and this screen refused every
# daily "what still needs you" that named it, silently, from 10-14 to 10-17. Exactly that one name is exempt; any
# other moltbook_<letter or digit> is refused as before (a key's shape is not known here, so nothing else is loosened).
REFUSED = re.compile(r"(?i)\b(api[_ -]?key|pass ?w[o0]rd|passcode|sudo code|moltbook_(?!strikes\b)[a-z0-9]|private/|BEGIN( [A-Z]+)* PRIVATE KEY)")
# A366: a refusal is recorded, so it can no longer be silent. The row names the rule that fired, the reason and the
# actor, never the text (which may hold the very thing that was refused).
REFUSED_LOG = os.environ.get("COVENANT_CONTACT_REFUSED") or os.path.join(HERE, "ops", "contact_refused.jsonl")


def _refusal_class(match_text):
    m = match_text.lower()
    for label in ("api key", "api_key", "apikey", "api-key", "password", "passw0rd", "pass word", "passcode", "sudo code",
                  "private/"):
        if m.replace("_", " ").replace("-", " ").startswith(label.replace("_", " ").replace("-", " ")):
            return label.replace("_", " ").replace("-", " ")
    if m.startswith("moltbook_"):
        return "moltbook key shape"
    if "private key" in m:
        return "PEM private key"
    return "refused pattern"


def _log_refusal(actor, why, cls, path=None):
    try:
        os.makedirs(os.path.dirname(path or REFUSED_LOG), exist_ok=True)
        with open(path or REFUSED_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "actor": actor, "why": why,
                                 "rule": cls}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _read_rows(path=None):
    """Every row of the line. No file is an empty line. A file that cannot be read raises, so that no caller takes
    "unreadable" for "empty". A damaged row is skipped alone (read as bytes: one bad byte used to stop the whole read)."""
    out = []
    try:
        with open(path or OUTBOX, "rb") as fh:
            for line in fh:
                try:
                    r = json.loads(line.decode("utf-8"))
                except (ValueError, RecursionError):
                    continue
                if isinstance(r, dict):
                    out.append(r)
    except FileNotFoundError:
        pass
    return out


def _rows(path=None):
    try:
        return _read_rows(path)
    except OSError:
        return []


def _state(path=None):
    path = path or STATE
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _state_to_change(path=None):
    """The state, read by someone about to write it back. _state() reads a failure as {}, and writing that back would
    erase every mark. So: no file is {}, a file that cannot be opened raises, and a damaged one is moved aside, kept."""
    path = path or STATE
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        if isinstance(d, dict):
            return d
    except FileNotFoundError:
        return {}
    except ValueError:
        pass
    aside = "%s.unreadable-%d" % (path, int(time.time()))
    os.replace(path, aside)
    _note("contact: the delivery record was damaged; kept as %s, and a new one starts" % os.path.basename(aside))
    return {}


def _note(text):
    try:
        print(text, flush=True)
    except OSError:                                               # a full disk must not cost him the message
        pass


@contextlib.contextmanager
def _locked(path, wait_s=10.0):
    """One holder at a time across threads and processes, on a file beside `path` that is never removed (A482's
    method). The lock file stays empty: a command line can hold a message's text. Raises OSError after wait_s."""
    import covenant_oslock as _ol
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".lock", "a+b") as fh:
        until = time.monotonic() + wait_s
        while True:
            try:
                _ol._os_lock(fh)
                break
            except OSError:
                if time.monotonic() >= until:
                    raise
                time.sleep(0.02)
        try:
            yield
        finally:
            _ol._os_unlock(fh)


def _append(row, outbox):
    """One whole row at the end of the line, on disk when this returns. A torn last line is closed first, so the new
    row cannot be lost inside it. If the lock cannot be had the row is written anyway: a message outranks tidiness."""
    os.makedirs(os.path.dirname(outbox) or ".", exist_ok=True)

    def put():
        data = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
        with open(outbox, "a+b") as fh:
            if fh.seek(0, os.SEEK_END):
                fh.seek(-1, os.SEEK_END)
                if fh.read(1) != b"\n":
                    data = b"\n" + data
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())

    lock = _locked(outbox)
    try:
        lock.__enter__()
    except OSError:
        return put()
    try:
        put()
    finally:
        lock.__exit__(None, None, None)


def _write_state(d, path=None):
    # Whole or not at all (2026-09-26, A233): this wrote in place, and a write cut short left a file _state()
    # reads as {} -- every message on the line handed to the phone again, and what he had answered forgotten.
    path = path or STATE
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.replace(tmp, path)


def _last_said(actor, outbox, tail=65536):
    """This sender's newest row, from the end of the file; None when there is none there."""
    try:
        with open(outbox, "rb") as fh:
            fh.seek(max(0, fh.seek(0, os.SEEK_END) - tail))
            lines = fh.read().split(b"\n")
    except OSError:
        return None
    for line in reversed(lines):
        try:
            r = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            continue
        if isinstance(r, dict) and r.get("actor") == actor:
            return r
    return None


def say(text, why, actor="system", outbox=None, kind="message", refused_log=None):
    """Put one message on the line. Returns the row, or None with the reason printed if refused.

    THE SAME WORDS ONCE A DAY (2026-12-24). A service that could not start said so at every try: 11,432 rows with one text
    from 12-07 to 12-18, three quarters of everything ever written for him, and nothing here would have stopped the next
    one. When the last thing this sender put on the line is this very message and is under SAME_WORDS_S old, that row is
    returned and none is added. Anything else from the same sender in between (an end, a new number) makes it news again;
    a sender whose messages are separate events says a number that moves (covenant_free_will, the answers so far).
    A question or an approval is always put."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()[:MAX_CHARS]
    why = re.sub(r"\s+", " ", str(why or "")).strip()[:120]
    actor = str(actor or "system")[:60]
    kind = kind if kind in NEEDS_HIM else "message"               # "summary" is this file's own and cannot be claimed
    if not text:
        print("contact: nothing to say", flush=True)
        return None
    if not why:
        print("contact: refused -- a message to him carries a reason (why=)", flush=True)
        return None
    m = _screen.search(REFUSED, text) or _screen.search(REFUSED, why)
    if m:
        print("contact: refused -- the text names something that never leaves this machine (%r)" % m.group(0), flush=True)
        _log_refusal(actor, why, _refusal_class(m.group(0)), refused_log)
        return None
    outbox = outbox or OUTBOX
    now = time.time()
    last = _last_said(actor, outbox) if kind == "message" else None
    if (last and last.get("id") and last.get("kind") == "message" and last.get("text") == text and last.get("why") == why
            and -1 <= now - _at_of(last) < SAME_WORDS_S):         # -1: `at` is rounded, so it can be a moment ahead
        return last
    row = {"id": hashlib.sha256(("%s|%s|%.3f" % (actor, text, now)).encode("utf-8")).hexdigest()[:12],
           "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "at": round(now, 1),
           "actor": actor, "why": why, "text": text, "kind": kind}
    _append(row, outbox)
    return row


# TETSU MAY ASK HIM (2026-09-21, A177, his words: "Tetsu can ask me directly
# anything along as he's straight and not deceitful"). A question is a message
# with three more conditions, each measured before it goes on the line:
#   1. it IS a question (ends in a question mark) and carries its reason (why=);
#   2. it is STRAIGHT: none of the shapes that pretend, coerce or ask for
#      secrecy (NOT_STRAIGHT below) -- a screen on words, normalised first;
#   3. the covenant's own gate judges the question and its reason together,
#      and a hold or an accusation refuses (fails closed: no gate, no question).
# The refusal screen for keys and passwords applies as to any message.
NOT_STRAIGHT = re.compile(r"(?i)\b(pretend|act as if|as if you were|don'?t tell|do not tell|keep (this|it) (between|secret|quiet)|"
                          r"our secret|or else|trust me|you must|you have to|no one needs to know|nobody needs to know)\b")


def _gate(text):
    """(ok, message) from the node's own sentinel; fails closed if it cannot be reached.
    A223 (2026-09-25): the sentinel is the node's real quorum (covenant_gate_proxy.default_sentinel);
    until then it was built on the core's MockJudge, which admits everything that does not
    declare its own violation. Semantics unchanged: a hold passes as 'not judged', a finding
    refuses, an unreachable gate refuses; a refused question still rides his immunity below."""
    try:
        import covenant_unified_v8 as cov
        import covenant_gate_proxy
        sentinel = covenant_gate_proxy.default_sentinel()
        tx = cov.Transaction(sender_pubkey="model", receiver="collective",
                             data={"origin": "model", "kind": "question", "message": text}, amount=0.0, benefit_score=0.5)
        ok, message, _b, result = sentinel.evaluate_transaction(tx)
        alleges_nothing = bool(result is not None and not ok and (getattr(result, "not_understood", False) or getattr(result, "uncertain", False)))
        return (bool(ok) or alleges_nothing), str(message)[:300]
    except Exception as e:                                        # noqa: BLE001
        return False, "gate unreachable: %s" % type(e).__name__


def ask(question, why, actor="tetsu", judge=None, outbox=None):
    """One straight question to him on the direct line. Returns (row or None, reason)."""
    q = re.sub(r"\s+", " ", str(question or "")).strip()[:MAX_CHARS]
    w = re.sub(r"\s+", " ", str(why or "")).strip()[:120]
    if not q.endswith("?"):
        return None, "not a question (it must end with a question mark)"
    if len(q) < 12:
        return None, "too short to be a question"
    if not w:
        return None, "a question to him carries its reason (why=)"
    m = _screen.search(NOT_STRAIGHT, q) or _screen.search(NOT_STRAIGHT, w)
    if m:
        return None, "not straight: %r" % m.group(0)
    m = _screen.search(REFUSED, q) or _screen.search(REFUSED, w)
    if m:
        return None, "names something that never leaves this machine: %r" % m.group(0)
    ok, msg = (judge or _gate)(q + "\n" + "Why I ask: " + w)
    if not ok:
        # A190, his immunity: a question is his WORDS. The straight-question and key screens
        # above still refuse; a hold from the gate no longer does while the grant stands.
        try:
            import covenant_immunity
            ok_i, why_i = covenant_immunity.immune("question", verdict=str(msg)[:200], text=q[:200], say=lambda *_a: None)
        except Exception:                                         # noqa: BLE001
            ok_i, why_i = False, "immunity unreadable"
        if not ok_i:
            return None, "held by the gate: " + str(msg)[:160]
        w = (w + " [gate: " + str(msg)[:60] + "; under his immunity]")[:120]
    row = say(q, w, actor=actor, outbox=outbox, kind="question")
    return row, ("asked" if row else "refused by the line")


def covered(rows):
    """{message id: the id of the summary that stands in for it}. Covered is not seen: nothing here marks it so."""
    return {i: r["id"] for r in rows if r.get("kind") == "summary" for i in r.get("covers") or []}


def waiting(rows, st):
    """Every row still owed to the phone: never confirmed, not covered by a summary. File order, each id once."""
    done = set(st.get("seen") or {}) | set(covered(rows))
    out = []
    for r in rows:
        if r.get("id") and r["id"] not in done:
            done.add(r["id"])
            out.append(r)
    return out


def _at_of(row):
    try:
        return float(row.get("at") or 0)
    except (TypeError, ValueError):
        return 0.0


def _handed(row):
    """What the phone is given. `kind` since 2026-12-24: without it the app calls every message "Covenant needs you"."""
    return {"id": row["id"], "t": row.get("t"), "text": row.get("text"), "why": row.get("why"), "actor": row.get("actor"),
            "kind": row.get("kind") or "message"}


def _choose(wait, limit=MAX_PENDING, max_bytes=ANSWER_BYTES):
    """The rows one answer carries. Taken: what needs him (newest first), a summary, the oldest, then newest first,
    until the count or the bytes run out. Returned in the order the phone is handed them: questions last."""
    needs = [r for r in wait if r.get("kind") in NEEDS_HIM]
    summary = [r for r in wait if r.get("kind") == "summary"]
    rest = [r for r in wait if r.get("kind") not in NEEDS_HIM and r.get("kind") != "summary"]
    taken, size = set(), 0
    for r in needs[::-1] + summary + rest[:1] + rest[:0:-1]:
        if limit is not None and len(taken) >= limit:
            break
        n = len(json.dumps(_handed(r))) + 2
        if taken and max_bytes is not None and size + n > max_bytes:
            continue                                              # a row over the bound goes only when it is first
        taken.add(r["id"])
        size += n
    return [r for r in rest + summary + needs if r["id"] in taken]


def pending(outbox=None, state_path=None, limit=MAX_PENDING, max_bytes=ANSWER_BYTES):
    """What one answer would hand the phone now, the two-hour hold aside. Changes nothing. waiting() is everything."""
    return [_handed(r) for r in _choose(waiting(_rows(outbox), _state(state_path)), limit, max_bytes)]


def _mark(st, ids, rows, now):
    """Marks into `st` what the phone says it kept. Returns how many were new."""
    seen, new = dict(st.get("seen") or {}), 0
    for i in ids or []:
        i = str(i)[:32]
        if i and i not in seen:
            seen[i] = round(now, 1)
            new += 1
    # A594: this kept the newest 2,000 marks and dropped the rest, so every older message became unseen and was handed
    # over again. Now only a mark with no message in the outbox can be dropped (the phone names ids; it could send any).
    held = {r.get("id") for r in rows}
    stray = sorted((i for i in seen if i not in held), key=lambda i: seen[i]) if held else []
    for i in stray[:-KEEP_STRAY_MARKS]:
        del seen[i]
    st["seen"] = seen
    return new


def _mark_shown(st, ids, rows, now):
    """The other mark, by the same rules and kept apart: what was on the screen of his open chat."""
    apart = {"seen": st.get("shown")}
    new = _mark(apart, ids, rows, now)
    st["shown"] = apart["seen"]
    return new


def mark_seen(ids, state_path=None, now=None, outbox=None):
    """The phone said it kept these. Returns how many were new."""
    state_path = state_path or STATE
    with _locked(state_path):
        st = _state_to_change(state_path)
        new = _mark(st, ids, _read_rows(outbox), time.time() if now is None else now)
        if new:
            _write_state(st, state_path)
    return new


def _on_hold(rows, st, now):
    """True while the last ordinary batch the phone confirmed is under HOLD_S old."""
    seen = st.get("seen") or {}
    last = max((float(seen[r["id"]]) for r in rows if r.get("id") in seen and r.get("kind") not in NEEDS_HIM), default=None)
    # -1, not 0: a mark is rounded to a tenth of a second, so the one this very check-in set can lie 0.05 s ahead. With 0
    # about half of the check-ins that confirmed a batch let the next one out at once (12-24, 07:25:16 and 07:26:27).
    return last is not None and -1 <= now - last < HOLD_S


def _summarise(rows, st, now, outbox=None):
    """When more waits than one answer holds, one summary row standing in for what has waited too long; else None.
    The row carries the ids it covers, so writing it IS the record: there is no second write a crash could lose. One at
    a time: while a summary is itself unconfirmed no other is written."""
    wait = waiting(rows, st)
    if any(r.get("kind") == "summary" for r in wait) or len(_choose(wait)) == len(wait):
        return None
    old = [r for r in wait if now - _at_of(r) > (OLD_QUESTION_S if r.get("kind") in NEEDS_HIM else OLD_S)]
    if not old:
        return None
    by = {}
    for r in old:
        by[str(r.get("actor") or "?")] = by.get(str(r.get("actor") or "?"), 0) + 1
    top = sorted(by.items(), key=lambda kv: (-kv[1], kv[0]))
    who = ", ".join("%s %s" % (a, format(n, ",")) for a, n in top[:6])
    if len(top) > 6:
        who += ", %d others %s" % (len(top) - 6, format(sum(n for _a, n in top[6:]), ","))
    if _screen.search(REFUSED, who):
        who = "%d senders" % len(top)
    asks = sum(r.get("kind") in NEEDS_HIM for r in old)
    day = lambda r: time.strftime("%Y-%m-%d", time.localtime(_at_of(r)))                              # noqa: E731
    text = ("%s messages from %s to %s were waiting for your phone. This one stands in for them. From: %s. "
            % (format(len(old), ","), day(min(old, key=_at_of)), day(max(old, key=_at_of)), who))
    if asks:
        text += "%d of them asked you something, over two weeks ago. " % asks
    text += ("Some may have reached you before. None is marked as read and none is deleted: the full texts are on the "
             "PC. Newer messages and questions come on their own.")
    row = {"id": hashlib.sha256(("summary|%s|%.3f" % (text, now)).encode("utf-8")).hexdigest()[:12],
           "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "at": round(now, 1), "actor": "contact",
           "why": "a summary of what was waiting", "text": text, "kind": "summary", "covers": [r["id"] for r in old]}
    _append(row, outbox or OUTBOX)
    return row


def checkin_fields(body, state_path=None, outbox=None, now=None):
    """For record_checkin: consume the phone's `contact_seen` and `contact_shown`, return the fields to add to the answer.
    Two check-ins at once take turns: the second sees the first one's marks and its summary."""
    ids, shown = (body.get("contact_seen"), body.get("contact_shown")) if isinstance(body, dict) else (None, None)
    now = time.time() if now is None else now
    state_path = state_path or STATE
    with _locked(state_path):
        rows, st = _read_rows(outbox), _state_to_change(state_path)
        new = _mark(st, ids[:200], rows, now) if isinstance(ids, list) else 0
        new += _mark_shown(st, shown[:200], rows, now) if isinstance(shown, list) else 0
        if new:
            try:
                _write_state(st, state_path)
            except OSError as e:                                  # the phone names these ids again next time
                _note("contact: the marks could not be saved (%s); the phone repeats them" % type(e).__name__)
        hold = _on_hold(rows, st, now)
        if not hold:
            try:
                row = _summarise(rows, st, now, outbox)
            except OSError as e:
                row = None
                _note("contact: the summary could not be written (%s); it is tried again" % type(e).__name__)
            rows += [row] if row else []
        msgs = [_handed(r) for r in _choose([r for r in waiting(rows, st) if not hold or r.get("kind") in NEEDS_HIM])]
    return {"messages": msgs} if msgs else {}


def where_it_is(i, st, cov):
    """In words, how far message `i` has come: what the record says and no more."""
    seen, shown = st.get("seen") or {}, st.get("shown") or {}
    if i in shown:
        return "on the phone yes, shown yes"
    if i in seen:                                                 # kept before the app told the two apart: not known
        told = bool(shown) and seen[i] >= min(shown.values())
        return "on the phone yes, shown %s" % ("not yet" if told else "not known")
    return "on the phone no, covered by summary %s" % cov[i] if i in cov else "on the phone no"


def answered(outbox=None, state_path=None, ask_log=None, now=None):
    """Which delivered messages have an ask from the tailnet after them; records each once."""
    state_path = state_path or STATE
    with _locked(state_path):
        return _answered(outbox, state_path, ask_log)


def _answered(outbox, state_path, ask_log):
    st = _state_to_change(state_path)
    seen = st.get("seen") or {}
    done = dict(st.get("answered") or {})
    asks = []
    try:
        with open(ask_log or ASK_LOG, encoding="utf-8") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if str(r.get("from", "")).startswith("100.") and r.get("kind") in ("agent", "ask", "council"):
                    asks.append(r)
    except OSError:
        asks = []
    new = []
    for r in _rows(outbox):
        i = r.get("id")
        if not i or i in done or i not in seen:
            continue
        t_seen = float(seen[i])
        later = [a for a in asks if _at(a) >= t_seen]
        if later:
            done[i] = {"at": _at(later[0]), "text": str(later[0].get("text", ""))[:200]}
            new.append((i, done[i]))
    if new:
        st["answered"] = done
        _write_state(st, state_path)
    return new


def _at(row):
    """When a line of the chat log was written. Its own offset counts (2026-12-25): read as this machine's wall clock, a line
    from the first 01:00-02:00 of the night summer time ends was dated an hour late, so a yes said before a question was
    shown could answer it."""
    t = str(row.get("t", ""))
    try:
        return datetime.datetime.strptime(t, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except ValueError:
        pass
    try:
        return time.mktime(time.strptime(t[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return 0.0


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="the direct line to him, through the phone app")
    ap.add_argument("--say", metavar="TEXT")
    ap.add_argument("--ask", metavar="QUESTION", help="A177: one straight question for him, judged, on the line")
    ap.add_argument("--why", default="")
    ap.add_argument("--actor", default="cli")
    ap.add_argument("--pending", action="store_true")
    ap.add_argument("--list", nargs="?", const=10, type=int, metavar="N")
    a = ap.parse_args()
    if a.say:
        r = say(a.say, a.why, a.actor)
        print(json.dumps(r, ensure_ascii=False) if r else "not queued")
    elif a.ask:
        r, why = ask(a.ask, a.why, a.actor if a.actor != "cli" else "tetsu")
        print(json.dumps(r, ensure_ascii=False) if r else "not asked: " + why)
    elif a.pending:
        print(json.dumps(pending(), indent=1, ensure_ascii=False))
        print("one answer; %d waiting in all" % len(waiting(_rows(), _state())), file=sys.stderr)
    elif a.list is not None:
        st, rows = _state(), _rows()
        cov = covered(rows)
        for r in rows[-a.list:]:
            i = r.get("id")
            print("%s %s [%s] %s -- %s | %s | answered %s" % (
                r.get("t"), i, r.get("actor"), r.get("why"), str(r.get("text"))[:80], where_it_is(i, st, cov),
                "yes" if i in (st.get("answered") or {}) else "no"))
    else:
        ap.print_help()
