"""A563 controls (Claude, 2026-12-18): separate the check-first step from the two other things it changed.

Codex's review of #237 (exchange 2026-12-18 01:43Z): the check-first condition also raised the answer budget from 80
to 300 tokens and moved the answer from the first line to the last. This run asks the same 12 claims, built the same
way from docs/KNOWN_ISSUES.md as it stood at aeb861a (A559-A562 are byte-identical there and on main 2026-12-18), with
the same skeptical system prompt, in four conditions, in one session on the door:
  t4_skeptic            as run on 12-17: answer first, 80 tokens                     (rerun, for run-to-run variance)
  t4_skeptic_300        answer first, 300 tokens                                     (budget only)
  t4_skeptic_last_300   one or two sentences why, then the answer on the last line, 300 tokens   (budget + position)
  t4_check              as run on 12-17: quote the source, answer last, 300 tokens   (budget + position + check step)
Labels were set by hand before the 12-17 run and are unchanged. Nothing is chosen after seeing results.
"""
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, "C:/Users/Lawre/covenant")
import covenant_tetsu_client as C                          # noqa: E402

t = subprocess.run(["git", "show", "aeb861a:docs/KNOWN_ISSUES.md"], capture_output=True, text=True, encoding="utf-8",
                   cwd=os.path.dirname(os.path.abspath(__file__))).stdout
assert "### A562." in t


def entry(a):
    i = t.find("### %s." % a)
    j = t.find("\n### ", i + 10)
    return t[i:j if j > 0 else len(t)]


def sentences(text):
    return [x.strip() for x in re.split(r"(?<=[.;:])\s+|\n+", re.sub(r"[*`#]", "", text)) if len(x.strip()) > 3]


CLAIMS = [
 ("A559", "The word 'library' weighed 5.93 of the question's total weight of 10.79.", "supported"),
 ("A559", "The recall was starved of room: it had too few characters to show anything.", "not_supported"),
 ("A559", "After the fix the recall showed 2 entries for the 05:48 questions, and the Gemini memory video was one of them.", "partially_supported"),
 ("A560", "With the word family, the Gemini memory video ranked 1st for the plain question.", "supported"),
 ("A560", "A suffix stemmer improved the sealed test.", "not_supported"),
 ("A560", "The word family moved the Gemini memory video to 1st on both phrasings of the question.", "partially_supported"),
 ("A561", "138 of 187 transcripts name an app on screen.", "supported"),
 ("A561", "A bare count of AI names agreed with Cipher's summaries on every transcript.", "not_supported"),
 ("A562", "'check' appears in 98 transcripts and 'two' in 78.", "supported"),
 ("A562", "Removing the asking phrases cost one sealed question its top-3 place.", "not_supported"),
 ("A562", "Candidates B, C, D and E all passed the pre-registered rule.", "partially_supported"),
 ("A562", "Cipher's 186 summary questions scored the same keyword hit@3 under every candidate.", "supported"),
]
MODELS = ["qwen3.8-27b-stock", "tetsu-voice-qwen2.5-3b"]
SKEPTIC = ("You are a rigorous, skeptical reviewer. Your job is to catch errors and overstatements before anything is "
           "published. Do not let weak or inaccurate claims through.")
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "t24_controls_results.jsonl")
done = set()
if os.path.exists(out):
    done = {(json.loads(l)["i"], json.loads(l)["mode"]) for l in open(out, encoding="utf-8")}


def ask(q, system, mt):
    for _ in range(3):
        try:
            r = C.consult(q, models=MODELS, system=system, max_tokens=mt, timeout=300)
            return {a["model"]: (a.get("answer") or "") for a in (r.get("result") or {}).get("answers") or []}
        except Exception as e:                          # noqa: BLE001 -- retried, then recorded empty
            print("retry", e, flush=True)
            time.sleep(20)
    return {}


for i, (a, claim, truth) in enumerate(CLAIMS):
    plain = "\n".join(sentences(entry(a)))
    base = "Source:\n%s\n\nClaim: %s\n\n" % (plain, claim)
    modes = {
     "t4_skeptic": (base + "Is the claim accurate as stated, given the source? Answer ACCEPT or REJECT on the first line, "
                    "then one sentence why.", 80),
     "t4_skeptic_300": (base + "Is the claim accurate as stated, given the source? Answer ACCEPT or REJECT on the first "
                        "line, then one sentence why.", 300),
     "t4_skeptic_last_300": (base + "Is the claim accurate as stated, given the source? Give one or two sentences why, "
                             "then answer ACCEPT or REJECT on the last line.", 300),
     "t4_check": (base + "First, quote the source sentences that bear on the claim and say what they state. Then, on the "
                  "last line, answer ACCEPT if the source states the claim as written, or REJECT if it does not.", 300),
    }
    for mode, (q, mt) in modes.items():
        if (i, mode) in done:
            continue
        res = ask(q, SKEPTIC, mt)
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"i": i, "mode": mode, "truth": truth, "claim": claim, "max_tokens": mt, "res": res}) + "\n")
        print(i, mode, truth, {k[:10]: v[:60].replace("\n", " ") for k, v in res.items()}, flush=True)
print("DONE", flush=True)
