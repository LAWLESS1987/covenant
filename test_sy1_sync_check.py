#!/usr/bin/env python3
"""test_sy1_sync_check.py -- SY1 (A544). tools/sync_check.py says "in step" only when every lookup says so.

Stand-ins for the feed, GitHub, the site and the ledger; no network. Each check is driven both ways.
  SY1a  everything agrees -> ok, exit 0
  SY1b  no feed -> UNDETERMINED, exit 2: a feed that does not answer is never "in step"
  SY1c  a feed last checked hours ago -> UNDETERMINED
  SY1d  a repo the feed does not call UNISON, or with something to push -> OUT OF STEP
  SY1e  the site's main differs from GitHub's, or the site serves no main -> OUT OF STEP
  SY1f  manifest 404 -> OUT OF STEP; 403 or unreachable -> UNDETERMINED (a refused request is not a missing file:
        the tool's own first run read nine 403s as nine missing manifests)
  SY1g  the ledger ends in refusals -> OUT OF STEP with their count; ends in a deploy -> ok; no ledger -> UNDETERMINED
  SY1h  the checkout lacks commits of main -> OUT OF STEP; git cannot say -> UNDETERMINED
  SY1i  OUT OF STEP outranks UNDETERMINED in the verdict
"""
import datetime
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import sync_check as S  # noqa: E402

_r = []
NOW = datetime.datetime(2026, 12, 12, 4, 10, 0)
A, B = "a" * 40, "b" * 40


def check(label, cond, detail=""):
    _r.append(bool(cond))
    print(f"{'ok   ' if cond else 'FAIL '} {label}{('  -- ' + str(detail)[:300]) if detail and not cond else ''}")


def feed(state="UNISON", push=(), checked="2026-12-12T04:01:33", web=True):
    heads = {"github": A, "website": A} if web else {"github": A}
    return {"checked": checked, "repos": {"one": {"state": state, "needs_push": list(push), "heads": heads},
                                          "two": {"state": "UNISON", "needs_push": [], "heads": heads}}}


def run(f=None, gh=A, site=A, man=200, ledger=None, behind=0):
    f = feed() if f is None else f
    return S.run(feed_reader=lambda: f if f != "none" else None, gh=lambda n: gh, site=lambda n: site,
                 manifest=lambda n: man, ledger=[{"result": "nothing_due", "at": "t"}] if ledger is None else ledger,
                 behind=lambda: behind, now=NOW)


def state(r, name):
    return next(c["state"] for c in r["checks"] if c["name"] == name)


def main():
    r = run()
    check("SY1a everything agrees -> in step, exit 0", r["verdict"] == S.OK and r["exit"] == 0, r)
    r = run(f="none")
    check("SY1b no feed -> UNDETERMINED, exit 2", r["verdict"] == S.UND and r["exit"] == 2
          and state(r, "feed") == S.UND and state(r, "site") == S.UND, r)
    r = run(f=feed(checked="2026-12-11T20:00:00"))
    check("SY1c a feed last checked eight hours ago -> UNDETERMINED", state(r, "feed") == S.UND, r)
    check("SY1d a repo not UNISON -> OUT OF STEP", state(run(f=feed(state="FAST_FORWARD")), "feed") == S.OUT)
    check("SY1d something to push -> OUT OF STEP", state(run(f=feed(push=("website",))), "feed") == S.OUT)
    check("SY1e the site's main differs from GitHub's -> OUT OF STEP", state(run(site=B), "site") == S.OUT)
    check("SY1e the site serves no main -> OUT OF STEP", state(run(site=None), "site") == S.OUT)
    check("SY1e GitHub could not be read -> UNDETERMINED, not out of step", state(run(gh=None), "site") == S.UND)
    check("SY1f manifest 404 -> OUT OF STEP", state(run(man=404), "site") == S.OUT)
    check("SY1f manifest 403 -> UNDETERMINED, not out of step", state(run(man=403), "site") == S.UND)
    check("SY1f site unreachable -> UNDETERMINED", state(run(man=None), "site") == S.UND)
    check("SY1f a feed with no website copies -> UNDETERMINED", state(run(f=feed(web=False)), "site") == S.UND)
    led = [{"result": "deployed"}, {"result": "refused_opsec", "why": "x"}, {"result": "refused_half_sync", "why": "y"}]
    r = run(ledger=led)
    check("SY1g the ledger ends in two refusals -> OUT OF STEP, and says 2",
          state(r, "autodeploy") == S.OUT and "last 2 pass" in r["checks"][2]["detail"], r["checks"][2])
    check("SY1g the ledger ends in a deploy -> ok", state(run(ledger=led[::-1]), "autodeploy") == S.OK)
    r = S.run(feed_reader=lambda: feed(), gh=lambda n: A, site=lambda n: A, manifest=lambda n: 200, ledger=[],
              behind=lambda: 0, now=NOW)
    check("SY1g no ledger on this machine -> UNDETERMINED", state(r, "autodeploy") == S.UND, r)
    check("SY1h the checkout lacks 3 commits of main -> OUT OF STEP", state(run(behind=3), "live") == S.OUT)
    check("SY1h git cannot say -> UNDETERMINED", state(run(behind=None), "live") == S.UND)
    r = run(f=feed(checked="2026-12-11T20:00:00"), site=B)
    check("SY1i OUT OF STEP outranks UNDETERMINED (exit 1)", r["verdict"] == S.OUT and r["exit"] == 1, r)
    passed, total = sum(_r), len(_r)
    print(f"\nSY1: {passed}/{total} checks passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
