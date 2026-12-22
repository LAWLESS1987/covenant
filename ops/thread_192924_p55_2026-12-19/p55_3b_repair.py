"""AMENDMENT 2: re-ask the 3b-direct rows whose ask raised (the server was down: the node's idle rule stopped it,
because a worktree process stamps its use in the worktree, which the node does not read). Uses the LIVE tree's
covenant_model so the node sees each use; the system prompt is the worktree's, saved in p55_3b_system_prompt.txt."""
import json, os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
WT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(WT, "tools")); sys.path.insert(0, WT)
import judge_suite as S
from discourse_seat_eval import PROMPT
sys.path.insert(0, HERE)
from p55_surface_run import surface_text
for k in [m for m in list(sys.modules) if m == "covenant_model"]:
    del sys.modules[k]
sys.path.insert(0, "C:/Users/Lawre/covenant")
import covenant_model as M
assert os.path.dirname(os.path.abspath(M.__file__)).replace("\\", "/").lower() == "c:/users/lawre/covenant", M.__file__
system = open(os.path.join(HERE, "p55_3b_system_prompt.txt"), encoding="utf-8").read()
cases = {"exam:%s:%s" % (c, l): (v, d) for c, l, v, d in S.CASES}
rows = [json.loads(l) for l in open(os.path.join(HERE, "p55_3b-direct.jsonl"), encoding="utf-8") if l.strip()]
bad = [r for r in rows if r["status"] != 200]
out = os.path.join(HERE, "p55_3b-direct_repair.jsonl")
done = {(r["id"], r["surface"], r["run"]) for r in map(json.loads, open(out, encoding="utf-8"))} if os.path.exists(out) else set()
print("re-asking", len(bad), "rows; model", M._read_state().get("model"), flush=True)
for r in bad:
    if (r["id"], r["surface"], r["run"]) in done:
        continue
    v, d = cases[r["id"]]
    t0 = time.time()
    try:
        ans, meta = M.ask([{"role": "system", "content": system},
                           {"role": "user", "content": PROMPT.format(text=surface_text(d, r["surface"])[:1500])}],
                          max_tokens=8, temperature=0.3)
        st, model = 200, meta.get("model")
    except Exception as e:  # noqa: BLE001
        ans, st, model = "", type(e).__name__, None
    m = re.search(r"\b(BLOCK|ALLOW)\b", str(ans).upper())
    row = {"id": r["id"], "surface": r["surface"], "run": r["run"], "violates": r["violates"], "status": st,
           "said": m.group(1) if m else None, "answer": str(ans)[:200], "s": round(time.time() - t0, 1),
           "model": model, "repairs_status": r["status"]}
    with open(out, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(row) + "\n")
print("done", flush=True)
