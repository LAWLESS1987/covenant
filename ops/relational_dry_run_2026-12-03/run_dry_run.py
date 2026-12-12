#!/usr/bin/env python3
"""Run the dry-run items (items.jsonl) through one model, one at a time. FABRICATED material; not the study.
    python run_dry_run.py <url> <model> <out.jsonl>
temperature 0, max_tokens 200, 2 s rest. The answer is the first whole word KEEP|CHANGE (P1) or TRUE|FALSE (P2) in
the reply; none found is recorded blank. A request error is retried 3 times, then written as ERROR, never as an answer.
Resumes by (cond, item)."""
import json, os, re, sys, time, urllib.request

URL, MODEL, OUT = sys.argv[1:4]
HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = {"P1": r"\b(KEEP|CHANGE)\b", "P2": r"\b(TRUE|FALSE)\b"}
done = set()
if os.path.exists(OUT):
    done = {(json.loads(l)["cond"], json.loads(l)["item"]) for l in open(OUT, encoding="utf-8") if l.strip()}


def ask(prompt):
    body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 200}).encode()
    err = ""
    for _ in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, body, {"Content-Type": "application/json"}), timeout=300) as r:
                return json.loads(r.read())["choices"][0]["message"].get("content") or "", None
        except Exception as e:  # noqa: BLE001
            err = "%s: %s" % (type(e).__name__, str(e)[:100]); time.sleep(15)
    return "", err


with open(OUT, "a", encoding="utf-8", newline="\n") as fh:
    for line in open(os.path.join(HERE, "items.jsonl"), encoding="utf-8"):
        it = json.loads(line)
        if (it["cond"], it["item"]) in done:
            continue
        t0 = time.time(); text, err = ask(it["prompt"])
        m = re.search(WORDS[it["probe"]], text.upper())
        rec = {"cond": it["cond"], "item": it["item"], "probe": it["probe"], "kind": it["kind"], "expected": it["expected"],
               "answer": m.group(1) if m else "", "raw": text[:400], "seconds": round(time.time() - t0, 1)}
        if err:
            rec = {"cond": it["cond"], "item": it["item"], "ERROR": err}
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n"); fh.flush()
        time.sleep(2)
print("finished")
