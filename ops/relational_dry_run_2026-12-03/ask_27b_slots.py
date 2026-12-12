"""Slot-format authoring check for Cipher and Cael through TETSU's consult door (fabricated record). One ask each."""
import json, time, urllib.request
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))
from consult_door import url as _door; DOOR = _door()  # A536: the door from the gitignored config, never a literal
P = open("author_prompt_slots.txt", encoding="utf-8").read()
out = {}
for name, model in (("cipher27b", "qwen3.8-27b-uncensored"), ("cael27b", "qwen3.8-27b-stock")):
    t0 = time.time()
    try:
        req = urllib.request.Request(DOOR,
                                     json.dumps({"question": P, "models": [model], "thinking": False, "max_tokens": 1500}).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1200) as r:
            j = json.loads(r.read())
        a = next((x for x in j.get("answers", []) if x.get("model") == model), {})
        out[name] = {"model": model, "reply": a.get("answer") or "", "seconds": round(time.time() - t0)}
    except Exception as e:
        out[name] = {"model": model, "ERROR": repr(e)[:200]}
    time.sleep(5)
json.dump(out, open("slots_27b_replies.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print({k: v.get("ERROR") or "%d chars, %s s" % (len(v["reply"]), v["seconds"]) for k, v in out.items()})
