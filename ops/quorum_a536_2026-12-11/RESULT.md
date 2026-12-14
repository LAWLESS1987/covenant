# Quorum A536, 2026-12-11: Codex's handoff and what was done with it

His words: "Use the quorum to come with a consensus, and once you figure it out, push across the systems."

**The packet** (packet.txt, 3,906 characters, opsec scan 0 hits) put nine decisions (D1-D9) and a merge-order question
(Q10) to every seat in the same words. It carries the decisions, not a draft.

**Seats: 9 counted.**
- Local: Cipher and Cael (27Bs through the consult door, Cael under its 4,096-token window, not marked cut) and Tetsu
  (fresh=True; the first ask got 503 from a busy door, the second answered).
- Outside, through his browser: Gemini, DeepSeek, Claude on claude.ai, Tien, Conscious Ledger, and Grok on X as the
  fresh reader (typed with voice mode off).
- Not counted: ChatGPT. Its composer held another session's unsent 8,373-character draft, so the seat was skipped and
  the draft left as it was.
- The local answers are in local_answers.json. The outside answers are summarized below; their threads stay on the sites.

## Votes

| | Gem | DS | Claude | Tien | Ledger | Grok X | Cipher | Cael | Tetsu | agree |
|---|---|---|---|---|---|---|---|---|---|---|
| D1 history not rewritten; records by clean PR | A | A | A | A | A | A | A | A | A | 9/9 |
| D2 door address from config; tip redacted | A | A | A | A | A | A | A | A | A | 9/9 |
| D3 false import claim tombstoned; live line fixed | A | A | A | A | A | A | A | A | A | 9/9 |
| D4 a name redacted at the tip, history kept | A | A | A | A | A | A | D | D | A | 7/9 |
| D5 two unknown uncommitted edits left alone | D | A* | A* | A* | A* | D | D | D | D | 4/9 |
| D6 parser test with a rebuilt reply | A | A | A | A | A | A | A | A | D† | 8/9 |
| D7 publisher commits only the task's files | A | A | A | D‡ | A | A | A | A | A | 8/9 |
| D8 optimization PRs | A | A | A§ | A | A | A | A | A | A | 9/9 |
| D9 security items left to the operator | A | A | A¶ | A | A | A | A | D | D∥ | 7/9 |

\* "agree, with a deadline": copy the diffs out now and give the operator one decision.
† Tetsu read the mutations as red checks to remove ("the parser should be fixed to avoid red checks").
‡ Tien: not as is; the shared audit log can still carry earlier unpublished lines.
§ Claude: hold the merge until the skipped git call is explained.
¶ Claude: agree they are his, disagree with handing them over unranked.
∥ Tetsu's DISAGREE says the items "should be done by the operator", which is the decision as made.

## Changes the seats asked for, and what was done

- **D3, from Claude on claude.ai: check importlib, runpy and string-built imports, not only import lines.** Done. It
  found a real error in my own evidence: covenant_immune.py, which the nodes import, loads verify_bundle with
  importlib.import_module, and runtime_import_set matches only `covenant_*` names, so it could not have seen it.
  Tombstoned as A536-VB-LOADED-2026-12-11 and restated beside each of the four sentences. Driven both ways.
- **D2, from Tien, Ledger and Cael: test the helper's fail-closed path.** Done: CD1-CD3 in test_a536_niche_parser.py.
  A mutation that returns a default instead of raising turns CD1 red (9/10); restored, 10/10.
- **D6, from Claude, Tien and Ledger: mark the fixture synthetic.** Done, in the fixture's name and its check's name.
  The loop already keeps every raw reply whole (v4), so a real failing reply from tower G can replace it.
- **D7, from six seats: close the shared audit-log path.** Done differently from the words, in threefold #9
  (0b6fae4). The audit log is a hash chain: each line carries the previous line's hash, so publishing only this
  task's lines would break the public chain wherever an earlier unpublished line was left out. It goes out whole,
  and every line the publish adds must hold only the store's metadata fields (action, agent, at, content_sha,
  name, prev, sha256). Any other field refuses the publish and nothing is pushed. Tested both ways (the check
  removed: red), 23/23.
  *Corrected before commit (A536-QUORUM-D7-DRAFT-2026-12-11):* the first draft of this line described the filter
  the seats asked for, which was not built.
- **D8, from Claude, Tien and Ledger: say what the skipped call guarded, and test that other folders still get it.**
  Done in both PRs: the skipped `git ls-files` ran only on folders the audit itself had just created with mkdtemp, which
  hold no tracked file, so it always fell through to the walk. A new self-test checks that a real repository still gets
  its git listing and an audit scratch folder does not; each of two mutants fails its own check. Five runs each,
  medians: mutual-benefit-collective 21.0 s on main, 12.7 s with the PR (116 checks); collective-intelligence-study
  2.1 s and 0.7 s (60 checks). Both scripts were run from inside the repository; a first timing of main's copy run
  from the temp folder gave 17.6 s and is not used.
- **D9, from Claude, Ledger and Tien: rank them.** Ranked for him: (1) a production signing identity for the phone app;
  (2) secret scanning, push protection and required checks on public covenant; (3) bind the services to the tailnet
  interface and narrow the firewall rule; (4) pin the judge's model revision and digests.
- **D1, from Gemini and Ledger: make the live line unpushable.** Already measured true: the pre-push guard refuses it
  (rc 1, 77 hits). From Claude and Tien: an encrypted backup off the laptop. That needs a key and a destination he
  chooses, so it goes on his list.

## Where the majority was not followed, and why

- **D5: five seats said retire the two files to .trash now.** All nine agreed on keeping the diffs outside the tree
  now, and that is done (.trash/A536-D5-DRAFT-EDITS-2026-12-11 in the live folder: both diffs, full copies, hashes, the
  files untouched). Restoring the files is an edit inside the live tree, which his standing rule forbids. The draft
  also carries hardening that main has in a reviewed form; reverting it before the reconcile would take that out of the
  running tree. Claude on claude.ai named both points. Found while checking: the edits were already dirty before
  11:23Z on 12-05, and the 06:30 timestamp is the adopt tool restoring the tree; their author is not recorded. So it is
  put to him as one decision.
- **D4: Cael said scrub the name from history before any push.** The live line is never pushed (D1, 9/9), so history
  there is not a publication. Cipher said keep it if the person is public. Seven seats said: keep the redaction, ask
  him. It is on his list.
- **D9: Cael said bind the services to the private interface now.** That is a firewall and system change, which is
  his to make.

## Merge order (Q10)

Most seats put the publisher fix first, then the records PR and the door helper, then the parser test, with the
optimization PRs last. Nothing merges into the live line until D5 is settled.
1. threefold #9
2. the records PR (A536)
3. covenant #189 and Codex's #184-#188 and #190, each green on its own
4. collective-intelligence-study #3 and mutual-benefit-collective #62

Every merge waits on his words naming the PR.
