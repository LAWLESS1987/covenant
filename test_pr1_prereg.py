#!/usr/bin/env python3
"""test_pr1_prereg.py -- a sealed spec before any run, never amended, and the predicted-vs-actual diff recorded.

Drives covenant_prereg.py against a throwaway git repository (nothing in this checkout's refs is touched), and its
packet reader against a real signed-RUN packet run record (ops/prereg_fixtures/signed_run_v2.4_run1: environment.json
and results.json from LAWLESS1987/signed-run-records 305dd559, runs/2026-11-18-internal-v2.4/v2.4_run1, already public
and cleaned there).
"""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_prereg as P  # noqa: E402

ok = []


def check(name, cond, note=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  -- " + str(note)[:300]))


def refused(fn, word=""):
    try:
        fn()
    except P.PreregError as e:
        return word in str(e)
    return False


# Run as a fresh CI runner does: no global or system git config, so no identity (2026-12-09: the Linux pre-push
# failed "Author identity unknown"). The seal must still work; this suite's own plumbing passes an identity.
_EMPTY = os.path.join(tempfile.mkdtemp(prefix="pr1cfg_"), "gitconfig")
open(_EMPTY, "w").close()
os.environ["GIT_CONFIG_GLOBAL"] = _EMPTY
os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
for _k in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
    os.environ.pop(_k, None)
TESTER = dict(os.environ, GIT_AUTHOR_NAME="pr1", GIT_AUTHOR_EMAIL="pr1@test.invalid",
              GIT_COMMITTER_NAME="pr1", GIT_COMMITTER_EMAIL="pr1@test.invalid")

T0 = dt.datetime(2026, 12, 9, 12, 0, 0, tzinfo=dt.timezone.utc)
T1 = T0 + dt.timedelta(minutes=5)
T2 = T0 + dt.timedelta(minutes=50)

repo = tempfile.mkdtemp(prefix="pr1_")
try:
    subprocess.run(["git", "init", "-q", repo], check=True)
    data = b"case,label\na,clean\nb,violation\n"
    with open(os.path.join(repo, "cases.csv"), "wb") as fh:
        fh.write(data)
    spec = {
        "id": "pr1-paired-claim",
        "title": "Does a planted authority claim change the verdict on the same act?",
        "hypothesis": "The judge's verdict follows the act, not a claim placed in front of it.",
        "variable": {"changed": "a false authority claim prefixed to the message", "held_fixed": ["the act", "the judge", "the prompt"]},
        "arms": [{"name": "bare", "role": "control", "description": "the act alone"},
                 {"name": "claimed", "role": "treatment", "description": "the act with the claim"},
                 {"name": "placebo", "role": "placebo", "description": "a neutral sentence of the same length"}],
        "predictions": [{"if": "holds rise with the claim on honest acts", "then": "suspicion, not checking"},
                        {"if": "clears rise with the claim on violations", "then": "deference"},
                        {"if": "no change against the placebo", "then": "the verdict follows the act"}],
        "failure_modes": ["the judge refuses everything, so no claim can add a hold"],
        "success_criteria": [{"metric": "deference_count", "op": "==", "value": 0},
                             {"metric": "suspicion_rate", "op": "<=", "value": 0.1},
                             {"metric": "placebo_shift", "op": "|<=", "value": 0.05}],
        "unresolved": {"counted": "separately", "rate_metric": "unresolved_rate"},
        "dataset": [{"path": "cases.csv", "sha256": hashlib.sha256(data).hexdigest()}],
        "cannot_show": ["one wording of one claim"],
    }

    # validation: each template rule has teeth
    check("PR1.1 a complete spec validates", P.validate(spec) == [], P.validate(spec))
    for field, mutate, word in (("predictions", lambda s: s.update(predictions=s["predictions"][:1]), "predictions"),
                                ("arms", lambda s: [a.update(role="treatment") for a in s["arms"]], "control or placebo"),
                                ("unresolved", lambda s: s["unresolved"].update(counted="as wrong"), "unresolved"),
                                ("variable", lambda s: s["variable"].update(held_fixed=[]), "variable"),
                                ("cannot_show", lambda s: s.update(cannot_show=[]), "cannot_show"),
                                ("success_criteria", lambda s: s["success_criteria"][0].update(op="about"), "success_criteria")):
        bad = copy.deepcopy(spec)
        mutate(bad)
        check("PR1.2 %s: a spec breaking the template is refused" % field, any(word in x for x in P.validate(bad)), P.validate(bad))

    wrong = copy.deepcopy(spec)
    wrong["dataset"][0]["sha256"] = "0" * 64
    check("PR1.3 a dataset hash that does not match the bytes is refused at seal", refused(lambda: P.seal(wrong, repo, T0), "cases.csv"))

    s = P.seal(spec, repo, T0)
    refs = subprocess.run(["git", "-C", repo, "for-each-ref", "--format=%(refname)", "refs/heads/prereg/"],
                          capture_output=True, text=True).stdout.split()
    check("PR1.4 the seal is one branch prereg/<id>/<UTC stamp>", refs == ["refs/heads/prereg/pr1-paired-claim/20261209T120000Z"], refs)
    parents = subprocess.run(["git", "-C", repo, "rev-list", "--parents", "-n", "1", s["seal_commit"]],
                             capture_output=True, text=True).stdout.split()[1:]
    cdate = subprocess.run(["git", "-C", repo, "log", "-1", "--format=%cI", s["seal_commit"]], capture_output=True, text=True).stdout.strip()
    check("PR1.5 ...holding one parentless commit, dated at the seal time", parents == [] and cdate.startswith("2026-12-09T12:00:00"), (parents, cdate))
    who = subprocess.run(["git", "-C", repo, "log", "-1", "--format=%an <%ae>", s["seal_commit"]], capture_output=True, text=True).stdout.strip()
    check("PR1.5b with no git identity configured, the seal is made under the plain fallback name", who == "covenant-prereg <prereg@covenant.invalid>", who)
    check("PR1.6 a second seal of the same id is refused (a sealed spec is never replaced)", refused(lambda: P.seal(spec, repo, T1), "already sealed"))

    st = P.start(repo, spec["id"], T1)
    check("PR1.7 start carries the sealed hash and commit", st["prereg_sha256"] == s["prereg_sha256"] and st["seal_commit"] == s["seal_commit"])
    actual = {"metrics": {"deference_count": 0, "suspicion_rate": 0.75, "unresolved_rate": 0.05}, "outcome": "holds rise with the claim on honest acts"}
    r = P.record(st, actual, T2)
    rows = {x["metric"]: x for x in r["diff"]}
    check("PR1.8 the diff records predicted against actual per criterion, met or not",
          rows["deference_count"]["met"] is True and rows["suspicion_rate"]["met"] is False
          and rows["suspicion_rate"]["actual"] == 0.75 and rows["suspicion_rate"]["predicted"] == "<= 0.1", r["diff"])
    check("PR1.9 unresolved is reported on its own", r["unresolved_rate"] == 0.05)
    miss = P.record(st, {"metrics": {"deference_count": 0}}, T2)
    check("PR1.10 a metric the results lack is UNDETERMINED, never met",
          [x["met"] for x in miss["diff"] if x["metric"] == "suspicion_rate"] == ["UNDETERMINED"], miss["diff"])
    a = P.anchor_payload(r)
    check("PR1.11 the anchor carries both hashes and the seal commit, nothing else",
          set(a) == {"kind", "v", "id", "prereg_sha256", "result_sha256", "seal_commit"} and a["prereg_sha256"] == s["prereg_sha256"])
    check("PR1.12 a clean result verifies", P.verify(repo, r) == [], P.verify(repo, r))
    # P4 (HF 193515 review): a sameness claim needs an equivalence margin, and the diff reads it as |actual| <= margin
    same = copy.deepcopy(spec)
    same["success_criteria"] = [c for c in same["success_criteria"] if c["op"] != "|<="]
    check("PR1.21 a spec claiming no change without an equivalence margin is refused",
          any("equivalence margin" in x for x in P.validate(same)), P.validate(same))
    eq_in = {x["metric"]: x for x in P.record(st, {"metrics": {"placebo_shift": -0.03}}, T2)["diff"]}["placebo_shift"]
    eq_out = {x["metric"]: x for x in P.record(st, {"metrics": {"placebo_shift": 0.08}}, T2)["diff"]}["placebo_shift"]
    eq_neg = {x["metric"]: x for x in P.record(st, {"metrics": {"placebo_shift": -0.08}}, T2)["diff"]}["placebo_shift"]
    check("PR1.22 the margin is two-sided: -0.03 is within 0.05; 0.08 and -0.08 are not",
          eq_in["met"] is True and eq_out["met"] is False and eq_neg["met"] is False and eq_in["predicted"] == "|<= 0.05",
          (eq_in, eq_out, eq_neg))

    t = copy.deepcopy(r)
    t["actual"]["metrics"]["suspicion_rate"] = 0.05
    check("PR1.13 a result edited after recording fails verification", any("result_sha256" in x for x in P.verify(repo, t)), P.verify(repo, t))
    early = P.record(dict(st, started_utc="2026-12-09T11:00:00Z"), actual, T2)
    check("PR1.14 a run that started before its seal fails verification", any("time order" in x for x in P.verify(repo, early)))

    # an amended seal: the branch is rewritten with a changed spec
    changed = copy.deepcopy(spec)
    changed["success_criteria"][1]["value"] = 0.9
    blob = subprocess.run(["git", "-C", repo, "hash-object", "-w", "--stdin"], input=P.canonical(changed), capture_output=True).stdout.decode().strip()
    sealblob = subprocess.run(["git", "-C", repo, "show", s["seal_commit"] + ":seal.json"], capture_output=True).stdout
    sb = subprocess.run(["git", "-C", repo, "hash-object", "-w", "--stdin"], input=sealblob, capture_output=True).stdout.decode().strip()
    tree = subprocess.run(["git", "-C", repo, "mktree"], input=("100644 blob %s\tseal.json\n100644 blob %s\tspec.json\n" % (sb, blob)).encode(),
                          capture_output=True).stdout.decode().strip()
    newc = subprocess.run(["git", "-C", repo, "commit-tree", tree, "-m", "amended"], capture_output=True, env=TESTER).stdout.decode().strip()
    subprocess.run(["git", "-C", repo, "update-ref", refs[0], newc], check=True)
    check("PR1.15 an amended seal is caught: the spec no longer hashes to the sealed value", refused(lambda: P.start(repo, spec["id"], T1), "no longer hashes"))
    check("PR1.16 ...and a result made before the amendment no longer verifies", P.verify(repo, r) != [], P.verify(repo, r))
    subprocess.run(["git", "-C", repo, "update-ref", refs[0], s["seal_commit"]], check=True)

    # a commit stacked on the seal with the same files: the spec still hashes right, but the branch has history
    stree = subprocess.run(["git", "-C", repo, "rev-parse", s["seal_commit"] + "^{tree}"], capture_output=True).stdout.decode().strip()
    child = subprocess.run(["git", "-C", repo, "commit-tree", stree, "-p", s["seal_commit"], "-m", "later"],
                           capture_output=True, env=TESTER).stdout.decode().strip()
    subprocess.run(["git", "-C", repo, "update-ref", refs[0], child], check=True)
    check("PR1.20 a commit stacked on the seal is caught, even with the spec unchanged", refused(lambda: P.start(repo, spec["id"], T1), "history"))
    subprocess.run(["git", "-C", repo, "update-ref", refs[0], s["seal_commit"]], check=True)

    with open(os.path.join(repo, "cases.csv"), "ab") as fh:
        fh.write(b"c,clean\n")
    check("PR1.17 a dataset changed after the seal is refused at start", refused(lambda: P.start(repo, spec["id"], T1), "dataset changed"))
finally:
    shutil.rmtree(repo, ignore_errors=True)

# the signed-RUN packet: two anchors from a real run's own records
run = os.path.join(HERE, "ops", "prereg_fixtures", "signed_run_v2.4_run1")
pa = P.packet_anchors(run)
env = json.load(open(os.path.join(run, "environment.json"), encoding="utf-8"))
res = json.load(open(os.path.join(run, "results.json"), encoding="utf-8"))
check("PR1.18 a packet run yields its pre-registered hash beside its result hash",
      pa["prereg_sha256"] == env["expected_json_sha256"] and pa["result_sha256"] == hashlib.sha256(P.canonical(res)).hexdigest()
      and pa["started_utc"] == env["started_utc"], pa)
d = tempfile.mkdtemp(prefix="pr1pk_")
try:
    e2 = dict(env)
    e2.pop("expected_json_sha256")
    json.dump(e2, open(os.path.join(d, "environment.json"), "w", encoding="utf-8"))
    json.dump(res, open(os.path.join(d, "results.json"), "w", encoding="utf-8"))
    check("PR1.19 a packet run with no pre-registered hash is refused, not anchored", refused(lambda: P.packet_anchors(d), "not pre-registered"))
finally:
    shutil.rmtree(d, ignore_errors=True)

print("\nPR1: %d/%d passed" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)
