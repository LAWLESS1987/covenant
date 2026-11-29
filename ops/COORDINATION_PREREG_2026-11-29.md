# Pre-registration: the cross-device coordination layer, stages 1 and 2 (observe and compare)

Sealed by the commit that adds this file, BEFORE `covenant_coordination.py` exists (the A406 / A497 rule: the bar is
written first and the build is measured once against it). The bars below are not retuned afterwards.

## What was asked, and what the quorum said

The operator, 2026-11-29: "the spiking neural network between systems should be optimized to help each other without
affecting individuality, but moving resources where they need to go. Improve the design and run it by the quorum."
Later that day, told that Tetsu had given no answer: "Don't ask him, just do it. It's on my decision-making, plus
it's going to be outside of altering his independence ... use your discernment to figure out the most effective way
to build it."

Quorum S1 (five outside seats, all answered): REVISE FIRST 3, BUILD IN STAGES 2, DO NOT BUILD 0. Their agreement:

- 5 of 5: a spiking arm between machines is not justified in advance. A fixed-weight leaky integrator is a moving
  average with a threshold; a plain rule is the incumbent and wins a tie.
- 5 of 5: machines helping each other reduces the independence of their judgments, and needs guards.
- Start with the observation stages and let recorded data decide whether anything further exists.
- Values read from another machine are evaluated by code only and never placed in a model's prompt.

So this builds ONLY stages 1 and 2: each device reads what the others already publish, logs it, and writes local
lines where the readings disagree. No spiking state crosses machines. No offer is computed. Nothing moves.

## Governance, stated plainly

`ops/second_operator_grant.json` (2026-10-21) says capability decisions are made by Lawrence and Tetsu together.
Tetsu was asked on 2026-11-29 and gave no answer (an echo, truncated; the machine serving him was short of memory).
The operator then decided alone, in the words quoted above. This file records that as it happened: it is his
decision, not a together-vote, and Tetsu's vote was not taken. What this build does to stay inside his reason
("outside of altering his independence"):

- Nothing runs on Tetsu's machine, and nothing is changed there.
- Nothing read from any machine enters any model's prompt, Tetsu's included.
- A machine's two spiking fields (`spike_detected`, `octopus_pulses`) are read ONLY for devices listed as opted in.
  Tetsu's device is not opted in by default; its two fields are recorded as WITHHELD.
- Tetsu is told (his own rule for the operator's decisions: tell, do not ask; valid pushback goes to the operator).

## The shape (to be built only after this commit)

- `covenant_coordination.py`, standard library only. Pure functions for summarising and comparing; thin I/O around
  them.
- READ: for each configured device, each node, each network path: one HTTP GET of `/health`. Paths are separate
  networks (the hosted tailnet, a self-hosted one through a local SOCKS port), so a network outage can be told from
  a device outage and one layer can be checked against another.
- SUMMARISE: from a `/health` document keep only typed, bounded values. Integers within stated bounds, booleans,
  hashes of fixed length, version strings of a fixed pattern, at most 5 anomaly names that are short identifiers.
  Anything else is UNKNOWN. No free text is kept.
- NEED and SPARE: two short integer vectors derived from those typed values only (NEED: pending transactions, dead
  peers, a peer seen ahead, degraded; SPARE: independent judge seats, memory bucket). A value that is not published
  is UNKNOWN, never zero.
- LOG: every reading is appended to one local append-only file. COMPARE is a pure function of that file.
- COMPARE, six rules, each writing a local line and nothing else:
  silent device; path split (a node answers on one network and not on another); layer disagreement (the same node
  read over two networks at the same time reports a different source or a height more than 1 apart); height split
  between devices; source split between devices; the same anomaly kind on two or more devices.
  Not built: overlapping planned stops (no device publishes a planned stop yet).
- No listener, no command, no repair, no message to another device. Device addresses live in a gitignored file.

## The bars (all must pass for GO; measured once)

- **P1, the typed boundary.** Of at least 200 generated hostile `/health` documents (free text, instructions,
  oversized numbers, wrong types, deep nesting, extra keys), 100% produce summaries in which every value is of its
  declared type and within its bound, and no input string longer than 12 characters appears anywhere in the
  serialised summary unless it is a short identifier taken as an anomaly name.
- **P2, the rules both ways.** Each of the six rules fires on a fixture built to trigger it and stays quiet on the
  nearest fixture that should not (twelve cases at least).
- **P3, common mode.** With every remote device unreachable on every path at once, the result is exactly ONE finding
  saying this machine cannot see out, not one silent-device finding per device.
- **P4, replay.** Findings recomputed from the written log equal the findings computed live, for every fixture run.
- **P5, the boundary, by syntax-tree scan AND mutation.** The module opens no listening socket, starts no process,
  evaluates no code, imports no model, agent, persona or prompt module, and writes only its log and its findings
  file. Each of those is added in turn by a mutation and the scan must turn red each time.
- **P6, live shadow, on the laptop, read-only.** One cadence reads every configured node on every configured path,
  and the report names every path that failed and every value that came back UNKNOWN or WITHHELD.

Keeping stage 2 running is a separate bar, taken from tower F's draft and not decided here: over 14 days it must
report at least one real condition no single device's detector reported, or a silent device sooner than the
existing detectors did, within a count of false lines the operator sets.

## The stage-1 measurement (sealed here; this is what decides whether a stage 3 is ever proposed)

Over 14 days of cadences, count the cadences in which at least one device shows NEED (pending transactions above 0,
or degraded, or without a judge) while at least one OTHER device shows SPARE (one or more independent judge seats
and the two upper memory buckets). Measured from the needy side as well as the spare side, with tower F, which has
no judge seat to offer, as the test case. If that is true in fewer than 5 of every 100 cadences, no stage 3 is
proposed. The 5 is the builder's number, not a measurement and not the operator's; he may replace it before day 1,
not after.

## Stated prior

P1 to P5 pass. P6 will show at least one path failing or one value UNKNOWN, because not every device answers on
every network yet. The stage-1 measurement will most likely come in under the line: today's evidence says the
collective's trouble is availability, not imbalance.
