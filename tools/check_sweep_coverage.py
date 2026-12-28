"""Check one complete CI receipt against this checkout and this Actions run.

The runner still reports every zero. Only an explicit, environment-specific
reason from the same invocation can explain one. No baseline of total checks
can establish that a particular suite actually ran.
"""
import json
import os
from pathlib import Path
import platform
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import covenant_one as one

# These three print an explicit invariant verdict instead of a count. A
# numeric suite losing its count must never fall into this class silently.
UNCOUNTED = frozenset(one.UNCOUNTED_VERDICTS)


def _natural(n):
    return type(n) is int and n >= 0


def errors(data, plan, informational, sha, identity, system):
    if not isinstance(data, dict) or data.get("schema") != "covenant-one-results-v1":
        return ["missing or unknown receipt"]
    if not re.fullmatch("[a-f0-9]{40}", sha) or data.get("git_head") != sha:
        return ["receipt revision differs from checkout"]
    if not all(identity) or data.get("ci_run") != identity:
        return ["receipt is missing or from another job or attempt"]
    if not str(data.get("platform", "")).startswith(system + "-"):
        return ["platform differs from runner"]
    if data.get("python") != platform.python_version():
        return ["Python version differs from the current matrix job"]
    mode = data.get("mode")
    if (not isinstance(mode, dict) or mode.get("ci") is not True or mode.get("quick") is not False
            or "only" not in mode or mode["only"] is not None or type(mode.get("repeat")) is not int
            or mode["repeat"] != 1 or not _natural(data.get("exit_code")) or data["exit_code"]):
        return ["expected a successful, single, full CI run"]
    rows = data.get("suites")
    if (not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows)
            or [r.get("suite") for r in rows] != plan or len(set(plan)) != len(plan)):
        return ["missing, duplicate or unexpected suite in the run plan"]
    problems = []
    zeros = []
    checks = measured = 0
    for name, row in zip(plan, rows):
        if not {"state", "passed", "failed", "returncode", "zero_reason"} <= row.keys():
            problems.append(name + " missing tally fields")
            continue
        p, f = row["passed"], row["failed"]
        if row.get("invalid_count") is not False:
            problems.append(name + " missing or malformed count evidence")
        why = row["zero_reason"]
        if not _natural(row["returncode"]) or row["returncode"]:
            problems.append(name + " did not exit successfully")
        if name in informational:
            if (row["state"], p, f, why) != ("info", None, None, None):
                problems.append(name + " unexpected informational result")
            continue
        if row["state"] != "ok":
            problems.append(name + " did not pass")
        if p is None and f is None and why is None:
            # A bare ALL PASS is evidence without a count (A573).
            if name in UNCOUNTED and row.get("uncounted_pass") is True:
                measured += 1
            else:
                problems.append(name + " missing required numeric tally")
        elif not _natural(p) or not _natural(f) or f:
            problems.append(name + " inconsistent or failing count")
        elif p:
            measured += 1
            checks += p
            if why is not None:
                problems.append(name + " carries a stale zero reason")
        else:
            zeros.append(name)
            expected = one.ZERO_EXCEPTIONS.get(name)
            if (not expected or why != expected[0]
                    or (why == "requires_linux" and system != "Windows")):
                problems.append(name + " ran zero checks without an applicable exception")
    if not measured:
        problems.append("no measured suites")
    if data.get("measured_nothing") != zeros:
        problems.append("zero list differs from individual results")
    totals = data.get("totals")
    expected_counts = dict(checks_passed=checks, checks_failed=0, suites_unmeasured=0, suites_not_clean=0)
    if not isinstance(totals, dict) or any(not _natural(totals.get(k)) or totals[k] != v
                                           for k, v in expected_counts.items()):
        problems.append("invalid totals or disagreement with suite evidence")
    return problems


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON member")
    return result


def main(argv):
    if len(argv) != 1:
        print("Expected one CI result file")
        return 1
    try:
        data = json.loads(Path(argv[0]).read_text(encoding="utf8"), object_pairs_hook=_unique)
    except (OSError, ValueError, RecursionError) as exc:
        print("CI receipt missing or unreadable (%s)" % type(exc).__name__)
        return 1
    issues = errors(data, [s for s, _, _ in one.SUITES], set(one.INFORMATIONAL),
                    os.environ.get("GITHUB_SHA", ""), one.ci_run_identity(), platform.system())
    for issue in issues:
        print("::error title=Sweep coverage::" + issue)
    if issues:
        return 1
    for name in data["measured_nothing"]:
        print("Unmeasured here: %s (%s)" % (name, one.ZERO_EXCEPTIONS[name][0]))
    print("CI receipt reconciled with the run plan.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
