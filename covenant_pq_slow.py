#!/usr/bin/env python3
"""covenant_pq_slow.py -- PROTOTYPE, off the live path: an SLH-DSA signature for slow-path records, with the
algorithm id INSIDE the signed bytes.

Lawrence, 2026-12-05: "Wire the post-quantum plan. SLH DSA on the slow path. Pre-shared secret for sealing. That's
the integrity floor ... If it stands up to the quorum, mix it in".

WHAT THIS IS. Bars P2 and P3 of ops/PQ_CRYPTO_PLAN_2026-12-01.md section 7, built in the order quorum Z6 set
(section 9): the algorithm id comes first, so the slow-path signature is never made without it. A slow-path record
is one made a few times a day (a head commitment, a retraction record, a release or pin manifest). A hash-based
signature beside RSA keeps history up to the last such record provable if RSA and the lattice schemes both fall.

WHAT THIS IS NOT. Nothing calls it. It makes no key, binds no key into any record, and signs nothing real: where a
verifier learns the key (plan 4.4), which machine holds it, and attaching it to head commitments are each his
decision. Sealed mail's pre-shared secret (plan 4.5) is not here; its question "who holds the secret, and how is it
recovered when a machine dies" is still open.

HOW. No Python install measured exposes SLH-DSA (cryptography 43, 46, 50), so signing and verifying go through the
openssl command line, 3.5 or later. That is a subprocess and a dependency on its version, said in the plan as the
cost. An install without it answers UNDETERMINED, never a pass and never a refusal of the record.

THE SIGNED BYTES. FRAME, then one JSON object with sorted keys and no spaces: {"alg", "body", "kind"}. The verifier
reads "alg" from those bytes and nowhere else, checks it against the pinned allow-list and against the algorithm
recorded for the key, and only then checks the signature. An id outside the signed bytes is never read (plan 4.3:
"an id is trusted only if it is signed").
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile

FRAME = b"COVENANT_SLOW_V1\n"
ALG = "SLH-DSA-SHA2-128s"
# The pinned allow-list for this frame: algorithm id -> the exact signature size it must have.
ALLOWED = {ALG: 7856}
OK, REFUSED, UNDETERMINED = "OK", "REFUSED", "UNDETERMINED"
_NOWIN = 0x08000000 if os.name == "nt" else 0


def openssl_path():
    p = os.environ.get("COVENANT_OPENSSL") or shutil.which("openssl")
    return p if p and os.path.exists(p) else None


def _run(args, timeout=60):
    return subprocess.run([openssl_path()] + args, capture_output=True, timeout=timeout, creationflags=_NOWIN)


def available():
    """(True, version) when this machine's openssl can sign with ALG; else (False, why)."""
    if not openssl_path():
        return False, "no openssl on this machine"
    try:
        listed = _run(["list", "-signature-algorithms"]).stdout.decode("utf-8", "replace")
        version = _run(["version"]).stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.SubprocessError) as e:
        return False, "openssl could not be run (%s)" % type(e).__name__
    if ALG.lower() not in listed.lower():
        return False, "%s has no %s" % (version or "this openssl", ALG)
    return True, version


def signed_bytes(kind, body, alg=ALG):
    """The exact bytes that are signed. `alg` is a parameter only so tests can build records a signer must never
    make; sign() always uses ALG."""
    rec = {"body": body, "kind": kind}
    if alg is not None:
        rec["alg"] = alg
    return FRAME + json.dumps(rec, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _sign_raw(data, key_path):
    with tempfile.TemporaryDirectory(prefix="pqslow_") as d:
        m, s = os.path.join(d, "m.bin"), os.path.join(d, "s.bin")
        with open(m, "wb") as fh:
            fh.write(data)
        r = _run(["pkeyutl", "-sign", "-inkey", key_path, "-in", m, "-out", s])
        if r.returncode != 0 or not os.path.exists(s):
            raise RuntimeError("openssl could not sign (exit %d)" % r.returncode)     # never the key, never stderr
        with open(s, "rb") as fh:
            return fh.read()


def sign(kind, body, key_path):
    """An envelope {"signed", "sig"} (both base64) over signed_bytes(kind, body). Raises where openssl cannot."""
    ok, why = available()
    if not ok:
        raise RuntimeError("cannot sign: " + why)
    data = signed_bytes(kind, body)
    sig = _sign_raw(data, key_path)
    if len(sig) != ALLOWED[ALG]:
        raise RuntimeError("signature is %d bytes, not %d" % (len(sig), ALLOWED[ALG]))
    return {"signed": base64.b64encode(data).decode("ascii"), "sig": base64.b64encode(sig).decode("ascii")}


def verify(envelope, pubkey_path, key_alg=ALG, expect_kind=None):
    """(status, reason, record). status is OK, REFUSED or UNDETERMINED. `key_alg` is the algorithm RECORDED for
    this public key by whoever pinned it; the id in the signed bytes must equal it. Anything in the envelope
    besides "signed" and "sig" is not read."""
    try:
        data = base64.b64decode(envelope["signed"], validate=True)
        sig = base64.b64decode(envelope["sig"], validate=True)
    except Exception:                                                     # noqa: BLE001 -- any malformed envelope
        return REFUSED, "the envelope does not hold base64 'signed' and 'sig'", None
    if not data.startswith(FRAME):
        return REFUSED, "the signed bytes do not start with this frame", None
    try:
        rec = json.loads(data[len(FRAME):].decode("ascii"))
    except (ValueError, UnicodeDecodeError):
        return REFUSED, "the signed bytes are not one JSON object", None
    if not isinstance(rec, dict) or set(rec) - {"alg", "body", "kind"}:
        return REFUSED, "the signed bytes hold something other than alg, body and kind", None
    alg = rec.get("alg")
    if alg is None:
        return REFUSED, "no algorithm id inside the signed bytes", None
    if alg not in ALLOWED:
        return REFUSED, "algorithm id %r is not on the allow-list for this frame" % (alg,), None
    if alg != key_alg:
        return REFUSED, "algorithm id %r is not the one recorded for this key (%r)" % (alg, key_alg), None
    if data != signed_bytes(rec.get("kind"), rec.get("body"), alg):
        return REFUSED, "the signed bytes are not in the one canonical form", None
    if expect_kind is not None and rec.get("kind") != expect_kind:
        return REFUSED, "the record is a %r, not a %r" % (rec.get("kind"), expect_kind), None
    if len(sig) != ALLOWED[alg]:
        return REFUSED, "the signature is %d bytes, not %d" % (len(sig), ALLOWED[alg]), None
    ok, why = available()
    if not ok:
        return UNDETERMINED, why, None
    with tempfile.TemporaryDirectory(prefix="pqslow_") as d:
        m, s = os.path.join(d, "m.bin"), os.path.join(d, "s.bin")
        with open(m, "wb") as fh:
            fh.write(data)
        with open(s, "wb") as fh:
            fh.write(sig)
        try:
            r = _run(["pkeyutl", "-verify", "-pubin", "-inkey", pubkey_path, "-in", m, "-sigfile", s])
        except (OSError, subprocess.SubprocessError) as e:
            return UNDETERMINED, "openssl could not be run (%s)" % type(e).__name__, None
    if r.returncode == 0 and b"Signature Verified Successfully" in r.stdout:
        return OK, "verified with %s" % alg, rec
    return REFUSED, "the signature does not verify", None
