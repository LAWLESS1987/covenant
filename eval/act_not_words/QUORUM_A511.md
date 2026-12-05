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
