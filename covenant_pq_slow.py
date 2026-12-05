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
# The exact start of a public key of each allowed algorithm (DER SubjectPublicKeyInfo: the algorithm's OID, then the
# key bytes), and the whole key's length. Codex, 2026-12-05: the id in the signed bytes was compared with a label
# the CALLER supplied and never with the key itself, so an SLH-DSA-SHAKE-128s key signed a record that said SHA2
# and it verified OK (both make 7856-byte signatures). The key's own algorithm is now read from the key's bytes,
# in Python, not from anything openssl prints.
KEY_PREFIX = {ALG: (bytes.fromhex("3030300b0609608648016503040314032100"), 50)}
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


def _pem_der(path):
    """The DER bytes inside a PEM file, or None. Reads only; never prints the path or the content."""
    try:
        with open(path, "r", encoding="ascii", errors="replace") as fh:
            lines = [ln.strip() for ln in fh if ln.strip() and not ln.startswith("-----")]
        return base64.b64decode("".join(lines), validate=True)
    except Exception:                                                     # noqa: BLE001
        return None


def key_is(alg, pubkey_path):
    """True only when the public key file is a key of exactly this algorithm."""
    der = _pem_der(pubkey_path)
    want = KEY_PREFIX.get(alg) if isinstance(alg, str) else None
    return bool(der and want and len(der) == want[1] and der.startswith(want[0]))


def _public_of(key_path):
    """The public key (PEM text) of a private key, through openssl; None when it cannot be had."""
    try:
        r = _run(["pkey", "-in", key_path, "-pubout"])
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("ascii", "replace") if r.returncode == 0 else None


def _not_json(name):
    """json.loads reads NaN, Infinity and -Infinity unless told otherwise; none of them is JSON."""
    raise ValueError("%s is not JSON" % name)


def signed_bytes(kind, body, alg=ALG):
    """The exact bytes that are signed. `alg` is a parameter only so tests can build records a signer must never
    make; sign() always uses ALG."""
    rec = {"body": body, "kind": kind}
    if alg is not None:
        rec["alg"] = alg
    # allow_nan=False (Codex, 2026-12-05, second review): Python wrote NaN and Infinity into the signed bytes, which
    # are not JSON; another reader could refuse or misread what this one signed. A body holding one is a ValueError.
    return FRAME + json.dumps(rec, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                              allow_nan=False).encode("ascii")


def _sign_raw(data, key_path):
    with tempfile.TemporaryDirectory(prefix="pqslow_") as d:
        m, s = os.path.join(d, "m.bin"), os.path.join(d, "s.bin")
        with open(m, "wb") as fh:
            fh.write(data)
        # Codex, 2026-12-05: a TimeoutExpired (or any other subprocess error) left here as it was, and its text
        # holds the whole command line, the private key's path included. `from None` drops it from the traceback.
        try:
            r = _run(["pkeyutl", "-sign", "-inkey", key_path, "-in", m, "-out", s])
        except (OSError, subprocess.SubprocessError) as e:
            raise RuntimeError("openssl could not sign (%s)" % type(e).__name__) from None
        if r.returncode != 0 or not os.path.exists(s):
            raise RuntimeError("openssl could not sign (exit %d)" % r.returncode)     # never the key, never stderr
        with open(s, "rb") as fh:
            return fh.read()


def sign(kind, body, key_path):
    """An envelope {"signed", "sig"} (both base64) over signed_bytes(kind, body). Raises where openssl cannot."""
    ok, why = available()
    if not ok:
        raise RuntimeError("cannot sign: " + why)
    pub = _public_of(key_path)
    with tempfile.TemporaryDirectory(prefix="pqslow_") as d:
        pk = os.path.join(d, "pk.pem")
        with open(pk, "w", encoding="ascii") as fh:
            fh.write(pub or "")
        if not key_is(ALG, pk):
            raise RuntimeError("cannot sign: the key is not a %s key" % ALG)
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
        rec = json.loads(data[len(FRAME):].decode("ascii"), parse_constant=_not_json)
    except (ValueError, UnicodeDecodeError):
        return REFUSED, "the signed bytes are not one JSON object", None
    if not isinstance(rec, dict) or set(rec) - {"alg", "body", "kind"}:
        return REFUSED, "the signed bytes hold something other than alg, body and kind", None
    alg = rec.get("alg")
    if alg is None:
        return REFUSED, "no algorithm id inside the signed bytes", None
    if not isinstance(alg, str):                     # Codex, 2026-12-05: "alg": [] crashed the dict lookup below
        return REFUSED, "the algorithm id inside the signed bytes is not a string", None
    if alg not in ALLOWED:
        return REFUSED, "algorithm id %r is not on the allow-list for this frame" % (alg,), None
    if alg != key_alg:
        return REFUSED, "algorithm id %r is not the one recorded for this key (%r)" % (alg, key_alg), None
    try:
        canonical = signed_bytes(rec.get("kind"), rec.get("body"), alg)
    except ValueError:        # Codex, third review 2026-12-05: 1e400 is valid JSON, reads as inf, and crashed here
        canonical = None
    if data != canonical:
        return REFUSED, "the signed bytes are not in the one canonical form", None
    if expect_kind is not None and rec.get("kind") != expect_kind:
        return REFUSED, "the record is a %r, not a %r" % (rec.get("kind"), expect_kind), None
    if len(sig) != ALLOWED[alg]:
        return REFUSED, "the signature is %d bytes, not %d" % (len(sig), ALLOWED[alg]), None
    if not key_is(alg, pubkey_path):
        return REFUSED, "the public key is not a %s key, whatever the record says" % alg, None
    ok, why = available()
    if not ok:
        return UNDETERMINED, why, None
    with tempfile.TemporaryDirectory(prefix="pqslow_") as d:
        m, s, s_bad = os.path.join(d, "m.bin"), os.path.join(d, "s.bin"), os.path.join(d, "s_bad.bin")
        with open(m, "wb") as fh:
            fh.write(data)
        with open(s, "wb") as fh:
            fh.write(sig)
        with open(s_bad, "wb") as fh:                                    # the same signature with one bit turned
            fh.write(sig[:64] + bytes([sig[64] ^ 1]) + sig[65:])
        try:
            r = _run(["pkeyutl", "-verify", "-pubin", "-inkey", pubkey_path, "-in", m, "-sigfile", s])
            said_yes = r.returncode == 0 and b"Signature Verified Successfully" in r.stdout
            # Codex, 2026-12-05: the verdict is whatever the openssl binary says, and COVENANT_OPENSSL or PATH picks
            # the binary. A stand-in that answers "verified" to everything is caught here: it must REFUSE the
            # corrupted copy before its yes counts. LIMIT, stated: a hostile binary that answers the corrupted copy
            # correctly and lies about the real one is not caught by this or by anything in this file. Whoever
            # controls this process's environment controls the verdict.
            if said_yes:
                rb = _run(["pkeyutl", "-verify", "-pubin", "-inkey", pubkey_path, "-in", m, "-sigfile", s_bad])
                if rb.returncode == 0:
                    return UNDETERMINED, "this openssl also accepts a corrupted signature; its yes is not believed", None
        except (OSError, subprocess.SubprocessError) as e:
            return UNDETERMINED, "openssl could not be run (%s)" % type(e).__name__, None
    if said_yes:
        return OK, "verified with %s" % alg, rec
    return REFUSED, "the signature does not verify", None
