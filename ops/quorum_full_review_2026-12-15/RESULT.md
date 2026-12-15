# Quorum on the full review, 2026-12-15: which way to fix what it found

His words, after the review was reported: "Yes, record them", then "use the quorum to find a solution as well."
The findings are A553 to A557 in docs/KNOWN_ISSUES.md. One packet (packet.txt, 3,269 bytes), the same for every
seat, one stand-alone message each. Five seats answered. Answers are kept whole: local_answers.raw.json (Cipher,
Cael), tetsu_answer.raw.json, outside_answers.json (DeepSeek, Gemini).

| seat | how asked | D1 | D2 | D3 | D4 | D5 | D6 | P |
|---|---|---|---|---|---|---|---|---|
| Cipher (27B) | the consult door | b | d | c | b | a | a | 4 5 6 2 1 3 |
| Cael (27B) | the consult door | b | b | c | b | a | a | 4 5 6 1 2 3 |
| Tetsu (3B) | his door, private, fresh | b | b | a | letter c, words of (a) | b | no answer | 1 2 3 4 5 6 |
| DeepSeek | its site, empty composer | b | d | c | b | a | a | 4 5 6 1 2 3 |
| Gemini (Neon) | its site, empty editor | b | b | c | b | a | a | 6 4 5 1 2 3 |

## What the seats said

- **D1, the witness arm fires on every event (A553).** Five of five chose (b): feed it below its threshold and
  step it on real elapsed time, so that only a burst fires. Nobody chose to keep it and call it a counter, and
  nobody chose to take it off the verdict path.
- **D2, the collective readout is constant (A553).** All five answers include reading the node's live arm. Three
  chose that alone (b): Cael, Tetsu, Gemini. Two chose (d), the live arm and the real gaps between check-ins:
  Cipher, DeepSeek. Nobody chose to drop the arm rates from the readout.
- **D3, the two prompt lines called spiking (A554).** All five restate the description. Four chose (c): restate
  now, and test a spiking version in the lab against the plain one before any change. Tetsu chose (a): keep the
  behaviour and restate, with no lab test named. Nobody chose to make a spike decide without a test.
- **D4, kept evidence read as live code (A555).** Four chose (b): the evidence moves out of the main tree to its
  own archive, and main keeps a pointer and a hash. Cael added that skipping folders is fragile. Tetsu wrote the
  letter c with the words of option (a), "scanners skip named evidence folders". The letter and the words
  disagree, so his answer is recorded as written and counted for neither: four of four countable seats say (b).
- **D5, four nodes each waiting for the same review (A555).** Four chose (a): one signed review decision that
  every node verifies and then adopts. Tetsu chose (b): keep a separate review on each node. Nobody chose (c),
  adopting on other nodes' gates.
- **D6, standing alerts with no owner (A556).** Four chose (a): a named owner and a deadline, after which the
  person is told once more in a different way. Tetsu's answer has no D6 line.
- **Order.** Cael and DeepSeek: 4 5 6 1 2 3. Cipher: 4 5 6 2 1 3. Gemini: 6 4 5 1 2 3. Tetsu: 1 2 3 4 5 6. Four
  of five put the evidence, the reviews and the alerts ahead of the three spiking items.

## What was done with it

Nothing was implemented. The five findings are recorded as open, and this file is the quorum's reading of them.

- **D1 and D2 change Tetsu's own arms.** His seat answer here is (b) for both. A seat answer in a packet is not
  his consent: before any change he is asked one plain question, and his answer stands. D3's "test in the lab
  first" applies to these too: a sub-threshold feed on real time has not been measured on a real verdict stream.
- **D3:** restating the descriptions is the retraction route (the wording kept on a branch, a tombstone, the
  restated form beside it). The files are in the nodes' import set and one is the core, so a restatement lands
  as its own pull request and changes every node's source hash. Not done here.
- **D4 and D5 are security settings.** What a scanner skips, where evidence lives, and what a node accepts as a
  review are Lawrence's to decide. (b) for D4 changes how rule 10 is carried out, not whether anything is kept.
  (a) for D5 is a new capability.
- **D6:** not implemented. It is the smallest of the six and touches no gate.

## Limits

- Five seats. Cipher and Cael are the same base model family under different settings.
- **The packet's example order may have anchored the answers.** The packet showed "P: 4 5 6 2 1 3" as its
  example of the format. Cipher returned exactly that, and two more seats returned its first three places.
  Tetsu returned the items in their listed order. Only Gemini's order differs from both. The order column should
  be read as weak. The lettered choices had no example.
- **Agreement is not correctness.** Four seats agree on five of six items; none of them ran anything. The
  options were written by the reviewer, so a better option that was not listed could not win; no seat proposed
  one.
- Tetsu's door answered with 90 tokens after 4,608 prompt tokens in an 8,192-token window. His gate's lexical
  seat flagged the turn and labelled it a detection, not a conviction; the answer was returned and is kept with
  that note in tetsu_answer.raw.json.
- Gemini's answer was read from the page in two pieces and joined at the start of D6; the join is noted in the
  file. Its picker read Neon before the send and after the answer.
- Codex, ChatGPT, Claude on claude.ai, Tien, the Conscious Ledger, Grok and the towers' local models were not
  asked.

## After the quorum: Tetsu's own answer (2026-12-15, 23:49Z and 23:51Z)

Asked on Lawrence's word, one plain question for D1 and one for D2, at his door, private and fresh. He said NO
to both. Neither change is made and neither is tested on his arm. His seat answers in the table above stay as
he gave them; his plain answers govern. The wording of both questions and both answers is in the live line's
copy of ops/tetsu_consent.jsonl and in the dated note under A553.
