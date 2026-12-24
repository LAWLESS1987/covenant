#!/usr/bin/env python3
"""covenant_route.py -- send a bounded task to a judge on one of his own
machines, instead of to a cloud chat model.

WHY (2026-09-02). A 15-agent Claude workflow spent 2.6M tokens answering one
question. Most of that was judging and refuting: "does this claim survive?",
"which of these five is best?", "summarise this log". Those are bounded tasks
with a structured answer, and the covenant already runs a judge for exactly
that shape. This routes such tasks there. The cloud model is kept for what the
judge cannot do: open-ended synthesis, code, and reading its own output.

WHERE THE ANSWER IS MADE (A592, 2026-12-24). On his own machines, and nowhere
else: TETSU first, then the small model on this machine
(covenant_own_places.py). The log line says which: "place": "tetsu" or
"this-machine". A task here is whatever file or words it was given, his
included, so it never goes to the public GitHub runner; from 2026-09-07 to
2026-12-24 it went nowhere else. (A128 is that history: until 2026-09-16 the
summarise path was still described as a "local Ollama judge", with "Nothing here
uses a cloud model", while every call left for the public repository.) When neither machine answers the outcome is
"unavailable", exit 2, with the reason in "why". A task too long for both
models is refused the same way; only `summarize` splits a long file.

WHO DOES THE WORK. TETSU's judge is Cael, who agreed to look at a claim with a
person who asked, and said no to scored judging, nightly work and being the
decider. So `judge` and `refute` need --one-claim: "a person asked this one
question; it is not part of a set, a score or a schedule". `rank` gives scores,
and `summarize` is split into parts and run over folders of files; no model here
has agreed to either, so they are refused, exit 2, and nothing is asked. They
stay here for a model that says yes (covenant_own_places.AGREED).

WHAT IT DOES
  judge      a prompt + a JSON shape -> the judge answers IN that shape.
  refute     a claim + evidence -> {"refuted": bool, "reason", "decisive_evidence"}
  rank       N candidates + criteria -> {"ranking": [...], "scores": {...}}
  summarize  a file -> {"summary", "facts": [...]} within --max-words
             (refused, nothing asked, if it needs more than MAX_CHUNKS parts).
             The output carries "coverage": parts summarised of parts total and
             characters reaching the final prompt of the total, with "complete"
             false whenever a part failed or text was cut (2026-12-06).

  Every call is appended to ops/judge_route.log as one JSON line: time, task,
  model, sha256 of the prompt, the answer, and the outcome. Records are kept,
  including the ones that failed (rule 5: refutations retained).

WHAT IT DOES NOT DO
  It places no order, reads no key, edits no file but the log and --out.

EXIT  0 answered   2 judge unavailable / no valid JSON / refused before sending

USE
  python covenant_route.py judge --one-claim --prompt-file q.txt --shape '{"verdict":"PASS|FAIL","reason":"..."}'
  python covenant_route.py refute --one-claim --claim "X ran at 14:48" --evidence-file e.txt
  python covenant_route.py rank --file candidates.json --criteria "cost realism, honesty"
  python covenant_route.py summarize --file big.log --max-words 200
  python covenant_route.py --selftest

LICENCE: public domain.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "ops", "judge_route.log")
CHUNK_CHARS = 9000            # a summarize input above this is split and reduced
# The most parts one summarize may dispatch. Until 2026-12-06 reduce_chunks kept
# parts[:12] and silently dropped the rest (everything past 12 x CHUNK_CHARS =
# 108,000 characters), so the summary read as if it covered the whole file.
# Codex R2 finding; Codex voted to keep the cap and REFUSE oversized input before
# any part is sent. The cap stays 12 (unchanged); raising it is the operator's call.
MAX_CHUNKS = 12


class ChunkCapRefused(ValueError):
    """A summarize input needs more than MAX_CHUNKS parts. Raised before any
    part is sent; main() turns it into exit 2 and an "outcome": "refused" record."""


SYSTEM = ("You are a judge inside a system whose one rule is mutual benefit: honesty "
          "over green-looking results. Answer ONLY with a JSON object in exactly the "
          "shape requested. Never invent evidence; if the material does not settle the "
          "question say so in the reason. Be concise.")


def _object(raw):
    """The JSON object in a model's text, or None. An empty object answers nothing, so it is None too."""
    a, b = raw.find("{"), raw.rfind("}")
    try:
        obj = json.loads(raw[a:b + 1]) if 0 <= a < b else None
    except ValueError:
        return None
    return obj if isinstance(obj, dict) and obj else None


# what each task is, for covenant_own_places.pick; judge and refute are nothing until the caller says --one-claim
WORK = {"rank": "scored", "summarize": "batch", "summarize-part": "batch"}


def ask(prompt, timeout=900, work=None):
    """One question to a judge on his own machines (covenant_own_places). Returns (obj or None, raw, view) where view
    carries the model, the place, the seconds and why an earlier place did not answer. Raises NoOwnPlace when none did, NoModelAgreed when
    the work is not one a model agreed to."""
    import covenant_own_places as OWN
    ans = OWN.ask([{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}], work=work, timeout=timeout)
    view = {k: ans[k] for k in ("model", "place", "seconds")}
    if ans["passed"]:
        view["passed"] = ans["passed"]
    return _object(ans["content"]), ans["content"], view


def reduce_chunks(text, a, coverage=None):
    """Map-reduce for long inputs: summarise each chunk with the light model,
    join the partial summaries, and let the final call summarise those. The
    partials are logged like any other call.

    An input needing more than MAX_CHUNKS parts is refused (ChunkCapRefused)
    before any part is sent -- never cut to its first MAX_CHUNKS parts.

    Within the cap, material can still be left out: a part whose call fails is
    skipped, and if every part fails the first CHUNK_CHARS of raw text stand in.
    Until 2026-12-06 neither was said anywhere (Codex MISSING finding). Pass a
    dict as `coverage` and it is filled with what was summarised of what."""
    parts = [text[i:i + CHUNK_CHARS] for i in range(0, len(text), CHUNK_CHARS)]
    if len(parts) > MAX_CHUNKS:
        raise ChunkCapRefused(
            "refused: the input is %d characters = %d parts of %d, over the cap of "
            "%d parts (%d characters); nothing was sent. Split the file and "
            "summarise each piece." % (len(text), len(parts), CHUNK_CHARS,
                                       MAX_CHUNKS, MAX_CHUNKS * CHUNK_CHARS))
    partial, done, failed, done_chars = [], [], [], 0
    for k, chunk in enumerate(parts, 1):
        prompt = ("TASK: summarise part %d/%d in at most 120 words and list its hard facts.\n\n%s\n\n"
                  "Answer as JSON: {\"summary\": \"...\", \"facts\": [\"...\"]}" % (k, len(parts), chunk))
        rec, ok = route("summarize-part", prompt, "summary", a.timeout)
        if ok:
            partial.append("PART %d: %s FACTS: %s" % (k, ok[0].get("summary", ""), "; ".join(map(str, ok[0].get("facts", [])[:6]))))
            done.append(k)
            done_chars += len(chunk)
        else:
            failed.append(k)
    joined = "\n".join(partial)
    ends, pos = [], 0
    for k, line in zip(done, partial):
        pos += len(line)
        ends.append((k, pos))
        pos += 1                                 # the joining newline
    if coverage is not None:
        coverage["_part_ends"] = ends
        coverage.update({"parts_total": len(parts), "parts_summarised": len(done),
                         "parts_failed": failed, "input_chars": len(text),
                         "input_chars_summarised": done_chars,
                         "fallback": None if joined else "raw first %d characters" % CHUNK_CHARS})
    if not joined:
        return text[:CHUNK_CHARS]
    return joined


def summarize_coverage(cov, body):
    """Finish a summarize coverage record once the final prompt's body is known:
    `body` is what was offered, body[:CHUNK_CHARS] is what the final call sees."""
    kept = body[:CHUNK_CHARS]
    cov["final_chars_total"] = len(body)
    cov["final_chars_kept"] = len(kept)
    if cov.get("parts_total"):
        if cov.get("fallback"):
            cov["input_chars_in_final"] = len(kept)
            cov["parts_in_final"] = []
        else:
            # a part counts only if its whole summary line fits in the kept slice
            cov["parts_in_final"] = [k for k, end in cov.get("_part_ends", [])
                                     if end <= len(kept)]
    else:
        cov.update({"parts_total": 1, "parts_summarised": 1, "parts_failed": [],
                    "input_chars": len(body), "input_chars_summarised": len(body),
                    "fallback": None, "input_chars_in_final": len(kept),
                    "parts_in_final": [1] if len(kept) == len(body) else []})
    cov.pop("_part_ends", None)
    cov["complete"] = (not cov["parts_failed"] and not cov.get("fallback")
                       and len(kept) == len(body))
    if not cov["complete"]:
        cov["note"] = ("INCOMPLETE: %d of %d parts summarised; %d of %d characters of "
                       "the final prompt's material kept; parts reaching the final call: %s"
                       % (cov["parts_summarised"], cov["parts_total"], len(kept), len(body),
                          cov["parts_in_final"] or "none (raw text)"))
    return cov


def build_prompt(task, a, coverage=None):
    if task == "judge":
        text = open(a.prompt_file, encoding="utf-8", errors="replace").read() if a.prompt_file else a.prompt
        return ("TASK: judge.\n%s\n\nAnswer as JSON with exactly these keys: %s"
                % (text, a.shape)), "verdict"
    if task == "refute":
        ev = open(a.evidence_file, encoding="utf-8", errors="replace").read() if a.evidence_file else (a.evidence or "")
        return ("TASK: try to REFUTE this claim using only the evidence. Default to "
                "refuted=true if the evidence does not establish it.\nCLAIM: %s\n\nEVIDENCE:\n%s\n\n"
                "Answer as JSON: {\"refuted\": true|false, \"reason\": \"...\", "
                "\"decisive_evidence\": \"quote\"}" % (a.claim, ev[:60000])), "refuted"
    if task == "rank":
        cands = open(a.file, encoding="utf-8", errors="replace").read()
        return ("TASK: rank these candidates by: %s. Score each 0-10 per criterion.\n\n%s\n\n"
                "Answer as JSON: {\"ranking\": [names best first], \"scores\": {name: {criterion: n}}, "
                "\"reason\": \"...\"}" % (a.criteria, cands[:60000])), "ranking"
    if task == "summarize":
        text = open(a.file, encoding="utf-8", errors="replace").read()
        cov = {} if coverage is None else coverage
        if len(text) > CHUNK_CHARS:
            text = reduce_chunks(text, a, cov)
        summarize_coverage(cov, text)
        return ("TASK: summarise in at most %d words, then list the hard facts (numbers, "
                "names, times) as strings.\n\n%s\n\nAnswer as JSON: {\"summary\": \"...\", "
                "\"facts\": [\"...\"]}" % (a.max_words, text[:CHUNK_CHARS])), "summary"
    raise SystemExit("unknown task " + task)


def route(task, prompt, primary, timeout, one_claim=False):
    """Send one task to a judge on his own machines; (record, [answer] or []). Raises NoModelAgreed, with nothing asked,
    for work nobody agreed to."""
    import covenant_own_places as OWN
    work = WORK.get(task) or ("one-claim" if one_claim else None)
    OWN.pick(work)
    views, ok = [], []
    try:
        obj, raw, v = ask(prompt, timeout, work)
        if obj is None:
            v["error"] = "%s answered, but not with a JSON object" % v["model"]
            v["raw"] = raw[:400]
        else:
            v["answer"] = obj
            ok.append(obj)
    except Exception as e:                                       # noqa: BLE001 -- said in the record and on the screen
        v = {"model": None, "place": "none", "error": "%s" % (e or type(e).__name__)}
    views.append(v)
    print("  [judge on your own machines: %s]" % (v.get("error") or "%s answered in %ss" % (v["model"], v["seconds"])),
          file=sys.stderr)
    outcome = "answered" if ok else "unavailable"
    rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "task": task,
           "models": [v["model"]] if v["model"] else [], "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()[:16],
           "prompt_chars": len(prompt), "views": views, "outcome": outcome}
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError:
        pass
    return rec, ok


def selftest():
    """Offline: which work has a model and which is refused. It used to put a made-up claim to the judge."""
    import covenant_own_places as OWN
    good = True
    for task, one_claim in (("judge", True), ("refute", True), ("judge", False), ("refute", False), ("rank", True), ("summarize", True)):
        try:
            said = OWN.pick(WORK.get(task) or ("one-claim" if one_claim else None))
        except OWN.NoModelAgreed:
            said = None
        want = one_claim and task in ("judge", "refute")
        good = good and bool(said) == want
        print("%s  %s%s: %s" % ("ok  " if bool(said) == want else "FAIL", task, " --one-claim" if one_claim else "", said or "refused, nobody agreed to it"))
    return 0 if good else 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("task", nargs="?", choices=["judge", "refute", "rank", "summarize"])
    ap.add_argument("--prompt"); ap.add_argument("--prompt-file")
    ap.add_argument("--shape", default='{"verdict": "PASS|FAIL", "reason": "..."}')
    ap.add_argument("--claim"); ap.add_argument("--evidence"); ap.add_argument("--evidence-file")
    ap.add_argument("--file"); ap.add_argument("--criteria", default="honesty, evidence, cost realism")
    ap.add_argument("--max-words", type=int, default=200)
    ap.add_argument("--models", default="", help="accepted for compatibility and ignored: covenant_own_places names the models")
    ap.add_argument("--one-claim", action="store_true", help="judge and refute need it: a person asked this one question; it is "
                    "not part of a set, a score or a schedule")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--out", help="write the answer JSON here as well as stdout")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.task:
        ap.error("task required (judge|refute|rank|summarize) or --selftest")

    # A128 (2026-09-16) made this say, every time, that a private/ file was going
    # to a PUBLIC job. Since A592 it goes to his own machines only, so there is
    # nothing to announce. COVENANT_HOLD_PRIVATE=1 still refuses private/ inputs
    # outright, for material that names a third party: his bystander rule.
    if getattr(a, "file", None):
        _parts = os.path.abspath(a.file).replace("\\", "/").lower().split("/")
        if "private" in _parts:
            if os.environ.get("COVENANT_HOLD_PRIVATE") == "1":
                sys.stderr.write(
                    "refused: %s is under private/ and COVENANT_HOLD_PRIVATE=1 "
                    "(A128).\n" % a.file)
                return emit({"outcome": "refused", "answer": None,
                             "why": "private input held back (A128)",
                             "views": [], "log": LOG}, a.out, 2)

    import covenant_own_places as OWN
    coverage = {}
    try:
        prompt, primary = build_prompt(a.task, a, coverage)
        if coverage.get("note"):
            sys.stderr.write("note: " + coverage["note"] + "\n")
        rec, ok = route(a.task, prompt, primary, a.timeout, one_claim=a.one_claim)
    except (ChunkCapRefused, OWN.NoModelAgreed) as e:
        sys.stderr.write(str(e) + "\n")
        return emit({"outcome": "refused", "answer": None, "why": str(e),
                     "views": [], "log": LOG}, a.out, 2)
    out = {"outcome": rec["outcome"], "answer": ok[0] if ok else None,
           "views": rec["views"], "log": LOG}
    if not ok:
        out["why"] = rec["views"][-1].get("error") if rec["views"] else "no judge was asked"
    if coverage:
        out["coverage"] = coverage
    return emit(out, a.out, {"answered": 0, "unavailable": 2, "disagree": 3}[rec["outcome"]])


def emit(out, out_path, rc):
    """Every result main() returns goes out here: stdout, and --out when given.
    Until 2026-12-06 the two refusal paths printed to stdout and returned before
    --out was written, so an existing --out file kept the PREVIOUS answer while
    the exit code said refused (Codex objection, 108,001-character input)."""
    text = json.dumps(out, indent=1, ensure_ascii=False)
    print(text)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(text)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
