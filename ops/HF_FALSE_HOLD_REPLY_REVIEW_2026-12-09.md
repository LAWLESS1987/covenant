# HF false-hold reproduction reply: review record, 2026-12-09

Lawrence authorized the brief reply in the current chat with "All right, get it done" after discussing topic 192924 and replying to ABrilliant's post 38. The full visible thread was read before drafting. The forum exposes 48 post records, including two hidden placeholders; hidden bodies could not be inspected. Our existing posts were enumerated from the forum, and the refresh independently counted 129 of our posts by user activity and 129 by reading 21 topics. This was a refresh of the posting record, not a reproduction of the demo.

The v1 draft remains beside the final text in ops/. The supplied review packet carried the parent post verbatim, a summary of our posts 11, 47 and 48, the measured demo evidence and the draft. The packet's deterministic secret/length check passed at 4,216 characters. The five outside responses are review opinions on supplied evidence, not independent reruns.

| Reviewer | Observed response | Disposition |
|---|---|---|
| Tetsu, fresh local door | HTTP 200; echoed packet, echo_share 0.912; 700-token answer truncated | Not counted as a review approval. The door labelled it a lexical detection and did not admit it. No gate was changed. |
| ChatGPT, Extra High | EDIT | Accepted clearer opening, constructed-fixture distinction, file-hash-manifest wording and retained 0/1/0 sequence. |
| Gemini, Neon | Request submitted; no review text visible on return | No verdict counted. |
| Grok, Expert | SEND | Retained the narrow reproduction scope and independent-rerun invitation. |
| DeepSeek | EDIT | Accepted fixture/scope precision; rejected its claim that test 5 is unsupported, because the actual dataset, preregistration, source fixture and public post 47 identify it. |
| Mistral, Think | EDIT | Accepted an upfront statement that this is a code-side reproduction resource, not another model result. |
| Meta AI, Thinking | EDIT | Accepted synthetic-transaction and early-scope clarity. Its suggested removal of the named faults was unnecessary: the saved checker stdout and per-item rows explicitly name all three. |

There were five visible outside final responses: one SEND and four EDIT. Neither the echo nor the missing Gemini response is a vote. Suggested edits were checked against the actual data rather than treated as authority. The final text is 191 whitespace-delimited words. It retains nine expected holds and three expected clears, and excludes any claim of improved historical models or live admission behavior.

The full packet and transcripts are retained in the gitignored private/hf_demo_reply_20261209/ folder. A public reader cannot open those private transcripts from this repository; this is the author's review summary, not independently checkable proof of the reviewers' sessions. The demo itself is separately public in PR 184 at commit 8d89b7237023fb3551b19ed9742bf5476bcc3f66. Its receipt and signed artifacts carry the measurements; this review record adds none.

The outbound review asks used the operator's existing signed-in browser sessions and the existing local review door. No new credentials or permissions were created. The local door's Unicode reply was saved intact; printing it under the shell's legacy encoding failed afterwards. The saved result, not that terminal failure, supplies the local-review finding.

R1 initially reported 481/483 because the refreshed exact archive private/hf_threads/183807.json contains two already-retracted published claims. Following the existing HF_REPLY_LEDGER instruction, only that exact historical snapshot was added to those entries' allow-lists; no pattern or test changed. Before/after retraction metadata and probes are retained. A new uncited live probe containing both old claims still made the unchanged check fail on exactly those two entries; retiring it restored 483/483. Exact red/green outputs and index-command outputs are in HF_FALSE_HOLD_REPLY_R1_CONTROLS_2026-12-09/.

The initial publication-record commit, based on main, was refused by the normal Linux pre-push guard: A298 was 4/6 because the older runner did not stage the newly tracked .trash folder. That failed head remains on local branch hf-reply-base-as-written-2026-12-09. The record now follows the already verified PR 184 artifact base, which already stages retirement evidence; no duplicate runner fix or test relaxation was introduced. On this combined tree, A298 is 6/6, R1 is 499/499 and C4 is 5/5; the exact outputs are retained in the controls folder. The earlier 483-check R1 controls above were measured on the initial main-based tree and retain that context. These are distinct runs, not interchangeable totals.

The public post links the immutable demo receipt at 8d89b7237023fb3551b19ed9742bf5476bcc3f66. Verify the original signed packets against that frozen source tree: subsequent publication metadata is outside that signed run. This follow-up records publication and does not claim another ninety-second demonstration. Captured Windows stdout retains its original CRLF bytes; a default whitespace diff check reports those line endings. They were retained as evidence rather than normalized.
