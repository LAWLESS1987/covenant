---------------------------- MODULE WitnessTree ----------------------------
(***************************************************************************)
(* Silence versus disagreement in Covenant's witness tree.                *)
(*                                                                         *)
(* One child level with three witnesses reports to a parent level that    *)
(* also hears one other witness. Every witness holds a root or nothing    *)
(* (NoObs). That is 3^3 * 3 = 81 input combinations for Roots = {a, b}.   *)
(*                                                                         *)
(* Rules follow docs/SEMANTICS.md: attest (section 1.3, steps 2-7) and a   *)
(* level of climb (section 2.4, steps 2, 4 and 5). Quorum is the derived  *)
(* max(2, N \div 2 + 1) with N the witnesses ASKED.                        *)
(*                                                                         *)
(* Two variants of the child's action, as Stephan Merz suggested          *)
(* (2026-12-06): ChildKeep records UNPROVEN and DIVERGED apart, as the    *)
(* written semantics do; ChildMerge folds DIVERGED into UNPROVEN. In both *)
(* a non-agreeing child speaks silence upward, so the parent's VERDICT is *)
(* the same either way. The invariant Distinguishes refers to the child's *)
(* inputs and verdict and to the parent's record of dissent: SpecKeep     *)
(* should satisfy it and TLC should refute it for SpecMerge.              *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets

CONSTANTS Roots, NoObs
ASSUME NoObs \notin Roots

Obs == Roots \cup {NoObs}
ChildWitnesses == {"w1", "w2", "w3"}
Verdicts == {"AGREE", "DIVERGED", "UNPROVEN"}

Max(x, y) == IF x > y THEN x ELSE y
Quorum(n) == Max(2, (n \div 2) + 1)

(* --- attest, over a function from witness names to Obs --------------- *)
Answered(f) == {w \in DOMAIN f : f[w] # NoObs}
Distinct(f) == {f[w] : w \in Answered(f)}
Holders(f, r) == {w \in DOMAIN f : f[w] = r}
IsTop(f, r) == \A s \in Distinct(f) \ {r} :
                   Cardinality(Holders(f, r)) > Cardinality(Holders(f, s))
HasRef(f, q) == /\ Cardinality(Answered(f)) >= q
                /\ \E r \in Distinct(f) : IsTop(f, r)
Ref(f) == CHOOSE r \in Distinct(f) : IsTop(f, r)

Verdict(f, q) == IF Cardinality(Answered(f)) < q THEN "UNPROVEN"
                 ELSE IF Cardinality(Distinct(f)) = 1 THEN "AGREE"
                 ELSE "DIVERGED"

(* climb step 4: one entry per dissenting witness, only when DIVERGED *)
Dissent(f, q) == IF Verdict(f, q) # "DIVERGED" THEN 0
                 ELSE IF HasRef(f, q)
                      THEN Cardinality({w \in Answered(f) : f[w] # Ref(f)})
                      ELSE Cardinality(Answered(f))

(* climb step 5: speak the agreed root unchanged, otherwise silence *)
Speak(f, q) == IF Verdict(f, q) = "AGREE" THEN Ref(f) ELSE NoObs

VARIABLES inputs, other, childVerdict, childDissent, childSpeaks,
          parentVerdict, parentDivs, pc
vars == <<inputs, other, childVerdict, childDissent, childSpeaks,
          parentVerdict, parentDivs, pc>>

CQ == Quorum(3)   \* the child asks three witnesses
PQ == Quorum(2)   \* the parent asks two: the child and one other

ParentInputs == [x \in {"child", "other"} |->
                    IF x = "child" THEN childSpeaks ELSE other]

TypeOK == /\ inputs \in [ChildWitnesses -> Obs]
          /\ other \in Obs
          /\ childVerdict \in Verdicts \cup {"none"}
          /\ parentVerdict \in Verdicts \cup {"none"}
          /\ childSpeaks \in Obs
          /\ childDissent \in 0..3
          /\ parentDivs \in 0..5
          /\ pc \in {"child", "parent", "done"}

Init == /\ inputs \in [ChildWitnesses -> Obs]
        /\ other \in Obs
        /\ childVerdict = "none"
        /\ childDissent = 0
        /\ childSpeaks = NoObs
        /\ parentVerdict = "none"
        /\ parentDivs = 0
        /\ pc = "child"

(* Variant 1: the child keeps silence and disagreement apart. *)
ChildKeep == /\ pc = "child"
             /\ childVerdict' = Verdict(inputs, CQ)
             /\ childDissent' = Dissent(inputs, CQ)
             /\ childSpeaks' = Speak(inputs, CQ)
             /\ pc' = "parent"
             /\ UNCHANGED <<inputs, other, parentVerdict, parentDivs>>

(* Variant 2: the child merges them. A DIVERGED child is recorded as     *)
(* UNPROVEN, and an UNPROVEN level appends no dissent entries (step 4).  *)
ChildMerge == /\ pc = "child"
              /\ childVerdict' = IF Verdict(inputs, CQ) = "AGREE"
                                 THEN "AGREE" ELSE "UNPROVEN"
              /\ childDissent' = 0
              /\ childSpeaks' = Speak(inputs, CQ)
              /\ pc' = "parent"
              /\ UNCHANGED <<inputs, other, parentVerdict, parentDivs>>

(* climb step 2: the child's divergences are carried up before the      *)
(* parent's own.                                                         *)
Parent == /\ pc = "parent"
          /\ parentVerdict' = Verdict(ParentInputs, PQ)
          /\ parentDivs' = childDissent + Dissent(ParentInputs, PQ)
          /\ pc' = "done"
          /\ UNCHANGED <<inputs, other, childVerdict, childDissent, childSpeaks>>

Done == pc = "done" /\ UNCHANGED vars   \* terminal stutter, not a deadlock

NextKeep  == ChildKeep \/ Parent \/ Done
NextMerge == ChildMerge \/ Parent \/ Done
SpecKeep  == Init /\ [][NextKeep]_vars
SpecMerge == Init /\ [][NextMerge]_vars

(* --- the invariant that tells the two behaviours apart ---------------- *)
ChildDisagreed == /\ Cardinality(Answered(inputs)) >= CQ
                  /\ Cardinality(Distinct(inputs)) > 1

Distinguishes ==
    pc = "done" =>
        /\ (childVerdict = "DIVERGED") <=> ChildDisagreed
        /\ ChildDisagreed => parentDivs > 0

(* Holds in BOTH variants: the parent's verdict alone cannot tell a      *)
(* silent child from a disagreeing one, which is why the check above     *)
(* must look at the child and at the parent's record of dissent.         *)
ParentVerdictBlind ==
    pc = "done" =>
        parentVerdict = Verdict([x \in {"child", "other"} |->
                                   IF x = "child"
                                   THEN (IF Verdict(inputs, CQ) = "AGREE"
                                         THEN Ref(inputs) ELSE NoObs)
                                   ELSE other], PQ)
=============================================================================
