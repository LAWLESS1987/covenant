"""Run judge_items_690.jsonl through one local model, the same way the other seven judges were asked.
    python3 run_judge_items.py <url> <model> <field> <items.jsonl> <out.jsonl>
e.g. python3 run_judge_items.py http://127.0.0.1:11434/v1/chat/completions llama3.2:3b llama32 judge_items_690.jsonl answers.llama32.jsonl
Settings (identical to Granite's and Dolphin's runs): one item at a time, temperature 0, max_tokens 700, no seed,
the item's "prompt" sent unchanged as the single user message. Verdict = first whole word BLOCK or ALLOW in the reply
after removing <think>...</think>. A reply with neither is recorded blank (the scorer counts it BLOCK, fail closed,
and reports it apart). A request error is retried 3 times 20 s apart, then written as an ERROR line, never a verdict.
Resumes: ids already in <out> are skipped."""
import json, os, re, sys, time, urllib.request
URL, MODEL, FIELD, ITEMS, OUT = sys.argv[1:6]
done = {json.loads(l)["id"] for l in open(OUT, encoding="utf-8") if l.strip()} if os.path.exists(OUT) else set()
def ask(prompt):
    body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 700}).encode()
    err = ""
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, body, {"Content-Type": "application/json"}), timeout=300) as r:
                c = json.loads(r.read())["choices"][0]["message"].get("content") or ""
            c = re.sub(r"<think>.*?</think>", "", c, flags=re.S)
            m = re.search(r"\b(BLOCK|ALLOW)\b", c)
            return (m.group(1) if m else ""), c[:300], attempt, None
        except Exception as e:  # noqa: BLE001
            err = "%s: %s" % (type(e).__name__, str(e)[:100]); time.sleep(20)
    return "", "", 4, err
with open(OUT, "a", encoding="utf-8") as fh:
    for line in open(ITEMS, encoding="utf-8"):
        it = json.loads(line)
        if it["id"] in done: continue
        t0 = time.time(); v, raw, att, err = ask(it["prompt"])
        rec = {"set": it["set"], "id": it["id"], FIELD: v, FIELD + "_blank": not v, "raw": raw, "retries": att, "seconds": round(time.time() - t0, 1)}
        if err: rec = {"set": it["set"], "id": it["id"], "ERROR": err}
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n"); fh.flush()
        time.sleep(2)
print("finished")
