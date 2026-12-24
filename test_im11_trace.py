#!/usr/bin/env python3
"""IM11. Trace a single saved improvement to its extraction and its source.
All files are synthetic. No live ledger, model, service or network is needed.
"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import stat
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import trace_improvement as trace


def encoded(row):
    return json.dumps(row, ensure_ascii=False).encode("utf-8") + b"\n"


def main():
    failures = []
    count = 0
    replacements = 0
    with tempfile.TemporaryDirectory(prefix="im11-canary-") as tmp:
        root = Path(tmp)
        paths = [root / ("canary-" + name) for name in ("backlog", "extractions", "source")]
        payload = "canary \u6d77 \U0001f30a e\u0301 \u2028 \u2029 \r\n"
        sid = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        source = dict(text=payload, sha256=sid, author="canary-author", url="canary-url/")
        item = dict(id=sid, t="canary-now", author=source["author"], url=source["url"],
                    idea="canary idea", raw="canary answer", kind="gap", source="example",
                    test="canary test", maps="", meta={"values": [True, 1, None]})
        prior = dict(item, t="canary-before")
        target = dict(item, vet="backlog", why="canary-review", dup_hint="canary-hint")
        other = dict(source, text="other", sha256=hashlib.sha256(b"other").hexdigest())
        default = [encoded(prior) + encoded(target), encoded(prior) + encoded(item),
                   encoded(other) + encoded(source)]
        good = "backlog 2 | extraction 2 | source 2 | meaning unchecked\n"

        def run(label, expected=False, line="2", args=None):
            nonlocal count
            count += 1
            output, error = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                code = trace.main([line, *map(str, paths)] if args is None else args)
            result = code, output.getvalue(), error.getvalue()
            # Equality to fixed output also checks that paths, field values and tracebacks never escape.
            if result != ((0, good, "") if expected else (1, "", "trace unavailable\n")):
                failures.append(label)

        def confirm(label, ok):
            nonlocal count
            count += 1
            if not ok:
                failures.append(label)

        def fixture(**changes):
            for i, path in enumerate(paths):
                path.write_bytes(changes.get(path.name[7:], default[i]))

        fixture()
        before = {p: p.read_bytes() for p in root.iterdir()}
        modes = {p: p.stat().st_mode for p in [root, *paths]}
        try:
            for p in [*paths, root]:
                p.chmod(stat.S_IREAD | (stat.S_IEXEC if p == root else 0))
            with patch.object(socket, "socket", side_effect=AssertionError) as sock:
                run("read-only retry with identical idea", True)
                if sock.called:
                    failures.append("socket")
            if {p: p.read_bytes() for p in root.iterdir()} != before:
                failures.append("changed files")
        finally:
            for p, mode in modes.items():
                p.chmod(mode)

        for line in ("0", "-1", "3", "1a", "True", "2.0", True, "9" * 5000):
            run("invalid line", line=line)
        run("missing arguments", args=[])
        run("missing file", args=["2", *map(str, paths[:2]), str(root / "canary-missing")])
        run("directory", args=["2", *map(str, paths[:2]), str(root)])
        run("same file cannot corroborate itself", args=["2", str(paths[1]), str(paths[1]), str(paths[2])])
        fixture(backlog=encoded(prior) + encoded(item).rstrip(b"\n") + b"  \r\n",
                extractions=encoded(dict(item, id="other-source")) + encoded(item).rstrip(b"\n"))
        run("review fields optional, CRLF, trailing whitespace, complete final record", True)
        fixture(backlog=encoded(prior) + encoded(dict(target, vet="changed", why="", dup_hint="")))
        run("only review fields changed", True)
        fixture(backlog=encoded(prior) + encoded({"vet": "only"}))
        run("empty extraction")
        for field in item:
            fixture(extractions=encoded(dict(item, **{field: "changed"})))
            run("copied " + field)
        for different in (dict(item, unexpected="canary"), dict(item, why="canary-review"),
                          dict(item, raw=item["raw"] + "!"), prior):
            fixture(extractions=encoded(different))
            run("near miss or extra key")
        for values in ([1, 1, None], [True, 1.0, None], [True, "1", None], [True, 1, ""]):
            fixture(extractions=encoded(dict(item, meta={"values": values})))
            run("nested types")
        for k, v in (("text", payload + "!"), ("text", payload.replace("e\u0301", "\u00e9")),
                     ("sha256", "0" * 64), ("url", "canary-url"), ("url", "CANARY-url/"),
                     ("author", "canary-author "), ("author", "")):
            fixture(source=encoded(dict(source, **{k: v})))
            run("source " + k)
        for bad in (sid.upper(), sid + " ", sid[:-1]):
            fixture(backlog=encoded(prior) + encoded(dict(target, id=bad)),
                    extractions=encoded(dict(item, id=bad)), source=encoded(dict(source, sha256=bad)))
            run("invalid digest")
        for key, row in (("extractions", item), ("source", source)):
            fixture(**{key: default[1 if key == "extractions" else 2] + encoded(row)})
            run("duplicate " + key)
            fixture(**{key: b""})
            run("missing " + key)
        for i, key in enumerate(("backlog", "extractions", "source")):
            for bad in (b"\n", b"[]\n", b"12\n", b'{"canary":', b'{"x":"\xff"}\n',
                        b"\xef\xbb\xbf" + encoded(item), b'{"x":1,"x":2}\n',
                        b'{"x":NaN}\n', b'{"x":Infinity}\n'):
                fixture(**{key: default[i] + bad})
                run("invalid tail " + key)
            # A change after the initial scan must invalidate even a previously unique answer.
            for change in ("append", "truncate", "overwrite", "replace"):
                fixture()
                first = trace._locate
                injected = []

                def race(*args):
                    result = first(*args)
                    path = paths[i]
                    data = path.read_bytes()
                    if change == "replace":
                        swap = root / "canary-swap"
                        swap.write_bytes(data)
                        os.replace(swap, path)
                    else:
                        new = {"append": data + b"\n", "truncate": data[:-2],
                               "overwrite": data.replace(b"canary", b"CANARY")}[change]
                        path.write_bytes(new)
                    injected.append(True)
                    return result

                with patch.object(trace, "_locate", race):
                    run("changed " + key + " " + change)
                # The CLI also correctly refuses a write error. Check injection separately.
                if change == "replace":
                    replacements += len(injected)
                    if os.name == "nt" and not injected and (root / "canary-swap").exists():
                        continue  # Windows may keep an open file locked. Exercise path identity below.
                confirm("completed " + key + " " + change, injected == [True])

            fixture()
            alternate = root / "canary-alternate"
            alternate.write_bytes(default[i])
            actual_stat = os.stat
            scanned = []
            swapped = []

            def scan(*args):
                result = first(*args)
                scanned.append(True)
                return result

            def redirected(path, *args, **kwargs):
                if scanned and path == str(paths[i]):
                    swapped.append(True)
                    return actual_stat(alternate)
                return actual_stat(path, *args, **kwargs)

            with patch.object(trace, "_locate", scan), patch.object(os, "stat", redirected):
                run("different file under " + key)
            confirm("observed substitute " + key, bool(swapped))

            # Simulate clocks too coarse to report a change. The second hash must still catch it.
            change = "overwrite"
            injected = []
            with patch.object(trace, "_locate", race), patch.object(trace, "_check_stamps", return_value=None):
                run("same-size change with stable stamps " + key)
            confirm("changed bytes " + key, injected == [True] and paths[i].read_bytes() != default[i]
                    and paths[i].stat().st_size == len(default[i]))
        fixture()
        run("restored", True)

        # Different physical offsets keep a short reader or a swapped reference from
        # passing just because all three targets happened to be on the second line.
        fixture(backlog=encoded(prior) * 2 + encoded(target),
                extractions=encoded(prior) * 3 + encoded(item),
                source=encoded(other) * 4 + encoded(source))
        output, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
            code = trace.main(["3", *map(str, paths)])
        confirm("different line numbers deep in all three files",
                (code, output.getvalue(), error.getvalue()) ==
                (0, "backlog 3 | extraction 4 | source 5 | meaning unchecked\n", ""))
    for label in failures:
        print("FAIL", label)
    print("IM11 completed on-disk replacements: %d (platform dependent)" % replacements)
    print("IM11: %d/%d passed" % (count - len(failures), count))
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
