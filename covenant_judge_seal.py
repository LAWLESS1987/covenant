#!/usr/bin/env python3
"""covenant_judge_seal.py -- seal what covenant_github_judge sends to the public judge job (A592).

WHY. The job runs in a PUBLIC repository. A workflow input is printed in the job's log, and until
2026-12-24 the question went in as plain base64 and the answer came back in a public summary and a
public artifact. His words, 2026-12-24: "But stuff like that should probably auto get encrypted."

WHAT IT USES. HPKE (RFC 9180) as the `cryptography` package implements it: X25519, HKDF-SHA256 and
ChaCha20-Poly1305. HPKE makes a fresh key for every message and refuses an altered one. Nothing
cryptographic is composed here; this file only decides what goes inside and what it is bound to.

  question  sealed to the repository's judge key (PUBLIC_KEY_FILE, tracked). The private half exists
            only as the GitHub Actions secret COVENANT_JUDGE_KEY.
  answer    sealed to a one-time key made for that one question. Its public half travels INSIDE the
            sealed question, so only the job can have read it, and its private half never leaves the
            asking process.
  tag       both directions are bound to the run's tag: a message moved to another run does not open.

WHAT STAYS PUBLIC: the tag, the model's name, the times, the length of the question, why the model
stopped, and the key's id.

WHAT IT DOES NOT DO. If the private half ever leaks, every sealed question still in a log or a copy
of one can be read. The runner itself, GitHub's machine, sees the text in memory while it answers.
LICENCE: public domain.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC_KEY_FILE = os.path.join(HERE, "ops", "judge_seal_public.json")
VERSION = "v1"
ALG = "HPKE-X25519-HKDF-SHA256-CHACHA20POLY1305"
# judge.yml spells the same two labels; test_a592_sealed_judge.py runs the real step, so a drift fails.
QUESTION_INFO = b"covenant-judge/v1/question/"
ANSWER_INFO = b"covenant-judge/v1/answer/"


class SealError(RuntimeError):
    """Something that had to be sealed or opened was not. Never carries the text."""


def _suite():
    try:
        from cryptography.hazmat.primitives import hpke
        return hpke.Suite(hpke.KEM.X25519, hpke.KDF.HKDF_SHA256, hpke.AEAD.CHACHA20_POLY1305)
    except ImportError:
        try:
            import cryptography
            have = "cryptography " + cryptography.__version__
        except ImportError:
            have = "no cryptography package"
        raise SealError("this Python cannot seal: it has %s, and HPKE needs a newer one (50.0.0 is tested). "
                        "Run it with the project's .venv" % have) from None


def key_id(public_raw):
    return hashlib.sha256(public_raw).hexdigest()[:16]


def load_public(repo, path=None):
    """(raw public key, "") when questions to `repo` can be sealed, or (None, why) when there is no key for
    that repository. A key file that is there and cannot be used raises: a damaged key must never read as
    "no key", because no key means the question goes out in the clear."""
    path = path or PUBLIC_KEY_FILE
    if not os.path.lexists(path):
        return None, "there is no judge key yet (%s)" % os.path.basename(path)
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        raw = base64.b64decode(d["public_b64"], validate=True)
        ok = d["alg"] == ALG and len(raw) == 32 and d["key_id"] == key_id(raw) and bool(str(d["repo"]).strip())
    except (OSError, ValueError, KeyError, TypeError, binascii.Error) as e:
        raise SealError("the judge key file %s cannot be read (%s)" % (os.path.basename(path), type(e).__name__)) from None
    if not ok:
        raise SealError("the judge key file %s is damaged: its key, id, algorithm or repository does not fit"
                        % os.path.basename(path))
    if str(d["repo"]).strip().lower() != str(repo).strip().lower():
        return None, ("the judge key here belongs to %s, not to %s; a fork makes its own with "
                      "tools/judge_seal_keygen.py" % (d["repo"], repo))
    return raw, ""


def seal_question(public_raw, tag, model, prompt, system="", json_only=False):
    """(the workflow input, the one-time private key that opens the answer)."""
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
    suite = _suite()
    once = X25519PrivateKey.generate()
    p, s = prompt.encode("utf-8"), system.encode("utf-8")
    head = json.dumps({"tag": tag, "model": model, "json_only": bool(json_only), "prompt_bytes": len(p),
                       "reply_key": base64.b64encode(once.public_key().public_bytes_raw()).decode()})
    box = suite.encrypt(head.encode("utf-8") + b"\n" + p + s, X25519PublicKey.from_public_bytes(public_raw),
                        info=QUESTION_INFO + tag.encode("utf-8"))
    return "%s.%s.%s" % (VERSION, key_id(public_raw), base64.b64encode(box).decode()), once


def open_answer(sealed_answer, once, tag):
    """The answer's private part, {"content", "prompt_sha256"}. Raises SealError on anything that does not open."""
    from cryptography.exceptions import InvalidTag
    try:
        plain = _suite().decrypt(base64.b64decode(sealed_answer, validate=True), once,
                                 info=ANSWER_INFO + tag.encode("utf-8"))
        d = json.loads(plain.decode("utf-8"))
        return {"content": d["content"], "prompt_sha256": d["prompt_sha256"]}
    except (InvalidTag, ValueError, KeyError, TypeError, binascii.Error) as e:
        raise SealError("the sealed answer does not open for this question (%s)" % type(e).__name__) from None
