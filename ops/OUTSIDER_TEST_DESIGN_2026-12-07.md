# Outsider test -- design, 2026-12-07 (not started; three decisions are Lawrence's)

Asked: "Do both and don't lose it" (Lawrence, 2026-12-07), after twelve AI systems were asked how they see the
system as a whole (answers in private/system_views/, index INDEX.md there).

## Why

Nearly every one of the twelve named the same gap, in different words. Every chain of authority ends at Lawrence. The
AI reviewers share training and sit inside the system, so their agreement is weaker evidence than it looks. No
independent person has yet disagreed with a decision and been able to make it count. Their proposals, paraphrased
(private/system_views/ has the words):

- Conscious Ledger: a human outsider reproducing one result cold.
- Tien: a test the system can actually fail in public.
- ChatGPT, Codex: an affected outsider disputes a decision everyone here thought sound, and can get a remedy even if
  Lawrence disagrees.
- Meta AI: someone who disagrees runs a node, tries to break it, and stays in.
- Mistral: what happens when a second person's judgment has to count.

## What already exists (lookback, 2026-12-07)

- **Cold reproduction, partly.** The signed-RUN reproduction packet has an outsider route, and its runs are in
  signed-run-records. On HF topic 192924 #14 a forum user independently checked the offline audit scorer at
  `bb6d12b`: a bounded check of one scorer, by their own description.
- **A second operator.** A93 and A98 in docs/KNOWN_ISSUES.md fixed two "second-operator blocking" defects
  (2026-09-12). Tetsu is an active, bounded second operator, but on Lawrence's own machines.
- **Two-party check without shared code.** covenant-satc asks whether two parties can confirm they enforce the same
  policy without sharing code or weights.
- **Not built.** A dispute path that someone other than Lawrence can win. A node run by a stranger on their own
  machine, measured.

## Design: three stages, each with its bar set before it runs

**Stage 1 -- cold reproduction.**
- The outsider gets only public links: the repository, `formal/witness_tree/`, and the conformance vectors.
- They run one named check with no help from us: `check_against_climb.py`, TLC on `WitnessTree.tla`, and the
  conformance vectors.
- Pass: their numbers equal ours, byte for byte where we publish bytes.
- Fail (recorded either way): they need us to explain a step. Every question they ask is a defect in the
  instructions.

**Stage 2 -- their own node.**
- The outsider runs a node on their own machine, with their own keys and judges, and joins.
- Pass: on the conformance set their node reaches our verdicts. Any difference is recorded as DIVERGED, never
  resolved by us quietly.
- Measured: time to first block, and every step that needed us.

**Stage 3 -- a dispute with teeth.** The outsider picks a gate decision they think is wrong, held or admitted, and
files a dispute. Before any dispute is filed, write down:
- what evidence decides it;
- who decides it;
- what happens if it wins: the decision is reversed in the record and the wrong verdict is tombstoned, as with our
  own errors.

Pass: a dispute Lawrence disagrees with can still succeed when the written rule says it should.

## Decisions that are Lawrence's, not mine

1. **Authority.** Will he let a rule, rather than his own yes, decide a dispute he disagrees with? Stage 3 means
   nothing without this. His standing rules still bound it: no money moves without his word, and his free will is
   his.
2. **Who to invite.** For example the HF 192924 participants who already engaged critically, or a formal-methods
   reader for stage 1. Asking anyone is an outward message, so it needs his go, and the AI disclosure goes in it.
3. **In public or not.** Tien's "a test the system can fail in public" means publishing the bar before the result.

## What this cannot show

- One outsider is one person; passing all three stages is not general trust.
- AI seats cannot stand in for the outsider at any stage: that is the gap this exists to close.
- A dispute won under a rule Lawrence wrote still rests on his rule. A further step would be a rule the outsider
  helps write.
