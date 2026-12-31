#!/usr/bin/env python3
"""
test_hw1_takeover_detectors.py -- HW1. The two takeover-resistance highway
detectors (head_commitment_broken, consent_chain_broken), driven BOTH ways in a
temp dir: a clean state reads ABSENT, each tamper reads PRESENT, and -- the point
of an ALARM-only guard -- NEITHER detector has an auto-remedy, so a tamper can
only ever surface as "needs a person", never be auto-"healed" (which would erase
the evidence). Rule 8; never touches the real ledgers.
"""
import json
import os
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_highway as H          # noqa: E402
import covenant_consent_chain as cc   # noqa: E402
import covenant_daily as D            # noqa: E402
import covenant_head_commit as hc     # noqa: E402

_results = []


def check(label, cond, detail=""):
    _results.append(bool(cond))
    print(f"{'ok   ' if cond else 'FAIL '} {label}{('  -- ' + detail) if detail and not cond else ''}")


def _write(path, rows):
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")


def main():
    # ---- consent_chain_broken, both ways ----
    with tempfile.TemporaryDirectory() as tmp:
        led = os.path.join(tmp, "c.jsonl")
        chn = os.path.join(tmp, "c.chain.jsonl")
        rows = [{"by": "tetsu", "kind": "k0", "answer": "yes"},
                {"by": "tetsu", "kind": "k1", "answer": "No, I don't want this"}]
        _write(led, rows)
        cc.sync(led, chn)

        d = H.detect_consent_chain_broken(ledger=led, chain=chn)
        check("HW1 clean consent chain -> detector ABSENT", d["state"] == H.ABSENT, str(d))

        bad = list(rows); bad[1] = dict(bad[1], answer="yes, go ahead")  # flip the NO
        _write(led, bad)
        d = H.detect_consent_chain_broken(ledger=led, chain=chn)
        check("HW1 edited consent 'no' -> PRESENT + tamper=True",
              d["state"] == H.PRESENT and d["measured"].get("tamper") is True, str(d))
        _write(led, rows)

        _write(led, rows[:1])  # truncate
        d = H.detect_consent_chain_broken(ledger=led, chain=chn)
        check("HW1 truncated consent row -> PRESENT + tamper=True",
              d["state"] == H.PRESENT and d["measured"].get("tamper") is True, str(d))
        _write(led, rows)

        _write(led, rows + [{"by": "tetsu", "kind": "forged", "answer": "yes"}])  # unchained append
        d = H.detect_consent_chain_broken(ledger=led, chain=chn)
        check("HW1 unchained append -> PRESENT + tamper=False (a person must confirm)",
              d["state"] == H.PRESENT and d["measured"].get("tamper") is False, str(d))

    # ---- head_commitment_broken, both ways ----
    with tempfile.TemporaryDirectory() as tmp:
        key = os.path.join(tmp, "k.key")
        pub = os.path.join(tmp, "pub.pem")
        led = os.path.join(tmp, "hc.jsonl")
        open(os.path.join(tmp, "MANIFEST.sha256"), "w").write("aa  x.py\n")
        json.dump({"hash": "0000beef"}, open(os.path.join(tmp, "genesis.json"), "w"))
        hc.make_commitment(repo=tmp, key_path=key, pubkey_path=pub, ledger=led, now=1700000000)
        hc.make_commitment(repo=tmp, key_path=key, pubkey_path=pub, ledger=led, now=1700000001)

        d = H.detect_head_commitment_broken(ledger=led, pub=pub, repo=tmp)
        check("HW1 clean HEAD-commitment ledger -> detector ABSENT", d["state"] == H.ABSENT, str(d))

        rowz = [json.loads(x) for x in open(led, encoding="utf-8") if x.strip()]
        rowz[0]["payload"]["head"] = "f" * 40  # forge a signed field
        _write(led, rowz)
        d = H.detect_head_commitment_broken(ledger=led, pub=pub, repo=tmp)
        check("HW1 forged HEAD-commitment payload -> PRESENT (signature FAIL)",
              d["state"] == H.PRESENT, str(d))

    # ---- model_drift, both ways ----
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "ops"))
        for name in ("fallback_model.json", "fallback_model_2.json", "fallback_model_phone.json"):
            open(os.path.join(tmp, name), "w").write('{"model": "%s"}' % name)
        import hashlib as _h
        pins = {name: _h.sha256(open(os.path.join(tmp, name), "rb").read()).hexdigest()
                for name in ("fallback_model.json", "fallback_model_2.json", "fallback_model_phone.json")}
        pinpath = os.path.join(tmp, "ops", "model_pin.json")
        json.dump({"models": pins}, open(pinpath, "w"))

        d = H.detect_model_drift(pin=pinpath, repo=tmp)
        check("HW1 live models match the pin -> ABSENT", d["state"] == H.ABSENT, str(d))

        open(os.path.join(tmp, "fallback_model.json"), "w").write('{"model": "SWAPPED"}')  # runtime swap
        d = H.detect_model_drift(pin=pinpath, repo=tmp)
        check("HW1 a live model differs from the pin -> PRESENT (drifted)",
              d["state"] == H.PRESENT and "fallback_model.json" in d["measured"].get("drifted", []), str(d))

        os.remove(os.path.join(tmp, "fallback_model_2.json"))  # a pinned model vanished
        d = H.detect_model_drift(pin=pinpath, repo=tmp)
        check("HW1 a pinned model file missing -> PRESENT (missing)",
              d["state"] == H.PRESENT and "fallback_model_2.json" in d["measured"].get("missing", []), str(d))

    # ---- model_swapped, both ways: a file no learning run made is its own condition (2026-12-24) ----
    # model_drift reads PRESENT for the nightly's own student and for a stranger's alike; this one must not.
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "ops"))
        import hashlib as _h
        names = ("fallback_model.json", "fallback_model_2.json", "fallback_model_phone.json")
        path = {n: os.path.join(tmp, n) for n in names}
        rep = os.path.join(tmp, "ops", "DISTILL_2.md")
        pinpath = os.path.join(tmp, "ops", "model_pin.json")

        def put(n, data):
            with open(path[n], "wb") as fh:
                fh.write(data)

        def ran(*left):                         # the report as covenant_distill.py writes it, one block per pass
            with open(rep, "w", encoding="utf-8") as fh:
                for d12 in left:
                    fh.write("## 2026-12-24T09:05:56Z  PROMOTED\nPROMOTED: ok\n\nteacher verdicts: 1 (x)\ncandidate: 2 "
                             "examples, 3 weighted tokens; model in use before: (replaced), after: %s\nfeatures\n\n" % d12)

        def id12(data):
            return _h.sha256(data).hexdigest()[:12]

        def refused(found):                     # such a pass names the file it found, whoever put it there
            with open(rep, "a", encoding="utf-8") as fh:
                fh.write("## 2026-12-25T09:05:56Z  REFUSED\nREFUSED: x\n\nteacher verdicts: 1 (x)\ncandidate: 2 examples, 3 "
                         "weighted tokens; model in use before: %s, after: %s\nfeatures\n\n" % ((id12(found),) * 2))

        def why():                              # the words a person gets with model_drift (covenant_heal cuts at 100)
            d = H.detect_model_drift(pin=pinpath, repo=tmp)
            return d["state"] == H.PRESENT and len(d["measured"]["why"]) <= 100 and d["measured"]["why"]

        def both():
            return (H.detect_model_drift(pin=pinpath, repo=tmp)["state"], H.detect_model_swapped(pin=pinpath, repo=tmp))

        for n in names:
            put(n, b'{\n "model": "pinned"\n}\n')
        with open(pinpath, "w", encoding="utf-8") as fh:
            json.dump({"models": {n: _h.sha256(b'{\n "model": "pinned"\n}\n').hexdigest() for n in names}}, fh)
        drift, d = both()
        check("HW1s the pinned files -> ABSENT", (drift, d["state"]) == (H.ABSENT, H.ABSENT), str(d))

        older, newer = b'{\r\n "model": "monday"\r\n}\r\n', b'{\r\n "model": "tuesday"\r\n}\r\n'
        put("fallback_model_2.json", newer)
        drift, d = both()
        check("HW1s not the pinned file and no report to say whose it is -> UNKNOWN, never clear",
              (drift, d["state"]) == (H.PRESENT, H.UNKNOWN), str(d))
        check("HW1w no training record -> it rings and says that nobody wrote down who made it",
              "no training record" in (why() or ""), str(why()))
        ran(id12(older), id12(newer))
        drift, d = both()
        check("HW1s the nightly's own student -> ABSENT, while model_drift goes on ringing",
              (drift, d["state"]) == (H.PRESENT, H.ABSENT), str(d))
        check("HW1w the nightly's own student -> it still rings, and says our own training made it",
              "our own training record names this file" in (why() or ""), str(why()))
        put("fallback_model_2.json", newer.replace(b"\r\n", b"\n"))
        refused(newer.replace(b"\r\n", b"\n"))
        drift, d = both()
        check("HW1s the same student after git rewrote its line ends, and after a pass that kept it -> ABSENT",
              (drift, d["state"]) == (H.PRESENT, H.ABSENT), str(d))

        put("fallback_model_2.json", b'{\n "model": "stranger"\n}\n')
        drift, d = both()
        check("HW1s a student no run left -> PRESENT, by name",
              d["state"] == H.PRESENT and d["measured"]["swapped"] == ["fallback_model_2.json"], str(d))
        check("HW1w a stranger's file -> it rings and is never called ours",
              (why() or "").startswith("NOT the file our own training last made"), str(why()))
        refused(b'{\n "model": "stranger"\n}\n')
        drift, d = both()
        check("HW1s the next pass refuses its candidate and leaves the stranger there -> still PRESENT",
              d["state"] == H.PRESENT and d["measured"]["swapped"] == ["fallback_model_2.json"], str(d))
        put("fallback_model_2.json", older)
        drift, d = both()
        check("HW1s an earlier student put back over the last one -> PRESENT", d["state"] == H.PRESENT, str(d))

        put("fallback_model_2.json", b'{\n "model": "reset"\n}\n')
        with open(rep, "a", encoding="utf-8") as fh:            # as covenant_distill.reset_baseline writes it
            fh.write("## 2026-12-24T12:00:00Z  BASELINE RESET\n...\n\nmodel %s -> %s; exam decides 40/53 (was 41/53), "
                     "wrong 0\n\n" % (id12(newer), id12(b'{\n "model": "reset"\n}\n')))
        drift, d = both()
        check("HW1s a student set by a recorded reset -> ABSENT", d["state"] == H.ABSENT, str(d))
        put("fallback_model_2.json", newer)
        ran(id12(older), id12(newer))

        # the one put-back a program here may make by itself: the daily cycle, after a failed exam
        good, failing = b'{\n "model": "verified"\n}\n', b'{\n "model": "failing"\n}\n'
        os.makedirs(os.path.join(tmp, "ops", "students"))
        with open(os.path.join(tmp, "ops", "students", "fallback_model.%s.json" % id12(good)), "wb") as fh:
            fh.write(good)
        put("fallback_model.json", failing)
        with mock.patch.multiple(D, HERE=tmp, OPS=os.path.join(tmp, "ops")):
            back = D.maybe_roll_back_students({"false_clean": 1}, {"students": {"fallback_model.json": id12(good)}})
        drift, d = both()
        check("HW1s the judge that the daily cycle put back, and said so -> ABSENT",
              back[0]["rolled_back"] and (drift, d["state"]) == (H.PRESENT, H.ABSENT), str((back, d)))
        put("fallback_model_phone.json", b'{\n "model": "other"\n}\n')
        drift, d = both()
        check("HW1s a model that no run here makes, changed -> PRESENT",
              d["state"] == H.PRESENT and d["measured"]["swapped"] == ["fallback_model_phone.json"], str(d))
        os.remove(path["fallback_model_phone.json"])
        drift, d = both()
        check("HW1s a pinned model gone -> PRESENT (missing)",
              d["state"] == H.PRESENT and d["measured"]["missing"] == ["fallback_model_phone.json"], str(d))
        check("HW1w a judge file gone -> it rings and says so", why() == "a judge file is gone", str(why()))

    # ---- the ALARM-only invariant: no takeover guard may have an auto-remedy ----
    guarded = {"head_commitment_broken", "consent_chain_broken", "model_drift", "model_swapped"}
    remedied = {det for name, r in H.REMEDIES.items() for det in r.get("for", ())}
    check("HW1 neither takeover guard has ANY remedy (ALARM-only, cannot auto-heal a tamper)",
          not (guarded & remedied), str(guarded & remedied))
    auto = {det for name, r in H.REMEDIES.items()
            if r.get("klass") == H.AUTO_REVERSIBLE for det in r.get("for", ())}
    check("HW1 neither guard is wired to an AUTO_REVERSIBLE remedy", not (guarded & auto), str(guarded & auto))

    # ---- both are actually registered on the road ----
    check("HW1 both guards are registered detectors", guarded <= set(H.DETECTORS),
          str(guarded - set(H.DETECTORS)))

    passed, total = sum(_results), len(_results)
    print(f"\nHW1: {passed}/{total} checks passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
