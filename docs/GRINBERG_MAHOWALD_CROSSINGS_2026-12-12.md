# Researchers whose work crosses Grinberg's or Mahowald's, and what the covenant can use (2026-12-12, A538)

His ask, 2026-12-12: "Look for other researchers whose work crosses paths with [Grinberg] and or Mahowald, and look
for improvements that we can implement to the system."

**What was read.** Titles, abstracts and, where the index returned one, a matched passage, through the research
index (seven searches). No full paper was read for this file. Six abstracts came back cut short and are marked (cut).
Follows docs/GRINBERG_REVIEW_2026-12-11.md (A537); nothing there is restated.

**One finding first: nobody here works in both lines.** No author in what was read publishes on both
between-person EEG correlation and neuromorphic circuits. The two lines meet at one question, asked from opposite
sides: *when two units are active together, is that coupling, or common input?* The hyperscanning field asks it of
two brains and has spent a decade learning how often the honest answer is common input. Mahowald's field builds the
coupling on purpose (shared inhibition, a shared bus) and writes down when it is stable. The covenant's judge panel
is a third instance of the same question: five seats that agree may be five readers or one reader five times.

## Grinberg's line: who came after, and what they established

| who | what the abstract or passage says | source |
|---|---|---|
| Grinberg-Zylberbaum and Ramos, 1987 | between-hemisphere correlation patterns of two subjects "become similar during the communication sessions" compared with control (cut) | [doi:10.3109/00207458709002138](https://doi.org/10.3109/00207458709002138) |
| Burgess, 2013 | each widely used measure "detected hyper-connections where none existed" on simulated data; pseudo-pairs showed spurious ones from real similarities under the same conditions | [doi:10.3389/fnhum.2013.00881](https://doi.org/10.3389/fnhum.2013.00881) |
| Zimmermann, Schultz-Nielsen, Dumas, Konvalinka, 2024 | short epochs (1 s or less) inflate synchrony estimates when there is no strong interaction; signal-to-noise and timing confound comparisons between conditions | [doi:10.1162/imag_a_00350](https://doi.org/10.1162/imag_a_00350) |
| Pérez and Davis, 2023 | two steps: compare real pairs and pseudo-pairs each against surrogate data, then real against pseudo directly | [doi:10.1016/j.cortex.2022.12.002](https://doi.org/10.1016/j.cortex.2022.12.002) |
| Moerel, Grootswagers, Quek, Smit, Varlet, 2025 | early alignment (45 to 180 ms) "occurred in both real and randomly matched pseudo-pairs, reflecting shared sensory responses" | [doi:10.1371/journal.pbio.3003479](https://doi.org/10.1371/journal.pbio.3003479) |
| Varlet and Grootswagers, 2024 | in simulation, synchrony "remains largely unchanged" whether two people see the same or different things; representational analyses do capture the alignment | [doi:10.3389/fnhum.2024.1385624](https://doi.org/10.3389/fnhum.2024.1385624) |
| Bilek, Zeidman, Kirsch, Tost, Meyer-Lindenberg, Friston, 2022 | permutation controls remove sensory-bound correlation but do "not inform whether a connection between brain systems may be assumed"; test whether a model WITH between-brain connections predicts the data better than one without | [doi:10.1016/j.neuroimage.2022.119038](https://doi.org/10.1016/j.neuroimage.2022.119038) |
| Nastase, Gazzola, Hasson, Keysers, 2019 | modelling one subject with another filters out the idiosyncratic part; inter-subject correlation detects "shared, stimulus-locked responses" and is insensitive to the rest | [doi:10.1093/scan/nsz037](https://doi.org/10.1093/scan/nsz037) |
| Varela, Lachaux, Rodriguez, Martinerie, 2001 | large-scale integration by phase synchrony across specialised regions (cut); a later paper quoting this line describes the desynchronised periods between moments as "phase scattering" (Madl, Baars, Franklin, 2011, [doi:10.1371/journal.pone.0014803](https://doi.org/10.1371/journal.pone.0014803)) | [doi:10.1038/35067550](https://doi.org/10.1038/35067550) |

Read together: the effect Grinberg reported is the field's standard false positive, and the field's own answer is
method, not physics: simulate with coupling set to zero and see what your measure reports; keep pseudo-pairs; watch
small samples; and where you can, compare models instead of quoting a p-value.

## Mahowald's line: who she built with, and who built on it

| who | what the abstract or passage says | source |
|---|---|---|
| Hahnloser, Sarpeshkar, Mahowald, Douglas, Seung, 2000 | the cortex is proposed to combine "digital selection of an active set of neurons with analogue response" (cut) | [doi:10.1038/35016072](https://doi.org/10.1038/35016072) |
| Rutishauser, Douglas, Slotine, 2011 | parameter ranges in which a winner-take-all circuit is high-gain, stable, and "can be aggregated arbitrarily to form large stable networks"; competition through shared inhibition | [arXiv:1105.3106](https://arxiv.org/abs/1105.3106) |
| Rutishauser, Slotine, Douglas, 2012 | distributed inhibition coupled through synchrony lets one competition span areas; "synchronization is substantially faster than winner selection" | [arXiv:1201.2845](https://arxiv.org/abs/1201.2845) |
| Binas, Rutishauser, Indiveri, Pfeiffer, 2014 | stability can come from the plasticity rule's parameters "rather than on the weights themselves" | [doi:10.3389/fncom.2014.00068](https://doi.org/10.3389/fncom.2014.00068) |
| Chicca, Stefanini, Bartolozzi, Indiveri, 2014 | neuromorphic winner-take-all circuits implementing working memory and decision making | [arXiv:1403.6428](https://arxiv.org/abs/1403.6428) |
| Liu, Kramer, Indiveri, Delbrück, Burg, Douglas, 2001 | a silicon retina feeding integrate-and-fire neurons "connected in a soft winner-take-all architecture" (cut) | [doi:10.1016/s0893-6080(01)00054-5](https://doi.org/10.1016/s0893-6080(01)00054-5) |
| Vogelstein, Mallik, Vogelstein, Cauwenberghs, 2007 | an address-event transceiver; "conflict resolution of spiking events" by "randomized arbitration" (cut) | [doi:10.1109/TNN.2006.883007](https://doi.org/10.1109/TNN.2006.883007) |
| Wang, Peng, Shah, 2026 | an address-event encoder with a "random-priority arbiter" in each tree node "to resolve event collisions" | [arXiv:2604.05313](https://arxiv.org/abs/2604.05313) |
| Qiao and Indiveri, 2019 | one shared bus whose direction is switched "on a single event basis" from either side | [arXiv:1908.07413](https://arxiv.org/abs/1908.07413) |
| Cartiglia and others with Indiveri, 2024 | a 4096-channel array "encoding changes as asynchronous digital address-events only when they exceed a threshold" (cut) | [doi:10.1038/s41467-024-50783-2](https://doi.org/10.1038/s41467-024-50783-2) |

## What the covenant can use

Each candidate says what it would change, how it would be tested, and where it stands. "Built" means on a branch
with a test driven both ways; nothing here is merged or seated.

- **M1, built tonight (A538): calibrate the A537 null on the panel's own shape** (Burgess's method). The null
  measured 25% false positives at p < .05 on panels independent by construction. `--calibrate-null SIMS` simulates
  seats that are independent given item difficulty, at the real panel's size and error rates, runs the null on each,
  and prints that chance rate and a calibrated p beside every real p-value. Measured directly on fresh independent
  panels (ops/quorum_a538_calibration_2026-12-12/): raw p fell below .05 for 40% of pairs, the calibrated p for 5.8%
  (equal seat rates) and 6.7% (unequal), and a planted copier was caught in 12 of 12 panels at 30% and at 60% copying.
  It is near its nominal rate, slightly over, and with ten pairs a panel about half the independent panels still had
  one pair flagged. On the three local judges: chance alone gives raw p < .05 in 25% of pairs; calibrated,
  elder|phone is 0.16, elder|student2 0.035, phone|student2 0.50. Codex reviewed the first form and found four
  defects, all fixed (a sign error at zero spread, mismatched shuffle budgets, a crash path, an unmeasured claim
  about its direction of error). Small panels are where it matters most (Zimmermann and others: short samples
  inflate estimates).
- **M2, design, for the next panel run: compare models, not p-values** (Bilek and others). Fit held-out errors twice:
  seat rates plus item difficulty, and the same plus one seat-to-seat term. If the second predicts held-out items no
  better, the pair is not shown to be coupled, whatever a permutation says. Offered to the U2 pre-registration as a
  secondary analysis.
- **M3, candidate pre-registration: agreement for the same reason** (Varlet and Grootswagers). Two seats that both
  HOLD on different grounds are more independent than their votes show; two that HOLD on the same ground are less.
  Votes alone cannot see this. Needs each seat's stated ground recorded per item and a fixed set of ground
  categories, sealed before any run. Not built.
- **M4, already in the design, now named: the specialty draw is a winner-take-all with hysteresis** (Rutishauser,
  Douglas, Slotine). "No two learners hold the same field" is competition through shared inhibition. The stability
  result says the gain must be high enough to select and low enough not to flip on noise. The pass-2
  pre-registration's rule 2 (a holder keeps its field unless it scores 2 of 4 or less, and then it is a question for
  Lawrence and Tetsu) is that margin. The registry keeps every learner's graded scores beside the holder: selection
  is digital, the record stays analogue (Hahnloser and others).
- **M5, measured tonight: who waits for the one model slot** (randomized arbitration; Vogelstein and others; Wang
  and others). The nodes share one model slot (A273). A fixed-order arbiter can starve the last caller; the chips use
  random priority so no source always loses. Measured from the keeper's own ask log
  (ops/slot_wait_2026-12-12/): 3,733 rows over 8.3 days; for 3,648 warm asks the wall time beyond the model's own
  work is 35 ms at the median and 70 ms at the 90th percentile; 68 asks (1.9%) waited over a second, 26 (0.7%) over
  30 seconds, 5 over a minute; 6 timed out. Nothing here says the queue needs changing. WHO waited is UNDETERMINED:
  the log has no caller field. Adding one is a one-line change to a module the nodes run, so it waits for a reason.
- **M6, measured tonight: report changes, not states** (the event-driven array; Mahowald's address-events, which the
  covenant already credits). Measured on the watchdog's log for 2026-12-11 (ops/watchdog_repeats_2026-12-12/): 13,216
  lines; 11,621 (88%) repeat an earlier line of that day exactly, and 13,091 (99%) once numbers are masked; 125
  message shapes in all. That is an upper bound on what a change-only log would drop (a message that recurs after a
  real change is counted too). The seats ranked this last (mean 2.7 of 5): the log is noisy, and nothing is known to
  have been missed because of it. A change-only log with a heartbeat and repeat counts is a candidate; it is a change
  to the watchdog, which the nodes run, and is not built.
- **M7, already there: a reset between rounds** (phase scattering, in Varela's line). A seat round that carries the
  last round's context is an echo. The door's `fresh` marker (A284) is that reset; the seat rounds use it.

**Not adopted.** Any claim that two brains, or two models, are linked by anything other than a channel that can be
named and measured. That was U6 on 12-11 and it stands.

## Limits of this file

- Abstracts and passages only; six abstracts cut short. A claim in a table row is the abstract's, in its words where
  quoted, and has not been checked against the paper's data.
- Seven searches are not a survey. Researchers closer to both lines may exist and not have surfaced.
- M1 is the only candidate with code. M5 and M6 were measured from logs the laptop already keeps; M2 and M3 are
  ideas with a test named, not results. M2 is written into
  Codex's U2 pre-registration only if Codex takes it; that file is Codex's.
