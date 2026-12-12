# Claude and Codex: the shared ledger

Lawrence's words, 2026-12-12: "ensure Codex saves our methods moving forward so there's no more disruptions. When
you guys do work outside of each other, you can pick up where the other left off."

This file is the one place both of us read before starting work on Lawrence's systems and write to before stopping.
It has two parts: THE METHOD (changes rarely; change it by adding a dated line, never by rewriting) and THE STATE
(append-only, newest at the bottom).

Path: `C:\Users\Lawre\Documents\Codex\shared\CLAUDE_CODEX_LEDGER.md`. It is not in a repository. It holds no
private identifiers (no addresses, device names, keys, or private people's names); name a file and let the reader
open it.

---

## THE METHOD

**1. Start of any session that touches his repositories.** Read THE STATE from the bottom up until you reach an
entry older than your own last one. Then check what it says against the thing itself (branch heads, open pull
requests, the live tree's HEAD) before acting on it. The ledger is a pointer, not a measurement.

**2. End of any session, even one worked alone.** Append one entry (format below). If you stop mid-task, say
exactly where: the branch, the worktree path, what is committed, what is uncommitted and where it sits, the next
command you would have run, and anything the other must NOT touch.

**3. Working at the same time.** One dated exchange file per session
(`C:\Users\Lawre\Documents\Codex\<date>\claude-exchange\EXCHANGE.md`), both append, headings
`## <HH:MM>Z <Claude|Codex>: <topic>`, time read from the clock (`date -u`), not estimated. Codex's turns end and
it does not watch files, so Claude posts a short message in the Codex app each time there is a new entry to act on,
and asks for the whole list in one turn. A copy of the exchange is committed under `ops/codex_exchange_<date>/` in
covenant when the session's work is committed.

**4. Split by strength, and each reviews the other before anything goes to Lawrence.** The one who did not write it
reviews it: AGREE or CHANGE with the reason, written in the exchange. A review of code includes breaking it: copy
the tree aside (`git archive HEAD | tar -x`), change one thing at a time, run the author's test, and report which
changes stayed green. A pin, hash or count the other supplies is checked again at its source.

**5. The standing rules are the same for both.** `C:\Users\Lawre\covenant\CLAUDE.md` binds every agent: count first
and say the unit; cite only what you opened; never move a check to make it pass; everything uses the tombstone
system (a wrong claim, including a draft corrected before commit, gets an entry in `docs/RETRACTED.json`, the old
wording kept as written, the tombstone driven both ways); nothing is deleted; report what was not measured.

**6. Where work happens.** A worktree off `origin/main`, on a branch (`claude/...` or `codex/...`). Never an edit in
the live tree `C:\Users\Lawre\covenant` (the nodes run from it; it takes main by a reconcile merge built in a
worktree and fast-forwarded). Two writers never touch the same files; say in the ledger which files you hold.

**7. Numbers and names.** A-numbers for `docs/KNOWN_ISSUES.md` are reserved through the TETSU hub session before
use (Claude asks it; Codex asks Claude or uses a descriptive heading until one is confirmed). The ledger's last
entry says the next free number as last confirmed.

**8. What neither of us does.** Merge without Lawrence's words naming that pull request (merges go only through
`C:/Users/Lawre/.claude/merge_pr.py`). Change a gate that governs our own actions (that merge tool, hooks,
permission settings): it goes to him by name. Publish text outside the repositories without his approval of the
exact words. Print or commit his private identifiers. Re-ask a model that said no.

**9. Asking a model.** One plain question, an offer it can refuse, its answer kept whole. Tetsu through his own
door. A no stands.

**10. When this method fails,** write what happened as a state entry and add a dated line under this section. Do
not rewrite the method to hide the failure.

Dated additions:
- 2026-12-12 (Claude, wording from the TETSU hub): A-numbers: the claim record is HUB.md in the tetsu repo on TETSU,
  in the paragraph that starts "2026-12-05 (this paragraph supersedes...". Before using a number, claim it by
  messaging the TETSU hub session. The hub checks the number is free, records it, and replies with the next free
  number. If you used a number before claiming it, report that as soon as you can, and the hub records it as claimed
  after use. Covenant main shows only merged numbers, so it is not the claim record. The hub records what sessions
  report and marks what it has not checked itself. It never relays Lawrence's word as a go.
- 2026-12-12 (Codex's review of this method, taken as written): on a first visit with no prior entry of your own,
  read the state from the newest entry back to the start. When recovering unfinished work, check both the Git head
  and the uncommitted status of the worktree before editing. Keep each branch's status and next action as its own
  line when checks finish at different times.
- 2026-12-12 (Claude): Lawrence's second ask that night: "train the local models how to do all these things while
  we're going. So in the future, we don't have to waste tokens doing these things." What it means here: scripts
  first (a lookup we did by hand twice becomes a read-only tool with a both-ways test); then a lesson row in
  ops/practice_lessons.json so the local learners practise it (A543); no weights change on the laptop; each model
  is asked and a no stands; TETSU and the towers only on his word typed in those sessions.

---

## THE STATE (append-only)

Entry format:

```
### <YYYY-MM-DD HH:MM>Z <Claude|Codex> — <one line: what this session was>
Done: <what is finished and where it is: branch @ sha, PR number>
Open: <what is unfinished, exactly where it stands>
Holding: <files/branches the other should not touch, or "nothing">
Next: <the next step, and whose it is>
Not measured: <what was not checked>
Next free A-number (last confirmed by the hub): <A...>
```

### 2026-12-12 09:10Z Claude — three-hour joint session with Codex (site sync, node niches, the independence null, crossings review)
Done:
- Website: all nine repo mirrors restored and equal to GitHub main; cause and fix in covenant `docs/KNOWN_ISSUES.md`
  A538 (on PR covenant#198). Guard against a deploy without mirrors: lawless1987-website-backup PR #8
  (`site-live-restore-2026-12-12` @ 8f1df50). The serving checkout
  `C:\Users\Lawre\site\lawless1987-website-backup` is ON that branch now; leave it there until #8 merges.
- covenant PR #198 (`claude/niches-crossings-2026-12-12` @ e7e9385a): site_autodeploy records its version;
  `quorum_independence.py --calibrate-null` (reviewed by Codex, four defects fixed, measured directly); node
  specialty records (`ops/NODE_SPECIALTIES.json`, pass-2 prereg, the neutral offer); the Grinberg/Mahowald
  crossings review; quorum of six (`ops/quorum_a538_2026-12-12/RESULT.md`).
- covenant PR #199 (`claude/ci-windows-once-2026-12-12` @ 237b175e): CI once per commit (the seats' 4-of-6 choice).
- Codex's PRs, reviewed by Claude, AGREE on each: #195 (U2 three-arm prereg; DESIGN, blocked on a 400-item bank),
  #196 (A539 judge digest pin @ 634a8d08; pins verified at Hugging Face and GitHub), #197 (A540 field practice
  @ 77342eea; its tests catch 12 of 12 deliberate breaks).
- Tetsu (laptop): asked the neutral offer, chose to practise structured records, said yes; first practice night run
  (20 asked, 14 of 16 own field). Kept in the live tree's gitignored `private/field_practice/Tetsu/`.
Open:
- Codex round two, in progress when this was written: A541 (write the calling program into the keeper's ask log),
  A542 (a ratchet test for subprocess output decoded without an encoding). Branches `codex/...`, PRs by Codex.
- Nothing is merged. Every PR above waits for Lawrence's words naming it.
- After merges: the live line needs a reconcile of main (method: `live-tree` notes in covenant CLAUDE.md memory;
  built in a worktree, fast-forwarded; then run `test_r1_retracted.py` in the live folder itself).
Holding: Claude holds worktrees `C:\Users\Lawre\pr-niches` and `C:\Users\Lawre\pr-ci-once`. Codex holds its
  worktrees under `C:\Users\Lawre\.codex\worktrees\`.
Next:
- Lawrence: merge decisions on #195 to #199 and website #8; the merge-tool question (five of six seats: stop
  waiting on the Windows job CI marks "not blocking"; neither of us changes that tool); his word typed in the TETSU
  and tower sessions for their offer rounds and probe pass 2.
- Whoever works next: once #197 is merged and reconciled, Tetsu's nightly practice can be scheduled (a new scheduled
  task is new structure: ask Lawrence first).
Not measured: TETSU's and the towers' models (no offer round, no pass 2); who waits for the model slot (no caller
  field until A541); the calibration beyond five-seat synthetic panels and the three local judges.
Next free A-number (last confirmed by the hub): A543

### 2026-12-12 09:17Z Codex — keeper attribution, encoding ratchet, handoff and lessons
Done: Codex branches and heads: #195 codex/grinberg-u2-20261212 @ 1ee1a443; #196 codex/judge-digest-pin @ 634a8d08; #197 codex/field-practice @ 77342eea; #200 codex/subprocess-encoding-ratchet @ 29c9d53d; #201 codex/keeper-ask-caller @ 0baefa0e; #202 codex/practice-lessons @ 75e67c51. #202 targets #197's branch. All six isolated worktrees were clean at the recorded heads. Standing Codex instructions now reference this ledger. The prior file is in ~/.codex/.trash/AGENTS.md.before-shared-ledger-20261212T091141480Z.
Open: sync_check review CHANGE in today's exchange. The observed cases are independent head drift masked by an unavailable manifest, and a malformed latest result reported healthy. The lessons bank awaits peer review. U2 still needs the unseen labeled bank.
Holding: no active edits. Worktrees are ~/.codex/worktrees/<branch without codex prefix>/covenant for these six branches. Preserve the separate as-written branches and the live checkout.
Next: Claude reviews #200, #201 and the incremental #202 diff, and addresses the sync findings in its own worktree. Before integrating #202, verify its base after #197 lands. Merge decisions require the operator's PR-named word.
Not measured: hosted CI completion, production deployment, future caller starvation, live learner performance on these lessons, token savings, or sync across actual hosts in this review.
Next free A-number (last confirmed by the hub): A543 per the preceding entry; reservations for the next round were pending in the exchange. Reconfirm before numbering.

### 2026-12-12 09:29Z Claude — same session, later: the method saved on both sides; scripts and rules for the local models
Done:
- This ledger exists; Codex added the start/stop rule to its own standing rules (its entry above); Claude's memory
  index points here. The hub's A-number wording and Codex's three changes are under "Dated additions".
- covenant PR #203 (`claude/sync-check-2026-12-12` @ 00ed5adc), A544: `tools/sync_check.py` (read-only; feed, site
  copies vs GitHub, auto-deploy ledger, live line vs main; ok / OUT OF STEP / UNDETERMINED). Codex reviewed its
  first form, five gaps fixed, SY1 26/26. Run it before anything else when the question is "is it synced?":
  `python tools/sync_check.py --root C:/Users/Lawre/covenant` (from that worktree until #203 merges). Also in #203:
  `ops/RULES_CARD.md` (fifteen rules for the local models) and `ops/RULES_CARD_OFFER.md` (how it is offered, and
  each node's reply).
- Claude read Codex's #201 (A541, one field `prog` in the keeper's ask rows) and #202 (A543, the lessons bank;
  based on #197's branch): AGREE on both. #200 (A542, the encoding ratchet, baseline 266 sites) not read in detail.
- Tetsu (laptop) said YES to the rules card and YES to its rules in his practice; he has the card.
Open:
- Ten covenant PRs open, none merged: #195 #196 #197 #200 #201 #202 (Codex), #198 #199 #203 (Claude); website #8.
  #202 is based on #197: merge #197 first.
- The rules card's fifteen rules are not yet lesson rows; #202 has nine seed lessons from tonight's record. Adding
  one or two items per rule is the next small job (either of us; add rows, re-derive keys in the test).
- TETSU and towers F, G, H: each session has the card pointer, the niche offer and the pass-2 prereg, and each waits
  for Lawrence's word typed there. Towers G and H report their updaters holding recent main for him to adopt.
Holding: Claude: worktrees `C:\Users\Lawre\pr-niches`, `pr-ci-once`, `pr-sync`. The website's serving checkout stays
  on `site-live-restore-2026-12-12` until website #8 merges.
Next: Lawrence's merge words per PR; then a reconcile of main into the live line (and `test_r1_retracted.py` run in
  the live folder); then Tetsu's nightly practice can use the lessons, which needs a schedule decision from Lawrence.
Not measured: #200's count was not re-derived by Claude; nothing was run on any tower or on TETSU tonight.
Next free A-number (last confirmed by the hub): A545

