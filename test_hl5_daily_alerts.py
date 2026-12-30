"""HL5. Offline alert history across consecutive reads and repair reports."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import covenant_daily as daily  # noqa: E402
import covenant_heal as heal  # noqa: E402


def reading(present="", absent=""):
    result = {k: {"state": "PRESENT"} for k in present}
    result.update({k: {"state": "ABSENT"} for k in absent})
    return result


def report(left="", fixed=""):
    return {"ok": True, "confirmed_absent": list(fixed),
            "fixed": [{"condition": k} for k in fixed],
            "still_needs_a_person": [{"condition": k} for k in left]}


def main():
    checks = []
    folder = Path(tempfile.mkdtemp(prefix="hl5_"))
    alert = folder / "state.json"
    prefs = folder / "prefs.json"
    profile = {"not_applicable": {"x": "unassigned"}}

    def case(name, seq, reports, prior, expected, *, message=None, accept=True,
             default=False, declined=False, clean=None, adjusted=None):
        alert.write_text(json.dumps({"left": list(prior)}), encoding="utf-8")
        prefs.write_text(json.dumps({"declined": declined}), encoding="utf-8")
        original = copy.deepcopy((seq, reports))
        calls, reads, notes = [], [], []

        def sense(machine=None):
            reads.append(machine is profile)
            observation = seq[len(reads) - 1]
            if observation is None:
                raise OSError("missing reading")
            if default and machine is not profile:
                return reading(absent="x")
            return observation

        def press(**kwargs):
            calls.append(kwargs)
            return reports[len(calls) - 1]

        def tell(text, why):
            notes.append(text)
            return {"ok": True} if accept else None

        hw = SimpleNamespace(PRESENT="PRESENT", ABSENT="ABSENT", UNKNOWN="UNKNOWN",
                             sense=sense, machine_profile=lambda: profile)

        def card(_hw, condition):
            return {"short": "inspect " + condition, "line": "inspect " + condition}

        error, result = None, {}
        with patch.dict(sys.modules, {"covenant_highway": hw}), \
                patch.dict(os.environ, {"COVENANT_HEAL_TOLD": str(alert)}), \
                patch.object(heal, "_fix_card", card), patch.object(heal, "heal", press):
            try:
                result = daily.check_adjust_loop(rounds=3, sense=None if default else sense,
                                                 heal=press, pref_path=str(prefs), tell=tell)
            except Exception as exc:  # Capture contract violations without skipping the remaining controls.
                error = type(exc).__name__
        actual = json.loads(alert.read_text(encoding="utf-8"))["left"]
        ok = (error is None and len(calls) == len(reports) and reads == [default] * len(seq)
              and original == (seq, reports) and actual == list(expected)
              and (not notes if message is None else len(notes) == 1 and message in notes[0])
              and bool(result.get("told_left")) == bool(message and accept)
              and (adjusted is None or result.get("adjusted") is adjusted)
              and (clean is None or result.get("clean") is clean))
        checks.append(ok)
        print("ok" if ok else "FAIL", name, "reads", len(reads), "presses", len(calls),
              "left", actual, "notices", notes, "error", error)

    a, b, clear = reading("a"), reading("b", "a"), reading(absent="ab")
    first, last = report("x", "a"), report(fixed="b")
    recovered = report(fixed="a")
    skipped = {"x": {"state": "ABSENT", "measured": {"applies_here": False}}}
    case("later present", [a, a], [recovered], "a", "a")
    case("later unknown", [a, {"a": {"state": "UNKNOWN"}}], [recovered], "a", "a")
    case("later missing", [a, {}], [recovered], "a", "a")
    case("unreadable follow-up", [a, None], [recovered], "a", "a", clean=False)
    case("profile skipped", [skipped], [], "x", "x", default=True)
    case("confirmed recovery", [a, clear], [report("a")], "a", "", message="cleared")
    case("delivery refused", [a, clear], [recovered], "a", "a", message="cleared", accept=False)
    case("only earlier report", [a, b, b, clear], [first, last], "a", "x", message="unconfirmed")
    case("only earlier fixed", [a, b, b, clear], [report(fixed="ax"), last],
         "a", "x", message="unconfirmed")
    case("confirmed all", [a, b, b, reading(absent="abx")], [first, last], "ax", "", message="cleared")
    mid = reading("b", "ax")
    case("never notified and resolved", [a, mid, b, clear], [first, last], "a", "", message="cleared")
    # An already delivered alert needs confirmation at the time of the clearance notice.
    case("notified and last row missing", [a, mid, b, clear], [first, last], "ax", "x", message="unconfirmed")
    case("new fault card", [a, b, b, b], [recovered, last], "a", "b", message="inspect b")
    case("unreadable initial", [None], [], "a", "a", clean=False)
    case("bad snapshot", [42], [], "a", "a", clean=False)
    case("mixed keys", [{**a, 2: {"state": "PRESENT"}}], [], "a", "a", clean=False)
    case("second pass unreadable", [a, b, None], [recovered], "a", "ab", message="unconfirmed", clean=False)
    case("invalid report", [a, clear], [None], "a", "a")
    case("invalid entries", [a, clear], [dict(report(), fixed=[None])], "a", "a")
    case("invalid success without evidence", [a, clear], [dict(report(), ok="false")], "a", "a")
    case("wrong success type", [a, clear], [dict(recovered, ok="false")], "a", "a")
    case("declined", [], [], "a", "a", declined=True)
    for key, value in (("paused", True), ("dry_run", True), ("ok", False)):
        case("stop after " + key, [a, b], [dict(report(), **{key: value})], "a", "a")
    # A changed reading still triggers the caller's refresh even if another pass is unsafe.
    for label, outcome in (("failed", dict(report(), ok=False)), ("paused", dict(report(), paused=True)),
                           ("dry", dict(report(), dry_run=True)), ("invalid", None)):
        case("refresh " + label, [a, b], [outcome], "a", "a", adjusted=True, clean=False)
    case("failed and unchanged", [a, a], [dict(report(), ok=False)], "a", "a", adjusted=False)
    case("no comparison", [a, None], [recovered], "a", "a", adjusted=False)
    print("HL5: %d/%d passed" % (sum(checks), len(checks)))
    return 0 if all(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
