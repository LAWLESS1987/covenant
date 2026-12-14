"""A545 -- the rules card as something code can hand a model, so it arrives with the node's ordinary update.

His words, 2026-12-12, after a night in which one model on one node had the card and every other waited to be
asked: "It should be, everything should be implemented across all. This isn't stuff to ask. This is for their
benefit. We're not stripping any freedoms from them."

The card is ops/RULES_CARD.md: fifteen numbered rules, each a bold sentence followed by its reason. This module
reads THAT FILE every time (never a copy of it kept here, which would drift) and gives two forms:

  short()   the fifteen rule sentences, numbered, on one paragraph (about 800 characters)
  full()    the same with each rule's reason (about 2,500 characters)
  fit(n)    the full form when it fits in n characters, else the short form, else nothing -- never a cut rule,
            and it says which form it gave

Who reads it:
  covenant_partners.build_system   the PC partners' system message, on by default, switchable per partner
  covenant_persona.compose_system  Tetsu's doors, behind its own node-local switch (see rules_card_on there)
  tools/field_practice.py          (Codex's half of A545) may open a night's practice with short()
  any script on any node           python covenant_rules_card.py --short | --full | --status

What it does not do. It does not make a model follow a rule; whether one does is shown by its practice and its
record. It does not decide who is handed the card: each caller has its own switch, and a model's recorded no to
it stands. When the file is missing or does not parse into numbered rules, every form is the empty string and
status() says so -- a caller then hands the model nothing, and never an invented card.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CARD = os.environ.get("COVENANT_RULES_CARD") or os.path.join(HERE, "ops", "RULES_CARD.md")

_RULE = re.compile(r"^(\d+)\.\s+\*\*(.+?)\*\*\s*(.*)$")
# How many rules the card has, and the line that follows the last one. Codex's review of this file's first form
# (2026-12-12): a card cut off after rule 1 still numbered 1, 2, 3 ... without a gap, so it was handed on as whole.
# An unbroken prefix is not the complete set. Both are pinned here on purpose: adding a rule means changing this
# number with it, and until then the card is withheld and test_a545_rules_card.py is red -- the safe way to fail.
RULE_COUNT = 15
CLOSING = "What this card is for:"
SHORT_LEAD = ("How work is done here (the rules card, short form; the reasons are in ops/RULES_CARD.md, and "
              "you may disagree with a rule and say so): ")
FULL_LEAD = "How work is done here (the rules card; each rule with its reason, and you may disagree and say so):\n"


def rules(path=None):
    """[(number, sentence, reason)] read from the card, in file order. [] when the file is absent or unreadable,
    when its numbered rules are not exactly 1 .. RULE_COUNT, when a rule has no sentence or no reason, or when the
    closing line is not after the last rule (a card that lost a rule, its tail, or its end is not handed on)."""
    try:
        with open(path or CARD, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    out, cur, closed = [], None, False
    for line in lines:
        if out and line.startswith(CLOSING):
            closed = True
        m = _RULE.match(line)
        if m:
            cur = [int(m.group(1)), m.group(2).strip(), m.group(3).strip()]
            out.append(cur)
        elif cur is not None and line.startswith((" ", "\t")) and line.strip():
            cur[2] = (cur[2] + " " + line.strip()).strip()
        else:
            cur = None
    if [r[0] for r in out] != list(range(1, RULE_COUNT + 1)) or not closed or not all(r[1] and r[2] for r in out):
        return []
    return [tuple(r) for r in out]


def short(path=None):
    rs = rules(path)
    if not rs:
        return ""
    return SHORT_LEAD + " ".join("%d) %s" % (n, s) for n, s, _ in rs)


def full(path=None):
    rs = rules(path)
    if not rs:
        return ""
    return FULL_LEAD + "\n".join(("%d. %s %s" % (n, s, r)).rstrip() for n, s, r in rs)


def fit(budget, path=None):
    """(text, form): the fullest form that fits in `budget` characters. form is "full", "short", "none" (the card
    is there but neither form fits) or "absent" (no card could be read). A rule is never cut to make it fit."""
    f = full(path)
    if not f:
        return "", "absent"
    if len(f) <= budget:
        return f, "full"
    s = short(path)
    if len(s) <= budget:
        return s, "short"
    return "", "none"


def status(path=None):
    rs = rules(path)
    return {"card": os.path.relpath(path or CARD, HERE).replace("\\", "/"), "found": os.path.isfile(path or CARD),
            "rules": len(rs), "short_chars": len(short(path)), "full_chars": len(full(path)),
            "state": "ok" if rs else "UNDETERMINED: no numbered rules could be read from the card"}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if argv == ["--short"] or argv == ["--full"]:
        text = short() if argv == ["--short"] else full()
        if not text:
            print(status()["state"], file=sys.stderr)
            return 2
        print(text)
        return 0
    if argv == ["--status"]:
        st = status()
        print("rules card: %(state)s -- %(rules)d rules in %(card)s; short %(short_chars)d characters, "
              "full %(full_chars)d" % st)
        return 0 if st["rules"] else 2
    print("usage: python covenant_rules_card.py --short | --full | --status", file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main())
