"""Exercise the workflow's actual pull step on a cached GGUF fixture."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

def posix_shell():
    """The bash this test runs the workflow's step with.

    On Windows a bare "bash" handed to CreateProcess is found in System32 first, and that one is the WSL launcher:
    with no distribution installed it prints an install hint and exits non-zero, so every case here read as a
    refusal and the first assertion failed (the Windows CI job on pull request #196, 2026-12-12). The workflow's
    own step runs under Git's bash, so that is the one to use: beside git, never the one under the system root.
    """
    if os.name != "nt":
        return "bash"
    system_root = os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows"))
    found = []
    git = shutil.which("git")
    if git:
        top = Path(git).resolve().parent
        for up in (top.parent, top.parent.parent):
            found += [up / "bin" / "bash.exe", up / "usr" / "bin" / "bash.exe"]
    on_path = shutil.which("bash")
    if on_path:
        found.append(Path(on_path))
    for candidate in found:
        if candidate.is_file() and not os.path.normcase(str(candidate)).startswith(system_root):
            return str(candidate)
    print("NO RESULT: no POSIX shell beside git on this Windows machine, so the workflow's step was not run")
    sys.exit(2)


workflow = Path(__file__).with_name(".github").joinpath("workflows/judge.yml").read_text()
step = workflow.split("      - name: Pull the model", 1)[1].split("run: |", 1)[1].split("      - name:", 1)[0]
script = textwrap.dedent(step).strip()
pins = re.findall(r"REV=[0-9a-f]{40}; SHA256=[0-9a-f]{64};", workflow)
assert len(pins) == workflow.count("REPO=") - 1 and pins
assert "/resolve/$GGUF_REV/$GGUF_FILE" in script
shell = posix_shell()
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp, "fixture.gguf")
    env = dict(os.environ, GGUF_PATH="./"+path.name, GGUF_REPO="fixture", GGUF_REV="rev", GGUF_FILE="fixture.gguf", GGUF_BYTES="4", GGUF_SHA256=hashlib.sha256(b"good").hexdigest())
    for data, download, expected in [(b"swap","evil",False),(b"swap","good",True),(b"good","evil",True)]:
        path.write_bytes(data)
        env["DOWNLOAD"] = download
        fixture = 'curl() { printf "%s" "$DOWNLOAD" > "$GGUF_PATH"; }\n'
        result = subprocess.run([shell, "-c", fixture + script], cwd=tmp, env=env)
        assert (result.returncode == 0) == expected
        assert Path(tmp, "t_pulled").exists() == expected
print("3/3 passed")
