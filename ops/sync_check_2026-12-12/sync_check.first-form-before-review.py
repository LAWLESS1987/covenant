#!/usr/bin/env python3
"""tools/sync_check.py -- one command that answers "is everything in step?" (A544, 2026-12-12).

His words that night: "ensure everything's synced across the systems", and, about work like this: "train the local
models how to do all these things while we're going. So in the future, we don't have to waste tokens doing these
things." On 2026-12-12 the answer took a frontier model an hour of reading by hand: the feed, the website's nine repo
copies against GitHub, the auto-deploy's ledger, the live line against main. Every step was a lookup. This is those
lookups, so the question costs one command and no model. A local model, the watchdog or a person reads its last line.

READ-ONLY. It makes no change anywhere: git ls-remote, one GET per manifest, the feed's JSON, two local files.

What it checks, each reported as ok / OUT OF STEP / UNDETERMINED:
  feed       TETSU's unison feed answers, was checked recently, and calls every repo UNISON with nothing to push
  site       for every repo the feed lists with a website copy: the site's main equals GitHub's main, and the site
             serves that repo's manifest.json (a missing manifest is how the four-day outage of 2026-12-08 looked)
  autodeploy the auto-deploy ledger's last pass was not a refusal, and how many refusals run to the end of the file
  live       origin/main is an ancestor of the live checkout's HEAD (merged is not running until it is reconciled)

Exit 0: every check ok. 1: something is out of step. 2: nothing out of step was seen, but a check could not be made.
UNDETERMINED is an answer: a feed that does not answer is not "in step".

What it cannot see: whether a copy's CONTENT is right beyond the head it advertises (the feed's snapshot note covers
Hugging Face); the phone; the towers; whether a pull request should be merged. It reads GitHub's public heads only.

    python tools/sync_check.py                 # the report, one line per check, the verdict last
    python tools/sync_check.py --json          # the same as JSON
    python tools/sync_check.py --root PATH     # read another checkout's ops/ files and git state (e.g. the live tree
                                               # from a worktree, which has neither the feed's address nor a ledger)

The feed's 'checked' time carries no zone; it is compared with this machine's local clock, which is right while the
feed's host and this machine keep the same zone, and is the first thing to doubt if the feed ever reads as stale.
"""
import datetime
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))
import site_autodeploy as SA   # noqa: E402  -- the feed reader and the two ls-remote helpers live there

LEDGER = os.path.join(HERE, "ops", "site_autodeploy.jsonl")
FEED_STALE_S = 2 * 3600          # the feed checks every 15 minutes; two hours without a check is not "current"
REFUSALS = ("refused_", "deploy_failed", "deployed_but_behind")

OK, OUT, UND = "ok", "OUT OF STEP", "UNDETERMINED"


def manifest_status(name, timeout=20):
    """The HTTP status of the site's manifest for one repo, or None when the site could not be reached."""
    try:
        # A named client: the site's edge answered 403 to urllib's default User-Agent on the first run of this tool,
        # which read as nine missing manifests while curl got 200 for each.
        req = urllib.request.Request("%s/%s/manifest.json" % (SA.SITE_ORIGIN, name),
                                     headers={"User-Agent": "covenant-sync-check"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:                                           # noqa: BLE001 -- unreachable is "not measured"
        return None


def read_ledger(path=None):
    """The auto-deploy ledger's rows, oldest first; [] when there is none (a machine that does not run the job)."""
    rows = []
    try:
        with open(path or LEDGER, encoding="utf-8") as fh:
            for line in fh:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    return rows


def live_behind(root=None):
    """(commits of origin/main the checkout lacks, or None when git could not say). Uses the checkout's own copy of
    origin/main, so it is only as fresh as the last fetch; the report says so."""
    p = subprocess.run(["git", "-C", root or HERE, "rev-list", "--count", "HEAD..origin/main"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    try:
        return int(p.stdout.strip()) if p.returncode == 0 else None
    except ValueError:
        return None


def check_feed(feed, now=None):
    if not isinstance(feed, dict) or not isinstance(feed.get("repos"), dict):
        return UND, "the feed did not answer (or no feed URL is configured here)"
    now = now or datetime.datetime.now()
    try:
        age = (now - datetime.datetime.fromisoformat(str(feed.get("checked")))).total_seconds()
    except ValueError:
        return UND, "the feed's 'checked' time does not parse: %r" % (feed.get("checked"),)
    if age > FEED_STALE_S:
        return UND, "the feed last checked %.1f hours ago; its states are not current" % (age / 3600)
    bad = ["%s %s" % (k, v.get("state")) for k, v in feed["repos"].items() if v.get("state") != "UNISON"]
    push = ["%s -> %s" % (k, ",".join(v.get("needs_push") or [])) for k, v in feed["repos"].items()
            if v.get("needs_push")]
    snap = [k for k, v in feed["repos"].items() if v.get("needs_snapshot")]
    if bad or push or snap:
        return OUT, "; ".join(x for x in ("not UNISON: " + ", ".join(bad) if bad else "",
                                         "needs push: " + ", ".join(push) if push else "",
                                         "needs snapshot: " + ", ".join(snap) if snap else "") if x)
    return OK, "%d repos, all UNISON, nothing to push (checked %d minutes ago)" % (len(feed["repos"]), age // 60)


def check_site(feed, gh=None, site=None, manifest=None):
    gh, site, manifest = gh or SA.github_main, site or SA.site_main, manifest or manifest_status
    if not isinstance(feed, dict) or not isinstance(feed.get("repos"), dict):
        return UND, "no feed, so the list of repos with a website copy is not known"
    names = [k for k, v in feed["repos"].items() if "website" in (v.get("heads") or {})]
    if not names:
        return UND, "the feed lists no repo with a website copy"
    out, unknown = [], []
    for n in names:
        g, s, m = gh(n), site(n), manifest(n)
        if g is None or m is None:
            unknown.append(n)
        elif s != g:
            out.append("%s site %s, GitHub %s" % (n, (s or "no main served")[:12], g[:12]))
        elif m == 404:
            out.append("%s manifest 404 (the site does not serve it)" % n)
        elif m != 200:
            unknown.append("%s (manifest answered %s: the request was not served, which is not the same as missing)"
                           % (n, m))
    if out:
        return OUT, "; ".join(out)
    if unknown:
        return UND, "could not read GitHub or the site for: " + ", ".join(unknown)
    return OK, "%d of %d site copies equal GitHub main and serve their manifest" % (len(names), len(names))


def check_autodeploy(rows):
    if not rows:
        return UND, "no auto-deploy ledger on this machine"
    last = rows[-1]
    run = 0
    for r in reversed(rows):
        if str(r.get("result", "")).startswith(REFUSALS):
            run += 1
        else:
            break
    if run:
        return OUT, "the last %d pass(es) did not deploy; latest %s: %s" % (
            run, last.get("result"), str(last.get("why", ""))[:120])
    return OK, "last pass %s at %s" % (last.get("result"), last.get("at"))


def check_live(behind):
    if behind is None:
        return UND, "git could not compare this checkout with origin/main"
    if behind:
        return OUT, "this checkout lacks %d commit(s) of origin/main as last fetched" % behind
    return OK, "origin/main (as last fetched) is in this checkout"


def feed_url_of(root):
    """The feed URL for a checkout: the env var, else the first line of ITS gitignored ops/local_unison_feed.txt."""
    env = os.environ.get("COVENANT_UNISON_FEED", "").strip()
    if env:
        return env
    try:
        with open(os.path.join(root, "ops", "local_unison_feed.txt"), encoding="utf-8") as fh:
            return fh.readline().strip() or None
    except OSError:
        return None


def run(feed_reader=None, gh=None, site=None, manifest=None, ledger=None, behind=None, now=None, root=None):
    root = root or HERE
    feed = feed_reader() if feed_reader else SA.read_feed(feed_url_of(root))
    checks = [("feed",) + check_feed(feed, now), ("site",) + check_site(feed, gh, site, manifest),
              ("autodeploy",) + check_autodeploy(
                  read_ledger(os.path.join(root, "ops", "site_autodeploy.jsonl")) if ledger is None else ledger),
              ("live",) + check_live(live_behind(root) if behind is None else behind())]
    states = [c[1] for c in checks]
    verdict = OUT if OUT in states else UND if UND in states else OK
    return {"checks": [{"name": n, "state": s, "detail": d} for n, s, d in checks], "verdict": verdict,
            "exit": {OK: 0, OUT: 1, UND: 2}[verdict]}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    argv = list(argv)
    root = None
    if "--root" in argv:
        i = argv.index("--root")
        if i + 1 >= len(argv) or not os.path.isdir(argv[i + 1]):
            sys.exit("usage: sync_check.py [--json] [--root PATH]   (--root needs an existing folder)")
        root = argv[i + 1]
        del argv[i:i + 2]
    unknown = [a for a in argv if a != "--json"]
    if unknown:
        sys.exit("usage: sync_check.py [--json] [--root PATH]   (unknown: %s)" % " ".join(unknown))
    r = run(root=root)
    if "--json" in argv:
        print(json.dumps(r, indent=1))
    else:
        for c in r["checks"]:
            print("%-11s %-13s %s" % (c["name"], c["state"], c["detail"]))
        print("SYNC: %s" % {OK: "in step", OUT: "OUT OF STEP (see the lines above)",
                            UND: "UNDETERMINED (a check could not be made; nothing seen out of step)"}[r["verdict"]])
    return r["exit"]


if __name__ == "__main__":
    sys.exit(main())
