#!/usr/bin/env python3
"""Report-only approval discovery on immutable Git blobs; never invokes a gate.

Candidate counts are files matching literal searches, never approval-path counts.
Use a full commit id. Output is exclusive-create so an earlier inventory survives.
No private keys, live grants, account status or credential helpers are read.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
EXTENSIONS = frozenset({".py", ".ps1", ".sh", ".js", ".ts", ".tsx", ".jsx", ".bat",
                        ".cmd", ".mjs", ".html", ".htm", ".rs", ".go", ".c", ".cpp",
                        ".java", ".kt", ".dart", ".yml", ".yaml"})
SEARCH = re.compile(r"\b(?:approv\w*|consent\w*|nonce\w*|authori[sz]\w*|permission\w*|"
                    r"confirm\w*|grant\w*|operator\w*)\b|input\s*\(|confirm\s*\(|"
                    r"--(?:go|approve|apply|resume|live|arm|public)\b", re.I)
POLICY_KEYS = frozenset({"granted", "approved_manifests", "armed", "allow_fiat_buys",
                         "daily_plan_required", "require_confirmation_phrase", "accepted",
                         "decided_by", "written_by", "authority_roles"})


def git(*args, data=None):
    return subprocess.check_output(["git", *args], cwd=ROOT, input=data)


def policy_keys(value):
    keys = set()
    if isinstance(value, dict):
        keys.update(POLICY_KEYS.intersection(value))
        for item in value.values():
            keys.update(policy_keys(item))
    elif isinstance(value, list):
        for item in value:
            keys.update(policy_keys(item))
    return keys


def discover(commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("supply a full commit id, not a mutable or abbreviated ref")
    assert git("cat-file", "-t", commit).strip() == b"commit"
    entries = []
    for entry in git("ls-tree", "-r", "-z", commit).split(b"\0"):
        if not entry:
            continue
        header, path = entry.split(b"\t", 1)
        mode, kind, oid = header.decode().split()
        entries.append((kind, oid, path.decode("utf-8")))
    selected = [(oid, name) for kind, oid, name in entries if kind == "blob" and
                (Path(name).suffix.lower() in EXTENSIONS or Path(name).suffix.lower() == ".json")]
    response = io.BytesIO(git("cat-file", "--batch", data=b"".join(oid.encode() + b"\n" for oid, _ in selected)))
    candidates, policies, unreadable = [], [], []
    source_files = json_files = 0
    for oid, name in selected:
        got, kind, size = response.readline().decode().strip().split()
        assert got == oid and kind == "blob"
        raw = response.read(int(size))
        assert response.read(1) == b"\n"
        suffix = Path(name).suffix.lower()
        is_source = suffix in EXTENSIONS
        source_files += is_source
        json_files += suffix == ".json"
        common = {"path": name, "git_blob": oid, "sha256_git_blob_bytes": hashlib.sha256(raw).hexdigest()}
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            unreadable.append(common)
            continue
        if is_source:
            hits = [n for n, line in enumerate(text.splitlines(), 1) if SEARCH.search(line)]
            if hits:
                candidates.append(dict(common, hit_lines=hits, lines=len(text.splitlines())))
        if suffix == ".json":
            try:
                keys = sorted(policy_keys(json.loads(text)))
            except (ValueError, RecursionError):
                keys = []
            if keys:
                policies.append(dict(common, matched_keys=keys))
    assert not response.read()
    return {"source_commit": commit, "unit": "files and literal source-line hits, not approval paths",
            "tracked_entries": len(entries), "tracked_blob_files": sum(k == "blob" for k, _, _ in entries),
            "source_files_scanned": source_files, "source_candidate_files": len(candidates),
            "json_files_scanned": json_files, "json_policy_candidate_files": len(policies),
            "extensions": sorted(EXTENSIONS), "search_pattern": SEARCH.pattern,
            "policy_keys": sorted(POLICY_KEYS), "unreadable_as_utf8": unreadable,
            "source_candidates": candidates, "policy_candidates": policies,
            "limits": "Static keyword discovery can miss constructed names, other languages, untracked/private code, external services and runtime custody. Test, example, archived and prose hits remain candidates, not actions."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", required=True, help="full immutable source commit id")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = discover(args.ref)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k.endswith("_files") or k.endswith("_scanned") or
                      k in ("source_commit", "tracked_entries", "unit", "unreadable_as_utf8")}, indent=1))


if __name__ == "__main__":
    main()
