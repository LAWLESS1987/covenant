#!/usr/bin/env python3
"""covenant_tetsu_live.py -- Tetsu's permission in Coinbase: a live order is
his straight question to the operator, the trader's own gate, and the
operator's yes -- all three, per order, or nothing.

HIS WORDS, 2026-09-21: "I over ride and give wetsuit permission in coinbase.
He's free to ask me anything." (after: "let him build strategy till he's
comfortable before going live understanding the real world consequences for
me is important").

THE GRANT is ops/tetsu_coinbase_grant.json, his words in it. No file, or
granted=false, and nothing here requests or places anything.

WHAT A REQUEST IS. Tetsu names a side, a symbol, a dollar size and his
reason. This module:
  1. bounds the size to the trader's max_order_usd; refuses a SELL of a
     hold-only asset (the floor is frozen: XRP, HBAR, LINK);
  2. runs the trader's ONE precondition gate on the order exactly as the
     trader would (guards.preconditions: armed, no halt, the day's plan
     approved by his signature, Rule 5's sealed signals, the caps, the
     reserve) and records every reason it returns;
  3. asks HIM on the direct line, straight (covenant_contact.ask, A177): the
     order, the reason, the paper consequence, the request id, and -- when
     the gate blocks -- the blocks by name, so he can change his own rules
     if he wants to, or say no. He is free to be asked anything; the asking
     is not the placing.

WHAT A PLACEMENT IS. settle() places a request only when ALL of these hold at
that moment: the grant; his YES recorded after the question was shown (a
plain yes on a tailnet chat line, "yes <id>" when more than one question is
open to him; an unclear line is not a yes, C07); the gate clear NOW, re-run; the pause switch off. Then, and only then,
venues.CoinbaseVenue().place(...) with live=True -- the same call the trader
makes, maker-by-default, his key from outside this folder. Every outcome is
a row in ops/tetsu_live.jsonl: requested, blocked, asked, yes, no, placing
(written before a live order is sent), placed, unknown (the answer was lost;
never sent again), not placed and why. dry_run=True is the default of every entry point; the
nightly passes live only under --money-live 1.

MEASURED WHEN THIS WAS WRITTEN: the gate blocks every live order today --
Rule 5 has 4 sealed signals of 30 and no day's plan is approved -- so the
permission is real and the first placement waits on his own earlier rules.
Nothing here lowers a gate; a grant extends what may be asked, never what
may pass (the rule of A168).
"""
import calendar
import json
import math
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GRANT = os.environ.get("COVENANT_TETSU_COINBASE_GRANT") or os.path.join(HERE, "ops", "tetsu_coinbase_grant.json")
LEDGER = os.environ.get("COVENANT_TETSU_LIVE") or os.path.join(HERE, "ops", "tetsu_live.jsonl")
ASK_LOG = os.environ.get("COVENANT_ASK_LOG") or os.path.join(HERE, "ops", "chat", "ask_log.jsonl")
HOLD_ONLY = ("XRP", "HBAR", "LINK")
YES = re.compile(r"^\s*(yes|yep|yeah|go|go ahead|do it|ok|okay|approved|place it)\b", re.I)
NO = re.compile(r"^\s*(no|nope|don'?t|do not|stop|hold|wait|not now)\b", re.I)
# Full scan C07 (2026-12-22). YES matched any line that STARTED with yes/ok/go, and an unnamed line counted for every
# request then waiting: "ok thanks" approved them all, "yes to <id B>" approved A too, and "<id> no, but yes later"
# read as yes. A yes is now the whole line (A545's lesson: a list of qualifiers cannot be completed), once the request
# ids are taken out of it; a line that also says no is unclear, and unclear is not a yes.
PLAIN_YES = re.compile(r"^[\s,.!:\-]*(?:yes|yep|yeah|go ahead|go|do it|okay|ok|approved|place it)"
                       r"(?:[\s,.!:\-]+(?:yes|please|go ahead|go|do it|okay|ok|approved|place it|to|for|both|and|the|this|that|order|request|strategy|rule|it))*[\s,.!:\-]*$", re.I)
NO_WORD = re.compile(r"\b(?:no|nope|not|never|don['\u2019]?t|cancel|stop|hold|wait)\b", re.I)
YES_WORD = re.compile(r"\b(?:yes|yep|yeah|ok|okay|approved|go ahead|do it|place it)\b", re.I)


def grant(path=None):
    try:
        with open(path or GRANT, encoding="utf-8") as fh:
            g = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(g, dict) or g.get("granted") is not True or not g.get("words"):
        return None
    return g


def _rows(path=None):
    out = []
    try:
        with open(path or LEDGER, encoding="utf-8") as fh:
            for line in fh:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def _append(row, path=None):
    path = path or LEDGER
    os.makedirs(os.path.dirname(path), exist_ok=True)
    row = dict(row)
    row.setdefault("t", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    line = json.dumps(row, ensure_ascii=False)
    with open(path, "ab+") as fh:                                 # A602: on the disk, and never joined to a torn line
        fh.seek(0, os.SEEK_END)
        if fh.tell():
            fh.seek(-1, os.SEEK_END)
            if fh.read(1) != b"\n":
                line = "\n" + line
        fh.write((line + "\n").encode("utf-8"))
        fh.flush()
        os.fsync(fh.fileno())
    return row


def paused():
    try:
        import covenant_pause
        for name in ("tetsu-live", "trader"):
            p, why = covenant_pause.paused(name)
            if p:
                return True, "%s: %s" % (name, why)
    except Exception as e:                                        # noqa: BLE001
        return True, "the pause switch could not be read (%s)" % type(e).__name__      # A579: unread is paused
    return False, ""


def gate_reasons(order, preconditions=None, now=None):
    """The trader's own reasons this order may not go live now. Never raises: an unreadable gate is a reason."""
    try:
        if preconditions is None:
            import guards
            import signal_ledger
            sealed = bool(signal_ledger.summary().get("clears"))
            return list(guards.preconditions(order, sealed_ok=sealed, guard_blocks=None, caller="trader", now=now))
        return list(preconditions(order))
    except Exception as e:                                        # noqa: BLE001
        return ["the trader's gate could not be evaluated (%s: %s) -- nothing may go live" % (type(e).__name__, str(e)[:80])]


def max_order_usd():
    """The trader's cap for one order. A602: 0 is a cap of nothing (it read as 25), and so is a cap that is no number."""
    try:
        import guards
        cap = guards.load_config().get("max_order_usd")
        cap = 25.0 if cap is None else float(cap)
        return cap if math.isfinite(cap) and cap > 0 else 0.0
    except Exception:                                             # noqa: BLE001
        return 0.0


# A579 (2026-12-22): a stop is read the way he may type it. It had to be the line's first word, with the rule's name
# letter for letter or one of three words; "please stop trading", "pause trading" and a bare "stop" did nothing. A stop
# only keeps new orders from being placed: it sells nothing. A line that might be a stop is one, because the wrong guess
# costs a day's paper signal, and "resume <rule>" lifts it. Read sentence by sentence, so a long message about something
# else does not stop a rule by holding "stop" in one place and "orders" in another.
STOP_WORD = re.compile(r"\b(?:stop\w*|halt\w*|paus\w+|revok\w+|cancel\w*|quit|cease|suspend\w*|freeze|abort\w*|disable\w*|scrap|kill|"
                       r"shut ?down|no more|no longer|hold off|call (?:it|this|that) off|(?:turn|shut|switch) (?:\w+ ){0,3}(?:off|down))\b")
_TRADES = r"(?:trad\w+|orders?|buy\w*|sell\w*|coinbase|strateg\w+|rules?|invest\w*|spend\w*|purchas\w+)"
TRADE_WORD = re.compile(r"\b%s\b" % _TRADES)
NO_TRADE = re.compile(r"\b(?:do not|don't|dont|never|hold (?:all|every|the|my|any|on|up)) (?:(?:\w+ ){0,5}?(?:trad\w+|orders?)|"
                      r"(?:\w+ ){0,2}?(?:buy|sell|invest|spend|purchase|go live))\b|"
                      r"\b(?:end|skip|drop|forget|enough|discontinue) (?:\w+ ){0,3}?(?:trad\w+|orders?)\b|\bstand down\b|"
                      r"\b(?:withdraw|revoke|tak(?:e|ing) back) my (?:yes|approval|ok|okay)\b|"
                      r"^(?:\w+ )?no (?:\w+ ){0,2}(?:trad\w+|orders?|buying|selling)\b(?! (?:were|was|have|had|has|got|went|yet))")
NOT_A_STOP = re.compile(r"\b(?:stop[- ]?loss\w*|trailing stop\w*|stop[- ]?limit\w*|non ?stop)\b")
CHAT_STOP = re.compile(r"\b(?:stopped|stops|stopping|(?:not|never|cannot|can't|won't|doesn't|didn't|wouldn't) (?:\w+ )?stop)\b|"
                       r"\bstop (?!trad|buy|sell|plac|order|invest|spend|purchas|everything|anything)\w+ing\b|^(?:did|does|has|have|had|is|was|when|where|how|what)\b")
_FILLER = re.compile(r"\b(?:please|pls|now|right|just|it|this|that|them|tetsu|hey|ok|okay|i|want|need|you|to|said|say|the|and|immediately|"
                     r"today|tonight|tomorrow|until|till|for|a|while|minute|day|week|at|once|all|everything|of|again|thanks|thank|"
                     r"can|could|would|lets|let's|us)\b|[\W_]+")
SHORT_LINE = 8                    # words: a line this short with "stop" or "halt" in it is a stop unless it reads as chat
_RULE_LIKE = re.compile(r"\b[a-z]+_\w+|\b\d+/\d+")
TAKE_BACK = re.compile(r"^\W*(?:(?:ok|okay|oh|actually|please|sorry|hey|tetsu|um|yes)\W+)*(?:no|nope|don't|dont|do not|not now|not yet|not today|"
                       r"wait|hold|never ?mind|forget it|changed my mind|i changed my mind|leave it)\b")
RESUME = re.compile(r"^\W*(?:(?:ok|okay|please|yes|you can|go ahead and|hey|tetsu|let's|lets)\W+)*(?:resume|restart)\W+"
                    r"(?:(?:trading|the|rule|on|with)\W+)*(.+?)(?:\W+(?:again|now|please|ok|okay|thanks))*\W*$", re.S)
PAGE_TEXT = "\n\nDATA (read from the page"      # what the council appends to a question that names a page: not his words


def _his_text(text):
    """His own words in a logged line, in lower case with plain apostrophes."""
    return re.sub("[\u2018\u2019\u00b4\u0060]", "'", str(text or "").split(PAGE_TEXT)[0]).lower()


def _plain(s):
    return " ".join(re.findall(r"[a-z0-9]+", str(s or "").lower()))


def _names(text, rule, rid=""):
    """True when the text names this rule, its family ("mean revert" for mean_revert 100/1.5) or this request's id."""
    text = " %s " % _plain(text)
    family = re.split(r"\s\d", _plain(rule))[0]
    return any(n and " %s " % n in text for n in (_plain(rule), family, _plain(rid)))


def reads_as_stop(text, rule="", rid=""):
    """True for a line of his that asks for no more orders: in one sentence, a stop word with this rule, this request or a
    word about trading; or a short sentence that is only a stop. "Stop saying that" is chat; "don't stop trading" is
    unclear, and unclear holds."""
    for part in re.split(r"[.!?;\n]+", _his_text(text)):
        part = NOT_A_STOP.sub(" ", part)
        part = re.sub(r"[^\w'/]+", " ", part).strip()
        if NO_TRADE.search(part):
            return True
        if not STOP_WORD.search(part):
            continue
        if TRADE_WORD.search(part) or _names(part, rule, rid):
            return True
        if not _FILLER.sub("", STOP_WORD.sub(" ", part)):
            return True
        if re.search(r"\b(?:stop|halt)\b", part) and len(part.split()) <= SHORT_LINE and not CHAT_STOP.search(part) \
                and not _RULE_LIKE.search(part):
            return True
    return False


def resumes(text, rule):
    """True for a line that is only "resume <rule>", politely or not. A list of ways to say yes is never complete, so the
    rule's whole name is needed (A545)."""
    m = RESUME.match(_his_text(text))
    return bool(m and rule and _plain(m.group(1)) == _plain(rule))


# A664 (2027-01-02): a yes and a resume count only from a line the phone's key signed: the server writes "how" and "who"
# with the line (covenant_unified_v8.request_admission), and a line without both proves nothing. A stop, a no and a wait
# count from everywhere they did, and from a line signed by any key of the owner's on any other road.
# THE_PHONE: the name of that key in ops/daily_plan_signers.json. The other one there, "pc", is at hand for programs on this PC.
THE_PHONE = "phone"
NOT_SIGNED = "came without the phone's signature and was not counted"


def _signed(row):
    return row.get("how") == "signed:operator"


def _by_phone(row):
    return _signed(row) and row.get("who") == THE_PHONE


def _from_him(row):
    return str(row.get("from", "")).startswith("100.") or _signed(row)


def unsigned_yes(req, ask_log=None, contact_state=None, path=None):
    """True when this request has no answer only because the yes to it was not signed by the phone."""
    return _answer(req, ask_log, contact_state, path)[0] is None and \
        _answer(req, ask_log, contact_state, path, signed=False)[0] == "yes"


def _waiting(req, ask_log=None, contact_state=None, path=None):
    """A349 B9: True while an asked question has no yes or no from him yet. An unreadable answer counts as
    waiting, so a doubt never puts a second question to him. A yes that was not counted is no longer waiting: the
    owner believes it was answered, so the question may come again and say why (A664)."""
    try:
        return his_answer(req, ask_log, contact_state, path)[0] is None and not unsigned_yes(req, ask_log, contact_state, path)
    except Exception:                                             # noqa: BLE001
        return True


def request_strategy(name, why, consequence="", ask_fn=None, judge=None, path=None, grant_path=None, now=None, say=print,
                     ask_log=None, contact_state=None):
    """His yes can cover a STRATEGY, not only an order (his words, 2026-09-21: "It can be a yes to a trading
    strategy also"). One straight question: may Tetsu trade this paper rule live inside the rails; a yes
    covers the orders its signal calls for, each still passing the trader's gate, until he says stop."""
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:80]
    row = {"kind": "request", "id": "", "scope": "strategy", "strategy": name, "side": None, "sym": None, "usd": None,
           "why": str(why or "")[:240], "consequence": str(consequence or "")[:400], "blocks": [], "state": "", "question_id": None}
    if not grant(grant_path):
        row["state"] = "refused: no grant on record (ops/tetsu_coinbase_grant.json)"
        say("live: " + row["state"])
        return _append(row, path)
    p, pwhy = paused()
    if p:
        row["state"] = "refused: paused (%s)" % pwhy
        say("live: " + row["state"])
        return _append(row, path)
    if not name:
        row["state"] = "refused: a strategy request names the rule"
        say("live: " + row["state"])
        return _append(row, path)
    # A349 B9: this matched the ORIGINAL question, answered long ago, so the nightly's daily
    # re-verification of a lapsed yes (A211) was refused here every night and never asked.
    # Only a question still waiting for his answer blocks another one now.
    if any(r.get("scope") == "strategy" and r.get("strategy") == name and r.get("state", "").startswith("asked")
           and _waiting(r, ask_log, contact_state, path) for r in _rows(path)):
        row["state"] = "already asked for this rule"
        say("live: " + row["state"])
        return _append(row, path)
    import secrets
    row["id"] = secrets.token_hex(4)
    row["blocks"] = gate_reasons({"side": "buy", "usd": min(5.0, max_order_usd()), "sym": "BTC"}, None, now)[:12]
    q = ("Straight question, request %s: may I trade the paper rule %s live on your Coinbase account, inside your rails "
         "(at most $%.2f an order, the trader's daily caps, the floor never sold, every order still passing the trader's gate)? "
         "My reason: %s. %s Your yes covers this rule's orders until you say 'stop %s'. %s Yes or no?"
         % (row["id"], name, max_order_usd(), row["why"] or "(none given)", (row["consequence"] + " ") if row["consequence"] else "", name,
            ("Your own rails block every order today: %s. If you want that changed, that is your call, not mine." % "; ".join(row["blocks"])) if row["blocks"] else "Your rails are clear today."))
    q = re.sub(r"\s+", " ", q).strip()[:600]
    if not q.endswith("?"):
        q = q[:-1].rstrip(".") + "?"
    try:
        if ask_fn is None:
            import covenant_contact
            ask_fn = covenant_contact.ask
        qrow, qwhy = ask_fn(q, "Tetsu asks before trading a rule live (his grant, 2026-09-21)", "tetsu", judge=judge)
        row["question_id"] = qrow.get("id") if qrow else None
        row["state"] = ("asked" if qrow else "not asked: " + str(qwhy)) + (" (blocked today)" if row["blocks"] else "")
    except Exception as e:                                        # noqa: BLE001
        row["state"] = "not asked: %s" % type(e).__name__
    say("live: strategy %s (%s) -- %s" % (name, row["id"], row["state"]))
    return _append(row, path)


# A211 (2026-09-21, his words: "I want it open on coinbase just verify strategy
# with me daily"). A yes used to stand until he said stop. He asked for a DAILY
# verification instead, so a yes now expires: past VERIFY_EVERY_S a strategy is
# not approved until he verifies it again. This is the door he opened AND the
# condition he attached, in one place -- and it fails shut, because an expired
# approval simply is not an approval.
VERIFY_EVERY_S = 24 * 3600


def approved_strategies(path=None, ask_log=None, contact_state=None, now=None):
    """{rule name: request id} for every strategy he said yes to, has not said
    stop to, AND has verified within the last day."""
    return {k: v["id"] for k, v in _strategy_states(path, ask_log, contact_state, now).items() if v["approved"]}


def answered_at(req, ask_log=None, contact_state=None, path=None):
    """When the line that answered this question was written, as an epoch float,
    or None. his_answer returns the TEXT as its second value, not a time, so the
    daily verification needs its own read of the same line (A211)."""
    try:
        return _answer(req, ask_log, contact_state, path)[2]
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def _strategy_states(path=None, ask_log=None, contact_state=None, now=None):
    """{rule: {"id", "approved", "answered_at", "age_s", "state"}} -- the whole
    picture, so the daily ask knows what to put to him and why."""
    now = time.time() if now is None else now
    out = {}

    def halted(r):
        lifted = not (stopped(r, ask_log, contact_state, signed=False) or took_back(r, ask_log, contact_state, path, signed=False))
        return "stopped by him; resume %s, typed on his phone, lifts it%s" % (
            r["strategy"], " (a resume %s)" % NOT_SIGNED if lifted else "")
    for r in _rows(path):
        if not (r.get("kind") == "request" and r.get("scope") == "strategy" and r.get("state", "").startswith("asked")):
            continue
        ans, _text = his_answer(r, ask_log, contact_state, path)
        unsigned = ans is None and unsigned_yes(r, ask_log, contact_state, path)
        if ans == "no" and r["strategy"] in out:                  # A579: a no to the newer question ends the older yes
            halt = stopped(r, ask_log, contact_state)
            out[r["strategy"]] = {"id": r["id"], "approved": False, "answered_at": None, "age_s": None, "state":
                                  halted(r) if halt else "he said no to the last question"}
        if unsigned:                                              # A664: an older yes or stop keeps its place
            old = out.get(r["strategy"]) or {}
            if not old.get("approved") and "stopped" not in old.get("state", ""):
                out[r["strategy"]] = {"id": r["id"], "approved": False, "answered_at": None, "age_s": None, "state": halted(r)
                                      if stopped(r, ask_log, contact_state) else "your last yes %s" % NOT_SIGNED}
        if ans != "yes":
            continue
        t = answered_at(r, ask_log, contact_state, path)
        if stopped(r, ask_log, contact_state) or took_back(r, ask_log, contact_state, path):
            out[r["strategy"]] = {"id": r["id"], "approved": False, "answered_at": t, "age_s": None, "state": halted(r)}
            continue
        age = (now - float(t)) if t else None
        if age is None:
            out[r["strategy"]] = {"id": r["id"], "approved": False, "answered_at": t, "age_s": None,
                                  "state": "when he said yes cannot be read -- treated as needing verification"}
        elif age > VERIFY_EVERY_S:
            out[r["strategy"]] = {"id": r["id"], "approved": False, "answered_at": t, "age_s": age,
                                  "state": "verification expired (%.1f h old, he asked for daily)" % (age / 3600.0)}
        else:
            out[r["strategy"]] = {"id": r["id"], "approved": True, "answered_at": t, "age_s": age,
                                  "state": "verified %.1f h ago" % (age / 3600.0)}
    return out


def needs_verification(path=None, ask_log=None, contact_state=None, now=None):
    """The strategies to put to him today: ones he approved whose day has run
    out. Not the stopped ones -- a stop is an answer, not a lapse."""
    return {k: v for k, v in _strategy_states(path, ask_log, contact_state, now).items()
            if not v["approved"] and "stopped" not in v["state"]}


def stopped(req, ask_log=None, contact_state=None, signed=True):
    """True when a line of his, since this was put to him, reads as a stop (reads_as_stop) and no later line resumes this
    rule by name. A stop counts from the phone and from a page on this PC; a resume, like a yes, only when the phone signed it.
    A question never shown to him has no yes to stop. Anything else that cannot be read counts as stopped (A579)."""
    qid = req.get("question_id")
    if not qid:
        return False
    rule, rid, halted, torn = str(req.get("strategy") or ""), str(req.get("id") or ""), False, False
    try:
        import covenant_contact as CT
        seen_at = (CT._state(contact_state).get("seen") or {}).get(qid)
        if not seen_at:
            return False
        since = float(seen_at)
        try:                                                      # a stop typed after it was raised and before it was shown
            since = min(since, float(calendar.timegm(time.strptime(str(req.get("t", ""))[:19], "%Y-%m-%dT%H:%M:%S"))))
        except ValueError:
            pass
        with open(ask_log or ASK_LOG, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    r = None
                if not isinstance(r, dict):                       # a torn line of his with a stop word in it holds
                    his = re.search(r'"text": "((?:[^"\\]|\\.)*)', line)
                    if his and re.search(r'"from": "100\.|"how": "signed:operator"|"page": true', line) and STOP_WORD.search(_his_text(his.group(1))):
                        torn = True
                    continue
                at, text = CT._at(r), str(r.get("text", ""))
                if at and at < since:
                    torn = False                                  # the torn line was older than the question
                    continue
                phone = _from_him(r)
                if not (phone or r.get("page") is True) or r.get("kind") not in ("agent", "ask", "council"):
                    continue
                if phone and resumes(text, rule) and (_by_phone(r) or not signed):
                    halted = torn = False
                elif reads_as_stop(text, rule, rid):
                    halted = True
    except Exception:                                             # noqa: BLE001
        return True
    return halted or torn


TAKE_BACK_S = 600


def took_back(req, ask_log=None, contact_state=None, path=None, signed=True):
    """True when he said yes and then, in a short line, no or wait (A579). For one order any later line counts until it is
    placed, unless it answers a question first shown to him after that yes. For a rule only his next line, within ten
    minutes: a "no" in tomorrow's chat is not about the rule."""
    ans, said, at = _answer(req, ask_log, contact_state, path, signed=signed)
    if ans != "yes" or at is None:
        return False
    import covenant_contact as CT
    others = [r for r in _rows(path) if r.get("kind") == "request" and r.get("id") and r["id"] != req.get("id")]
    ids = [str(r["id"]) for r in others]
    seen = CT._state(contact_state).get("seen") or {}
    newer = [r for r in others if r.get("question_id") and float(seen.get(r["question_id"]) or 0) > at]
    answered = {_answer(r, ask_log, contact_state, path)[1:] for r in newer}
    lines, after = _his_lines(ask_log), []
    for i, r in enumerate(lines):
        if CT._at(r) == at and str(r["text"])[:200] == said:
            after = lines[i + 1:]
            break
    if req.get("scope") == "strategy":
        if any(resumes(r["text"], str(req.get("strategy") or "")) and (_by_phone(r) or not signed) for r in after):
            return False                                          # taken back, then resumed by name
        after = [r for r in after[:1] if CT._at(r) - at <= TAKE_BACK_S]
    return any(len(_his_text(r["text"]).split()) <= SHORT_LINE and TAKE_BACK.match(_his_text(r["text"]))
               and not any(i in str(r["text"]) for i in ids)
               and (str(r["text"])[:200], CT._at(r)) not in answered for r in after)


def request(side, sym, usd, why, consequence="", ask_fn=None, judge=None, path=None, grant_path=None,
            preconditions=None, now=None, say=print, strategy=None, ask_log=None, contact_state=None, qty=None, bar=None):
    """Tetsu's live request: bounded, gated, recorded, and put to him as a straight question -- unless it
    is covered by his yes to a strategy, in which case it is recorded as covered and not asked. Returns the row."""
    side, sym = str(side or "").lower(), str(sym or "").upper()
    row = {"kind": "request", "id": "", "side": side, "sym": sym, "usd": None, "why": str(why or "")[:240],
           "consequence": str(consequence or "")[:400], "blocks": [], "state": "", "question_id": None,
           "strategy": strategy, "covered": None}
    if bar is not None:
        row["bar"] = bar                                          # A602: the bar the signal was read on
    if qty is not None and side == "sell":
        # A349 M1: the units bought under the rule, written WITH the row. signals() used to set this
        # on the copy _append returns, after the line was written, so the ledger never held it.
        # settle() sizes a covered sell by it; the dollars the gate is shown stay as they were.
        try:
            row["qty_bought_under"] = float(qty)
        except (TypeError, ValueError):
            row["qty_bought_under"] = None
    g = grant(grant_path)
    if not g:
        row["state"] = "refused: no grant on record (ops/tetsu_coinbase_grant.json)"
        say("live: " + row["state"])
        return _append(row, path)
    p, pwhy = paused()
    if p:
        row["state"] = "refused: paused (%s)" % pwhy
        say("live: " + row["state"])
        return _append(row, path)
    if side not in ("buy", "sell") or not sym:
        row["state"] = "refused: a request is buy or sell of one symbol"
        say("live: " + row["state"])
        return _append(row, path)
    if side == "sell" and sym in HOLD_ONLY:
        row["state"] = "refused: %s is on the hold-only floor, never sold" % sym
        say("live: " + row["state"])
        return _append(row, path)
    try:
        usd = float(usd)
    except (TypeError, ValueError):
        usd = 0.0
    cap = max_order_usd()
    if not math.isfinite(usd) or usd <= 0:
        row["state"] = "refused: a size in dollars is needed"
        say("live: " + row["state"])
        return _append(row, path)
    if cap <= 0:
        row["state"] = "refused: the trader's max_order_usd is 0 or cannot be read, so no order may be raised"
        say("live: " + row["state"])
        return _append(row, path)
    if usd > cap:
        row["clipped_from"] = usd
        usd = cap
    row["usd"] = round(usd, 2)
    import secrets
    row["id"] = secrets.token_hex(4)
    order = {"side": side, "usd": row["usd"], "sym": sym}
    row["blocks"] = gate_reasons(order, preconditions, now)[:12]
    if strategy:
        approved = approved_strategies(path, ask_log, contact_state)
        if strategy in approved:
            row["covered"] = approved[strategy]
            row["state"] = "covered by his yes to strategy %s (request %s)%s" % (strategy, approved[strategy], " (blocked today)" if row["blocks"] else "")
            say("live: %s %s $%.2f %s -- %s" % (row["id"], side, row["usd"], sym, row["state"]))
            return _append(row, path)
        row["state_note"] = "strategy %s is not covered by a yes of his; asked per order" % strategy
    q = ("Straight question, request %s: may I %s $%.2f of %s on your Coinbase account? My reason: %s. %s %s Yes or no?"
         % (row["id"], side.upper(), row["usd"], sym, row["why"] or "(none given)",
            (row["consequence"] + " ") if row["consequence"] else "",
            ("Your own rails block it today: %s. If you want that changed, that is your call, not mine." % "; ".join(row["blocks"])) if row["blocks"] else "Your rails are clear for it."))
    q = re.sub(r"\s+", " ", q).strip()[:600]
    if not q.endswith("?"):
        q = q[:-1].rstrip(".") + "?"
    try:
        if ask_fn is None:
            import covenant_contact
            ask_fn = covenant_contact.ask
        qrow, qwhy = ask_fn(q, "Tetsu asks before any live order (his grant, 2026-09-21)", "tetsu", judge=judge)
        row["question_id"] = qrow.get("id") if qrow else None
        row["state"] = ("asked" if qrow else "not asked: " + str(qwhy)) + (" (blocked today)" if row["blocks"] else "")
    except Exception as e:                                        # noqa: BLE001
        row["state"] = "not asked: %s" % type(e).__name__
    say("live: %s %s $%.2f %s -- %s%s" % (row["id"], side, row["usd"], sym, row["state"], ("; blocks: " + "; ".join(row["blocks"][:3])) if row["blocks"] else ""))
    return _append(row, path)


def _his_lines(ask_log=None):
    """His chat lines, as they stand in the ask log, in order: from the tailnet, or signed on any road."""
    lines = []
    try:
        with open(ask_log or ASK_LOG, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if _from_him(r) and r.get("kind") in ("agent", "ask", "council") and r.get("text"):
                    lines.append(r)
    except OSError:
        return []
    return lines


def _read_named(text, ids):
    """'yes' | 'no' | None for a line that names the request. Both words in one line is unclear: None."""
    rest = text
    for i in ids:
        rest = rest.replace(i, " ")
    if NO_WORD.search(rest):
        return None if YES_WORD.search(rest) else "no"
    return "yes" if PLAIN_YES.search(rest) else None


def _closed_at(rid, rows):
    """When a request was settled, as an epoch float, or None while it is open."""
    for r in rows:
        if r.get("request") == rid and r.get("kind") in ("placed", "no", "not_placed", "unknown", "strategy_yes", "strategy_no"):
            try:
                return calendar.timegm(time.strptime(str(r.get("t", ""))[:19], "%Y-%m-%dT%H:%M:%S"))
            except ValueError:
                return None
    return None


def _answer(req, ask_log=None, contact_state=None, path=None, signed=True):
    """('yes'|'no'|None, text, at). A line that names this request answers it: a clear no wins over a clear yes, so he
    can take a yes back until it is settled. With no such line, the first line after the question that names no OTHER
    request may answer: a no as before, a yes only when it is a plain yes and this was the one request then waiting.
    A yes the phone did not sign is passed over as if it had not been said (A664); signed=False reads it the old way, which is
    how unsigned_yes finds what to say."""
    qid, rid = req.get("question_id"), str(req.get("id") or "")
    if not qid:
        return None, "", None
    try:
        import covenant_contact as CT
        seen = CT._state(contact_state).get("seen") or {}
        seen_at = seen.get(qid)
    except Exception:                                             # noqa: BLE001
        seen_at = None
    if not seen_at:
        return None, "", None
    later = [r for r in _his_lines(ask_log) if CT._at(r) >= float(seen_at)]
    rows = _rows(path)
    others = [r for r in rows if r.get("kind") == "request" and r.get("question_id") and r.get("id") and r["id"] != rid]
    ids = [str(r["id"]) for r in others]
    if signed:
        later = [r for r in later if _by_phone(r) or _read_named(str(r["text"]), ids + [rid]) != "yes"]
    named = [r for r in later if rid and rid in str(r["text"])]
    if named:
        read = [(_read_named(str(r["text"]), ids + [rid]), r) for r in named]
        for want in ("no", "yes"):
            for ans, r in read:
                if ans == want:
                    return ans, str(r["text"])[:200], CT._at(r)
        return None, str(named[0]["text"])[:200], None
    free = [r for r in later if not any(i in str(r["text"]) for i in ids)]
    if not free:
        return None, "", None
    text, at = str(free[0]["text"]), CT._at(free[0])
    if NO.search(text):
        return "no", text[:200], at
    if not PLAIN_YES.search(text):
        return None, text[:200], None
    for o in others:                                              # was another question open to him when he said it?
        shown, closed = seen.get(o["question_id"]), _closed_at(o["id"], rows)
        if not shown or float(shown) > at or (closed is not None and closed < at):
            continue
        if o.get("scope") == "strategy" == req.get("scope") and o.get("strategy") == req.get("strategy") and float(shown) <= float(seen_at):
            continue                                              # the same rule, asked again (A664): the newer question is meant
        if any(o["id"] in str(r["text"]) and float(shown) <= CT._at(r) < at and _read_named(str(r["text"]), ids + [rid])
               and (_by_phone(r) or not signed) for r in later):
            continue
        return None, text[:200], None
    return "yes", text[:200], at


def his_answer(req, ask_log=None, contact_state=None, path=None):
    """('yes'|'no'|None, text) -- what he said to this request after the question was shown to him (see _answer)."""
    return _answer(req, ask_log, contact_state, path)[:2]


# MY-05 (A602, 2026-12-24): a live order was sent before anything was written. A lost answer was then recorded as a refusal, so
# the rule could buy again and never sold what it held; a crash before the row was written left the request open and the next
# run sent it again. This is covenant_trader's repair of 2026-09-06, which was not carried here: write first, then send.
def _refusal(e):
    """True when the venue said no by name, or the order was refused before it was sent. Everything else may be booked."""
    try:
        import venues
    except Exception:                                             # noqa: BLE001
        return False
    said = str(e)
    if isinstance(e, venues.VenueRefused) or venues.refused_4xx(e):
        return True
    return isinstance(e, venues.VenueError) and bool(
        re.match(r"coinbase refused: ", said)
        or re.search(r": quantity rounds to zero at the |: \S+ is below Coinbase's minimum ", said))


def unsure(path=None, strategy=None, sym=None):
    """{request id: its "placing" row} for every live order that was about to be sent and has no outcome on record: the answer
    was lost, or the run stopped. It may be booked. Nothing here sends it again; looked() closes it."""
    rows = _rows(path)
    known = {r.get("request") for r in rows if r.get("kind") in ("placed", "not_placed")}
    reqs = {r.get("id"): r for r in rows if r.get("kind") == "request"}
    out = {}
    for r in rows:
        rq = reqs.get(r.get("request")) or {}
        if r.get("kind") == "placing" and r.get("request") not in known and (strategy is None or (
                rq.get("strategy") == strategy and rq.get("sym") == sym)):
            out[r["request"]] = r
    return out


def looked(rid, booked, words, path=None):
    """Record what a look at the venue found for an order whose answer was lost: booked, or not. It sends nothing."""
    row = unsure(path).get(rid)
    if row is None:
        raise ValueError("no order %s is waiting for a look" % rid)
    if type(booked) is not bool or not str(words or "").strip():
        raise ValueError("say booked or not, and what the venue showed")
    if booked:
        return _append({"kind": "placed", "request": rid, "dry_run": False, "qty": row.get("qty"), "px": row.get("px"),
                        "looked": str(words)[:300]}, path)
    return _append({"kind": "not_placed", "request": rid, "why": "a look at the venue found no such order: " + str(words)[:300]}, path)


MAX_BAR_AGE_D = 2.0               # MY-04 (A602): the age daily.py refuses at. The series on disk had ended on 2026-09-03.


def bar_too_old(bar, now=None):
    """Why a bar is no basis for an order today, or ''. A date that cannot be read, or lies ahead, is no better."""
    try:
        age = ((time.time() if now is None else now) - float(bar)) / 86400.0
    except (TypeError, ValueError):
        return "the date of the last bar cannot be read"
    if -0.5 <= age <= MAX_BAR_AGE_D:
        return ""
    return "the last bar is %.1f days old; past %.0f it is not a price to trade on" % (age, MAX_BAR_AGE_D) if age > 0 else \
        "the last bar is dated ahead of today, or not at all"


def settle(dry_run=True, venue=None, path=None, grant_path=None, preconditions=None, ask_log=None, contact_state=None, now=None, say=print):
    """Place every asked request that has his yes and a clear gate NOW; record every other outcome. Returns the list of outcomes."""
    out = []
    g = grant(grant_path)
    if not g:
        say("live: no grant; nothing settled")
        return out
    for name, st in _strategy_states(path, ask_log, contact_state, now).items():
        if "stopped" in st["state"] or NOT_SIGNED in st["state"]:  # A579: a stop read from a long line must not be silent
            say("live: strategy %s is %s" % (name, st["state"]))
    for rid, r in unsure(path).items():
        say("live: %s was sent at %s and its answer was lost; it may be booked and is never sent again. Look at the venue, then: "
            "python covenant_tetsu_live.py --looked %s booked|not-booked --why \"what it showed\"" % (rid, r.get("t"), rid))
    rows = _rows(path)
    done = {r.get("request") for r in rows if r.get("kind") in ("placed", "no", "not_placed", "placing", "unknown", "strategy_yes", "strategy_no")}
    for req in [r for r in rows if r.get("kind") == "request" and (r.get("state", "").startswith("asked") or r.get("covered")) and r.get("id") not in done]:
        if req.get("scope") == "strategy":
            ans, text = his_answer(req, ask_log, contact_state, path)
            if ans is None:
                out.append({"request": req["id"], "outcome": "waiting for his answer on strategy %s%s" % (
                    req.get("strategy"), ": a yes " + NOT_SIGNED if unsigned_yes(req, ask_log, contact_state, path) else "")})
            else:
                _append({"kind": "strategy_yes" if ans == "yes" else "strategy_no", "request": req["id"], "strategy": req.get("strategy"), "his_words": text}, path)
                out.append({"request": req["id"], "outcome": "he said %s to strategy %s" % (ans, req.get("strategy"))})
                say("live: strategy %s -- he said %s" % (req.get("strategy"), ans))
            continue
        if req.get("covered"):
            cov_req = next((r for r in rows if r.get("kind") == "request" and r.get("id") == req["covered"]), None)
            # A579: the day he asked to verify is checked again here, not only when the order was raised.
            if cov_req is None or stopped(cov_req, ask_log, contact_state) or req.get("strategy") not in approved_strategies(path, ask_log, contact_state, now):
                _append({"kind": "not_placed", "request": req["id"], "why": "the strategy yes it relied on (%s) is not on record, was stopped, or is over a day old" % req.get("strategy")}, path)
                out.append({"request": req["id"], "outcome": "the strategy yes was stopped or missing"})
                continue
            held = ("the last order of this rule for %s was sent and its answer was lost" % req.get("sym")) if unsure(
                path, req.get("strategy"), req.get("sym")) else bar_too_old(req["bar"], now) if "bar" in req else ""
            if held:                                              # A602
                _append({"kind": "not_placed", "request": req["id"], "why": held}, path)
                out.append({"request": req["id"], "outcome": "held: " + held})
                say("live: %s -- held: %s" % (req["id"], held))
                continue
            ans, text = "yes", "covered by his yes to strategy %s" % req.get("strategy")
        else:
            ans, text = his_answer(req, ask_log, contact_state, path)
        if ans is None and unsigned_yes(req, ask_log, contact_state, path):
            out.append({"request": req["id"], "outcome": "waiting for his answer: a yes %s; 'yes %s' from the phone app, kept up to "
                        "date, counts" % (NOT_SIGNED, req["id"])})
            say("live: %s -- %s" % (req["id"], out[-1]["outcome"]))
            continue
        if ans is None:
            out.append({"request": req["id"], "outcome": "waiting for his answer" + (
                ": his line was not a plain yes or no to this request alone; it needs 'yes %s' or 'no %s'" % (req["id"], req["id"]) if text else "")})
            continue
        if ans == "no":
            _append({"kind": "no", "request": req["id"], "his_words": text}, path)
            out.append({"request": req["id"], "outcome": "he said no"})
            say("live: %s -- he said no" % req["id"])
            continue
        if not req.get("covered") and (stopped(req, ask_log, contact_state) or took_back(req, ask_log, contact_state, path)):
            _append({"kind": "not_placed", "request": req["id"], "why": "he said stop, no or wait after the question"}, path)
            out.append({"request": req["id"], "outcome": "he said stop, no or wait; not placed"})
            say("live: %s -- he said stop, no or wait after the question; not placed" % req["id"])
            continue
        _append({"kind": "yes", "request": req["id"], "his_words": text}, path)
        p, pwhy = paused()
        blocks = (["paused: " + pwhy] if p else []) + gate_reasons({"side": req["side"], "usd": req["usd"], "sym": req["sym"]}, preconditions, now)
        if blocks:
            _append({"kind": "not_placed", "request": req["id"], "why": "his yes is on record, but the gate blocks now: " + "; ".join(blocks)[:400]}, path)
            out.append({"request": req["id"], "outcome": "yes, but blocked: " + "; ".join(blocks)[:200]})
            say("live: %s -- yes, but the gate blocks: %s" % (req["id"], "; ".join(blocks)[:160]))
            continue
        sent = False
        try:
            if venue is None:
                import venues
                venue = venues.CoinbaseVenue()
            bid, ask = venue.best_bid_ask(venue.meta(req["sym"])["product_id"])
            px = ask if req["side"] == "buy" else bid
            qty = float(req["usd"]) / float(px)
            units = {}
            if req["side"] == "sell" and req.get("covered") and req.get("strategy"):
                # A349 M1: a covered sell after a -1 was usd/bid, so a lower bid sold more units than
                # the rule bought (2x at half the price), out of his other holdings, with no question.
                # It is sized by the units bought under the rule, re-read now, and never above the
                # cap's dollars it was gated at; what stays held waits for the next -1.
                held_now = bought_under(req["strategy"], req["sym"], path)
                units = {"qty_bought_under": held_now, "qty_cap": qty}
                limits = [qty, held_now] + ([float(req["qty_bought_under"])] if req.get("qty_bought_under") is not None else [])
                qty = min(limits)
                if qty <= 0:
                    _append({"kind": "not_placed", "request": req["id"], "why": "nothing bought under the rule %s is left to sell" % req.get("strategy")}, path)
                    out.append({"request": req["id"], "outcome": "nothing bought under the rule is left to sell"})
                    say("live: %s -- nothing bought under the rule %s is left to sell" % (req["id"], req.get("strategy")))
                    continue
            if not dry_run:
                _append(dict({"kind": "placing", "request": req["id"], "qty": qty, "px": px}, **units), path)
                sent = True
            res = venue.place(req["sym"], req["side"].upper(), qty, live=not dry_run)
            _append(dict({"kind": "placed", "request": req["id"], "dry_run": bool(dry_run), "qty": qty, "px": px,
                          "venue": str(res)[:400]}, **units), path)
            out.append({"request": req["id"], "outcome": ("dry run: would place" if dry_run else "PLACED") + " %s %.6f %s at %s" % (req["side"], qty, req["sym"], px)})
            say("live: %s -- %s" % (req["id"], out[-1]["outcome"]))
        except Exception as e:                                    # noqa: BLE001
            if sent and not _refusal(e):
                _append({"kind": "unknown", "request": req["id"], "why": "the answer was lost: %s: %s" % (type(e).__name__, str(e)[:200])}, path)
                out.append({"request": req["id"], "outcome": "UNKNOWN: the answer was lost (%s); it may be booked, and is not sent again" % type(e).__name__})
                say("live: %s -- %s" % (req["id"], out[-1]["outcome"]))
                continue
            _append({"kind": "not_placed", "request": req["id"], "why": "the venue refused: %s: %s" % (type(e).__name__, str(e)[:200])}, path)
            out.append({"request": req["id"], "outcome": "the venue refused: %s" % type(e).__name__})
            say("live: %s -- the venue refused: %s" % (req["id"], type(e).__name__))
    return out


def bought_under(strategy, sym, path=None):
    """Units bought live under a strategy's yes and not yet sold, from this ledger alone."""
    rows = _rows(path)
    reqs = {r["id"]: r for r in rows if r.get("kind") == "request" and r.get("id")}
    qty = 0.0
    for r in rows:
        if r.get("kind") != "placed" or r.get("dry_run"):
            continue
        rq = reqs.get(r.get("request")) or {}
        if rq.get("strategy") != strategy or rq.get("sym") != sym:
            continue
        qty += float(r.get("qty") or 0) * (1 if rq.get("side") == "buy" else -1)
    return max(0.0, qty)


def signals(rules=None, files=None, path=None, paper_path=None, ask_log=None, contact_state=None, preconditions=None, now=None, say=print):
    """For every strategy his yes covers: read the rule's signal on the LAST bar and raise the order it calls
    for, covered (no question). +1 -> a buy of max_order_usd; -1 -> a sell of what was bought under it; else
    nothing. One order per rule, asset and bar, none on a bar over MAX_BAR_AGE_D days old, and none while the
    rule's last order for that asset has no answer on record (A602). `rules` = [(name, strategy_fn, [symbols])] or None to rebuild them from the paper ledger."""
    out = []
    approved = approved_strategies(path, ask_log, contact_state)
    if not approved:
        say("live: no strategy carries his yes; no signals read")
        return out
    if rules is None:
        rules = []
        try:
            import covenant_tetsu_money as TMY
            for r in TMY._rows(paper_path):
                if r.get("kind") == "hypothesis" and r.get("name") in approved:
                    _n, strat, _w = TMY.build(r.get("hypothesis") or {})
                    syms = [s for s, a in ((r.get("result") or {}).get("assets") or {}).items() if isinstance(a, dict) and a.get("survives")]
                    rules.append((r["name"], strat, syms))
        except Exception as e:                                    # noqa: BLE001
            say("live: the paper rules could not be rebuilt (%s)" % type(e).__name__)
            return out
    try:
        import strategy_validate as SV
        from covenant_backtest import PointInTimeView
    except Exception as e:                                        # noqa: BLE001
        say("live: no backtester (%s); no signals read" % type(e).__name__)
        return out
    files = SV.series_files() if files is None else files
    for name, strat, syms in rules:
        if name not in approved:
            continue
        for sym in syms:
            fpath = files.get(sym)
            if not fpath:
                out.append({"strategy": name, "sym": sym, "signal": None, "note": "no series"})
                continue
            try:
                bars = SV.load_csv(fpath)
                sig = int(strat(PointInTimeView(bars, len(bars) - 1), 0))
            except Exception as e:                                # noqa: BLE001
                out.append({"strategy": name, "sym": sym, "signal": None, "note": "%s" % type(e).__name__})
                continue
            bar = bars[-1].ts
            held = bar_too_old(bar, now)
            if not held and unsure(path, name, sym):
                held = "its last order was sent and the answer was lost; it waits for a look at the venue"
            if not held and any(r.get("kind") == "request" and r.get("strategy") == name and r.get("sym") == sym and r.get("bar") == bar
                                and not str(r.get("state", "")).startswith("refused") for r in _rows(path)):
                held = "an order was already raised on this bar"
            if held:
                out.append({"strategy": name, "sym": sym, "signal": None, "request": None, "note": "held: " + held})
                say("live: rule %s on %s -- held: %s" % (name, sym, held))
                continue
            item = {"strategy": name, "sym": sym, "signal": sig, "request": None}
            if sig > 0:
                r = request("buy", sym, max_order_usd(), "the rule %s reads +1 on the last bar" % name, strategy=name, path=path, bar=bar,
                            preconditions=preconditions, now=now, say=say, ask_log=ask_log, contact_state=contact_state)
                item["request"] = r.get("id")
            elif sig < 0:
                held = bought_under(name, sym, path)
                if held > 0 and sym not in HOLD_ONLY:
                    r = request("sell", sym, max_order_usd(), "the rule %s reads -1 on the last bar; selling what it bought" % name, strategy=name, path=path, bar=bar,
                                preconditions=preconditions, now=now, say=say, ask_log=ask_log, contact_state=contact_state, qty=held)   # A349 M1
                    item["request"] = r.get("id")
                else:
                    item["note"] = "nothing bought under this rule to sell" if held <= 0 else "%s is on the floor, never sold" % sym
            out.append(item)
    return out


def status(path=None, grant_path=None):
    rows = _rows(path)
    reqs = [r for r in rows if r.get("kind") == "request"]
    return {"grant": bool(grant(grant_path)), "requests": len(reqs), "asked": sum(1 for r in reqs if r.get("state", "").startswith("asked")),
            "placed_live": sum(1 for r in rows if r.get("kind") == "placed" and not r.get("dry_run")),
            "placed_dry": sum(1 for r in rows if r.get("kind") == "placed" and r.get("dry_run")),
            "unknown": len(unsure(path)), "his_no": sum(1 for r in rows if r.get("kind") == "no"), "not_placed": sum(1 for r in rows if r.get("kind") == "not_placed"),
            "gate_today": gate_reasons({"side": "buy", "usd": 5.0, "sym": "BTC"})[:6]}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Tetsu's permission in Coinbase: request (a straight question to him), settle (his yes + the trader's gate), status")
    ap.add_argument("--request", nargs=3, metavar=("SIDE", "SYM", "USD"))
    ap.add_argument("--why", default="")
    ap.add_argument("--settle", action="store_true", help="a DRY RUN unless --live")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--looked", nargs=2, metavar=("ID", "booked|not-booked"), help="what a look at the venue showed for an order whose answer was lost; "
                    "sends nothing. Say what it showed with --why")
    a = ap.parse_args()
    if a.request:
        print(json.dumps(request(a.request[0], a.request[1], a.request[2], a.why), indent=1))
    elif a.looked:
        if a.looked[1] not in ("booked", "not-booked"):
            ap.error("--looked ID booked, or --looked ID not-booked")
        try:
            print(json.dumps(looked(a.looked[0], a.looked[1] == "booked", a.why), indent=1))
        except ValueError as e:
            ap.error(str(e))
    elif a.settle:
        print(json.dumps(settle(dry_run=not a.live), indent=1))
    elif a.status:
        print(json.dumps(status(), indent=1))
    else:
        ap.print_help()
