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
- **Five candidate fields, 5 items each, with answers that check themselves where possible:**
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
