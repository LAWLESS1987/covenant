#!/usr/bin/env python3
"""tools/ledger_merge.py -- finish a merge that two lines both ADDING to the record always conflict on.

Lawrence, 2026-12-04: "Set them up to auto-update from main", then "fix the laptop ledger merge too".

WHY. The laptop's live line (claude/improve-miner-circle-back) commits its own records, and main gets records too.
Both append tombstones to docs/RETRACTED.json and entries to docs/KNOWN_ISSUES.md, and both carry the generated
files, so merging main into the live line conflicted every time. tools/covenant_adopt.py read that as "human needed"
and held, and the person who reconciled by hand did the same three things each time ("ledger entries kept,
generated files rebuilt"). This does exactly those three things, and nothing else:

  docs/RETRACTED.json   the union of both sides' tombstones, by id. A tombstone with the same id that differs on the
                        two sides, or another key both sides changed differently, is left for a person.
  docs/KNOWN_ISSUES.md  git's own three-way merge. Where that conflicts, both sides are kept ONLY when every conflict
                        is two pure insertions at the same place (the shape of two lines each appending an entry).
                        A conflict where either side changed an existing line is left for a person: joining it would
                        keep both versions of one paragraph.
                        Each side's added entry is kept whole, ours first (A595).
  docs/CORRECTIONS.md   the list between its two markers is generated and is rebuilt. Everything outside them is
                        written by hand, and is merged by the same rule as KNOWN_ISSUES.md (A595).
  generated files       MANIFEST.sha256 and docs/LOOKBACK_INDEX.md: rebuilt with the repo's own tools after the merge
                        (`regenerate`), never hand-picked from one side.

Any other conflicted path is left for a person, and `resolve` says which.

CLI (run from the repository being merged, mid-merge):
  python tools/ledger_merge.py resolve      # exit 0: every conflict resolved and staged; 1: some left (named)
  python tools/ledger_merge.py regenerate   # rebuild the generated files; exit 0, or 1 if one could not be rebuilt
  python tools/ledger_merge.py verify       # read the merged tombstone ledger; exit 1 if an id is listed twice (A526)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import uuid

RETRACTED = "docs/RETRACTED.json"
APPEND_LEDGERS = ("docs/KNOWN_ISSUES.md",)
CORRECTIONS = "docs/CORRECTIONS.md"
GENERATED = ("MANIFEST.sha256", "docs/LOOKBACK_INDEX.md")     # nothing in these is written by hand
REBUILT = GENERATED + (CORRECTIONS,)                          # what `regenerate` writes and a caller commits


class Unresolved(Exception):
    pass


# A618 (2026-12-25): git runs no hook for this tool. Even `git add` has one (it writes the index), and where core.hooksPath
# is a folder of the repository itself, the hook that would run in a half-merged tree is the INCOMING version's.
_NO_HOOKS = ["-c", "core.hooksPath=" + os.path.join(tempfile.gettempdir(), "no-hooks-" + uuid.uuid4().hex)]


def _git(repo, *args, check=False):
    r = subprocess.run(["git"] + _NO_HOOKS + list(args), cwd=repo, capture_output=True)
    if check and r.returncode:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace")))
    return r


def _stage(repo, n, path):
    """The bytes of one side of a conflicted path (1 base, 2 ours, 3 theirs), or None when that side has none."""
    r = _git(repo, "show", ":%d:%s" % (n, path))
    return r.stdout if r.returncode == 0 else None


def unmerged(repo):
    # 2026-12-05 (Codex, round 2 of the improvement loop): without check=True a git that could not answer --
    # no repository here, a broken index -- read as "nothing is conflicted", and `resolve` exited 0.
    out = _git(repo, "ls-files", "-u", "-z", check=True).stdout.decode("utf-8", "replace")
    return sorted({e.split("\t", 1)[1] for e in out.split("\0") if "\t" in e})


# ---------------------------------------------------------------------------------------------- the two ledgers
def merge_retracted(base, ours, theirs):
    """Three texts of docs/RETRACTED.json -> the merged text. Raises Unresolved for a real disagreement."""
    b = json.loads(base) if base else {"retractions": []}
    o, t = json.loads(ours), json.loads(theirs)
    out = dict(o)
    for k in set(o) | set(t):
        if k == "retractions":
            continue
        ov, tv, bv = o.get(k), t.get(k), b.get(k)
        if ov == tv or tv == bv:
            continue
        if ov == bv:
            out[k] = tv
        else:
            raise Unresolved("%s: both sides changed %r differently" % (RETRACTED, k))
    base_by = {e.get("id"): e for e in b.get("retractions", [])}
    merged = list(o.get("retractions", []))
    index = {e.get("id"): i for i, e in enumerate(merged)}
    for e in t.get("retractions", []):
        i = index.get(e.get("id"))
        if i is None:
            index[e.get("id")] = len(merged)
            merged.append(e)
        elif merged[i] != e:
            was = base_by.get(e.get("id"))
            if was == merged[i]:
                merged[i] = e                       # only theirs changed it
            elif was != e:
                raise Unresolved("%s: tombstone %s differs on the two sides" % (RETRACTED, e.get("id")))
    out["retractions"] = merged
    return json.dumps(out, indent=1, ensure_ascii=False) + "\n"


def _merge_file(ours, base, theirs, *flags):
    """git merge-file on three byte strings; returns (exit code, merged bytes). Exit > 0 counts conflicts."""
    with tempfile.TemporaryDirectory(prefix="ledger_merge_") as d:
        paths = []
        for name, data in (("ours", ours), ("base", base or b""), ("theirs", theirs)):
            p = os.path.join(d, name)
            with open(p, "wb") as fh:
                fh.write(data)
            paths.append(p)
        r = subprocess.run(["git", "merge-file", "-p"] + list(flags) + paths, capture_output=True)
        return r.returncode, r.stdout


def only_insertions(diff3):
    """True when every conflict in a --diff3 merge has an EMPTY base section: both sides only inserted lines."""
    state, base_lines, seen = None, 0, False
    for line in diff3.split(b"\n"):
        if line.startswith(b"<<<<<<< "):
            state, base_lines, seen = "ours", 0, True
        elif line.startswith(b"||||||| ") and state == "ours":
            state = "base"
        elif line.startswith(b"=======") and state in ("ours", "base"):
            if base_lines:
                return False
            state = "theirs"
        elif line.startswith(b">>>>>>> ") and state == "theirs":
            state = None
        elif state == "base":
            base_lines += 1
    return seen and state is None


def merge_appended(base, ours, theirs):
    if base is None:
        raise Unresolved("both sides added the file, so there is no common text to merge from")
    for side in (base, ours, theirs):
        if any(ln.startswith((b"<<<<<<< ", b"||||||| ", b"=======", b">>>>>>> ")) for ln in side.split(b"\n")):
            raise Unresolved("the text already holds lines that look like conflict markers")
    rc, merged = _merge_file(ours, base, theirs)
    if rc == 0:
        return merged
    rc3, diff3 = _merge_file(ours, base, theirs, "--diff3")
    if not only_insertions(diff3):
        raise Unresolved("a conflict changes an existing line, not only adds")
    return join_insertions(diff3)


_ENTRY = re.compile(rb"### A\d+[a-z]?\.")                      # the heading that opens an entry in the record


def _entries(lines):
    """Inserted lines -> blocks: what stands before the first entry, then each entry with all its lines."""
    blocks = [[]]
    for line in lines:
        if _ENTRY.match(line):
            blocks.append([])
        blocks[-1].append(line)
    return blocks


def _words(block):
    """An entry without the blank lines and rules after it, so where git put the edge does not matter."""
    end = len(block)
    while end and block[end - 1].strip() in (b"", b"---"):
        end -= 1
    return b"\n".join(block[:end])


def join_insertions(diff3):
    """A --diff3 merge whose every conflict is two insertions -> the text with ours, whole, then theirs, whole.

    A595 (2026-12-24). This was git's own union merge. Git first takes out the lines the two sides share, so two entries
    with the same few lines in them came back spliced: the shared lines once, the rest of each around them, and no
    conflict reported. A --diff3 merge does not split a conflict that way, so each side is here as it was written.

    The same day, found by LM1.41: an entry that BOTH sides carry, word for word, was then written twice. A squash merge
    puts one entry on two lines of history, so that is common. Such an entry is taken once. One differing word and both
    stay, for a person."""
    out, state, side = [], None, {}
    for line in diff3.split(b"\n"):
        if line.startswith(b"<<<<<<< "):
            state, side = "ours", {"ours": [], "base": [], "theirs": []}
        elif line.startswith(b"||||||| ") and state == "ours":
            state = "base"
        elif line.startswith(b"=======") and state == "base":
            state = "theirs"
        elif line.startswith(b">>>>>>> ") and state == "theirs":
            state = None
            have = {_words(b) for b in _entries(side["ours"])[1:]}
            head, *entries = _entries(side["theirs"])
            out += side["ours"] + head
            for block in entries:
                if _words(block) not in have:
                    out += block
        else:
            (side[state] if state else out).append(line)
    return b"\n".join(out)


_LIST_BEGIN = b"<!-- RETRACTIONS-INDEX:BEGIN"                 # tools/corrections_index.py writes both markers
_LIST_END = b"<!-- RETRACTIONS-INDEX:END -->"
_LIST_SLOT = b"<!-- the generated list goes here -->"


def split_corrections(data):
    """docs/CORRECTIONS.md -> (the hand-written text with a slot where the generated list was, the list or None)."""
    if data.count(_LIST_BEGIN) == 0 and data.count(_LIST_END) == 0:
        return data, None                                     # a side from before the list was generated
    a, b = data.find(_LIST_BEGIN), data.find(_LIST_END)
    if data.count(_LIST_BEGIN) != 1 or data.count(_LIST_END) != 1 or b < a or _LIST_SLOT in data:
        raise Unresolved("the markers around the generated list are not one pair, so its edges are unknown")
    b += len(_LIST_END)
    return data[:a] + _LIST_SLOT + data[b:], data[a:b]


def merge_corrections(base, ours, theirs):
    """Three versions of docs/CORRECTIONS.md -> the merged file. The generated list is taken from the incoming side
    and rebuilt by `regenerate`; the hand-written text is merged. Raises Unresolved where a person must choose.

    A595 (2026-12-24). The whole file was treated as generated, so a conflict anywhere in it took the incoming copy.
    Merging PR 224 that way put back an old paragraph and dropped two restatements, and nothing said so."""
    ho, lo = split_corrections(ours)
    ht, lt = split_corrections(theirs)
    hb = split_corrections(base)[0] if base is not None else None
    if ho == ht or ht == hb:
        hand = ho
    elif ho == hb:
        hand = ht
    elif hb is None:
        raise Unresolved("both sides added the file and the hand-written text differs")
    else:
        hand = merge_appended(hb, ho, ht)
    if hand.count(_LIST_SLOT) > 1:
        raise Unresolved("the merged text would hold the generated list twice")
    return hand.replace(_LIST_SLOT, lt or lo or b"")


# ---------------------------------------------------------------------------------------------- resolve
def resolve(repo):
    """Resolve what can be resolved in a repository mid-merge. Returns (resolved paths, left for a person)."""
    done, left = [], []
    for path in unmerged(repo):
        try:
            if path in GENERATED:
                data = _stage(repo, 3, path)
                if data is None:
                    raise Unresolved("no incoming side")
            elif path == RETRACTED:
                o, t = _stage(repo, 2, path), _stage(repo, 3, path)
                if o is None or t is None:
                    raise Unresolved("one side deleted it")
                b = _stage(repo, 1, path)
                data = merge_retracted(b.decode("utf-8") if b else None, o.decode("utf-8"),
                                       t.decode("utf-8")).encode("utf-8")
            elif path in APPEND_LEDGERS or path == CORRECTIONS:
                o, t = _stage(repo, 2, path), _stage(repo, 3, path)
                if o is None or t is None:
                    raise Unresolved("one side deleted it")
                data = (merge_corrections if path == CORRECTIONS else merge_appended)(_stage(repo, 1, path), o, t)
            else:
                left.append(path)
                continue
        except (Unresolved, ValueError) as e:
            left.append("%s (%s)" % (path, e))
            continue
        with open(os.path.join(repo, path), "wb") as fh:
            fh.write(data)
        _git(repo, "add", "--", path, check=True)
        done.append(path)
    return done, left


def ledger_problems(repo):
    """What is wrong with docs/RETRACTED.json AS IT STANDS ON DISK, after a merge. Empty list: nothing.

    A526 (2026-12-05). `resolve` only sees a path git reports as conflicted. When two lines add a tombstone with the
    SAME id in different places of the file, git's line merge has no conflict: it keeps both, and the merged ledger
    holds one id twice with two different contents. Seeded on the laptop that day: the gate said GO, and R1 read
    569/569 with the duplicate in place. "A tombstone with the same id that differs on the two sides is left for a
    person" was true only when git happened to conflict. This reads the merged file itself, so it holds either way.
    """
    path = os.path.join(repo, RETRACTED)
    if not os.path.exists(path):
        return anumber_problems(repo)
    try:
        with open(path, encoding="utf-8") as fh:
            led = json.load(fh)
    except (OSError, ValueError) as e:
        return ["%s does not load as JSON after the merge (%s)" % (RETRACTED, str(e)[:120])] + anumber_problems(repo)
    rows = led.get("retractions") if isinstance(led, dict) else None
    if not isinstance(rows, list) or not all(isinstance(e, dict) and isinstance(e.get("id"), str) for e in rows):
        # A626: JSON of another shape loaded, showed no tombstone twice, and so had no problem.
        return ["%s is no list of tombstones with ids after the merge" % RETRACTED] + anumber_problems(repo)
    seen, out = {}, []
    for e in rows:
        seen.setdefault(e["id"], []).append(e)
    for tid, copies in seen.items():
        if len(copies) > 1:
            same = all(c == copies[0] for c in copies)
            out.append("%s: tombstone %s is listed %d times (%s)" % (
                RETRACTED, tid, len(copies), "the copies are identical" if same else "the copies DIFFER"))
    return out + anumber_problems(repo)


def anumber_problems(repo):
    """The same question for docs/KNOWN_ISSUES.md: after a merge, does one A-number head two entries?

    A528 (2026-12-05). A526 was not the first of its kind: A222, A223 and A224 each head two entries since
    2026-09-25/26, when a parallel session took the same numbers, and test_an1_anumbers.py (2026-10-22) fails on
    any new one. But AN1 runs in the sweep; the adopt gate runs `covenant_one.py --check`, which does not include
    it. Seeded on the laptop: a line holding A526 merged with a commit adding a second, different `### A526.` in
    the middle of the file. Git: no conflict. AN1 on the merged tree: 9/10. The gate: GO. A line merge cannot see
    this, because what collides is the entry's identity, not its position in the file. So the merged file is read
    here, with the code AN1 uses (tools/next_anumber.py, the same grandfathered set), and every caller of
    regenerate() refuses on it. If that code cannot be loaded the check says so; it never passes unread.
    """
    path = os.path.join(repo, APPEND_LEDGERS[0])
    if not os.path.exists(path):
        return []
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "_lm_next_anumber", os.path.join(os.path.dirname(os.path.abspath(__file__)), "next_anumber.py"))
        an = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(an)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        twice = [(n, an.heads(text, n)) for n in sorted(an.ungrandfathered_dups(text))]
    except Exception as e:                                                # noqa: BLE001 -- unread is not clean
        return ["%s: the A-numbers could not be checked after the merge (%s: %s)" % (
            APPEND_LEDGERS[0], type(e).__name__, str(e)[:120])]
    return ["%s: A%s heads more than one entry: %s" % (APPEND_LEDGERS[0], n, " AND ".join('"%s"' % h for h in hs))
            for n, hs in twice]


def regenerate(repo):
    """Rebuild the generated files with the repo's own tools. Returns the list of steps that failed (empty: all ran).
    verify_bundle --write-if-clean refuses while a hashed file differs from the index, so run this BEFORE any
    uncommitted state is put back."""
    # A526: never build indexes and a manifest on top of a ledger a person has to look at first. Every caller of
    # regenerate (the gate's candidate, both updaters) gets the refusal through the result it already receives.
    bad = ledger_problems(repo)
    if bad:
        return bad
    # A595: the `git add` below tells git a conflict is settled. While one is open that is a person's to say.
    try:
        still = unmerged(repo)
    except RuntimeError as e:
        return ["git could not list the conflicts (%s)" % str(e).strip()[-160:]]
    if still:
        return ["still conflicted, so nothing was rebuilt: %s" % ", ".join(still)]
    failed = []
    for cmd in (["tools/lookback_index.py", "--write"], ["tools/corrections_index.py", "--write"]):
        if os.path.exists(os.path.join(repo, cmd[0])):
            r = subprocess.run([sys.executable, cmd[0]] + cmd[1:], cwd=repo, capture_output=True)
            if r.returncode != 0:
                failed.append(cmd[0])
    # FIXED 2026-12-04 (LM-REGEN-EXIT3-2026-12-04): --write-if-clean compares the disk with the INDEX, as the
    # pre-commit hook uses it. The two indexes just rebuilt differ from the index until staged, so without this add it
    # refused (exit 3) on every run -- and exit 3 was counted as success, so the manifest was silently left stale.
    # verify_bundle says what 3 means: "left alone". It is a failure here.
    for f in REBUILT:
        if f != "MANIFEST.sha256" and os.path.exists(os.path.join(repo, f)):
            _git(repo, "add", "--", f)
    if os.path.exists(os.path.join(repo, "verify_bundle.py")):
        r = subprocess.run([sys.executable, "verify_bundle.py", "--write-if-clean"], cwd=repo, capture_output=True)
        if r.returncode != 0:
            failed.append("verify_bundle.py --write-if-clean (exit %d: %s)" % (
                r.returncode, (r.stdout.decode("utf-8", "replace").strip().splitlines() or [""])[-1][:160]))
    return failed


def main(argv):
    repo = os.getcwd()
    what = argv[1] if len(argv) > 1 else ""
    if what == "resolve":
        try:
            done, left = resolve(repo)
        except RuntimeError as e:                    # git could not say what is conflicted: that is not "nothing"
            print("LEFT FOR A PERSON: git could not list the conflicts (%s)" % str(e).strip().splitlines()[-1][:160])
            return 1
        for p in done:
            print("resolved: %s" % p)
        for p in left:
            print("LEFT FOR A PERSON: %s" % p)
        return 0 if not left and not unmerged(repo) else 1
    if what == "verify":
        bad = ledger_problems(repo)
        for b in bad:
            print("LEFT FOR A PERSON: %s" % b)
        return 1 if bad else 0
    if what == "regenerate":
        failed = regenerate(repo)
        for f in failed:
            print("could not rebuild with %s" % f)
        return 1 if failed else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
