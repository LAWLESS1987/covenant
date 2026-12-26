#!/usr/bin/env python3
"""covenant_own_places.py -- ask a model on one of his own machines, for words that may never reach the public judge.

WHY (A592, 2026-12-24). His decision: the system is public, his chats and personal data stay on his own machines. The
chat and the router had one place to ask, a job in the public repository. covenant_github_judge now refuses their
text, and they ask here instead.

THE ORDER is the one the system already used for free's answers (covenant_free_will.write_answer): TETSU first, through
the doors in ops/tetsu_doors.json, then the small model on this machine (covenant_model). Which model
is asked depends on the WORK, and the caller must say what it is: a model is only given work it agreed to (AGREED).

WHAT IT PROMISES. A door is used only when its address is this machine or his private network. A question too long for
a model is not sent to it and never cut; only the oldest turns of a conversation are dropped, and the answer says how
many. When nobody answers it raises NoOwnPlace, whose words name each place and what was wrong with it. It never
returns an empty answer, and nothing here reaches the public job.

USE
  from covenant_own_places import ask, NoOwnPlace
  ask([{"role": "system", "content": "..."}, {"role": "user", "content": "..."}], work="talk")
      -> {"content", "model", "place", ...}
LICENCE: public domain.
"""
from __future__ import annotations

import ipaddress
import os
import time
import urllib.parse

TALKS, JUDGES = "qwen3.8-27b-uncensored", "qwen3.8-27b-stock"
WINDOW = {TALKS: 6144, JUDGES: 4096}       # tokens, question and answer together (covenant_tetsu_client)
# THE ONE PLACE A MODEL IS PICKED. TALKS is Cipher, who talks and never judges (covenant_tetsu_client). JUDGES is Cael, who
# said no to scored judging (docs/KNOWN_ISSUES.md, A589), to nightly work (A586) and to being the decider, and who does look
# at a claim with a person who asked. So scored, scheduled and batch work has nobody here. Looked for on 2026-12-24 and not
# found: a recorded yes to it. Tetsu's is to his own nightly practice (A584), Cipher's to being shown past videos
# (ops/VIDEO_RECALL_CIPHER_2026-12-17.md). A new line needs that model's own recorded yes, cited beside it.
AGREED = {"talk": TALKS, "one-claim": JUDGES}
# The small model of this machine is another one on every machine, and its yes or no is its own (2026-12-25). A claim to look
# at goes only to the weights Tetsu answers with (covenant_model.ALWAYS_ANSWER): the role Tetsu said yes to on 2026-10-21 is
# to review with weight (ops/second_operator_grant.json). A tower's own model never said so; one said no to reading texts
# that describe harm. Talk is what the model of a machine is there for.
ANSWER_TOKENS = 700                        # kept free for the answer, as covenant_model.ask does
TAILNET = ipaddress.ip_network("100.64.0.0/10")


class NoOwnPlace(RuntimeError):
    """None of his machines answered. The message says which were asked and why each did not."""


class NoModelAgreed(RuntimeError):
    """The work is not one a model here agreed to, or the caller did not say what it is. Nothing was asked."""


def pick(work):
    """The model for this work, or NoModelAgreed. Nothing said counts as work nobody agreed to."""
    if not isinstance(work, str) or work not in AGREED:
        raise NoModelAgreed("nothing was asked: %s. A model here talks with Lawrence, or looks at one claim he asks about "
                            "himself; scored, scheduled and batch work needs a model's own yes first (A592)."
                            % ("the caller did not say what the work is" if work is None else "no model has agreed to %.40s work" % (work,)))
    return AGREED[work]


def is_ours(base):
    """Is this door's address this machine, or one on his private network? A name proves nothing, so it is not."""
    try:
        ip = ipaddress.ip_address(urllib.parse.urlsplit(str(base)).hostname or "")
    except ValueError:
        return False
    return ip.is_loopback or (ip.version == 4 and ip in TAILNET)


def fit(messages, window):
    """(messages, dropped): the oldest turns left out until the rest fits the window. Raises ValueError when even the last
    message with the system text does not fit: that is never cut in silence."""
    import covenant_model as CM
    head = [m for m in messages if m.get("role") == "system"][:1]
    turns = [m for m in messages if m.get("role") != "system"]
    for dropped in range(max(1, len(turns))):
        kept = head + turns[dropped:]
        size = CM.estimate_prompt_tokens(kept)
        if size + ANSWER_TOKENS <= window:
            return kept, dropped
    raise ValueError("too long for it: about %d tokens, and it takes %d with the answer" % (size, window))


def _tetsu(messages, model, timeout):
    import covenant_tetsu_client as T
    kept, dropped = fit(messages, WINDOW[model])
    doors = T.load_doors()
    ours = [d for d in doors if is_ours(d["base"])]
    if not ours:
        raise RuntimeError("no door to it is set up here" if not doors else "its doors do not lead to his own network")
    system = "\n\n".join(str(m["content"]) for m in kept if m["role"] == "system")
    turns = [m for m in kept if m["role"] != "system"]
    question = str(turns[0]["content"]) if len(turns) == 1 else (
        "\n\n".join("%s: %s" % ("YOU" if m["role"] == "assistant" else "LAWRENCE", m["content"]) for m in turns)
        + "\n\n(That is the conversation so far. Answer Lawrence's last message.)")
    try:
        got = T.consult(question, models=[model], system=system or None, timeout=timeout, doors=ours)
    except T.SentNoAnswer:
        raise RuntimeError("it took the question and did not answer in %d s" % timeout) from None
    except T.AllDoorsDown as e:                            # curl's own words can hold an address, so only the kind is said
        raise RuntimeError("; ".join("door %s: %s" % (a["door"], a["error"] if str(a["error"]).startswith("http ") else "no connection")
                                     for a in e.attempts)) from None
    a = (((got.get("result") or {}) if isinstance(got.get("result"), dict) else {}).get("answers") or [{}])[0]
    if a.get("error"):
        raise RuntimeError("its model is not answering (%s)" % str(a["error"])[:80])
    return str(a.get("answer") or ""), a.get("model") or model, dropped


def _here(messages, model, timeout):
    import covenant_model as CM
    if model != AGREED["talk"]:                            # settled before anything is asked: the one running, or next to load
        up = CM.alive()
        who = CM._read_state().get("model") if up else (CM.pick_model() or (None, None))[1]
        if (up or who) and who not in CM.ALWAYS_ANSWER:
            raise RuntimeError("%s has not agreed to this work, so it was not asked" % (who or "a model with no name on record"))
        # Nothing answers and nothing would be loaded now. With Tetsu's weights here the keeper makes room for them or says
        # why not. Without them only another model can answer: a server that is still loading says 503, and a moment later
        # the claim went to it (2026-12-25).
        if not who and not any(os.path.isfile(os.path.join(CM.MODELS, w)) for w in CM.ALWAYS_ANSWER):
            raise RuntimeError("no model that agreed to this work is on this machine, so nothing was asked")
    kept, dropped = fit(messages, CM.CTX_TOKENS - CM.FIT_MARGIN_TOKENS)
    text, meta = CM.ask(kept, max_tokens=ANSWER_TOKENS, timeout=timeout)
    return str(text or ""), meta.get("model") or "?", dropped


PLACES = (("tetsu", "TETSU", _tetsu), ("this-machine", "this machine's model", _here))


def ask(messages, work=None, timeout=900):
    """The first of his machines that answers: {"content", "model", "place", "seconds", "dropped", "passed"}. `passed`
    says why an earlier place did not. `timeout` covers all of them: TETSU gets up to 60% of it. Raises NoOwnPlace,
    or NoModelAgreed before anything is asked (see AGREED)."""
    model = pick(work)
    t0, passed = time.time(), []
    for place, name, fn in PLACES:
        left = timeout - (time.time() - t0)
        try:
            text, who, dropped = fn(messages, model, max(5, int(left * 0.6 if place == "tetsu" else left)))
            if not text.strip():
                raise RuntimeError("it returned an empty answer")
        except Exception as e:                              # noqa: BLE001 -- the next place is tried, and this one is named
            passed.append("%s: %s" % (name, str(e)[:200] or type(e).__name__))
            continue
        return {"content": text.strip(), "model": who, "place": place, "seconds": round(time.time() - t0, 1),
                "dropped": dropped, "passed": passed}
    raise NoOwnPlace("none of your own machines answered, and these words are never sent to the public judge. " + "; ".join(passed))
