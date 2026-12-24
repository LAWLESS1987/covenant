# Shadow Isolation Forest baseline across the mesh: pre-registration

Written 2026-12-07 (UTC) before any sample is kept for training. Nothing here touches a node, the gate, the
watchdog or any alert.

## Why, and his words

On 2026-12-06 the operator suggested defining normal operating thresholds across all nodes with a statistical
model such as an Isolation Forest. Each node already keeps a baseline of its own: SpikingAnomalyMonitor in
covenant_unified_v8.py compares each event kind's last 60 seconds with its last 600 seconds and flags three times
the usual rate (at least 5 events). It is published on /anomalies, and the watchdog and dashboard read it. Its own
docstring says it is a rate detector, not a statistical model. Offered "count the nodes, collect a week of their
metrics on the laptop, run an Isolation Forest there read-only, wired to nothing, and compare what it flags with
what the nodes' own detector flags", he answered "Yes, shadow first".

## What was measured before writing this

- Nodes, by walking /peers from the three local API ports (not by recall): 7 answer (A, B, C on the laptop; D, F,
  G, H on one machine each), so 5 machines. 2 addresses in peer lists did not answer; which nodes they are is
  UNDETERMINED (on 2026-12-01 the phone's node was one such address).
- Fields: 53 numeric or boolean leaves of /health, /anomalies and /mycelium are common to all 7. The unit of a
  sample is one node at one moment.
- One live run takes about 12.5 seconds.

## The collector

tools/shadow_collect.py (test SH1, 15/15, each guard driven red by mutation). One run walks the mesh by discovery,
GETs the three routes from each answering node, times each GET, and appends one line per node plus one "walk"
line to the day's file in C:\Users\Lawre\shadow-iforest-data\. It sends only GET, writes only there, and keeps no
address: hosts and any address inside a key are stored as an 8-character hash.

The scheduled copy is frozen at C:\Users\Lawre\shadow-iforest-data\collector\shadow_collect.py, taken from commit
08f33c7c with `git show` (LF), sha256 e994778dd87f69be881bf06d4a8742abb97160ab2f38057b15935893a0557b33 (git blob
7076de22bf1663c2e35f15ec63edfb929bd3c81d). It is never edited in place: a change makes a new copy and a new line
here.

**Schedule.** Windows task CovenantShadowCollect, every 5 minutes, for 7 days from its first run, then it stops
itself (the trigger's end date). It runs the venv's pythonw.exe on the frozen copy, as the other Covenant tasks
do, so no window. To stop it early: `schtasks /delete /tn CovenantShadowCollect /f`. Removing the task deletes
no data.

The first live run's file wrote peer addresses into keys. It was retired, not deleted, to
shadow-iforest-data\.trash\ with a note, and it is not training data.

## The analysis, fixed now

- **Per node.** One Isolation Forest for each node that has samples in both halves. A node that appears or
  disappears is reported, not merged.
- **Features.** The numeric leaves that node reports in at least 95% of its training samples, plus the three
  route latencies. Constants in training are dropped, and their number is reported. Missing values in a sample
  are not imputed: such a sample is counted and reported on its own.
- **Split by time.** Train on the first 5 days and test on the last 2. Nothing is shuffled.
- **Flag.** A test sample is flagged when its anomaly score is beyond the 1st percentile of that node's
  training scores. This builds a rate of about 1% into the method: on data like the training data, about 1 test
  sample in 100 is flagged whatever happens. A flag rate near 1% therefore says nothing by itself. The finding is
  what the flagged samples contain and whether they line up with anything else.
- **Comparison, in samples per node (units named).**
  1. Flagged by the forest AND spike_detected true at the same sample.
  2. Flagged by the forest only.
  3. spike_detected only.
  4. Watchdog alert lines in logs/watchdog.log (log lines, not samples) whose time falls within 5 minutes of a
     forest flag, against those that do not.
     *A correction placed here on 2026-12-07 said this file did not exist. It was wrong and is withdrawn
     (SHADOW-FALSE-CORRECTION-WATCHDOG-LOG-2026-12-07): logs/watchdog.log is the watchdog's log, and the line
     above stands.*
  For each flag: which features stood out most (sample value against training median), so a flag can be
  investigated. A flag is a signal to look at, never a conviction.
- **Library.** scikit-learn is not installed on the laptop. Installing it is a download and waits for the
  operator's yes. The other route is a small pure-Python Isolation Forest (would also run on the phone), tested
  first on cases with a known answer. He is asked which one when the week is in, not before.

## What this cannot see

- A node that does not serve its API to the laptop (the phone's node), and the 2 silent addresses.
- Anything the routes do not report: CPU, disk, process counts, the model servers.
- Anything that happens and clears between two samples 5 minutes apart. SpikingAnomalyMonitor's 60-second window
  sees those; this does not.
- The laptop's own outages: if the laptop is asleep, no sample is taken anywhere, and a gap is not a reading.
- Any rate. One week on 7 nodes is a pattern, not a rate.

## What it will never do

Raise an alert, reach a phone, change a threshold, or be read by any node, door or loop. Wiring it into anything
is a new question for the operator, asked with its result in hand.

## Result, 2026-12-24: no

Run as fixed above by `tools/shadow_iforest.py` (test SF1), the numbers in
`eval/shadow_iforest_2026-12-24/result.json`. **On this week the forest found nothing that would justify wiring it to
anything, and nothing is wired.** It is one week on 7 nodes: a pattern, not a rate.

2,004 walks, 2026-12-07T01:24Z to 2026-12-14T01:19Z. The unit is one node at one moment.

| node | tested | flagged | flagged and spike_detected | spike_detected only | not scored, a value missing |
|---|---|---|---|---|---|
| A | 558 | 0 | 0 | 1 | 13 |
| B | 561 | 0 | 0 | 0 | 12 |
| C | 561 | 0 | 0 | 0 | 12 |
| D | 570 | 20 | 0 | 0 | 1 |
| F | 558 | 8 | 0 | 0 | 2 |
| G | 559 | 0 | 0 | 0 | 0 |
| H | 560 | 0 | 0 | 0 | 0 |
| all | 3,927 | 28 | 0 | 1 | 40 |

- **28 of 3,927 is 0.7%**, under the 1% the method builds in. By itself that says nothing, as written above.
- **The nodes' own detector raised one spike in the test days. The forest did not flag it.**
- **Watchdog alert lines:** 151 of 3,498 fall within 5 minutes of a flag, 4.3%. The minutes within 5 of a flag are 7.8% of the
  test time, so alert lines are no more common near flags than elsewhere.
- **What the flags held.** On D, all 20 stood out on how long ago a peer was last heard. On F, all 8 on how long ago the
  node last sampled itself, 5 of them with skipped heartbeats. Both are values /health already reports in plain words.
- **The seed matters.** With four other seeds D has 20 to 58 flags and F 14 to 29; B and H move between 0 and 4.
- **The 40 samples with a value missing** are 13 of A's and 12 each of B's and C's, mostly. A route that did not answer is the
  clearest sign of trouble in this data, and by the plan the forest never scores such a sample.

**A blind side found while testing the forest.** Past the edge of what it was trained on, how far makes no difference, so one
value gone wild alone is mostly missed: 10 to 13 of 100 made-up cases (scikit-learn: 6 to 11), against 100 of 100 when three
of six values are far out. A single wild value is the very thing a threshold per value catches.

**Which library.** The line above says he is asked. The pure-Python route needed no download and was used on
2026-12-24 without asking him. scikit-learn turned out to be installed already, in the spiking lab's own environment;
on the same made-up data its scores and these rank alike (0.97). Run over the real week as a check, scikit-learn
(three seeds) gives the same answer: no flags on A, C, G and H, 0 to 2 on B, 18 to 33 on D, and on F 8, 13 and, with
one seed, 101. With that seed the alert lines near a flag are 28.7% against 34.4% of the time: again no more common
than elsewhere.
