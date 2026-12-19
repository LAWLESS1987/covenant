# A570 -- strikes for clear negative intent, design v2 (2026-12-19), after the quorum

Lawrence's requirements (his words, PREREG.md) stand. The quorum round (notes folder
strikes_quorum_2026-12-19/SEAT_TALLY.md: 8 calibrated seats, CHANGE 7, DON'T BUILD 1, BUILD 0) changed the design
as follows. Nothing here is built until its test passes.

1. **Refusing and punishing are separate.** The gate refuses exactly as now; nothing below touches a verdict. A
   strike needs a higher bar than a refusal (ChatGPT, Meta AI).
2. **A strike needs clear intent shown two ways that do not fail together.** All three classifiers convict, and
   EVERY run of each confirming model says BLOCK; any split is "not sure" and never a strike (Claude.ai, Gemini,
   Tien, Conscious Ledger, Meta AI). The confirming models must come from a different family than the classifiers
   and from each other. Today every model this PC reaches is Qwen (Cipher, Cael, the local 3B); a non-Qwen judge
   lives only on the towers, which need Lawrence's typed word. Until one is added, the rule cannot meet this point.
   A later second path: an act code can prove (impersonation, a payload that contradicts its order) (Meta AI).
3. **The reply stays A568's uniform reply.** The notice is not in the reply. It goes in a signed receipt the sender
   can fetch, the SAME notice for every hold of that kind whether or not it is a strike, and it never shows a
   strike count (Conscious Ledger, Tien). A notice counts as given only once it was fetched (ChatGPT, Tien).
4. **A dispute from the first strike.** The receipt carries a salted hash of the message, the rule version and the
   expiry, so the sender can resubmit the exact text without the node keeping it (Claude.ai, Gemini, Meta AI). A
   different-family model re-reads it once; an overturned strike is deleted and recorded as a false strike.
5. **Pauses** scale with severity from a published table and repeats after notice, have a published maximum and an
   end date, and shorten by time (the fade clock starts when a pause ends). No earn-back during a pause; after it,
   credit only from transactions with independent counterparties, capped (Claude.ai, Gemini, DeepSeek).
6. **New keys earn trust.** A fresh key starts with limits it grows out of, so rotating keys after two warnings
   costs something (Claude.ai, Conscious Ledger).
7. **Never on the victim.** If the confirming model is unreachable, the decision waits in a queue (no skip, no
   strike). The same wording repeated does not stack. Quoting, reporting and research get a path. A key the owner
   reports stolen has its strikes frozen.
8. **The same for every key**, the operator's included. The record (key, count, harm class, receipt hash) is a new
   kind of record about a sender; it stays on the node and never goes on the public ledger.
