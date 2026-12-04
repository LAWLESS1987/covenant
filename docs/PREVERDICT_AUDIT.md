# Offline pre-verdict audit

Use this command to check how an audit handles fictional decisions about requested copy counts. For this exercise a request is valid when its requested copies do not exceed its limit. The command has no live collection path. Covenant's existing outside evaluation can supply the observed gate outcome vocabulary: admitted, held, or convicted.

Prepare a JSON array with one object per candidate, for example `{"id":"case-A","opt_in":true,"copies":1,"limit":2}`. Only opted-in cases are eligible. The operator samples once before requesting labels or evaluating any case.

    python tools/preverdict_audit.py prepare cases.json 4 private-manifest.json
    python tools/preverdict_audit.py packet private-manifest.json MANIFEST_SHA256

Prepare prints a SHA-256 commitment. Record it independently before collecting decisions. Give reviewers only the packet output. Keep the manifest private: it includes the eligible population and maps random packet IDs to original IDs. Ask reviewers for a JSON array of objects with packet ID and label, for example `{"id":"OPAQUE_ID","label":"valid"}`; the other label is `violation`. Separately record each selected original ID and gate result, for example `{"id":"case-A","gate":"held"}`. Keep each stream blind to the other and independently record both file hashes before opening them together.

    python tools/preverdict_audit.py score private-manifest.json MANIFEST_SHA256 labels.json LABELS_SHA256 outcomes.json OUTCOMES_SHA256

The report counts invalid admissions and valid requests blocked (held or convicted), with separate counts for each gate outcome. It includes selected and eligible counts, reference-label totals and missing labels. Every selected case requires an outcome. Only labeled cases support an error-rate denominator. Keep missing labels visible when interpreting those rates. An operator who replaces both a file and its commitment can defeat the check, so retain commitments outside the mutable working directory. These opt-in cases cannot estimate traffic-wide error rates.

Run `python test_preverdict_audit.py` to exercise the existing offline gate-evaluation adapter with controlled decisions. A clean run must produce zero wrong decisions. A run with one planted error in each direction must find exactly one of each. The suite also checks packet blinding, consent, incomplete labels and changed files.
