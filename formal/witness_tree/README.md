# Witness tree: silence versus disagreement, in TLA+

Written 2026-12-07 at Lawrence's direction ("Do both and don't lose it"), after Stephan Merz's advice of
2026-12-06: compare two variants of one action, each with its own next-state formula, and write an invariant over
child and parent states that tells the two behaviours apart.

## What is here

| file | what it is |
|---|---|
| `WitnessTree.tla` | one child level (three witnesses) reporting to a parent (the child plus one other witness); every witness holds `a`, `b` or nothing, so 81 input combinations. `ChildKeep` records `UNPROVEN` and `DIVERGED` apart, as `docs/SEMANTICS.md` does; `ChildMerge` folds `DIVERGED` into `UNPROVEN`. |
| `Keep.cfg` | `SpecKeep` with `TypeOK`, `Distinguishes`, `ParentVerdictBlind`. Expected: no violation. |
| `Merge.cfg` | `SpecMerge` with `TypeOK`, `Distinguishes`. Expected: TLC reports `Distinguishes` violated. |
| `MergeBlind.cfg` | `SpecMerge` with `ParentVerdictBlind`. Expected: no violation; the parent's verdict alone cannot tell the variants apart. |
| `check_against_climb.py` | runs the repository's own `scale.climb` on the same 81 inputs and compares it with a transcription of the module's operators. |

**The point the module makes.** In both variants a child that does not agree speaks silence upward, so the parent's
verdict is the same. What differs is the child's verdict and the parent's record of dissent: `docs/SEMANTICS.md`
section 2.4 step 2 carries every child divergence upward, so a disagreeing child leaves entries in the parent's
`divergences` and a silent one leaves none. Merging the two erases those entries.

## Measured so far (2026-12-07)

`python formal/witness_tree/check_against_climb.py` -> 81 inputs, **0 mismatches** between the module's rules and
`scale.climb`; the Keep rules satisfy `Distinguishes` on all 81; the Merge rules break it on 36 (every input where the
child met quorum with two different roots, times the three values of the other witness). Driven red: making the
transcription drop dissent entries gave 44 mismatches, and making it merge `DIVERGED` into `UNPROVEN` gave 44.

That check is not TLC. It compares one Python enumeration with one implementation.

## TLC (2026-12-07)

TLC2 2.19 (tla2tools.jar v1.7.4, the latest stable release, SHA-256 `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`; the release publishes no checksum, so this records what was run) on Eclipse Temurin JRE
21.0.13.1 (zip SHA-256 checked against Adoptium's published value). Both were downloaded on Lawrence's "Yes,
download". The full output is in `tlc/`. Local paths are replaced by `<repo>` and `<tmp>` there; the raw output is
kept outside the repository.

| config | result | states |
|---|---|---|
| `Keep.cfg` | **No error has been found** (TypeOK, Distinguishes, ParentVerdictBlind) | 81 initial; 324 generated, 243 distinct |
| `Merge.cfg` | **Invariant Distinguishes is violated** (exit 12) | 81 initial; stopped at the first violation |
| `MergeBlind.cfg` | **No error has been found** (TypeOK, ParentVerdictBlind) | 81 initial; 324 generated, 243 distinct |

The counterexample TLC found for Merge, after three steps:
- Child inputs `[a, a, b]`, other witness `a`.
- The child met quorum with two different roots, so it disagreed. The merged action recorded `UNPROVEN` with no
  dissent entries.
- The child spoke silence, the parent was `UNPROVEN`, and the parent's divergence count was 0.
- So the parent reaches the same verdict as for a silent child, and the record of the disagreement is gone.

## Run TLC yourself

```
java -cp tla2tools.jar tlc2.TLC -config Keep.cfg       WitnessTree.tla
java -cp tla2tools.jar tlc2.TLC -config Merge.cfg      WitnessTree.tla
java -cp tla2tools.jar tlc2.TLC -config MergeBlind.cfg WitnessTree.tla
```

## The earlier claim this replaces

Our email to Stephan Merz of 2026-11-24 said TLC had checked all 81 input combinations of a small model. On
2026-12-06 and 2026-12-07 no `.tla` file, no TLC output, no Java and no `tla2tools.jar` was found on this machine
(Windows home folder and WSL home), in the git history of covenant or the other local repositories, or in any session
transcript here from 2026-11-22 to 2026-11-27. The claim is unverified and was corrected to him on 2026-12-07; it is
tombstoned as `MERZ-TLC-81-2026-11-24` in `docs/RETRACTED.json`. Not searched: the other machines, and AI systems
outside Claude Code that may have drafted that email.
