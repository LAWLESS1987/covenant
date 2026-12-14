"""Stable-brief replay, as registered in PREREG.md (SHA256SUMS). Run from anywhere; it reads Tetsu's real standing
message from the live tree and keeps it on this machine: only its hash and token count are written.

    python replay.py          4 repetitions x 2 conditions, one fresh test server per conversation
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = r"C:\Users\Lawre\covenant"
BIN = os.path.join(LIVE, "tools", "llama", "llama-server.exe")
MODEL = os.path.join(LIVE, "models", "qwen2.5-3b-instruct-q4_k_m.gguf")
PORT, SEED, NPREDICT = 8095, 545, 48
ARGS = [BIN, "-m", MODEL, "--host", "127.0.0.1", "--port", str(PORT), "-c", "8192", "-np", "1", "-t", "5",
        "--cache-ram", "256", "-s", str(SEED), "--no-webui"]
ORDER = [("FRESH", "HELD"), ("HELD", "FRESH"), ("FRESH", "HELD"), ("HELD", "FRESH")]
OUT = os.path.join(HERE, "rows.jsonl")


def http(path, body=None, timeout=300):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (PORT, path), data=data,
                                 headers={"Content-Type": "application/json"}, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def standing_message():
    sys.path.insert(0, LIVE)
    os.chdir(LIVE)
    import covenant_persona as P
    import covenant_unified_v8 as cov
    s = P.compose_system(cov.AGENT_SYSTEM)
    i = s.find("What is true today")
    if i < 0:
        raise SystemExit("no brief in the standing message; nothing to test")
    return s[:i], s[i:]


def fresh_brief(brief, turn):
    """The brief as the current code would give it on turn `turn`: the teacher's queue count up by one per turn,
    the phone check-in minute forward by one per turn. Nothing else changes."""
    b = re.sub(r"teacher's queue: (\d+) row", lambda m: "teacher's queue: %d row" % (int(m.group(1)) + turn), brief)
    b = re.sub(r"(last check-in \d{4}-\d{2}-\d{2}T\d{2}):(\d{2})",
               lambda m: "%s:%02d" % (m.group(1), (int(m.group(2)) + turn) % 60), b)
    return b


def start():
    if subprocess.run(["curl", "-s", "-m", "1", "http://127.0.0.1:%d/health" % PORT], capture_output=True).returncode == 0:
        raise SystemExit("port %d already answers" % PORT)
    p = subprocess.Popen(ARGS, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    t0 = time.monotonic()
    while time.monotonic() - t0 < 180:
        try:
            if http("/health", timeout=2).get("status", "ok") == "ok":
                return p
        except Exception:                                        # noqa: BLE001
            time.sleep(0.3)
    p.kill()
    raise SystemExit("server not ready")


def conversation(rep, cond, stable, brief, questions):
    p = start()
    history, rows = [], []
    t_conv = time.monotonic()
    try:
        for turn, q in enumerate(questions):
            b = brief if cond == "HELD" else fresh_brief(brief, turn)
            system = stable + b
            msgs = [{"role": "system", "content": system}] + history + [{"role": "user", "content": q}]
            t0 = time.monotonic()
            row = {"rep": rep, "cond": cond, "turn": turn + 1, "system_sha256": hashlib.sha256(system.encode()).hexdigest()[:16]}
            try:
                r = http("/v1/chat/completions", {"messages": msgs, "temperature": 0, "seed": SEED, "max_tokens": NPREDICT,
                                                  "cache_prompt": True, "id_slot": 0}, timeout=300)
                ans = r["choices"][0]["message"]["content"]
                tm = r.get("timings") or {}
                row.update(ok=bool(ans.strip()), seconds=round(time.monotonic() - t0, 2), prompt_n=tm.get("prompt_n"),
                           cache_n=tm.get("cache_n"), prompt_ms=tm.get("prompt_ms"), answer_sha256=hashlib.sha256(ans.encode()).hexdigest()[:16])
            except Exception as e:                               # noqa: BLE001
                ans = ""
                row.update(ok=False, error="%s: %s" % (type(e).__name__, str(e)[:200]), seconds=round(time.monotonic() - t0, 2))
            rows.append(row)
            with open(OUT, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")
            history += [{"role": "user", "content": q}, {"role": "assistant", "content": ans}]
    finally:
        p.terminate()
        try:
            p.wait(60)
        except subprocess.TimeoutExpired:
            p.kill()
    return rows, round(time.monotonic() - t_conv, 2)


def main():
    if os.path.exists(OUT):
        raise SystemExit("rows.jsonl exists: no reruns")
    questions = json.load(open(os.path.join(HERE, "questions.json"), encoding="utf-8"))
    stable, brief = standing_message()
    tok = None
    p = start()
    try:
        tok = len(http("/tokenize", {"content": stable + brief})["tokens"])
    finally:
        p.terminate(); p.wait(60)
    meta = {"standing_message_sha256": hashlib.sha256((stable + brief).encode()).hexdigest(), "tokens": tok,
            "brief_chars": len(brief), "fresh_changes_per_turn": "teacher's queue +1, phone check-in minute +1",
            "brief_has_queue_line": "teacher's queue" in brief, "brief_has_checkin_line": "last check-in" in brief}
    json.dump(meta, open(os.path.join(HERE, "meta.json"), "w"), indent=1)
    print(json.dumps(meta))
    summary = []
    for rep, pair in enumerate(ORDER, 1):
        for cond in pair:
            rows, wall = conversation(rep, cond, stable, brief, questions)
            later = [r for r in rows if r["turn"] >= 2]
            s = {"rep": rep, "cond": cond, "wall_s": wall, "evaluated_turns_2_8": sum(r.get("prompt_n") or 0 for r in later),
                 "failed_turns": sum(1 for r in rows if not r["ok"])}
            summary.append(s)
            with open(os.path.join(HERE, "summary.jsonl"), "a", encoding="utf-8") as fh:
                fh.write(json.dumps(s) + "\n")
            print(s, flush=True)


if __name__ == "__main__":
    main()
