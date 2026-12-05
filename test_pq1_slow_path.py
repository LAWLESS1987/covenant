#!/usr/bin/env python3
"""PQ1 -- the slow-path SLH-DSA prototype meets bars P2 and P3 of ops/PQ_CRYPTO_PLAN_2026-12-01.md section 7.

    python test_pq1_slow_path.py   -> "PQ1: n/n passed"

The bars were written on 2026-12-01, before any code, and are not moved here:
  P2  SLH-DSA-SHA2-128s through the openssl CLI: the signature is exactly 7856 bytes; 3 of 3 tampered inputs are
      refused (a bit flipped in the payload, in the signature, in the public key); signing takes under 5 s on the
      laptop; an install without SLH-DSA reports UNDETERMINED, never a pass.
  P3  A signed record whose algorithm id is stripped, changed to a weaker one, or changed to an unknown one: 3 of 3
      refused. An id outside the signed bytes is ignored, never trusted.

Keys are made in a temp folder for the run and go with it. Nothing real is signed. Where this machine's openssl has
no SLH-DSA (GitHub's runners, measured 2026-12-05: none), nothing is measured and the suite says so.
"""
import base64
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_pq_slow as PQ  # noqa: E402

R = []


def check(name, ok, detail=""):
    R.append(bool(ok))
    print("  %s  %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  -- %r" % (detail,)))


def ossl(*args):
    return subprocess.run([PQ.openssl_path()] + list(args), capture_output=True, timeout=60)


def flip(b, at=10):
    return b[:at] + bytes([b[at] ^ 1]) + b[at + 1:]


def envelope(data, sig, **extra):
    e = {"signed": base64.b64encode(data).decode(), "sig": base64.b64encode(sig).decode()}
    e.update(extra)
    return e


def main():
    print("PQ1 -- slow-path SLH-DSA with the algorithm id inside the signed bytes (prototype, off the live path)\n")

    # The UNDETERMINED half of P2 runs everywhere: point the module at an openssl that is not there.
    real = os.environ.get("COVENANT_OPENSSL")
    os.environ["COVENANT_OPENSSL"] = os.path.join(tempfile.gettempdir(), "no-such-openssl-pq1")
    fake = envelope(PQ.signed_bytes("head", {"n": 1}), b"\0" * PQ.ALLOWED[PQ.ALG])
    wellformed = os.path.join(tempfile.mkdtemp(prefix="pq1_key_"), "pk.pem")
    prefix = getattr(PQ, "KEY_PREFIX", {}).get(PQ.ALG, (bytes.fromhex("3030300b0609608648016503040314032100"), 50))[0]
    with open(wellformed, "w", encoding="ascii") as fh:      # a key of the right algorithm, made without openssl
        fh.write("-----BEGIN PUBLIC KEY-----\n%s\n-----END PUBLIC KEY-----\n"
                 % base64.b64encode(prefix + b"\x01" * 32).decode())
    st, why, rec = PQ.verify(fake, wellformed)
    check("PQ1.1 (P2) with no usable openssl a well-formed record reads UNDETERMINED, never OK",
          st == PQ.UNDETERMINED and rec is None, (st, why))
    try:
        PQ.sign("head", {"n": 1}, "nokey.pem")
        refused = False
    except RuntimeError:
        refused = True
    check("PQ1.2 (P2) ...and signing refuses outright there", refused)
    # Codex, second review 2026-12-05: NaN and Infinity went into the signed bytes, and they are not JSON.
    made = []
    for odd in (float("nan"), float("inf"), -float("inf")):
        try:
            made.append(PQ.signed_bytes("head", {"n": odd}))
        except ValueError:
            pass
    check("PQ1.19 a body holding NaN or Infinity is never turned into signed bytes", made == [], made)
    results = []
    for word in (b"NaN", b"Infinity", b"-Infinity"):
        raw = PQ.FRAME + b'{"alg":"' + PQ.ALG.encode() + b'","body":{"n":' + word + b'},"kind":"head"}'
        try:
            st, why, rec = PQ.verify(envelope(raw, b"\0" * PQ.ALLOWED[PQ.ALG]), wellformed)
        except Exception as e:                                            # noqa: BLE001
            st, why, rec = "CRASHED", type(e).__name__, None
        results.append((st, why))
    check("PQ1.20 signed bytes holding NaN or Infinity are refused as not JSON, without a crash",
          all(st == PQ.REFUSED and "JSON" in why for st, why in results), results)
    # Codex, third review: 1e400 IS JSON, Python reads it as inf, and the canonical-form check crashed on it.
    raw = PQ.FRAME + b'{"alg":"' + PQ.ALG.encode() + b'","body":{"n":1e400},"kind":"head"}'
    try:
        st, why, rec = PQ.verify(envelope(raw, b"\0" * PQ.ALLOWED[PQ.ALG]), wellformed)
    except Exception as e:                                                # noqa: BLE001
        st, why, rec = "CRASHED", type(e).__name__, None
    check("PQ1.21 a number too large to hold (1e400) is refused as not canonical, without a crash",
          st == PQ.REFUSED and "canonical" in why and rec is None, (st, why))
    if real is None:
        os.environ.pop("COVENANT_OPENSSL", None)
    else:
        os.environ["COVENANT_OPENSSL"] = real

    ok, why = PQ.available()
    if not ok:
        print("\n  %s: the signing bars are UNDETERMINED here" % why)
        print("\nPQ1: %d/%d passed -- the rest not measured, nothing claimed for it" % (sum(R), len(R)))
        return 0 if all(R) else 1
    print("  using %s\n" % why)

    with tempfile.TemporaryDirectory(prefix="pq1_") as d:
        sk, pk, pk2 = (os.path.join(d, n) for n in ("sk.pem", "pk.pem", "pk_other.pem"))
        ossl("genpkey", "-algorithm", PQ.ALG, "-out", sk)
        ossl("pkey", "-in", sk, "-pubout", "-out", pk)
        body = {"head": "0" * 64, "height": 190, "made": "2026-12-05"}

        t = time.time()
        env = PQ.sign("head_commitment", body, sk)
        took = time.time() - t
        sig = base64.b64decode(env["sig"])
        data = base64.b64decode(env["signed"])
        check("PQ1.3 (P2) the signature is exactly 7856 bytes", len(sig) == 7856, len(sig))
        check("PQ1.4 (P2) signing took under 5 s (%.2f s here)" % took, took < 5.0, took)
        st, why, rec = PQ.verify(env, pk, expect_kind="head_commitment")
        check("PQ1.5 an untouched record verifies and comes back as it was signed",
              st == PQ.OK and rec == {"alg": PQ.ALG, "body": body, "kind": "head_commitment"}, (st, why))

        # P2: three tampered inputs
        st1, _, _ = PQ.verify(envelope(data.replace(b"190", b"191"), sig), pk)
        st2, _, _ = PQ.verify(envelope(data, flip(sig, 100)), pk)
        der = ossl("pkey", "-pubin", "-in", pk, "-outform", "DER").stdout
        bad_der = os.path.join(d, "pk_bad.der")
        with open(bad_der, "wb") as fh:
            fh.write(flip(der, len(der) - 5))
        ossl("pkey", "-pubin", "-inform", "DER", "-in", bad_der, "-out", pk2)
        # Codex, 2026-12-05: this fell back to "REFUSED" when the changed key could not be written, so a failure
        # to MAKE the fixture passed the bar. The changed key must exist, load as a key of this algorithm, and
        # differ from the real one; then verify is called on it, always.
        key_is = getattr(PQ, "key_is", lambda _a, _p: False)
        made = os.path.exists(pk2) and key_is(PQ.ALG, pk2) and open(pk2).read() != open(pk).read()
        st3, why3, _ = PQ.verify(env, pk2)
        check("PQ1.6 (P2) 3 of 3 tampered inputs are refused: payload, signature, public key (the changed key loads)",
              made and [st1, st2, st3] == [PQ.REFUSED] * 3 and "does not verify" in why3, (made, st1, st2, st3, why3))

        # P3, the strong form: each record below is VALIDLY SIGNED by the real key over bytes a signer must never
        # make. The signature is good; the record is refused for its id, before the signature is looked at.
        results = []
        for label, alg in (("stripped", None), ("weaker", "RSA-2048-PSS"), ("unknown", "SLH-DSA-FUTURE-9")):
            raw = PQ.signed_bytes("head_commitment", body, alg)
            st, why, _ = PQ.verify(envelope(raw, PQ._sign_raw(raw, sk)), pk)
            results.append((label, st, why))
        # 2026-12-05, found by breaking the module on purpose: this asked only that all three were REFUSED and that
        # the words "algorithm id" appeared in ANY of the three reasons. With the missing-id check removed the
        # canonical-form check still refused the stripped record, for another reason, and this stayed green. Each
        # of the three must be refused FOR its id.
        check("PQ1.7 (P3) an id stripped, weaker or unknown is refused 3 of 3 FOR ITS ID, even when the key really signed it",
              all(st == PQ.REFUSED and "algorithm id" in w for _, st, w in results), results)
        st, why, _ = PQ.verify(env, pk, key_alg="SLH-DSA-SHA2-192s")
        check("PQ1.8 (P3) the id must be the one RECORDED for the key, not merely an allowed one",
              st == PQ.REFUSED and "recorded for this key" in why, (st, why))

        # P3: an id outside the signed bytes is never read
        st, _, _ = PQ.verify(dict(env, alg="none", algorithm="RSA-2048-PSS"), pk)
        check("PQ1.9 (P3) an id OUTSIDE the signed bytes changes nothing for a good record", st == PQ.OK, st)
        raw = PQ.signed_bytes("head_commitment", body, None)
        st, why, _ = PQ.verify(envelope(raw, PQ._sign_raw(raw, sk), alg=PQ.ALG), pk)
        check("PQ1.10 (P3) ...and cannot stand in for a missing one inside: refused as having NO id",
              st == PQ.REFUSED and "no algorithm id" in why, (st, why))

        # the one canonical form, and the kind
        loose = PQ.FRAME + b'{"alg": "SLH-DSA-SHA2-128s", "kind": "head_commitment", "body": {}}'
        st, why, _ = PQ.verify(envelope(loose, PQ._sign_raw(loose, sk)), pk)
        check("PQ1.11 the same record in another byte form is refused (one record, one set of bytes)",
              st == PQ.REFUSED and "canonical" in why, (st, why))
        st, why, _ = PQ.verify(env, pk, expect_kind="retraction")
        check("PQ1.12 a head commitment is not accepted where a retraction record is expected",
              st == PQ.REFUSED, (st, why))
        st, why, _ = PQ.verify({"signed": "not base64 !!", "sig": env["sig"]}, pk)
        check("PQ1.13 a malformed envelope is refused, not a crash", st == PQ.REFUSED, (st, why))

        # ---- Codex's review of 2026-12-05, each reproduced before it was fixed ----
        sk_x, pk_x = os.path.join(d, "shake.sk"), os.path.join(d, "shake.pk")
        ossl("genpkey", "-algorithm", "SLH-DSA-SHAKE-128s", "-out", sk_x)
        ossl("pkey", "-in", sk_x, "-pubout", "-out", pk_x)
        raw = PQ.signed_bytes("head_commitment", body)
        st, why, _ = PQ.verify(envelope(raw, PQ._sign_raw(raw, sk_x)), pk_x)
        check("PQ1.14 a key of ANOTHER SLH-DSA variant, signing a record that names this one, is refused (it read OK)",
              os.path.exists(pk_x) and st == PQ.REFUSED and "public key is not" in why, (st, why))
        try:
            PQ.sign("head_commitment", body, sk_x)
            refused = False
        except RuntimeError as e:
            refused = "is not a" in str(e)
        check("PQ1.15 ...and sign() will not sign with such a key", refused)

        for bad_id in ("[]", "{}", "7"):
            raw = PQ.FRAME + ('{"alg":%s,"body":{},"kind":"k"}' % bad_id).encode()
            try:
                st, why, rec = PQ.verify(envelope(raw, sig), pk)
            except Exception as e:                                        # noqa: BLE001
                st, why, rec = "CRASH", type(e).__name__, None
            check("PQ1.16 an algorithm id that is not a string (%s) is refused, not a crash" % bad_id,
                  st == PQ.REFUSED and rec is None, (st, why))

        # an openssl that says "verified" to everything: a stand-in script, pointed at by COVENANT_OPENSSL
        yes = os.path.join(d, "yes_openssl.py")
        with open(yes, "w", encoding="ascii") as fh:
            fh.write("import sys\n"
                     "a = sys.argv[1:]\n"
                     "if a[:1] == ['list']: print('%s')\n"
                     "elif a[:1] == ['version']: print('OpenSSL 9.9.9 stand-in')\n"
                     "else: print('Signature Verified Successfully')\n" % PQ.ALG)
        real_run = PQ._run
        PQ._run = lambda args, timeout=60: subprocess.run([sys.executable, yes] + args, capture_output=True,
                                                          timeout=timeout)
        try:
            st, why, rec = PQ.verify(envelope(data, flip(sig, 100)), pk)
        finally:
            PQ._run = real_run
        check("PQ1.17 an openssl that says yes to everything is not believed: UNDETERMINED, never OK",
              st == PQ.UNDETERMINED and rec is None and "corrupted" in why, (st, why))

        def timing_out(args, timeout=60):
            raise subprocess.TimeoutExpired(["openssl"] + args, timeout)
        PQ._run = timing_out
        canary = "CANARY" + "-" + "PRIVATE"
        secret_path = os.path.join(d, canary + ".pem")
        try:
            PQ._sign_raw(b"x", secret_path)
            text = ""
        except Exception as e:                                            # noqa: BLE001
            import traceback
            text = "".join(traceback.format_exception(type(e), e, e.__traceback__))
        finally:
            PQ._run = real_run
        check("PQ1.18 a signing timeout does not carry the private key's path out in the error",
              bool(text) and canary not in text and "could not sign" in text, text[-300:])

    print("\nPQ1: %d/%d passed" % (sum(R), len(R)))
    return 0 if all(R) else 1


if __name__ == "__main__":
    sys.exit(main())
