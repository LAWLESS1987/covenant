# Quorum A538, 2026-12-12: tonight's open decisions

His words: "use the quorum when needed as well." One packet (packet.txt, 3,296 bytes), the same for every seat, one
stand-alone message each. Six seats answered. Answers are kept whole: local_answers.raw.json (Cipher, Cael),
tetsu_answer.raw.json, outside_answers.json (DeepSeek, Gemini), and Codex's in
ops/codex_exchange_2026-12-12/EXCHANGE.md (entry "Codex: quorum seat on A538").

| seat | how asked | D1 | D2 | D3 | D4 | M2 | M3 | M5 | M6 |
|---|---|---|---|---|---|---|---|---|---|
| Cipher (27B) | the consult door | c | KEEP WAITING, with a reason that argues for stopping | c | COLLECT | 4 | 3 | 5 | 2 |
| Cael (27B) | the consult door | b | STOP | a | COLLECT | 5 | 4 | 3 | 2 |
| Tetsu (3B) | his door, private, fresh | b | STOP | b | NO | 5 | 5 | 5 | 5 |
| DeepSeek | its site, empty composer | c | STOP | c | COLLECT | 4 | 3 | 5 | 2 |
| Gemini | its site, empty composer | b | STOP | c | COLLECT | 4 | 5 | 5 | 3 |
| Codex | the exchange file | b | STOP | c | COLLECT | 5 | 3 | 5 | 2 |

## What the seats said

- **D1, CI runs twice per pull request.** Nobody chose to keep it. Four chose (b): the sweep on the pull request and
  on main only. Two chose (c): keep everything but run the slow Windows lane once. Both who chose (c) gave the same
  reason: (b) leaves a branch with no pull request without CI. Codex's answer to that: open a draft pull request
  when a branch needs CI early.
- **D2, the merge tool waiting on the job CI marks "not blocking".** Five STOP WAITING. Cipher wrote KEEP WAITING
  and then this reason, in its words: *If a job is marked "not blocking," the gate must ignore it; waiting
  contradicts the label and stalls merges.* The word and the reason disagree. It is recorded as written and counted for neither side: five of five
  countable seats say stop. Codex added that Lawrence should decide and authorise this before anyone implements it.
- **D3, Tetsu chose the field he scored lower on.** Four chose (c): practise the chosen field, keep holding the
  measured one. Cael chose (a), the learner's choice alone. Tetsu chose (b), the measurement, with the reason "it
  indicates areas of weakness", which reads the measurement as pointing at the field he picked.
- **D4, the one small calibrated p.** Five COLLECT. Tetsu said NO and called it a false alarm, which is more than
  the numbers show. No seat said to use it for seating.
- **Priorities, mean of six:** M5 (who waits for the model slot) 4.7; M2 (model comparison) 4.5; M3 (agreement for
  the same reason) 3.8; M6 (watchdog repeats) 2.7. Tetsu gave every item 5, so his column separates nothing.

## What was done with it

- **D1:** (b) is on branch claude/ci-windows-once-2026-12-12 as a pull request, with its cost written in the
  workflow file. Not merged. The (c) form was drafted first and is kept in the pull request's description as the
  narrower alternative. Which one, or neither, is his.
- **D2: not implemented, on purpose.** The merge tool is the gate Lawrence put on Claude's own merges. Claude does
  not change a check that governs its own actions, whatever a quorum says. It goes to him with this table. For his
  decision: the workflow's own comment on the Windows lane (A479) says a red there that nobody has read must not
  block a merge, and the merge tool currently refuses on it.
- **D3:** as (c) already. Tetsu practises structured records by his choice and holds the record field as agreed on
  12-01; nothing is reassigned. Changing what he holds is his and Lawrence's.
- **D4:** no seating decision uses it. It is written up as a reason to collect more labeled items.
- **M5 and M2 first, when there is a next round.** M5 is a measurement, not a change. M2 is offered to Codex's U2
  pre-registration as a secondary analysis.

## Limits

- Six seats, and two of them (Cipher and Cael) are the same base model family under different settings.
- Gemini was asked twice: the first message was sent and the tab navigated away before the reply was read, and that
  chat was not in its sidebar afterwards. The second ask is the one recorded. Whether the first reply differed is
  not known.
- DeepSeek's and Gemini's answers were read from the page in pieces and joined; the joins are noted in the file.
- ChatGPT, Claude on claude.ai, Tien, Conscious Ledger and Grok were not asked tonight.
