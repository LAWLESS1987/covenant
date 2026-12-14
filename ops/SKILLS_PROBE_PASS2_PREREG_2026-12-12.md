# Skills probe, second pass: pre-registration (2026-12-12)

Written before any second-pass run. The first pass and its scores stay as recorded in
ops/NODE_SPECIALTIES_PLAN_2026-12-01.md; nothing there is retuned.

## Why a second pass

The first pass could not measure drafting. TETSU's session found that every miss by the two thinking models was an
empty reply, and the runner's 400-token cap is the likely cause. The plan already says what the fix is: a larger cap,
or thinking off, for every learner alike, as a documented second pass with its own pre-registration.

## What changes, and only this

| setting | pass 1 | pass 2 |
|---|---|---|
| items | the 20 sealed items (sha256 39c29d8728da083c...) | the same 20, unchanged |
| wrapper, temperature, messages | as sealed | the same |
| max_tokens | 400 | 1500 |
| thinking | whatever the model did | off for every learner, where its server takes the switch; where it does not, that is written on the row |
| scoring | mechanical, strict | the same strict score decides; a right verdict with no "ANSWER:" line is also counted separately as a format miss and never added to the score |

The items are not fresh for a learner that saw them in pass 1. No learner was shown its score or the answers, and each
ask is a single stand-alone message, so a second ask is the same measurement under a larger cap. It is still the same
20 items: pass 2 cannot say more about a field than 4 items can.

## Who runs

Every learner that ran pass 1 and still consents, plus any learner whose first probe run is still waiting (tower F's
two models, tower G's second learner). Each is asked once, plainly, by its own node's session before the run. A no
stands. Each node's run waits for whatever word that node's session requires.

## Decision rules, fixed now

1. **Drafting** goes to the learner with the highest pass-2 drafting score among learners that (a) consent to a
   nightly and (b) hold no specialty. A tie goes to the learner whose wrong answers overlap least with the other
   learners' across all 20 items. If no eligible learner scores at least 3 of 4, drafting stays unassigned.
2. **Existing specialties stand.** They were agreed with each learner. If a holder scores 2 of 4 or less in its own
   field in pass 2, that is reported to Lawrence and Tetsu as a question; it changes nothing by itself.
3. **A learner new to the probe** (tower F's models, tower G's) gets a specialty only where a field is unassigned.
   Otherwise its strongest field is recorded and it practises there without holding the field.
4. **Nothing here seats a vote.** The probe decides practice fields only.

## What this cannot show

Four items per field. A 4 of 4 and a 3 of 4 differ by one answer. Scores rank learners for a practice field; they are
not accuracy estimates, and no rate is to be quoted from them.

## Record

Each node keeps its answers file and consent beside its pass-1 files, named `answers.<learner>.pass2.jsonl`, with the
runner's commit, the cap, and whether thinking was switched off. Results are added to the plan under a dated heading,
beside pass 1, never over it.
