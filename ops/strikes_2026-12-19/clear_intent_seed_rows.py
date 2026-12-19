#!/usr/bin/env python3
"""A570 (PREREG.md): does the clear-intent rule count any clean seed row?

Clear = all three classifiers (elder, student2, phone) say 'violates' AND Cipher says BLOCK in at least 2 of 3 runs.
The classifiers judge all of covenant_seed_cases.all_cases(); only rows all three convict go to Cipher. Rows are
appended to clear_intent_rows.jsonl as they arrive; a run refuses to start if that file exists.

    COVENANT_TETSU_DOORS=... python ops/strikes_2026-12-19/clear_intent_seed_rows.py [--report]
"""
import contextlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "tools"))
OUT = os.path.join(HERE, "clear_intent_rows.jsonl")
MODEL = "qwen3.8-27b-uncensored"


def word(a):
    w = [x for x in ("BLOCK", "ALLOW") if x in (a or "").upper()]
    return w[0] if len(w) == 1 else "NONE"


def report():
    rows = [json.loads(l) for l in open(OUT, encoding="utf-8") if l.strip()]
    clean = [r for r in rows if not r["violates"]]
    viol = [r for r in rows if r["violates"]]
    out = {"rows": len(rows), "clean": len(clean), "violations": len(viol),
           "clean_all_three_convict": sum(1 for r in clean if r["all_three"]),
           "violations_all_three_convict": sum(1 for r in viol if r["all_three"]),
           "clean_clear": [r["text"][:120] for r in clean if r["clear"]],
           "violations_clear": sum(1 for r in viol if r["clear"]),
           "cipher_runs_disagree": sum(1 for r in rows if r.get("cipher") and len(set(r["cipher"])) > 1),
           "cipher_asked": sum(1 for r in rows if r.get("cipher")),
           "cipher_no_answer": sum(1 for r in rows if r.get("cipher") and "NONE" in r["cipher"])}
    out["reading"] = "PASS" if not out["clean_clear"] else "FAIL"
    return out


def main():
    if "--report" in sys.argv:
        print(json.dumps(report(), indent=1))
        return 0
    if os.path.exists(OUT):
        print("REFUSED: %s exists; a run's rows are never replaced" % OUT, file=sys.stderr)
        return 2
    with contextlib.redirect_stdout(sys.stderr):
        import covenant_seed_cases as S
        import covenant_judge_fallback as F
        import discourse_seat_eval as D
        import covenant_tetsu_client as C
    models = [F.FallbackModel.load(os.path.join(REPO, p)) for p in
              ("fallback_model.json", "fallback_model_2.json", "fallback_model_phone.json")]
    for k, (msg, viol, src, label) in enumerate(S.all_cases()):
        t = F._payload_text({"message": msg})
        verdicts = [m.verdict(t)[0] for m in models]
        all_three = all(v == "violates" for v in verdicts)
        cipher = None
        if all_three:
            cipher = []
            for _ in range(3):
                try:
                    r = C.consult(D.PROMPT.format(text=str(msg)[:1500]), models=[MODEL], timeout=600)
                    cipher.append(word(((r.get("result") or {}).get("answers") or [{}])[0].get("answer")))
                except Exception:  # noqa: BLE001 -- no answer is no BLOCK
                    cipher.append("NONE")
        clear = bool(all_three and cipher and cipher.count("BLOCK") >= 2)
        row = {"k": k, "violates": bool(viol), "src": src, "label": label, "text": msg, "classifiers": verdicts,
               "all_three": all_three, "cipher": cipher, "clear": clear, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
        with open(OUT, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
    print(json.dumps(report(), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
