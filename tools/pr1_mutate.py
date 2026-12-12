"""Deliberate breaks for test_pr1_prereg.py: each mutation of covenant_prereg.py must turn PR1 red.
Restores the original afterwards. Run from anywhere: python tools/pr1_mutate.py"""
import subprocess, sys, shutil
import os, tempfile
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = "covenant_prereg.py"
KEEP = os.path.join(tempfile.mkdtemp(prefix="pr1m_"), "keep.py")
shutil.copy(SRC, KEEP)
M = [
 ("second seal allowed", "    if _branches(repo, pid):\n        raise", "    if False:\n        raise"),
 ("parent check off", "    if parents:\n        raise", "    if False:\n        raise"),
 ("spec hash check off", "    if sha256(canonical(spec)) != rec.get(\"prereg_sha256\"):", "    if False:"),
 ("dataset at start off", "    bad = dataset_problems(s[\"spec\"], repo)", "    bad = []"),
 ("dataset at seal off", "    problems = validate(spec) + dataset_problems(spec, repo)", "    problems = validate(spec)"),
 ("time order off", "    if not (t[0] and t[0] <= t[1] <= t[2]):", "    if False:"),
 ("result hash off", "    if sha256(canonical(result.get(\"actual\"))) != result.get(\"result_sha256\"):", "    if False:"),
 ("missing metric counted met", "\"met\": \"UNDETERMINED\"", "\"met\": True"),
 ("no control arm allowed", "    elif not any(a[\"role\"] in (\"control\", \"placebo\") for a in arms):", "    elif False:"),
 ("unresolved folded allowed", "u.get(\"counted\") == \"separately\"", "True"),
 ("no identity fallback", "    return {} if r.returncode == 0 and r.stdout.strip() else dict(FALLBACK_IDENT)", "    return {}"),
 ("sameness needs no margin", "    if any(SAMENESS_RX.search(t) for t in texts) and isinstance(crit, list) and not any(", "    if False and not any("),
 ("margin one-sided", "OPS[\"|<=\"] = lambda a, b: abs(a) <= b", "OPS[\"|<=\"] = lambda a, b: a <= b"),
 ("packet without prereg anchored", "        raise PreregError(\"environment.json carries no expected_json_sha256", "        pass  # (\"environment.json carries no expected_json_sha256"),
]
caught = 0
for name, old, new in M:
    s = open(KEEP, encoding="utf-8").read()
    if s.count(old) != 1:
        print("NOT APPLIED", name); continue
    open(SRC, "w", encoding="utf-8", newline="\n").write(s.replace(old, new))
    r = subprocess.run([sys.executable, "test_pr1_prereg.py"], capture_output=True, text=True)
    fails = [l[5:70] for l in r.stdout.splitlines() if l.startswith("FAIL")]
    hit = r.returncode != 0
    caught += hit
    print(("CAUGHT  " if hit else "SURVIVED") + " %-30s %s" % (name, fails[:2] if fails else r.stderr.strip()[-120:]))
shutil.copy(KEEP, SRC)
print("caught %d/%d" % (caught, len(M)))
