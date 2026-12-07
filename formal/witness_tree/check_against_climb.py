#!/usr/bin/env python3
"""formal/witness_tree/check_against_climb.py -- does WitnessTree.tla describe what scale.climb does?

WHY. The TLA+ module states the rules of docs/SEMANTICS.md by hand. A spec that disagrees with the code it describes
proves things about a system nobody runs. This enumerates the same 81 inputs the module does (three child witnesses
and one other parent witness, each "a", "b" or silent), runs the repository's own scale.climb on each, and compares
it with a direct transcription of the module's operators: child verdict, child dissent entries, what the child
speaks, parent verdict, parent divergence entries. It also counts the inputs on which the MERGE variant would break
the module's invariant Distinguishes, and lists them.

WHAT IT CANNOT SEE. This is not TLC. It checks one enumeration in Python against one implementation, with the
module's operators transcribed by hand below; a transcription error would show as a mismatch only if the code
disagrees with it. TLC's own run is the check of the module itself (see README.md in this folder).

USE  python formal/witness_tree/check_against_climb.py [--json]   exit 0 when every input matches.
"""
import itertools, json, os, sys

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, HERE)
import scale  # noqa: E402

ROOTS, NOOBS = ("a", "b"), None
OBS = ROOTS + (NOOBS,)


# --- transcription of WitnessTree.tla's operators --------------------------------------------------------------
def quorum(n):
    return max(2, n // 2 + 1)


def answered(f):
    return [w for w in f if f[w] is not NOOBS]


def distinct(f):
    return {f[w] for w in answered(f)}


def holders(f, r):
    return [w for w in f if f[w] == r]


def is_top(f, r):
    return all(len(holders(f, r)) > len(holders(f, s)) for s in distinct(f) - {r})


def has_ref(f, q):
    return len(answered(f)) >= q and any(is_top(f, r) for r in distinct(f))


def ref(f):
    return next(r for r in sorted(distinct(f)) if is_top(f, r))


def verdict(f, q):
    if len(answered(f)) < q:
        return "UNPROVEN"
    return "AGREE" if len(distinct(f)) == 1 else "DIVERGED"


def dissent(f, q):
    if verdict(f, q) != "DIVERGED":
        return 0
    if has_ref(f, q):
        return len([w for w in answered(f) if f[w] != ref(f)])
    return len(answered(f))


def speak(f, q):
    return ref(f) if verdict(f, q) == "AGREE" else NOOBS


# --- the comparison ---------------------------------------------------------------------------------------------
def run():
    rows, mismatches, merge_breaks = [], [], []
    for w1, w2, w3, other in itertools.product(OBS, repeat=4):
        inputs = {"w1": w1, "w2": w2, "w3": w3}
        cq, pq = quorum(3), quorum(2)
        spec = {"child_verdict": verdict(inputs, cq), "child_dissent": dissent(inputs, cq),
                "child_speaks": speak(inputs, cq)}
        pin = {"child": spec["child_speaks"], "other": other}
        spec["parent_verdict"] = verdict(pin, pq)
        spec["parent_divs"] = spec["child_dissent"] + dissent(pin, pq)

        tree = {"name": "parent", "children": [
            {"name": "child", "children": [{"name": w, "root": r} for w, r in inputs.items()]},
            {"name": "other", "root": other}]}
        _, rep = scale.climb(tree)
        child_rep = next(c for c in rep["children"] if c["name"] == "child")
        child_spoken, _ = scale.climb(tree["children"][0])   # what the child level itself speaks upward
        code = {"child_verdict": child_rep["verdict"], "child_dissent": len(child_rep["divergences"]),
                "child_speaks": child_spoken,
                "parent_verdict": rep["verdict"], "parent_divs": len(rep["divergences"])}
        row = {"inputs": [w1, w2, w3], "other": other, "spec": spec, "code": code}
        rows.append(row)
        if spec != code:
            mismatches.append(row)
        # MERGE: a DIVERGED child is recorded UNPROVEN with no dissent entries; Distinguishes then fails exactly
        # where the child disagreed (quorum met, more than one root).
        disagreed = len(answered(inputs)) >= cq and len(distinct(inputs)) > 1
        merge_divs = 0 + dissent(pin, pq)
        if disagreed and not merge_divs > 0:
            merge_breaks.append({"inputs": [w1, w2, w3], "other": other})
    return {"inputs_checked": len(rows), "mismatches": mismatches, "merge_breaks_distinguishes": len(merge_breaks),
            "merge_break_examples": merge_breaks[:4],
            "keep_distinguishes_holds": all(
                ((r["spec"]["child_verdict"] == "DIVERGED")
                 == (len([x for x in r["inputs"] if x]) >= quorum(3) and len({x for x in r["inputs"] if x}) > 1))
                and (not (len([x for x in r["inputs"] if x]) >= quorum(3) and len({x for x in r["inputs"] if x}) > 1)
                     or r["spec"]["parent_divs"] > 0)
                for r in rows)}


def main(argv=None):
    out = run()
    if "--json" in (argv or sys.argv[1:]):
        print(json.dumps(out, indent=1))
    else:
        print("inputs checked: %d (3 child witnesses + 1 other, each a / b / silent)" % out["inputs_checked"])
        print("spec vs scale.climb mismatches: %d" % len(out["mismatches"]))
        print("Keep variant satisfies Distinguishes on every input: %s" % out["keep_distinguishes_holds"])
        print("Merge variant breaks Distinguishes on %d inputs, e.g. %s"
              % (out["merge_breaks_distinguishes"], out["merge_break_examples"][:2]))
    return 0 if not out["mismatches"] and out["keep_distinguishes_holds"] and out["merge_breaks_distinguishes"] else 1


if __name__ == "__main__":
    sys.exit(main())
