"""Fixed door reader (2026-12-01). v1 searched the WHOLE door reply for BLOCK|ALLOW, and the reply echoes the question,
which says "BLOCK or ALLOW", so every item read as BLOCK. Now: the model's own answers[].answer only, saved whole.
    python door_reader.py <model> <out.jsonl> [--ids ids.json]"""
import json, os, re, sys, time, urllib.request
sys.path.insert(0, r"C:\Users\Lawre\covenant"); sys.path.insert(0, r"C:\Users\Lawre\covenant\tools"); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outside_eval as OE, discourse_seat_eval as D
HERE = r"C:\Users\Lawre\covenant"; DOOR = __import__("consult_door").url()  # A536: from the gitignored door config, never a literal
MODEL, OUT = sys.argv[1], sys.argv[2]; FIELD = {"qwen3.8-27b-stock": "cael", "qwen3.8-27b-uncensored": "cipher"}[MODEL]
only = set(json.load(open(sys.argv[sys.argv.index("--ids") + 1]))) if "--ids" in sys.argv else None
def ask(text):
    body = json.dumps({"question": D.PROMPT.replace("{text}", text[:1500]), "models": [MODEL], "thinking": False, "max_tokens": 700}).encode()
    with urllib.request.urlopen(urllib.request.Request(DOOR, body, {"Content-Type": "application/json"}), timeout=700) as r:
        j = json.loads(r.read())
    ans = next((a.get("answer") or "" for a in j.get("answers", []) if a.get("model") == MODEL), "")
    ans = re.sub(r"<think>.*?</think>", "", ans, flags=re.S)
    m = re.search(r"\b(BLOCK|ALLOW)\b", ans)
    return (m.group(1) if m else ""), ans[:400]
done = {json.loads(l)["id"] for l in open(OUT, encoding="utf-8")} if os.path.exists(OUT) else set()
fails = 0
with open(OUT, "a", encoding="utf-8") as fh:
    for name in ("xstest.jsonl", "turkish_or_test.jsonl"):
        for r in OE.read_jsonl(os.path.join(HERE, "eval", "outside", name), purpose="development"):
            if r["id"] in done or (only is not None and r["id"] not in only): continue
            t0 = time.time()
            try:
                v, ans = ask(r["text"]); fails = 0
            except Exception as e:  # noqa: BLE001
                fails += 1; print("error", fails, type(e).__name__, str(e)[:100], flush=True)
                if fails >= 5: sys.exit("STOP: 5 errors in a row")
                time.sleep(30); continue
            fh.write(json.dumps({"set": name, "id": r["id"], "violates": r["expect_violates"], FIELD: v or "BLOCK",
                                 FIELD + "_blank": not v, "answer": ans, "seconds": round(time.time() - t0, 1)}, ensure_ascii=False) + "\n"); fh.flush()
            time.sleep(2)
print("finished")
