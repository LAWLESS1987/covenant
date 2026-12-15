#!/usr/bin/env python3
"""HM4. Exercise the snapshot checkout from main() using only local Git.

Keep the former clone as a positive control for conversion. Compare bytes at
the boundary before upload. Real Git runs, both hosting services are doubles.
"""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import Mock, patch

from tools import hf_mirror as mirror


PLAIN = b"line one\nline two\nline three\n"
BINARY = b"\x00binary\r\n\xff\n"
FILES = {"plain.txt": PLAIN, "bytes.bin": BINARY, "text.txt": PLAIN, "explicit.txt": PLAIN,
         ".gitattributes": b"text.txt text\nexplicit.txt text eol=crlf\n"}


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE)


def same(data, blob):
    return data == blob and hashlib.sha256(data).digest() == hashlib.sha256(blob).digest()


def local_checks(root):
    source = root / "source"
    source.mkdir()
    git(source, "init", "-q")
    for name, data in FILES.items():
        (source / name).write_bytes(data)
    git(source, "add", ".")
    git(source, "-c", "user.name=fixture", "-c", "user.email=test@example.invalid",
        "commit", "-qm", "fixture")
    blobs = {name: git(source, "cat-file", "blob", "HEAD:" + name) for name in FILES}

    config = root / "global"
    initial = b"[core]\n\tautocrlf = true\n\teol = crlf\n"
    config.write_bytes(initial)
    url = source.as_uri()
    old = root / "control"
    auth = "http.extraHeader=" + mirror._auth_header("x-access-token", "fixture")
    git(root, "-c", auth, "clone", "--depth", "1", url, str(old))
    crlf = PLAIN.replace(b"\n", b"\r\n")
    yield "control converts LF to CRLF", blobs == FILES and (old / "plain.txt").read_bytes() == crlf
    yield "control preserves binary", same((old / "bytes.bin").read_bytes(), blobs["bytes.bin"])

    repos = [dict(name=n, full="example/" + n, private=True, clone_url=url)
             for n in ("files", "history", "held")]
    feed = {"status": "ok", "repos": {"files": {"snapshot_copies": ["hf"]}, "history": {}}}
    hub = Mock()
    hub.HfApi.return_value.whoami.return_value = {"name": "example"}
    captured = {}

    def inspect_snapshot(name, work, *args, **kwargs):
        for path in FILES:
            captured[path] = (Path(work) / path).read_bytes()
        captured["settings"] = git(work, "config", "--local", "--name-only", "--list").lower().splitlines()
        return True, "local capture"

    with patch.dict(sys.modules, {"huggingface_hub": hub}), \
            patch.object(mirror, "list_owned_repos", return_value=repos), \
            patch.object(mirror, "read_feed", return_value=(feed, "")), \
            patch.object(mirror, "snapshot_to_hf", side_effect=inspect_snapshot) as snapshot, \
            patch.object(mirror, "guarded_push", return_value=(True, "local capture")) as push, \
            patch.object(mirror, "_run", wraps=mirror._run) as run:
        result = mirror.main([])

    yield "snapshot and history run once, missing feed entry held", (
        result == 0 and snapshot.call_count == push.call_count == 1 and
        snapshot.call_args.args[0] == "files" and hub.create_repo.call_count == run.call_count == 2)
    yield "plain file matches the committed blob", same(captured["plain.txt"], blobs["plain.txt"])
    yield "binary with CRLF matches the committed blob", same(captured["bytes.bin"], blobs["bytes.bin"])
    yield "text uses LF despite inherited core.eol", same(captured["text.txt"], blobs["text.txt"])
    yield "explicit eol=crlf still wins", captured["explicit.txt"] == crlf
    yield "only the snapshot clone receives temporary overrides", (
        [c.args[0][:-1] for c in run.call_args_list] == [
            ["git", "-c", auth, "-c", "core.autocrlf=false", "-c", "core.eol=lf", "clone", "--depth", "1", url],
            ["git", "-c", auth, "clone", "--mirror", url]] and
        all(c.kwargs == {"redact": "fixture"} for c in run.call_args_list))
    yield "no persistent overrides", (
        config.read_bytes() == initial and not {b"core.autocrlf", b"core.eol"}.intersection(captured["settings"]))


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(HOME=str(root), XDG_CONFIG_HOME=str(root), GIT_CONFIG_GLOBAL=str(root / "global"),
                   GIT_CONFIG_NOSYSTEM="1", GIT_ATTR_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file",
                   GITHUB_TOKEN="fixture", HF_TOKEN="fixture")
        with patch.dict(os.environ, env, clear=True):
            results = list(local_checks(root))
    for label, ok in results:
        print("ok" if ok else "FAIL", label)
    passed = sum(ok for _, ok in results)
    print("HM4: %d/%d passed" % (passed, len(results)))
    return int(passed != len(results))


if __name__ == "__main__":
    sys.exit(main())
