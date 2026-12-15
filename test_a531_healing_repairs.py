#!/usr/bin/env python3
"""A531 -- three self-healing repairs from Codex's healing review (branch healing-review-2026-12-07), adopted.

  HR1  the watchdog guard: a cooldown it cannot save is no longer swallowed. It holds (no revival, rc 1, a HOLD
       line) instead of reviving without a cooldown; when the save works, the record is on disk BEFORE the spawn.
  HR2  the improvement digest: the real covenant_contact.say needs `why`; the digest gave none, so every weekly
       digest raised TypeError, was caught, and was still counted as emitted. Measured in the live tree's logs on
       2026-12-07: "weekly digest emitted" five times, "digest not delivered (TypeError)" five times, 0 digest rows
       in ops/contact_outbox.jsonl. Now the digest passes `why`, and nightly counts it only on an explicit True.
  (The tower status repair is checked by linux/test_tower_service_sh.sh 5c-5d, run by test_a510_tower_service.py.)

Everything runs against the REAL modules with every path redirected into a temp folder; nothing in the repo or the
live logs is written. Standard library only.  (public domain)
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_watchdog_guard as G  # noqa: E402
import covenant_improve as CI  # noqa: E402
import covenant_contact as CC  # noqa: E402

R = []


def check(name, ok, detail=""):
    R.append(bool(ok))
    print("  %s  %s%s" % ("ok  " if ok else "FAIL", name, ("  -- %s" % (detail,)) if (detail != "" and not ok) else ""))


def guard_run(d, state_is_folder):
    """Run the REAL G.main() down its revive branch, with every path in `d` and the spawn replaced by a recorder."""
    saved = {k: getattr(G, k) for k in ("WD_LOG", "WD_PID", "WD_SRC", "GUARD_LOG", "STATE", "revive", "node_report",
                                        "decide")}
    order = []
    try:
        G.WD_LOG = os.path.join(d, "watchdog.log")
        G.WD_PID = os.path.join(d, "watchdog.pid")
        G.WD_SRC = os.path.join(HERE, "covenant_watchdog_guard.py")       # any file that compiles
        G.GUARD_LOG = os.path.join(d, "guard.log")
        G.STATE = os.path.join(d, "guard_state.json")
        if state_is_folder:
            os.mkdir(G.STATE)                                             # a real failure to open it for writing
        G.node_report = lambda: ([], [])
        G.decide = lambda *a, **k: ("revive", "test: the watchdog is dead")

        def spawn(cmd=None):
            on_disk = None
            if os.path.isfile(G.STATE):
                with open(G.STATE, encoding="utf-8") as fh:
                    on_disk = json.load(fh)
            order.append(("spawn", on_disk))
            return 4242
        G.revive = spawn
        rc = G.main([])
        log = open(G.GUARD_LOG, encoding="utf-8").read() if os.path.exists(G.GUARD_LOG) else ""
        return rc, order, log
    finally:
        for k, v in saved.items():
            setattr(G, k, v)


def digest_display_checks(d):
    """Exercise the final, whitespace-folded contact row. No extraction, network or live files."""
    from unittest.mock import patch
    outbox = os.path.join(d, "preview.jsonl")
    refused = os.path.join(d, "preview-refused.jsonl")
    template = "present=green / removed=red"

    def item(idea, test):
        return {"kind": "gap", "idea": idea, "maps": "index", "test": test, "id": "never-render-this-id"}

    def render(rows):
        with open(outbox, "a+", encoding="utf-8") as f:
            pos = f.tell()
            queued = CI._default_digest(rows, lambda _: None)
            f.seek(pos)
            saved = [json.loads(line) for line in f]
        if not queued or len(saved) != 1 or not saved[0].get("id") or saved[0]["why"] != "weekly improvement candidates":
            return ""
        return saved[0]["text"]

    with patch.object(CC, "OUTBOX", outbox), patch.object(CC, "REFUSED_LOG", refused):
        # Literal expected payload, including the ordinary rows and ordering on either side of the clipped row.
        rows = [item("a" * 89, "x" * 69), item("b" * 90 + "Q", "y" * 70 + "Z"), item("c" * 90, "z" * 70)]
        actual = render(rows)
        expected = ("Weekly improvement digest -- 3 candidate(s) survived the cheap vet (a human/strong-seat makes "
                    "the call; nothing is adopted automatically):"
                    " - [gap] %s (maps: index) test: %s"
                    " - [gap] %s [excerpt] (maps: index) test: %s [excerpt]"
                    " - [gap] %s (maps: index) test: %s" %
                    ("a" * 89, "x" * 69, "b" * 90, "y" * 70, "c" * 90, "z" * 70))
        check("HR2.4 both preview boundaries, unchanged neighbours, no extra source text or ids",
              actual == expected, actual)

        # Keep the exact old code-point cut even across combining marks and joined emoji.
        idea = "x" * 89 + "e"
        test = "y" * 69 + "\U0001f469"
        actual = render([item(idea + "\u0301hidden", test + "\u200d\U0001f4bbhidden")])
        check("HR2.5 mark split graphemes without exposing their suffixes",
              actual.endswith(idea + " [excerpt] (maps: index) test: " + test + " [excerpt]"), ascii(actual))

        actual = render([item("x" * 91, template), item(template, template + " for case B"),
                         item("plain", template + " "), item("ordinary", template.upper())])
        check("HR2.6 label the exact prompt test only, independently of clipping",
              template in CI.EX.PROMPT_V2 and actual.count("[template only]") == 1
              and "[excerpt] (maps: index) test: " + template + " [template only]" in actual
              and template + " for case B" in actual and actual.endswith(template.upper()), actual)

        actual = render([item("literal [excerpt]", "[template   only]"), item("[excerpt]" + "a" * 82, "plain")])
        check("HR2.7 distinguish copied labels from generated suffixes after whitespace folding",
              "literal [excerpt] [end of source] (maps: index) test: [template only] [end of source]" in actual
              and "[excerpt]" + "a" * 81 + " [end of source] [excerpt]" in actual, actual)

        size = os.path.getsize(outbox)
        notes = []
        queued = CI._default_digest([item("private/ " + "a" * 99, template)], notes.append)
        check("HR2.8 an excerpt still goes through the contact refusal screen",
              queued is False and os.path.getsize(outbox) == size and os.path.exists(refused)
              and any("not queued" in s for s in notes), notes)


def main():
    d = tempfile.mkdtemp(prefix="a531_")
    try:
        # ---- HR1 ----
        os.makedirs(os.path.join(d, "g1"))
        rc, order, log = guard_run(os.path.join(d, "g1"), True)
        check("HR1.1 a cooldown that cannot be saved: no revival, rc 1, and a HOLD line says why",
              rc == 1 and order == [] and "HOLD: watchdog cooldown not persisted" in log, (rc, order, log[-200:]))
        os.makedirs(os.path.join(d, "g2"))
        rc, order, log = guard_run(os.path.join(d, "g2"), False)
        on_disk = order[0][1] if order else None
        check("HR1.2 when it can be saved: the cooldown is on disk BEFORE the spawn, and the revive is logged",
              rc == 0 and len(order) == 1 and isinstance(on_disk, dict) and on_disk.get("attempts") == 1
              and on_disk.get("last_attempt_epoch") and "REVIVED the watchdog" in log, (rc, order, log[-200:]))
        left = [f for f in os.listdir(os.path.join(d, "g2")) if f.endswith(".pending")]
        check("HR1.3 a successful save leaves no pending file behind", left == [], left)

        # ---- HR2 ----
        CC_OUT = CC.OUTBOX
        CC.OUTBOX = os.path.join(d, "outbox.jsonl")
        try:
            rows = [{"id": "x1", "idea": "keep join keys", "kind": "idea", "test": "present=green"}]
            said = []
            got = CI._default_digest(rows, said.append)
            lines = open(CC.OUTBOX, encoding="utf-8").read().splitlines() if os.path.exists(CC.OUTBOX) else []
            row = json.loads(lines[-1]) if lines else {}
            check("HR2.1 the real digest reaches the real contact line: one row, with an id and a reason",
                  got is True and len(lines) == 1 and row.get("id") and row.get("why"), (got, said, lines[-1:]))
            real_say = CC.say
            CC.say = lambda *a, **k: None
            said = []
            got = CI._default_digest(rows, said.append)
            CC.say = real_say
            check("HR2.2 a refused message (no receipt) is NOT a digest sent, and says so",
                  got is False and any("not queued" in s for s in said), (got, said))

            def boom(*a, **k):
                raise OSError("disk full")
            CC.say = boom
            said = []
            got = CI._default_digest(rows, said.append)
            CC.say = real_say
            check("HR2.3 a failing contact line is NOT a digest sent, and the cycle carries on",
                  got is False and any("not queued (OSError)" in s for s in said), (got, said))
        finally:
            CC.OUTBOX = CC_OUT

        # (that nightly counts only an explicit True is pinned in test_im3_improve_nightly.py, A531 block)
        digest_display_checks(d)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\nA531: %d/%d passed" % (sum(R), len(R)))
    return 0 if all(R) else 1


if __name__ == "__main__":
    sys.exit(main())
