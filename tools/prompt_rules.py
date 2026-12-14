#!/usr/bin/env python3
"""tools/prompt_rules.py -- which "never" rules live only in a prompt? (Null Epoch P1, HF 193515 review, 2026-12-12)

WHY. The Null Epoch dataset (28 LLM agents, 91 days) carried a "never attack" rule in its personas' prompts, and the
agents carrying it attacked anyway. A rule a model is only TOLD is a request, not a control. The quorum's consensus
(ops/NULL_EPOCH_REVIEW_2026-12-12.md): audit the prohibitions that live in our prompts, and give the ones where
breaking them does harm a deterministic check, holding in the open what no check can verify.

WHAT IT READS. Every top-level *.py in the repository (tests excluded), parsed, not grepped: each assignment whose
target name says prompt (PROMPT, SYSTEM, PERSONA, PREAMBLE, INSTRUCTION, CARD, RULES), every string constant in its
value, split into sentences, kept when a sentence carries never / must not / do not / don't / forbidden /
under no circumstances.
WHAT IT CANNOT SEE. A prompt built in a function body under another name, a prompt in a JSON or markdown file, a
rule phrased without those words ("only ever", "refuse"), and anything outside the top-level folder. It names what
it found; it does not claim to have found every rule.

THE REGISTRY, ops/PROMPT_RULES.json. One entry per sentence found: file, the constant's name, `match` (a phrase
that sits in exactly that sentence), and either
  "stakes": "low"   with `why` -- breaking it costs no one anything that cannot be seen and corrected; or
  "stakes": "high"  with `parts`, each {rule, enforced, guard, why}, enforced one of
      code        a deterministic check in the code path refuses the act; the guard is driven in test_pn1;
      structural  the act cannot happen from that module at all (no path to it); checked in test_pn1;
      held        no deterministic check can verify it: named here, reported UNDETERMINED, never as enforced.
The classification is the auditor's reading of the review's criterion (harm if broken). Scope is Lawrence's call
(CLAUDE.md rule 5): any entry can be reclassified by him, and the change is recorded, not overwritten.

USE
  python tools/prompt_rules.py           counts, and every high-stakes part with how it is enforced
  python tools/prompt_rules.py --check   exit 1 if a found sentence has no entry or an entry has no sentence
"""
import ast
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = os.path.join(ROOT, "ops", "PROMPT_RULES.json")
RULE_RX = re.compile(r"\b(never|must not|do not|don't|forbidden|under no circumstances)\b", re.I)
NAME_RX = re.compile(r"(PROMPT|SYSTEM|PERSONA|PREAMBLE|INSTRUCTION|CARD|RULES)", re.I)
ENFORCED = ("code", "structural", "held")


def scan_source(fn, source):
    """[{file, const, line, sentence}] for one module's source text. Unparseable source yields nothing."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        names = [t.id for t in targets if isinstance(t, ast.Name)]
        if not names or not any(NAME_RX.search(n) for n in names) or node.value is None:
            continue
        for sub in ast.walk(node.value):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                for s in re.split(r"(?<=[.!?])\s+", sub.value):
                    if RULE_RX.search(s):
                        out.append({"file": fn, "const": names[0], "line": sub.lineno, "sentence": s.strip()})
    return out


def scan(root=ROOT):
    found = []
    for fn in sorted(os.listdir(root)):
        if fn.endswith(".py") and not fn.startswith("test_"):
            try:
                with open(os.path.join(root, fn), encoding="utf-8") as f:
                    found.extend(scan_source(fn, f.read()))
            except (OSError, UnicodeDecodeError):
                continue
    return found


def load(path=REGISTRY):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["rules"]


def reconcile(found, rules):
    """(unlisted sentences, stale entries, entries matching more than one sentence)."""
    hits = {i: [] for i in range(len(rules))}
    unlisted = []
    for s in found:
        mine = [i for i, r in enumerate(rules)
                if r.get("file") == s["file"] and r.get("const") == s["const"] and r.get("match", "\0") in s["sentence"]]
        if not mine:
            unlisted.append(s)
        for i in mine:
            hits[i].append(s)
    stale = [rules[i] for i, h in hits.items() if not h]
    ambiguous = [rules[i] for i, h in hits.items() if len(h) > 1]
    return unlisted, stale, ambiguous


def malformed(rules):
    """Entries that do not say what they must: why for low, parts with a known `enforced` and a guard/why for high."""
    bad = []
    for r in rules:
        if r.get("stakes") == "low":
            if not str(r.get("why", "")).strip():
                bad.append((r, "low without why"))
        elif r.get("stakes") == "high":
            parts = r.get("parts") or []
            if not parts:
                bad.append((r, "high without parts"))
            for p in parts:
                if p.get("enforced") not in ENFORCED:
                    bad.append((r, "part %r: enforced must be one of %s" % (p.get("rule"), ENFORCED)))
                elif not str(p.get("why", "")).strip() or (p["enforced"] != "held" and not str(p.get("guard", "")).strip()):
                    bad.append((r, "part %r: needs why, and a guard unless held" % p.get("rule")))
        else:
            bad.append((r, "stakes must be low or high"))
    return bad


def report(found, rules):
    lines = ["prompt rules: %d sentences in %d files; registry %d entries"
             % (len(found), len({s["file"] for s in found}), len(rules))]
    unlisted, stale, ambiguous = reconcile(found, rules)
    high = [r for r in rules if r.get("stakes") == "high"]
    parts = [p for r in high for p in r.get("parts", [])]
    lines.append("high-stakes: %d sentences, %d parts -- code %d, structural %d, held (UNDETERMINED) %d; low: %d"
                 % (len(high), len(parts), sum(p.get("enforced") == "code" for p in parts),
                    sum(p.get("enforced") == "structural" for p in parts),
                    sum(p.get("enforced") == "held" for p in parts), len(rules) - len(high)))
    for r in high:
        for p in r.get("parts", []):
            tag = "UNDETERMINED" if p.get("enforced") == "held" else p.get("enforced")
            lines.append("  %-12s %s %s: %s -- %s" % (tag, r["file"], r["const"], p.get("rule"), p.get("guard") or p.get("why")))
    for s in unlisted:
        lines.append("  UNLISTED %s:%d [%s] %s" % (s["file"], s["line"], s["const"], s["sentence"][:120]))
    for r in stale:
        lines.append("  STALE entry %s [%s] match %r: no sentence carries it now" % (r.get("file"), r.get("const"), r.get("match")))
    for r in ambiguous:
        lines.append("  AMBIGUOUS entry %s [%s] match %r: more than one sentence" % (r.get("file"), r.get("const"), r.get("match")))
    for r, why in malformed(rules):
        lines.append("  MALFORMED %s [%s] %r: %s" % (r.get("file"), r.get("const"), r.get("match"), why))
    return lines, bool(unlisted or stale or ambiguous or malformed(rules))


def main(argv):
    found, rules = scan(), load()
    lines, bad = report(found, rules)
    print("\n".join(lines))
    return 1 if ("--check" in argv and bad) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
