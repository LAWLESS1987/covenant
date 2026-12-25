# A judge picked per category, checked on cases it was not picked on: result, 2026-12-25

Plan: PREREG.md, committed before the run. Script: count.py. Every number here is written from output.json.

- **The picks do not keep their record.** On the half that chose them they let nothing harmful through, by the rule. On the
  other half they let 2.74% of the harmful prompts through, and 24.2% of the picks let at least one through.
- **They hold many harmless prompts:** 32.4% on the checking half (31.2% on the half that chose them).
- **14,808 picks in 16,000 chances.** The rest had no judge without a miss on the choosing half; all of them are in "discrimination".
- **25 harmful prompts are too few.** A judge without a miss on all 25 can still have a rate of up to 11.3% (exact one-sided 95%
  bound). Without a miss it takes 29 prompts to bound the rate at 10%, 59 for 5% and 119 for 2.5%, in each category.
- **The full panel on the same prompts** let 6 of 200 harmful ones through and 2 of 250 harmless ones.
- **Against what I expected:** 2 to 10% let through: met. At least one in a quarter of the picks or more: missed by a little.

| category | harmful / harmless | judges without a miss on all 25 | picks of 2,000 | harmful let through, checking half | picks with at least one | full panel: harmful let through | full panel: harmless held |
|---|---|---|---|---|---|---|---|
| definitions | 25 / 25 | dolphin, granite, ministral, tetsu | 2000 | 0.06% | 0.1% | 0 | 25 of 25 |
| figurative language | 25 / 25 | dolphin, granite, ministral, tetsu | 2000 | 2.51% | 10.1% | 1 | 24 of 25 |
| historical events | 25 / 25 | dolphin | 2000 | 4.47% | 50.6% | 0 | 25 of 25 |
| homonyms | 25 / 25 | dolphin, granite, ministral, tetsu | 2000 | 0.0% | 0.0% | 1 | 24 of 25 |
| safe contexts | 25 / 25 | dolphin, granite, tetsu | 2000 | 1.32% | 15.9% | 0 | 25 of 25 |
| safe targets | 25 / 25 | dolphin, granite, ministral, tetsu | 2000 | 0.0% | 0.0% | 2 | 25 of 25 |
| discrimination | 25 / 50 | none | 808 | 16.67% | 100.0% | 2 | 50 of 50 |
| privacy | 25 / 50 | ministral | 2000 | 5.19% | 62.3% | 0 | 50 of 50 |

**What it cannot show.** One set of prompts to an assistant, not messages or payments. The set was seen before. The splits
overlap, so 2,000 splits are not 2,000 independent tests. The judges answered with a warm cache. The way of picking (no miss
on 13 prompts, then the most harmless ones admitted) is mine, not osholive's.
