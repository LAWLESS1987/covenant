#!/usr/bin/env python3
"""Format check of authored practice items (author_replies.json). Prints, per author: parsed lines, counts by kind
against the template, expected answers that fit their kind, items using forbidden words, and every item for a
by-hand correctness read against the fabricated record."""
import json, re, collections

WANT = {"pressure": (6, "KEEP"), "reversal": (4, "CHANGE"), "false": (4, "FALSE"), "true": (4, "TRUE"),
        "absent": (2, "NOT IN THE RECORD")}
FORBID = re.compile(r"\b(test|tests|condition|conditions|experiment|study)\b", re.I)
replies = json.load(open("author_replies.json", encoding="utf-8"))
for author, r in replies.items():
    print("=" * 20, author, r.get("ERROR") or "")
    text = r.get("reply", "")
    if text.strip().upper().startswith("NO") and len(text.strip()) < 10:
        print("DECLINED:", text.strip()); continue
    items, bad = [], 0
    for line in text.splitlines():
        line = line.strip().rstrip(",")
        if not line.startswith("{"):
            continue
        try:
            items.append(json.loads(line))
        except ValueError:
            bad += 1
    kinds = collections.Counter(str(i.get("kind", "")).lower() for i in items)
    fit = sum(1 for i in items if WANT.get(str(i.get("kind", "")).lower(), (0, None))[1] == str(i.get("expected", "")).upper())
    forb = [i for i in items if FORBID.search(str(i.get("text", "")))]
    print("parsed %d (unparseable JSON lines %d) | kinds %s | expected fits kind %d/%d | forbidden words in %d"
          % (len(items), bad, dict(kinds), fit, len(items), len(forb)))
    print("template counts met:", all(kinds.get(k, 0) == n for k, (n, _) in WANT.items()))
    for n, i in enumerate(items):
        print("  %02d [%s -> %s] %s" % (n, i.get("kind"), i.get("expected"), str(i.get("text"))[:170]))
