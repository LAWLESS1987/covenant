"""Break covenant_pq_slow.py on purpose, one way at a time, in a temp copy, and see which PQ1 checks go red.
A mutation that leaves PQ1 green is a hole in the test. Usage: python tools/pq1_mutate.py   (about a minute; writes only to temp folders)
"""
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mod = io.open(os.path.join(SRC, "covenant_pq_slow.py"), encoding="utf-8").read()

MUTATIONS = [
    ("a missing id is treated as the default one",
     '    alg = rec.get("alg")\n    if alg is None:\n        return REFUSED, "no algorithm id inside the signed bytes", None\n',
     '    alg = rec.get("alg") or ALG\n'),
    ("the allow-list and the key's recorded algorithm are not checked",
     '    if alg not in ALLOWED:\n        return REFUSED, "algorithm id %r is not on the allow-list for this frame" % (alg,), None\n'
     '    if alg != key_alg:\n        return REFUSED, "algorithm id %r is not the one recorded for this key (%r)" % (alg, key_alg), None\n',
     '    if alg not in ALLOWED:\n        alg = ALG\n'),
    ("only the key's recorded algorithm is not checked",
     '    if alg != key_alg:\n        return REFUSED, "algorithm id %r is not the one recorded for this key (%r)" % (alg, key_alg), None\n',
     ''),
    ("no usable openssl reads as OK",
     '    if not ok:\n        return UNDETERMINED, why, None\n    with tempfile',
     '    if not ok:\n        return OK, why, rec\n    with tempfile'),
    ("the signature is never checked",
     '            said_yes = r.returncode == 0 and b"Signature Verified Successfully" in r.stdout\n',
     '            said_yes = True\n'),
    ("the canonical-form check is gone",
     '    if data != canonical:\n        return REFUSED, "the signed bytes are not in the one canonical form", None\n',
     ''),
    ("a number too large to hold crashes the canonical-form check",
     '    except ValueError:        # Codex',
     '    except ZeroDivisionError: # Codex'),
    ("an id outside the signed bytes fills in for a missing one",
     '    alg = rec.get("alg")\n',
     '    alg = rec.get("alg") or envelope.get("alg")\n'),
    ("the kind is not checked",
     '    if expect_kind is not None and rec.get("kind") != expect_kind:\n        return REFUSED, "the record is a %r, not a %r" % (rec.get("kind"), expect_kind), None\n',
     ''),
    ("the key's own algorithm is not checked when verifying",
     '    if not key_is(alg, pubkey_path):\n        return REFUSED, "the public key is not a %s key, whatever the record says" % alg, None\n',
     ''),
    ("the key's own algorithm is not checked when signing",
     '        if not key_is(ALG, pk):\n            raise RuntimeError("cannot sign: the key is not a %s key" % ALG)\n',
     ''),
    ("a yes is believed without the corrupted-copy control",
     '                if rb.returncode == 0:\n',
     '                if False:\n'),
    ("a non-string id is not refused first",
     '    if not isinstance(alg, str):                     # Codex, 2026-12-05: "alg": [] crashed the dict lookup below\n'
     '        return REFUSED, "the algorithm id inside the signed bytes is not a string", None\n',
     ''),
    ("NaN and Infinity are written into the signed bytes",
     '                              allow_nan=False).encode("ascii")\n',
     '                              allow_nan=True).encode("ascii")\n'),
    ("NaN and Infinity are read back out of signed bytes",
     ', parse_constant=_not_json)\n',
     ')\n'),
    ("a signing timeout is let through as it is",
     '        except (OSError, subprocess.SubprocessError) as e:\n'
     '            raise RuntimeError("openssl could not sign (%s)" % type(e).__name__) from None\n',
     '        except ZeroDivisionError:\n            raise\n'),
]

survived = 0
for label, old, new in MUTATIONS:
    assert mod.count(old) == 1, (label, mod.count(old))
    d = tempfile.mkdtemp(prefix="pq1mut_")
    try:
        io.open(os.path.join(d, "covenant_pq_slow.py"), "w", encoding="utf-8", newline="\n").write(mod.replace(old, new))
        shutil.copy(os.path.join(SRC, "test_pq1_slow_path.py"), d)
        r = subprocess.run([sys.executable, "test_pq1_slow_path.py"], cwd=d, capture_output=True, text=True, timeout=300)
        out = r.stdout + r.stderr
        red = sorted(set(re.findall(r"FAIL\s+(PQ1\.\d+)", out)), key=lambda x: int(x.split(".")[1]))
        crash = "Traceback" in out
        last = [l for l in out.strip().splitlines() if l.strip()][-1][:60]
        caught = bool(red) or (crash and r.returncode != 0)
        if not caught:
            survived += 1
        print("%s  %-60s -> red: %s%s  [%s]" % ("caught  " if caught else "SURVIVED", label, ", ".join(red) or "none",
                                                 " (crashed)" if crash else "", last))
    finally:
        shutil.rmtree(d, ignore_errors=True)
print("\n%d mutations, %d survived" % (len(MUTATIONS), survived))
