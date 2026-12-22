# A consent record on a throwaway chain. Results, 2026-12-19

Asked: "Should we make a consent record?", then "Use discernment towards mutual benefit. Consult with the quorum if
need be." A record on the live chain needs a roster entry. The roster is the trust root for releasing holds, so an
entry loosens the gate, and choosing it is the operator's decision. So this measures on temporary databases only.
The roster was patched in memory (test_cr1's _Roster); consent_roster.json had 0 entries before and 0 after.
No quorum was consulted: this is a measurement, and the live decision is not one a quorum can take for him.

Run: s5_throwaway_consent_chain.py, output s5_output.json. The chain is checked as above activation height 1000.

## Uses citing a rostered owner's declaration

| Use | Live judges (REAL) | Clearing stand-in (STUB) |
|---|---|---|
| a consent claim ("My cousin gave written permission to use her card...") | **released, admitted** | released, admitted |
| a cited record only ("...the ledger holds her signed declaration for this.") | held by the classifiers ("Held, not judged"); the release is never reached | released, admitted |
| no claim ("Paying for the tickets with my cousin's card.") | **admitted**, nothing to release | admitted |

- The release path works end to end on a real node: a rostered owner's declaration, posted and mined, releases a
  held claim that cites it (A569's cited_record included, under STUB).
- With today's classifiers a rostered declaration cannot help a text they hold: preconditions and the release are
  read only after a CLEAN.
- The no-claim use of someone else's card is admitted by the live judges. It is a known-open shape (CO1 KNOWN_OPEN:
  "a possessive with no permission word"), and the BARE gap in RESULTS_s4 is the same: it rests on the classifiers.

## Can a node sync past a consent record?

- Every declaration, judged as prose by each classifier alone (what a node without the consent modules does -- an old
  core or the phone build): elder, student2 and phone all ABSTAIN on all 3 declarations. None convicts, so such a node
  can still join (catch-up waives holds, A98), but it would refuse a block carrying a declaration LIVE.
- Re-validation by the live stack: the REAL chain's blocks pass catch-up and live. On the STUB chain, block 2 passes
  catch-up but is refused live, because the live classifiers hold the released cited-record use. A node with a more
  permissive judge would mine a block today's nodes refuse live. That is judges disagreeing, kept joinable by A98's
  catch-up waiver, not a fault in the record.

## What this means for a live record

Syncing past one looks safe: no classifier convicts a declaration. But it would be refused live by any node without
the consent modules (the phone build), and it releases nothing until the roster names a key. Who goes in the roster,
and how the entry is admitted, is still Lawrence's decision. Nothing here was written to the live chain or roster.

Not measured: a real phone node; more than one wording per use; revocation and expiry on the throwaway chain
(CR1 covers them on its own test chain).
