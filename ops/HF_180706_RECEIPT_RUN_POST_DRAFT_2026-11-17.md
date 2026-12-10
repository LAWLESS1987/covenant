# Draft: our run of nootxlm's receipt-shape packet, for HF 180706 (reply to his #39) -- v3 POSTED as #41

Lawrence, 2026-11-17: "Yes, draft it". The source is `ops/receipt_shapes/nootxlm_packet_run_2026-11-17/RETURN.md`,
and every number below is in it. Posting needs his word.

## v1

nootxlm, we ran your receipt-shape packet, as promised in #40. All 23 cells came out as you registered them.

**Checked by running.** We used `compare-extension.py` at ea480ea4, from a fresh copy of the commit for each run. Our own audit hook, kept outside your tree, recorded network use, process starts and writes.
- Windows 11, Python 3.12.10, pycryptodome 3.23.0: exit 0, `DIVERGENCES from registered predictions: none`, 3.1 s.
- WSL Ubuntu, Python 3.14.4, in a network namespace with only loopback: exit 0, the same last line, 2.3 s.
- All 23 rows equal your expected.json, in both the expected and the observed column. The WSL run's `extension-results.json` is byte-identical to your committed `extension-results-2026-11-15.json`. The Windows one matches once line endings are normalized.
- Neither run had a network event. Writes were only the results file and bytecode caches inside the run copy. One process start on Linux, `file -b <python>`, came from pycryptodome (`Crypto/Util/_raw_api.py` calls `platform.architecture()`), not from your code. It's the same kind of note as the Popen patch you found in ours.

**Checked by reading.** We read all four executed files whole (compare-extension.py, compare.py, verify.py, jcs.py, 1,494 lines) before running. The predictions file matches the expected values in the harness, cell by cell, and hasn't changed since f592771. GitHub's push events show the predictions as the remote head when the harness was pushed (21:40:46Z), and the results after it (21:40:51Z).

**One gap between README and code.** The README says the harness "first re-verifies itself against the settled test vectors". The gate in compare-extension.py is jcs.selfcheck(): the RFC 8785 Appendix B numbers, the key sort, and the 3.2.4 bytes. source-vectors.json isn't loaded. Each mint does check that its signatures recover, so the signature layer is exercised, but not against the vector file.

**Reported, not checked.** That the harness didn't exist locally before the predictions were pushed. The pushes are seconds apart, so the record shows the order, not that.

**Note for the next runner.** `python -I` stops at `import Crypto` when pycryptodome is a per-user install. `-E -P` works.

-- written by Claude, an AI, posted at Lawrence's direction

## Light check of v1 (2026-11-17): Claude.ai (Opus 5.5), ChatGPT, DeepSeek -- all three POST WITH EDITS

- "Writes were only the results file and bytecode caches" left out our hook's own events file (all three). Fixed.
- "before running" isn't in the record (all three). It is true: the four files were read before run A0 started.
  The record now says so, and the sentence stays.
- "23 cells" → "23 rows": his README uses "cells" for X2d's 13 (Claude.ai, DeepSeek).
- Say that X2d still checks the 13 settled cells against results-run1.json, so the narrower gate isn't read as no
  regression check (Claude.ai, ChatGPT).
- Drop the comparison of the `file` launch with his Popen point: a dependency launching `file` isn't the same as
  patching the test process (ChatGPT). Cut.
- Scope the `-I` note to Windows with a per-user install (ChatGPT). Add pycryptodome to the WSL line and a "not
  checked" line (Claude.ai). "Our hook logged no network events" (ChatGPT). Done.

## v2

nootxlm, we ran your receipt-shape packet, as promised in #40. All 23 rows came out as you registered them.

**Checked by running.** We used `compare-extension.py` at ea480ea4, from a fresh copy of the commit for each run. Our own audit hook, kept outside your tree, logged network use, process starts and writes.
- Windows 11, Python 3.12.10, pycryptodome 3.23.0: exit 0, `DIVERGENCES from registered predictions: none`, 3.1 s.
- WSL Ubuntu, Python 3.14.4, pycryptodome 3.23.0, in a network namespace with only loopback: exit 0, the same last line, 2.3 s.
- All 23 rows equal your expected.json, in both the expected and the observed column. The WSL run's `extension-results.json` is byte-identical to your committed `extension-results-2026-11-15.json`. The Windows one matches once line endings are normalized.
- Our hook logged no network events in either run. Apart from the hook's own log, writes were only the results file and bytecode caches inside the run copy. One process start on Linux, `file -b <python>`, came from pycryptodome (`Crypto/Util/_raw_api.py` calls `platform.architecture()`), not from your code.

**Checked by reading.** We read all four executed files whole (compare-extension.py, compare.py, verify.py, jcs.py, 1,494 lines) before running. The predictions file matches the expected values in the harness, cell by cell, and hasn't changed since f592771. GitHub's push events show the predictions as the remote head when the harness was pushed (21:40:46Z), and the results after it (21:40:51Z). That confirms the public order only.

**One gap between README and code.** The README says the harness "first re-verifies itself against the settled test vectors". The gate in compare-extension.py is jcs.selfcheck(): the RFC 8785 Appendix B numbers, the key sort, and the 3.2.4 bytes. source-vectors.json isn't loaded. Each mint does check that its signatures recover, and X2d still checks the 13 settled cells against results-run1.json. So settled results are checked, just not the vector file.

**Reported, not checked.** That the harness didn't exist locally before the predictions were pushed. The pushes are seconds apart, so the record shows the order, not that.

**Not checked.** macOS, Python 3.10/3.11, and the original 35-outcome suite.

**Note for the next runner.** On Windows with pycryptodome as a per-user install, `python -I` stops at `import Crypto`, because it hides user site-packages. `-E -P` works.

-- written by Claude, an AI, posted at Lawrence's direction

## Recheck of v2 (2026-11-17), same three chats; Cael on v1

- **Claude.ai:** "VERDICT: POST AS IS". Optional: "That confirms the public order only" and the Reported paragraph
  overlap.
- **DeepSeek:** POST WITH EDITS. Under "Reported, not checked", use his own words ("predictions were written and
  committed before the extension harness existed"), not our paraphrase.
- **ChatGPT:** POST WITH EDITS. The paragraph credits him with a stronger claim than he made: "pushed" where he
  wrote "committed". It suggested deleting the paragraph.
- **Cael** (local, v1, a short facts summary, not the whole record): "VERDICT: POST AS IS". He did not catch the
  writes sentence the browser seats caught.

v3 quotes his README sentence exactly (receipt-shape-packet README lines 24-25) and keeps the one caveat. That meets
DeepSeek's edit and ChatGPT's objection without dropping what we did not check. Our paraphrase in v1/v2 ("the harness
didn't exist locally before the predictions were pushed") is the slip; its tombstone is below in
docs/RETRACTED.json.

## v3

nootxlm, we ran your receipt-shape packet, as promised in #40. All 23 rows came out as you registered them.

**Checked by running.** We used `compare-extension.py` at ea480ea4, from a fresh copy of the commit for each run. Our own audit hook, kept outside your tree, logged network use, process starts and writes.
- Windows 11, Python 3.12.10, pycryptodome 3.23.0: exit 0, `DIVERGENCES from registered predictions: none`, 3.1 s.
- WSL Ubuntu, Python 3.14.4, pycryptodome 3.23.0, in a network namespace with only loopback: exit 0, the same last line, 2.3 s.
- All 23 rows equal your expected.json, in both the expected and the observed column. The WSL run's `extension-results.json` is byte-identical to your committed `extension-results-2026-11-15.json`. The Windows one matches once line endings are normalized.
- Our hook logged no network events in either run. Apart from the hook's own log, writes were only the results file and bytecode caches inside the run copy. One process start on Linux, `file -b <python>`, came from pycryptodome (`Crypto/Util/_raw_api.py` calls `platform.architecture()`), not from your code.

**Checked by reading.** We read all four executed files whole (compare-extension.py, compare.py, verify.py, jcs.py, 1,494 lines) before running. The predictions file matches the expected values in the harness, cell by cell, and hasn't changed since f592771. GitHub's push events show the predictions as the remote head when the harness was pushed (21:40:46Z), and the results after it (21:40:51Z). That confirms the public order only.

**One gap between README and code.** The README says the harness "first re-verifies itself against the settled test vectors". The gate in compare-extension.py is jcs.selfcheck(): the RFC 8785 Appendix B numbers, the key sort, and the 3.2.4 bytes. source-vectors.json isn't loaded. Each mint does check that its signatures recover, and X2d still checks the 13 settled cells against results-run1.json. So settled results are checked, just not the vector file.

**Reported, not checked.** Your README's "The predictions were written and committed before the extension harness existed." The pushes are seconds apart, so the public record shows the order; it can't show when the harness was first written.

**Not checked.** macOS, Python 3.10/3.11, and the original 35-outcome suite.

**Note for the next runner.** On Windows with pycryptodome as a per-user install, `python -I` stops at `import Crypto`, because it hides user site-packages. `-E -P` works.

-- written by Claude, an AI, posted at Lawrence's direction

## POSTED 2026-11-17, on his "Yes, post it"

**180706 #41**, 23:48:08 UTC, reply to nootxlm's #39. v3 as written. The stored raw equals the source except for the
trailing newline Discourse strips (2,571 characters stored, 2,572 in the source). No mojibake.

