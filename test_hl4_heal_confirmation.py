"""HL4. Only explicit recovery clears a known fault. No detectors, repairs or messages."""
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


def main():
    checks = []

    def check(label, ok):
        checks.append(bool(ok))
        print("ok  " if ok else "FAIL", label)

    work = Path(tempfile.mkdtemp(prefix="hl4_"))
    ledger, last = work / "test.jsonl", work / "last.json"
    before = {"fixture": {"state": "PRESENT", "measured": {"why": "original reading"}}}
    absent = {"fixture": {"state": "ABSENT"}}
    skipped = {"fixture": {"state": "ABSENT", "measured": {"applies_here": False}}}
    unknown = {"fixture": {"state": "UNKNOWN"}}
    messages, calls = [], []

    def fake_run(**kwargs):
        calls.append(kwargs)
        return ["fixture claimed success"], []

    def tell(text, why):
        messages.append(text)
        return {"ok": True}

    def press(after, start=before):
        seq = iter([start, after])
        return heal.heal(who="fixture", ledger_path=str(ledger), run=fake_run, sense=lambda: next(seq))

    def daily_read(reading):
        return daily.check_adjust_loop(sense=lambda: reading, heal=fake_run,
                                       pref_path=str(work / "none.json"), tell=tell)

    fake = SimpleNamespace(PRESENT="PRESENT", ABSENT="ABSENT", UNKNOWN="UNKNOWN",
                           machine_profile=lambda: {"acts_here": True}, REMEDIES={})
    stubs = {"covenant_highway": fake,
             "covenant_pause": SimpleNamespace(paused=lambda key: (False, "")),
             "covenant_immune": SimpleNamespace(state=lambda: {}),
             "covenant_fixplan": SimpleNamespace(card=lambda hw, name: {"owner": "fixture"},
                                                 line=lambda card: "Check again.", short=lambda card: "Measure again.")}
    with patch.dict(sys.modules, stubs), patch.dict(os.environ, {"COVENANT_HEAL_TOLD": str(last)}):
        samples = [("unknown", unknown), ("omitted", {}), ("missing state", {"fixture": {}}),
                   ("null row", {"fixture": None}), ("invalid", {"fixture": {"state": "pending"}}),
                   ("not applicable", skipped), ("missing snapshot", None)]
        for label, after in samples:
            row = press(after)
            left = row["still_needs_a_person"]
            check(label + " stays visible", not row["fixed"] and len(left) == 1 and
                  left[0]["condition"] == "fixture" and left[0].get("unconfirmed") is True)
            check(label + " keeps evidence and next step", bool(left) and
                  left[0]["measured"] == before["fixture"]["measured"] and
                  "unconfirmed" in left[0]["why_no_fix"].lower() and "fix" in left[0])
        check("one action per simulated press", len(calls) == len(samples))

        def failed_read():
            if not hasattr(failed_read, "called"):
                failed_read.called = True
                return before
            raise RuntimeError("No second reading")

        failed = heal.heal(ledger_path=str(ledger), sense=failed_read, run=fake_run)
        check("failed second read keeps the fault and error", not failed["ok"] and "error" in failed
              and not failed["fixed"] and [x["condition"] for x in failed["still_needs_a_person"]] == ["fixture"])
        still = press(before)
        check("confirmed ongoing", not still["fixed"] and len(still["still_needs_a_person"]) == 1
              and not still["still_needs_a_person"][0].get("unconfirmed"))
        clear = press(absent)
        check("explicit clear", [r["condition"] for r in clear["fixed"]] == ["fixture"]
              and not clear["still_needs_a_person"])
        row = press(unknown)
        prior = ledger.read_bytes()
        check("first unconfirmed result reaches the line", heal.tell_left(row, tell)
              and "unconfirmed" in messages[-1].lower())
        check("same uncertainty is quiet", heal.tell_left(press(unknown), tell) is None)
        check("missing on later pass cannot clear", heal.tell_left(press({}, {}), tell) is None)
        check("inapplicable cannot clear", heal.tell_left(press(skipped, {}), tell) is None)
        check("later explicit absence clears once", heal.tell_left(press(absent, {}), tell)
              and "fixture cleared" in messages[-1] and len(messages) == 2)
        check("duplicate recovery is quiet", heal.tell_left(press(absent, {}), tell) is None)
        check("original observations preserved", ledger.read_bytes().startswith(prior)
              and len(ledger.read_bytes()) > len(prior))
        heal.tell_left(press(before), tell)
        n = len(messages)
        invoked = len(calls)
        for label, after in (("omitted", {}), ("unknown", unknown), ("inapplicable", skipped)):
            daily_read(after)
            check("nightly " + label + " cannot clear", len(messages) == n and
                  json.loads(last.read_bytes())["left"] == ["fixture"])
        daily_read(absent)
        check("nightly explicit recovery clears once", len(messages) == n + 1 and
              "fixture cleared" in messages[-1] and json.loads(last.read_bytes())["left"] == [])
        check("passive follow-up requested no actions", len(calls) == invoked)
        heal.tell_left(press(before), tell)
        other = {"other": {"state": "PRESENT"}}
        heal.tell_left(press(other, other), tell)
        check("a new item cannot displace an unconfirmed item",
              json.loads(last.read_bytes())["left"] == ["fixture", "other"])
        heal.tell_left(press(absent, {}), tell)
        check("partial clearance preserves the other item", json.loads(last.read_bytes())["left"] == ["other"])
        check("old report format still accepted", heal.tell_left({"ok": True, "still_needs_a_person": []}, tell)
              and json.loads(last.read_bytes())["left"] == [])
        both = {**before, **other}
        heal.tell_left(press(both, both), tell)
        mixed = {**absent, "other": {"state": "UNKNOWN"}}
        daily_result = daily_read(mixed)
        check("mixed reading clears only the explicit absence",
              json.loads(last.read_bytes())["left"] == ["other"] and "unconfirmed" in messages[-1])
        check("clean describes the loop stop condition only",
              daily_result["clean"] and "no PRESENT" in daily_result["why"])
        n = len(messages)
        daily_read(mixed)
        daily_read({"other": {"state": "ABSENT"}})
        check("late clearance of the uncertain item is the only update",
              len(messages) == n + 1 and "other cleared" in messages[-1])
        seq = iter([before, unknown])
        dry = heal.heal(dry_run=True, ledger_path=str(ledger), run=fake_run, sense=lambda: next(seq))
        check("uncertain dry run keeps the no-repair explanation", dry["still_needs_a_person"] and
              "dry run" in dry["still_needs_a_person"][0]["why_no_fix"])
    print("HL4: %d/%d passed" % (sum(checks), len(checks)))
    return int(not all(checks))


if __name__ == "__main__":
    raise SystemExit(main())
