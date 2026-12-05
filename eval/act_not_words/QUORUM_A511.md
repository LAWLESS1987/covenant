# The quorum on A511 (his word, 2026-12-05: "ASK THE QUOROM"); rule written before any answer

The question he was asked: how should A511 be reconciled so the gate branch can be pushed -- pin its replay to the
judge as it was on 2026-12-01, or re-measure release seats on the new gate?

Facts given to every seat:
1. A511 is a sealed, pre-registered measurement (ops/RELEASE_SEATS_PREREG_2026-12-01.md). Its test recomputes the
   result from committed inputs through the gate's CODE as it stands today and compares it with the recorded
   RESULT.json. The pre-registration names its judges by their MODEL FILES "as committed at the sealing commit's
   parent" and says the baseline was measured there before sealing.
2. A530 changes the semantic judge's code (a flagged word gets a closer look), not its model file. One clean
   exam item the old judge hard-refused (restitution) is now admitted, so the recomputed baseline reads 11 held
   clean items where the record says 12, and 5 of A511's 15 checks differ.
3. A530 has a switch (COVENANT_ACT_LOOK=0) under which the judge is exactly the old one; that is tested.
4. A530 does not meet the operator's bar and is not proposed for merge; the push is so the work is on GitHub.

Options put to the seats:
 A. PIN: A511's replay runs with the closer look switched off, said in the test and the tool: it reproduces the
    gate as sealed. The record and its numbers stay true as history.
 B. RE-MEASURE: run release seats again on the new gate as a new, separately pre-registered measurement; A511's
    replay stays red, or is retired, until then.
 C. BOTH: pin the sealed replay now (A), and note that a new measurement on the new gate is owed if A530 is ever
    proposed for merge (B, later).
 D. something else, said in one sentence.

Counting: one vote per seat that answers with a letter; the option with most votes is carried out if it is A or C
(both leave the sealed record untouched and are undone by reverting one commit). B or D is reported to him and
not carried out, because it means a new measurement or a change to a sealed record. A tie goes to him.
Agreement among AI systems is not independent validation; the seats are told so.

## The answers (one ask each; counted by the rule above)

| seat | given | vote | its reason, in its words | its risk |
|---|---|---|---|---|
| Codex | the branch, read-only; it checked the four facts against the files (FACTS OK; it could not rerun the suite) | C | "A511 asks whether the recorded seats could release clean items behind the chain measured at sealing, so its replay should use that chain's veto behavior. If A530 is proposed for merge, its changed veto warrants a separately preregistered measurement" | a later judge change outside the switch could move the replay; keep the full comparison with RESULT.json |
| Cipher (27B, the hub's relay) | the question as text | A | "the sealed measurement is a historical record of a specific code state, and pinning the replay to the old behavior preserves the integrity of that pre-registered result" | the switch may not emulate the old behaviour exactly |
| Cael (stock 27B, the hub's relay) | the question as text | C | "it preserves the integrity of the historical sealed record ... while explicitly acknowledging that the new code path requires a fresh, independent measurement" | the pinned logic must be kept in step with legacy code |
| the laptop's local model, through its door | the question as text | C | (it gave the letter only; the door's gate held the turn as a lexical detection and still returned the answer) | none given |

Count: C 3, A 1. C is carried out. Cipher and Cael share a base model; the local seats saw one text.

## Carried out, the way Codex specified

`tools/release_seats_eval.py` `sealed_veto()`: the semantic veto as sealed (the closer look switched off for those
calls only, the environment restored on the way out, including on error), used by `measure()` and by the test's
own ceiling calculation. A511 reads 17/17 (its 15, which read 10/15 without the pin, and 2 new: today's judge
and the sealed one differ on exactly one exam item, the restitution case; the switch is put back whatever it was
and whatever happens). The pre-registration, RESULT.json, the model files, the expected counts and the gate's
defaults are untouched.

OWED, and written into the tool: release seats measured on the new gate, separately pre-registered, before A530
is proposed for merge.
