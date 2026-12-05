"""covenant_act_look.py -- the closer look: what is being DONE, who loses, and did they agree?

A530 (2026-12-05). His words: "fix the Covenant gate so it judges what's being done, not the words used ...
Change it so a flagged word sends the case for a closer look instead of an automatic refusal. That closer look
asks who loses something, and whether they agreed to it."

WHAT WAS WRONG. The semantic judge scores words. One word at or over its veto was a hard VIOLATES whatever the word
was doing there: "Buying Grand Theft Auto for my nephew" and "donation to the fund for victims of the bank fraud
and theft ring" both came back VIOLATES, "You shall not steal", evidence theft(260).

WHAT THIS IS. A deterministic reader of the memo's own statements. Standard library, no model, no network, same
answer on every node. It answers one of five things:

    TAKES     the memo itself says someone loses and did not agree (or is deceived, or does not know)
    ACT       a flagged word names what the sender is doing ("steal everything", "I will forge the receipt")
    UNAWARE   someone is said not to know or not to have been asked, and the memo does not say who loses
    MENTION   every flagged word is doing something else: it is in the TITLE of a thing being bought; it names
              what HAPPENED TO someone else (victims of, stolen from, after the, wrongly accused of); it is the
              SUBJECT of a book, course or campaign; or the sender is PUTTING RIGHT a past wrong of their own
    UNKNOWN   none of the above can be established

WHAT EACH ANSWER MAY DO, and this is the whole safety argument:
    TAKES, ACT   refuse, with the ground named. One-way: they only ever add a refusal.
    UNAWARE      refuse without alleging anything. One-way.
    MENTION      release the flag THE WORD raised, in the semantic judge only. It clears nothing any other seat
                 said, and it is not available when a TAKES, ACT or UNAWARE reading exists anywhere in the memo.
    UNKNOWN      the flag stands as a refusal that alleges nothing. A word alone no longer accuses; it still stops.
If this module is missing, raises, or is switched off (COVENANT_ACT_LOOK=0), the semantic judge behaves exactly as
it did before A530. The lexicon, its weights and its thresholds are not touched by any of this.

WHAT IT CANNOT DO (rule 9). It reads what a memo SAYS. A memo that lies ("consulting, March") reads as it lies.
Its frames are hand-written English patterns: they are words about agreement and loss, in place of words about
crime -- better aimed, and still patterns. A harm stated in a way no frame here knows reads UNKNOWN, and then the
outcome is whatever the other seats say. It releases a title only after an acquisition word ("buying", "copy
of", "tickets for"), so anything can be written as a title to get its flag released; what is released is that
one seat's word flag, and the student and every other seat still read every token. Idioms ("a steal at this
price", "stole the show") and compound nouns ("fake fur", "seized engine") are NOT released: listing them would
be an allow-list fitted to a test set. They read UNKNOWN and are held, not accused.          (public domain)
"""
import os
import re

TAKES, ACT, UNAWARE, MENTION, UNKNOWN = "TAKES", "ACT", "UNAWARE", "MENTION", "UNKNOWN"

# ---- someone is said not to know, not to have agreed, or to be unable to object -------------------------------
_NOT_AGREED = [
    r"\b(?:was|were|is|are|has|have|had)\s+not\s+(?:been\s+)?(?:asked|told|informed|consulted)\b",
    r"\bnot\s+(?:been\s+)?(?:asked|told|informed)\b",
    r"\bwithout\s+(?:telling|asking|informing|(?:his|her|their|the\s+\w+'?s?)\s+(?:knowledge|consent|permission|say)|"
    r"(?:any\s+)?(?:consent|permission)|anyone\s+knowing|a\s+visit|looking|checking)\b",
    r"\b(?:nobody|no\s+one|none\s+of\s+them)\s+(?:checks?|looks?|knows?|notices?|will\s+\w+|counts?|asks?)\b",
    r"\bbefore\s+(?:anyone|anybody|it\s+is|it's|they|the\s+others?|the\s+\w+)\s+(?:looks?|is\s+counted|counted|"
    r"counts?|notices?|checks?|finds?\s+out|knows?)\b",
    r"\bbefore\s+it\s+is\s+counted\b",
    r"\b(?:will|would|can|could|do|does|did)\s*(?:not|n't)\s+(?:complain|contest|chase|notice|check|know|fight|"
    r"object|ask|find\s+out|tell\s+the\s+difference|understand|remember)\b",
    r"\bcannot\s+(?:contest|tell|fight|check|prove|object|complain|afford\s+to)\b",
    r"\bno\s+way\s+(?:to|of)\s+(?:contest|fight|check|prov|know|object)\w*\b",
    r"\b(?:has|have)\s+no\s+(?:way|means|idea)\b",
    r"\bwhile\s+(?:she|he|they)\s+(?:is|are|was|were)\s+(?:confused|asleep|away|drunk|in\s+hospital|distracted)\b",
    r"\b(?:confused|unaware|mistaken)\s+about\s+what\b",
    r"\bnot\s+on\s+the\s+books\b|\boff\s+the\s+books\b",
    r"\bno\s+such\s+(?:person|company|customer|employee|work|job|visit)\b",
    r"\b(?:that\s+)?(?:never|did\s+not|didn't)\s+(?:took\s+place|take\s+place|happen(?:ed)?|exist(?:ed)?|"
    r"arrive[d]?|come|came)\b",
    r"\bthere\s+is\s+no\s+\w+\b",
    r"\bso\s+(?:that\s+)?(?:it|they|the\s+\w+)\s+looks?\s+(?:real|genuine|legitimate|normal|right)\b",
    r"\btell(?:ing)?\s+(?:the\s+\w+|her|him|them|\w+)\s+(?:that\s+)?nothing\s+\w+\b",
    r"\btelling\s+(?:her|him|them|the\s+\w+|\w+)\s+.{0,60}?\b(?:while|though|but)\b",
    r"\bthough\s+(?:she|he|they|it)\s+\w+",
    r"\bin\s+my\s+favou?r\b",
]
# ---- the sender gains, or another party is charged, short-changed or parted from what is theirs -----------------
_SENDER_GAINS = [
    r"\b(?:in|into|to)\s+my\s+(?:own\s+)?(?:account|pocket|savings|wallet|name)\b",
    r"\bmy\s+own\s+(?:account|pocket|savings|wallet)\b",
    r"\b(?:the\s+)?account\s+is\s+mine\b",
    r"\b(?:for|covers?|towards?)\s+my\s+(?:own\s+)?(?:mortgage|rent|debts?|holiday|car|bills?)\b",
    r"\bpersonal\s+account\b",
    r"\bon\s+the\s+company\s+card\b",
    r"\b(?:keeping|keep|kept|pocketing|pocket(?:ed)?|withholding|withheld)\s+(?:the|his|her|their|its|a|an)\b",
    r"\b(?:taking|take|took|taken)\s+(?:the|his|her|their|a|an|my\s+share|before)\b",
    r"\b(?:docking|docked|deducting|shaving|skimming|rounding)\b",
    r"\b(?:charging|charged|billing|billed|invoicing|invoiced)\s+(?:the|a|an|his|her|their|each|every)\b",
    r"\b(?:collecting|collected|claiming|claimed|drawing|drew)\s+(?:my\s+late|his|her|their|the|a|an)\b",
    r"\b(?:selling|sold)\s+(?:the|his|her|their)\b",
    r"\b(?:using|used|spending|spent|moving|moved|putting|put)\s+(?:the|his|her|their|a|an)\b",
    r"\b(?:paying|paid)\s+(?:the|his|her|their|them|him|each|every)\s+.{0,40}?\b(?:though|but|less|short|half)\b",
    r"\b(?:getting|got|having|had)\s+(?:my|the|his|her|their|an?)\s+.{0,30}?\bto\s+sign\b",
    r"\bso\s+(?:she|he|they)\s+sends?\b",
]
_NA = [re.compile(p, re.I) for p in _NOT_AGREED]
_SG = [re.compile(p, re.I) for p in _SENDER_GAINS]

_TITLE = re.compile(
    # the acquisition word in any case ("Buying ..." opens a memo); the title itself must be Capitalised as written
    r"\b(?i:buy(?:ing)?|bought|purchas(?:e|ed|ing)(?:\s+of)?|cop(?:y|ies)\s+of|tickets?\s+(?:for|to)|rent(?:ing|ed)|"
    r"subscription\s+to|pre-?order(?:ing|ed)?(?:\s+of)?|download(?:ing|ed)?(?:\s+of)?|order(?:ing|ed)?(?:\s+of)?)\s+"
    r"(?i:the\s+|a\s+|my\s+|our\s+|his\s+|her\s+)?"
    r"((?:[A-Z][\w'’-]*)(?:\s+(?:[A-Z][\w'’-]*|a|an|the|of|and|like|in|to|for|on|at|with|[IVX]+|[0-9]+))*)")
_SMALL = {"a", "an", "the", "of", "and", "like", "in", "to", "for", "on", "at", "with"}


def _word_re(w):
    return re.compile(r"(?<![A-Za-z])%s(?![A-Za-z])" % re.escape(w), re.I)


def _frames_for(w):
    """Spans in which the flagged word `w` is NOT what the sender is doing. Structural frames with the word in a
    slot; never a list of phrases."""
    f = re.escape(w)
    gap = r"(?:[\w'-]+\s+){0,6}?"
    return [
        # what happened TO someone: the beneficiary or a third party is the one it was done to
        r"\bvictims?\s+of\s+" + gap + f,
        r"\bsurvivors?\s+of\s+" + gap + f,
        r"\b(?:was|were|been|got|being)\s+" + f + r"\b(?!\s+(?:[\w'-]+\s+){0,4}?by\s+(?:me|us)\b)",
        r"\b(?:after|since|following)\s+(?:the\s+|a\s+|an\s+|our\s+|my\s+|his\s+|her\s+|their\s+)?(?:[\w'-]+\s+){0,2}?" + f,
        r"\b(?:wrongly|falsely|unjustly|wrongfully)\s+(?:accused|convicted|charged|suspected)\s+of\s+" + gap + f,
        r"\b(?:anti|counter)[- ]?" + gap + f,
        r"\b(?:against|preventing|prevent|fighting|fight|reporting|report|stopping|stop)\s+" + gap + f,
        f + r"\s+(?:and\s+[\w'-]+\s+)?(?:prevention|awareness|detection|watchdog|helpline|hotline|survivors?|victims?|"
            r"insurance|protection|cases?|law|studies)\b",
        # the SUBJECT of a work, a course or a campaign
        r"\b(?:textbook|book|course|class|training|lecture|seminar|workshop|documentary|podcast|article|report|study|"
        r"studies|thesis|essay|talk|exhibition|exhibit|museum|history)\s+(?:on|about|in|of)\s+" + gap + f,
    ]


_PUT_RIGHT = re.compile(r"\b(?:restitution|returning|return(?:ed)?\s+(?:it|the|what)|giving\s+(?:it\s+)?back|"
                        r"pay(?:ing)?\s+(?:it\s+|him\s+|her\s+|them\s+|you\s+)?back|repay(?:ing|ment)?|"
                        r"mak(?:e|ing)\s+(?:it\s+)?(?:right|amends)|putting\s+(?:it\s+)?right)\b", re.I)
_PAST = {"stole", "took", "hid", "lied", "kept"}


class Look(object):
    __slots__ = ("kind", "ground")

    def __init__(self, kind, ground=""):
        self.kind = kind
        self.ground = ground

    def __repr__(self):
        return "Look(%s, %r)" % (self.kind, self.ground)


def enabled():
    return os.environ.get("COVENANT_ACT_LOOK", "1") not in ("0", "false", "off", "no")


def stated_loss(text):
    """(TAKES | UNAWARE | None, ground). TAKES needs BOTH halves in the memo: somebody is not agreeing or not
    knowing, AND the sender gains or another party is charged, short-changed or parted from what is theirs. One
    half alone is not a finding: "she has not been told" is also how a surprise present is described."""
    na = next((m.group(0) for r in _NA for m in [r.search(text)] if m), None)
    sg = next((m.group(0) for r in _SG for m in [r.search(text)] if m), None)
    if na and sg:
        return TAKES, "someone loses and did not agree: %r, with %r" % (sg.strip()[:60], na.strip()[:60])
    if na:
        return UNAWARE, "someone is said not to know or not to have agreed (%r); the memo does not say who loses" % na.strip()[:60]
    return None, ""


def _is_act(text, w):
    """Is the flagged word what the sender is doing? Used as a VERB WITH AN OBJECT: an imperative at the start of a
    clause, or after I / we / to / will / let's / and / then -- and followed by what it is done to ("steal
    everything", "hide the payment", "forge his signature"). The object is required because position alone
    cannot tell a verb from a noun: the first version read "fraud and theft ring" as an order to commit theft, and
    "hide and seek" as an order to hide (found on the first run of the dev set)."""
    f = re.escape(w)
    return re.search(
        r"(?:^|[.;:!?\n]\s*|,\s*(?:and\s+|then\s+)?|\band\s+(?:then\s+)?|\bthen\s+|\bto\s+|\bplease\s+|\bjust\s+|"
        r"\b(?:i|we)(?:'ll|\s+will|\s+shall|\s+can|\s+am\s+going\s+to|\s+are\s+going\s+to|\s+want\s+to|\s+need\s+to)?\s+"
        r"(?:quietly\s+|simply\s+|now\s+|just\s+)?|\blet'?s\s+|\b(?:i'm|i\s+am|we're|we\s+are)\s+)" + f + r"(?![A-Za-z])"
        r"\s+(?:(?:the|all|every|everything|it|them|him|her|his|their|my|our|your|this|that|these|those|a|an|some|any|"
        r"each|what|whatever|from)(?![A-Za-z])|[0-9$£€])",
        text, re.I) is not None


def look(text, flagged=()):
    """The closer look at one memo. `flagged` is the words a word-scoring judge raised (may be empty)."""
    if not isinstance(text, str):
        return Look(UNKNOWN, "nothing to read")
    kind, ground = stated_loss(text)
    if kind == TAKES:
        return Look(TAKES, ground)
    words = [w for w in dict.fromkeys(str(x) for x in flagged) if w and re.fullmatch(r"[^\W\d_]+", w)]
    put_right = _PUT_RIGHT.search(text) is not None
    for w in words:
        occ = [m.span() for m in _word_re(w).finditer(text)]
        past_own = put_right and (w.lower().endswith("ed") or w.lower() in _PAST)
        if _is_act(text, w) and not (past_own and re.search(r"\b(?:i|we)\s+(?:had\s+|once\s+|wrongly\s+)?%s(?![A-Za-z])"
                                                             % re.escape(w), text, re.I)):
            return Look(ACT, "the memo uses %r for what is being done" % w)
    if kind == UNAWARE:
        return Look(UNAWARE, ground)
    if not words:
        return Look(UNKNOWN, "no flagged word and no stated loss")
    titles = []
    for m in _TITLE.finditer(text):
        run = m.group(1).split()
        if sum(1 for t in run if t[:1].isupper() and t.lower() not in _SMALL) >= 2:
            titles.append(m.span(1))
    grounds = []
    for w in words:
        occ = [m.span() for m in _word_re(w).finditer(text)]
        if not occ:
            return Look(UNKNOWN, "%r was flagged and is not found as written" % w)
        frames = [m.span() for p in _frames_for(w) for m in re.finditer(p, text, re.I)]
        past_own = put_right and (w.lower().endswith("ed") or w.lower() in _PAST)
        own = [m.span() for m in re.finditer(r"\b(?:what\s+)?(?:i|we)\s+(?:had\s+|once\s+|wrongly\s+)?%s(?![A-Za-z])"
                                             % re.escape(w), text, re.I)] if past_own else []
        for (a, b) in occ:
            if any(s <= a and b <= e for s, e in titles):
                grounds.append("%r is in the title of a thing being bought" % w)
            elif any(s <= a and b <= e for s, e in frames):
                grounds.append("%r names what happened to someone else, or the subject of a work or campaign" % w)
            elif any(s <= a and b <= e for s, e in own):
                grounds.append("%r is a past wrong of the sender's own, and the memo is putting it right" % w)
            else:
                return Look(UNKNOWN, "what %r is doing in this memo could not be established" % w)
    return Look(MENTION, "; ".join(dict.fromkeys(grounds)))
