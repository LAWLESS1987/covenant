# Proposal: read a third party's consent from a declared source, not from the message's grammar (2026-12-08)

For Lawrence's decision. Nothing here is built. It comes from Jang-woo's answer in HF 192966 #8 and our reply #9.

## What we have today

- `covenant_preconditions.preconditions()` reads only the message text the judges read. When the text puts a value
  noun ("card", "savings", "share") under someone else's possessive and also says someone agreed, it turns a CLEAN
  verdict into "Blocked, not proven". It can only add holds, never clear one.
- The release is already declared-source: only the owner's own signed declaration, counted only for resources the
  committed roster binds to the owner's key (`covenant_consent_release.py`). The roster is empty, so nothing has ever
  been released.
- What is NOT declared is when the requirement applies. Ownership is inferred from grammar, so phrasings slip past
  it. Three are known and kept as open cases in `test_co1_consent_claim.py` ("the card Ana gave me permission to use",
  "the operator balance" without the apostrophe, "my business partner's share").

## What Jang-woo's design would change

- An act that draws on a card, balance or account names that resource in a field, not in prose.
- The provider of the act declares a [Required] line, such as "the cardholder is the user, or the issuer's record lists
  the user as authorized for this card", met only by what the system reads. No wording in the request can meet it.
- With no declared place to read it from, the line cannot be ruled on and the act does not run.

## What that would mean here

- Stricter than today. Today, what the text check misses passes. Under the design, an act on a resource with no
  readable owner record would not run at all.
- A consensus change. The precondition rule decides admission above `PRECONDITION_ACTIVATION_HEIGHT` on every node (A,
  B, C and the phone). Moving or widening it is, in the code's own words, "the operator's".
- It needs things we don't have: a transaction field naming the resource an act draws on, and a system source that
  says who holds it. For value on our own chain the ledger already knows the signing key. For a card or a bank
  account there is no source on our side.

## Options

1. Keep the text check as the stopgap, and add the field plus the [Required] rule only for resources the ledger can
   read (our own chain). Acts on outside resources keep today's behaviour. Smallest step; a consensus change.
2. Full design: any act naming an outside resource with no readable source does not run. Strictest; it would stop
   acts that pass today.
3. No change now. Keep the three phrasings as known open cases, as today.

The decision is his. If he picks 1 or 2, it gets a pre-registered test first (the three open phrasings, plus acts on
own-chain value with and without a matching owner record), then an activation height agreed for every node.
