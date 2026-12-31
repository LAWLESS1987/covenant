#!/usr/bin/env python3
"""tools/held_sort.py -- what to read first in an update that is held. It is a reading order; it decides nothing.

Lawrence, 2026-12-25: "Build them", to the offer "A held update comes with a list of what to read first." The idea,
the groups and the first version are the Hugging Face chat's, of the same day; this carries them into the update
check (A618).

WHY. tools/covenant_adopt.py holds an update by the NAMES of its files, broadly on purpose: a false hold costs a
glance. So most of what it names is not what matters. In the 59 merges from 6d87035c to f3513382 it named 53 files of
537, and 6 of those are code this system runs.

  python tools/held_sort.py BASE [HEAD]        the whole list, then the same merge by merge (HEAD: origin/main)
  python tools/held_sort.py --json BASE HEAD   the groups only, as JSON: what the update check asks for

THE GROUPS, in the order to read them:
  runs_here    code this system runs: what its STARTERS name (the watchdog, its guard, the timers, the launchers), the
               update check with its test runner, and everything those load when they start
  settings     not code, and a program names it: a policy, a grant, a switch; and what steers git, GitHub or the AI
               sessions that work here (dot files and dot folders, CLAUDE.md, AGENTS.md)
  not_held     it runs here, or it steers those, but the rule does not name it, so it was NOT held for it. The rule cannot
               say this itself
  other_code   code that is loaded later or started by hand, and files of a kind not known here
  not_listed   other code, tests and settings that the rule does not name: also NOT held. The update check says how many
               there are; only the whole list names them
  tests        those the rule names
  name_only    only the name matched: documents, evidence, and code of which only comments or docstrings changed
Whether code changed is judged on the file as Python itself reads it, from its bytes, so an encoding line or a lone
carriage return cannot pass hidden code off as a comment. What cannot be parsed, or is too much to parse, counts as
changed. Every held file stays held and stays in the list: the last group says "read last", never "skip".

WHAT IT CANNOT SEE. A program that something else than STARTERS starts (a job made by hand on one machine), a module
loaded by a call instead of an `import`, data that no program names in full (found by a pattern, or a model file), what
lies in a folder of records and is not held, and a program that acts on its own docstring. It reads git only: nothing on
disk, and nothing of either version is run.
LICENCE: public domain.
"""
from __future__ import annotations

import ast
import itertools
import json
import os
import re
import subprocess
import sys
import warnings

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import covenant_adopt as A                       # noqa: E402 -- the rule of the check that runs, never the incoming one's

# The files that start this system's programs. The programs are found by reading these, not listed here; CA2 fails when
# the watchdog, its guard or a timer starts something this does not find.
STARTERS = ("covenant_watchdog.py", "covenant_watchdog_guard.py", "linux/install_timers.sh", "covenant_prod.bat",
            "TRADER_TASK.bat", "START_SEAL_SERVICE.bat")
ITSELF = ("tools/covenant_adopt.py", "tools/held_sort.py", "tools/node_consult.py", "covenant_one.py")
COMPILED = (".pyd", ".so", ".pyc")
CODE = (".py", ".ps1", ".cmd", ".bat", ".vbs", ".sh", ".yml", ".yaml", ".js", ".mjs", ".ts", ".kt", ".java", ".gradle") + COMPILED
SAYS = (".md", ".txt", ".json", ".jsonl", ".csv", ".log", ".sha256")   # data and documents. Any other kind counts as code
GROUPS = (("runs_here", "code that runs here"),
          ("settings", "settings and switches a program reads"),
          ("not_held", "NOT HELD by name, though it runs here, or steers git, GitHub or an AI session here"),
          ("other_code", "other code"),
          ("not_listed", "NOT HELD by name either: other code, tests, and files a program names"),
          ("tests", "tests"),
          ("name_only", "only the name matched: read last"))
_NAMED = re.compile(rb"(?:%~dp0)?([A-Za-z0-9_-]+\.(?:py|ps1|cmd|bat|vbs|sh))\b")     # %~dp0: a .bat's own folder
# It parses files of an update that nobody has read. Half a megabyte written for the purpose takes 490 MB to parse, about
# 1 KB for each word, sign or line end. The largest program here has 200,000 of those, in 0.9 MB.
_WORD = re.compile(rb"\w+|[^\w\s]|\n")
_TOO_MANY = 300_000                              # of them in one file: it is not parsed
_TOO_BIG, _TOO_MUCH = 2_000_000, 100_000_000     # bytes of one file: it is not read; of all of them: there is no list
_DOCUMENTED = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _git(args, data=None):
    r = subprocess.run(["git", "--no-optional-locks"] + args, input=data, capture_output=True, timeout=100,
                       creationflags=A._NOWIN)
    if r.returncode:
        raise RuntimeError("git %s: %s" % (args[0], r.stderr.decode("utf-8", "replace").strip()[:160]))
    return r.stdout


def _names(raw):
    return raw.decode("utf-8", "surrogateescape").split("\0")


def kept(path):
    """True in a folder of records and evidence. A script there is a copy or a one-off, not part of what runs."""
    return path.startswith(("eval/", "docs/", "pending", "logs/", ".trash/")) or (
        path.startswith("ops/") and path.count("/") > 1)


def steers(path):
    """True for what git, GitHub or an AI session that opens this folder obeys, though no program names it."""
    name = path.rsplit("/", 1)[-1]
    return name.startswith(".git") or name in ("CLAUDE.md", "AGENTS.md") or (path.startswith(".") and not kept(path))


def module(path):
    """The file name of the program this one is loaded as, or INSTEAD of: Python takes x/__init__.py, and a compiled
    x.pyd or x.so, before x.py."""
    folder, _, name = path.rpartition("/")
    if name.startswith("__init__."):
        return folder.rsplit("/", 1)[-1] + ".py"
    return name.split(".")[0] + ".py" if name.endswith(COMPILED) else name


def parse(raw):
    """A program as Python reads it, or None when Python cannot, or when it is too much to parse."""
    if raw is None or next(itertools.islice(_WORD.finditer(raw), _TOO_MANY, None), None):
        return None
    try:
        return ast.parse(raw)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


# ------------------------------------------------------------------------------------------------ reading git --
class Files:
    """The files of commits, read from git. Each content is fetched once. What was parsed is not kept, only its answer."""

    def __init__(self):
        self.raw, self.known = {}, {}

    def of(self, commit):
        """{path: (mode, blob id)} of one commit."""
        out = {}
        for row in _names(_git(["ls-tree", "-r", "-z", "--full-tree", commit])):
            meta, _, path = row.partition("\t")
            if path and meta.split()[1] == "blob":
                out[path] = (meta.split()[0], meta.split()[2])
        return out

    def load(self, ids):
        ids = sorted(set(ids) - set(self.raw))
        if not ids:
            return
        self.raw.update(dict.fromkeys(ids))                              # None: not here (a partial clone), or too big
        rows = [r.split() for r in _git(["cat-file", "--batch-check"], ("\n".join(ids) + "\n").encode()).splitlines()]
        fit = [r[0] for r in rows if len(r) == 3 and int(r[2]) <= _TOO_BIG]
        if sum(int(r[2]) for r in rows if r[0] in set(fit)) > _TOO_MUCH:
            raise RuntimeError("its programs are too much to read: %d files" % len(fit))
        out, at = _git(["cat-file", "--batch"], b"\n".join(fit) + b"\n"), 0
        for oid in fit:
            end = out.index(b"\n", at)
            size = int(out[at:end].split()[2])
            self.raw[oid.decode()] = out[end + 1:end + 1 + size]
            at = end + 2 + size

    def parsed(self, oid):
        self.load([oid])
        return parse(self.raw[oid])

    def imports(self, oid):
        if oid not in self.known:
            tree = self.parsed(oid)
            self.known[oid] = _imports(tree) if tree else set()
        return self.known[oid]

    def starter(self, oid):
        """Its first line, when that names the program to start it with ("#!..."). To Python that is a comment."""
        first = self.raw[oid].split(b"\n", 1)[0]
        return first if first.startswith(b"#!") else b""

    def same(self, path, was, now):
        """True when nothing that runs differs between two versions of a file: comments and docstrings only, or, in
        the test runner, tests added to its list."""
        if not was or not now or was[0] != now[0] or not path.endswith(".py"):
            return False
        pair = (path == "covenant_one.py", was[1], now[1])
        if pair not in self.known:
            a, b = self.parsed(was[1]), self.parsed(now[1])
            self.known[pair] = a is not None and b is not None and self.starter(was[1]) == self.starter(now[1]) and (
                equal(a, b) or (pair[0] and only_adds_tests(a, b)))
        return self.known[pair]


def _parts(node):
    """The fields of a node, without its docstring."""
    for name in node._fields:
        v = getattr(node, name, None)
        if name == "body" and isinstance(node, _DOCUMENTED) and v and isinstance(v[0], ast.Expr) and isinstance(
                getattr(v[0].value, "value", None), str):
            v = v[1:]
        yield v


def equal(a, b):
    """Whether two parsed files are the same program, whatever their comments, layout and docstrings say."""
    todo = [(a, b)]
    while todo:
        x, y = todo.pop()
        if type(x) is not type(y):
            return False
        if isinstance(x, ast.AST):
            todo += zip(_parts(x), _parts(y))
        elif isinstance(x, list):
            if len(x) != len(y):
                return False
            todo += zip(x, y)
        elif x != y:
            return False
    return True


def only_adds_tests(a, b):
    """True when the runner differs only by tests ADDED to its list SUITES: with them taken out again (which changes `b`)
    it is the same program. So a test taken out or moved is a change, and a second list, and an added entry that is
    anything but a test file's name and plain values: Python would run what stands there."""
    def lists(tree):
        return [n.value for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.List)
                and getattr(n.targets[0], "id", "") == "SUITES"]

    def is_test(e):
        said = [getattr(x, "value", None) for x in e.elts if isinstance(x, ast.Constant)] if isinstance(e, ast.Tuple) else []
        return bool(said) and len(said) == len(e.elts) and re.fullmatch(r"test_\w+\.py", str(said[0])) is not None
    la, lb = lists(a), lists(b)
    if not (la and lb):
        return False
    had = {ast.dump(e) for e in la[0].elts}
    lb[0].elts = [e for e in lb[0].elts if ast.dump(e) in had or not is_test(e)]
    return equal(a, b)


# ------------------------------------------------------------------------------------------------ what runs here --
def _imports(tree):
    """The names a file imports when it STARTS: at the top, in a `try` or an `if` there too, never in a function."""
    out, todo = set(), list(tree.body)
    while todo:
        n = todo.pop()
        if isinstance(n, ast.Import):
            out |= {part for a in n.names for part in a.name.split(".")}
        elif isinstance(n, ast.ImportFrom):
            out |= set((n.module or "").split(".")) | {a.name for a in n.names}
        elif not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            todo += [c for c in ast.iter_child_nodes(n) if isinstance(c, (ast.stmt, ast.excepthandler, ast.match_case))]
    return out


def running(files, tree):
    """The files of one version that this system runs, and the programs' texts: ({path}, [bytes])."""
    code = {p: v[1] for p, v in tree.items() if p.endswith(CODE) and p.count("/") <= 1 + ("/__init__." in p) and not kept(p)
            and not p.rsplit("/", 1)[-1].startswith("test_")}
    files.load(code.values())
    by_name = {}
    for p in code:
        by_name.setdefault(module(p), []).append(p)
    todo = [p for p in ITSELF + STARTERS if p in code]
    for s in [p for p in STARTERS if p in code]:
        for m in _NAMED.finditer(files.raw[code[s]] or b""):
            todo += by_name.get(m.group(1).decode(), [])
    seen = set()
    while todo:
        p = todo.pop()
        if p not in seen:
            seen.add(p)
            for name in files.imports(code[p]) if p.endswith(".py") else ():
                todo += by_name.get(name + ".py", [])
    return seen, [files.raw[i] or b"" for i in code.values()]


# ------------------------------------------------------------------------------------------------ the list --
def sort_held(base, head, files=None):
    """The groups of one update, `base` being the commit a node is on and `head` the incoming one."""
    files = files or Files()
    head = _git(["rev-parse", "--verify", head + "^{commit}"]).decode().strip()
    base = _git(["rev-parse", "--verify", base + "^{commit}"]).decode().strip()
    base = _git(["merge-base", base, head]).decode().strip()             # the same range the update check compares
    old, new = files.of(base), files.of(head)
    changed = {p: "A" if p not in old else "D" if p not in new else "M"
               for p in sorted(set(old) | set(new)) if old.get(p) != new.get(p)}
    runs_old, programs = running(files, old)
    runs_new, more = running(files, new)
    runs, programs = runs_old | runs_new, programs + more

    def group(p):
        name = p.rsplit("/", 1)[-1]
        if name.startswith("test_"):
            return "tests"
        if steers(p):
            return "settings"
        code = not p.endswith(SAYS)
        if files.same(p, old.get(p), new.get(p)):
            return "name_only"
        if code and (p in runs or not kept(p)):
            return "runs_here" if p in runs else "other_code"
        # its own name AND its folder's: evidence folders hold copies under the names the real files have
        said, folder = (x.encode("utf-8", "surrogateescape") for x in (name, os.path.basename(os.path.dirname(p))))
        if name.endswith(".md") or not any(said in t and folder in t for t in programs):
            return "name_only"
        return "other_code" if code else "settings"
    held = [p for p in changed if A.SENSITIVE.search(p)]
    files.load(v[p][1] for v in (old, new) for p in changed if p in v and p.endswith(".py") and (p in runs or p in held))
    out = {"base": base, "head": head, "changed": len(changed), "held": len(held), "state": changed}
    for g, _title in GROUPS:
        out[g] = [p for p in held if g not in ("not_held", "not_listed") and group(p) == g]
    free = [p for p in changed if p not in held]
    out["not_held"] = [p for p in free if steers(p) or (p in runs and group(p) == "runs_here")]
    out["not_listed"] = [p for p in free if not steers(p) and p not in runs and not kept(p)
                         and (not p.endswith(SAYS) or group(p) == "settings")]
    out["starters_missing"] = [s for s in STARTERS if s not in new]
    return out


def by_merge(found, files):
    """[(id, date, subject, [files to read])] for every step of the range on its first-parent line, oldest first."""
    fields = _names(_git(["rev-list", "--first-parent", "--reverse", "--format=%P%x00%cs%x00%s%x00",
                          found["base"] + ".." + found["head"]]))
    steps = []
    for i in range(0, len(fields) - 3, 3):
        words = fields[i].split()                                        # "commit <id> <parent> <parent>..."
        if len(words) >= 3:
            steps.append((words[1], words[2], fields[i + 1], fields[i + 2]))
    raw = _names(_git(["diff-tree", "--stdin", "-r", "-z", "--no-renames"],
                      "".join("%s %s\n" % (c, p) for c, p, _d, _s in steps).encode()))
    touched, at, cur = {}, 0, None
    while at < len(raw) and raw[at]:
        if raw[at].startswith(":"):                                      # ":mode mode id id S", then the path
            m0, m1, a, b, st = raw[at][1:].split()
            touched[cur].append((raw[at + 1], (m0, a) if st != "A" else None, (m1, b) if st != "D" else None))
            at += 2
        else:
            cur, at = raw[at].strip(), at + 1
            touched[cur] = []
    read = set(found["runs_here"]) | set(found["settings"]) | set(found["other_code"])
    touched = {c: [r for r in rows if r[0] in read or r[0] in found["not_held"]] for c, rows in touched.items()}
    files.load(v[1] for rows in touched.values() for p, *versions in rows for v in versions if v and p.endswith(".py"))
    return [(c, date, subject, [p if p in read else "+" + p for p, was, now in touched.get(c, [])
                                if not files.same(p, was, now)]) for c, _p, date, subject in steps]


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    if not 1 <= len(args) <= 2 or any(a.startswith("-") for a in args):
        print(__doc__)
        return 2
    warnings.simplefilter("ignore")                                      # what Python says about the files it parses
    files = Files()
    try:
        found = sort_held(args[0], args[1] if len(args) > 1 else "origin/main", files)
        if as_json:
            print(json.dumps({k: v for k, v in found.items() if k != "state"}))
            return 0
        steps = by_merge(found, files)
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        print("could not be listed: %s" % e, file=sys.stderr)
        return 1
    print("%d files changed, %d held by name. All of them stay held: this is the order to read them in."
          % (found["changed"], found["held"]))
    if found["starters_missing"]:
        print("NOT IN THIS VERSION, so what they start was not found: %s" % ", ".join(found["starters_missing"]))
    for n, (g, title) in enumerate(GROUPS, 1):
        print("\n%d. %s (%d)" % (n, title, len(found[g])))
        for p in found[g]:
            word = A.SENSITIVE.search(p)
            print("   %s %s%s" % (found["state"][p], A.plain(p), "   [%s]" % word.group(0).lower() if word else ""))
    shown = [s for s in steps if s[3]]
    print("\nTHE SAME, MERGE BY MERGE, oldest first: %d of %d have something to read ('+': not held by name)"
          % (len(shown), len(steps)))
    for c, date, subject, rows in shown:
        print("   %s %s %s\n        %s" % (c[:12], date, A.plain(subject)[:90], A.plain(", ".join(rows))))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
