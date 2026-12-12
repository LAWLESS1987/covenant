"""PM1 -- the planets a node draws come from COVENANT_MESH, else the node-local ops/local_mesh.txt, else the
laptop's own three (2026-12-12, Lawrence: "update the planets on the app. Locally.").

  PM1.1  with neither, the default is the laptop's A, B, C on loopback (unchanged behaviour)
  PM1.2  a local file names the planets, one per line or comma separated, with comments ignored
  PM1.3  COVENANT_MESH still wins over the file
  PM1.4  an empty or unreadable file falls back to the default, never to nothing
  PM1.5  the file is gitignored, so mesh addresses never reach the repository
"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_pc3d as P  # noqa: E402

checks = []


def check(label, ok, detail=""):
    checks.append(bool(ok))
    print("  %s %s%s" % ("ok  " if ok else "FAIL", label, ("  -- %s" % (detail,)) if detail and not ok else ""))


saved_env, saved_path = os.environ.pop("COVENANT_MESH", None), P.LOCAL_MESH
try:
    with tempfile.TemporaryDirectory() as tmp:
        f = os.path.join(tmp, "local_mesh.txt")
        P.LOCAL_MESH = f
        default = [("this PC", "127.0.0.1", p) for p in (5000, 5020, 5060)]
        check("PM1.1 with no setting and no file, the laptop's own three", P.mesh_targets() == default)
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("# the planets\nthis PC=127.0.0.1:5000\nthis PC=127.0.0.1:5020, this PC=127.0.0.1:5060\n"
                     "box-one=10.0.0.9:5080  # a fourth node\nbox-two=10.0.0.10:5100\n\n")
        got = P.mesh_targets()
        check("PM1.2 the local file names the planets, comments and blank lines ignored",
              got == default + [("box-one", "10.0.0.9", 5080), ("box-two", "10.0.0.10", 5100)], got)
        os.environ["COVENANT_MESH"] = "X=1.2.3.4:5000"
        check("PM1.3 COVENANT_MESH wins over the file", P.mesh_targets() == [("X", "1.2.3.4", 5000)])
        del os.environ["COVENANT_MESH"]
        open(f, "w").close()
        check("PM1.4a an empty file falls back to the default", P.mesh_targets() == default)
        P.LOCAL_MESH = os.path.join(tmp, "absent.txt")
        check("PM1.4b an absent file falls back to the default", P.mesh_targets() == default)
finally:
    P.LOCAL_MESH = saved_path
    if saved_env is not None:
        os.environ["COVENANT_MESH"] = saved_env

# Read .gitignore itself: the sweep runs suites in a staged copy with no .git, where `git check-ignore` cannot answer.
gi = os.path.join(HERE, ".gitignore")
if os.path.isfile(gi):
    with open(gi, encoding="utf-8") as fh:
        ignored = {line.strip() for line in fh}
    check("PM1.5 ops/local_mesh.txt is listed in .gitignore", "ops/local_mesh.txt" in ignored)
else:
    print("  NOT RUN PM1.5 -- this copy has no .gitignore (the staged sweep); it runs in a checkout")
print("PM1: %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
