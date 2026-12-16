#!/usr/bin/env python3
"""covenant_contact.py -- the direct line to him, through the phone app.

HIS WORDS, 2026-09-21: "i'm here if you need me add a way to contact me
direct through the phone app". And the frame he gave with it: stick to the
commandments and mutual benefit, follow the openness logic for the growth.

Historical description, superseded by A221 and CONTACT-CAPS-2026-12-16.
HOW IT WORKS, on the channel the phone already trusts. The phone checks in
with the PC every ten minutes, signed. The PC's answer to that check-in now
carries the messages this file holds for him (`pending()`), at most five,
oldest first. The phone raises each one once as a notification on its own
channel, writes it into the chat as "covenant  [why] text", speaks it if the
app is open, and sends the ids it has shown back on its next check-in
(`contact_seen`), which marks them delivered here. He answers in the box, and
the answer reaches the PC as an ordinary ask; `answered()` looks for an ask
from the tailnet after the message and records it, once.

Current delivery (CONTACT-CAPS-2026-12-16). The default has no text or
batch cap. A phone acknowledgement is evidence of app receipt only. Keep
the raw history. Project an unchanged earn startup refusal once and retain
its acknowledgement beyond the rolling window. Other notices stay separate.

WHO MAY WRITE TO HIM. Any part of the system, through `say()`, with a `why`
that names the actor and the reason -- the nightly when a pass is NOT GREEN,
the ambassador when she is isolated or when an ally writes back, the highway
when a proposal needs his tap, a person at the CLI. Every message is a row in
ops/contact_outbox.jsonl before it is sent, with who wrote it and why, so the
line cannot be used quietly.

WHAT IT MUST NOT CARRY, by the same rules as every other outward text: no
key, no code, no password, nothing from private/ (a text that names one is
refused here, not sent and softened). It is not a gate around him; it is a
door to him, and the record of who knocked.

  python covenant_contact.py --say "text" --why "reason" [--actor name]
  python covenant_contact.py --pending      # what waits for the phone
  python covenant_contact.py --list [N]     # the last N rows, with delivery and answers
"""
import hashlib
import contextlib
import json
import os
import re
import secrets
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
MAX_PENDING = None
MAX_CHARS = None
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


def _rows(path=None):
    path = path or OUTBOX
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def _state(path=None, *, strict=False):
    path = path or STATE
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        if strict and not isinstance(d, dict):
            raise ValueError("invalid contact state")
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        if strict:
            raise
        return {}


def _write_state(d, path=None):
    # Whole or not at all (2026-09-26, A233): this wrote in place, and a write cut short left a file _state()
    # reads as {} -- every message on the line handed to the phone again, and what he had answered forgotten.
    path = os.fspath(path or STATE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.replace(tmp, path)


@contextlib.contextmanager
def _serial(path):
    """Lock a stable sidecar across processes. Never put command arguments in the lock."""
    import covenant_oslock
    path = os.fspath(path) + ".lock"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a+b") as handle:
        until = time.monotonic() + 10
        while True:
            try:
                covenant_oslock._os_lock(handle)
                break
            except OSError:
                if time.monotonic() >= until:
                    raise
                time.sleep(0.025)
        try:
            yield
        finally:
            covenant_oslock._os_unlock(handle)


def say(text, why, actor="system", outbox=None, kind="message", refused_log=None, *, _earn=None):
    """Put one message on the line. Returns the row, or None with the reason printed if refused."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()[:MAX_CHARS]
    why = re.sub(r"\s+", " ", str(why or "")).strip()[:120]
    actor = str(actor or "system")[:60]
    kind = "question" if kind == "question" else "message"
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
    row = {"id": hashlib.sha256(("%s|%s|%.3f" % (actor, text, now)).encode("utf-8")).hexdigest()[:12],
           "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "at": round(now, 1),
           "actor": actor, "why": why, "text": text, "kind": kind}
    if _earn is not None:
        # The queued event IS the persistence record. No second file can get ahead of delivery.
        row["id"] = row["earn_incident"] = secrets.token_hex(12)
        row["earn_fingerprint"] = _earn
        if not _tagged(row):
            raise ValueError("invalid earn transition")
        encoded = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
        with open(outbox, "ab", buffering=0) as fh:
            if fh.write(encoded) != len(encoded):
                raise OSError("partial earn alert")
            os.fsync(fh.fileno())
        return row
    os.makedirs(os.path.dirname(outbox), exist_ok=True)
    with open(outbox, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


_ALL_REFUSED = "earn: the offers were refused"
_CHANGE = "earn: offer refusal changed"
_OLD_WARNING = "earn: the gate REFUSED every offer; the server did not start. The verdicts are in the ledger."


def _legacy(row):
    return (row.get("actor") == "earn" and row.get("kind", "message") == "message"
            and row.get("why") == _ALL_REFUSED and row.get("text") == _OLD_WARNING
            and "earn_incident" not in row)


def _tagged(row):
    return (row.get("actor") == "earn" and row.get("kind") == "message"
            and row.get("why") in (_ALL_REFUSED, _CHANGE)
            and row.get("id") == row.get("earn_incident")
            and re.fullmatch("[0-9a-f]{24}", str(row.get("id"))) is not None
            and re.fullmatch("(?:[0-9a-f]{64})?", str(row.get("earn_fingerprint"))) is not None)


def earn_incident(fingerprint, outbox=None):
    """One durable contact per transition. Empty means a confirmed end of blanket refusal."""
    if not re.fullmatch("(?:[0-9a-f]{64})?", fingerprint):
        raise ValueError("invalid earn fingerprint")
    path = os.fspath(outbox or OUTBOX)
    with _serial(path):
        previous = ""
        try:
            with open(path, "rb") as fh:
                for line in fh:
                    if not line.endswith(b"\n"):
                        raise OSError("incomplete contact row")
                    if line.strip():
                        row = json.loads(line)
                        if "earn_incident" in row:
                            if not _tagged(row):
                                raise ValueError("damaged earn transition")
                            previous = row["earn_fingerprint"]
        except FileNotFoundError:
            pass
        if fingerprint == previous:
            return None
        if not fingerprint:
            text = "earn: the gate no longer refuses every offer. This does not confirm service startup."
        elif previous:
            text = "earn: the refusal changed. The gate still refuses every offer. Check the new verdicts."
        else:
            text = _OLD_WARNING
        queued = say(text, _CHANGE if previous else _ALL_REFUSED, actor="earn", outbox=path, _earn=fingerprint)
        if not queued:
            print("earn: alert was not queued. The next check will retry.", file=sys.stderr, flush=True)
        return queued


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
                             data={"origin": "model", "kind": "question", "message": text[:2000]}, amount=0.0, benefit_score=0.5)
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


def pending_rows(outbox=None, state_path=None):
    """Full rows for the phone and desk. Preserve every transition and every unrelated message."""
    st = _state(state_path)
    seen = set(st.get("seen") or {})
    durable = set(st.get("earn_seen") or {})
    rows = _rows(outbox)
    # The old writer used a fresh ID per retry, with no state or reason changes encoded.
    # Show its latest identical warning until the transition stream supersedes that history.
    # No legacy row is erased or marked read by this projection.
    legacy = None
    known = seen | durable
    for row in rows:
        if _tagged(row) or (_legacy(row) and row.get("id") in known):
            legacy = None
            break
        if _legacy(row) and row.get("id"):
            legacy = row
    return [r for r in rows if r.get("id") and r["id"] not in seen
            and (not _legacy(r) or r is legacy) and not (_tagged(r) and r["id"] in durable)]


def pending(outbox=None, state_path=None, limit=MAX_PENDING):
    """Unacknowledged messages, oldest first. The default remains unlimited (A221)."""
    out = []
    for row in pending_rows(outbox, state_path)[:limit]:
        msg = {k: row.get(k) for k in ("id", "t", "text", "why", "actor")}
        if _tagged(row):
            msg["earn_incident"] = row["id"]
        elif row.get("kind") == "question":
            # A question can quote the old warning verbatim. Never present it as a retry.
            msg["kind"] = "question"
        out.append(msg)
    return out


def mark_seen(ids, state_path=None, now=None, *, outbox=None, earn_seen=()):
    """Record app acknowledgements. They do not prove a person read the message."""
    with _serial(state_path or STATE):
        return _mark_seen(ids, state_path, now, outbox, earn_seen)


def _mark_seen(ids, state_path, now, outbox, earn_seen):
    st = _state(state_path, strict=True)
    seen = dict(st.get("seen") or {})
    now = now if now is not None else time.time()
    durable = dict(st.get("earn_seen") or {})
    ids = [str(i)[:32] for i in ids or []]
    wanted = set(ids).union(i for i in earn_seen if isinstance(i, str))
    if wanted:
        for row in _rows(outbox):
            key = row.get("id")
            if key in wanted and (_tagged(row) or (key in ids and _legacy(row))):
                durable.setdefault(key, round(now, 1))
    if durable:
        st["earn_seen"] = durable
    new = 0
    for i in ids:
        if i and i not in seen:
            seen[i] = round(now, 1)
            new += 1
    if len(seen) > 2000:
        seen = dict(sorted(seen.items(), key=lambda kv: kv[1])[-2000:])
    st["seen"] = seen
    _write_state(st, state_path)
    return new


def checkin_fields(body, state_path=None, outbox=None):
    """For record_checkin: consume the phone's `contact_seen`, return the fields to add to the answer."""
    ids = body.get("contact_seen") if isinstance(body, dict) else None
    extra = body.get("earn_seen") if isinstance(body, dict) else None
    if isinstance(ids, list) or isinstance(extra, list):
        try:
            mark_seen(ids[:200] if isinstance(ids, list) else [], state_path, outbox=outbox,
                      earn_seen=extra[:200] if isinstance(extra, list) else [])
        except (OSError, ValueError, TypeError) as exc:
            print("contact: acknowledgement not saved (%s). Delivery remains pending." % type(exc).__name__,
                  file=sys.stderr, flush=True)
    msgs = pending(outbox, state_path)
    return {"messages": msgs} if msgs else {}


def answered(outbox=None, state_path=None, ask_log=None, now=None):
    """Which delivered messages have an ask from the tailnet after them; records each once."""
    with _serial(state_path or STATE):
        return _answered(outbox, state_path, ask_log, now)


def _answered(outbox, state_path, ask_log, now):
    st = _state(state_path, strict=True)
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
    t = str(row.get("t", ""))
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
    elif a.list is not None:
        st = _state()
        for r in _rows()[-a.list:]:
            i = r.get("id")
            print("%s %s [%s] %s -- %s | delivered %s | answered %s" % (
                r.get("t"), i, r.get("actor"), r.get("why"), str(r.get("text"))[:80],
                "yes" if i in (st.get("seen") or {}) or i in (st.get("earn_seen") or {}) else "no",
                "yes" if i in (st.get("answered") or {}) else "no"))
    else:
        ap.print_help()
