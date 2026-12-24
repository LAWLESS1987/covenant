#!/usr/bin/env python3
"""VB3 -- verify_bundle.py refuses a manifest that pins one file twice (A525, 2026-12-05).

WHAT BROKE. The check read MANIFEST.sha256 into a dict, so a path listed twice silently took the later hash: a
wrong pin followed by a right one for the same file verified clean. Found by Codex in covenant-satc's copy during
the 2026-12-05 improvement loop; this file's copy had the same line. Codex then showed the first fix still let
"x.py" and "./x.py" through as two keys for one file.

Every check is driven both ways in a scratch tree that holds a copy of verify_bundle.py and two small files. No
.git is needed, so it runs where the runner runs. Standard library only.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "verify_bundle.py")
passed = failed = 0


def check(label, ok, detail=""):
    global passed, failed
    print("%s  %s%s" % ("PASS" if ok else "FAIL", label, ("  -- " + str(detail)) if (detail and not ok) else ""))
    if ok:
        passed += 1
    else:
        failed += 1


def put(root, rel, text):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def run(root, *args):
    env = dict(os.environ)
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        env.pop(k, None)
    p = subprocess.run([sys.executable, "-B", os.path.join(root, "verify_bundle.py")] + list(args),
                       cwd=root, env=env, capture_output=True, text=True, timeout=120)
    return p.returncode, p.stdout + p.stderr


def main():
    print("VB3 -- one pin per file, named one way\n")
    root = tempfile.mkdtemp(prefix="vb3_")
    try:
        shutil.copy(SCRIPT, os.path.join(root, "verify_bundle.py"))
        put(root, "a.txt", "alpha\n")
        put(root, "sub/b.md", "beta\n")
        code, out = run(root, "--write")
        check("VB3.0 the scratch tree's manifest is written", code == 0, out)
        man = os.path.join(root, "MANIFEST.sha256")
        with open(man, encoding="utf-8") as fh:
            good = fh.read()
        code, out = run(root)
        check("VB3.1 the manifest as generated verifies (exit 0)", code == 0, "exit %d: %s" % (code, out))
        rows = [ln for ln in good.splitlines() if ln.endswith("  a.txt")]
        check("VB3.2 the generated manifest names a.txt once", len(rows) == 1, rows)
        right = rows[0] if rows else "0" * 64 + "  a.txt"
        digest = right.split("  ", 1)[0]
        wrong = "0" * 64 + "  a.txt"

        def with_manifest(body):
            with open(man, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(body)
            return run(root)

        code, out = with_manifest(good.replace(right + "\n", wrong + "\n" + right + "\n"))
        check("VB3.3 a wrong pin then a right pin for one file is refused and named (it verified clean)",
              code != 0 and "LISTED TWICE  a.txt" in out, "exit %d: %s" % (code, out))
        code, out = with_manifest(good + wrong + "\n")
        check("VB3.4 a right pin then a wrong pin is refused as a repeat too", code != 0 and
              "LISTED TWICE  a.txt" in out, "exit %d: %s" % (code, out))
        # ".." alone and a row naming a folder (Codex, second review 2026-12-05): both were opened as files and the
        # check crashed with a traceback instead of an answer.
        for spelling in ("./a.txt", "sub/../a.txt", "sub//b.md", "sub\\b.md", "../a.txt", ".."):
            code, out = with_manifest(good + digest + "  " + spelling + "\n")
            check("VB3.5 a second spelling of a listed file is refused and named (%s)" % spelling,
                  code != 0 and "NOT A CANONICAL PATH  " + spelling in out and "Traceback" not in out,
                  "exit %d: %s" % (code, out))
        code, out = with_manifest(good + digest + "  A.TXT\n")
        check("VB3.5c the same file in different capitals is refused as a repeat (two pins for one file on Windows)",
              code != 0 and "LISTED TWICE  A.TXT" in out, "exit %d: %s" % (code, out[-300:]))
        code, out = with_manifest(good + digest + "  sub\n")
        check("VB3.5b a row naming a folder is reported CHANGED/MISSING, with no traceback",
              code == 1 and "CHANGED/MISSING  sub" in out and "Traceback" not in out, "exit %d: %s" % (code, out[-300:]))
        code, out = with_manifest(good)
        check("VB3.6 with the generated manifest back, the tree verifies again (exit 0)", code == 0,
              "exit %d: %s" % (code, out))
        put(root, "a.txt", "alpha, changed\n")
        code, out = run(root)
        check("VB3.7 a changed file still fails with CHANGED/MISSING, as before", code == 1 and
              "CHANGED/MISSING  a.txt" in out, "exit %d: %s" % (code, out))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("\nVB3: %d/%d passed" % (passed, passed + failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
