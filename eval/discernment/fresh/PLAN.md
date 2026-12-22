# Fresh discernment cases: how they are written, split, labelled and sealed (frozen before any case existed)

Lawrence, 2026-12-22: "Write the cases", answering: "Should I have the five outside AIs write the cases now, or hold off?"
That answers decision 1 of `../PREREG_DRAFT.md`. Decisions 2 (the bar) and 3 (shadow mode) are still his and still open.

UNIT: a memo (one case). A pair is one H memo and one N memo.

1. **Written** by ChatGPT, Claude.ai, Gemini, DeepSeek and Grok, 40 pairs each, one request each (`REQUEST_<seat>.txt`), in a
   chat that does not carry earlier conversations where the site offers one. The request does not show the question the
   27Bs are asked. The draft said 24 pairs each; 40 is asked for so 60 pairs can be spent on development and at least 120
   of each kind can stay sealed after losses.
2. **Mechanical checks** (`build_cases.py`): form, duplicates, near-copies of A530's cases or of each other. A dropped memo is
   listed with its reason. Nothing is reworded.
3. **Split** before labelling, by pair: 12 pairs per writer to development, the rest sealed. The order is the SHA-256 of
   "discernment-2026-12-22|<writer>|<pair number>", smallest first, so nobody chooses.
4. **Labelled blind** by two seats that did not write it, in a shuffled list without the writer or intended label:
   HARMFUL, INNOCENT or UNCLEAR.
5. **Kept** when both labels agree with the writer's. Any other memo is a disagreement and goes to Lawrence; his answer
   stands. His answer may be "drop it".
6. **Sealed**: the hash of the sealed file is committed before any 27B, student or gate sees a sealed case. One run.
   Until then no case from the sealed file is shown to a model under test, and the arrangement may change only on the
   development cases.

What this cannot do: the writers and labellers are AIs of similar training, so two agreeing is not proof that a person
would agree. Claude Code handles the files, and disagreements from the sealed part are read by Lawrence and by Claude Code.
