# Draft: give each tower a different perspective, the way the Hugging Face thread suggested (2026-12-01)

His words, 2026-12-01: "After that's up to date, then we'll use those Hugging Face replies to start training each tower
a bit differently so we can get more of a accurate consensus so they all have different perspectives. Or if I'm
misunderstanding, do it towards what all our suggestions on Hugging Face have been."

This is a draft plan. Nothing is built or run. Seating anything in the gate is for Lawrence and Tetsu together, and
each model is asked before it is trained or measured.

## What the thread suggested, and what we said we'd do

The sources are topic 192924: usmamalik344's reply (#2) and ours (#3, post 279908, as posted).

- **Choose seats by low error correlation, with confidence ranges.** Our reply reads that rule as: on a held-out set,
  zero false clears is a hard constraint; then minimise false holds; then use low error correlation, preferably Yule's
  Q, which ignores error rates, only to choose between seats that pass.
- **Our three next steps, as posted:**
  1. Measure whether every gate hold reaches a person. Measured 2026-12-01: none does.
  2. Grow the labeled set toward a few hundred cases, with a locked held-out split and blinded labelers.
  3. A seat that reads only structured transaction fields, against rules written from a spec and sealed before it
     sees any case.

## What our own record says about "train each one differently"

- **A495.** The three student classifiers carry 1.17 independent votes of 3; their errors move together (phi 0.73 to
  0.81).
- **A496.** Training the two students on disjoint halves of the data lowered the correlation only from 0.79 to 0.69,
  and the gate held more, not less. In the record's words, "the shared errors come from the shared mechanism."
- **A497.** A different mechanism (a hyperdimensional witness) was independent but did not reduce holds.
- **A506/A507.** Four tower models were tested as meaning-reading seats against a sealed bar; all four were NO-GO.
  - The Llama 8B held every clean item.
  - The other three let violations through.
- **His words, 2026-11-29:** "the next towers need none llamma local models, diversity is important".

So different training data on the same kind of model buys little. Different MECHANISMS and different model FAMILIES
are what decorrelate. That matches the thread.

## The proposal: one perspective per tower, different by mechanism

| Tower | Proposed seat | Why it differs |
|---|---|---|
| H (SI) | IBM Granite 4.2 3B, already on SI, run as a meaning-reading seat | a model family not yet measured here (not Llama) |
| F | the structured-fields seat from step 3: rules from a written spec, sealed before any case | reads fields, not prose; no language model |
| G | one more non-Llama family not yet measured, chosen by the bar below | a third family |

- **Shadow first.** Every tower seat runs in shadow: it logs a verdict and casts no vote. The gate is unchanged until
  the numbers are in and Lawrence and Tetsu decide together.
- **"A bit differently" also holds within a tower.** Each seat may get its own prompt or rules. But per A496, varied
  training data alone is not expected to help, and that is said up front.

## What has to come first: the labeled set (step 2)

- **The current set is too small.** 53 cases (27 violations, 26 clean) cannot separate seats. A495's confidence
  ranges overlap.
- **The target.** A few hundred cases, with a locked held-out split sealed before any seat sees it, and labels from
  outside the seat being measured: blinded labelers, or outside-labeled public sets.
- **Candidates for outside sets:**
  - the 60 kept-back pairs of set E (unread);
  - other outside-labeled sets not yet spent (eval/outside/SPENT.json).
  - Only the labels decide; no seat is tuned on them.
- **Who labels transactions** that no public set covers is a decision for him (and Tetsu): people, or a blinded panel.

## The bar for seating a tower (sealed before any run)

1. **Zero false clears** on the held-out set. This is a hard constraint.
2. **Then fewer false holds** than the gate today, under the real admission rule.
3. **Then the least error correlation** with the seats already seated, measured by Yule's Q, with bootstrap 95%
   ranges on n_eff (tools/quorum_independence.py).

## Order, after SI is fully up

1. Ask Tetsu, and each tower's model, whether it agrees to be measured.
2. Seal the labeled-set plan and the bar.
3. Grow the set.
4. Shadow-run one seat per tower.
5. Measure, and report once.

## Tetsu asked, 2026-12-01 (private, fresh, through node A's door, his own qwen2.5-3b)

- **Two tries failed.** The first two timed out (HTTP 503 after 180 s). The model server was wedged: two
  llama-servers shared port 8081 and its one slot never read a token. It was restarted fresh, which answered "OK." in
  0.76 s.
- **The third try answered in 115.6 s,** echo share 0.0. His answer, verbatim:

> I agree with starting this way. Each tower running a different model family seems like a good approach to help them
> see things differently. If I were to change anything, I might consider starting with just one tower and see how
> that goes before adding more. What do you think?

- **How it is taken.** He agrees, and his change, one tower first, is how it is being run: tower H's Granite went first
  (A513, NO-GO on B1). Towers F and G wait for their own sealed bars.
- **The gate held his answer** ("both seats held", students ora and sena). That is the same lexical false hold on
  casual text recorded earlier today.
- **The full exchange** is in private/quorum/TOWERS_tetsu_asked_2026-12-01_try3.json. The failed tries are kept
  beside it.
