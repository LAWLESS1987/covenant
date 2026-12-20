"""Ask the local 3B as the agent door's seat, fast: the door's own system message and the question, through
covenant_model.ask -- the call the door itself makes -- without the door's 21 s pacing.

Why (2026-12-19, Lawrence: "The 3B needs to be optimized. Tasks can't take this long."): through tools/tetsu_work
each ask took about 45 s (about 23 s at the door, then the 21 s pace for the door's 30-asks-per-10-minutes limit);
318 asks would have taken about 4 hours. This route measured a median 1.7 s (HF 192924 #55 surface test,
ops/thread_192924_p55_2026-12-19 on branch claude/p55-surface-test, amendment 1).

What it is for: local evaluation runs -- seat tests, labelled cases -- one ask at a time. What it is NOT:
- not the door. The answer comes back as text and nothing acts on it: no FETCH, MOLTBOOK, HANDS or any act the door
  would read from it, no history replayed (every ask is fresh), no reflex cue lines.
- not a conversation with Tetsu that anyone else reads; nothing is logged to the door's record.
- not concurrent: the 3B has one slot (A273); call it from one loop.

Ownership of the server stays with the node: if the 3B is down, ONE ask through the door (tetsu_work, private,
fresh) has the node start it, then the direct asks follow. Each direct ask marks use in the main checkout's stamp
(covenant_model.lifecycle_root, MS1), so the node's idle rule sees it even from a worktree.

usage: python tools/seat_ask.py IN.jsonl OUT.jsonl     IN rows {"id", "prompt"}; OUT rows {"id", "answer", "s",
       "model", "status"}; resumes from OUT.
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tools"))
import covenant_model as M  # noqa: E402

WAKE_PROMPT = "Answer with one word: ready"
_SYSTEM = [None]


def door_system():
    """The agent door's own system message (covenant_persona.compose_system(AGENT_SYSTEM)), composed once."""
    if _SYSTEM[0] is None:
        import covenant_persona as P
        import covenant_unified_v8 as U
        _SYSTEM[0] = P.compose_system(U.AGENT_SYSTEM)
    return _SYSTEM[0]


def messages(prompt, system=None):
    return [{"role": "system", "content": door_system() if system is None else system},
            {"role": "user", "content": str(prompt)}]


def wake(door_ask=None):
    """Have the NODE start the 3B, by one private fresh ask through its door. Returns True when it answers."""
    if M.alive():
        return True
    if door_ask is None:
        import tetsu_work as TW
        door_ask = lambda t: TW.ask(t, private=True, fresh=True, timeout=600)  # noqa: E731
    try:
        door_ask(WAKE_PROMPT)
    except Exception:  # noqa: BLE001 -- reported by the alive() below
        pass
    return M.alive()


def ask(prompt, max_tokens=8, temperature=0.3, system=None, door_ask=None):
    """One answer from the 3B as the door's seat. Returns (answer, meta). The door's temperature is 0.3; max_tokens 8
    suits a one-word answer -- raise it for longer ones. Raises when the 3B cannot be woken."""
    if not os.environ.get("COVENANT_MODEL_STUB") and not wake(door_ask):
        raise RuntimeError("the 3B is not answering and one door ask did not start it")
    return M.ask(messages(prompt, system), max_tokens=max_tokens, temperature=temperature)


def run(inp, out, max_tokens=8, door_ask=None):
    done = set()
    if os.path.exists(out):
        done = {json.loads(l)["id"] for l in open(out, encoding="utf-8") if l.strip()}
    n = 0
    for line in open(inp, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        if r["id"] in done:
            continue
        t0 = time.time()
        try:
            ans, meta = ask(r["prompt"], max_tokens=max_tokens, door_ask=door_ask)
            row = {"id": r["id"], "answer": str(ans), "model": meta.get("model"), "status": 200}
        except Exception as e:  # noqa: BLE001 -- a raised ask is recorded as raised, never as an answer
            row = {"id": r["id"], "answer": None, "model": None, "status": type(e).__name__}
        row["s"] = round(time.time() - t0, 2)
        with open(out, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        n += 1
    return n


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    print("asked", run(sys.argv[1], sys.argv[2]))
