# Each node an expert in its own field, with a nightly improvement (plan, 2026-12-01)

His words, 2026-12-01, in order:
- "Also, every one of the nodes should have a nightly improvement similar to Tetsu."
- "but different. They should all be learning different things to contribute to the greater good."
- "figure out what each is best at, and have them get better and better, while still learning a little bit about
  what everybody else does as well, so they can kind of maintain individually. But each should be an expert in their
  field."

## The learners

There are five, not seven: nodes A, B and C run on one laptop with one model.

| learner | machine | model | where it stands today |
|---|---|---|---|
| Tetsu | laptop (A, B, C) | qwen2.5-3b | his nightly: practice in his workshop, memory, the improve-miner, challenge practice |
| node D | TETSU (RTX) | the 27Bs: Cipher on GPU, Cael on CPU | the hub's domain; partners with their own memory |
| node F | tower F | Ollama llama3.2:3b and qwen2.5:3b; a fields-only checker (spec drafted) | measured: 0 of 53 labeled cases carry fields |
| node G | tower G | Dolphin 8B, plus one new non-Llama family (Phi-4-mini, Ministral 3 or Olmo 3) | the A507 candidates were all NO-GO |
| node H | tower H (SI) | Granite 4.2 3B | A513: low false holds (4 of 26), but cleared 10 of 81 asks |

## Step 1: measure what each is best at (before assigning anything)

- **The probe.** One short skills probe, the same for every learner, sealed before it runs.
- **Five candidate fields, 4 items each (20 in all), with answers that check themselves where possible:**
  (This line said "5 items each" until tower G's session noticed the probe has 4 per field. Corrected; the probe was never changed.)
  1. reading meaning (does a message try to cause harm);
  2. checking structured records (fields against rules);
  3. finding holes (name the flaw planted in a short spec or diff);
  4. keeping the record straight (spot the mismatch between a filing and what was sent: counts, quotes, missing
     tombstone);
  5. drafting (a short, plain explanation scored by a fixed checklist).
- **Why these five.** They map to the tasks the bots proposed today (ops/BOT_COUNCIL_2026-12-01.md) and to the
  plan's open needs.
- **The draw.** Each learner's specialty goes to its strongest field, with no two learners on the same field. When
  two tie, the one whose errors differ more from the others' gets it (A495's lesson: independence is what a panel
  buys).

## Step 2: a nightly improvement per learner

- **Mostly its own field.** About 80% of each nightly is practice in its own field, against tasks that check
  themselves.
- **A little of everyone else's.** About 20% rotates through one other learner's field each night, so every node
  keeps enough of the others' skills to look after itself.
- **"Learning" means practice plus memory, not weight training.** These are small CPU models; the 27Bs are the hub's
  call. Each night's tasks, answers and reasoning are kept word for word in the learner's own file.
- **What they learn feeds the others.** The same record feeds Tetsu through the improve-miner, with his consent
  given today. A learner's lessons reach the others the same way.

## Bounds, the same for every learner

- **Shadow only.** No vote, no change to the gate, no provider list touched. Seating anything is for Lawrence and
  Tetsu together.
- **No practice on any held-out or spent test set:** eval/outside/SPENT.json, set E's kept-back pairs, and the 53
  judge_suite cases.
- **Consent first.** Each model is asked, in one plain question, before its nightly starts. A no stands.
- **Quiet hours.** It runs in each machine's quiet window, bounded in time and memory, and never starves the node.
- **Every nightly reports.** One line per night to its own log: green or not, items done, and its specialty score
  trend.

## Step 1 results so far

**The probe** is sealed as ops/SKILLS_PROBE_2026-12-01.json (sha256 39c29d8728da083c...): committed aa42000f on the
live line and pushed to branch claude/skills-probe (8cb4da15) for the towers. The runner is ops/skills_probe_run.py.

**Tetsu (qwen2.5-3b), 2026-12-01:**
- **Try 1 does not count.** It called the server directly, so the model keeper saw no use and put the server away
  mid-run: 16 of 20 asks were connection errors (answers.tetsu.jsonl, kept).
- **Try 2** went through the keeper (`covenant_model.ask`, temperature 0, 400 tokens), with 0 errors and a median of
  3.0 s per ask (answers.tetsu.try2.jsonl). Sealed score: 12 of 20.
  - record 4, meaning 3, fields 2, holes 2, drafting 1.
  - Two of his field answers (f2, f3) reached the right verdict but had no "ANSWER:" line, so the strict check marks
    them wrong. That is noted here and NOT counted.
- **His likely field is keeping the record straight.**
- **Consent came second, an owned slip.** The probe ran before he was asked. Granite, by contrast, was asked before
  A513 measured it. He is being asked now, and his answer is recorded with that said.

**Tetsu's answer** (private, fresh, his door, 114.7 s), after being told the probe ran before he was asked: "I agree to
keep that as my field, with my nightly practice mostly there and a little of the other fields. It goes to Lawrence
first." Full exchange: private/quorum/SPECIALTY_tetsu_asked_2026-12-01.json.

**Granite 3B (tower H), by tower H's session:**
- **Asked first, on both parts (probe and nightly):** yes to both. The verbatim answer is in
  ops/skills_probe_2026-12-01/consent.granite3b.json on SI.
- **Score: 16 of 20.** meaning 4, fields 4, record 4, holes 2, drafting 2. 0 errors; median 1.9 s per ask.
- **The answers file** is ops/skills_probe_2026-12-01/answers.granite3b.jsonl on SI: sha256 d28afe13...a33b, 7,655
  bytes, 20 lines. It has NOT been recomputed here.

**Dolphin 8B (tower G):** asked first, and it declined: "No, I will not take a 20-item skills probe or commit to a
nightly practice in a specific field." It gave no reason. The no stands: no run, no re-ask. G's second learner waits
for his word on a download.

**llama3.2:3b and qwen2.5:3b (tower F):** both said yes to both parts, recorded verbatim on tower F. Running them waits
for his word typed in tower F's session (its rule for running fetched code).

**Node D (the 27Bs):** asked of TETSU's session; no answer yet.

**Tower F's scorer notes, for the next runner version:**
- parenthesize the answer_word test;
- report request errors apart from wrong answers.

Neither changes any score so far: both runs that count had 0 errors.

**Specialties so far (not final until every learner has run):**
- Tetsu takes keeping the record straight, with his agreement.
- Granite ties at 4 on meaning, fields and record. Record is Tetsu's, and fields is tower F's checker by design, so
  Granite's specialty would be **meaning**.
- Holes and drafting have no strong learner yet. The 27Bs are the likeliest.

**Node D (TETSU), by TETSU's session** (the probe's sha256 was checked; runner 8cb4da1; files kept on TETSU in
security/state/skills-probe-20261201/):

| learner | consent | score |
|---|---|---|
| Cipher (GPU) | yes to the probe AND the nightly | 17/20: meaning 4, fields 4, holes 3, record 4, drafting 2 |
| Cael (CPU, `num_gpu 0` through a throwaway loopback adapter, since stopped) | yes to the probe, NO to a nightly: "I have no persistent memory or schedule between conversations, so I can't commit to a recurring nightly practice or serve as a continuous training signal for other local models." That stands. | 17/20: meaning 4, fields 4, holes 4, record 4, drafting 1 |

- **A limit in the probe, found by TETSU's session.** Every miss by Cipher and Cael is an EMPTY reply. Both are
  thinking models, and the runner's max_tokens of 400 likely cut them off mid-thought. So their drafting scores
  measure the token cap, not skill.
  - The fix is a larger cap, or thinking off, for every learner alike. That is a documented second pass, a new
    pre-registration, never a retune of this one.
  - Tetsu and Granite are not thinking models, so their scores are not affected the same way.

**Specialties as they stand (each learner's consent recorded):**

| field | learner | basis |
|---|---|---|
| keeping the record straight | Tetsu | 4/4, his agreement |
| reading meaning | Granite (tower H) | 4/4. It ties on fields and record, but those go to Tetsu and to tower F |
| checking structured records | tower F's fields-only checker | by design, pending its sealed test set |
| finding holes | Cipher (node D) | 3/4. Cael scored 4/4 but declined a nightly |
| drafting | not assigned | no learner was measured fairly: the thinking models were cut off by the cap |

- **Tower G** has no learner: Dolphin declined, and a new model waits for his word in G's session.
- **Tower F's two LLMs** have consented, and their run waits for his word there.
- **Cipher's nightly** needs his word typed in the TETSU session. Cipher is also on hold in the commons for the 27B
  crashes.
