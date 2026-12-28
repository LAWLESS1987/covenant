#!/usr/bin/env python3
"""HB2 (A638, 2026-12-27): the secret of the copies in six pieces, of which any three open them, and no person holds one.

Offline. Every key is made for the test, in a temp folder; six folders play the six machines.
"""
import contextlib
import io
import itertools
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
R = []


def check(name, cond, detail=None):
    R.append(bool(cond))
    print(("  ok   " if cond else "  FAIL ") + name + ("" if cond else "  -- %r" % (detail,)))


def refused(f, *a, **k):
    try:
        f(*a, **k)
    except (ValueError, SystemExit) as e:
        return str(e) or "refused"
    return ""


def text(path, data=None):
    if data is None:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(data)
    return path


T = tempfile.mkdtemp(prefix="hb2_", dir="/tmp" if os.name != "nt" else None)       # short: gpg's socket path has a limit
os.environ["COVENANT_HOME_BACKUP"] = B = os.path.join(T, "b")
import home_backup as HB   # noqa: E402

if HB.BASE != B:
    sys.exit("HB2: the tool works in %s and not in this suite's folder. Nothing was done." % HB.BASE)

try:
    # --- the arithmetic, against facts from outside this program ---------------------------------------------------
    check("HB2a the field is that of AES (FIPS 197: 57 by 83 is c1, 57 by 13 is fe)", HB._times(0x57, 0x83) == 0xC1 and HB._times(0x57, 0x13) == 0xFE)
    check("HB2a every byte but 0 has an inverse", all(HB._times(b, HB._over(1, b)) == 1 for b in range(1, 256)))
    S = bytes(range(256))
    L = HB.split(S)
    check("HB2a any three to six of the pieces give the secret back, in any order",
          all(HB.join(list(some)[::-1]) == S for n in (3, 4, 5, 6) for some in itertools.combinations(L, n)))
    check("HB2a one or two pieces are refused, and one piece three times is one piece",
          all("needed" in refused(HB.join, x) for x in (L[:1], L[:2], [L[0]] * 3)) and refused(HB.join, []))
    check("HB2a other numbers work too", all(HB.join(HB.split(b"x\x00y", k, n)[-k:]) == b"x\x00y" for k, n in ((2, 2), (2, 7), (4, 6), (5, 5), (3, 255))))
    check("HB2a a number that cannot work is refused", all(refused(HB.split, b"x", k, n) for k, n in ((1, 5), (0, 5), (6, 5), (3, 256))) and refused(HB.split, b""))

    # Two pieces fit EVERY secret: for one byte, each of the 256 values is reached by exactly one third piece.
    one = [bytes.fromhex(HB.PIECE.fullmatch(x)[5]) for x in HB.split(b"\x2a")]

    def third(y, a, b):
        """The value at 0 of the curve through (1, a), (2, b), (3, y)."""
        out = 0
        for i, v in ((1, a), (2, b), (3, y)):
            share = 1
            for j in (1, 2, 3):
                if j != i:
                    share = HB._times(share, HB._over(j, i ^ j))
            out ^= HB._times(v, share)
        return out
    check("HB2a two pieces tell nothing: every secret is still possible, each in one way", len({third(y, one[0][0], one[1][0]) for y in range(256)}) == 256
          and third(one[2][0], one[0][0], one[1][0]) == 0x2A)
    many = [HB.split(b"\x00" * 64) for _ in range(40)]
    values = [b for m in many for x in m for b in bytes.fromhex(HB.PIECE.fullmatch(x)[5])]
    check("HB2a a secret of zeros gives pieces that look like chance, and never the same twice",
          len({x for m in many for x in m}) == 240 and len(set(values)) == 256 and max(values.count(v) for v in range(256)) < 125, len(set(values)))

    # --- pieces that are wrong are said, and not used --------------------------------------------------------------
    bad = L[1].replace("data=" + L[1].split("data=")[1][:2], "data=" + ("00" if L[1].split("data=")[1][:2] != "00" else "01"))
    check("HB2b a piece with one wrong byte is noticed", "not a whole piece" in refused(HB.join, [L[0], bad, L[2]]))
    check("HB2b a piece that is cut short is noticed", "not a whole piece" in refused(HB.join, [L[0], L[1][:-3], L[2]]))
    check("HB2b pieces of two different keys are not mixed", "different keys" in refused(HB.join, L[:2] + HB.split(S)[2:3]))

    def forged(line, data):
        body = line.split(" data=")[0] + " data=" + data
        return body + " check=" + HB.hashlib.sha256(body.encode()).hexdigest()[:16]
    lie = forged(L[1], "ff" * 256)
    check("HB2b a false piece with a right check is noticed when a fourth is there", "do not belong together" in refused(HB.join, [L[0], lie, L[2], L[3]]))
    check("HB2b the same number twice with two contents is refused", "twice" in refused(HB.join, [L[0], L[1], lie, L[2]]))
    check("HB2b what is said never holds a piece", not any(d in refused(HB.join, [L[0], bad, L[2]]) for d in (L[0][-40:], bad[-40:], L[2][-40:])))

    # --- six machines ---------------------------------------------------------------------------------------------
    os.makedirs(B)
    text(os.path.join(B, "config.json"), '{"roots": [{"path": "x"}], "send": ["x"]}')
    NAMES, pub = ["laptop", "tetsu", "f", "g", "h", "phone"], {}
    for n in NAMES + ["new"]:
        base = os.path.join(T, "m", n)
        os.makedirs(base)
        pub[n] = text(os.path.join(T, n + ".asc"), HB.holder(n, base))
    check("HB2c each machine has a key of its own and gives only the public half", len({text(p) for p in pub.values()}) == 7
          and all("PUBLIC KEY" in text(p) and "PRIVATE" not in text(p) for p in pub.values()))
    check("HB2c asked again, a machine gives the same half", HB.holder("f", os.path.join(T, "m", "f")) == text(pub["f"]))
    check("HB2c a name with a path is refused", refused(HB.holder, "../x", T))
    six, said = [pub[n] for n in NAMES], []
    check("HB2c five holders, or one of them twice, make no key",
          HB.make_key_in_pieces(six[:5], said.append) == 1 and HB.make_key_in_pieces(six[:5] + six[:1], said.append) == 1
          and HB.make_key_in_pieces(six[:5] + [text(os.path.join(T, "again.asc"), text(six[0]))], said.append) == 1
          and HB.make_key_in_pieces(six[:5] + [os.path.join(T, "none.asc")], said.append) == 1 and not os.path.exists(os.path.join(B, HB.LOCKED)), said)

    seen, real = [], HB.split
    HB.split = lambda s, *a: seen.append(s) or real(s, *a)
    shown = io.StringIO()
    with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(shown):
        rc = HB.make_key_in_pieces(six)
    HB.split = real
    if not seen:
        print("the key was not made: " + shown.getvalue())
    secret = seen[0].decode()
    check("HB2d the key is made, and the config names it", rc == 0 and '"recipient"' in text(os.path.join(B, "config.json")), shown.getvalue())
    everything = b""
    for d, _dirs, files in os.walk(T):
        for f in files:
            with contextlib.suppress(OSError), open(os.path.join(d, f), "rb") as fh:
                everything += fh.read()
    check("HB2d the secret is long, was never shown, and lies in no file", len(secret) == 67 and secret not in shown.getvalue() and secret.encode() not in everything
          and b"covenant-key-piece" not in everything)
    check("HB2d a second time changes nothing", HB.make_key_in_pieces(six, said.append) == 1)
    P = {n: os.path.join(B, "pieces", n + ".piece.asc") for n in NAMES}
    check("HB2d there is a piece for each", all(os.path.isfile(x) for x in P.values()))
    check("HB2d a machine cannot open the piece of another", "another holder" in refused(HB.hand_on, P["g"], pub["new"], os.path.join(T, "m", "f")))

    # --- the PC that made it is gone; three others help a new machine ------------------------------------------------
    new, handed = os.path.join(T, "m", "new"), {}
    for n in NAMES[1:]:
        handed[n] = text(os.path.join(T, "for-new-" + n), HB.hand_on(P[n], pub["new"], os.path.join(T, "m", n)))
    check("HB2e what a holder hands on is locked again", all("PGP MESSAGE" in text(x) and "covenant-key-piece" not in text(x) for x in handed.values()))
    check("HB2e two of them are not enough", "needed" in refused(HB.from_pieces, [handed["f"], handed["g"]], new))
    check("HB2e any three of the five that are left give the secret", all(HB.from_pieces(list(x), new) == secret for x in itertools.combinations(handed.values(), 3)))
    c = HB.config(B, whole=False)
    p = HB.gpg(c, "--trust-model", "always", "--recipient", c["recipient"], "--encrypt", base=B, stdin=-1, stdout=-1, stderr=-1)
    sealed = p.communicate(b"a line of the records")[0]
    with HB.Opener(c, HB.from_pieces([handed["tetsu"], handed["f"], handed["h"]], new), B) as key:
        check("HB2e and with it a copy opens", key.opened == 1 and key.read(sealed) == b"a line of the records")
finally:
    shutil.rmtree(T, ignore_errors=True)
print("HB2: %d/%d passed" % (sum(R), len(R)))
sys.exit(0 if all(R) else 1)
