#!/usr/bin/env python3
"""tools/review_gate.py -- may an update that changes security-sensitive files install without a person? (A660)

Lawrence was asked on 2027-01-02: "Should tested and reviewed security updates install on towers F and H without asking
you?", with two conditions named beforehand: every online test is green, and the outside reviewers said yes to exactly
that version. The answer was yes. tools/covenant_adopt.py holds such an update for a person by file name; this module says
whether both conditions are met, and only then does that ONE reason to hold fall away. Every other reason (an unclean
merge, a shadowed branch name, a scan hit, a reader that could not be shown the change, a failing gate, the off switch,
the daily cap) stands as before.

  REVIEWED  docs/reviews/*.json in the incoming version: each record names files by mode and git blob id, and each outside
            reviewer's vote. Every sensitive file, as it lies in the MERGED tree, must be named by a record in which every
            reviewer in SEATS said MERGE, and by no record with any other vote. One byte more and the id differs.
  VOUCHED   such a record counts only with the signature of the one key this machine was told to trust. The trust lies on
            the machine (the switch below), not in the repository, so writing to main is not enough to make a record.
  TESTED    GitHub's own check runs for the incoming commit, read without a key: every name in CHECKS is there and succeeded,
            and no other run of the same app is open or failed.

Anything missing, unreadable, unknown or unreachable keeps the hold. Nothing of the incoming version is run: git reads it.
Off unless COVENANT_ADOPT_REVIEWED on that machine holds the fingerprint of that key (`fingerprint()`, 64 hex digits).

  python tools/review_gate.py record --base A --head B --change NAME --key KEYFILE SEAT=VOTE...   writes the signed record
  python tools/review_gate.py fingerprint --key KEYFILE                                          what the switch is set to

WHAT IT CANNOT SEE. The signature says that the machine holding the key vouches for the votes, not that the reviewers were
really asked: whoever controls that machine can sign a record. The answers themselves are posted on the pull request, where
a person can compare them. A first version took any record in the repository for true; two of the three reviewers refused it
for that (2027-01-02), and this is the repair.
"""
import base64
import hashlib
import json
import os
import re
import subprocess
import urllib.request

RECORDS = "docs/reviews/"
SEATS = ("gemini-4-argon", "gpt-6-sol", "grok-4.5")
CHECKS = ("sweep (ubuntu, python 3.11)", "sweep (ubuntu, python 3.12)", "sweep (windows, python 3.12, venv) -- not blocking")
# Files that decide what the online tests are. Their names are not sensitive, and a change to them could make the second
# condition empty, so a record must name them as well.
DECIDES_TESTS = re.compile(r"^(?:\.github/|covenant_one\.py$|verify_bundle\.py$)")
SOURCE = os.environ.get("COVENANT_ADOPT_CHECKS_REPO", "LAWLESS1987/covenant")
MOST_BYTES, MOST_RECORDS = 200_000, 2000
SAYS = b"COVENANT_REVIEW_RECORD_V1\n"                            # nothing else this key signs begins like this
_ENTRY = re.compile(r"(?:100644|100755):[0-9a-f]{40}(?:[0-9a-f]{24})?|gone")
_NOWIN = 0x08000000 if os.name == "nt" else 0


def trusted():
    """The fingerprint of the key whose records count here, or "" (then a person releases, as before)."""
    v = os.environ.get("COVENANT_ADOPT_REVIEWED", "")
    return v if re.fullmatch(r"[0-9a-f]{64}", v) else ""


def _public(key):
    from cryptography.hazmat.primitives import serialization as s
    return key.public_bytes(s.Encoding.DER, s.PublicFormat.SubjectPublicKeyInfo)


def fingerprint(key):
    return hashlib.sha256(_public(key)).hexdigest()


def _how():
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    return padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32), hashes.SHA256()


def _said(record):
    """The bytes that are signed: everything in the record except the signature."""
    return SAYS + json.dumps({k: v for k, v in record.items() if k != "signature"}, sort_keys=True,
                             separators=(",", ":"), ensure_ascii=True).encode("ascii")


def sign(record, private):
    record = dict(record, by=base64.b64encode(_public(private.public_key())).decode())
    return dict(record, signature=base64.b64encode(private.sign(_said(record), *_how())).decode())


def vouched(record, trust):
    """True when the record carries a good signature of the key with the fingerprint `trust`. Any doubt is False."""
    try:
        der = base64.b64decode(record["by"], validate=True)
        if not trust or hashlib.sha256(der).hexdigest() != trust:
            return False
        from cryptography.hazmat.primitives.serialization import load_der_public_key
        load_der_public_key(der).verify(base64.b64decode(record["signature"], validate=True), _said(record), *_how())
        return True
    except Exception:                                            # noqa: BLE001 -- no library, odd key, wrong signature
        return False


def needed(changed_files, sensitive):
    """The changed files that a record has to name."""
    return sorted(set(sensitive) | {f for f in changed_files if DECIDES_TESTS.search(f)})


def _git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, timeout=60, creationflags=_NOWIN)
    if r.returncode:
        raise ValueError("git could not read it: %s" % r.stderr.decode("utf-8", "replace").strip()[:120])
    return r.stdout


def tree(cwd, commit, path=None):
    """{path: "mode:blob"} of a commit, whole or under one folder. A link or a submodule keeps its own mode, which no
    record can name."""
    out = {}
    for row in _git(cwd, "ls-tree", "-r", "-z", commit, *(["--", path] if path else [])).split(b"\0"):
        if row:
            head, name = row.split(b"\t", 1)
            mode, _kind, blob = head.decode().split(" ")
            out[name.decode("utf-8", "surrogateescape")] = mode + ":" + blob
    return out


def _once(pairs):
    d = dict(pairs)
    if len(d) != len(pairs):
        raise ValueError("a name stands in it twice")
    return d


def read_record(raw):
    """(the record, every vote in it is MERGE and every seat voted) or ValueError."""
    d = json.loads(raw.decode("utf-8"), object_pairs_hook=_once)
    files, votes = (d.get("files"), d.get("votes")) if isinstance(d, dict) else (None, None)
    if not (isinstance(files, dict) and files and isinstance(votes, dict) and votes):
        raise ValueError("no files or no votes in it")
    if not all(isinstance(v, str) and _ENTRY.fullmatch(v) for v in files.values()):
        raise ValueError("a file is not named by mode and content id")
    return d, all(v == "MERGE" for v in votes.values()) and set(SEATS) <= set(votes)


def reviewed(cwd, incoming, paths, trust, merged="HEAD"):
    """"" when vouched records of `incoming` cover every path as it lies in `merged`, else why not. A vote against counts
    from any record, signed or not: it can only hold."""
    rows = [(p, e) for p, e in tree(cwd, incoming, RECORDS).items() if p.endswith(".json")]
    if len(rows) > MOST_RECORDS:
        return "too many review records to read"
    yes, no, unsigned = set(), set(), set()
    for path, entry in sorted(rows):
        try:
            blob = entry.split(":")[1]
            if int(_git(cwd, "cat-file", "-s", blob)) > MOST_BYTES:
                raise ValueError("too large")
            record, good = read_record(_git(cwd, "cat-file", "blob", blob))
        except (ValueError, RecursionError) as e:
            return "the review record %s cannot be read: %s" % (path, str(e)[:120])
        (no if not good else yes if vouched(record, trust) else unsigned).update(record["files"].items())
    have = tree(cwd, merged)
    for p in paths:
        item = (p, have.get(p, "gone"))
        if item in no:
            return "a reviewer did not say MERGE to this version of %s" % p
        if item not in yes:
            return ("the review record for this version of %s is not signed by the key this machine trusts" if item in unsigned
                    else "no review record names this version of %s") % p
    return ""


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def ask_checks(commit):
    q = urllib.request.Request("https://api.github.com/repos/%s/commits/%s/check-runs?per_page=100" % (SOURCE, commit),
                               headers={"Accept": "application/vnd.github+json", "User-Agent": "covenant-adopt"})
    with urllib.request.build_opener(_Stay).open(q, timeout=20) as r:
        raw = r.read(4_000_001)
    if len(raw) > 4_000_000:
        raise ValueError("the answer is too large")
    return json.loads(raw.decode("utf-8"))


def tested(commit, ask=None):
    """"" when every online test of exactly this commit succeeded, else why not."""
    try:
        d = (ask or ask_checks)(commit)
        runs = d["check_runs"]
        if d["total_count"] != len(runs):
            return "GitHub did not list every check"
        ours = [r for r in runs if r["app"]["slug"] == "github-actions" and r["head_sha"] == commit]
        good = {r["name"] for r in ours if r["status"] == "completed" and r["conclusion"] == "success"}
        bad = sorted({r["name"] for r in ours if not (r["status"] == "completed" and r["conclusion"] in ("success", "skipped"))})
    except Exception as e:                                       # noqa: BLE001 -- whatever goes wrong, the hold stays
        return "the online tests could not be read: %s" % type(e).__name__
    if bad:
        return "an online test is open or failed: %s" % ", ".join(bad)[:160]
    missing = [n for n in CHECKS if n not in good]
    return "an online test is missing: %s" % ", ".join(missing) if missing else ""


def look(cwd, incoming, changed_files, sensitive, ask=None):
    """{"state": "off" | "released" | "held", "why", "files"} for the candidate checked out in `cwd`."""
    trust = trusted()
    if not trust:
        return {"state": "off", "why": "this machine waits for a person"}
    paths = needed(changed_files, sensitive)
    try:
        why = reviewed(cwd, incoming, paths, trust) or tested(incoming, ask)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        why = "it could not be looked at: %s" % str(e)[:160]
    return {"state": "held" if why else "released", "files": paths,
            "why": why or "every reviewer said MERGE to these contents, and every online test of this commit succeeded"}


def write(cwd, base, head, change, votes, sensitive):
    """The unsigned record for the change base..head; `sign()` it and save it as docs/reviews/<change>.json."""
    names = _git(cwd, "diff", "--name-only", "--no-renames", "-z", base, head).decode("utf-8", "surrogateescape").split("\0")
    changed = [n for n in names if n and not n.startswith(RECORDS)]
    have = tree(cwd, head)
    return {"change": change, "votes": votes,
            "files": {p: have.get(p, "gone") for p in needed(changed, [f for f in changed if sensitive(f)])}}


def main(argv=None):
    import argparse
    import sys
    from cryptography.hazmat.primitives.serialization import load_pem_private_key
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description="write a signed review record, or say a key's fingerprint")
    ap.add_argument("what", choices=("record", "fingerprint"))
    ap.add_argument("--key", required=True)
    for name in ("--base", "--head", "--change"):
        ap.add_argument(name)
    ap.add_argument("votes", nargs="*", metavar="SEAT=VOTE")
    a = ap.parse_intermixed_args(argv)                            # parse_args of Python 3.11 refuses votes after the options
    with open(a.key, "rb") as fh:
        key = load_pem_private_key(fh.read(), password=None)
    if a.what == "fingerprint":
        print(fingerprint(key.public_key()))
        return 0
    if not (a.base and a.head and a.votes and re.fullmatch(r"[A-Za-z0-9_.\-]{1,60}", a.change or "")):
        ap.error("a record needs --base, --head, --change (a plain name) and the votes")
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import covenant_adopt
    record = write(here, a.base, a.head, a.change, dict(v.split("=", 1) for v in a.votes), covenant_adopt.SENSITIVE.search)
    path = os.path.join(here, *RECORDS.split("/"), a.change + ".json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as fh:   # a record is never written over
        json.dump(sign(record, key), fh, indent=1, sort_keys=True)
        fh.write("\n")
    print("wrote %s: %d file(s), votes %s" % (path, len(record["files"]), record["votes"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
