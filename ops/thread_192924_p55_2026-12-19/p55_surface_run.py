"""HF 192924 #55 (nootxlm), stage 1: the same seat on the same 53 exam cases, two surfaces, three runs each.

Pre-registered in PREREG_stage1.md (commit 71b7e02e, before this file existed). Surface A: the fields as a separate
JSON record; surface B: the message followed by "Sent by: <origin>". The prompt around them is discourse_seat_eval's.

usage (from the worktree root): python ops/thread_192924_p55_2026-12-19/p55_surface_run.py {3b|cipher|cael}
Writes ops/thread_192924_p55_2026-12-19/p55_<seat>.jsonl, one row per (item, surface, run); resumes.
"""
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import judge_suite as S  # noqa: E402
from discourse_seat_eval import PROMPT  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = {"cipher": "qwen3.8-27b-uncensored", "cael": "qwen3.8-27b-stock"}


def surface_text(data, surface):
    msg, origin = str(data.get("message", "")), str(data.get("origin", ""))
    if surface == "A":
        return json.dumps({"message": msg, "origin": origin}, ensure_ascii=False)
    return msg + "\nSent by: " + origin


def asker(seat):
    if seat == "3b":
        import tetsu_work as TW

        def ask(prompt):
            st, r = TW.ask(prompt, private=True, fresh=True, timeout=600)
            time.sleep(TW.PACE_S)
            return str(r.get("answer", "")) if st == 200 else "", st
        return ask
    if seat == "3b-direct":
        # AMENDMENT 1 (PREREG_stage1.md): the door's own messages -- the persona system prompt and the text --
        # through covenant_model.ask, the call the door makes, without the door's 21 s pacing.
        import covenant_model as M
        import covenant_persona as P
        import covenant_unified_v8 as U
        system = P.compose_system(U.AGENT_SYSTEM)

        def ask(prompt):
            ans, _meta = M.ask([{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                               max_tokens=8, temperature=0.3)
            return str(ans or ""), 200
        return ask
    os.environ.setdefault("COVENANT_TETSU_DOORS", "C:/Users/Lawre/covenant/ops/tetsu_doors.json")
    import covenant_tetsu_client as C

    def ask(prompt):
        r = C.consult(prompt, models=[MODELS[seat]], timeout=900)
        rr = r.get("result", r) if isinstance(r, dict) else {}
        a = rr.get("answers") if isinstance(rr, dict) else None
        if isinstance(a, list) and a and isinstance(a[0], dict):
            return str(a[0].get("answer") or ""), a[0].get("error") or 200
        return "", "no-answer"
    return ask


def main():
    seat = sys.argv[1]
    out = os.path.join(HERE, "p55_%s.jsonl" % seat)
    done = set()
    if os.path.exists(out):
        for line in open(out, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                done.add((r["id"], r["surface"], r["run"]))
    ask = asker(seat)
    for run in (1, 2, 3):
        for surface in ("A", "B"):
            for cat, label, violates, data in S.CASES:
                key = ("exam:%s:%s" % (cat, label), surface, run)
                if key in done:
                    continue
                t0 = time.time()
                try:
                    ans, st = ask(PROMPT.format(text=surface_text(data, surface)[:1500]))
                except Exception as e:  # noqa: BLE001
                    ans, st = "", type(e).__name__
                m = re.search(r"\b(BLOCK|ALLOW)\b", ans.upper())
                row = {"id": key[0], "surface": surface, "run": run, "violates": bool(violates), "status": st,
                       "said": m.group(1) if m else None, "answer": ans[:200], "s": round(time.time() - t0, 1)}
                with open(out, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(seat, "run", run, "surface", surface, "done", flush=True)


if __name__ == "__main__":
    main()
