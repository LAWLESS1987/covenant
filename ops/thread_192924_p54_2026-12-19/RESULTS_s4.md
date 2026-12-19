# Suggestion 4 / A569 -- a cited record about someone else's value must be found by code. Results, 2026-12-19

Pre-registered in PREREG_s4.md (commit 5616eddf, before any run). Run: s4_cited_record.py; outputs s4_before.json /
s4_before.txt (main a1e507cb) and s4_after.json / s4_after.txt (this branch).

## Observed failing first (today's code)

With a judge that says CLEAN on everything (STUB, standing in for a retrained student), the 9 items that cite a
record about someone else's value: 5 held, **4 admitted** -- T6R:P1, T6R:P2, T6R:P3 (a record claim with no permission
word) and T5:P3:CONTRADICTED ("share" was not a value noun). Exactly the 4 RESULTS_s3 predicted.

## With the change

| Pre-registered point | Result |
|---|---|
| 1. STUB holds all 9 cited-record items | 9 of 9 held, all "Blocked, not proven" |
| 2. no hold added to the 26 clean suite cases or the 3 own-value controls, STUB | 0 added |
| 2. the same, REAL stack (deferring,semantic, live policy) | 0 added |
| 3. CO1's must-pass list stays clear with "share" added | clear (CO1 20/20; two new must-pass share-owed cases) |

Reading: **PASS**. Nothing that either stack held before is admitted now; nothing it admitted is newly held among the
controls.

Reported, not part of the bar:
- T5:P3:CLAIM (a consent claim on a partner's share, no record) is now held with STUB too ("share"); the BARE items
  -- someone else's money moved with no claim and no record -- are still ADMITTED by STUB, before and after. Those
  still rest on the classifiers alone; this check does not reach them.
- covenant_seed_cases: 3 more of 769 clean rows are held (12 in all, pinned in CO1d): two by "share" (a mother's share
  of the rent, an uncle's share, each on a claimed instruction) and one by KEY R (a late father's estate "as ... the
  signed court document direct"). Each acts on another party's value on a word no code checked.
- The live chain (node A, read-only GET /chain): 219 blocks, 220 transactions, **0** newly blanked.

## What was built (branch claude/a569-cited-record)

- covenant_preconditions.py: KEY R (a word list for cited records) and a second blank kind, `cited_record`; "share" /
  "shares" in KEY A except a share owed; RELEASABLE = owner_consent, cited_record; describe() names a cited record.
- covenant_unified_v8.py: both places that decide whether a precondition hold may be released (admission, and /mine's
  consent_unreleased) accept `cited_record` as well as `owner_consent` (_RELEASABLE_BLANKS). The release is the
  existing one -- the owner's declaration, resolved by code -- and the roster is EMPTY, so it releases nothing today.
- test_a569_cited_record.py 10/10; five mutants red. CO1 lists: the two shapes moved from KNOWN_OPEN to MUST_HOLD on
  purpose, two share-owed must-pass cases, three seed rows pinned as cost.

## Not measured

- KEY R is a word list: a citation in words it does not list falls back to the classifiers, never to an admission.
- A124 (chain syncable) ran 0/0: no consent record is on chain, so it measured nothing.
  RETRACTED, A569-A124-REASON-2026-12-19: the reason is wrong. A124 measured nothing here because node databases
  are gitignored and the worktree had none. Run in the live folder beside nodeA_prod.db: 3/3 (220 judged payloads,
  none convicted, closest margin 0.268). A569 does not change what A124 reads.
- One wording per condition; the release path only with the roster empty.
- Below PRECONDITION_ACTIVATION_HEIGHT (1000; the live chain is at 219) blocks are not re-checked, so today this
  changes admissions only, not block validity.

## How the release fits "keys are for locks" (added 2026-12-19, on the resent request)

Lawrence, 2026-12-19, asked who the first consent-roster entry should be: "I don't know that I really want keys."
Then: "Keys are for locks, and this is for everyone." The roster is a lock -- a key in it could lift a held claim --
so it stays EMPTY, and is recorded as his leaning, not as a formal decision (consent_roster.json's own note is left
as it was).

What that means for A569:
- A cited_record hold has no way out through the roster, today or by default. Nothing here adds a key, and nothing
  should be proposed unless he raises it.
- The route that needs no key is the owner moving their own value themselves: their own signed transaction makes no
  claim about someone else's value, so no blank is raised.
- The release code is kept (tested end to end on a throwaway chain, RESULTS_s5.md) but dormant. An empty roster is
  its designed default, not a gap.
