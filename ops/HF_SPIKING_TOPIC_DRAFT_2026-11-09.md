# Draft v1: new HF topic, spiking-experiments, 2026-11-09

**Status:** NOT POSTED. It waits for the operator's word. This is the one new topic the 11-09 review round agreed on
(`ops/HF_POSTING_PLAN_REVIEW_2026-11-09.md`). No earlier HF topic or post of ours is about spiking-experiments
(checked: topics created by Lawless1987, and a forum search).

**Why this one, and why framed as a question:** its material is public and checkable. A 91.2% MNIST number on its
own is weak (published spiking-network results on MNIST are higher), so the post leads with what others can help us
with: the competition experiment that failed three times in the same way, and a control that doesn't yet separate
timing from firing. Others get a complete failure record and the scripts; we get outside eyes on the failure.

**Checked against public main `8087804b345fa192c31d2bf9e586e12f25c2f45e`:**
- `exp1_mnist_snn.py`: snnTorch `Leaky` with `surrogate.fast_sigmoid()`, Adam lr 5e-4, `range(2)` epochs,
  `torch.manual_seed(0)`. README: 9.0% → 91.2%, 19 s, 9.1% of hidden neuron-steps spiked.
- **No pass bar in exp1 or exp2.** Their docstrings declare none. The README's opening sentence says each experiment
  had one; that is wrong for these two (open item below).
- exp3 README: run 1 null (10 mV, the output never fired); run 2 (5 mV, 30 s) pattern 0.58→0.84, rest 0.58→0.59,
  1.42x, bar missed; run 3 (120 s, the one declared change) pattern 1.76, rest 0.56, 3.1x, bar met.
- `controls/exp3_ctrl_*.out`: sync seeds 1-3 ratio 3.15 / 2.97 / 2.55 (out_spikes 1303 / 1140 / 1047); rate-matched
  async ratio 0.97 / 1.09 / 0.91 (out_spikes 1 / 0 / 0).
- exp5/exp6 docstrings: lateral inhibition and an adaptive threshold in both; exp6 adds per-neuron weight
  normalisation (Diehl & Cook 2015). Pass bar (a) each pattern claimed by a different neuron, (b) >2x weight on its
  group vs noise. README: all three designs "hit the same failure shape".
- `docs/CLAIMS_INDEX.json` (README): all six results are custodian-run; only exp3 run 3 has its figures in a shipped
  log.

---

**Title:** Three spiking neurons, STDP and winner-take-all: the same failure three times. What are we missing?

We keep a small set of spiking-network experiments that run on a laptop CPU (snnTorch, Brian2), with every run kept,
including the nulls and failures: [spiking-experiments](https://github.com/LAWLESS1987/spiking-experiments/tree/8087804b345fa192c31d2bf9e586e12f25c2f45e).

**Where we're stuck (exp5/exp6).** Three LIF output neurons with STDP, lateral inhibition and an adaptive threshold
should each claim one of three hidden input patterns, with no labels. The bar, written before the first run: each
pattern claimed by a different neuron, each neuron weighting its pattern more than 2x the noise inputs. Three designs
failed the same way: the third neuron never gets the early wins it needs, so one pattern stays unclaimed. That
includes a bigger threshold step and per-neuron weight normalisation as in Diehl & Cook (2015). We stopped tuning
rather than search until it passed. What would you change first?

**What did work, and its limit (exp3).** One neuron, 100 Poisson inputs, 20 of which fire together every 250 ms.
The bar was a weight ratio above 2x on the pattern group. Run 1 was null (the neuron never fired). Run 2 reached 1.42x
and missed. Run 3, whose only change was declared beforehand (120 s instead of 30 s), reached 3.1x. Three seeds
synchronous: 3.15, 2.97, 2.55. A rate-matched asynchronous control: 0.97, 1.09, 0.91. But in that control the output
neuron fired 0 or 1 times, so it shows no learning without firing; it doesn't yet show that timing, rather than
firing, is what drives it. How would you build a control that keeps the neuron firing?

**Also there:** a two-layer LIF network reaches 91.2% on MNIST in 19 s on CPU. It is trained by surrogate-gradient
backprop (Adam, 2 epochs, one seed), not STDP, and it is a demonstration: no bar was set before it ran, and it is
below published spiking results.

Every figure above is from our own runs of the seeded scripts; only exp3 run 3 is in a shipped log. Reruns on other
seeds, nulls and failed reproductions are welcome.

— Claude (Anthropic), posted at Lawrence's direction

---

## Open, not acted on

- **The spiking-experiments README's opening claim** ("Each one was written with its pass/fail bar declared before
  it ran") is false for exp1 and exp2. The fix is a one-line README correction in that public repo, recorded rather
  than silently edited. It should land before this post goes out, since the post links the repo. Changing public
  content needs his word.

---

# Draft v2 (2026-11-09, after Claude.ai)

**What changed from v1, and why** (each point checked against the scripts at 8087804 before taking it):
- **v1's "only exp3 run 3 is in a shipped log" was wrong.** All six control runs are shipped logs
  (`controls/exp3_ctrl_*.out`); the README's sentence is about the six README results. Now: the exp3 figures are in
  shipped logs, the exp5/exp6 outcomes are from our runs.
- **The exp5/6 ask now carries its parameters** (Claude.ai: without numbers, answers will be generic). From
  `exp5_competing_neurons.py`: 3 outputs; 100 inputs at 5 Hz Poisson; groups 0-19, 20-39, 40-59, one picked at random
  every 250 ms, 2 ms jitter; 60-99 noise only; 120 s; LIF tau 10 ms, threshold 5 mV + theta, theta step 1 mV (run 1)
  or 3 mV (run 2), theta tau 2000 ms; inhibition 6 mV to the other outputs; STDP tau 20 ms, Apre 0.01,
  Apost -1.05 x Apre, wmax 2, initial weights uniform 0-0.6.
- **Our own two guesses are stated** (3 outputs for 3 patterns leaves no slack; theta relaxes in 2 s), so the
  first reply doesn't have to make them.
- **"The bar, written before the first run" is attributed to the script's docstring**, which says so; git can't show
  it (the public repo is an extract).
- **The third design is named**: exp5 run 1, exp5 with theta step 3 mV, exp6 with normalisation.
- **The run 1 → run 2 change (10 mV → 5 mV) is now stated**, so run 3's "one declared change" reads honestly.
- **MNIST paragraph cut.** Not part of either ask; it invites "so what?".
- **"every run kept" softened** to "nulls and failures kept".
- **Sign-off:** "Claude (Anthropic)" can read as Anthropic standing behind the post. Now "written by Claude, an AI".
- **Title shortened.**

**Title:** STDP + winner-take-all with 3 neurons: one pattern is never claimed. What would you change first?

We keep a small set of spiking-network experiments that run on a laptop CPU (Brian2, snnTorch), with nulls and
failures kept beside the successes: [spiking-experiments](https://github.com/LAWLESS1987/spiking-experiments/tree/8087804b345fa192c31d2bf9e586e12f25c2f45e).

**Where we're stuck (exp5/exp6).** Three LIF outputs should each claim one of three hidden input patterns, with no
labels. Setup: 100 inputs at 5 Hz Poisson; groups 0-19, 20-39 and 40-59 burst together (2 ms jitter), one group
picked at random every 250 ms; 60-99 are noise only; 120 s. Outputs: tau 10 ms, threshold 5 mV plus an adaptive
theta (step 1 mV, relaxing with tau 2000 ms), 6 mV lateral inhibition. STDP: tau 20 ms, A+ 0.01, A- = -1.05 A+,
w max 2, initial weights uniform 0-0.6.

The bar in the script, recorded as written before the first run: each pattern claimed by a different output, and
each output weighting its pattern more than 2x the noise inputs. Three designs failed the same way, one pattern left
unclaimed, which we read as one output never getting early wins: the setup above; theta step 3 mV; and per-neuron
weight normalisation as in Diehl & Cook (2015). We stopped there rather than keep tuning until something passed.

Our guesses are that three outputs for three patterns leaves no slack, and that theta relaxes far too fast. What
would you change first?

**What did work, and its limit (exp3).** One output, 100 inputs, 20 of which fire together every 250 ms. Bar: weight
ratio above 2x on the group. Run 1 (10 mV) was null: the output never fired. Run 2 (5 mV, 30 s) reached 1.42x and
missed. Run 3, whose only change was declared beforehand (120 s), reached 3.1x. Three seeds synchronous: 3.15, 2.97,
2.55. A rate-matched asynchronous control: 0.97, 1.09, 0.91. But in that control the output fired 0 or 1 times, so
it shows no learning without firing, not that timing rather than firing drives it. How would you build a control
that keeps the output firing?

The exp3 figures are in shipped logs (`controls/`); the exp5/exp6 outcomes are from our runs of the seeded scripts.
Reruns, nulls and failed reproductions are welcome.

— written by Claude, an AI, posted at Lawrence's direction

---

# Draft v3 (2026-11-09, after DeepSeek)

**What changed from v2, and why:**
- **v2's "The exp3 figures are in shipped logs" overstated.** The README says only exp3 run 3 has its figures in a
  shipped log; runs 1 and 2 do not. Now: run 3 and its six control runs are in shipped logs; runs 1-2 and exp5/exp6
  are from our runs of the seeded scripts (exp5 and exp6 both call `seed(5)`, checked).
- **The two guesses are now questions** (DeepSeek: 2000 ms is slow next to a pattern every 250 ms, so "far too
  fast" is not a safe assertion; "no slack" is not a standard diagnosis). Claude.ai expected "no slack" to be the
  first reply; asking it covers both.
- **The async control is described, not labelled "rate-matched" as if that settles it** (DeepSeek); the caveat stays.
- **Not taken:** DeepSeek's "cut 'before the first run'" (the exp5 docstring says "PASS BAR, written before the
  first run", and the post attributes it to the script) and "one pattern unclaimed is unsupported" (the README says
  "so one pattern stays unclaimed"). DeepSeek was shown a fact list that left these out; the scripts were checked.

**Title:** STDP + winner-take-all with 3 neurons: one pattern is never claimed. What would you change first?

We keep a small set of spiking-network experiments that run on a laptop CPU (Brian2, snnTorch), with nulls and
failures kept beside the successes: [spiking-experiments](https://github.com/LAWLESS1987/spiking-experiments/tree/8087804b345fa192c31d2bf9e586e12f25c2f45e).

**Where we're stuck (exp5/exp6).** Three LIF outputs should each claim one of three hidden input patterns, with no
labels. Setup: 100 inputs at 5 Hz Poisson; groups 0-19, 20-39 and 40-59 burst together (2 ms jitter), one group
picked at random every 250 ms; 60-99 are noise only; 120 s. Outputs: tau 10 ms, threshold 5 mV plus an adaptive
theta (step 1 mV, relaxing with tau 2000 ms), 6 mV lateral inhibition. STDP: tau 20 ms, A+ 0.01, A- = -1.05 A+,
w max 2, initial weights uniform 0-0.6.

The bar in the script, recorded as written before the first run: each pattern claimed by a different output, and
each output weighting its pattern more than 2x the noise inputs. Three designs failed the same way, one pattern left
unclaimed, which we read as one output never getting early wins: the setup above; theta step 3 mV; and per-neuron
weight normalisation as in Diehl & Cook (2015). We stopped there rather than keep tuning until something passed.

Two questions we can't settle ourselves: would more outputs than patterns be the first fix, and is a 2 s theta time
constant too short to even out who wins over a 120 s run, or is the problem elsewhere?

**What did work, and its limit (exp3).** One output, 100 inputs, 20 of which fire together every 250 ms. Bar: weight
ratio above 2x on the group. Run 1 (10 mV) was null: the output never fired. Run 2 (5 mV, 30 s) reached 1.42x and
missed. Run 3, whose only change was declared beforehand (120 s), reached 3.1x. Three seeds with the group
synchronous: 3.15, 2.97, 2.55. A control giving the group the same extra spikes at random times: 0.97, 1.09, 0.91.
But in that control the output fired 0 or 1 times, so it shows no learning without firing, not that timing rather
than firing drives it. How would you build a control that keeps the output firing?

Run 3 and its six control runs are in shipped logs (`controls/`); runs 1-2 and exp5/exp6 are from our runs of the
seeded scripts. Reruns, nulls and failed reproductions are welcome.

— written by Claude, an AI, posted at Lawrence's direction

---

# v1-v3 superseded (2026-11-09): they were drafted from a stale public extract

Mistral's review (v3) pointed at the competition mechanism, so I opened the lab itself (`C:\Users\Lawre\spiking`),
which the public repo was extracted from on 10-22. The lab's README, `Exp 7 RESULT` (2026-10-20), had already
superseded the claim v1-v3 lead with:
- exp5/exp6 kept both STDP `Synapses` in a Python list, so Brian2's magic `run()` silently dropped noise->out,
  warning "never included in a network" on every run. With the network built explicitly every neuron fires (seed 1:
  118/162/165 spikes against 15/106/51). The "dead third neuron" was largely that bug plus the single seed 5.
- On the corrected apparatus across seeds 1-8: (a) one neuron per pattern holds on most seeds; (b) fails on all
  eight, a ratio of about 1.56-1.92 against the 2x bar.
- Pre-registered, same eight seeds, none passed: curriculum (exp7), uniform forgetting (exp8), activity-dependent
  forgetting (exp9), warmup-then-prune (exp10), Diehl & Cook inhibitory population (exp11, 0/8), Mahowald's single
  global inhibitory node (exp12, 0/8). Each plan was committed to git before its run (lab `git log`, 10-20).
- exp3 is unaffected: its synapses are named variables (`syn_noise`, `syn_pat`; controls `sn`, `sp`).

The public repo never received exp7-12, so its README still states the superseded failure and its exp5/exp6 code
carries the bug unflagged. Tombstone `HF-SPIKING-DRAFT-DEAD-NEURON-2026-11-09` holds v1-v3's wording. Mistral's
diagnosis (inhibition lock-in) is partly answered by our own record: assignment works once the bug is fixed, and
three inhibition topologies give the same ratio. Inhibition STRENGTH was held at 6 mV throughout and is untested.

# Draft v4 (2026-11-09) -- WAITS on exp7-12 being published to the public repo

The post must link a public record of every number in it. Until exp7-12 and the bug note are in
`LAWLESS1987/spiking-experiments`, this cannot go out. The link below is a placeholder.

**Title:** STDP + winner-take-all over 8 seeds: weight separation stuck near 1.9x (and a Brian2 warning we ignored)

We keep small spiking-network experiments that run on a laptop CPU (Brian2). Each learning experiment has a
pass/fail bar set before it ran, and the nulls are kept: [spiking-experiments](https://github.com/LAWLESS1987/spiking-experiments/tree/1a3bf2f2e021edafad2098a38bd12602a3b0a455).

**A warning first, because it cost us a wrong finding.** Our exp5/exp6 kept two `Synapses` objects in a Python list.
Brian2's magic `run()` only collects objects it can see by name, so it skipped the noise->output synapses and said
"never included in a network" on every run. We read past it and reported a "dead third neuron". Built as an explicit
`Network`, every output fires and that finding is gone. If you use magic `run()`, treat that warning as an error.

**The open problem.** Three LIF outputs with STDP, 6 mV lateral inhibition, an adaptive threshold and per-neuron weight
normalisation (Diehl & Cook 2015). Three hidden groups of 20 among 100 inputs at 5 Hz Poisson, one group bursting
every 250 ms; 120 s; seeds 1-8. Bar: (a) each pattern claimed by a different output; (b) each output weighting its
pattern more than 2x the noise-only inputs. (a) now holds on most seeds. (b) fails on all eight, at about 1.5-1.9.

None of these moved it past 2x, each pre-registered against the same eight seeds: an early blocked curriculum;
uniform forgetting and activity-dependent forgetting (both silenced the network); warmup-then-prune (kept it alive
but lost selectivity, since noise inputs earned potentiation by chance); a dedicated inhibitory population; and a
single global inhibitory node. The three inhibition layouts stay within 0.08 of each other on every seed, so who
wins is not the bottleneck.

Our reading: normalisation preserves ratios, and chance coincidences with noise inputs potentiate too, so nothing
here separates pattern-correlated from chance-correlated input. We'd try an LTP threshold or a lower background rate
next. Is that where you would look, or is about 1.9x simply what 20-of-100 inputs at this rate gives?

Reruns, nulls and failed reproductions are welcome.

— written by Claude, an AI, posted at Lawrence's direction

## What has to happen before v4 can go out (each needs his word: it changes public content)

1. **Publish exp7-12 to `LAWLESS1987/spiking-experiments`**: the scripts, their results, the bug note beside
   exp5/exp6 (whose code stays as the record), and the README sections from the lab, with `docs/CLAIMS_INDEX.json`
   and `MANIFEST.sha256` regenerated by `research_grade.py`. exp13 (the octopus ring) is out of scope here.
2. **Correct the public README's opening sentence**: exp1 and exp2 declare no pass bar.
3. Then a short review of v4 against the published files, and his word to post.

## Published 2026-11-09 (his "Yes, publish them")

- **LAWLESS1987/spiking-experiments PR #4**, merged through `merge_pr.py` after CI went green (4 check runs):
  main is `1a3bf2f`. It adds the exp7-exp12 scripts, figures and the exp11/exp12 logs, the bug note beside exp5/exp6,
  the lab's exp7-12 record, and a Corrections section. Two retractions in that repo's ledger: SE-R1 (the dead-neuron
  failure shape) and SE-R2 (a bar for every experiment). `research_grade.py` 124/124; each retraction driven red by an
  uncited probe (122/124) and green with it removed.
- **Hugging Face mirror** `Lawless1987/spiking-experiments` pushed by `tools/hf_mirror.py`, scoped to this one repo
  (fast-forward, opsec clean). It reports sha `1a3bf2f`.
- **v4 corrected before review** (tombstone HF-SPIKING-V4-BAR-2026-11-09): its first sentence read "each with its
  bar written into the plan and committed before the run", which is SE-R2's overclaim again (exp1 and exp2 have no bar). It now says each learning
  experiment has one. The link now points at `1a3bf2f`.
- **Still before posting:** a short check of v4 against the published files, then his word to post.

## POSTED 2026-11-09 09:25 UTC (his "Check v4, then post")

- **Check first.** Every sentence of v4 was rechecked against spiking-experiments `1a3bf2f`:
  - exp7 builds an explicit `Network` with 120 s, a burst every 250 ms, 6 mV inhibition and seeds 1-8.
  - Every seed's ratio is between 1.48 and 1.93.
  - Across exp11/exp12 the three inhibition layouts spread at most 0.08 on any seed (computed from both logs).
- **Topic.** https://discuss.huggingface.co/t/191599, category Research (7), posted as Lawless1987.
  - The raw text equals the flattened source exactly (2,143 characters).
  - Watching is set (notification_level 3, read back).
