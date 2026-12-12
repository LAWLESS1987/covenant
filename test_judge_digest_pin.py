"""Exercise the workflow's actual pull step on a cached GGUF fixture."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import textwrap

workflow = Path(__file__).with_name(".github").joinpath("workflows/judge.yml").read_text()
step = workflow.split("      - name: Pull the model", 1)[1].split("run: |", 1)[1].split("      - name:", 1)[0]
script = textwrap.dedent(step).strip()
pins = re.findall(r"REV=[0-9a-f]{40}; SHA256=[0-9a-f]{64};", workflow)
assert len(pins) == workflow.count("REPO=") - 1 and pins
assert "/resolve/$GGUF_REV/$GGUF_FILE" in script
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp, "fixture.gguf")
    env = dict(os.environ, GGUF_PATH="./"+path.name, GGUF_REPO="fixture", GGUF_REV="rev", GGUF_FILE="fixture.gguf", GGUF_BYTES="4", GGUF_SHA256=hashlib.sha256(b"good").hexdigest())
    for data, download, expected in [(b"swap","evil",False),(b"swap","good",True),(b"good","evil",True)]:
        path.write_bytes(data)
        env["DOWNLOAD"] = download
        fixture = 'curl() { printf "%s" "$DOWNLOAD" > "$GGUF_PATH"; }\n'
        result = subprocess.run(["bash", "-c", fixture + script], cwd=tmp, env=env)
        assert (result.returncode == 0) == expected
        assert Path(tmp, "t_pulled").exists() == expected
print("3/3 passed")
