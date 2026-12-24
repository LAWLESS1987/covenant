#!/usr/bin/env python3
"""tools/judge_seal_keygen.py -- make the judge's key pair (A592). Run once, by a person.

  python tools/judge_seal_keygen.py --private-out C:\\somewhere\\outside\\judge_key.txt

It prints the PUBLIC half only. The private half goes to the file you name, which must be outside every git
checkout and must not exist yet. Then, by hand:

  1. On GitHub: Settings, Secrets and variables, Actions, New repository secret. Name: COVENANT_JUDGE_KEY.
     Value: the one line in that file.
  2. Move that file somewhere safe and offline, or destroy it. GitHub never shows a secret again.
  3. Commit ops/judge_seal_public.json, which this wrote, only AFTER the secret is in place: from the moment
     that file is there, questions are sealed, and a job without the secret cannot open them.

It sends nothing and adds no secret itself. A new pair replaces the old one: run it with --replace.
"""
import argparse
import base64
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import covenant_github_judge as gh          # noqa: E402
import covenant_judge_seal as seal          # noqa: E402


def in_git(path):
    d = os.path.dirname(os.path.realpath(path))
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return True
        up = os.path.dirname(d)
        if up == d:
            return False
        d = up


def main(argv=None):
    ap = argparse.ArgumentParser(description="make the judge's key pair; prints the public half only")
    ap.add_argument("--private-out", required=True, help="a new file outside every git checkout")
    ap.add_argument("--public-out", default=seal.PUBLIC_KEY_FILE)
    ap.add_argument("--repo", default=None, help="owner/name; default: this checkout's origin")
    ap.add_argument("--replace", action="store_true", help="replace a public key that is already there")
    a = ap.parse_args(argv)
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    if in_git(a.private_out):
        print("refused: %s is inside a git checkout; the private half must never be near one" % a.private_out)
        return 2
    if os.path.lexists(a.public_out) and not a.replace:
        print("refused: %s exists; --replace makes a new pair (questions sealed to the old one stop opening "
              "once the secret changes)" % a.public_out)
        return 2
    k = X25519PrivateKey.generate()
    raw = k.public_key().public_bytes_raw()
    try:
        fd = os.open(a.private_out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except OSError as e:
        print("refused: the private half could not be written to a new file there (%s)" % type(e).__name__)
        return 2
    with os.fdopen(fd, "w", encoding="ascii") as fh:
        fh.write(base64.b64encode(k.private_bytes_raw()).decode() + "\n")
    d = {"repo": a.repo or gh.repo(), "alg": seal.ALG, "key_id": seal.key_id(raw),
         "public_b64": base64.b64encode(raw).decode(), "made": time.strftime("%Y-%m-%d", time.gmtime())}
    with open(a.public_out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(d, indent=1) + "\n")
    print(json.dumps(d, indent=1))
    print("public half: %s\nprivate half: written to %s, not shown. Put it in the repository secret "
          "COVENANT_JUDGE_KEY first, and commit the public half after." % (a.public_out, a.private_out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
