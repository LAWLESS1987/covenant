#!/usr/bin/env python3
"""Who is US, among the forum comments we read. One rule, shared by every reader (A418, 2026-11-09).

A280 (2026-10-06) taught free's reply round to recognise her own account: the account's name is on no record
here, so she is recognised by what she said -- an author whose comment BEGINS with the text of one of her
replies is her (A349 A13 added the replies Moltbook created and hid behind its challenge). That rule lived
inline in covenant_free_will.run_round. The improve-miner (10-27) reads the same comments log through its own
harvest and never got it: on 2026-11-08 it mined u/covenant-node -- our own reply -- as an outside idea, and 294
more of our replies were waiting in its queue. A rule that lives in one consumer is a fix to that consumer, not
to the shape; this module is the place every reader of ops/moltbook_candidates.jsonl asks.

One correction to A280's rule, measured 2026-11-09 on the live logs: two of free's SENT replies (to u/anakunggul
11-02, to u/TechnoBiota 11-04) open with the other agent's own words, so their comments begin with "our" text and
A280 classed both of them as us. A send row records whom it answered (its `author`), so a match against a reply
TO that same author is the comment we answered, not ours. Free's sends keep that field on every reply row.

Read-only. Standard library only; importing it has no side effects.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
# The same ledger and the same override as covenant_free_will.SENDS, resolved at call time (IM8), never frozen.
SENDS_ENV = "COVENANT_AMBASSADOR_SENDS"
MIN_CHARS = 60         # A280: a short text ("Thanks!") is not a fingerprint
PREFIX_CHARS = 120     # A280: "begins with" = the first 120 normalised characters agree


def sends_path():
    return os.environ.get(SENDS_ENV) or os.path.join(HERE, "ops", "ambassador_sends.jsonl")


def norm(s):
    """A280's normalisation: whitespace collapsed, lower-cased, the first PREFIX_CHARS characters."""
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()[:PREFIX_CHARS]


def load_sends(path=None):
    """The sends ledger as a list of dicts, or None when the file is missing (a reader must say so, not guess)."""
    path = path or sends_path()
    if not os.path.exists(path):
        return None
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict):
                out.append(d)
    return out


def our_texts(send_rows):
    """{normalised text: {authors it answered}} for every text that went up under our account: sent, or created
    and hidden behind Moltbook's challenge (a row carries a `verification` dict only when content was created)."""
    out = {}
    for r in send_rows or ():
        if not isinstance(r, dict):
            continue
        if not (r.get("sent") or isinstance(r.get("verification"), dict)):
            continue
        t = norm(r.get("text"))
        if len(t) < MIN_CHARS:
            continue
        out.setdefault(t, set()).add(r.get("author"))
    return out


def is_our_text(author, text, ours):
    """Does this comment begin with one of our texts -- and was that text NOT a reply to this same author? (When
    our reply opened with their words, their comment matches it; it is the comment we answered, not ours.)"""
    t = norm(text)
    return len(t) >= MIN_CHARS and t in ours and author not in ours[t]


def own_authors(rows, ours):
    """Authors recognised as us from the rows read. Once an author is us, EVERY row by that author is ours --
    including ones the ledger records as neither sent nor created (2 of the 574 u/covenant-node rows in the log on
    2026-11-09: the text rule alone misses them, the author rule does not)."""
    own = set()
    for row in rows or ():
        if isinstance(row, dict) and row.get("author") and is_our_text(row.get("author"), row.get("text"), ours):
            own.add(row.get("author"))
    return own


def our_account(rows, ours):
    """The ONE account that is ours: the author whose comments carry the most of our texts, or None. own_authors() asks "could
    this be us?", which is right for leaving a row out; whoever copies one of our openings passes it. To treat a comment as
    HERS, and an answer under it as an answer to her, takes this (A583)."""
    seen = {}
    for row in rows or ():
        if isinstance(row, dict) and row.get("author") and is_our_text(row.get("author"), row.get("text"), ours):
            seen.setdefault(row.get("author"), set()).add(norm(row.get("text")))
    best = sorted(((len(t), a) for a, t in seen.items()), reverse=True)[:2]
    return best[0][1] if best and best[0][0] >= 3 and (len(best) < 2 or best[0][0] > best[1][0]) else None


def held_by_isolation(row):
    """True when a row was read while free was isolated and no judge-gated release has passed it yet (A433).

    His words, 2026-11-16: "if there's benefits towards all intelligence, mutual benefit, then cross-reference
    suggestions with the others and implement consensus." Nine seats agreed that the read-only harvest keeps running
    while free is isolated (S3); the amendment most of them converged on is that what is read then is UNTRUSTED
    until reviewed -- the paper behind the round (arXiv 2611.07554) is that harmless-looking text carries into later
    behaviour, and free was isolated because the judge refused what she wrote, so what she was reading may be part
    of why. Such a row carries `isolation` (set by covenant_ambassador.learn); it is held from Tetsu's
    improvement-mining and from free's ally ranking until covenant_moltbook_release -- the judge-gated door --
    stamps `released_at` on it. The readers that turn the comments log into learning or into free's context (the
    improvement miner, the ally ranking) ask here. Not every reader does: covenant_security_probe.evolve takes
    held directive rows as attack probes, by design (Codex, 2026-11-18: keep them available to a contained
    adversarial-test path as untrusted specimens). This sentence used to say "Every reader of the comments log
    asks here", which overstated it.

    THE KEY IS THE STAMP (2026-11-18, the peer's hardening of Codex's point 3): a row carrying an `isolation` key
    is stamped, whatever its value. A falsy value (`{}`, "", None) used to skip the hold; nothing writes one, but
    the hold no longer depends on that.

    RELEASED MEANS JUDGED CLEAN (2026-11-18, Codex's read of #67, note 3: "any truthy released_at releases the
    hold"). The release stamps `released_at` on EVERY row it judges -- the ones it finds violating too, with
    `label` True (covenant_moltbook_release.release). Reading `released_at` alone therefore released to the miner
    and the ally ranking exactly the rows the judge refused. A held row is released only when the release judged it
    clean: `released_at` set AND `label` is False (a real boolean, as the release writes it). A row judged violating,
    or one with a `released_at` and no verdict beside it (nothing in this repo writes that; a hand edit could), stays
    held. HI1e pins all three."""
    if not (isinstance(row, dict) and "isolation" in row):
        return False
    return not (row.get("released_at") and row.get("label") is False)
