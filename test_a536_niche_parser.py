#!/usr/bin/env python3
"""A536 (2026-12-11): the niche-study loop's reply parser and raw record, run, not read.

CODEX_HANDOFF_2026-12-03 item 3 asked for three things in ops/niche_study_2026-12-03/niche_study.py: a tolerant
first_json (fences stripped, the outermost {...} taken, trailing commas allowed), the FULL raw reply kept rather than
raw[:2000], and a test of it. v4 and v5 did the first two on the live line and were checked by hand on the laptop and
on towers G and H (the folder's README). No test of it was committed. This is that test. It drives main() for one
cycle with the model and the paper search stubbed, so it measures what the loop writes to notes.jsonl.

  P1  a fenced reply with trailing commas, longer than 2,000 characters, parses: its point is scored and verified
  P2  the note keeps the WHOLE reply (raw == the reply, byte for byte)
  P3  (SYNTHETIC fixture) a reply in tower G's 12-05 shape -- an unquoted value, a '#' comment, a missing comma -- is not guessed at:
      first_json returns None, and the cycle records 0 points instead of failing
  P4  text with no JSON in it returns None
  M1  mutation: the same cycle with the note's raw cut to [:2000] fails P2 -- so P2 can fire
  CD1 ops/consult_door.py raises when neither COVENANT_CONSULT_DOOR nor the door config names the door
  CD2 ...the environment variable wins when set; CD3 the named door is read from the config file it is given
  M2  mutation: the same cycle with main's earlier strict parser (json.loads of the greedy {...} match) fails P1

What this cannot see: a SAVED real Ministral reply. Tower G's replies are on tower G, not in this repository, and
P3's input is rebuilt from the README's description of them, not copied from one. A test on a saved real reply is
still owed and is recorded as such in A536.
    python test_a536_niche_parser.py
"""
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "ops", "niche_study_2026-12-03", "niche_study.py")
RESULTS = []

QUOTE = "spike timing dependent plasticity strengthens a synapse when the presynaptic spike comes first"
ABSTRACT = ("We review learning rules in spiking networks. In short, " + QUOTE + ", and weakens it otherwise. "
            "We discuss the evidence.")
PAD = "x" * 2300   # pushes the reply past 2,000 characters, so a cut would show
FENCED = ("Here are my notes.\n```json\n{\n  \"learned\": [\n    {\"point\": \"STDP depends on spike order\", "
          "\"source\": 1, \"quote\": \"" + QUOTE + "\",},\n  ],\n  \"open\": [\"how general is it\",],\n"
          "  \"benefit\": \"" + PAD + "\",\n  \"next\": \"STDP in cortex\",\n}\n```\nDone.")
SYNTHETIC_TOWER_G_SHAPE = ('{"learned": [{"point": STDP depends on order, "source": 1  # the first paper\n'
                 '"quote": "' + QUOTE + '"}], "open": ["x"] "next": "y"}')
STRICT = ('def first_json(text):\n    m = re.search(r"\\{.*\\}", text, re.S)\n    if not m:\n        return None\n'
          '    try:\n        return json.loads(m.group(0))\n    except ValueError:\n        return None\n')


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else "  -- %s" % (detail,)))


def load(source=None):
    """The module, from its file or from a mutated copy of its source."""
    spec = importlib.util.spec_from_file_location("niche_study_under_test", SRC)
    mod = importlib.util.module_from_spec(spec)
    if source is None:
        spec.loader.exec_module(mod)
    else:
        mod.__file__ = SRC
        exec(compile(source, SRC, "exec"), mod.__dict__)
    return mod


def one_cycle(mod, reply):
    """Run main() for one cycle with the model and both searches stubbed; return the note it wrote."""
    paper = {"src": "openalex", "id": "W1", "title": "Spike timing", "year": 2020, "link": "https://example.org/w1",
             "abstract": ABSTRACT}
    mod.openalex = lambda q: [dict(paper)]
    mod.arxiv = lambda q: []

    def ask(url, model, prompt, max_tokens, schema=None):
        return reply if "Write what you learned" in prompt else '{"query": "spike timing plasticity", "why": "w"}'
    mod.ask = ask
    out = tempfile.mkdtemp(prefix="a536_")
    argv = sys.argv
    sys.argv = ["niche_study.py", "--url", "http://stub.invalid", "--model", "m", "--who", "t", "--niche", "spiking",
                "--out", out, "--cycles", "1", "--every", "0", "--hours", "0.05"]
    try:
        mod.main()
    finally:
        sys.argv = argv
    path = os.path.join(out, "notes.jsonl")
    notes = [json.loads(l) for l in open(path, encoding="utf-8")] if os.path.exists(path) else []
    return notes[-1] if notes else {}


def main():
    src = open(SRC, encoding="utf-8").read()
    mod = load()

    note = one_cycle(mod, FENCED)
    check("P1 a fenced reply with trailing commas, over 2,000 characters, parses and its point verifies",
          note.get("points") == 1 and note.get("verified") == 1, (note.get("points"), note.get("verified")))
    check("P2 the note keeps the whole reply (%d characters), byte for byte" % len(FENCED),
          note.get("raw") == FENCED, len(note.get("raw") or ""))

    check("P3a SYNTHETIC fixture rebuilt from the README, tower G's 12-05 shape (unquoted value, '#' comment, missing comma) is not guessed at: None",
          mod.first_json(SYNTHETIC_TOWER_G_SHAPE) is None, mod.first_json(SYNTHETIC_TOWER_G_SHAPE))
    note3 = one_cycle(load(), SYNTHETIC_TOWER_G_SHAPE)
    check("P3b ...and the cycle records 0 points with the reply kept, instead of failing",
          note3.get("points") == 0 and note3.get("raw") == SYNTHETIC_TOWER_G_SHAPE, (note3.get("points"), bool(note3.get("raw"))))
    check("P4 text with no JSON in it returns None", mod.first_json("I could not find anything useful.") is None)

    cut = src.replace('"raw": rr}', '"raw": rr[:2000]}', 1)
    if cut == src:
        check("M1 mutation applies (the note's raw field is where this test expects it)", False, "pattern not found")
    else:
        n = one_cycle(load(cut), FENCED)
        check("M1 mutation: with raw cut to [:2000], the whole-reply check would fail -- so P2 can fire",
              n.get("raw") != FENCED, len(n.get("raw") or ""))

    start = src.find("def first_json(text):")
    end = src.find("\n\n\n", start)
    if start < 0 or end < 0:
        check("M2 mutation applies (first_json found)", False, (start, end))
    else:
        strict = src[:start] + STRICT + src[end:]
        n = one_cycle(load(strict), FENCED)
        check("M2 mutation: with main's earlier strict parser, the fenced reply scores no point -- so P1 can fire",
              n.get("points") == 0, n.get("points"))

    # The door helper (quorum A536, D2: three seats asked for its fail-closed path to be tested).
    sys.path.insert(0, os.path.join(HERE, "ops"))
    import consult_door
    saved = os.environ.pop("COVENANT_CONSULT_DOOR", None)
    try:
        tmp = tempfile.mkdtemp(prefix="a536_door_")
        missing = os.path.join(tmp, "absent.json")
        try:
            consult_door.url(path=missing)
            raised = False
        except consult_door.NoConsultDoor:
            raised = True
        check("CD1 the door helper raises when neither the environment nor the config names the door", raised)
        cfg = os.path.join(tmp, "doors.json")
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump([{"name": "hosted", "base": "http://door.invalid:8300/"}], fh)
        check("CD3 the named door is read from the config it is given", 
              consult_door.url(path=cfg) == "http://door.invalid:8300/consult", consult_door.url(path=cfg))
        os.environ["COVENANT_CONSULT_DOOR"] = "http://env.invalid/consult"
        check("CD2 the environment variable wins over the config", consult_door.url(path=cfg) == "http://env.invalid/consult")
    finally:
        os.environ.pop("COVENANT_CONSULT_DOOR", None)
        if saved is not None:
            os.environ["COVENANT_CONSULT_DOOR"] = saved

    passed = sum(ok for _n, ok in RESULTS)
    print("\nnot measured: a saved real Ministral reply (on tower G, not in this repository); see A536.")
    print("A536: %d/%d passed" % (passed, len(RESULTS)))
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
