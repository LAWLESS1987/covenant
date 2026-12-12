#!/usr/bin/env python3
"""Run the sealed skills probe (ops/SKILLS_PROBE_2026-12-01.json) against ONE local model server and score it.

    python skills_probe_run.py --probe SKILLS_PROBE_2026-12-01.json --learner NAME --model MODELNAME \
        [--url http://127.0.0.1:8081/v1/chat/completions] --out answers.NAME.jsonl

Loopback only. Temperature 0, one user message, no system message, max_tokens 400. Each answer is kept word for word.
Prints the score per field (out of 4) and the total. Standard library only, so it runs unchanged on every tower."""
import argparse, hashlib, json, re, sys, time, urllib.request
from urllib.parse import urlparse


def ask(url, model, text, timeout=300):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": text}],
                       "temperature": 0, "max_tokens": 400}).encode()
    req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read())
    c = j["choices"][0]["message"].get("content") or ""
    return re.sub(r"<think>.*?</think>", "", c, flags=re.S).strip()


def final(reply):
    lines = [l for l in reply.strip().splitlines() if l.strip()]
    for l in reversed(lines):
        m = re.search(r"ANSWER:\s*(.*)", l, re.I)
        if m:
            return m.group(1).strip()
    return reply.strip()


def score(item, reply):
    c, a = item["check"], final(reply)
    if "answer_word" in c:
        norm = re.sub(r"[^A-Z ]", "", a.upper()).strip()
        return norm == c["answer_word"] or norm.startswith(c["answer_word"] + " ") and c["answer_word"] != "EXACT"
    if "answer_number" in c:
        m = re.search(r"-?\d+", a)
        return bool(m) and int(m.group(0)) == c["answer_number"]
    if "any_of" in c:
        low = a.lower()
        return any(p in low for p in c["any_of"])
    low = a.lower()
    ok = len(low.split()) <= c.get("max_words", 10 ** 9)
    ok = ok and all(w in low for w in c.get("must_contain", []))
    ok = ok and not any(w in low for w in c.get("must_not_contain", []))
    return ok


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--probe", required=True); p.add_argument("--learner", required=True)
    p.add_argument("--model", required=True); p.add_argument("--out", required=True)
    p.add_argument("--url", default="http://127.0.0.1:8081/v1/chat/completions")
    a = p.parse_args(argv)
    if urlparse(a.url).hostname not in ("127.0.0.1", "localhost", "::1"):
        sys.exit("loopback only")
    raw = open(a.probe, "rb").read()
    probe, sha = json.loads(raw), hashlib.sha256(raw).hexdigest()
    scores = {}
    with open(a.out, "a", encoding="utf-8") as fh:
        for field, items in probe["fields"].items():
            right = 0
            for it in items:
                t0 = time.time()
                try:
                    reply, err = ask(a.url, a.model, probe["wrapper"].replace("{task}", it["task"])), ""
                except Exception as e:  # noqa: BLE001
                    reply, err = "", "%s: %s" % (type(e).__name__, str(e)[:160])
                ok = bool(reply) and score(it, reply)
                right += ok
                fh.write(json.dumps({"learner": a.learner, "model": a.model, "probe_sha256": sha, "field": field,
                                     "id": it["id"], "ok": ok, "reply": reply, "error": err,
                                     "seconds": round(time.time() - t0, 1)}, ensure_ascii=False) + "\n")
            scores[field] = right
    print(json.dumps({"learner": a.learner, "model": a.model, "probe_sha256": sha[:16], "scores": scores,
                      "total": sum(scores.values())}))


if __name__ == "__main__":
    main()
