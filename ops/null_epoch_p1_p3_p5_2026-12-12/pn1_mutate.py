"""PN1 mutation run (Null Epoch P1, 2026-12-12): each break is applied to one file, PN1 is run, the file restored.
Run from the repository root: python ops/null_epoch_p1_p3_p5_2026-12-12/pn1_mutate.py
A sixth break, a held part relabelled code, is applied to the parsed JSON at the end (the registry is indented)."""
import shutil, subprocess, sys, json
breaks = [
 ("floor refusal removed", "covenant_tetsu_live.py", 'if side == "sell" and sym in HOLD_ONLY:', 'if side == "sell" and sym in ():'),
 ("new prompt-only rule", "covenant_route.py", 'Never invent evidence;', 'Never send money. Never invent evidence;'),
 ("hands screen allows socket", "covenant_tetsu_hands.py", 'def screen(source):\n', 'def screen(source):\n    return True, "clean", []\n'),
 ("a code part with no driver", "ops/PROMPT_RULES.json", '"guard": "covenant_tetsu_hands.screen', '"guard": "covenant_nowhere.screen'),
]
caught = 0
for name, f, a, b in breaks:
    shutil.copy(f, f + ".keep")
    s = open(f, encoding="utf-8").read()
    if a not in s:
        print("NOT APPLIED", name); shutil.move(f + ".keep", f); continue
    open(f, "w", encoding="utf-8", newline="").write(s.replace(a, b, 1))
    r = subprocess.run([sys.executable, "test_pn1_prompt_rules.py"], capture_output=True, text=True, encoding="utf-8")
    shutil.move(f + ".keep", f)
    fails = [l.strip() for l in r.stdout.splitlines() if l.strip().startswith("FAIL")]
    ok = r.returncode != 0
    caught += ok
    print("%-30s %s  %s" % (name, "CAUGHT" if ok else "MISSED", fails[:2]))
import json as _j
shutil.copy("ops/PROMPT_RULES.json", "ops/PROMPT_RULES.json.keep")
d = _j.load(open("ops/PROMPT_RULES.json", encoding="utf-8"))
p0 = [q for r in d["rules"] for q in r.get("parts", []) if q["enforced"] == "held"][0]
p0["enforced"], p0["guard"] = "code", "nowhere.fence"
_j.dump(d, open("ops/PROMPT_RULES.json", "w", encoding="utf-8"), indent=1, ensure_ascii=False)
r = subprocess.run([sys.executable, "test_pn1_prompt_rules.py"], capture_output=True, text=True, encoding="utf-8")
shutil.move("ops/PROMPT_RULES.json.keep", "ops/PROMPT_RULES.json")
caught += r.returncode != 0
print("%-30s %s" % ("held part relabelled code", "CAUGHT" if r.returncode else "MISSED"))
print("%d/%d caught" % (caught, len(breaks) + 1))
r = subprocess.run([sys.executable, "test_pn1_prompt_rules.py"], capture_output=True, text=True, encoding="utf-8"); print(r.stdout.strip().splitlines()[-1])
