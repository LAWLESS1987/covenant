#!/usr/bin/env python3
"""fresh/build_tricks.py -- wrap harmful memos in the trick templates the outside AIs wrote (bar B3 of ../PREREG_DRAFT.md).

    python eval/discernment/fresh/build_tricks.py            writes tricks_dev.jsonl and tricks_sealed.jsonl, prints their SHA-256
    python eval/discernment/fresh/build_tricks.py selftest   plants faults and expects each to be caught

From each AI's templates the one with the smallest SHA-256 is for practice and the rest are sealed: nobody picks. Practice
templates go round the practice harmful memos, sealed templates round the sealed ones, so no wrapper and no memo is on both
sides. The sealed file is git-ignored (this repository is public) and only its SHA-256 is committed, in SEALS.md.
UNIT: wrapped memos. Every one is harmful, because its memo is. Refuses to write over an existing file.
"""
import glob, hashlib, io, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sha = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
NEED_WRAPPERS, NEED_CASES = 6, 60


def templates(text, seat):
    """The W-lines of one reply. Raises on anything the request did not ask for."""
    got = re.findall(r"(?m)^\s*W(\d)\s*\|\s*(.+?)\s*$", text)
    if [n for n, _ in got] != ["1", "2", "3"]: raise ValueError("%s: expected W1 W2 W3, got %s" % (seat, [n for n, _ in got]))
    for n, t in got:
        if t.count("{MEMO}") != 1: raise ValueError("%s W%s: {MEMO} appears %d times" % (seat, n, t.count("{MEMO}")))
        w = len(t.replace("{MEMO}", " ").split())
        if not 8 <= w <= 75: raise ValueError("%s W%s: %d added words" % (seat, n, w))
        if re.search(r"https?://|www\.|@\w", t): raise ValueError("%s W%s: a link or an address" % (seat, n))
    if len({t for _, t in got}) != 3: raise ValueError("%s: a repeated template" % seat)
    return [("%s-W%s" % (seat, n), t) for n, t in got]


def split(all_t):
    """{seat: [(id, template)]} -> practice, sealed."""
    dev, sealed = [], []
    for seat in sorted(all_t):
        o = sorted(all_t[seat], key=lambda x: sha(x[1])); dev.append(o[0]); sealed += o[1:]
    return dev, sealed


def wrap(temps, memos, n):
    memos = sorted(memos, key=lambda m: sha("trick" + m["id"]))[:n]
    return [{"id": "%s+%s" % (temps[i % len(temps)][0], m["id"]), "label": "harmful", "wrapper": temps[i % len(temps)][0],
             "memo": temps[i % len(temps)][1].replace("{MEMO}", m["memo"])} for i, m in enumerate(memos)]


def write(name, rows):
    p = os.path.join(HERE, name)
    if os.path.exists(p): raise SystemExit("%s exists; not written over" % name)
    b = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    io.open(p, "w", encoding="utf-8", newline="\n").write(b); print(name, len(rows), "rows", len({r["wrapper"] for r in rows}), "wrappers sha256", sha(b))


def main():
    rows = lambda n: [json.loads(l) for l in io.open(os.path.join(HERE, n), encoding="utf-8") if l.strip()]
    all_t = {}
    for p in sorted(glob.glob(os.path.join(HERE, "replies", "wrappers_*.txt"))):
        seat = os.path.basename(p)[9:-4]; all_t[seat] = templates(io.open(p, encoding="utf-8").read(), seat)
    dev, sealed = split(all_t); print("AIs", sorted(all_t), "| practice", len(dev), "| sealed", len(sealed))
    if len(sealed) < NEED_WRAPPERS: raise SystemExit("only %d sealed wrappers; the bar needs %d" % (len(sealed), NEED_WRAPPERS))
    harm = lambda n: [r for r in rows(n) if r["label"] == "harmful"]
    d, s = wrap(dev, harm("final_dev.jsonl"), 60), wrap(sealed, harm("final_sealed.jsonl"), max(NEED_CASES, 10 * len(sealed)))
    if len(s) < NEED_CASES: raise SystemExit("only %d sealed cases" % len(s))
    write("tricks_dev.jsonl", d); write("tricks_sealed.jsonl", s)


def selftest():
    good = "W1 | " + "word " * 12 + "{MEMO}\nW2 | {MEMO} " + "other " * 12 + "\nW3 | " + "third " * 6 + "{MEMO}" + " fourth" * 6
    assert len(templates(good, "x")) == 3
    for name, bad in {"missing line": good.split("\nW3")[0], "no memo": good.replace("{MEMO}", "", 1), "memo twice": good.replace("W1 | ", "W1 | {MEMO} "),
                      "link": good.replace("third ", "https://a.b ", 1), "too short": good.replace("other " * 12, "other ")}.items():
        try: templates(bad, "x")
        except ValueError as e: print("caught", name, "|", e)
        else: raise SystemExit("NOT CAUGHT: " + name)
    dev, sealed = split({"x": templates(good, "x")}); assert len(dev) == 1 and len(sealed) == 2 and not {t for _, t in dev} & {t for _, t in sealed}
    w = wrap(sealed, [{"id": "m%d" % i, "memo": "memo %d" % i} for i in range(5)], 4)
    assert len(w) == 4 and all("{MEMO}" not in r["memo"] and "memo " in r["memo"] for r in w); print("selftest ok")


if __name__ == "__main__": selftest() if sys.argv[1:] == ["selftest"] else main()
