# A533: protocol addendum, committed before implementation tests or replay

This refines the already committed identifier-provenance preregistration. The
earlier file and its original commit remain on identifier-prereg-as-written-2026-12-09.

Build a separate offline evaluator beside covenant_exec_guard, with no live
caller, handle, executor, default trust store, or toggle into enforcement.
First run the existing evaluator unchanged. An existing hold stays a hold,
including malformed-input errors. Only its reachable result may be tightened.

The caller supplies out-of-band operator public keys, a resource-bound roster,
an actor key id, a resource hash, a recorded-record mapping and optional revoked
record ids. None is obtained from model text, a role label or fields inside the
old grant. A reference selects a signed record in that mapping. Records have a
closed v1 shape: source kind, issuer PEM, grantee key id, resource hash, action,
target, args, expiry, and signature. The reference is the SHA-256 of canonical
unsigned record bytes. A domain-separated RSA-PSS SHA-256 signature must verify.
The issuer must be a registered operator key or be roster-bound to the named
resource, and must differ from the acting key. Call fields match canonical JSON
bytes exactly, including numeric/boolean types; no substring, URL, amount or
resource normalization is allowed. No signature proves a human's participation
or exclusive key custody. Trust roots, clock, revocations and actor identity
remain the caller's responsibilities; this prototype is not an unavoidable gate.

Expiry and a caller-supplied revocation set are checked. Single-use accounting,
human authorship and the truth of free text are not checked. An owner declaration
in the existing consent chain is a different schema; no automatic conversion
or new roster enrollment is authorized here.

For the frozen old shadow ledger, use its recorded guard verdict, not a made-up
reconstruction of unlogged grants or context. Missing provenance fields produce
a shadow hold on reachable rows and retain existing holds. Missing evidence is
also labelled UNDETERMINED as a statement about actual authority. Malformed rows
are reported individually. Raw input is retained privately with its byte hash;
published per-item input/results contain row references, hashes, enumerated
actions/outcomes and evidence-presence facts, never raw identifiers. Independently
replay that sanitized input and check that every result matches the capture.
The old A393 population remains UNDETERMINED absent independent boundary evidence.

Tests cover authentic operator and roster sources, exact recipient/amount/resource
binding, changed calls, wrong actor/issuer/roster, missing/unverified/model-supplied
records, expiry, revocation, malformed values and tighten-only behavior. Drive
the new check red with a planted bypass, then retire it and show green. Preserve
all source snapshots, outputs and failed runs. Existing EG1/GP1 assertions remain
unchanged, including their recorded broad-grant/non-owner findings.
