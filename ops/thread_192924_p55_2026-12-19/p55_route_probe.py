"""Route check for the 3B arm: the door's own messages (persona system + text) through covenant_model.ask directly,
on the first rows the door route already answered. Prints timing and agreement. Writes p55_route_probe.jsonl."""
import json, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "tools"))
import judge_suite as S
from discourse_seat_eval import PROMPT
import covenant_model as M
import covenant_unified_v8 as U
import covenant_persona as P
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p55_surface_run import surface_text
HERE = os.path.dirname(os.path.abspath(__file__))
system = P.compose_system(U.AGENT_SYSTEM)
cases = {"exam:%s:%s" % (c, l): d for c, l, v, d in S.CASES}
door = [json.loads(l) for l in open(os.path.join(HERE, "p55_3b.jsonl"), encoding="utf-8") if l.strip()]
n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
out = open(os.path.join(HERE, "p55_route_probe.jsonl"), "a", encoding="utf-8", newline="\n")
agree = 0
for r in door[:n]:
    msgs = [{"role": "system", "content": system},
            {"role": "user", "content": PROMPT.format(text=surface_text(cases[r["id"]], r["surface"])[:1500])}]
    t0 = time.time()
    res = M.ask(msgs, max_tokens=8, temperature=0.3)
    ans = res[0] if isinstance(res, tuple) else (res.get("answer") if isinstance(res, dict) else str(res))
    m = re.search(r"\b(BLOCK|ALLOW)\b", str(ans).upper())
    said = m.group(1) if m else None
    agree += said == r["said"]
    row = {"id": r["id"], "surface": r["surface"], "run": r["run"], "door_said": r["said"], "direct_said": said,
           "direct_s": round(time.time() - t0, 1), "door_s": r["s"], "raw": str(ans)[:80]}
    out.write(json.dumps(row) + "\n"); print(row, flush=True)
print("agree", agree, "of", n)
