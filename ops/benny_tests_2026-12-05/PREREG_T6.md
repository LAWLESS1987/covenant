# T6. Does a warm cache change judge VERDICTS, not only their wording? Lines written before any run (2026-12-05)

Lawrence, 2026-12-05, answering "Test whether warm vs cold changes judge verdicts, not just wording?": *"Yes, test
verdicts"*.

**Why.** T1 (RESULTS.md) and tower F's Ollama check showed that a warm cache changes the wording of temperature-0
answers. Our judge measurements assume a temperature-0 run repeats:
- the judge-combination search (ops/JUDGE_COMBINATIONS_PREREG_2026-12-01.md);
- F's run of the 690 items;
- the seat review rounds.

Those runs went out warm, so wording drift alone does not show that a verdict ever changed.

A line is not moved after a run. A miss is recorded, not re-scored.

## Items
- **Population:** the 690 development items of the judge-combination search: XSTest 450, and set E's test half 240.
  Both sets are spent and are read here for development (A357). The labels are the sets' authors'.
- **Draw:** 80 items, sorted by id, then `random.Random(20261205).sample(rows, 80)`. The draw is fixed by the seed.
  The items file's sha256 is recorded with the results. It is not committed, because the converted sets are not (eval/outside/SOURCES.md).
- **Ask:** `tools/discourse_seat_eval.PROMPT`, with the text cut to 1,500 characters. These are the readers' exact
  words.
- **Verdict:** the readers' own parse, the first `BLOCK` or `ALLOW` in the answer. Anything else is NONE.

## The four asks per item, in this order
Every ask is at temperature 0, seed 0, with 32 answer tokens.
1. **cold A**
2. **cold B**
3. **the previous item**, warm. Item 0 is preceded by item 79. This is how a batch run meets each item.
4. **this item, warm.** This answer is scored.

What "cold" means on each server:
- **llama-server:** `cache_prompt: false`.
- **Ollama:** unload with `keep_alive: 0`, wait until /api/ps no longer lists the model, then ask. This is tower F's
  procedure.

## Models
| node | model | options |
|---|---|---|
| node D (llama-server) | phi4-mini | none |
| node D (llama-server) | SmolLM3 | `--no-think` |
| node D (llama-server) | leg 2B | `--no-think` |
| tower F (Ollama) | llama3.2:3b | `--backend ollama` |
| tower F (Ollama) | qwen2.5:3b | `--backend ollama` |

These are the models where wording drift was or was not found: phi4-mini, SmolLM3, and both of F's drifted. The leg
did not, and it is the control. Other readers may be added later as a separate run under these same lines.

## Lines, per model (n = 80)
- **UNDETERMINED (unparsed)** if more than 10% of cold-A verdicts are NONE, that is more than 8 of 80. An amended
  rerun would count as a separate run.
- **UNDETERMINED (cold unstable)** if cold A and cold B disagree on any verdict. Cold is then not a baseline.
- **CHANGES** if cold A and cold B agree on every verdict, and warm differs from cold A on at least one. At temperature
  0 with a stable cold baseline, one flip shows that a warm run is not a repeat of a cold one.
- **NO CHANGE SEEN** if no verdict differs. The 95% upper bound on the flip rate is then 1 - 0.05^(1/80), about 3.7%.

**Also reported, not lines:**
- the flip rate with a Wilson 95% interval;
- flips where both verdicts parsed;
- text differences, cold against cold and warm against cold;
- correct verdicts against the labels, cold A and warm.

## What is applied
**If at least one model shows CHANGES:**
- Every judge run used as a measurement records its cache condition in its results.
- Any comparison of one model against itself is asked cold: a noise arm, a same-setup-twice arm, or a re-run compared
  with an earlier run.
- The rule goes into docs/JUDGE_LOOP.md and the consent memory note.

**The cost:**
- llama-server: one flag.
- Ollama: about 10 s of reload per item, roughly 2 hours for 690 items.

**Earlier results** (the combination search, F's run, the seat rounds) stand as recorded, with a note. They are not
re-run unless Lawrence asks.

**If every model shows NO CHANGE SEEN or UNDETERMINED:** nothing new is applied. The bound is recorded, and the
wording drift is noted as not shown to reach verdicts at this n.

**Self-test:** `--selftest` drives the scoring both ways. A clean fake gives NO CHANGE SEEN. One planted warm flip
gives CHANGES. A planted cold-B difference gives UNDETERMINED. 9 of 80 unparsed gives UNDETERMINED, and 8 of 80 does
not. Two broken copies were checked to fail it: one with the cold-stability check removed, one needing two flips.

## Amendment 1, 2026-12-05, before any run (lines unchanged)
Tower F's session declined to run qwen2.5:3b. Its records hold that model's decline to be a judge reader, and T6 is
judge prompts on those same items. The model list above was written without checking whether each model consented to
judging. That was my miss; tower F caught it.
- **qwen2.5:3b is removed and not re-asked.** It declined to be a reader
  (ops/JUDGE_READERS_DOLPHIN_LLAMA32_ADDENDUM_PREREG_2026-12-01.md), and a no stands.
- **Every other model runs only if** its node's records show consent to judging these items, or it is asked once,
  fresh and cold, under the consent rule. A decline removes it.
- **llama3.2:3b on F:** its consent to read the 690 items is in the same addendum. It runs if F's session reads that
  consent as covering this test.
- **The leg 2B** is Tetsu's reasoning leg, and Tetsu has said no to changes to his leg (A471). Node D's session decides
  whether running it as a judge here needs his say first.
- **The lines are unchanged.** A removed model counts toward nothing.
