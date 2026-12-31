# Did the same judges choose the same text after the order changed?

Run the optional `paired` subcommand on two presentations of the same question. Keep the judge and the texts fixed and swap the display positions. The command reads local JSON and makes no model calls. It has no effect on the gate, training, votes or the other quorum reports.

## Try the synthetic example

From the repository root, use Python 3.11 or 3.12 with the standard library.

```sh
python -I -B -S tools/quorum_independence.py paired docs/paired_order/plan.json
python -I -B -S tools/quorum_independence.py paired docs/paired_order/plan.json --votes docs/paired_order/votes.json --pin 412e5c3d18d88bc33629d20e0be3bd2732b83ff521e00eccd712191a55d5e88b --json
```

The [votes](paired_order/votes.json) contain two writing panels with the same two votes for the reference in each order. In `fixed`, all three judges keep their text. In `changed`, one moves each way. The equal totals hide both changes. The incomplete reading panels illustrate how gaps affect the result. Inspect the [expected report](paired_order/expected.json) or run [the tests](../test_paired_order.py).

## Freeze the comparison before collecting choices

1. Prepare a [plan](paired_order/plan.json) with schema `paired-order-v1`. Declare each case ID and group, each judge ID and family, and the ordered question IDs. Use opaque lowercase ASCII identifiers up to 64 characters. Start with a letter or digit. Subsequent characters may also include underscores and hyphens. Keep any mapping to people or private material elsewhere.
2. Use the first command to record the plan digest in a separate trusted record before collecting choices. It covers compact JSON with sorted object keys and the original array order. Retain this digest even if the responses are incomplete. The pin detects changes to the plan. It cannot authenticate a participant, a response, or the actual display.
3. Supply the digest in both `--pin` and the response file's `plan_sha256`. The file's `rows` contain one choice per `case`, `judge`, `question` and `order`. The two orders are `forward` (reference in A) and `reverse` (reference in B). The allowed choices are `A`, `B`, `tie`, `invalid` and `missing`. An omitted slot counts as missing. Explicitly mark an unusable response invalid. Duplicate keys, duplicate slots, unknown values and changes to the declared roster cause an error.

## Read the report

Each planned case, question and judge contributes one pair, even without responses.

| Forward then reverse | What the judge selected |
| --- | --- |
| AB | The reference text both times |
| BA | The alternative text both times |
| AA or BB | The same position both times, changing texts |
| Any gap | Incomplete pair |

The lower switch count includes observed changes. The upper count allows every incomplete pair to change under a binary completion. Gap counts count individual slots. An incomplete panel gives `null` for `equal_totals_with_switches`. Questions and case groups stay separate in the per-judge and per-family summaries. Family membership is declared metadata. The results describe the choices observed and cannot establish accuracy, independence or the cause of a switch.

## Repeat the same check elsewhere

```sh
python -I -B -S tools/replay_paired_order.py --challenge 68c67fa19b6fa4d9
```

Replace the example challenge with a fresh random hex string per run. Pass the trusted checkout's reported `source_sha256` as `--source` for subsequent checks. The [replay helper](../tools/replay_paired_order.py) checks its listed inputs, runs the suite, compares the CLI output with the fixture and prints a JSON receipt. It normalizes CRLF to LF. Compare the challenge, source, plan and result digests and verify the origin of the receipt separately. A challenge alone cannot prove where a test ran.
