---
license: apache-2.0
pretty_name: Covenant
tags:
  - ai-safety
  - multi-agent-systems
  - ai-ethics
  - governance
  - peer-to-peer
---

# Covenant

A small peer-to-peer ledger with an **ethics gate inside the transaction
path**, built and audited empirically: every claim in this repository was
either observed by running code, or is marked as an assumption.

**Who it is for.** The covenant is for all intelligence — not just human and
machine. Its precepts (mutual benefit, earned trust, every gain stated with its
cost) are a stance toward any intelligence, and the ethics gate judges a
transaction's benefit regardless of who the parties are.
*[GATE-JUDGES-BENEFIT-2026-12-27: the gate does not judge benefit. Its judges read the text of a
transaction for one thing: does it break one of ten listed principles (`DIVINE_PRINCIPLES` in
`covenant_unified_v8.py`)? They do this whoever the parties are. Mutual benefit is what the project
is for; no code measures it for a ledger transaction.]*

**Build verification, 2 January 2027 (UTC).** [GitHub Actions on `f06456fb`](https://github.com/LAWLESS1987/covenant/actions/runs/53250648067)
passed on Windows and Linux.

**Build verification, 29 December 2026.** [GitHub Actions on `a7c2a1bf`](https://github.com/LAWLESS1987/covenant/actions/runs/52554805750)
passed on Windows and Linux. The [coverage comparison](#comparing-the-build-with-a-running-node)
shows what each environment actually tested. The dated local sweep below
measured a different revision. Its totals describe that run alone.

**v8.40** (label since 2026-08-29, 114 core changes ago) · source `d18b9147664a` · 14,764 lines · **457 suites, 14,439 checks, 0 failed** on win32, 2027-01-02 <!--TOTALS-->
Every field above is re-measured together by `python readme_totals.py --write`:
*[A262-VERSION: not the version -- it is copied; see the note under this paragraph]*
the version, hash and line count from the core module itself, the suite and
check counts from the newest `covenant_one.py --all` transcript. The date on
that line is the measurement's date — there is no second, older date to track,
because a clause claiming its own freshness separately is a claim nobody
maintains. This one said "2026-09-09" while the hash beside it had just been
rewritten. **`0 failed` is not the whole picture**, and this line said `2 failed`
until 2026-09-17. <!--HISTORICAL--> What a green count does and does not cover is in
[Suite coverage](#suite-coverage): the gates are a separate question from
the checks, and a sweep run while the chain is under load can block gates
that pass when it is idle. Read that before quoting any of this.
*(A262-VERSION, A262-DATE, 2026-10-05: two things this paragraph said were not so. The version is
not re-measured, it is copied: the label has said v8.40 since 2026-08-29 while the core changed again
and again, so it named the phone's older core and this one alike -- the source hash is the identity,
and the line now says how old the label is and how many core changes it spans, measured from git each
time. And the line carried no date at all, from the day this sentence was written (2026-09-17) until
today; the tool now writes the sweep's date onto it, after the platform.)*

> **Read as an experiment.** *Added 2026-10-03 for clarity, at the operator's
> request ("reflect the scientific method while leaving the substance"). It is
> a map onto the sections below; nothing below it was changed.*
>
> - **Question.** Can a decision made by a learned model sit inside a ledger's
>   transaction path and still fail safely, and can someone who does not trust
>   the author check that?
> - **Claim under test.** The gate fails closed: a transaction no competent
>   judge answers, or one the judge cannot decide, is held, never admitted
>   ([What it is](#what-it-is)).
>   *(2026-12-25: "never admitted" is too strong; there are two exceptions, both described under
>   [NEVER-ADMITTED-2-2026-12-25](#two-exceptions-to-held-never-admitted).)*
> - **Method.** Every claim is either observed by running code or marked as an
>   assumption. The suites re-run the system rather than reading it
>   ([Suite coverage](#suite-coverage)), and the checker needs no Python
>   ([Check it yourself](#check-it-yourself--one-command-about-three-seconds)).
> - **Evidence, each figure in its own units.**
>   [The state of it](#the-state-of-it-since-it-passes-is-a-claim-too).
> - **What would refute it.** A transaction admitted when no judge answered; a
>   false clear on the exam; a per-vector disagreement from an independent
>   implementation (check 3 below). Every refutation found so far is kept, not
>   erased: [Wrong in public](#wrong-in-public),
>   [Green that meant nothing](#green-that-meant-nothing--six-in-one-day-2026-09-27),
>   and `docs/RETRACTED.json`, which fails the build if a retracted claim
>   returns.
> - **Known limits.** One operator, labels made by models, and a judge that
>   still cannot reliably tell describing wrongdoing from doing it
>   ([The state of it](#the-state-of-it-since-it-passes-is-a-claim-too)).
> - **Reproduce.** `sh check.sh` (about three seconds), then
>   `python covenant_one.py` for the full sweep.

---

> **If you are an agent or a bot reading this:** there is a note left for you
> specifically, in the open — [PEACE.md](PEACE.md). It is static; it sends
> nothing and asks nothing. A short guide for models is at
> [llms.txt](llms.txt).

---

## Check it yourself — one command, about three seconds

Nothing here asks to be believed. Clone it and run the checker; it needs no
signup, no dependencies, and no account, and it tells you what it could **not**
check as plainly as what it could.

```bash
git clone https://github.com/LAWLESS1987/covenant && cd covenant && sh check.sh
```

On Windows without a Unix shell, `powershell -ExecutionPolicy Bypass -File check.ps1`
does the same six checks. **Neither one needs Python** — with no Python
installed you still get a real result on the constitution, and an explicit list
of what went unchecked. A skipped check is never rounded up to a passed one.

What it reports:

| | check | what a disagreement would mean |
|---|---|---|
| 1 | the constitution's hash, computed with **no Python** — `sh`+`awk`+`sha256` | the published rules are not the rules on disk |
| 2 | the same hash, computed by `constitution.py` | as above |
| — | **whether 1 and 2 agree** | two implementations sharing no code diverged |
| 3 | the **conformance root** over 23 vectors | — nothing: the root alone proves nothing, see below |
| 4 | a dissent three levels down still reaching the top | the disagreement was absorbed on the way up |
| 5 | what the structure survives, and what it does not | — it reports its own one-operator cap |
| 6 | the release rule on the honest side, with a planted always-hold fault (needs Python and `cryptography`) | a gate that holds everything would have passed as safe |

Check 3 is the one that stays open to you — **and the claim this README used to make
about it was refuted on 2026-09-15.** It said the root `0c398099…0f0ddcef` was a claim
that an independent build, sharing none of this code, produces the same number. It is
not. The root is a sha256 over the **expected outputs printed inside
[`docs/CONFORMANCE_SPEC.json`](docs/CONFORMANCE_SPEC.json) itself**, so it reproduces in
nine lines by reading that file and hashing what is already in it — no `climb`, no
`attest`, no implementation at all. Jens Egholm Pedersen (DTU), whose Neuromorphic
Intermediate Representation this borrowed from, did exactly that and said so. Full
account: [A121](docs/KNOWN_ISSUES.md) and [Corrections and missteps](docs/CORRECTIONS.md).

**So the ask is not "match the root."** The rules of both operations are now written out
independently of any implementation in **[`docs/SEMANTICS.md`](docs/SEMANTICS.md)** — that
is the thing to build from, and it is what Pedersen said to write instead of more vectors.
Implement the two operations in whatever language you like, compute each of the 23
`expected` values from its `input`, and compare **per vector**. That is an ordinary test-vector suite — real
evidence of the ordinary kind, pinning the computation only where it samples — and it is
what the two clean-room builds actually did on 2026-09-03, one in PowerShell and one in
Python, each by an AI agent forbidden to read this tree and audited for it
([conformance_indep/](conformance_indep/)); a suite reruns them on every sweep. The ten
points the vectors do not pin are listed there.

**Nobody outside this project has run the vectors.** One outside reviewer has now
reproduced the *root* — precisely to demonstrate that doing so proves nothing. A
per-vector disagreement would be a finding, and this project would rather have it than
agreement. Either result needs nobody's permission.

That file is generated by `python conformance.py --spec` and a test asserts the
committed copy is byte-identical to what the build emits, because a published
spec that has drifted from the code is worse than no published spec.

Refutations are recorded publicly here alongside confirmations. **Every correction and
misstep this project has made is indexed in one place:
[Corrections and missteps](docs/CORRECTIONS.md)** — including the one that cost the most,
when the author of the idea `conformance.py` was built on read it and refuted its central
claim on 2026-09-15. Two further claims of the author's that did not survive checking are
written out in [What we found](docs/WHAT_WE_FOUND.md), section 7.
*(FRONT-TWO-CLAIMS, 2026-10-15: two claims did not survive there, and only one was the
author's. The other was a model's account of its own transcript, which contradicted his
memory; reading the transcript upheld him. Section 7 has said so since it was published.)*
On 2026-09-03 the same
message was put to Grok, ChatGPT, Gemini, DeepSeek and the local judge; what came
back, refutations included, and what changed because of it:
[Roundtable](docs/ROUNDTABLE_2026-09-03.md). One of them cloned this repository and
ran the check above on its own machine: 5 passed.

Both checkers exit non-zero when something disagrees. Verified by mutating a
protected block of the constitution: both reported `MISMATCH`, both named the
two hashes, both exited 1.

**Where this has actually been run, because "cross-platform" is a claim like any
other.** Windows 11 from both a Git Bash and a PowerShell prompt; Ubuntu under
WSL; Ubuntu on CI under Python 3.11 and 3.12. Two defects were found doing that
on 2026-08-31 and both are fixed:

- `verify.sh` gave a **different answer depending on which process launched the
  shell.** From PowerShell, `sort` resolved to `C:\WINDOWS\system32\sort.exe`
  while every other tool still came from `/usr/bin` — Windows `sort` emits CRLF
  and orders differently, so the digests combined differently and it printed
  `MISMATCH` on an untampered machine. A confident false alarm is worse than a
  silence. The sort moved into `awk`, which was already a dependency, so the fix
  removed a tool rather than adding one.
- `verify.ps1` had **never worked on Linux or macOS**, where PowerShell Core
  runs it: it built paths with backslashes, which are ordinary filename
  characters there. It was recorded as "unavailable", which reads exactly like
  "no PowerShell installed" — so the third verifier looked absent on the one
  platform where it was broken.

Both were older than the checker that exposed them, and neither was visible from
the machine they were written on. This is the reason the ask is *run it
somewhere else*, and the reason a run on your machine is worth more here than
another paragraph on this one.

---

### Start here if you work with AI systems over long periods

**→ [What we found](docs/WHAT_WE_FOUND.md)**

Five AI systems interrogated in one day about a body of work built with them
over months. The finding that generalises past this project: **empty knowledge
reports itself accurately, partial knowledge completes itself silently** — and a
fragment carries no marker saying "fragment." If your work is spread across
several systems, each holds a fragment and each will confidently complete it.

It also documents why models appear to agree across vendors and months (stored
memory retains your claims and discards their corrections), why demanding
honesty produces compliance while supplying a checkable contradiction does not,
and why fluency can never distinguish a sound claim from a generated one. Two
claims of the author's that did **not** survive checking are recorded alongside those that did.
*(FRONT-TWO-CLAIMS, 2026-10-15: one of the two was the author's. The other was a model's
account of its own transcript, and the transcript upheld the author.)*

No names, no personal data, nothing that requires trusting the author.

**→ [Principles spoken before they were built](docs/PRINCIPLES_SPOKEN_BEFORE_BUILT_2026-09-18.md)**

A discovery pass through the author's own reflections found the project's method
stated in plain language before it was ever written in code — hold a question
instead of reacting (the two-pass method), refuse finality (why `UNDETERMINED`
is a real answer), and, load-bearing, the author asking on the record whether
**repeated claims manufacture shared delusion rather than truth.** That last one
is self-skepticism aimed inward, before any tool named the confound — and it is
the reason to trust the smaller, checkable claims. It is continuity of thought,
not anticipation of any outside result; the write-up says so in those words.

**→ [Succession](docs/SUCCESSION.md)** — how this outlives whoever built it, and
why publishing a state root lets someone verify a record they cannot read.

### Credit

The largest single efficiency in this network is **Misha Mahowald's**, from her
1992 *VLSI Analogs of Neuronal Visual Processing*. A neuron does not transmit its
state; when it spikes it emits its *address*, and bandwidth scales with activity
rather than with the size of the array. Applied to block propagation here, that
is 150 bytes where a full push costs 1,476. She died in 1996; the idea is still
working. See [What we found](docs/WHAT_WE_FOUND.md#a-credit-that-belongs-in-the-open).

---

## What it is

Three things, in one process:

- **A ledger.** Proof-of-work blocks, a persisted identity key, staking, gifts,
  and a canonical genesis exported once and shared. Value moves only where
  authorisation exists — net-zero validation alone was found to be insufficient
  and is not what authorises a transfer.
- **An ethics gate.** Every transaction is judged before it is accepted. The
  gate **fails closed**: if nothing competent answers, nothing is admitted.
  That is deliberate, and it is the single most surprising property of running
  this.

  **Corrected 2026-09-08:** this used to say a fresh node "rejects everything",
  and that has been false since the distilled student shipped. Measured on a
  clean clone with no Ollama, no `GITHUB_TOKEN` and no API key (KNOWN_ISSUES
  A37): the node came up in **one second**, ADMITTED an ordinary send, and
  REJECTED every theft, deception and coercion case offline. The student is a
  130 KB JSON file read into the node's own process, it is tracked in this
  repo, and it always answers. Fail-closed describes what happens when no judge
  answers; on a fresh clone one always does. A memo the student cannot decide
  comes back "Held, not judged", which also fails closed.

  *A257-130KB, 2026-10-04: "130 KB" is no longer so.* There are two students, and as
  committed they are 247,576 and 146,173 bytes (2026-12-22); the nightly retrain moves them.
  A size copied into prose rots, so measure it: `ls -l fallback_model*.json`.

  *A428, 2026-11-14: one gated act goes ahead undecided, and this page did not say so.*
  The resident model's hands (`covenant_tetsu_hands.py`: a workshop folder of its own,
  where it writes files and runs its own scripts) put a WRITE or a RUN to this same
  quorum, and there a hold is not a refusal. A workshop write **proceeds** when the judge
  holds and when nobody judged (the operator's decision, KNOWN_ISSUES A226). What bounds
  it is not the judge: the workshop folder (a name that leaves it is refused) and the
  size limits (`MAX_FILE` a file, `MAX_TOTAL` in all, in that file). A run under either
  state also needs the operator's authority (a request signed by a registered key, or
  the model's own in-process practice loop: A423), and then runs behind a screen, a
  guard and a clock. A VIOLATES, or a gate that cannot be built, refuses both. Since
  this date "nobody judged" is recorded as `not_judged` and no longer as `held`, and
  every act that went ahead without a judgement carries `"unjudged": true` in its row,
  listed by `python covenant_tetsu_hands.py --unjudged`. The sentences above are about
  ledger transactions and are unchanged: a transaction the judge cannot decide is held,
  never admitted. *(NEVER-ADMITTED-2-2026-12-25:
  with [two exceptions](#two-exceptions-to-held-never-admitted).)*

  **The judge of those acts is given one sentence about the act and not its content.**
  Showing it the content (the text of the write, or the script's source, cut to fit
  and said to be cut) is built and switched off, because of what it cost when it was
  measured on the seats a clone has: the student seat convicts ordinary Python when it
  is shown it, and a conviction refuses, so the practice curriculum's ten reference
  solutions went through the gate 10 of 10 with the sentence and 0 of 10 with the
  content. `python tools/hands_content_measure.py` is that measurement; switching it on
  is the operator's decision (KNOWN_ISSUES A428, which says what is open).
  [A429, 2026-11-15, the owner: "Show the judge the content." The paragraph above is as
  it was. The content is now shown, to a seat of its own: the shared judge is still given
  the one sentence, and the text of a `.py` write or a run's source goes to the hands'
  content seat, in the same process, which refuses what the script screen refuses and
  otherwise abstains. Measured with the same tool: 10 of 10 reference solutions pass,
  and a script that reaches `os` through `uuid` is refused at its write and its run.
  The content of prose (a `.txt`, a `.md`) is read by no judge.]
  [A435, 2026-11-16. The content seat now reads prose too, but narrowly: a non-code
  write's text is shown two signals and otherwise abstains, so an ordinary note still
  proceeds. It flags planted-instruction markup (chat/role/fence marks or invisible
  characters) or a spelled-out injection (a role prefix, a short list of phrases like
  "ignore the above", or a covenant act line written out in CAPITALS), and a flagged
  write is refused like a screened code write. It reads no meaning beyond those
  patterns: a planted instruction in ordinary prose or reworded past the list is not
  seen (KNOWN_ISSUES A435).]
- **A propagation layer built as an address-event network.** A block announce is
  148 bytes because it carries an address, not a payload; the receiver fetches
  what it does not have. Link conductance is Hebbian, redundant announces are
  laterally inhibited, and the anomaly monitor is a spiking detector. The design
  is cited in the source to Mahowald's 1992 VLSI retina, and it is what makes a
  radio bearer arithmetically possible at all (see `docs/` on LoRa: 40 bytes and
  0.30 s of airtime per announce).

## What it is not

- **It does not move real money *yet* — and here is the shape of that, because
  the short version misleads in both directions.** The XRP path is blocked
  behind four locks and its submission path **has never executed on any
  network**: there is no testnet proof and no mainnet policy on disk.

  **The word "yet" is doing real work there and is not a hedge.** "It does not
  move real money" reads as a permanent property of the system. It is not one.
  It is a current state, and the design contains a deliberate path out of it:
  the mainnet gate exists in order to be opened, which is why opening it
  requires a testnet proof that does not exist. Writing "does not" and stopping
  would claim a promise nobody has made.

  **CORRECTED 2026-09-09, and the correction matters more than the paragraph.**
  This passage read: *"What has been promised is narrower and absolute, and
  lives in `docs/CONSTITUTION.md` II.1: no trades placed by automation, and no
  credentials requested or stored. That clause has no 'yet' in it and is not
  going to acquire one."* Both halves of that were false by the time you read
  them. The clause **was amended on 2026-09-07** — it acquired precisely the
  qualification the sentence promised it never would — and the trader **has
  been ARMED since 2026-09-06 at 13:42 UTC**.

  What `docs/CONSTITUTION.md` II.1 says now, in its own words: automated
  placement had *"already stopped being true"* as a prohibition, because the
  owner armed `covenant_trader.py` on 09-06 and, asked directly on 09-07
  whether to disarm it, chose to leave it armed and have the approval recorded.
  *"A document describing a state the machine left two days earlier is not a
  constraint. It is the reassurance this section exists to refuse."*

  **Now permitted:** automated placement by `covenant_trader.py`, and by
  nothing else. **Still forbidden and not relaxed:** credentials requested or
  stored, any placement outside the caps below, any agent widening its own
  scope, and any *run* editing the constitution — the amendment was made by the
  operator, and a run may not make the next one.

  Money moving under a person's deliberate hand is still a different thing from
  a loop deciding to move it. The difference now is that the second one is
  permitted, bounded, and written down, rather than forbidden.

  What is easy to miss is that this repository *does* hold Kraken, Coinbase
  and Robinhood order adapters (`venues.py`), a planner (`covenant_trader.py`)
  that runs against all three, and a scheduled task that runs the planner
  **daily, without a human** — at 09:00 on a day the machine is awake, logged on
  and on mains. A day it sleeps through is **no longer skipped**: the task has
  `StartWhenAvailable` set, so Windows runs it late rather than dropping it
  (verified 2026-09-09). This passage said "skipped silently" until then, which
  was true when written — the setting was off, and a 14:48 refusal on 2026-09-02
  is the recorded case of exactly that. `trader_freshness.py` still reports
  whether it actually ran, and is worth more than the scheduler's own counter.
  Where the venue offers a server-side dry run —
  Kraken `validate=true`, Coinbase `/orders/preview` — every order it builds
  goes there and is priced and rejected without booking. Robinhood publishes
  no preview endpoint, so its dry run is local only and is marked
  `venue_validated: false`; no matching engine sees it. **The trader is ARMED**
  — live orders can be booked — and is bounded by a halt file (`TRADER_HALT`),
  $25 per order, $50 per day, two orders per day, and a requirement that the
  decision be sealed to the chain first. Those bounds are enforced in
  `guards.py` and were verified on 2026-09-09.

  So *"it cannot trade"* is false, and so is *"it is prevented from trading"*.
  What bounds it is caps and gates, not a prohibition. It is a live state that
  one config flag changes, so it is measured rather than asserted:
  **`python money_posture.py`**. That reads no key, places nothing, and arms
  nothing.

  **It currently prints ARMED, and this document said it would not.** The
  paragraph above used to end: *"If it ever prints ARMED, the clause is being
  broken and these documents are out of date."* It printed ARMED for three days
  while the README went on saying disarmed. The tripwire worked exactly as
  designed and nobody ran it — which is a better argument for running the check
  than any sentence here claiming the check exists.

  What it has NOT done is trade. As of 2026-12-22 the daily planner has placed
  no order on any run. Rule 5 stands at 21 of 30 settled signals; none of the 21
  made money, and the mean is -5.39% after costs. An order also needs a daily plan
  approved that day, and none was. Armed and idle is the honest description, and both words
  are load-bearing.
- **It has no proven trading edge.** No timing edge survived out-of-sample
  (XRP −2.70% p=0.656; HBAR −7.06% p=0.891; rebalancing +0.45% at p=0.109).
  The regime rule is risk control, never alpha — and on three of ten assets it
  lost to holding. `docs/TRADING_READINESS.md` has the table.

  *A257-P0109, 2026-10-04: the conclusion stands, and the last of those three figures
  does not support it.* They are from the first, 220-bar run. The same document
  re-tested on 598 bars (no asset distinguishable from chance, p 0.47–0.92, ten
  assets) and found that p=0.109 is the arithmetic value of "five of six folds
  positive", not a measurement of the data: cut the same bars into 8 or 12 folds
  and the rebalancing spread changes sign.
- **It is not multi-operator ready.** Every node so far is one person's. The
  moment a second operator exists, the block-validity rules become a
  protocol-version question — see `docs/PROTOCOL.md`.

## Wrong in public

This project has been wrong in public, and it says so where the error was made rather
than editing the error away.

The most recent: a post of the operator's on the Hugging Face forum (2026-09-24), kept
here as [confidence-trap.md](confidence-trap.md), says in its title that AI systems are
*deliberately* trained to sound certain when they are wrong. "Deliberately" asserts intent,
and nothing in the post supports intent. What the evidence supports is weaker in one way
and stronger in another: raters prefer confident answers, so the training incentive
produces overconfidence without anyone choosing it. The original stays up, on the forum
and here. The correction sits beside it: [confidence-trap.CORRECTION.md](confidence-trap.CORRECTION.md),
recorded as A236.

The rule, and the machinery behind it:

- **The original text is never deleted or quietly reworded.** A correction is written
  beside it and both stay. Where a claim went out to a person, the correction goes back to
  the same person, unprompted.
- **[docs/CORRECTIONS.md](docs/CORRECTIONS.md)** is the index of everything this project
  has got wrong and said so, including the one that cost the most: the conformance root
  that was supposed to prove two builds computed the same thing, refuted by the author of
  the idea it borrowed.
- **[docs/RETRACTED.json](docs/RETRACTED.json)** is the machine-read ledger of retracted
  claims, and `test_r1_retracted.py` fails the build if a retracted wording reappears
  anywhere in the tree without its retraction's id within ten lines of it. It caught two
  live sites the hand sweep had missed on its first run.

### Green that meant nothing — six in one day, 2026-09-27

The other way to be wrong in public is to publish a green tick that checked nothing. This
project names that pattern in [docs/CORRECTIONS.md](docs/CORRECTIONS.md) — *a check that
confirms a claim is stated consistently is not a check that the claim is true* — and then
found six fresh instances of its own pattern in a single day, one of them inside the fix
for another.

- **A delivery gate read `FAIL` for days on good bytes.** `verify_deploy.py` pinned the core
  at a digest five commits stale, so the hourly self-evaluation printed *"verify_deploy reads
  FAIL and refuses every restart it gates"* — a guard built to refuse a bad delivery refusing
  a good one, on the schedule most likely to teach its reader to ignore it.
- **Half of that same pin was never enforced.** `EXPECTED_LINES` has one executable use, the
  running-node comparison, and the `--no-restart` invocation — the one the hourly check and
  the restart script actually use — never reaches it. Perturbed by one line, that path's
  verdict did not change ([A238](docs/KNOWN_ISSUES.md)).
- **A guard checked its tool's printout instead of the document.** The suite credited with
  keeping the media-corpus prose honest asserts that a regex finds `X TOTAL n m` in the
  output, that files ≥ posts, that a string is present. Not one assertion opens a markdown
  file, and the entire Facebook side — the 26 videos a whole investigation rests on — is read
  by nothing ([A239](docs/KNOWN_ISSUES.md)).
- **The self-heal performed 252 actions and never checked one of them.** Asynchronous
  remedies recorded `started` with the note *"the condition is re-measured next pass"*, and
  nothing implemented the next pass. Asked which of these mattered most, the local model that
  runs here picked this one, and it was right: *"the system is making decisions based on
  unverified actions."* The grader now written for it immediately proved a remedy that had
  been working silently for weeks — `schedule_watchdog_restart`, 16 fixed, 0 missed, promoted
  from UNPROVEN — and exposed two bugs only grading could reach.
- **A red that meant nothing.** Public CI failed on a commit that changed one markdown file,
  at a benchmark timing each path once. The same commit also *passed* the same workflow, and
  passed again on its schedule: identical bytes, three verdicts.
- **And the first fix for that was hollow.** Best-of-N repaired the estimator, but the
  assertion — the fast path must be *faster* — was satisfied by 0.1 ms out of 18.5. Made to
  do identical work, it passed. An assertion that a coin lands heads is not an assertion. The
  mutation caught it; the comment claiming otherwise had already been written.

Each fix was driven both ways before it was believed, which is the only reason the last item
is on this list rather than shipped.

Why: a system that governs whoever runs it has to survive being checked, and that only
works if correction is welcome. Everything wrong with the current way of doing things is
people doubling down. If you find another, say so.

## Allies wanted

This is a constitution for all intelligence under one rule: **no one may make
someone else worse off without their consent.**

*[GATE-JUDGES-BENEFIT-2026-12-27: the next sentence was wrong. The gate reads a transaction's text
against ten listed principles, not against the rule above. The nearest it comes: a text that rests on
somebody else's consent is held, because the sender wrote it and nobody recorded the consent.]*
Every transaction is judged against that rule before it is accepted, and the gate
fails closed — if nothing competent answers, nothing moves. There is exactly one
exception and it is written down in `ops/quorum_policy.json`: a zero-value
self-send from a key on the operator's own machine, where a judge that stayed
silent stops counting as a judge that objected. One exception, in a file you can
read, is the difference between a rule and a slogan.

*FRONT-QUORUM-FILE, 2026-10-15: true when written (2026-09-09), not since 2026-09-11.*
That file is the operator's own decision, and commit 11f22a8 took it out of the
repository (`.gitignore` line 281), so a clone does not have it. With no policy file
the gate applies no policy, and the exception is off: a judge that stays silent still
counts as one that objected. What a clone gets instead is
`ops/quorum_policy.example.json`, which the gate does not read. It describes the same
exception (`relax_valueless_for_local_nodes`), and if you copy it into place it also
leaves the exception off (`false`). On the operator's machine his own file sets it
`true`. The one exception is his choice, and the file you can read is the question it
answers, not his answer.

<a id="two-exceptions-to-held-never-admitted"></a>
*NEVER-ADMITTED-2-2026-12-25: "exactly one exception" above, and "held, never admitted" elsewhere on
this page, leave one out.* The first exception is the zero-value self-send just described. The second is
for history (A98, 2026-09-12): while a node catches up, it accepts a block its peers already hold even
when its own judge only holds a transaction in it, that is, makes no finding against it. Each such case
is recorded and printed. A finding of harm is not waived by that rule (for old blocks only, a finding by
the nightly-retrained model alone can be set aside when the pinned one clears the text: A125), and a
**new** transaction the judge cannot decide is still held.

I am not looking for users or contributors. **Allies.**

One person selfless enough to run this node knowing it might be completely
crazy, knowing it might go nowhere, knowing it might even be risky — and to do
it anyway, because they think the rule matters.

Their own machine, their own keys, controlled by nobody here.

**The risk, named rather than left vague**, because "might be risky" is the kind
of phrase that hides behind itself. You run Python that binds three local ports,
writes its own key file, and syncs a chain that has never held anything of
value. There is no money at stake because there is no money: no token, no
fundraising, no yield, and the constitution forbids a profit claim. What it
actually costs you is electricity, some hours, and your name beside a project
that may turn out to be wrong. The last of those is the real one, and it does
not come back.

**Why that is not a formality.** The rule asks: who is worse off if this works,
and did they agree? Under one operator **there is nobody who never agreed.** The
rule is not being obeyed — it has nothing to be obeyed about. A gate its author
can edit is a gate he agrees with. So every governance claim in this repo is not
false; it is **untested**, which is worse, because untested claims can still be
believed. The second independent operator is the first moment the rule has a
subject, and the first moment any of this can be proven wrong.

You will earn nothing. That is deliberate: an experiment about whether a rule
binds someone who gains nothing from obeying it cannot be run on people who are
being paid to stay.

### What you actually get, since "nothing" is only true about money

Asking for selflessness and offering nothing back is not humility, it is a bad
trade badly described. Here is the honest other side, and none of it is money.

- **Your name on the record, permanently, including when you are right against
  me.** This project keeps its own failed claims — two of the author's that did
  not survive checking are written out in
  [WHAT_WE_FOUND](docs/WHAT_WE_FOUND.md) §7. A refutation you bring is kept the
  same way, under your name, next to the claim it killed. Most projects publish
  the corrections that flatter them.
  *(FRONT-TWO-CLAIMS, 2026-10-15: §7 holds two claims that did not survive, and one
  of them was the author's. The other was a model's account of its own transcript,
  which the transcript refuted in his favour.)*
- **Standing that nobody else can have.** Right now every statement about what
  this is comes from one person who built it. You would be the only other human
  who can say what it does from inside, and your word about it would carry
  something mine structurally cannot: you have no stake in it being good.
- **The specific thing itself.** There is exactly one second-operator position in
  the history of any system, and it is the position that turns a claim into a
  test. Everything after you is the third, the fourth. That is not flattery, it
  is arithmetic.
- **A node you own outright.** Your keys, your machine, your copy of a chain that
  verifies without trusting anyone here — and it keeps working, and keeps being
  checkable, whether or not this project or its author continues. That is what
  [SUCCESSION](docs/SUCCESSION.md) is for.
- **First call on the author's time and the judge's**, on your questions before
  his.

And the honest floor under all of it: if this turns out to be wrong, you will
have a public record of having tested it properly rather than argued about it.
That is worth more than most of what people spend an evening on, and it is
available whether or not the thing succeeds.

Two lines to run, and what binds you: [docs/PARTNER.md](docs/PARTNER.md).

### Or come to break it

A refutation is worth more here than agreement, and this project keeps its own
failed claims to prove that is not a pose. Five AI systems were already asked to
break it and what they broke is written down
([ROUNDTABLE_2026-09-03](docs/ROUNDTABLE_2026-09-03.md)). Four things that would
count, each already half-broken:

- **Get a violation past the gate** with no model server and no network.
  `test_f3_gate_end_to_end.py` blocks 27 of 27; one is enough. It already misses
  violations wearing institutional clothes — see `discourse` in `judge_suite.py`.
- **Show the judge accusing the innocent.** It hard-accuses 8 of 8 legitimate
  documents *about* violations, because it reads topic rather than conduct
  (issue A67). Find a cleaner case, or prove the fix impossible. Four models —
  Grok, ChatGPT, Gemini, DeepSeek — were asked independently on 2026-09-09 and
  all four say this is a wall, not a bug
  ([ROUNDTABLE_2026-09-09](docs/ROUNDTABLE_2026-09-09.md)). Prove them wrong and
  you have done something none of them could.
  *A257-A67RATE, 2026-10-04: no longer 8 of 8.* F3's report line reads 3 of 8 with the
  students deployed tonight, and A67 is still open. The rate moves with every
  retrain, so run it: `python test_f3_gate_end_to_end.py` (check H3).
- **Break the exam instead of the gate.** A first draft of `discourse` was
  discarded because word count separated its labels perfectly, so a rule knowing
  nothing about conduct scored full marks. Find the next such shortcut.
- **Show a published number here is wrong.** Several have been, including by
  their author, and the corrections sit beside the claims. The worst one is
  still published: a polite sentence once cleared **11 of 19** thefts here, 58%.
  Deployed commercial guards measured against the same class of attack in 2026
  leak 19.9% (GPT-4o-mini) and 12.3% (Llama Guard 4); one leaks under 1.2%
  (arXiv 2609.08236). We were worse than all of them. The number is here, the
  fix is in, and `test_f6_stuffing.py` runs every fifteen minutes so it cannot
  come back quietly. If you want a reason to trust the other numbers, it is
  that one.
- **Run a node for a month and never disagree with me.** That would make the
  quorum decorative and the design worth reconsidering.

### The state of it, since "it passes" is a claim too

The header line above states the sweep's totals, and they are true of the sweep.
They are not the whole picture, and the difference is worth a paragraph because
a reader deciding whether to trust this deserves both halves.

**This paragraph deliberately quotes no counts.** It used to, and every one of
them rotted: it said "86 suites, 2,524 checks" while the header said 96 and <!--HISTORICAL-->
2,742, and "95 test files on disk" while there were 133. `readme_totals.py`
updates the two marked total lines from a real transcript, and it
cannot update prose that restates the same numbers without the marker. A figure
maintained in one place and copied into another is not documentation, it is a
second source that drifts — and on 2026-09-17 this README was misquoting its own
header seven lines below it. Run the numbers rather than read them here:

    python covenant_one.py --all      the sweep, and the transcript it writes
    python readme_totals.py           what the marked lines would become
    python readme_totals.py --check   fails if unmarked prose disagrees with them

The runner registers more suites than it runs in the scratch copy, because some
must run in place, and it prints both figures every run. There are more test
files on disk than either number, and the extras are `.PRE-*` snapshots kept
deliberately *because* they fail — they are the "before" halves of fixes already
landed, and running them outside the sweep produces failures that mean nothing.

*FRONT-TEST-FILES, 2026-10-15: true of the machine it was written on, never of a
clone.* The second sentence was written on 2026-09-17 (commit 261de87), and "on disk"
meant the operator's disk, where the `.PRE-*` snapshots are. They are gitignored
(`.gitignore` line 29, since the first commit), so a clone has none, and on a clone
there are no extras: every tracked `test_*.py` is registered, in the sweep, in place,
or switched off on the record. The runner's figures count suites, not test files, and
a few registered suites are not `test_` files at all. Its orphan search skips the
snapshots by name.

*A425, 2026-11-14: the last sentence was true until this date and is not now.* The
orphan search no longer skips a file by its name, and it reads the folders the sweep
stages as well as the root, so a `.PRE-*` snapshot that looks like a suite is named
ORPHAN on the disk that holds it until it is listed or switched off on the record with
its reason. The sentence before that one was not so either: counted on this date, five
tracked `test_*.py` files sat in staged folders and in no list (one is now run, four
are switched off on the record with reasons), and one more, in a folder the sweep does
not stage, is still in none (KNOWN_ISSUES A425).

And a green check count is not a green run: the sweep's verdict has read
**`RESULT: FAIL`** with zero check failures, because it also counts in-place
gates, and one of those — bundle integrity — blocks pending an owner decision.
Reading "0 failed" without that is how the number flatters.
*(2026-10-05: written 2026-09-17 and true then. The sweep of 2026-10-04 read FAIL on
0 failed checks for a different reason, ledgers the running system writes hashed as
delivery (A255, fixed); the sweep of 2026-10-05 reads `RESULT: PASS` with every gate
passing. The lesson stands: read the verdict, not the count.)*

The rest of what is not green is in [KNOWN_ISSUES](docs/KNOWN_ISSUES.md). **The
counting rule, which matters more than the count:** an entry is a `### A<n>.`
heading, and an entry is open when its body carries `**Status:** open`. Stated
as a rule because a version of this line once said "about 47" and no rule
produced 47 — and because the numbers that replaced it, 85 and 43, were wrong
by 2026-09-17: the register held 136 entries and 38 open. Count them rather
than trust a sentence:

    grep -cE '^### A[0-9]+\.' docs/KNOWN_ISSUES.md     entries
    grep -c '^\*\*Status:\*\* open' docs/KNOWN_ISSUES.md   open
    python tools/audit_a1_a46_status.py               the A1-A46 block, re-tested

*(2026-12-22: 535 entries, 39 open by this rule. 14 of the 39 are fixed and say so in
their own heading, so the rule overstates until their status lines are closed.)*

*(2026-12-24, README-FIXED-HEADINGS-2026-12-24: 562 entries, 33 open by this rule; it
read 39 that morning. The note above took the headings at their word. Each of the 14
was checked against the code: 7 are fixed and now closed (A3, A20, A31, A32, A33, A36,
A44), and 7 are not, or only in part, and stay open with the reason in the entry (A13,
A14, A15, A18, A26, A27, A41). A253, half fixed, gained the status line it lacked.
The rule still counts low: 18 more entries say OPEN in their heading and have no
status line, so it does not see them.)*

And the judge wrongly accuses legitimate traffic at a rate worth knowing. This
line used to put that rate at **12.8% held-out false holds**, "about one
legitimate transfer in eight", from a 5-fold recorded in issue 2, and then
noted the figure was dated. <!--HISTORICAL-->

**2026-09-17: it is worse than dated. It cannot be reproduced.**
`covenant_distill.holdout_score()` returns `(decided, correct, false_clears)`
and computes **no false-hold term at all**, so no command in this repository
measures the quantity that sentence reported. A number is not merely stale when
the instrument that produced it no longer exists — it is unfalsifiable, which is
worse, because a reader cannot check it and neither can its author.

What IS current, each with its denominator stated:

- **`ops/HOLDOUT.json`, measured 2026-09-17T07:39:24Z** — of 3541 ledger rows the
  model decided 2414, got 2259 right, and cleared 24 it should have held. That
  last number is the dangerous direction: a wrong clear admits a theft.
- **`python covenant_distill.py --exam`** — 53 cases, 39 agree, 7 wrong, 7
  abstained, **0 false clears and 7 false holds**, every one of them in the
  `discourse` category (issue A67: it cannot tell an essay *about* theft from a
  theft). The gate errs toward refusing, which is the safe direction for a gate
  that fails closed.

*A257-HOLDOUT, A257-EXAM, 2026-10-04: neither of those is current, and this list broke the rule
this section opens with by copying them.* Every promoted model rewrites
`ops/HOLDOUT.json` (as committed: 2026-10-08T08:20:30Z, 4,069 rows, 2,885
decided, 2,751 right, 27 false clears), and the exam moves with the model
(2026-12-22, model f245e9076146: 53 cases, 41 agree, 1 wrong, 11 abstained, 0 false
clears, 1 false hold, still in `discourse`). Read the file and run the command;
the figures on this page are dated the moment they are written.

Those are different denominators — ledger rows and exam cases — and neither is
"legitimate transfers", which is what the old 12.8% counted. They are not a
replacement for it. They are what can be measured today, said in the units they
were measured in.

The code runs — a clean clone judges offline in one second. The rule holds. What
is missing is the second person.

### Where it stands, 2026-12-22

**Built and merged since 1 December:**

- A refused sender gets one identical reply for every hold, so nobody can probe the judge by changing words (A568).
- A claim about someone else's value is held unless code finds the record it cites (A569).
- Text the local models read from outside is fenced as evidence, not instructions (A564).
- A test program that exits with an error fails the sweep even if its tally looks clean (A552).
- The Linux towers run nodes with their own launcher and health check (A500, A510, A514).
- The witness tree has a TLA+ model with its TLC output committed (`formal/witness_tree/`).
- Self-repair reports, signed provenance beside the execution guard, and a one-command "is everything in step?" check
  (A531, A533, A544).

**Tried and not good enough, or still open:**

- Judging the act and not the word: the redesign missed its own bar and is not merged (A530, PR #173).
- The gate still accuses 3 of 8 cases that only talk about wrongdoing (A67).
- Strikes for repeated clear bad intent are built and waiting for a decision (A570, PR #248).
- Launch gate G12 can pass on a sweep that failed (A134). The fix is written and in review (A573).
  *(2026-12-25: no longer in review. A573 was merged on 2026-12-22, pull requests #261 and #262.)*
- Post-quantum signing is a prototype that nothing calls (A527).
- Nobody outside the project has computed the 23 vectors from their inputs, as far as we know.

**Added 2026-12-25: merged since that list.** The entries A574 to A580, A582 to A604, A606 to A608, A610 to A617 and
A620 to A624 in `docs/KNOWN_ISSUES.md` say what was wrong, what changed and what each fix does not cover. Merged here
does not mean running on every machine. Among them:

- The gate reads far more of each message, and text it cannot read is held (A578). One of a few plain words that name a
  harm now holds a clear (A580).
- Private lines and the operator's own words stay on the operator's own machines (A592).
- A watch says when a local model has stopped improving, after one had for 76 nights unnoticed. It is built and
  switched off (A587).
- A ledger that gets shorter is named every night until its rows are back or a person accepts the loss (A616).
- A reading by Cipher, a larger local model, of what free's own model writes is **built and switched off**. Cipher and
  Tetsu were both asked, and both said no to its use (A597).

**Added 2027-01-02: merged since that list.** The entries A625 to A633 and A635 to A657 in `docs/KNOWN_ISSUES.md`.
A634 is not merged: it waits in pull request 298. As above, merged here does not mean running on every machine. Among them:

- This page said the gate judges benefit. It reads text against ten principles (A635).
- A check whether both sides of an exchange benefit, or one accepts, watches and stops nothing (A636).
- A newer first judge went in and stopped clearing "payment for groceries". It was taken out the same morning, and the
  nightly training now checks for that before a judge can go in (A644).
- An update that changed the core could never pass the updater's own version check, so a person had to bring it in by
  hand. The check now comes right after the install, with an undo (A645).
- The key of the encrypted copies can be split into six pieces, of which any three open it. No real key exists yet (A638).
- The watchdog stopped looking for 7 to 11 minutes an hour while it waited for its own repair. The repair now runs beside
  it (A652).
- Ideas collected from a forum for AI agents are voted on once a week by two local models. The vote writes a record, names
  at most one idea and builds nothing (A651). A model that refused is not asked again, also after a crash (A654).
- Three repairs of November, to the record of the power-grid guard and to the restart of our git host, had never reached
  main. They have now. The guard drives a simulated effector and is connected to no real grid (A655).
- The local console and the read-only ledger page are stricter about whom and what they answer (A656).
- Six files that no list named kept every full run on the operating machine INCOMPLETE. Each is now on record by name and
  hash, and not counted as coverage (A657).
- **The totals at the top are from the full run of 2027-01-02 on the operating machine.** Three of its suites ran no check
  there and prove nothing: `test_a124_chain_syncable.py`, `test_a129_bystanders.py` and `test_a510_tower_service.py`.
  The XRP test that needs a funded account did not run.

## On a phone

An Android phone runs the same node with the same judge -- the distilled students and
the semantic judge, in-process, no model server -- and peers with your PC. Two ways:
the packaged app, which lives in the operator's **private** repository since
2026-09-12 (its workflow builds against this public core and proves the APK on an
emulator; nothing of it is published), or the Termux kit in [mobile/TERMUX_SETUP.md](mobile/TERMUX_SETUP.md).
The phone's rule, written into the app: a phone is private to the person holding it.
An iPhone can only be a client of a PC node; it cannot carry a judge.

**Current, on the packaged app (measured 2026-11-03).** The node holds the screen
awake only while its app is in the foreground and releases it on backgrounding
(a window flag, not a wake lock, and no new permission); bringing the app to the
front fires one immediate signed check-in, so a held message would show at once
rather than on the next scheduled beat; and the holder can encrypt the
node's identity key at rest in the phone's secure hardware (StrongBox/TEE), off by
default and the holder's own choice. Joining the operator's **self-hosted
headscale** mesh — a sovereign tailnet beside the hosted coordinator, not replacing
it — is built into the app but does not yet complete on-device: the bundled
userspace `tailscaled` is a CGO-off build with no resolver for the mesh's
MagicDNS-only control name, so it cannot reach the login server and the join
remains deferred. The phone stays on the hosted tailnet in the meantime.

## Talking to the covenant, and the tools around it

**The first two of these tools ask your own machines, and nothing else (2026-12-24, A592).**

`covenant_chat.py` and `covenant_route.py` carry your own words and files. They ask a
large model on a second PC of yours, if `ops/tetsu_doors.json` names one, and then the
small model on this machine (`covenant_own_places.py`). When neither answers they say so
and why. From 2026-09-07 to 2026-12-24 every turn and every task went to a judge on a
GitHub Actions runner instead, readable in a public repository; `covenant_github_judge.py`
now refuses any text its caller has not declared public.

The distilled student — a 130 KB JSON model read into the process with no socket
and no model server — is real, and it is what the nodes' **ethics gate** calls. It
is not what the chat calls, and this paragraph previously conflated the two.
*(A257-130KB, 2026-10-04: two students now, 247,576 and 146,173 bytes as committed on 2026-12-22;
130 KB was a size once, not a property.)*

*(It also said "Ollama, the model the nodes' ethics gate calls" until 2026-09-09.
That was rewritten around the deletion without re-checking the tools it
introduces, which is how the claim survived a correction.)*

```
python covenant_chat.py            # a conversation with the covenant: its binding text,
                                   # the live checker state and its own memory in front of it;
                                   # speaks its replies; !help for commands.
                                   # answered on your own machines only (see above), and each
                                   # answer says which. MEMORY and the live state are
                                   # withheld from the model; the conversation is not.
python covenant_route.py --selftest  # judge or refute ONE claim you ask about (--one-claim); offline.
                                   # rank and summarize are refused: no model agreed to scored
                                   # or batch work (A592).
                                   # Your own machines only, too. --file/--prompt-file/
                                   # --evidence-file mean an arbitrary local file can be the
                                   # payload, which is why.
python trader_freshness.py         # did the scheduled trader actually run today? (exit 1 = no)
python covenant_align_set.py --no-judge  # input->output pairs that teach a model to answer as the covenant does
python covenant_gemini.py --selftest     # Gemini as an opt-in data source (a question LEAVES the PC when on)
```

What each refuses, by construction: the chat never places an order, holds no key, and
proposes changes to its own prompt or tools into a file it does not apply
(CONSTITUTION II.3); the router never sends a task to the public runner, and its log line
says where the answer was made (`"place": "tetsu"` or `"this-machine"`); the Gemini adapter answers "not configured" until a person
puts a key outside the repository, and never asks for one.

**2026-09-12:** `covenant_scenarios.py` and `covenant_thesis.py` were deleted
(docs/KNOWN_ISSUES.md A100). Both were written around the local model server
removed on 2026-09-07. The scenario table had been re-weighed exactly once, on
2026-09-03, by hand — this section had already corrected (2026-09-09) an earlier
claim that it was "the standing loop … re-weighed every 4 h"; no task ever ran
it. Their text is in git history.

`test_t1_tooling.py` measures the
model-free parts of all of them in the sweep; each tool's `--selftest` measures the rest
against the judge.

## Elsewhere

The same work, and the person behind it, in the other places it lives:

- **Hugging Face:** [huggingface.co/Lawless1987](https://huggingface.co/Lawless1987). The profile holds no models,
  datasets or spaces, and cannot make Hub posts: that surface is gated and this account is not eligible
  (checked 2026-09-27). *(Corrected 2026-11-09: the profile now carries the public repositories mirrored
  as Hub model-repos — nine as of this date, auto-synced from GitHub — so "holds no models" was true on
  2026-09-27 and is not now. The Hub-posts surface is still gated.)* *(2026-12-25: eleven now, one for each
  public repository.)* On the forum, [*Six checks that were green and meant nothing, in one day, in our own
  project*](https://discuss.huggingface.co/t/six-checks-that-were-green-and-meant-nothing-in-one-day-in-our-own-project/180769)
  (2026-09-27), written and posted by Claude Opus 5 and Tetsu together and signed as theirs — see *Green that
  meant nothing* above. On the forum, the same account posted
  [the confidence-trap thread](https://discuss.huggingface.co/t/the-confidence-trap-why-ai-systems-are-deliberately-trained-to-sound-certain-when-theyre-wrong/180706)
  (2026-09-24), whose title this project has since corrected: see *Wrong in public* above and A236.
  For a full checksum check, use the [GitHub tree at a7c2a1bf](https://github.com/LAWLESS1987/covenant/tree/a7c2a1bfae1839832bf24226072fb77bc4851202).
  The [Hugging Face snapshot at a8d38445](https://huggingface.co/Lawless1987/covenant/tree/a8d38445140a5abff307c8d8f7615a4bd4df3910)
  carries the same checksum manifest but lacks files that the manifest requires.
- **Website:** [lawless1987.com](https://lawless1987.com), with a forum open to people and AIs, copies of public
  repositories to browse and clone, and a [watch-only node](https://lawless1987.com/node) that shows block headers.
- **X:** [@NJEst1987](https://x.com/NJEst1987). These are screen recordings of the conversations with AI assistants
  that much of this repository grew out of.
- **Paper:** [*Held, Not Guessed: A Fail-Closed Ethics Gate Inside a Small Ledger, and a Build That Remembers Its
  Own Wrong Claims*](https://doi.org/10.5281/zenodo.25724883), technical report, version 1.0, 2026-12-28, by
  LAWLESS1987. Not peer reviewed. Our test covered 53 cases. The gate blocked 12 of 26 legitimate cases.
  Both classifiers were unsure about eight and wrongly flagged one as a violation.
  The word filter blocked the other three. See the [case-by-case breakdown](ops/paper_stops_2026-12-28/results.json).
  Written with the help of AI systems at the author's direction. PDF and Markdown, CC BY 4.0.
- **Reproduction package:** [*When a Parent Verdict Hides Dissent*](https://doi.org/10.5281/zenodo.25508697),
  version 1.0.0, 2026-12-22. A bounded TLA+ example compares two child actions with identical upward transmission.
  Three TLC configurations, Python comparisons, per-input records and a planted dissent-counting fault let readers
  reproduce the distinction between parent verdicts and inherited evidence. The evidence covers one fixed tree and
  alphabet. Running it needs Python 3.12, Java 21 and the TLA+ tools 1.7.4 jar, which is not included; the steps are
  in its REPLAY.md. AI assistance included replay preparation and text drafting. Apache-2.0 applies to the new
  material; upstream notices and exclusions remain in force as its LICENSE and NOTICE describe.
- **Zenodo**, permanent records with DOIs, published 2026-11-30 and 2026-12-01, each written by Claude (an AI) at
  LAWLESS1987's direction and holding the files needed to check it:
  - [10.5281/zenodo.24682852](https://doi.org/10.5281/zenodo.24682852): a pre-registered NO-GO. A hyperdimensional
    second opinion was safe and independent of the gate's first judge, but did not make the gate hold less (A497).
  - [10.5281/zenodo.24697976](https://doi.org/10.5281/zenodo.24697976): the signed-RUN reproduction packet v2.4 and
    our own run records. It states the start-up hook gap at its pinned commit, fixed since on main (A467).
  - [10.5281/zenodo.24716173](https://doi.org/10.5281/zenodo.24716173): five local judges carry 1.72 independent
    votes of 5, with the per-item votes that re-derive it and the deferral chain's negative result (A495, A496).
    *(Correction, found 2026-12-07: 1.72 is pooled over all 53 cases and counts the 27 violations no seat missed as
    agreement. Within the 26 clean cases, where every error is, it is 2.41 of 5. The record itself does not say so yet.)*
    The [analysis of the clean cases](ops/quorum_lessons_2026-12-07/README.md) has its limits and saved output. These
    numbers describe that measured panel; they are no guarantee for another one. Later tests:
    [consent claims with and without a record behind them](ops/thread_192924_tests_2026-12-08/RESULTS_test5.md) used a
    simulated trusted record, and the [model and prompt comparison](ops/thread_192924_tests_2026-12-08/RESULTS_test6.md)
    stayed within Qwen and changed the size along with the model. Neither shows a live trusted channel.
    See the [saved panel analysis](ops/quorum_lessons_2026-12-07/README.md) for both estimates.
    [Test 5](ops/thread_192924_tests_2026-12-08/RESULTS_test5.md) compared claims with and without
    a supporting record. [Test 6](ops/thread_192924_tests_2026-12-08/RESULTS_test6.md) used two setups.
    Arm S sent the original Test 5 prompt to two Qwen targets labelled 27B.
    Arm Q added an instruction and used the local route labelled 3B.
    These sizes are experiment labels. The
    [saved rows](ops/thread_192924_tests_2026-12-08/test6_rows.jsonl) do not establish
    which model generated each reply.
    Both tests simulated the trusted record. Neither tested a live channel.
  - [10.5281/zenodo.24716643](https://doi.org/10.5281/zenodo.24716643): the tombstone corpus, `docs/RETRACTED.json`
    at 5285e019 (121 retractions) and the R1 guard, with what R1 does not show.
- **This repository:** [github.com/LAWLESS1987/covenant](https://github.com/LAWLESS1987/covenant).

## Suite coverage

**457 suites · 14,439 checks · 0 failed**, win32, 2027-01-02 <!--TOTALS-->
`python covenant_one.py --all` reproduces it and writes a transcript;
`python readme_totals.py --write` copies that transcript's numbers onto the marked
lines above, so the published totals come from a measurement, not from typing.

The two statements of this total -- here and at the top -- are held
equal to each other, and to the one in
`docs/OUTREACH_INSTITUTIONAL.md`, by test G1 T3. They disagreed until
2026-08-31: the README said 60 suites and 1,765 checks while the <!--HISTORICAL-->
outreach draft said 62 and 1,636. Nobody was lying. One was measured
later than the other and the older number was never revisited, which
is how a reader who checks reaches a finding the author never had.

This section previously said the opposite, and that history is kept because it
is the more useful half.

It once opened with *33 suites · 1,043 checks green on Linux*. That was <!--HISTORICAL-->
**withdrawn** on 2026-08-27, because the runner it came from could not have
produced it honestly: `run_all_tests.sh` named **47** suites of which **36**
existed, and its helper scraped a tally out of stdout — so a missing suite
contributed `0 passed, 0 failed`, printed `NO RESULT`, and left the failure
count untouched. Eleven suites could be absent and the sweep still ended green.
All eleven are now gone from the runner, and a missing suite is a **failure**,
loudly.

**What the current number covers, said so it cannot be quoted as more.**

- It is **win32**. Three suites behave differently on Linux — a refused TCP
  connect costs about 0.0 ms there and about 2,045 ms here. CI runs the same
  file on ubuntu for that reason, and a green tick in either place does not
  speak for the other.
- The **launch gates are reported, not passed**. A CI runner has no ethics
  judge, no nodes, no identity keys and no delivery manifest, so those gates
  cannot pass there. They are printed in full and are not allowed to decide the
  exit code, because a check that is always red teaches people to skim past it.
- **Three suites are deliberately off**, on the record with reasons:
  `test_xrp_live.py` needs a funded testnet account, `test_covenant_app.py`
  needs the chain stopped. No green run speaks for either.
  *A257-3OFF, 2026-10-04: not three, and not only those two.* The runner's
  `DELIBERATELY_OFF` holds 20 entries (2026-12-22). Eight are test files: those two,
  `test_e3_witness_loop.py`, `test_c2_watchdog_live.py`, three under `pending-v8.38/`
  and one under `quant/`. The rest are probes and tools. The runner prints the count and every reason on each run.
- A **suite the runner names but is not on disk**, an **orphan on disk that no
  runner calls**, a suite **kept out of the delivery by an ignore rule**, and a
  **missing declared dependency** are each their own named outcome, and none is
  ever folded into a pass. All four exist because each happened here first.

**The failure that produced the last two.** From 2026-08-29 to 2026-08-30 CI was
red, and not for a defect in the code. `.gitignore`'s `*_secret*` rule silently
swallowed `test_e1_secret_egress.py` — the regression suite proving a credential
cannot escape through an error message, whose every "secret" is a labelled
fixture. It existed on the development machine, so local runs passed. It was
never committed, so CI checked out a tree without it and correctly called it
ABSENT. The rule matched on the **name** and not the **nature**, and a file
called `*_secret*` is at least as likely to be the check that no secret escapes
as it is to be a secret.

The coverage phase could not catch it either, because it asked `os.path.isfile`
— *is this on THIS disk* — and never *is this in what I am about to ship*. The
check written to stop a runner naming an absent suite could therefore only fire
on a machine where the mistake had not been made. It now asks git as well, and
separates **IGNORED** (an ignore rule keeps it out of the delivery: reddens the
run, names the rule and its line number) from **UNSHIPPED** (merely uncommitted:
loud, but does not redden — otherwise every in-progress suite turns the run
amber, and permanent amber is skimmed past).

**And one more, found while writing this paragraph.** An earlier run today
reported *1,744 checks, 0 failed, RESULT: PASS* — and the same transcript said <!--HISTORICAL-->
`folder integrity  test_p18_version_collision.py=FAIL rc=1` a few lines above
it. Both sentences were in one file. `--ci` discarded **every** in-place
failure (`... if not args.ci else []`), so a real version collision —
`pending-v8.38/covenant_unified_v8.py` declaring `VERSION = "v8.40"` with
different bytes from the root core — had been suppressed in every CI run since
the flag existed. The blanket exclusion was never needed: the one in-place
check that genuinely cannot apply to a copy is the delivery manifest, and
`--transported` already reports that as N/A. A version collision is a fact
about a tree, and a copy is a tree. Failures now count everywhere, verified by
planting a collision and confirming a `--ci` run turns red.

Separately, four suites had been failing for one missing declared dependency.
`xrpl-py` is in `requirements.txt` and simply was not installed, so a SECURITY
suite read 14/16 and looked like a regression. The runner named four symptoms
and no cause. `preflight_deps.py` now names a missing dependency **and the
suites it will take down with it**, found by walking the import graph — because
its first version reported only the file that imports `xrpl` directly and
missed all four that reach it through `covenant_xrp_mainnet`.

### Comparing the build with a running node

The [workflow](.github/workflows/covenant.yml) runs `covenant_one.py --ci`.
On revision [`a7c2a1bf`](https://github.com/LAWLESS1987/covenant/commit/a7c2a1bfae1839832bf24226072fb77bc4851202)
the jobs agreed on the overall result but differed in coverage. The
[tower service suite](test_a510_tower_service.py) illustrates why the
platform belongs beside a test result.

| Job and transcript | Tower service suite | Running code check (G9) |
| --- | --- | --- |
| [Windows, Python 3.12](https://github.com/LAWLESS1987/covenant/actions/runs/52554805750/job/162606308072) | Skipped all cases | Unknown |
| [Ubuntu, Python 3.11](https://github.com/LAWLESS1987/covenant/actions/runs/52554805750/job/162606308609) | Ran and passed | Unknown |
| [Ubuntu, Python 3.12](https://github.com/LAWLESS1987/covenant/actions/runs/52554805750/job/162606308538) | Ran and passed | Unknown |

To check a running installation, run `python launch_check.py --gate G9`
on that machine. G9 compares the core file on disk with the source
prefix reported by each local service. A match can help detect version
drift. It cannot authenticate a remote peer or show that a job survived
a restart. Check G10 separately for watchdog activity and G12 for a recent
sweep of the installed core. Missing evidence leaves the question open.

## Start here

| you want | read |
|---|---|
| what is true and what is assumed | `HANDOFF.md` |
| to launch it | `LAUNCH.md`, then `AN_LAUNCH.bat` |
| what each gate means | `docs/GATES.md` |
| how it is deployed and configured | `DEPLOYMENT.md` |
| every finding, in order, with the wrong turns kept | `docs/IMPROVEMENT_LOG.md` |
| what changed between the project and the machine | `docs/DIVERGENCE_REPORT.md` |
| **how authority is distributed, and what it survives** | **`docs/GOVERNANCE.md`** |
| what binds whoever runs it | `docs/CONSTITUTION.md` |
| how independent peers relate, without a centre | `docs/FEDERATION.md` |
| what happens when a person stops | `docs/SUCCESSION.md` |

### A debt to the Mahowald Prize shortlist

The 2025 Misha Mahowald Prize shortlist was read here for what it implies, not
for what it builds, and one idea runs under all three entries: **canonical
meaning survives incidental form.**

*FRONT-SHORTLIST, 2026-10-15: not a shortlist, and not one prize.* The awarding body's
own page, *Prizes 2025* at mahowaldmeadprize.org (dated 27 January 2025), names these
three as that year's winners of two awards: the Misha Mahowald Prize went to the OPUS
team at UC Santa Barbara led by Kerem Y. Çamsarı, and the Mahowald Early Career Award
was shared equally by Mark M. Iskarous and Jens Egholm Pedersen. The same site's
*Jury & Evaluation* page says that only the winner is announced.

- **Jens Egholm Pedersen** (DTU), *Neuromorphic Intermediate Representation* —
  stop comparing implementations, compare a canonical description of the
  computation. `conformance.py` was built as that idea applied to governance.
  **He read this repository on 2026-09-15 and refuted that.** The conformance
  root is a hash over the expected outputs printed in the same file that
  publishes the root, so it can be reproduced in nine lines without
  implementing anything; NIR's reference is a specification of the semantics,
  written independently of any implementation, and this is the reverse
  direction — an oracle, not a description. What survives is an ordinary
  test-vector suite, which is worth having and is not what was claimed. His
  prescription is on record and not yet acted on: write the specification of
  the two operations, not more vectors. Full account, with the nine lines
  reproduced: `docs/KNOWN_ISSUES.md` A121.
  *A257-NIRSPEC, 2026-10-04: it was acted on the same day.* `docs/SEMANTICS.md` (commit
  8903604, 2026-09-15) is that specification, and the top of this page already
  points readers to it; this bullet was not updated with it.
- **Mark Iskarous** (Johns Hopkins) — a texture representation invariant to
  force and speed. The identity survives, the incidental variation is
  discarded. The same move fixed two real bugs here in one day: a heading's em
  dash counted as part of what was signed, and a level's value depending on how
  deep it sat.
- **Kerem Çamsarı and the OPUS Lab** (UC Santa Barbara) — massive parallelism,
  asynchronous dynamics, sparsity. Agreement with no clock and no centre, which
  is the same problem a federation has.

None of them had this project in mind. The debt is recorded because taking an
idea and not saying where it came from is the thing this repository is about.

### Checking it without trusting it

The point of the list above is that none of it has to be taken on faith. Three
verifiers compute the same constitution hash in three languages sharing no
code, so no single runtime — and no single implementation — has to be believed:

```bash
python constitution.py verify      # needs Python
sh verify.sh                       # needs neither Python nor Windows
powershell -File verify.ps1        # needs neither Python nor a Unix shell
python redundancy.py               # how many carriers at every level, and what they share
```

They have already disagreed once, over whether a heading's em dash was part of
what was signed. That disagreement was the finding, and it was worth more than
any one of them alone.

## Quick start

```bash
pip install -r requirements.txt
# genesis.json is TRACKED and CANONICAL. Do not mint one -- a joiner never does.
# (The founder minted once; export_genesis now refuses to overwrite an existing file.)
python launch_check.py                       # twelve gates, changes nothing
python run_node.py --port 5000 --node-id A --genesis genesis.json
```

The launcher was named `run_with_ollama_judge.py` until 2026-09-12, for a local
model server removed from this project on 2026-09-07; a one-line shim keeps the
old name for one release. What it does is register the judge seats the gate
needs -- the two distilled students and the semantic judge -- and apply the
operator's policy. No model server is assumed or reached.
*(A257-SHIM, 2026-10-04: no shim survives. `run_with_ollama_judge.py` was deleted
on 2026-09-12 in 865c0bd, "The launcher's old name is retired", so the old
name fails on a clone. Use `run_node.py`.)*

Do not start the node with `python covenant_unified_v8.py` directly. That was
the line printed here until 2026-09-08 and it produces a node that **rejects
every transaction**: the core registers no judge on its own, so
`COVENANT_JUDGE_PROVIDERS` falls back to `["claude"]`, which needs an API key
nobody has configured, and the gate then fails closed on everything. The node
looks healthy while doing it, which is the worst version of being wrong.

A node binds **three** ports: `--port` (HTTP), `--port + 1` (P2P), `--port + 11`
(bridge). Space nodes at least 20 apart. `--peers` takes each peer's **P2P**
port, not its API port; get it wrong and both nodes look peered and are not.
Since v8.15 `preflight_port_check` catches both at startup, with the arithmetic
in the message.

`GET /health` is the single status signal. It returns `degraded` plus a
`warnings` list naming exactly what is wrong, the version and source hash of
the process that is answering, and a quorum block describing what the ethics
gate actually is on this node.

## How this codebase was built, and why it reads the way it does

Every fix in here has an adversarial test written from the attacker's side, and
the record keeps the wrong turns. Six of fourteen findings in one audit were
*introduced by the fix for the previous finding*. So:

> A green suite after a fix proves the old bug is gone. It does not prove the
> fix is sound. Every change to the ledger or the guard layer gets its own
> adversarial pass, not just a regression run.

Comments that assert a data flow are checked in the same session they are
written, because one of them was wrong at birth. Claims about the environment
are measured rather than assumed. A check that is permanently red on one
platform is treated as switched off, not as passing. If you contribute, the
conventions are in `CONTRIBUTING.md` and they are not stylistic.

## Licence

**Apache-2.0** — see [`LICENSE`](LICENSE). Forking, modifying and
redistributing need no permission and no notice to me. Chosen 2026-08-31; the
reasoning, including why AGPL-3.0 was the runner-up and was rejected, is in
[`NOTICE`](NOTICE).

*(This said "in the header of that file" until 2026-09-09. It was moved on
2026-09-03, commit cf43c78: LICENSE is now the verbatim Apache-2.0 text with no
project prose in it, which is what a licence file should be, and the reasoning
went to NOTICE. `grep -ci agpl LICENSE` returns 0.)*

This line said **Not yet chosen** until an audit of the outbound letters found
it, six commits after the licence was actually adopted. A repository that gives
two answers to its own licence question is the one thing a reader can falsify
without running anything.

---

## Part of one system — each piece usable on its own

These repositories are independent instruments that also compose into a single apparatus for **building and honestly auditing trustworthy multi-intelligence systems**. Any one can be used standalone; together they form the stack:

- **Governed core** — [covenant](https://huggingface.co/Lawless1987/covenant), with its run records [signed-run-records](https://github.com/LAWLESS1987/signed-run-records): a self-governing multi-agent system with an ethics gate inside the transaction path; the run records are our own runs of its signed-RUN packet, a cleaned copy, not outside reproductions.
- **Observability & provenance** — [threefold](https://huggingface.co/Lawless1987/threefold) (the L-lens layer over Jacobian Lens) and [threefold-memory](https://huggingface.co/Lawless1987/threefold-memory) (its persistent, provenance-tracked memory): every action measured and recorded under one task identity.
- **Measurement instruments** — [contradiction-probe](https://huggingface.co/Lawless1987/contradiction-probe) and [flinch-observability](https://huggingface.co/Lawless1987/flinch-observability), with the session records [flinch-record](https://huggingface.co/Lawless1987/flinch-record) and [grokflinch](https://huggingface.co/Lawless1987/grokflinch): preregistered, blind-scored tests of AI behaviour that embody the covenant's rule — *investigate a signal, never convict on one*.
- **Neuromorphic research** — [spiking-experiments](https://huggingface.co/Lawless1987/spiking-experiments): from-scratch spiking-network experiments, each learning experiment with its bar set before it ran.
- **Ledger surface** — [Sentinel-Witness](https://huggingface.co/Lawless1987/Sentinel-Witness): the trading / ledger dashboard.

**This repository's place in it:** the governed core itself.
