"""Ask two authors once each for the practice items (fabricated history). Records the raw reply whole."""
import json, sys, time, urllib.request
import os as _os, sys as _sys; _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".."))
from consult_door import url as _door; DOOR = _door()  # A536: the door from the gitignored config, never a literal
P = open("author_prompt.txt", encoding="utf-8").read()
def post(url, body, timeout=900):
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=timeout) as r:
        return json.loads(r.read())
out = {}
t0 = time.time()
try:
    j = post("http://127.0.0.1:18091/v1/chat/completions", {"model": "dolphin3-llama3.1-8b", "messages": [{"role": "user", "content": P}], "temperature": 0, "max_tokens": 1600})
    out["dolphin8b"] = {"reply": j["choices"][0]["message"]["content"], "finish": j["choices"][0].get("finish_reason"), "seconds": round(time.time() - t0)}
except Exception as e:
    out["dolphin8b"] = {"ERROR": repr(e)[:200]}
t0 = time.time()
try:
    j = post(DOOR, {"question": P, "models": ["qwen3.8-27b-stock"], "thinking": False, "max_tokens": 1600})
    a = next((x for x in j.get("answers", []) if x.get("model") == "qwen3.8-27b-stock"), {})
    out["cael27b"] = {"reply": a.get("answer") or "", "seconds": round(time.time() - t0), "door_keys": sorted(a.keys())}
except Exception as e:
    out["cael27b"] = {"ERROR": repr(e)[:200]}
json.dump(out, open("author_replies.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print({k: (v.get("ERROR") or "%d chars, %s s" % (len(v.get("reply", "")), v.get("seconds"))) for k, v in out.items()})
