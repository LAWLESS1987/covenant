"""Inventory direct subprocess calls requesting text mode without an explicit encoding.

Count calls, including text-mode calls whose pipes depend on runtime options. Inspect
tracked Python sources only. This cannot see Popen pipes read by hand, check_output
through wrappers, dynamic imports, arbitrary **kwargs or the runtime value of a variable.
We flag nonliteral text flags conservatively. File-level import aliases identify calls;
a local name rebound to something else can give a false positive.
"""
import ast
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "ops/subprocess_encoding_baseline.json"
APIS = {"Popen", "run", "call", "check_call", "check_output"}


def enabled(node):
    return node is not None and (not isinstance(node, ast.Constant) or bool(node.value))


def inspect_source(source, filename):
    tree = ast.parse(source, filename=filename)
    modules, functions = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(a.asname or a.name for a in node.names if a.name == "subprocess")
        elif isinstance(node, ast.ImportFrom) and node.module == "subprocess" and not node.level:
            functions.update({a.asname or a.name: a.name for a in node.names if a.name in APIS})
    findings = []
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        func = call.func
        if isinstance(func, ast.Name):
            api = functions.get(func.id)
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in modules:
            api = func.attr
        else:
            continue
        if api not in APIS:
            continue
        opts = {kw.arg:kw.value for kw in call.keywords}
        # Popen's positional universal_newlines argument is forwarded by run/call
        # and the check_* helpers via their *popenargs.
        universal = opts.get("universal_newlines", call.args[11] if len(call.args)>11 else None)
        if enabled(opts.get("encoding")):
            continue
        if any(enabled(flag) for flag in (universal,opts.get("text"),opts.get("errors"))):
            findings.append({"path":filename,"line":call.lineno,"api":api})
    return sorted(findings,key=lambda row:row["line"])


def inventory():
    raw = subprocess.check_output(["git","ls-files","-z","--","*.py"],cwd=ROOT)
    # .trash/ holds retired evidence (rule 10), kept as it was; it is not live code (A573, the shape of A555).
    paths = sorted(p for p in map(os.fsdecode, raw.split(b"\0")) if p and not p.startswith(".trash/"))
    return paths, [row for p in paths for row in inspect_source((ROOT/p).read_bytes(), p)]


def within_budget(rows, baseline):
    """No file may hold more of these calls than its own baseline. A total let one file grow while another shrank."""
    return not over_budget(rows, baseline)


def over_budget(rows, baseline):
    now, was = (Counter(r["path"] for r in part) for part in (rows, baseline))
    return {p: (n, was[p]) for p, n in sorted(now.items()) if n > was[p]}


if __name__ == "__main__":
    files, rows = inventory()
    print(json.dumps(rows,indent=1))
    print(f"{len(rows)} calls across {len(files)} tracked Python files",file=sys.stderr)

