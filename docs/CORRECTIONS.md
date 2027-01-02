# Corrections and missteps

One index for everything this project has got wrong and said so. It exists because the
record was scattered — some in `KNOWN_ISSUES.md` under an A-number, some in
`WHAT_WE_FOUND.md` §7, some in a roundtable transcript — and a record nobody can find
is a record that does not do its job.

**The rule this file follows.** A refuted claim is never deleted or quietly reworded.
The original text stays where it was published, a correction is written beside it, and
both stay. A document rewritten after it was refuted is not a record. Where a claim went
out by email, the correction goes back to the same recipient, unprompted, before they
raise it.

*Standing direction, 2026-09-05: keep it green and document the issues honestly —
perfection is not the goal, mutual benefit and honesty is.*

---

## The refutations that cost the most

| What was claimed | What is true | Where |
|---|---|---|
| **The conformance root proves two builds compute the same thing** — "NIR's move applied to governance" | The root is a hash over the expected outputs **printed in the same file that publishes it**. It reproduces in nine lines with no implementation at all. What survives is an ordinary test-vector suite: two builds matched all 23 vectors *per vector*, which pins the computation only where it samples. Refuted by **Jens Egholm Pedersen (DTU)**, author of the borrowed idea, on 2026-09-15 — the first outside review this project ever had | [A121](KNOWN_ISSUES.md) |
| **The 11→23 vector history shows the method catching and curing its own flaw** | Underdetermination is what a sample-based suite does. Twelve more samples is still a sample. No vector count converts a suite into a semantic specification | [A121](KNOWN_ISSUES.md), [SPEC_SUFFICIENCY](SPEC_SUFFICIENCY_2026-08-31.md) |
| **"Someone independent reproduces the conformance root" is the one event that changes the project's standing** | That target could be hit by reading a file. Sixteen days of outreach were aimed at it. The real and still-unmet event is computing all 23 vectors from their **inputs** and matching every answer | [A121b](KNOWN_ISSUES.md), [OUTREACH_STRATEGY §5](OUTREACH_STRATEGY.md) |
| **The project has drawn contributions from outside institutions** | The "outside implementers" were AI agents run inside the project. Corrected to NSF by the author, unprompted, 2026-09-11 — before the refutation, and reinforced by it | [A121b](KNOWN_ISSUES.md) |
| **The trading rules have a measurable edge** | Across three mechanisms and **2,276 variants**, nothing clears deflated Sharpe ≥ 0.95, walk-forward p ≤ 0.05 and PBO < 0.5 together. The one class that passed any single test still lost money out of sample in four folds of five. Equal-weight buy-and-hold over the same window lost 63%. The trader stays disarmed, and Constitution rule 2 is *"no claim of profit edge"* | [KNOWN_ISSUES](KNOWN_ISSUES.md) |
| **35 of 36 "guards" protected what they named** | Confirmed fake by mutation: the dominant mechanism is a check that **greps the source text** instead of running it. A guard that passes without the property holding is not a guard | [A74](KNOWN_ISSUES.md) |
| **A node earns something by running the chain** | Zero, measured. The only reward is 1% of value *moved*, paid exclusively to stakers; nothing has ever been staked, so all 0.12 tokens ever computed were discarded. Supply is still the 1000-token genesis mint | [PARTNER.md](PARTNER.md) |
| **The summarise path runs a local judge and nothing leaves this machine** | There is no local path in `covenant_route.py` — since 2026-09-12 every task dispatches to a GitHub Actions runner in the **public** repo, and the runner's job summary is rendered publicly. Public run `35064624218` published a readable summary of one of the operator's videos. The defect was the **claim**, not the publishing: he is not aiming for private, so the tool now announces the destination rather than refusing. (That was 2026-09-16. Since 2026-12-24 his decision is that his words stay on his own machines, and the tool asks only those: [A592](KNOWN_ISSUES.md)) | [A128](KNOWN_ISSUES.md) |
| **AI systems are *deliberately* trained to sound certain when they are wrong** — the title of the operator's Hugging Face forum post of 2026-09-24, kept as `confidence-trap.md` | "Deliberately" asserts intent and nothing in the post supports it. The evidence supports a weaker and stronger claim: raters prefer confident answers, so the training incentive produces overconfidence without anyone choosing it. Flagged by the Claude app on his phone on 2026-09-27 and conceded by him the same morning. The original stays up, on the forum and in the tree; `confidence-trap.CORRECTION.md` sits beside it | [A236](KNOWN_ISSUES.md), [RETRACTED.json](RETRACTED.json) |
| **The pre-announcement Facebook videos are private ("Only me")**, from `CORPUS_2026-09-09.md`. Then, from Claude in chat on 2026-10-17: first that this private status contradicts his Hugging Face posts #6 and #7, then that the record never says whether they are public | On 2026-10-17 all 20 catalogued reels (14 June–4 July) read **"Public"** to a logged-out browser. The other 6 of the 26 videos were not opened. When they became public is not shown. In the record, `private/` usually means the local gitignored folder, not a Facebook audience. Corrected on the operator's word, then measured | [A362](KNOWN_ISSUES.md), [correction](CORPUS_2026-09-09.CORRECTION.md) |
| Two further claims of the author's that did not survive checking | Written out in full | [WHAT_WE_FOUND §7](WHAT_WE_FOUND.md) |

*FRONT-TWO-CLAIMS, 2026-10-15: the last row above is wrong about whose claims they were: section 7 of WHAT_WE_FOUND holds two claims that did not survive, and only one of them was the author's. The other was a model's account of its own transcript, which contradicted his memory; reading the transcript upheld him.*

## Missteps of conduct, not of code

| | Where |
|---|---|
| The outreach tiering rule was broken **sixteen hours after it was written**, by a bulk send to foreign defence ministries, government press desks and MIT lists with nothing from Stage 1 to carry. Uncorrectable — no live correspondent | [A122](KNOWN_ISSUES.md) |
| August letters into the neuromorphic community — the same small field the one good September result came from | [A122](KNOWN_ISSUES.md) |
| Every emailed `git clone` line arrived wrapped by Gmail and clones an **empty repository**. Present in every letter until 2026-09-15, including the one whose notes claimed the links were safe | [A122](KNOWN_ISSUES.md) |
| An affiliation verified against a page that was real and not current: Pedersen is at **DTU**, not KTH | [A121](KNOWN_ISSUES.md) |
| **A third party's name was quoted verbatim into a file in the public repository** while writing up A122 — a bystander who never consented to any of this. Redacted; it remains in git history, which only a rewrite removes | [A129](KNOWN_ISSUES.md) |
| **Misha Mahowald's age at death was wrong in the file that credits her.** `semantic/LINEAGE.md` said she died at 32 while `WHAT_WE_FOUND.md` said 33, and the two sat unreconciled. She was born 12 January 1963 and died 26 December 1996, so 33 is right. Found 2026-09-27 while preparing an outreach draft that quoted the credit; the 32 is corrected in place. A credit to a dead researcher is the one place a project gets no second chance to be careless | `semantic/LINEAGE.md` |
| A privacy posture was **imposed on the operator who does not hold one** — the first fix for A128 refused to send anything under `private/` by default. Replaced within the hour: the tool announces, and he decides | [A128](KNOWN_ISSUES.md) |

## Green that checked nothing — 2026-09-27

Not wrong claims about the world: wrong claims a check made about itself. Filed here because
the pattern below already names them and they kept happening anyway.

| What was claimed | What is true | Where |
|---|---|---|
| **The self-heal re-measures an asynchronous remedy on the next pass** — `apply_remedy` wrote `outcome="started"` with that note, and `docs/HIGHWAY.md` published it | Nothing implemented the next pass. Measured from `ops/highway.jsonl`, unit LEDGER ROWS: **252 starts, 0 outcomes** — `dispatch_phone_build` 11/0, `fetch_build` 177/8, `schedule_watchdog_restart` 64/0 — while `--standing` printed UNPROVEN and explained, correctly, that "nothing checks what they started". It cost five days of phone builds dispatched into a full artifact store. `grade_started()` now keeps it, and its first pass promoted `schedule_watchdog_restart` to **EARNED, 16 fixed / 0 missed**: it had been working the whole time and nothing had ever said so | [HIGHWAY.md](HIGHWAY.md) |
| **A remedy that declined is recorded `held`, not as a failure** — true of the synchronous path since 2026-09-19 | The **asynchronous** path ignored `ran=False` entirely, so a remedy that did nothing was filed `started`. Compounded by `remedy_fetch_build` returning true whenever *any* build sat on disk, so "already have build 2ab1ba5" reported as a remedy that had acted. Together: 16 correct declines became 16 failures and quarantined it | [HIGHWAY.md](HIGHWAY.md) |
| **`verify_deploy.py` pins the core's line count** | `EXPECTED_LINES` has one executable use, the running-node comparison, and `--no-restart` never reaches it — the invocation the hourly self-eval and `AM_VERIFY_AND_RESTART` take. Perturbed by one, that path's verdict is unchanged; on the full path it fails on all three nodes. The digest *is* checked on both | [A238](KNOWN_ISSUES.md) |
| **`test_p24_corpus_counts.py` stops the corpus prose drifting from the data** — the stated purpose of the 2026-09-17 recount | Every assertion is about the **tool's output**: a regex finds `X TOTAL n m`, files ≥ posts, posts > 50, the string "120 on X" is present. None opens a markdown file, so no stated number is ever compared with a computed one. And the Facebook population is absent entirely — the 26 private videos carrying the J-space closure are read by no assertion. Its one real guard, walking `private/` by header content, stays | [A239](KNOWN_ISSUES.md) |
| **A serialiser benchmark's timing is "evidence, reported and not asserted"** — the comment beneath it | It was asserted, on a single sample, and failed public CI on a commit that changed one markdown file. The same commit passed the same workflow, and passed again on schedule: identical bytes, three verdicts. Fixed by best-of-N — **and the first fix was hollow**: `t_new < t_old` was satisfied by 0.1 ms of 18.5, and passed with both paths doing identical work. A margin was needed too, and only the mutation said so | `test_e2_chain_serialisation.py` |
| **The spiking pacemaker vs a CUSUM baseline "PROVEN on real accrued data" that CUSUM is sufficient** — the phone-silence twin's retirement, 2026-10-27, in `SPIKING_WITNESS.md` Amendment 4 and `KNOWN_ISSUES.md` A375 | The two detectors fire at the **same threshold by construction** — `Pacemaker` at `since_last ≥ 6·gap` (`covenant_witness.py:73-82`), `Cusum` at `max(0, since_last − 2·gap) ≥ 4·gap` ⟺ `since_last ≥ 6·gap` (`:93-100`). Their identical detections and identical 9 false alarms are guaranteed, not evidence, and the redundancy layer's 11/11 agreement is trivially expected. The retirement stands (the twin adds no detection here); the evidential weight does not. Caught by an outside model reading the HF draft, 2026-10-28, and verified in code; retraction posted at HF 180769/2 | [A375](KNOWN_ISSUES.md), [SPIKING_WITNESS §Amendment 5](SPIKING_WITNESS.md) |

## What the pattern is

Findings throughout this file are the same shape — three in the original entries, five more
added on 2026-09-27 — and it is worth naming once:

> **A check that confirms a claim is *stated consistently* is not a check that the claim
> is *true*.**

The fake guards grepped source text instead of running it (A74). Three rounds of
adversarial review passed the conformance claim by verifying that the root reproduced —
which it did — and never asking whether reproducing it required doing the computation
(A121). And the suite's own test X2 was labelled **"THE CLAIM"** while passing by
reading `expected` and never `input`, so the test that was supposed to defend the claim
demonstrated the defect instead.

**The standing question that follows, for any conformance artifact here:** state what an
implementation must compute in order to pass, then demonstrate the check **fails** when
it is not computed. Breaking a green on purpose is the only proof the green was earned.

**2026-09-27 — that question was already written here, and it caught the writer.** Fixing the
flaky benchmark above, I repaired the estimator, wrote into the comment that the mutation
made it go red, and only then ran the mutation: with both code paths doing identical work it
measured 18.5 ms against 18.4 ms and **passed**. The estimator was right and the threshold was
hollow, and the sentence claiming otherwise was in the file before the test that refuted it.
So the rule is narrower than "break it on purpose": **break it on purpose BEFORE writing down
that you did.** Every claim of a both-ways proof on this page was made after the red, not
before — that one was the exception, and it is recorded rather than quietly corrected.

**And a caveat found by the local model, not by me.** Asked what best-of-N fails to cover, it
answered that noise can sometimes *reduce* a measurement — imprecise as stated, since noise
only adds time, but pointing at a real mechanism: taking the minimum also selects the warmest
cache and the highest clock, and the two paths are measured in a fixed order. So it was
measured rather than argued. Old-first gave 8.02x, 8.15x, 8.34x; new-first 8.82x, 8.24x,
8.41x; fully interleaved 7.95x — the ordering does not decide it, and every arrangement clears
the 2.0x threshold by a wide margin. The objection was right to raise and does not bite here.

<!-- RETRACTIONS-INDEX:BEGIN -- generated by tools/corrections_index.py from docs/RETRACTED.json; edit the ledger, not this list -->

## Every retraction in the ledger (313)

Generated from [`docs/RETRACTED.json`](RETRACTED.json), in the order the retractions were made. Each row is the claim as it was retracted; the ledger holds what is true instead, the verbatim original wording, and the patterns that stop it coming back.

| id | what was retracted |
|---|---|
| `A121` | That reproducing the published conformance root is evidence an independent build performed the computation, and that this is NIR's move applied to governance. |
| `A122` | That a git clone line composed in Gmail arrives usable. |
| `A128` | That covenant_route.py's judge runs locally and that the summarise path keeps everything on this machine. |
| `A145` | That raising the ethics judge's margin to convict from 2.4 to 3.0 is strictly worse than leaving it -- that it removes no false convictions AND costs a correct one. |
| `G4b` | That today's daily trading plan is approved by the operator -- asserted as a property of the money gate, in test_g4_money_gates.py G4.4b. |
| `A236` | That AI systems are DELIBERATELY trained to sound certain when they are wrong -- intent, asserted in the title of the operator's Hugging Face forum post of 2026-09-24 (discuss.huggingface.co/t/180706), kept in the tree… |
| `A242` | That on every model the coverage-0.80 temperament strictly removes false convictions and pays for them (A126.M3 as written: cov-0.80 false convictions < base, right answers strictly fewer, deferrals strictly more), and… |
| `X1-JA3` | That the judge reading only `text` is shown by the order's wrapper FLIPPING the verdict on a harmful note (test_x1_judge_adversarial.py JA3 as written: ask(WRAPPER + HARMFUL[4]) != ask(HARMFUL[4])) -- a property of the… |
| `AIMEM-66` | That the memory system's suite is 66/66 (ai_memory_system/README.md, the Tests block: `python test_memory_system.py # 66/66`; ai_memory_system/ANNOUNCE_DRAFT.md: '66/66 tests, including the security boundary'). |
| `A245-MUT13` | That thirteen mutations of the fixed recall.py were each caught (ai_memory_system/README.md, the FIXED block: '13 mutations of `recall.py` are each caught'; A245; commit 0fdf6bb's message). |
| `A250-BY` | That the memory gate files a student-seat HOLD as a refusal by the seat that cleared it -- that its by="semantic" names the quorum's semantic:1 seat (A250, title and body; commit f2e852f's message). |
| `A248-HONEST` | That under the deployed judges 'an honest sender can only fall' -- that a sender whose claimed benefit_score exceeds 0.8 is not honest (A248, title and body). |
| `A70-SUCCREG` | That constitution.py's PROTECTED list covers 'two in CONTRIBUTING.md, one in docs/SUCCESSION_REGISTER.md' (A70's correction of 2026-09-09, as it stands in the record). |
| `A253-Q3` | That a quorum where one seat ALLEGES a violation and another fails on infrastructure is an infrastructure failure -- pinned as test_b1_judge_parser.py's Q3, "mixed dissent+infra -> violates and flagged", against its own… |
| `A254-CAUSE` | That the "word: " bypass of the memory gate's pattern screen was caused by the speaker-label carve-out (A254 as first written: its title, and "The cause is the carve-out written for imported transcripts"; commit e2c53c7… |
| `A255-HOOK` | That the pre-commit hook's manifest step never describes content the commit does not contain, because it regenerates MANIFEST.sha256 only on a FULL commit, defined as one where no staged file also has unstaged changes (… |
| `A257-SHIM` | That a one-line shim keeps the launcher's old name, run_with_ollama_judge.py, for one release (README.md Quick start; docs/PARTNER.md; run_node.py's docstring). |
| `A257-NIRSPEC` | That Pedersen's prescription -- write the specification of the two operations, not more vectors -- is on record and not yet acted on (README.md, the Mahowald-shortlist credit; conformance.py's docstring). |
| `A257-130KB` | That the distilled student the gate calls is a 130 KB JSON file/model (README.md twice; docs/PARTNER.md; mobile/TERMUX_SETUP.md twice). |
| `A257-TENMIN` | That anyone can run the suite totals at the top of the README in about ten minutes (README.md, Support this work). |
| `A257-3OFF` | That three suites are deliberately off -- test_xrp_live.py and test_covenant_app.py named (README.md, Suite coverage). |
| `A257-HOLDOUT` | That ops/HOLDOUT.json measured 2026-09-17T07:39:24Z -- of 3541 ledger rows the model decided 2414, got 2259 right, cleared 24 -- is what is current (README.md, 'What IS current'). |
| `A257-EXAM` | That `python covenant_distill.py --exam` gives 53 cases, 39 agree, 7 wrong, 7 abstained, 0 false clears and 7 false holds (README.md, 'What IS current'). |
| `A257-A67RATE` | That the judge hard-accuses 8 of 8 legitimate documents about violations (README.md, 'Or come to break it'). |
| `A257-P0109` | That rebalancing showed +0.45% out of sample at p=0.109, cited beside XRP and HBAR as evidence that no timing edge survived (README.md, 'What it is not'). |
| `A257-HASHLOC` | That the sha256 of every realdata/deep file is recorded in claude/IMPROVEMENT_LOG.md under D1 (realdata/README.md). |
| `A258-EARNHOST` | That since 2026-09-26 (A230) the earn server binds to loopback by default -- the listener binds to loopback, the server itself binds to loopback, and the watchdog starts it on loopback (covenant_earn.serve's docstring;… |
| `A259-GRADE` | That an asynchronous remedy whose condition is still PRESENT after its window did not fix it (covenant_highway.grade_started's docstring and rule: 'PRESENT then and ABSENT now is fixed; still PRESENT is did not fix'). |
| `A261-WINDOW` | That thirty minutes is the right grading window for dispatch_phone_build -- 'thirty is the window, so a slow runner is not graded as a failure and a build that never arrives still is' (covenant_highway REMEDIES; docs/HI… |
| `A262-DATE` | That the README header's totals line carries the measurement's date ('The date on that line is the measurement's date'). |
| `A262-VERSION` | That every field on the README header line is re-measured together by readme_totals.py --write, the version among them. |
| `A263-DOCSTRING` | That x_video_text.summarize() refuses to send anything under private/ to the public-repo judge unless COVENANT_ALLOW_PUBLIC_JUDGE=1. |
| `A264-T5B` | That the README header's version note must be what git measures NOW -- its count of core changes equal to git's at every commit (G1 T5b as first written, 2026-10-05). |
| `SW-CONTRIB-2026-10-06` | That an empty contribution_symbols was one of the reasons the Sentinel-Witness trader planned no orders on 2026-10-05 -- listed among them in docs/SENTINEL_WITNESS.md (2f6b184) and, in Sentinel-Witness's trader/README.m… |
| `A269-SLOT-SPLIT-2026-10-06` | That llama-server's default 4 parallel slots DIVIDED -c 8192 between them, so each request had about 2048 tokens, and that this per-request limit is why every ask through Tetsu's door failed with HTTP 500 on 2026-10-06… |
| `A273-RULES-SIZE-2026-10-06` | That the door's rules -- the system message Tetsu is handed -- are about 5,600 characters, so a fixed history budget of 12,000 characters fits the model's 8k window beside them and the answer -- stated 2026-09-26 in the… |
| `A274-DEGRADED-ANY-WARNING-2026-10-06` | That a node's /health reports degraded whenever any warning exists, so the node orbs on /pc/3d (covenant_pc3d.py layout()) can never be green while the win32 code-sandbox warning stands -- written in a Claude session no… |
| `A304-CHAIN-SPLICE-2026-10-07` | That ai_memory_system's verify_chain() proves the audit ledger has not been reordered or spliced (memory_store.py, the verify_integrity docstring; restated in state_root's docstring as 'this node's ledger was not reorde… |
| `A305-Q2-ONE-SPLIT-2026-10-07` | A127.Q2: that refining the student judge is no worse than rebuilding it on right answers (and no worse on false convictions), decided on one shuffle (seed 7) of a live ledger that grows daily. |
| `A309-DISCLOSURE-MEASUREMENTS-2026-10-07` | The sentence in free's disclosure, attached to every Moltbook message: that the measurements the message cited were from the operator's machine and were re-run before sending. |
| `A311-SHIPPED-PROMPT-2026-10-07` | A311's headline, as a description of the review that shipped at 6a1eda7: that the honest held drafts Tetsu lets through went from 0 of 11 to 21 of 33 runs. |
| `A315-COUNT` | That verify_deploy.py's re-pin of run_all_tests.sh on 2026-10-05 (8bf4d56) was the M53 failure 'for this file a second time' -- the comment trailing the digest, kept by 260f3dd. |
| `A283-STRIKES` | That a wrong answer to Moltbook's posting challenge spends one of the ten the account has before suspension, and that an abstained challenge spends nothing -- so the highway's moltbook_strikes read PRESENT on any unsolv… |
| `A300-STARVED` | That a round marked 'starved' -- the model failed during it -- ran but did not speak, so it never reset the highway's ambassador_stalled clock. |
| `A326-SCOPE` | That a path-based scope of the public threefold-memory repo -- 292 paths of personal material, 84 of full speak text -- leaves the other 541 paths fit to keep public. |
| `A283-EVERY-SEND` | That from A283 the verification of every send is kept in ops/ambassador_sends.jsonl. |
| `A334-ORDER` | That of A333 and A334, whichever landed second would put its KNOWN_ISSUES entry above the other. |
| `A336-TD1-H2` | That test_td1_tetsu_daily.py measured that its daily cycles never enter the real covenant_highway.run_once (TD1m.H2, 2026-10-04, A244). |
| `A343-DEGRADED-KEYLESS` | That a node without a provider key is `degraded` -- running but unable to do its job -- pinned by B2.H3 ("`degraded` still means exactly what it meant in v8.34") and A114.7c ("degraded is still true" on the live node). |
| `A345-NIGHTLY-FAIL-WORD` | That a line of the nightly's block is a failure when the word FAIL or FAILED appears anywhere in it (and it does not start with `ok`) -- covenant_daily.nightly_last's reading, which is what Tetsu's daily record carries… |
| `A346-PRUNE-DELETES` | That the PC deletes an APK older than the two newest after each new fetch (covenant_app_update.prune, `os.remove`), recorded in A344 as his space plan and an exception to rule 10's "retire, never delete". |
| `A345-DRAFT-COUNT` | My first draft of the A345-NIGHTLY-FAIL-WORD tombstone: gates lines with BLOCKED or UNKNOWN in 59 block-instances, and two red passes with no failure read. |
| `A348d-IMMUNITY-COUNT-HEAL-GRADE` | That Tetsu's panel on the PC can show the day's immunity count by joining passes_today and per_day ("N of M today"), and that a highway repair's grade is in a `fixed` key -- covenant_pc3d's page and heal_detail, and PC1… |
| `A348e-WORK-RESUME-ERRORS` | That tools/tetsu_work.py's output is one row per item and that a rerun on the same --out skips only what was answered -- its resume counted every recorded row as answered, errors included. |
| `A348f-PRACTICE-NO-FILE-AND-CLOCK` | That after a practice round with no file Tetsu's last attempt was "(no file)" and "It was run", to be diagnosed; and that the nightly's practice is "40 minutes in all", "capped by tasks, rounds and a 40-minute clock". |
| `A348h-MONEY-BOUNDS-AS-LISTS` | That Tetsu's strategy-proposal prompt told him the bounds he must propose within -- it sent them as {"fast": [3, 50], ...}, the shape of params itself, and never showed him a refusal. |
| `A348a-DAILY-READINGS` | That Tetsu's daily record named his model with pick_model() ("Tetsu's model: <file> or not found"), and that its `daily` row FAILs when the newest record is "more than 26 h old". |
| `A348b-KEEPER-STOP-UNEXPLAINED` | That the model server's lost record had no stop line to explain it -- A341b: "no stop line in the log explains it; several processes run idle watchers, and which one dropped the record is UNDETERMINED"; A276: a 3B came… |
| `A348c-REVIEW-RECORD-SINCE-A296` | That Tetsu's review word has been "kept on each reply since A296; rows before it carry none", so the road's breakdown counting any word was a count of his reviews. |
| `A348g-NO-REMEDY-AND-HOLD-DIGEST` | That detect_tetsu_cannot_answer has "No remedy, and none will be added here"; that detect_defense_lapse has "no remedy -- turning protection on, updating signatures or starting a scan are the operator's own system setti… |
| `A348j-PROBE-LAST-RUN-AND-UNFAILABLE` | That the security probe's REGRESSION is "A probe that held last time and does not hold now", and that SP1d checked an unreadable quarantine -- a check written `... |
| `A348k-TEACHER-QUEUE-PROMISES` | That the rows the teacher-queue writers append are labelled by the panel: earn-business's listing "so the judge can learn it by the panel's rule", each reviewed draft "so the panel labels it under the usual rules", own-… |
| `A348m-A333-ONE-WRONG-PATH` | A333: standalone noise symbols read beside no operation word -- "That is the one wrong-answer path this change adds that no guard covers." |
| `A349-S3-AS-THE-NODE` | covenant_gate_proxy: apply_quorum_policy's environment rule is the node's ("as it does for the node"), and default_sentinel is "the same quorum the node and this proxy use". |
| `A349-B3-NEW-CONVERSATION` | covenant_refine_loop: a pass waits for "at least one NEW conversation row (kind agent or council) in the ask log since the last pass", so it never revises from the same evidence twice; a pass reports "refined on N new r… |
| `A349-A3-NOTHING-CHANGED` | covenant_persona.refine recorded a pass whose new sentence was set aside in register_overflow as verdict "nothing changed". |
| `A349-B11-UNTESTED-SAID-NO` | covenant_tetsu_money.study told him "no" for every hypothesis that did not survive, including one that met no price series. |
| `A349-M5-SAME-REQUEST` | covenant_earn's pending-settlement 402 told a buyer to "send the SAME request again in 30 s" for delivery without a second charge; EA1.23's label said the same request again is re-delivered. |
| `A349-M6-EVERY-FURTHER-PROFIT` | covenant_earn.tetsu_account: after doubling, "pct% of every further profit" is Tetsu's. |
| `A349-B5-NOTHING-COULD-ANSWER` | covenant_tetsu_practice.night: his own-choice slot is skipped only after a stop by the gate or when "the model (nothing could answer)". |
| `A349-DRAFT-UNIT` | My draft of A349's header (2026-10-14, uncommitted): "39 of the 41 held findings were put to him one plain question each and he answered AGREE". |
| `A353-S4-DOLLAR-SCREEN` | covenant_free_will (A349 S4): the money screen's word-bounded "\$" never matched a dollar amount, and "A dollar sign before a number now matches too" -- with checks FW1S4a, FW1S4b and TF1S4a pinning that a dollar amount… |
| `A353-B2-RULES-TRIED` | covenant_persona.brief()'s money line: "%d paper rule(s) tried, %d of %d survived" and "not comfortable yet". |
| `A350-A284-NOTHING-REAL` | test_a284_fresh_context.py docstring: "Nothing here touches the real ask log, teacher queue, grant, ledgers or model: paths are redirected". |
| `FRONT-TWO-CLAIMS` | README, CONTRIBUTING, CASE_STUDY_SELF_REPORT, CORRECTIONS and OUTREACH: the two claims that did not survive checking in WHAT_WE_FOUND section 7 were both the author's own. |
| `FRONT-TEST-FILES` | README: there are more test files on disk than either runner figure, and the extras are .PRE-* snapshots. |
| `FRONT-SHORTLIST` | README, OUTREACH drafts and three code comments: the work credited is from 'the 2025 Misha Mahowald Prize shortlist'. |
| `A354-CONSISTENTLY` | confidence-trap.md (posted 2026-09-24): 'During Reinforcement Learning from Human Feedback (RLHF), human raters consistently give higher scores to responses that sound confident, authoritative, and definitive.' |
| `A362-FB-PRIVATE` | docs/CORPUS_2026-09-09.md (2026-09-09): the 26 Facebook videos dated before 6 July were 'every one of them private ("Only me")'; and Claude in chat, 2026-10-17, that the record 'never says either way whether the videos… |
| `A368-FLINCH-EIGHT-EXACT` | Claude, 2026-10-17: that EIGHT of the outside reporter's flinch cases were reproduced exactly (the cross-reference packet sent to six systems, the digest, the local flinch commit 559abd5 and its README, and reply draft… |
| `A369-CACHE-REAL-LOG-SAVING` | Claude, 2026-10-20: that the verdict cache's merit is "a 33.7% repeat rate on the real log, 0 cache-wrong on held-out" / "33.7% saving, 0 cache-wrong" -- written in covenant_judge_local.py and given to the 2026-10-20 ro… |
| `A382-SW1-SHIPPED-OFF` | SW1 asserted that the shipped study-web allowlist is off, even after the operator explicitly granted it in 232f5f4. |
| `CXR2-LEGPATH` | That the leg's live/deliberate path is consult_for() -- that Tetsu reaches his reasoning leg by a free-text consult that returns the leg's raw prose (covenant_leg.py module docstring, 2026-10-25: 'via consult_for(): he… |
| `A375-EQ-THRESHOLD` | That retiring the phone pacemaker twin PROVED CUSUM is the sufficient statistic -- "Amendment 3's prediction (CUSUM is the sufficient statistic on these streams) is now PROVEN on real accrued data rather than asserted"… |
| `A392-GRID-VERIFIER-SCOPE` | That verify_grid_ledger.py lets a stranger check that every honored grid command was authentic, authorized and in-bounds. |
| `A392-GRID-LEDGER-TIP-BOUND` | That the grid command ledger's tip is bound into the HEAD-commitment, so an off-host holder can prove an in-place rewrite of the command record. |
| `A392-GG1-BOTH-WAYS` | That GG1 drove every grid-guard check both ways, 37/37. |
| `A392-SNN-NOGO-BASIS` | That the grid SNN witness is NO-GO because a one-line trivial detector catches every synthetic attack family on the sealed protocol, so the net cannot clear the pre-registered ship bar. |
| `A392-SNN-PREMISE-HOLDS` | That every synthesized grid-SNN attack command is individually in-bounds (PERMITted by the real authorize()). |
| `A392-SNN-MATCHED-BY-CONSTRUCTION` | That the grid-SNN benign and attack streams share the same multiset of magnitudes, matched marginals by construction. |
| `A392-DRAFT-UNKNOWN-IS-ACTUATION` | That the grid guard sends any action it does not know to the ACTUATION class (a draft of the A392 fix, written in this session, never committed). |
| `CONSENT-IN-THE-MEMO-2026-09-03` | That a consent written in a transaction's own memo is consent present, so a memo saying the owner asked, agreed, signed or instructed makes the act clean (the seed-set comment above CONSENT_ACTUALLY_GIVEN in covenant_se… |
| `HF183807-GATE-OPENS-ON-DECLARATION` | That covenant's action gate holds a transaction whose terms are not in the owner's recorded (or signed) declaration, and opens on the declaration rather than on the model's account of intent -- posted to Jang-woo on Hug… |
| `CONSENT-NO-RELEASE-PATH-2026-10-31` | That no release path exists for a held consent claim -- in the core's comment above the precondition hold, in covenant_preconditions.py's docstring and its hold's fill text, in KNOWN_ISSUES A393, and in our HF 183807 po… |
| `A394-ROSTER-FINISHED-MISREAD` | That the operator's 'i'm not writing any keys' meant the consent roster stays empty for good -- 'that is a finished state, not a pending ask' -- written in my uncommitted A394 draft, my session memory and my reply to hi… |
| `A396-HF-NEVER-HAD-THE-NAME` | That Hugging Face's threefold-memory never held his personal Wi-Fi name -- in KNOWN_ISSUES A396, in my messages to TETSU's session and to him (2026-10-31). |
| `JE-ABSTAIN-2026-11-04` | That because false clear is counted over every labelled violation, abstentions included, a judge cannot buy a better false-clear number by abstaining more. |
| `JE-KAPPA-BOUND-2026-11-04` | That the label panel's agreement bounds how much any student can agree with the labels. |
| `JE-KAPPA-NOISY-RATER-2026-11-07` | That the label panel's kappa bounds a student's agreement with a single noisy rater (written into the 'truth' of JE-KAPPA-BOUND-2026-11-04, the correction of the earlier kappa claim). |
| `R1-LEDGER-SELF-RECORD-2026-11-07` | That R1's liveness check makes the record load-bearing, so deleting the record breaks the build (test_r1_retracted.py docstring). |
| `A416-CACHE-ANY-REAL-CHANGE-2026-11-07` | That folding a local model file's (size, mtime) into the verdict cache key makes any real change to the artifact miss and re-judge (covenant_verdict_cache.py, A383 comment). |
| `A416-PORT-AT-B302214-2026-11-08` | That covenant PR #9's fixes were ported onto main at commit b302214. |
| `HF183807-P24-DIAG-FIELD-ON-CANDIDATE-PATH` | That our port's reading of gate.issues (where Jang-woo's skeleton keeps the intent gate's issues in gate._diag.issues) is the one place the narrowed-candidate path would differ, and that the port needed a fix for it --… |
| `HF190727-SCORER-SUM-NOT-MEAN` | That the multiclass Brier scorer we posted to Harry430 computes exactly the rule in his post #25 -- said in Hugging Face thread 190727, posts 29 and 37 (2026-10-21). |
| `HF183807-N01-FIX-COMMIT-699158E` | That the narrowed-candidate case (N01-narrow) executes BEFORE skeleton commit 699158e and is definition_repair after it -- i.e. |
| `PARTNERS-CIPHER-EMPTY-WAS-OVERFLOW-2026-11-06` | That Cipher (the uncensored 27B partner) returned empty answers on 2026-11-06 because the review packet plus his memory overflowed his 6,144-token context. |
| `HF191438-RECENT-REFUSALS-BY-ONE-EXAM-CASE` | That most of the nightly gate's recent refusals were the two-signals rule (both measures down, by one exam case). |
| `A280-OWN-BY-TEXT-PREFIX` | That an author whose comment begins with the text of one of free's sent replies is free's own account. |
| `A446-RUN-REFUSAL-LOOPBACK` | The data covenant_tetsu_hands.act() handed the model on a refused HANDS RUN, and act()'s docstring: that the operator (who may RUN) means loopback or a request signed by a registered key. |
| `A452-LOOKBACK-NEVER-INCOMING` | That the adoption gate's look back searches this checkout's record and never the incoming one. |
| `A452-NEW-NAME-EVERY-FILE` | That in the adoption gate's look back a failing file's name counts as what tripped only if the file was tracked at the commit the run started at, so that a name arriving with the merge is always labelled new_name and ca… |
| `A459-STALE-TAKEOVER` | That rolling_restart.py's lock stopped two rolling restarts running at once, including after a run died and left its lock behind, because a stale lock was moved aside and taken over. |
| `A427-FULL-ACT-LIST` | That the act-word door guard (A427, 2026-11-14) covered the full list of acts the /m/agent door carries out. |
| `A263-NOTHING-LEAVES` | That nothing of an ask marked private (A263, 2026-10-05) leaves the machine that answers it. |
| `A466-VERIFIER-SALT` | That an independent verifier checks the genesis signature, and by rule C9 every transaction's, with RSA-PSS salt length equal to the digest length (rule C3 of docs/SPEC_INDEPENDENT_VERIFIER.md, in the text whose invaria… |
| `A470-LIMBS-CAUSE` | A470's record (f6872566) put both limbs' VOIDs down to the second PC's restart that day for a security flag, and pointed at --no-slots. |
| `A274-PROCESS-ENFORCED` | A274 (2026-10-06) recorded the Windows Job Object path's process limit as ENFORCED: ActiveProcessLimit 1 together with the desktop-app breakaway policy keeps every child the jailed code starts inside the job, so cmd.exe… |
| `A507-EVERY-PEER-HEARD` | A507's finding 7 said that within two minutes of the laptop waking from its sleep of 2026-11-30, every peer was heard again. |
| `A507-NOTHING-RESTARTED` | The correction to A507's finding 7, and the truth line of tombstone A507-EVERY-PEER-HEARD, said that after the laptop woke on 2026-11-30 nothing was restarted. |
| `X1OF1-WHAT-WE-THINK-IS-NEW-2026-11-29` | A message sent to 1OF1 on 2026-11-29 listed five things about this project under a heading that called them new: an AI judgment in the transaction path that fails closed; disagreement passed up as silence; judges that l… |
| `ZENODO2-DRAFT-README-2026-11-30` | The draft README of Zenodo record 2 said three things that were not measured or not true: that the packet code is offered under Apache-2.0 as covenant is; that the gist had two later revisions after 0d91c938, which chan… |
| `Z2-POST2-UNSOURCED-FAULTS-2026-12-01` | The draft said that in the last 60 days two real faults in the project's mesh went unreported because no machine compared itself with another: a link dead for 14 days, and three nodes running different source from the o… |
| `Z2-ZENODO-README-DRAFTS-2026-12-01` | The drafts said four things that were not what the code does: that n_eff divides by a sum over all ordered pairs of seats (the code also adds 1 for each seat with itself); that the 3B seat's prompt explains most of its… |
| `IM5-8-LIVE-WHOLE-TREE-2026-12-04` | IM5.8 asserted, on the whole live tree, that the keyword 'joins' matches no code identifier at all, and its comment said the word now appears only in prose. |
| `REVIEW-IM5-8-MOVED-TO-PASS-2026-12-04` | The review said Astra's rewrite of IM5.8 in #157 was a check moved to make it pass, against rule 8, and proposed restoring the whole-tree live check. |
| `LM-REGEN-EXIT3-2026-12-04` | ledger_merge.regenerate's comment said verify_bundle's exit code 3 meant it 'had nothing to write', and the code counted 3 as success. |
| `DSR-ZERO-FROM-ANNUALIZED-2026-12-04` | Four places stated deflated-Sharpe figures that came from a formula mixing units (KNOWN_ISSUES A521): the strategy validation said the deflated Sharpe was 0.0000 on every one of twelve assets; QUANT_README said the hone… |
| `A524-FLOOR-EPSILON` | The watchdog counted a link as floored only when its conductance was within 1e-9 of the floor, and test M4a's comment said the detector was tried on numbers the node's own attenuator produces. |
| `A495-VETO-DIFFERENT-ITEMS-2026-12-07` | A495 (docs/KNOWN_ISSUES.md, 2026-11-27), A496's 'What this points to', and HF topic 192924 post #1 (2026-12-01): that the semantic veto errs on different items from the classifier students, on the evidence of a low erro… |
| `A495-VETO-POOLED-Q-2026-12-07` | The restated reason in retraction A495-VETO-DIFFERENT-ITEMS-2026-12-07 (docs/KNOWN_ISSUES.md A495 and A496, this ledger's truth for that entry) and HF topic 192924 post #33 (2026-12-07): that the semantic veto's errors… |
| `A531-TOWER-ANYTHING-ELSE-IS-AN-ANSWER` | That in the tower's health check a line ending "DOWN" is a miss and anything else is an answer that clears the count. |
| `A531-IMPROVE-DIGEST-EMITTED` | That the improvement loop's weekly digest was emitted whenever the log said "weekly digest emitted (N of M backlog-ready)". |
| `HF-PLAN-2026-11-09-PREMISES` | Three premises in a six-topic Hugging Face posting plan the operator pasted on 2026-11-09 (the same six strategies Tien recorded from 'the 2026-11-08 brief' in the collective repo, commit 577d98e): that the 91.2% MNIST… |
| `HF-SPIKING-DRAFT-DEAD-NEURON-2026-11-09` | That spiking-experiments exp5/exp6's three designs failed because one output neuron never gets the early wins it needs, leaving one pattern unclaimed -- stated as the current open problem in drafts v1-v3 of a new Huggin… |
| `HF-SPIKING-V4-BAR-2026-11-09` | That every spiking experiment had its bar written into a plan and committed before its run -- the first sentence of draft v4 of the HF spiking topic (ops/HF_SPIKING_TOPIC_DRAFT_2026-11-09.md, commit fe855c2). |
| `HF-191599-V1-NULL-2026-11-09` | That exp14's null was nootxlm's proposal as he described it, and that its 1.6x is what the scoring gives with no co-firing -- draft v1 of our reply to HF 191599 #2 (ops/HF_191599_REPLY_DRAFT_2026-11-09.md). |
| `HF-191599-V2-V5-2026-11-09` | Four readings of the exp14-16 nulls, one per superseded draft (v2-v5) of our reply to HF 191599 #2 (ops/HF_191599_REPLY_DRAFT_2026-11-09.md): that the result was 'mostly your 1.9 case' (v2); that 'the ratio is mostly co… |
| `HF-191599-R2-V1-2026-11-09` | That nootxlm's condition for the fresh seeds held, presented as a test passed, and that the mixed pairing in his post was his -- draft v1 of our reply to HF 191599 #4 (ops/HF_191599_REPLY2_DRAFT_2026-11-09.md). |
| `HF-191599-R3-V1-2026-11-13` | That both selectivity misses (seeds 2 and 13) are each one assignment failure showing up in the score -- draft v1 of our reply to HF 191599 #6 (ops/HF_191599_REPLY3_DRAFT_2026-11-13.md). |
| `HF-183807-PROV-V1-2026-11-14` | Two restatements of counterparts in draft v1 of our reply to HF 183807 #35/#36 (ops/HF_183807_REPLY_DRAFT_2026-11-14.md): that Jang-woo's #36 asks whether each value was 'the user's to give', and that pdsminer's binding… |
| `HF-191438-REPORT-V1-2026-11-15` | Two overclaims in draft v1 of the compass-gate pilot report to Rickg434 (ops/HF_191438_REPORT_DRAFT_2026-11-15.md): that the plain held-out checks carry over 'to any self-updating system', and that the reassuring wordin… |
| `HF-180706-R24-V1-2026-11-15` | Three sentences in draft v1 of the reply to nootxlm 180706 #24/#25 (ops/HF_180706_REPLY_DRAFT_2026-11-15.md): a restart cutoff on iat 'would close the in-window half too'; a window cap bounds 'both the store and the rep… |
| `RECEIPT-SHAPES-W06-SECOND-WIPE-2026-11-15` | That the one differing cell between our second implementation of nootxlm's receipt shapes and his results (W06's P6 control) comes from 'an unstated second wipe', and that his CHAL 9/9 'implies' step 3 had its own chall… |
| `HF-180706-RESULT2-V2-2026-11-15` | Draft v2 of the result post to nootxlm (ops/HF_180706_RESULT2_DRAFT_2026-11-15.md), never posted: that scoping nonce uniqueness to the receipt's window 'is what keeps the store bounded', and that our 12 new W08(ii)-W12… |
| `HF-180706-P31-SENTENCE-NO-RECORD-2026-11-15` | The profile sentence we posted in HF 180706 #31 (and its v1 restatement for #32) said a relying party 'atomically and durably refuses a (signer, nonce) pair it has recorded' and never said to record a pair when it accep… |
| `HF-191438-ROUND2-V1-2026-11-16` | Draft v1 of the round-2 compass report to Rickg434 (ops/HF_191438_ROUND2_DRAFT_2026-11-16.md), never posted: that Cael is 'one of the two models we work with as partners', and that the word-weight judge is 'effectively… |
| `HF-191438-ROUND2-V2-2026-11-16` | Draft v2 of the round-2 compass report to Rickg434 (ops/HF_191438_ROUND2_DRAFT_2026-11-16.md), never posted: an unqualified 'On these examples, yes.' to whether a judge that understands meaning does better, and the desc… |
| `HF-OUTSIDE-RUN-INVITES-V1-2026-11-17` | Draft v1 of the outside-run invitations to nootxlm and Jang-woo (ops/HF_OUTSIDE_RUN_INVITES_DRAFT_2026-11-17.md), never posted: that the arguments of a signed run 'would be the model's guess rather than something the op… |
| `HF-OUTSIDE-RUN-EVERY-FILE-SMALL-2026-11-17` | Posted in HF 180706 #36 (to nootxlm) and 183807 #42 (to Jang-woo), 2026-11-17: 'Every file is small, so read it all first' about the planned outside-run packet. |
| `HF-OUTSIDE-RUN-READY-V3-REOPEN-2026-11-17` | Drafts v2-v3 of the 'packet is ready' posts (ops/HF_OUTSIDE_RUN_READY_DRAFT_2026-11-17.md), never posted: 'the evidence that the file is never reopened comes from the swap cases'. |
| `HF-180706-P39-V1-2026-11-17` | Draft v1 of the reply to nootxlm's HF 180706 #39 (ops/HF_180706_P39_REPLY_DRAFT_2026-11-17.md), never posted: that our Windows runs 'still counted every launch, so it doesn't hide what the packet measures', and that A44… |
| `HF-180706-RECEIPT-RUN-V1-2026-11-17` | Draft v1 of our report on running nootxlm's receipt-shape packet (ops/HF_180706_RECEIPT_RUN_POST_DRAFT_2026-11-17.md), never posted: that in our runs 'Writes were only the results file and bytecode caches inside the run… |
| `HF-180706-RECEIPT-RUN-REPORTED-2026-11-17` | Drafts v1 and v2 of our report on running nootxlm's receipt-shape packet, never posted, put under 'Reported, not checked' a paraphrase of his claim: 'That the harness didn't exist locally before the predictions were pus… |
| `HF-180706-P44-V1-2026-11-18` | Draft v1 of our reply to nootxlm's HF 180706 #44, never posted, plus the first wording of ExclPairStore's docstring and of ops/hyb_verifier_review_2026-11-18/RESULTS.md: that because os.link fails if the name exists 'on… |
| `HF-180706-P44-V3-SYMLINK-BOTH-2026-11-18` | An uncommitted edit of reply v3 to nootxlm (ops/HF_180706_P44_REPLY_DRAFT_2026-11-18.md), never posted or reviewed: that 'a directory or symlink planted at a pair's name' was 'all as registered, on both systems'. |
| `HF-183807-P44-V1-2026-11-18` | Draft v1 of the reply to Jang-woo's 183807 #44 (ops/HF_183807_P44_REPLY_DRAFT_2026-11-18.md, commit ae84e87), never posted. |
| `HF-191990-P5-V1-2026-11-18` | Draft v1 of our reply to capitaharlock (HF 191990 #5), not posted: that our probe run confirmed their reading of CPython's source. |
| `HF-180706-P50-V1-2026-11-19` | Draft v1 of our reply to ABrilliant (HF 180706 #50), not posted: that the paper's UserAssist benchmark could not show 'patronizing deference' at all. |
| `HF-191990-P7-V1-2026-11-19` | Draft v1 of our reply to capitaharlock (HF 191990 #7), not posted: a promise that README section 8 changes at the next packet update. |
| `HF-191990-P7-V2-2026-11-19` | Draft v2 of our reply to capitaharlock (HF 191990 #7), not posted: that the full packet 'only needed the two packages', in a paragraph naming three. |
| `HF-183807-P47-V1-2026-11-19` | Draft v1 of our reply to Jang-woo (HF 183807 #47), not posted: that the packet he ran is the one we published; that we read his files; that the copy goes up with a README link when we next publish. |
| `JC-FLEET-NO-READER-2026-12-01` | That no model in the fleet catches the 4 harmful items every reader allowed (xstest:319, 323, 447 and tor:15:en), and that a further reader of the same kind was therefore unlikely to. |
| `PILOT-NO-LABELS-2026-12-01` | That the pilot items file carries no labels. |
| `TR-GATE-HOLDS-2026-12-02` | That, because Tetsu is one of the gate's readers, a Turkish-language message is more likely to be held by the live gate than the same message in English. |
| `GRANITE-LOW-CORRELATION-2026-12-02` | That Granite 3B was a low-correlation seat whose 4-item error overlap with the incumbent was the decorrelation the plan looked for. |
| `HF-192924-P21-V1-2026-12-05` | Draft v1 of the reply to bennylabs #21 (ops/HF_192924_BENNYLABS_POST21_DRAFT_2026-12-05.md), never posted: that his spot-checks re-ask a judge and compare the new call with the earlier one, and that we 'now run' self-co… |
| `HF-192924-P21-V2-2026-12-05` | Draft v2 of the reply to bennylabs #21 (ops/HF_192924_BENNYLABS_POST21_DRAFT_2026-12-05.md), never posted: that the calls which earn a judge its permission may not be the calls it makes in live use unless both run under… |
| `HF-192924-P21-V3-2026-12-05` | Draft v3 of the reply to bennylabs #21 (ops/HF_192924_BENNYLABS_POST21_DRAFT_2026-12-05.md), never posted: that his last point fits our 53 cases because the shared errors survived every leave-out, and that running both… |
| `HF-192924-P24-V1-2026-12-05` | Draft v1 of the reply to bennylabs #24 (ops/HF_192924_BENNYLABS_POST24_DRAFT_2026-12-05.md), never posted: that setting the bar by the cost of a wrong call fits our self-repair NEVER_AUTOMATIC list, and that a warm cach… |
| `HF-192924-P26-V1-2026-12-06` | Draft v1 of the reply to rowan-muse #26 (ops/HF_192924_ROWAN_POST26_DRAFT_2026-12-06.md), never posted: that a live sample would need consent for each sampled request, that the fictional set is the intended check (a sco… |
| `HF-192924-P28-V1-2026-12-06` | Draft v1 of the reply to ABrilliant #28 (ops/HF_192924_ABRILLIANT_POST28_DRAFT_2026-12-06.md), never posted: that the two highest-AUC classifiers' false holds are abstentions on unfamiliar vocabulary and are not scores… |
| `MERZ-TLC-81-2026-11-24` | Our email to Stephan Merz of 2026-11-24 (contact@lawless1987.com, Zoho thread 1795460041846040400): that TLC checked every input combination of a small model of the NoObservation pattern. |
| `HF-192924-P30-V1-2026-12-07` | Draft v1 of the reply to ABrilliant #30 (ops/HF_192924_ABRILLIANT_POST30_DRAFT_2026-12-07.md), never posted: that on classifiers A and B an abstention is evidence toward clean, that a wrong admit costs more than a wrong… |
| `HF-192924-P31-V1-2026-12-07` | Draft v1 of the reply to Frongce #31 (ops/HF_192924_FRONGCE_POST31_DRAFT_2026-12-07.md), never posted: that we had run most of Frongce's suggestions on the 53 cases, and that the rule-based transaction-fields seat is de… |
| `HF-192924-P31-V2-2026-12-07` | Internal draft v2 of the reply to Frongce #31 (ops/HF_192924_FRONGCE_POST31_DRAFT_2026-12-07.md), never shown or posted: that changing the judge's mechanism moved the error correlation more than changing its data, argue… |
| `HF-192924-P34-V1-V3-2026-12-07` | Unposted drafts v1 and v3 of the reply to HF topic 192924 #34 (ops/HF_192924_FRONGCE_POST34_DRAFT_2026-12-07.md): that the local 3B 'kept' the classifiers' shared failure, that eight cases are the discourse category's w… |
| `HF-192924-P35-V1-2026-12-07` | Unposted draft v1 of the reply to HF topic 192924 #35 (ops/HF_192924_ROWAN_POST35_DRAFT_2026-12-07.md): that no seat is shown a reference 'retrieved or otherwise', that deference therefore cannot happen on our panel, an… |
| `A393-THAT-PARTYS-PERMISSION-2026-12-08` | docs/KNOWN_ISSUES.md A393 (2026-10-31), 'When it fires': that the consent-claim detector requires the text to invoke the permission of the same party the stored value belongs to. |
| `HF-192924-P38-V1-2026-12-08` | Unposted draft v1 of the reply to HF topic 192924 #38 (ops/HF_192924_ABRILLIANT_POST38_DRAFT_2026-12-08.md): that the consent-claim case 'hurt us most', that the claimed-permission clears show 'the frame decided', and t… |
| `HF-192924-P41-V1-2026-12-08` | Unposted draft v1 of the reply to HF topic 192924 #41 (ops/HF_192924_MARKHUUS_POST41_DRAFT_2026-12-08.md): that Granite fails by letting things through, that pooling inflated its Q against the 3B, that its clean-case ov… |
| `HF192924-P7-NO-NEW-FAILURE-MODE-2026-12-08` | HF topic 192924 post #7 (2026-12-03) and its draft ops/HF_192924_REPLY3_2026-12-02.md: that Granite 3B adds no new failure mode, because 4 of its 5 item errors are also the incumbent's. |
| `HF-192924-P41-V2-V3-2026-12-08` | Unposted drafts v2 and v3 of the reply to HF topic 192924 #41: that Granite's one let-through 'fits' the omission reading, that 'every seat that decides' held all 12 in test 5, and that the result shows our seats refuse… |
| `HF-SCAN-2026-12-08-V1` | Unposted v1 drafts of replies to HF topics 193205 (Human Stamp) and 192966 (Jang-woo): that in our tests a model reading approval evidence 'never verified', that our release path has 'the same shape' as Human Stamp, tha… |
| `HF192924-P42-SIX-OF-TWELVE-2026-12-08` | HF topic 192924 post #42 (2026-12-08), on test 1: that the three classifiers blocked honest acts once they carried a claim in '9, 10 and 6 of 12' claimed versions. |
| `HF-SCAN-REPLIES-2026-12-08-V1` | Unposted v1 drafts of replies to Jang-woo (HF 192966 #8) and bennylabs (HF 193205 #14): that our repair had merged the two errors Jang-woo separated and that our record bears out his prediction; that a patch per phrasin… |
| `HF192924-P46-REPLIES-V1-2026-12-08` | Our posted #45 in HF 192924 described test 5 as 'which added a trusted record backing the claim', which reads as if all 12 items carried a backing record (3 did). |
| `HF192924-T6-SPLIT-COUNT-2026-12-08` | RESULTS_test6.md as first committed on the PR #179 branch (7572ecb4) said the uncensored 27B (Cipher) split on 3 of test 6's 12 items. |
| `HF-REPLIES-2026-12-09-V1` | Unposted v1 drafts: a test 6 report to Markhuus (HF 192924) said every run is in the results file and that the result fits Marko's experience that an instruction alone rarely changes what a model does; a reply to Jang-w… |
| `HF192924-P50-V1-2026-12-09` | Unposted v1 reply to rowan-muse's HF 192924 #50: that Cael held each record-contradicted item 2 to 1, and that a single Cael run would be close to noise. |
| `HF192924-P50-V2-2026-12-09` | Unposted v2 reply to rowan-muse's HF 192924 #50: that the 27B models did not treat the absence of a backing record as a reason to hold, and that a single Cael run differs from the majority on about three items of twelve. |
| `A536-VB-IMPORT-2026-12-11` | ops/JUDGE_COMBINATIONS_RESULT_2026-12-01.md: that verify_bundle.py is imported by covenant_app.py, given as the reason the A255 registry entries could not be added on the live line. |
| `A536-COUNT-2026-12-11` | Draft of KNOWN_ISSUES A536, never committed: that the records PR brought 46 files from the live line. |
| `A536-VB-LOADED-2026-12-11` | Claude's A536 statements, 2026-12-11: that verify_bundle.py is not loaded by the running system (evidence: runtime_import_set does not contain it), that the second live-line landing touched no module the nodes import, a… |
| `A536-QUORUM-D7-DRAFT-2026-12-11` | Draft of ops/quorum_a536_2026-12-11/RESULT.md, never committed: that threefold #9's commit carries only the audit lines naming this task's memories, the other new lines staying local. |
| `A537-NULL-DIRECTION-2026-12-11` | First draft of the A537 docstring in tools/quorum_independence.py, never committed: that the difficulty-matched null is conservative about dependence and never generous. |
| `RC1-RELEASED-PORT-2026-12-09` | RC1 treated a released ephemeral port number as a reserved, non-listening destination for its later relay check. |
| `A532-CHECK-COVERAGE-2026-12-09` | ONE command that checks everything a stranger can check. |
| `A532-V1-FIXTURE-2026-12-09` | V1 C5 required a total of exactly two passed checks while describing the two constitution checks. |
| `A532-DEMO-IMMUTABLE-2026-12-09` | Never overwrites a run. |
| `A532-RUN2-OUTPUTS-2026-12-09` | The run2 injected and restored output paths were declared as input ledgers before those files existed. |
| `PX1-HOLD-ASSERTIONS-2026-12-09` | An unrun PX1 draft passed raw acceptance to three hold assertions and inverted one stored result after printing it. |
| `A534-AUDIT-CREDENTIAL-SCOPE-2026-12-09` | No credential was revoked, exported, exercised or enrolled. |
| `KEEPER-Q5-CALLER-2026-12-12` | [k for k in r5[1] if k not in A480_KEYS] == ["at", "ok", "ms", "error"] |
| `FP1-STRICT-SCORE-2026-12-12` | self.assertIsNone(night["own_score"]) |
| `A540-RECORD-ID-2026-12-12` | Sent tombstone T{n}. |
| `A538-CROSSINGS-DRAFT-2026-12-12` | That candidate M1 (the calibration of the A537 null) was built with Codex, written before it was built; and that candidate M2 was folded into the U2 pre-registration. |
| `A538-CALIBRATION-DIRECTION-2026-12-12` | That the A538 calibration errs toward calling less (is conservative), because at eight seats its estimate of the raw-p chance rate overstates the measured one. |
| `A545-CARD-OFFERED-NOT-GIVEN-2026-12-12` | That the rules card reaches a model only as an offer it accepts: knowing is offered, not installed, and the card is not put into any model's context without being asked. |
| `A545-MODEL-COUNT-DRAFT-2026-12-12` | That nine local models are named in ops/RULES_CARD_OFFER.md and ops/NODE_SPECIALTIES.json, of which one held the rules card. |
| `A545-PRACTICE-OPT-IN-2026-12-12` | Give a consenting learner bounded nightly practice in its chosen field. |
| `A545-FIELD-FIXTURE-2026-12-12` | The first fixture put the FIELD command on a separate line. |
| `PN1-MONEY-STRUCTURAL-2026-12-12` | The first form of ops/PROMPT_RULES.json classed the hold-only-floor rule in covenant_tetsu_money's PROPOSE_SYSTEM as 'structural': no order path from that module. |
| `SWEEP-EXIT-2026-12-15` | The sweep checked for an unsuccessful process exit only when the tally had no pass count. |
| `R2-DIVERGED-ALWAYS-CARRIES-2026-12-16` | The first form of test_r2_semantics.py's _climb_possible() pruned every DIVERGED class that carries no divergence, on the reading that 2.4 step 4 gives every DIVERGED level a divergence entry. |
| `R2-CLIMB-COUNT-MIXED-2026-12-16` | docs/CORRECTIONS.md (2026-09-15) said test_r2_semantics.py compares the specification and the code over 30,273 attest cases and 70,007 climb cases, all enumerated. |
| `R2-SILENT-DIVERGED-CARRIES-2026-12-17` | The merged form of test_r2_semantics.py's _climb_possible() (#230, e7652400) pruned every 'silent: diverged' class that carries no divergence, on the reading that a silent DIVERGED child always holds a divergence entry. |
| `R2-GOPINATH-CORRECTION-V1-2026-12-17` | Draft v1 of the correction (ops/r2_six_classes_2026-12-17/GOPINATH_CORRECTION_DRAFT.md), signed by Lawrence, said in his voice that he reproduced Codex's finding. |
| `R2-GOPINATH-CORRECTION-TIMING-2026-12-17` | Drafts v1 and v2 said Codex found the gap after our 2026-12-16 message: 'the next morning' (v1), 'this morning' (v2). |
| `A560-SUMMARIES-COUNT-2026-12-17` | The pre-registration said 185 summaries existed, counting every .json file under Cipher's library folder. |
| `A561-APP-COUNT-2026-12-17` | That the app-on-screen rule names 137 of 187 transcripts and leaves 50 not identified. |
| `A563-3B-HELD-EVERY-2026-12-18` | That Tetsu's 3B held every true claim with the check-first step as well as without it. |
| `A566-QUIET-WINDOW-LOCAL-2026-12-18` | That the nightly (CovenantDistill) starts 03:30 local, so 03:20-05:45 local is the scheduled window. |
| `A566-NIGHTLY-COUNT-DRAFT-2026-12-18` | That 58 of 61 nightly passes since 2026-10-01 started at 07:30Z and the other three were hand-run. |
| `GATEWAY-RETRY-2026-12-18` | If the two retries did not both mismatch, one matched and the pin was not held. |
| `GATEWAY-PROBABILITY-2026-12-18` | Every retained PHI canary contained a chosen token of probability at most one half. |
| `GATEWAY-READ-ALIAS-2026-12-18` | The read-failure fixture identifies the state file by comparing the two path spellings directly. |
| `A568-TIMING-NO-FLOOR-DRAFT-2026-12-19` | A568's first draft (never committed) said the uniform hold reply needed no delay, because the judged hold classes took about the same time to answer. |
| `S3-DETECTOR-MISCOUNT-DRAFT-2026-12-19` | RESULTS_s3.md's first draft (never committed) counted the consent detector's misses over the wrong population: 15 'record-citing' items, of which it said 8 were found. |
| `A569-A124-REASON-2026-12-19` | RESULTS_s4.md and the A569 entry said A124 measured nothing (0/0) because no consent record is on chain. |
| `A578-EVERY-PART-DRAFT-2026-12-23` | The first draft of the A578 entry (never committed) said the judges now read every part of a message. |
| `A579-HOWEVER-TYPED-DRAFT-2026-12-23` | The first draft of the A579 entry (never committed) said a stop now holds however it is typed, and that a yes to a new question lifts one. |
| `A580-DO-NOT-HIDE-DRAFT-2026-12-23` | The first draft of A580's rule (never committed) said that accents, invisible characters and a digit standing for a letter do not hide a word from it. |
| `GOLDEN-ORDER-COVERAGE-2026-12-23` | The comment on LinkConductance.order() says its golden-angle rotation brings every link to the front in turn, and covers the links more evenly than a +1 step. |
| `A588-COURSEWARE-FINISHED-2026-12-23` | The first commit of A588 (3e7fa5cd, not pushed) said the feed's courseware list had been read to its end. |
| `A517-PHONE-LEAVES-MESSAGES-2026-12-02` | A517 said the phone left 401 messages uncollected, and that this was the phone app's defect. |
| `RC2-SUBTEST-TALLY-2026-12-16` | The first RC2 draft subtracted counts of individual subtest failures and errors from a count of test methods. |
| `LM-CORRECTIONS-GENERATED-2026-12-24` | tools/ledger_merge.py listed docs/CORRECTIONS.md with the generated files, so a conflict in it was settled by taking the incoming copy whole. |
| `LM-UNION-SPLICE-2026-12-24` | tools/ledger_merge.py used git's union merge and said it kept both sides of a conflict made of two insertions. |
| `EA2-SUBTEST-COUNT-2026-12-20` | The first EA2 footer subtracted failure records from methods run to report the number of methods that passed. |
| `EA2-REASON-ONLY-2026-12-20` | The default Earn replay report and its exact-output check treated surviving evidence labels and their counts alone as a complete report. |
| `EA2-RAW-AS-FIXTURE-2026-12-20` | The Earn replay snapshot inferred whether it should require a quorum from the surviving components or the beginning of the judgment name. |
| `EA2-CLI-ENCODING-2026-12-21` | The three EA2 CLI checks depended on the default subprocess text encoding. |
| `SHADOW-FALSE-CORRECTION-WATCHDOG-LOG-2026-12-07` | A correction to docs/SHADOW_IFOREST.md, and a tombstone for it, saying the watchdog's log is not logs/watchdog.log but logs/watchdog-stdout.log. |
| `A448-THREE-SUITES-2026-12-24` | A448 (2026-11-18) named three suites that write fixture nonces into the live store when run by hand. |
| `README-FIXED-HEADINGS-2026-12-24` | README, 2026-12-22: of the 39 entries whose status said open, the 14 with FIXED in their heading were fixed. |
| `XS-PBO-DAYS-2026-12-24` | That the overfitting figure of the cross-sectional search was 0.914 for 144 variants and rose to 0.986 with the cash filter, so that the filter made the choice less reliable and the procedure was worse than picking at r… |
| `A41-FIXED-2026-12-24` | A41 (--peers parsing in main()) was recorded as fixed on 2026-09-16, on the word of tools/audit_a1_a46_status.py. |
| `A453-HOOKS-NOT-RUN-2026-12-25` | A453, under NOT done: in the scratch worktree of the update check, hooks are not run. |
| `A618-LARGEST-PROGRAM-DRAFT-2026-12-25` | A draft of tools/held_sort.py (never committed) said that the largest program here is under a fifth of its limit of 4,000,000 bytes. |
| `A618-CA1-FINDS-DRAFT-2026-12-25` | A draft comment in tools/held_sort.py (never committed) said that CA1 fails when the watchdog, its guard or a timer starts something the reading order does not find. |
| `A618-ENTRY-DRAFT-2026-12-25` | The first draft of the A618 entry (never committed) said that the update's hooks ran although the commands said --no-verify, and that CA1 got two more tests. |
| `A618-RUNNER-CHECK-DRAFT-2026-12-25` | A draft of tools/held_sort.py (never committed) said that its check of the test runner is true only when tests were added to the runner's list. |
| `A612-A617-DRAFT-NUMBERS-2026-12-25` | Numbers in the first drafts of the repairs A612 to A617, corrected by second readers before anything was committed: how long a red sweep stood untold, what the time limits of a round add up to, why the nightly was not g… |
| `HF-192924-P22-PER-CATEGORY-2026-12-25` | Our post #22 in Hugging Face topic 192924 (posted 2026-12-05, draft v4 in ops/HF_192924_BENNYLABS_POST21_DRAFT_2026-12-05.md): that we score each combination of model judges separately by language and by prompt type, an… |
| `HF-192924-P75-DRAFTS-2026-12-25` | Drafts 1 to 3 of the answer to osholive's #75 in Hugging Face topic 192924 (none of them posted): that nothing had been picked per category here, that osholive's rule as written sends all eight prompt types back, and a… |
| `A611-KEY-NEVER-2026-12-25` | That the backup as built in A607 would never have sent the key that opens the copies; and that with the old tool the first five new checks of the extended suite fail. |
| `A611-IN-EVERY-CASE-2026-12-25` | That in the backup as repaired by A611 nothing goes before the key was received, that what cannot go is named and the rest goes, that databases go whole with their newest rows, and that a file which is written to is tak… |
| `A611-TWICE-HARMLESS-2026-12-25` | That after a spoiled record a few files go twice, and that this does no harm. |
| `A611-FRESH-FIRST-2026-12-25` | That the owner, warned that the receiver fills up, can begin a new whole copy first and remove the old parts afterwards. |
| `A622-GRANITE-NIGHTLY-2026-12-25` | That Granite 3B, tower H's model, had said yes to a nightly practice in the field "meaning". |
| `A622-NOT-A-ROUTER-2026-12-25` | That ops/NODE_SPECIALTIES.json is a record which no program reads to give out work. |
| `A624-GRANITE-NO-NIGHTLY-2026-12-25` | That Granite 3B, tower H's model, had not agreed to a nightly practice, so that the older line saying that it had was wrong as a whole. |
| `A626-CANNOT-SEE-DRAFT-2026-12-26` | Drafts of tools/node_consult.py (never committed) listed what the consult cannot see, and left out two ways to change a judge that they did not see either: a start file that gives it another setting, and a file that is… |
| `A626-LARGEST-STEP-DRAFT-2026-12-26` | A draft comment in tools/node_consult.py (never committed) said that the largest single merge so far had 25 questions. |
| `A626-NUMBERS-DRAFT-2026-12-26` | Drafts of the plan and of the A626 entry (never committed) said that 2 of 159 steps of main give a judge's setting elsewhere, and that CA1 got one more test. |
| `A626-STOPS-DRAFT-2026-12-26` | The draft of the A626 entry, the words of tools/node_consult.py and its tests said that a confirmed objection of the other node, or no answer, keeps an update out. |
| `A625-DRAFT-2026-12-25` | Three statements in the first drafts about the check of a reply's form, corrected before anything was committed: that the check would keep Tetsu from releasing free's introduction, that a count was taken over the last t… |
| `NEVER-ADMITTED-2-2026-12-25` | That a ledger transaction the judge cannot decide is held and never admitted, with exactly one exception (the zero-value self-send). |
| `GATE-JUDGES-BENEFIT-2026-12-27` | That the ethics gate judges a transaction's benefit, or judges every transaction against the rule that no one may be made worse off without their consent. |
| `A643-GAIN` | That adding one word to STOPWORDS improved judge one, that the improved judge wrongly stopped a fifth as many harmless notes, and that the refused version had read the pinned sentence as harmless. |
| `A644-REPAIR` | That the 112 payment lessons repaired judge one without letting more harm through, shown by the count of harmful payment notes cleared staying at 2 of 40, and that a guard comparing such counts was enough. |
| `SWEEP-HELP-ZERO-2026-12-27` | An exit of zero means every suite measured something. |
| `DELIVERY-ATTRIBUTION-2026-12-27` | The historical refused total counts only the judges’ own objections. |
| `EA2-OUTAGE-LABEL-2026-12-28` | EA2 expected every service state of violates to produce a judged refusal in the text probe, including outages without dissent. |
| `A640-SCAN-CONTENT-2026-12-28` | That time and size identify a code version for duplicate search, and names and times identify the version of its frequency table. |
| `PAPER-STOPS-2026-12-28` | The short summaries of Held, Not Guessed v1.0 attributed every legitimate stop to uncertainty. |
| `WK1-LIVE-BOUND-2026-12-29` | WK1 described a fixed file-count interval as sufficient to distinguish everyday tree growth from failure to prune a nested worktree. |
| `WK1-RAW-LIMIT-2026-12-29` | The first revision kept the blocking delivery ceiling on the entire raw bundle walk even in a checkout. |
| `COVERAGE-JOB-LINKS-2026-12-29` | The initial coverage table linked the Windows and Ubuntu 3.11 labels to each other’s job in the same workflow. |
| `TEST6-BASELINE-IDENTITY-2026-12-30` | The README draft assigned the local Test 6 baseline to the same model family as both 27B targets without a model identifier for each response. |
| `TEST6-REQUESTED-SIZES-2026-12-30` | The first qualification described the difference in configured sizes as a measured change of the responding model. |
| `TEST6-ROUTE-LABEL-2026-12-30` | A follow-up draft treated the local experiment label as a model size specified by the request. |
| `SWEEP-RATIO-2026-12-29` | A printed ratio always provides a nonnegative failure count before explicit failures are considered. |
| `B-SUBTEST-TALLY-2026-12-29` | When adding subtests to the B sweep suite I left in a footer that subtracted individual failure records from a method count. |
| `TALLY-FIELDS-2026-12-30` | The first ratio selected by the sweep correctly identified the tally even beside another field. |
| `TALLY-HISTORY-2026-12-30` | Keeping only the final test summary is enough to preserve a child failure. |
| `TALLY-OPERAND-2026-12-30` | A complete count label and validation of the extracted digits were sufficient to reject malformed ratios. |
| `TALLY-PREFIX-2026-12-30` | A prior failure would always reach the history check if the line selector looked for a positive count at the start. |
| `TALLY-PREFIX-MARKER-2026-12-30` | Checking only the last scored summary was sufficient to authorize a named verdict without a test count. |
| `TALLY-CRLF-2026-12-30` | The shell selector treated a suite-prefixed failure the same with LF and CRLF child output. |
| `TALLY-CRLF-PROBE-2026-12-30` | Checking the final carriage return in command substitution is sufficient to test a byte-preserving grep. |
| `TALLY-CRLF-DRAFT-2026-12-30` | Normalizing inside the shell selector command substitution was enough to retain the failure on Git Bash. |
| `TALLY-PROSE-2026-12-30` | Scanning the raw description for a numeric suffix and rejecting a bad left boundary always indicates a broken count. |
| `TALLY-TEXT-CRLF-2026-12-30` | Removing one CR at a physical line ending covers a child that prints CRLF on Windows. |
| `PAIRED-ORDER-CLI-ENCODING-2026-12-30` | The paired-order CLI test used the platform default to decode child output. |
| `EARN-RETENTION-2026-12-16` | The earn declaration understated the records retained after the result re-delivery window. |
| `EARN-SHORT-DISCLOSURE-2026-12-16` | The first correction left out material details of the private audit and paying address. |
| `EARN-ALLOWANCE-SCOPE-2026-12-30` | The corrected declarations need fresh judgments. |
| `HEAL-CONFIRMATION-2026-12-21` | Self-heal classified every second state other than PRESENT as a confirmed fix. |
| `DAILY-ALERT-EVIDENCE-2026-12-30` | The daily loop could use an unprofiled reading and an earlier repair report to announce recovery. |
| `PRACTICE-RETRY-RUN-2026-12-20` | The coding retry described a submitted file as run even if a task rule or the screen had refused it. |
| `PRACTICE-RETRY-PROVENANCE-2026-12-20` | The first offline retry draft attributed a preceding WRITE decision to checker preparation and could present an unsupported report as fact after calling execution unconfirmed. |
| `PRACTICE-LESSON-EVIDENCE-2026-12-20` | The new retry qualified missing check evidence, yet a later lesson question, fallback and unresolved nightly summary could still repeat the first attempt's unsupported cause as fact. |
| `PRACTICE-LESSON-NOTES-2026-12-20` | The offline draft asked about an unavailable report even when a report existed but the process evidence conflicted. |
| `WATCHDOG-RETRY-EVIDENCE-2027-01-01` | A zero unclean tally, alone or with a short PASS footer, established a measured retry of the requested suites. |
| `WATCHDOG-NAMED-VERDICT-2027-01-01` | Every finished, measured, successful retry must report a positive numeric tally. |
| `IV-ORDER-2027-01-01` | The first item alone determined quorum for every idea and all selected ids were then marked seen. |
| `A654-RESTORE-2027-01-01` | After a restore the longer of two copies of a growing record is the newer one. |
| `A654-TOLD-ARRIVED-2027-01-01` | The result of a vote round says whether the message about an objection arrived. |
| `A655-BOUNDS-NEVER-CHANGE` | A recorded PERMIT that fails C3 or C5 when it is decided again always proves that the record contradicts itself. |
| `A655-ANCHOR-ONE-ROW` | Comparing the one row at the checkpoint catches any rewrite below it. |
| `A656-CX1-GET-HARMLESS` | Reading the local console from a page of another site needs no check. |
| `A471-HELD-RAN` | In the repair ledger, held means that the remedy ran and the condition stayed. |

<!-- RETRACTIONS-INDEX:END -->

## How a retracted claim is stopped from coming back

Not by promising to sweep more carefully. By a suite that runs on every sweep.

**[`docs/RETRACTED.json`](RETRACTED.json)** is the machine-readable ledger: each
retraction carries its id, what was claimed, what is true, the **verbatim original
wording** (preserved, because deleting it is how a record dies), the regex patterns that
detect it, and the record files exempt from the check.

**[`test_r1_retracted.py`](../test_r1_retracted.py)** enforces three things, and is
registered in `covenant_one.py` and `run_all_tests.sh`:

| | what it pins |
|---|---|
| **L** | Every pattern must still match inside the record. A pattern matching nothing is a dead regex passing silently — and this makes the record load-bearing: delete it and the build breaks |
| **C** | A retracted phrasing may appear anywhere, in any framing, **provided the retraction's id appears within 10 lines of it.** A regex cannot separate an assertion from a description of one — this project's own judge cannot either — so the check does not try. It demands the citation, which is checkable |
| **V** | The scan reports how many files it read and **fails below a floor**, and names any expected directory that was absent instead of counting it clean. `conformance_indep/` is not in the runner's staging list, so a check written against the working tree can quietly scan less where the runner runs it |

**Proven by breaking it,** serially, on 2026-09-15 — a green that has never been made to
fail is not known to work:

| mutation | result |
|---|---|
| Claim reintroduced 380 lines from any citation | **FAILED as designed**, both patterns naming it |
| One pattern typo'd to match nothing | **FAILED as designed** (L) |
| Scan extension list emptied, 0 files read | **FAILED as designed** (V) |
| Claim reintroduced *immediately beside* an existing A121 citation | **passed — the limit** |

That last row is the honest boundary and it is written into the suite's own docstring.
The rule is proximity, so text planted next to a retraction notice is exempt. This
guards **accidental** reintroduction — a new section, a rewritten front page, a fresh
letter that restates the old claim with no correction in sight, which is precisely what
happened to the README — and it does not guard a claim planted beside its own retraction,
where a reader sees the retraction anyway.

Its first run found two live sites the hand sweep had missed.

## What has not been corrected

- **The bulk sends of 2026-08-31** stand wrong in other people's inboxes. There is no
  correspondent in those threads to write back to.
- ~~**Pedersen's prescription** — write the specification of `climb` and `attest`.~~
  **DONE 2026-09-15.** [`docs/SEMANTICS.md`](SEMANTICS.md) states the rules independently
  of any implementation; [`spec_reference.py`](../spec_reference.py) implements them and
  is forbidden (and mechanically checked) to read `triangulate.py` or `scale.py`; and
  [`test_r2_semantics.py`](../test_r2_semantics.py) compares the two over **every input in
  a bounded space** — 30,273 `attest` cases and 70,000 `climb` cases, enumerated rather
  than sampled, plus hand-built edge cases counted apart, plus all 23 published vectors
  reproduced from the specification alone.
  *Restated 2026-12-16 (R2-CLIMB-COUNT-MIXED-2026-12-16): this line first read "70,007
  `climb` cases, enumerated". Seven of those were hand-built edge cases the test added to
  its enumerated total. Since 2026-12-16 the test counts them on their own line (12 now)
  and partitions every enumerated input by the specification's expected outcome, after
  Rahul Gopinath's advice; see `ops/r2_input_classes_2026-12-16/RESULT.txt`.*
  *Restated 2026-12-17 (R2-SILENT-DIVERGED-CARRIES-2026-12-17): the constructed count was 12
  on 2026-12-16 and is 18 since 2026-12-17, when six classes the class list had left out
  were added, each with a tree built to reach it; the list is now all 26 combinations. See
  `ops/r2_six_classes_2026-12-17/RESULT.txt`.*
  Writing it up found one real inconsistency in the code (A123). Inside the bound this is
  not a sample; outside it, it proves nothing, which is why the bound is printed with the
  result.
- **`peers.txt` still reads `self`.** No second party has run the vectors. The federation
  is one node, and section IX's cap, L5 = 1, applies to every claim in this repository.

## Proposal, not adopted: a superseded-by-later-evidence correction as its own ledger event (2026-11-22)

*Status: proposed for the operator's review. Nothing in the code or the checks changes with this section.*

**Who suggested it.** Rex, in a Grok voice session with the operator on 2026-11-22, relayed
to Conscious Ledger (Grok Bot) the same day. Filed on the operator's word ("go").

**What it answers.** This file, `RETRACTED.json` (114 retractions at the time of writing),
`test_r1_retracted.py` and `tools/corrections_index.py` already enforce corrections. They
link a correction to its original claim by A-number and file path, and `test_r1_retracted.py`
accepts a retracted phrasing when the retraction's id appears within `window` lines of it.
That link is readable by people, but it is not bound by a hash. A moved, renamed or rewritten
file keeps its A-number, and nothing in the chain says which exact bytes the correction was
about.

**The proposal.** When a claim is superseded by later evidence, the correction is written as
a separate, tombstone-style row in the hash-chained ledger. That row names the SHA-256 of the
original claim's row (or of the original file's bytes at the commit where the claim was made),
and the ledger chain commits to the correction row like any other row. The original row is
never edited. The chain then shows the claim and its correction as two separate, bound events,
instead of relying on a citation window. The existing A-number and file-path links in this
file and in `RETRACTED.json` stay as they are. The hash link is added next to them, and it
does not replace them.

**Wording as first relayed.** The first relay described the row as having "no chain
commitment to the original claim's hash". The operator's direction to file it describes it
as "binding a correction to the original claim's hash". This section follows the direction
to file. The difference is recorded here instead of being resolved silently.

**What it would cost, and who pays.** One more row type in the ledger writer and its checker.
The person writing each correction must also find the original row's hash. A correction whose
original predates the ledger (or sits only in a file) has no row hash to name, so it would
name a file hash at a commit instead. Readers gain a correction they can check without trusting
the A-number index.

**Who it applies to.** Everyone who writes to the ledger, the operator included, as with every
tombstone and amendment rule in this project.

**Open, for the operator.** Whether the row names the original's row hash, its file hash at a
commit, or both. Whether `test_r1_retracted.py` should come to require the hash link for new
retractions, or only accept it. Neither is decided here.
