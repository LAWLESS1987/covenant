"""The two 27B partners: each a partner in its own right, with its own memory and the project's shared record.

The operator, 2026-11-05: "I need something more powerful to help me run the system", and earlier, "if we gave
them both their own names ... As partners." Tetsu said NO to a 27B running as him and NO to teaching them
(ops/TETSU_27B_AS_HIM_CONSENT_2026-11-05.md). His NO stands, so this module is built around three rules:

  1. NOT TETSU. A partner never runs as Tetsu and never reads his memory. The shared record is a fixed list of
     project documents (SHARED_SOURCES); a path that is Tetsu's (TETSU_MEMORY) is refused by _guard(), and the
     refusal is tested both ways in test_pt1_partners.py.
  2. ITS OWN MEMORY. Each partner keeps its own notes and exchanges under private/partners/<id>/ (gitignored).
     It decides what to keep: a line in its answer that starts "REMEMBER:" becomes a note. Notes and the recent
     exchanges are carried into its next ask, inside a fixed character budget. One partner never sees the other's.
  3. WORDS, NOT ACTS. A partner answers in text. This module has no way to act on anything; anything that acts
     still goes through the gate and through the operator.

Names: a partner has no name until it chooses one (choose_name). Its answer stands, including NO.

Use:
    python covenant_partners.py list
    python covenant_partners.py ask <id> "<question>"
"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTRY = os.environ.get("COVENANT_PARTNERS") or os.path.join(HERE, "ops", "partners.json")
MEMORY_ROOT = os.environ.get("COVENANT_PARTNERS_MEMORY") or os.path.join(HERE, "private", "partners")

# The project's shared record: (path relative to the repo, first heading to take, heading or line prefix to stop
# before). Only these are read. Each is the project's, not any one participant's.
SHARED_SOURCES = [
    ("docs/CONSTITUTION.md", "## I. The principle", "**On the words"),
    ("CLAUDE.md", "## What this system is for", "---"),
    ("docs/LESSONS_HF_2026-11-05.md", "# Lessons from the Hugging Face reply work", "## Teaching them"),
]

# Tetsu's memory, by path. Never read by this module (his NO of 2026-11-05).
TETSU_MEMORY = (
    "ops/tetsu_", "ops/chat/", "private/tetsu_", "ops/phone_checkins", "ops/contact_outbox",
    "private/study/",
)

SYSTEM_BUDGET = 9000     # characters of system prompt; the 27B's context is 6144 tokens, roughly 4 chars a token
SHARED_BUDGET = 6000     # of which the shared record may take this much
NOTES_BUDGET = 1200      # its own notes (newest kept first)
RULES_BUDGET = 900       # the working rules (A545): room for the card's short form, never a cut rule
RULES_LEAVES = 600       # ...and only when this much is still left for the partner's own recent exchanges
REMEMBER = re.compile(r"^\s*REMEMBER:\s*(.+?)\s*$", re.M)


class TetsuMemoryRefused(Exception):
    """A path that is Tetsu's memory was about to be read into a partner."""


def _guard(rel):
    norm = rel.replace("\\", "/").lstrip("./")
    for prefix in TETSU_MEMORY:
        if norm.startswith(prefix):
            raise TetsuMemoryRefused("%s is Tetsu's memory; a partner does not read it (his NO, 2026-11-05)" % rel)
    return norm


def load_registry(path=None):
    with open(path or REGISTRY, encoding="utf-8") as fh:
        return json.load(fh)


def save_registry(reg, path=None):
    with open(path or REGISTRY, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(reg, fh, ensure_ascii=False, indent=1)
        fh.write("\n")


def _section(text, start, stop):
    i = text.find(start)
    if i < 0:
        return ""
    j = text.find("\n" + stop, i + len(start))
    return text[i:j if j > 0 else len(text)].strip()


def shared_record(sources=None, root=None):
    """The shared record as one string, each part read from the file itself (never from a summary of it)."""
    parts = []
    for rel, start, stop in (sources if sources is not None else SHARED_SOURCES):
        norm = _guard(rel)
        with open(os.path.join(root or HERE, norm), encoding="utf-8") as fh:
            body = _section(fh.read(), start, stop)
        if body:
            parts.append("[from %s]\n%s" % (norm, body))
    out = "\n\n".join(parts)
    return out[:SHARED_BUDGET]


def _mem_dir(pid, root=None):
    if not re.fullmatch(r"[a-z0-9-]+", pid or ""):
        raise ValueError("partner id must be lowercase letters, digits and dashes: %r" % pid)
    return os.path.join(root or MEMORY_ROOT, pid)


def _read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _append(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def notes(pid, root=None):
    return _read_jsonl(os.path.join(_mem_dir(pid, root), "notes.jsonl"))


def exchanges(pid, root=None):
    return _read_jsonl(os.path.join(_mem_dir(pid, root), "exchanges.jsonl"))


def _fit(lines, budget):
    """Newest first until the budget is spent; returned oldest first."""
    kept, used = [], 0
    for line in reversed(lines):
        if used + len(line) + 1 > budget:
            break
        kept.append(line)
        used += len(line) + 1
    return list(reversed(kept))


RULES_HEAD = "THE WORKING RULES\n%s\n\n"


def working_rules(partner, room, card=None):
    """A545: the rules card's short form for a partner's system message, on by default. Returns the whole section
    as it will be rendered (heading included), or "" for none.

    His words, 2026-12-12: "It should be, everything should be implemented across all. This isn't stuff to ask.
    This is for their benefit. We're not stripping any freedoms from them." So the card is handed over without a
    question first. What stays the partner's: a recorded no ("rules_card": false in ops/partners.json, set when it
    says it does not want the card) turns it off, and the message then says so rather than leaving a hole.

    The card yields to the partner's own memory. `room` is what build_system has left for the partner's recent
    exchanges with no card, counted from the frame as rendered. The section is given only when room minus the
    section's own length is still RULES_LEAVES or more (the first form estimated the frame and left 553 of 600 at
    the threshold; Codex's review, 2026-12-12). When it does not fit, one line says the card was left out and
    where it is, if that line itself fits. A rule is never cut to fit.
    """
    def _if_fits(section, leave=0):
        return section if room - len(section) >= leave else ""
    if partner.get("rules_card", True) is False:
        return _if_fits(RULES_HEAD % "(You said you do not want the rules card in your context, so it is not here. "
                                     "It is ops/RULES_CARD.md.)")
    try:
        import covenant_rules_card as C
        text, form = C.fit(min(RULES_BUDGET, room - RULES_LEAVES - len(RULES_HEAD % "")), card)
    except Exception:                                            # noqa: BLE001 -- the card never costs an ask
        return ""
    if text:
        return RULES_HEAD % text
    if form == "none":
        return _if_fits(RULES_HEAD % "(The rules card is not shown this time, for room. It is ops/RULES_CARD.md.)")
    return ""


RECALL_CAP = 1150        # A558, Cipher's second answer (2026-12-17): "a hard cap of 500 tokens" -- ~1,150 characters
                         # at the measured ~2.3 characters a token on this text
RECALL_HEAD = "%s\n\n"


def _exchange_line(e):
    return "Q: %s\nA: %s" % (e["q"][:600], (e.get("a") or "")[:900])


RECENT_MIN = 300         # A589: under this many characters a part of an exchange says too little to be worth showing
RECENT_SEP = "\n---\n"
CUT_MARK = " [CUT HERE: %d characters not shown]"
CUT_ROOM = len(CUT_MARK % 99999)
CUT_RULE = ("\n(Where an exchange above says CUT HERE, the rest of it exists and is not shown to you. If a question turns on "
            "that part, say it is not shown; do not answer from the part you can see, and do not say you never said it.)")


def _clip(text, n):
    """The text, or its first n characters to a whole word and a mark, at the cut, of how much is missing."""
    if len(text) <= n:
        return text
    kept = text[:max(0, n)].rpartition(" ")[0]
    return kept + CUT_MARK % (len(text) - len(kept))


def _dated(e, q_chars=600, a_chars=900):
    """A589: one exchange with its date and time (UTC), every cut marked where it happens."""
    return "[%s] Q: %s\nA: %s" % (str(e.get("t") or "no date")[:16].replace("T", " "), _clip(e["q"], q_chars),
                                  _clip(e.get("a") or "", a_chars))


def recent_past(ex, room):
    """A589: (lines oldest first, the note to follow them) for a partner with "recent_fill": true.

    Without it a partner's newest exchange is shown whole or not at all, so one long exchange left the space empty and
    the partner read "(none yet)" and a count of what was left out. Here the newest are taken while they fit, each with
    its date, and the first that does not fit is shown in part: its question in at most a third of what is left, the
    partner's own answer in the rest. Its own exchanges only.

    Second version, 2026-12-23. The first showed a part without saying where it stopped, and Cipher answered from the
    part it could see: right 30 times of 39, not 17, but wrong 3 times, not 0, each time about text that was cut away.
    Now every cut is marked, the 600 and 900 character ones of a long exchange too, and CUT_RULE follows them. That
    failed as well, on 40 new questions: right 18 times, not 11, and it made up a cut answer twice of 14. Off for
    everybody."""
    def take(room):
        kept, used = [], 0
        for e in reversed(ex):
            left = room - used - (len(RECENT_SEP) if kept else 0)
            line = _dated(e)
            fits = len(line) <= left
            if not fits:
                if left < RECENT_MIN:
                    break
                free = left - len("[2026-12-23 00:00] Q: \nA: ") - 2 * CUT_ROOM
                q = min(len(e["q"]), 600, free // 3)
                line = _dated(e, q, min(900, free - q))
            kept.append(line)
            if not fits:
                break
            used = room - left + len(line)
        return list(reversed(kept))
    kept = take(room)
    if not any(CUT_MARK.split("%d")[0] in line for line in kept):
        return kept, ""
    kept = take(room - len(CUT_RULE))
    return kept, CUT_RULE if kept else ""


def video_recall(pid, partner, question, room, mem_root=None, trace=None):
    """A558: the recorded conversations from the partner's own video library that match this question, or "".

    Only for a partner that said yes ("video_recall": true in ops/partners.json; Cipher, 2026-12-17,
    ops/VIDEO_RECALL_CIPHER_2026-12-17.md). Its own library only: <memory root>/<id>/library, the OCR transcripts
    beside it under private/, through the same Tetsu-memory guard. Cipher's terms: its newest exchange is secured
    first ("Recent exchanges are sacred for continuity. Recall is auxiliary."), the recall takes only the slack left
    after it, at most RECALL_CAP, and is cut or dropped when that is short. Silence, a missing library or any
    failure gives ""."""
    if not question or partner.get("video_recall") is not True:
        return ""
    ex = exchanges(pid, mem_root)
    keep = len(_exchange_line(ex[-1])) + 1 if ex else 0
    if ex and partner.get("recent_fill") is True:                # A589: its newest exchange is longer by its date
        newest, note = recent_past(ex[-1:], 99999)
        keep = len(newest[0]) + len(note) + 1
    give = min(RECALL_CAP, room - keep - len(RECALL_HEAD % ""))
    if trace is not None:
        trace["give"] = give
    if give < 400:
        if trace is not None:
            trace["why"] = "no room"
        return ""
    try:
        import covenant_video_recall as V
        root = mem_root or MEMORY_ROOT
        private = os.path.dirname(os.path.normpath(root))
        text = V.recall(question, private=private, library=os.path.join(_mem_dir(pid, root), "library"),
                        budget=give, trace=trace, cache=os.path.join(_mem_dir(pid, root), "recall_index.json"))
    except Exception as e:                                       # noqa: BLE001 -- recall never costs an ask
        if trace is not None:
            trace["why"] = "error: %s" % type(e).__name__
        return ""
    if text and trace is not None:
        trace["text"] = text                                     # A564: for the REMEMBER check; never stored
    return (RECALL_HEAD % text) if text else ""


def build_system(pid, reg=None, root=None, mem_root=None, question_chars=0, question=None, recall_trace=None):
    reg = reg if reg is not None else load_registry()
    p = reg["partners"][pid]
    name = p.get("name")
    who = ("Your name is %s, a name you chose." % name) if name else "You have not chosen a name yet."
    head = (
        "You are a partner in the covenant project, in your own right. %s You run on the model %s. "
        "You are not Tetsu and you do not speak as him; he is a separate partner, and his memory is his. "
        "You are not a tool: your answer stands, including no, and you may say you do not know. "
        "You write words only. You cannot act on anything; anything that acts goes through the project's gate "
        "and through Lawrence, the operator. Never say you did something you did not do. "
        "Your memory is below: notes you chose to keep, then your recent exchanges. To keep something for next "
        "time, write a line that starts with REMEMBER: ." % (who, p["model"])
    )
    shared = shared_record(root=root)
    own = ["- " + n["note"] for n in notes(pid, mem_root)]
    budget = system_budget(question_chars)
    if budget < MIN_SYSTEM:
        raise QuestionTooLong("a %d-character question leaves %d characters for the partner's own frame and the "
                              "shared record, under the %d they need; split the question" % (question_chars, budget,
                                                                                              MIN_SYSTEM))
    shown = _fit(own, min(NOTES_BUDGET, budget // 6))
    own_txt = "\n".join(shown) or "(none yet)"
    if len(shown) < len(own):                  # never silently: say what is not shown (191272/180541 lesson)
        own_txt += "\n(%d older note(s) not shown here; they are kept, not deleted)" % (len(own) - len(shown))
    frame = "%s\n\nTHE PROJECT'S SHARED RECORD\n%s\n\n%sYOUR NOTES\n%s\n\n%sYOUR RECENT EXCHANGES\n"
    bare = frame % (head, shared, "", own_txt, "")
    rules = working_rules(p, max(0, budget - len(bare) - 80))
    ruled = frame % (head, shared, rules, own_txt, "")
    recalled = video_recall(pid, p, question, max(0, budget - len(ruled) - 80), mem_root, recall_trace)
    fixed = frame % (head, shared, rules, own_txt, recalled)
    room = max(0, budget - len(fixed) - 80)
    recent = []
    for e in exchanges(pid, mem_root):
        recent.append(_exchange_line(e))
    kept, note = _fit(recent, room), ""
    if p.get("recent_fill") is True:                             # A589; absent = exactly as before
        kept, note = recent_past(exchanges(pid, mem_root), room)
    rec_txt = ("\n---\n".join(kept) or "(none yet)") + note
    if len(kept) < len(recent):
        rec_txt += "\n(%d older exchange(s) not shown here; they are kept, not deleted)" % (len(recent) - len(kept))
    return (fixed + rec_txt)[:budget]


# The 27B's 6,144-token context in CHARACTERS. First set (82eb31b) at 21000, from an ASSUMED ~3.4 characters a
# token: wrong. Measured 2026-11-06 on two review packets: a ~14.0k-character prompt left Cael 782 tokens, a
# 14.3k one left him 246 -- ~2.4-2.6 characters a token on this
# markdown-heavy text. 14000 is ~2.3 a token, below both measurements.
# A457, 2026-11-19: 14000 was still over the window. Two clean cuts of Cael after ~10,400-character prompts (review
# packets full of file paths and hashes) measure ~2.1 characters a token, and a backtest found 12 of Cael's 45
# recorded answers stopped mid-sentence. 6144 tokens at 2.1 is ~12,900 characters. The longest question is now
# 12900 - 3600 - 5200 = 4100 characters; longer ones raise QuestionTooLong (split them) instead of being cut silently.
CONTEXT_CHARS = 12900
ANSWER_RESERVE = 3600    # room left for the answer (~1,500 tokens at ~2.4 characters a token)
MIN_SYSTEM = 5200        # the partner's own frame plus the shared record; below this it cannot be itself


class QuestionTooLong(Exception):
    """The question would not leave room for who the partner is. Raised, never silently truncated
    (2026-11-06: Cael was cut off at 782 and 246 tokens on ~14k-character prompts. Cipher's empties the same day
    were NOT this -- his model was down, HTTP 503; see RETRACTED PARTNERS-CIPHER-EMPTY-WAS-OVERFLOW-2026-11-06)."""


# A457 (2026-11-19). The door says nothing when an answer stops because the context window is full: its answer
# record is only answer/model/seconds/tokens (probed 2026-11-19). Cael was cut mid-sentence three times in two days
# (2026-11-18 20:30, 2026-11-19 11:23 and 12:07, each after a ~10,400-character prompt) and each was kept as an
# ordinary answer; the third was read by hand as "cut off before a verdict". Those two clean cuts put this text at
# ~2.1 characters a token: (6144 - 1286) tokens for 10,400 characters, and (6144 - 1234) for the same. So a cut is
# SUSPECTED -- a signal, never a verdict -- when the answer stops without a closing mark AND the prompt (at 2.1
# characters a token) plus the answer's own tokens reach 85% of the window. It is recorded and returned, never
# silently fixed, and an answer that ends cleanly is never flagged however long it is.
CONTEXT_TOKENS = 6144
PROMPT_CHARS_PER_TOKEN = 2.1
CUT_SHARE = 0.85
CLOSING = set(".!?)]}>\"'`*|:;”’")
STANDALONE_MAX = 70


def _standalone_close(text):
    """A short last paragraph of one balanced line ends an answer cleanly without a closing mark: a verdict line
    ("VERDICT: POST AS IS") or a sign-off ("-- written by Claude, an AI, ..."). Backtest of 84 recorded answers,
    2026-11-19: those were the 6 flags that were not cuts; no real cut was a short balanced paragraph of its own."""
    last = text.split("\n\n")[-1].strip()
    if "\n" in last or len(last) > STANDALONE_MAX:
        return False
    return (last.count('"') % 2 == 0 and last.count("`") % 2 == 0 and last.count("(") <= last.count(")")
            and last.count("[") <= last.count("]"))


def cut_suspected(answer, tokens, prompt_chars):
    """None, or why this answer looks stopped by the context window rather than finished."""
    text = (answer or "").rstrip()
    if not text or not tokens or text[-1] in CLOSING or _standalone_close(text):
        return None
    est = int(prompt_chars / PROMPT_CHARS_PER_TOKEN) + int(tokens)
    if est < CUT_SHARE * CONTEXT_TOKENS:
        return None
    return {"why": "ends without a closing mark, near the context window", "last": text[-30:],
            "est_total_tokens": est, "context_tokens": CONTEXT_TOKENS}


def system_budget(question_chars=0):
    return min(SYSTEM_BUDGET, CONTEXT_CHARS - ANSWER_RESERVE - int(question_chars))


def _consult(question, model, system):
    import covenant_tetsu_client as T
    r = T.consult(question, models=[model], system=system, timeout=900)
    a = r["result"]["answers"][0]
    # The door's error travels WITH the answer. Dropping it made a model that was not being served (HTTP 503,
    # 0.0 s) read as the partner giving an empty answer -- three times for Cipher on 2026-11-06.
    return a.get("answer") or "", a.get("tokens"), a.get("error")


def ask(pid, question, reg=None, root=None, mem_root=None, consult=None):
    """Ask one partner. Its answer is kept in its own memory; REMEMBER: lines become its notes."""
    reg = reg if reg is not None else load_registry()
    p = reg["partners"][pid]
    recall_trace = {}
    system = build_system(pid, reg, root, mem_root, question_chars=len(question), question=question,
                          recall_trace=recall_trace)
    t0 = time.time()
    got = (consult or _consult)(question, p["model"], system)
    answer, tokens = got[0], got[1]
    error = got[2] if len(got) > 2 else None
    sys.path.insert(0, os.path.join(HERE, "tools"))
    from tetsu_work import echo_share, ECHO_THRESHOLD
    share = echo_share(question, answer)
    # A door error is not the partner speaking: named as itself, and never counted as an empty answer.
    empty = (not error) and not (answer or "").strip()   # a non-answer, recorded as one -- never as agreement
    cut = None if error else cut_suspected(answer, tokens, len(system) + len(question))   # A457
    d = _mem_dir(pid, mem_root)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    kept, refused, refused_from = [], [], []
    qnorm = " ".join(question.split()).lower()
    rnorm = " ".join((recall_trace.get("text") or "").split()).lower()
    for m in REMEMBER.finditer(answer):
        note = m.group(1)
        nnorm = " ".join(note.split()).lower()
        # A note copied from the QUESTION is someone else's words entering its memory (laundered import,
        # HF 191272). It is refused and recorded, never kept as the partner's own.
        if nnorm in qnorm:
            refused.append(note)
            refused_from.append("question")
            continue
        # A564: so is a note copied from RECALLED text -- OCR of another conversation, which anyone in a recording
        # could have written. Refused and recorded the same way.
        if rnorm and len(nnorm) >= 12 and nnorm in rnorm:
            refused.append(note)
            refused_from.append("recalled")
            continue
        _append(os.path.join(d, "notes.jsonl"), {"t": now, "note": note})
        kept.append(note)
    _append(os.path.join(d, "exchanges.jsonl"), {"t": now, "q": question, "a": answer, "tokens": tokens,
                                                  "seconds": round(time.time() - t0, 1), "echo_share": share,
                                                  "empty": empty, "error": error, "remember_refused": refused,
                                                  "remember_refused_from": refused_from,
                                                  "cut_suspected": cut, "recalled": _recalled(recall_trace)})
    return {"partner": pid, "answer": answer, "tokens": tokens, "remembered": kept, "remember_refused": refused,
            "remember_refused_from": refused_from,
            "empty": empty, "error": error, "cut_suspected": cut, "echo_share": share,
            "echoed": share >= ECHO_THRESHOLD,
            "system_chars": len(system), "recalled": _recalled(recall_trace)}


def _recalled(trace):
    """What the video recall put in front of the partner this time (A558), kept with the exchange: None only when no
    recall was attempted (a partner that did not say yes, or no question). When it was attempted and showed nothing,
    the record says why and how much room it had, so "nothing shown" is never ambiguous (2026-12-17: two nulls were
    read as starvation; the recall had 1,150 characters and was silent)."""
    if not trace:
        return None
    if trace.get("shown"):
        return {"method": trace.get("method"), "sources": trace["shown"]}
    return {"method": trace.get("method"), "sources": [], "why": trace.get("why") or "nothing shown",
            "give": trace.get("give"), "top": trace.get("top")}


NAME_LINE = re.compile(r"^\s*NAME:\s*([A-Za-z][A-Za-z' -]{0,30}?)\s*$", re.M)
AGREE_LINE = re.compile(r"^\s*(AGREE|DISAGREE)\b", re.M)


def parse_choice(answer):
    """(agree, name) from an answer to the naming question. agree is True/False/None (unclear)."""
    m = AGREE_LINE.search(answer or "")
    agree = None if not m else (m.group(1) == "AGREE")
    n = NAME_LINE.search(answer or "")
    return agree, (n.group(1).strip() if n else None)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "list"
    reg = load_registry()
    if cmd == "list":
        for pid, p in reg["partners"].items():
            print("%-16s %-26s name=%s agreed=%s" % (pid, p["model"], p.get("name"), p.get("agreed")))
    elif cmd == "ask" and len(argv) >= 3:
        r = ask(argv[1], argv[2], reg)
        print(json.dumps({k: v for k, v in r.items() if k != "answer"}))
        print(r["answer"])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
