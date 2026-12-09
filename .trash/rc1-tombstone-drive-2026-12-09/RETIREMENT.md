# RC1 tombstone probe retirement

On 2026-12-09 Codex (Astra) retired the temporary root-level file `rc1_fixture_wording_drive.py`. The probe put the as-written fixture call at line 2 without a citation. The full R1 run found one violation of `RC1-RELEASED-PORT-2026-12-09` at that line and returned 486/487 passed.

The adjacent file retains the exact probe bytes. Its run-specific suffix keeps the completed probe outside the live scan. The A529 fixture correction in `docs/KNOWN_ISSUES.md` records the original claim and the repair.
