#!/usr/bin/env python3
"""covenant_prereg.py -- every test gets a sealed spec before any code runs (2026-12-09).

Lawrence's ask: "Every test gets a sealed spec committed before any code runs -- hypothesis, expected failure modes,
success criteria, and the exact dataset hash. The spec lives in its own branch, timestamped, and can't be amended after
the test starts. When results come back, the diff between predicted and actual is what gets recorded, not just the
outcome." The template is the shape Rowan and ABrilliant used in public on HF topic 192924, and our tests 5 and 6
followed it (docs/PREREG_TEMPLATE.md):
  - Rowan (#35, #43): name the one variable that changes and what is held fixed; write each possible outcome beside
    what it would MEAN before the run; count "couldn't settle" separately from "wrong" (#16) and track its rate.
  - ABrilliant (#28): include a control or placebo arm matched for form, and report effects with their intervals.

    python covenant_prereg.py seal SPEC.json [--repo DIR]         # validate, check dataset hashes, seal on a branch
    python covenant_prereg.py start ID [--repo DIR] [--out F]     # refuses if the seal or the dataset changed
    python covenant_prereg.py record START.json ACTUAL.json [--out F]   # the predicted-vs-actual diff, two anchors
    python covenant_prereg.py verify RESULT.json [--repo DIR]     # amended seal, tampered result, wrong time order
    python covenant_prereg.py packet RUN_DIR                      # the two anchors from a signed-RUN packet run

HOW "CAN'T BE AMENDED" IS HELD, AND WHAT IT CANNOT HOLD
  - seal() writes ONE parentless commit holding spec.json and seal.json to refs/heads/prereg/<id>/<UTC stamp>, with
    the commit's dates set to the seal time, and refuses when any prereg/<id>/ branch exists (no second seal).
  - start() and verify() re-read the branch: exactly one commit, no parent, spec.json hashing to the sealed value.
    An amended branch has a different commit id, so a result naming the original commit no longer verifies.
  - verify() requires seal time <= start time <= record time, and the result's hash to match its own content.
  - NOT held here: someone with push rights could force-push a prereg branch on the server. Protect prereg/** on
    GitHub, or anchor the hashes on the chain (anchor_payload()), to close that.

Two anchors, one record: a result carries prereg_sha256 (the canonical sealed spec) beside result_sha256 (the
canonical actual results). anchor_payload() is that pair as one small record for the chain or a signed-RUN packet.
Standard library only; git is called with argument lists, never a shell string.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
import sys

ROLES = ("treatment", "control", "placebo")
OPS = {">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b,
       "<": lambda a, b: a < b, "==": lambda a, b: a == b}
# "|<=": an equivalence margin, |actual| <= value. A claim that two things are the same needs one, set before the run:
# "not significant" is not "the same" (HF 193515, bennylabs; review P4, 2026-12-12).
OPS["|<="] = lambda a, b: abs(a) <= b
SAMENESS_RX = re.compile(r"(?i)\b(no difference|the same|indistinguishable|equivalent|no effect|does not change|"
                         r"did not change|no change|unchanged)\b")
ID_RX = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")
ZERO = "0" * 40


class PreregError(ValueError):
    pass


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def utc(now=None) -> str:
    return (now or _dt.datetime.now(_dt.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate(spec) -> list:
    """Every problem with a spec, or [] when it may be sealed."""
    p = []
    if not isinstance(spec, dict):
        return ["the spec is not a JSON object"]
    if not isinstance(spec.get("id"), str) or not ID_RX.match(spec["id"]):
        p.append("id: 3-64 characters, lower-case letters, digits and '-'")
    for k in ("title", "hypothesis"):
        if not isinstance(spec.get(k), str) or not spec[k].strip():
            p.append("%s: a non-empty sentence" % k)
    v = spec.get("variable")
    if not (isinstance(v, dict) and isinstance(v.get("changed"), str) and v["changed"].strip()
            and isinstance(v.get("held_fixed"), list) and v["held_fixed"]):
        p.append("variable: {changed: the one thing varied, held_fixed: [what is not]} (Rowan #43)")
    arms = spec.get("arms")
    if not (isinstance(arms, list) and len(arms) >= 2
            and all(isinstance(a, dict) and a.get("role") in ROLES and a.get("name") for a in arms)):
        p.append("arms: two or more, each {name, role: treatment|control|placebo, description}")
    elif not any(a["role"] in ("control", "placebo") for a in arms):
        p.append("arms: at least one control or placebo arm (ABrilliant #28)")
    preds = spec.get("predictions")
    if not (isinstance(preds, list) and len(preds) >= 2
            and all(isinstance(x, dict) and x.get("if") and x.get("then") for x in preds)):
        p.append("predictions: two or more {if: an outcome, then: what it would mean}, written before the run (Rowan #35)")
    if not (isinstance(spec.get("failure_modes"), list) and spec["failure_modes"]):
        p.append("failure_modes: the ways the test can fail or mislead, at least one")
    crit = spec.get("success_criteria")
    if not (isinstance(crit, list) and crit and all(
            isinstance(c, dict) and isinstance(c.get("metric"), str) and c.get("op") in OPS
            and isinstance(c.get("value"), (int, float)) and not isinstance(c.get("value"), bool) for c in crit)):
        p.append("success_criteria: [{metric, op: one of %s, value: a number}]" % " ".join(OPS))
    texts = [str(spec.get("hypothesis", ""))] + [str(x.get("if", "")) + " " + str(x.get("then", ""))
                                                    for x in (spec.get("predictions") or []) if isinstance(x, dict)]
    if any(SAMENESS_RX.search(t) for t in texts) and isinstance(crit, list) and not any(
            isinstance(c, dict) and c.get("op") == "|<=" for c in crit):
        p.append('success_criteria: a "no difference" claim needs an equivalence margin, {metric, op: "|<=", value}, '
                 "set before the run (P4)")
    u = spec.get("unresolved")
    if not (isinstance(u, dict) and u.get("counted") == "separately" and isinstance(u.get("rate_metric"), str)):
        p.append('unresolved: {counted: "separately", rate_metric: name} -- never folded into wrong (Rowan #16)')
    ds = spec.get("dataset")
    if not (isinstance(ds, list) and ds and all(
            isinstance(d, dict) and isinstance(d.get("path"), str) and re.fullmatch(r"[0-9a-f]{64}", str(d.get("sha256", "")))
            for d in ds)):
        p.append("dataset: [{path, sha256}], the exact bytes the test reads")
    if not (isinstance(spec.get("cannot_show"), list) and spec["cannot_show"]):
        p.append("cannot_show: what this test cannot establish, at least one line")
    return p


def dataset_problems(spec, root) -> list:
    out = []
    for d in spec.get("dataset", []):
        path = os.path.join(root, d["path"])
        try:
            got = sha256(open(path, "rb").read())
        except OSError as e:
            out.append("%s: cannot read (%s)" % (d["path"], e.__class__.__name__))
            continue
        if got != d["sha256"]:
            out.append("%s: sha256 %s, the spec says %s" % (d["path"], got[:12], d["sha256"][:12]))
    return out


def _git(repo, *args, data=None, env=None) -> str:
    r = subprocess.run(["git", "-C", repo] + list(args), input=data, capture_output=True,
                       env=dict(os.environ, **(env or {})))
    if r.returncode != 0:
        raise PreregError("git %s failed: %s" % (args[0], r.stderr.decode("utf-8", "replace").strip()[:300]))
    return r.stdout.decode("utf-8", "replace").strip()


FALLBACK_IDENT = {"GIT_AUTHOR_NAME": "covenant-prereg", "GIT_AUTHOR_EMAIL": "prereg@covenant.invalid",
                  "GIT_COMMITTER_NAME": "covenant-prereg", "GIT_COMMITTER_EMAIL": "prereg@covenant.invalid"}


def _ident_env(repo) -> dict:
    """The repo's own git identity when one is configured; else a fixed, plainly-named one, so a seal can be made on
    a fresh machine or CI runner (2026-12-09: Linux pre-push failed 'Author identity unknown')."""
    r = subprocess.run(["git", "-C", repo, "config", "user.email"], capture_output=True)
    return {} if r.returncode == 0 and r.stdout.strip() else dict(FALLBACK_IDENT)


def _branches(repo, pid) -> list:
    out = _git(repo, "for-each-ref", "--format=%(refname)", "refs/heads/prereg/%s/" % pid)
    return [l for l in out.splitlines() if l.strip()]


def seal(spec, repo, now=None) -> dict:
    """Seal SPEC (a dict) on its own one-commit branch. Returns the seal record."""
    problems = validate(spec) + dataset_problems(spec, repo)
    if problems:
        raise PreregError("not sealed: " + "; ".join(problems))
    pid = spec["id"]
    if _branches(repo, pid):
        raise PreregError("not sealed: %s is already sealed (%s); a sealed spec is never replaced" % (pid, _branches(repo, pid)[0]))
    now = now or _dt.datetime.now(_dt.timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    spec_bytes = canonical(spec)
    rec = {"kind": "prereg_seal", "v": 1, "id": pid, "prereg_sha256": sha256(spec_bytes),
           "dataset": spec["dataset"], "sealed_utc": utc(now), "branch": "prereg/%s/%s" % (pid, stamp)}
    blob_spec = _git(repo, "hash-object", "-w", "--stdin", data=spec_bytes)
    blob_seal = _git(repo, "hash-object", "-w", "--stdin", data=canonical(rec))
    tree = _git(repo, "mktree", data=("100644 blob %s\tseal.json\n100644 blob %s\tspec.json\n"
                                      % (blob_seal, blob_spec)).encode())
    date = now.strftime("%Y-%m-%dT%H:%M:%S+0000")
    commit = _git(repo, "commit-tree", tree, "-m", "prereg: seal %s (%s)" % (pid, rec["prereg_sha256"]),
                  env=dict(_ident_env(repo), GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date))
    _git(repo, "update-ref", "refs/heads/" + rec["branch"], commit, ZERO)   # ZERO: only if it does not exist
    rec["seal_commit"] = commit
    return rec


def read_seal(repo, pid) -> dict:
    """The sealed spec and its record, re-read and re-checked from the branch."""
    refs = _branches(repo, pid)
    if len(refs) != 1:
        raise PreregError("%s: %d prereg branches, need exactly 1" % (pid, len(refs)))
    commit = _git(repo, "rev-parse", refs[0])
    parents = _git(repo, "rev-list", "--parents", "-n", "1", commit).split()[1:]
    if parents:
        raise PreregError("%s: the seal branch has history (%d parent(s)); a seal is one parentless commit" % (pid, len(parents)))
    spec = json.loads(_git(repo, "show", commit + ":spec.json"))
    rec = json.loads(_git(repo, "show", commit + ":seal.json"))
    if sha256(canonical(spec)) != rec.get("prereg_sha256"):
        raise PreregError("%s: spec.json no longer hashes to the sealed value" % pid)
    rec["seal_commit"] = commit
    return {"spec": spec, "seal": rec}


def start(repo, pid, now=None) -> dict:
    s = read_seal(repo, pid)
    bad = dataset_problems(s["spec"], repo)
    if bad:
        raise PreregError("not started: the dataset changed since the seal: " + "; ".join(bad))
    return {"kind": "prereg_start", "v": 1, "id": pid, "prereg_sha256": s["seal"]["prereg_sha256"],
            "seal_commit": s["seal"]["seal_commit"], "sealed_utc": s["seal"]["sealed_utc"],
            "started_utc": utc(now), "spec": s["spec"]}


def diff(spec, actual) -> list:
    """Predicted against actual, one row per success criterion. A missing metric is UNDETERMINED, never met."""
    rows = []
    for c in spec["success_criteria"]:
        got = actual.get("metrics", {}).get(c["metric"])
        if not isinstance(got, (int, float)) or isinstance(got, bool):
            rows.append({"metric": c["metric"], "predicted": "%s %s" % (c["op"], c["value"]), "actual": None,
                         "met": "UNDETERMINED"})
            continue
        rows.append({"metric": c["metric"], "predicted": "%s %s" % (c["op"], c["value"]), "actual": got,
                     "met": bool(OPS[c["op"]](got, c["value"])), "delta": round(got - c["value"], 6)})
    return rows


def record(start_rec, actual, now=None) -> dict:
    spec = start_rec["spec"]
    u = spec["unresolved"]["rate_metric"]
    out = {"kind": "prereg_result", "v": 1, "id": start_rec["id"], "prereg_sha256": start_rec["prereg_sha256"],
           "result_sha256": sha256(canonical(actual)), "seal_commit": start_rec["seal_commit"],
           "sealed_utc": start_rec["sealed_utc"], "started_utc": start_rec["started_utc"], "recorded_utc": utc(now),
           "diff": diff(spec, actual), "unresolved_rate": actual.get("metrics", {}).get(u),
           "outcome": actual.get("outcome"), "actual": actual}
    out["predicted_outcomes"] = [x["if"] for x in spec["predictions"]]
    return out


def anchor_payload(result) -> dict:
    """Two anchors, one record: what goes on the chain or into a signed-RUN packet."""
    return {"kind": "prereg_anchor", "v": 1, "id": result["id"], "prereg_sha256": result["prereg_sha256"],
            "result_sha256": result["result_sha256"], "seal_commit": result["seal_commit"]}


def verify(repo, result) -> list:
    p = []
    try:
        s = read_seal(repo, result["id"])
    except PreregError as e:
        return [str(e)]
    if s["seal"]["prereg_sha256"] != result.get("prereg_sha256"):
        p.append("prereg_sha256 differs from the sealed spec")
    if s["seal"]["seal_commit"] != result.get("seal_commit"):
        p.append("the seal commit differs (the branch was replaced or amended)")
    if sha256(canonical(result.get("actual"))) != result.get("result_sha256"):
        p.append("result_sha256 does not match the recorded results")
    t = [result.get(k) or "" for k in ("sealed_utc", "started_utc", "recorded_utc")]
    if not (t[0] and t[0] <= t[1] <= t[2]):
        p.append("time order is not seal <= start <= record (%s, %s, %s)" % tuple(t))
    if result.get("sealed_utc") != s["seal"]["sealed_utc"]:
        p.append("sealed_utc differs from the seal record")
    return p


def packet_anchors(run_dir) -> dict:
    """The two anchors from one signed-RUN packet run (environment.json + results.json, as run_packet.py writes them):
    the expected.json hash the packet recorded before it ran, beside the hash of what it found."""
    env = json.load(open(os.path.join(run_dir, "environment.json"), encoding="utf-8"))
    res = json.load(open(os.path.join(run_dir, "results.json"), encoding="utf-8"))
    pre = env.get("expected_json_sha256")
    if not (isinstance(pre, str) and re.fullmatch(r"[0-9a-f]{64}", pre)):
        raise PreregError("environment.json carries no expected_json_sha256: this run was not pre-registered")
    return {"kind": "prereg_anchor", "v": 1, "id": "signed-run-%s" % env.get("packet_version", "?"),
            "prereg_sha256": pre, "result_sha256": sha256(canonical(res)),
            "run_packet_sha256": env.get("run_packet_sha256"), "started_utc": env.get("started_utc")}


def _dump(obj, path):
    text = json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False)
    if path:
        with open(path, "x", encoding="utf-8") as fh:      # "x": a record is never overwritten
            fh.write(text + "\n")
    print(text)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("seal", "start", "verify"):
        sp = sub.add_parser(name)
        sp.add_argument("arg")
        sp.add_argument("--repo", default=".")
        sp.add_argument("--out")
    sp = sub.add_parser("record")
    sp.add_argument("start_json")
    sp.add_argument("actual_json")
    sp.add_argument("--out")
    sp = sub.add_parser("packet")
    sp.add_argument("run_dir")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "seal":
            _dump(seal(json.load(open(a.arg, encoding="utf-8")), a.repo), a.out)
        elif a.cmd == "start":
            _dump(start(a.repo, a.arg), a.out)
        elif a.cmd == "record":
            _dump(record(json.load(open(a.start_json, encoding="utf-8")), json.load(open(a.actual_json, encoding="utf-8"))), a.out)
        elif a.cmd == "verify":
            p = verify(a.repo, json.load(open(a.arg, encoding="utf-8")))
            print("VERIFIED" if not p else "NOT VERIFIED:\n- " + "\n- ".join(p))
            return 0 if not p else 1
        elif a.cmd == "packet":
            _dump(packet_anchors(a.run_dir), None)
    except (PreregError, OSError, ValueError) as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
