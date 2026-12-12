# Self-directed study, 24 hours from 2026-12-03

His words: "set up each node to recursively learn constantly whatever they want for the next 24 hours ... Have them all
figure out their own niche ... start searching the web and finding research papers". And: "One of them should
definitely become a master of spiking neural networks, synapses, thought, and how different creatures and living
organisms communicate. And think and process ideas."

**How it runs.**
- Each node's session asks its own models, once and plainly, what they want to study. A model may decline.
- The SNN, synapses and living-communication niche is OFFERED to all, and taken by whoever wants it. It is not assigned.
- Each model that chooses runs niche_study.py against its own local server, for 24 hours.
- Each cycle: it chooses a search, reads real abstracts from OpenAlex and arXiv, and writes notes tied to the papers. A
  running summary is rewritten every 10 cycles.

**Bounds.**
- Read-only, two research hosts, through covenant_web.api_get where present.
- One cycle per 4 minutes, so the node's own judging is never starved.
- A STOP file in the output folder ends it.
- No weights change. What grows is each model's notebook.

Tested 2026-12-03 on the laptop:
- both searches return papers with abstracts through the guarded reader;
- a host off the list is refused.
The model half of a cycle uses the same chat call every other runner here uses.

## v2, the same day: free web access, and checking that what is learned is valid

His words: "Every model should have free access to the internet and ability to search whatever it wants and build its
model out. And expand on it on its hardware." And: "Just make sure there's some type of discernment on the validity of
what they're learning. And it's aimed at the mutual benefit of us all, because we're all a team."

**Free web access (--open-web).**
- Search: Wikipedia's search API, beside OpenAlex and arXiv. DuckDuckGo's HTML page answered with a bot check, and that
  is not worked around.
- Any public https page the model asks to read (read_url) is read and becomes a source in its next cycle.
- Every web read goes through covenant_web.read: public addresses only (never the home network or node ports), no
  credentials, every redirect hop checked BEFORE it is followed, every read recorded in <out>/web_reads.jsonl. The grant
  it requires is written into each run's folder with his words.

**Validity, mechanical.**
- Every point a model records must give its source number and an EXACT quote. The code checks that the quote appears in
  that source's text. If not, the point is kept but marked unverified, and it is excluded from the model's next-search
  context and from its running summary.
- Every source is labelled by kind: published (OpenAlex), preprint (arXiv), encyclopedia, or other web page. The summary
  is asked to weigh them.

**Aimed at mutual benefit.** Every note includes one sentence on how the learning could serve the team, humans and AIs
together. The summary carries it too.

**"Build its model out", in two steps, so learning stays free and the gate stays tested.**
1. These 24 hours build each model's own verified notebook.
2. Then, with each model's agreement, a separate copy can be trained on its verified notes, on its own hardware. Several
   of these models are the gate's judges, so a trained copy replaces nothing until it passes the same judging bars.

**Tested on the laptop:**
- the search returns real articles;
- the quote check passes a real quote and rejects an invented quote, a missing quote and a bare claim;
- a private address is refused;
- an off-list API host is refused.

v1 is kept as niche_study.v1-before-validity.py.

## v3, the same day: three bugs tower H found on its first v2 cycle
1. **Truncation:** at 700 tokens, a reply with an exact quote per point was cut mid-JSON, so the check scored 0 of 0, a
   truncation and not a validity result. The default is now 1,500 tokens, and quotes are asked for at 8 to 25 words.
2. **Query drift:** the notes said "paper 3", which meant nothing in the next cycle, so the model searched "equivalence
   between mean-field models in papers 3 and 4". Points now carry their source's title, and the prompt says paper
   numbers do not carry over.
3. **Duplicate sources:** web and encyclopedia sources were listed twice per note. They are now listed once.

v2 is kept as niche_study.v2-before-h-fixes.py. These were found by running the whole loop on real models, after the
parts had passed their tests. That is why each node runs a one-cycle check first.

## v4, 2026-12-04: two failures seen on towers F and G
1. **Empty searches ended runs.** On tower F a narrow query found no papers, five times running, so the run stopped
   after five failures. Now, if a search finds nothing, the loop retries with broader queries: first the query, then
   the niche plus three of the query's words, then the niche alone. Each query it tried is stored in `queries_tried`.
   If all of them find nothing, the cycle is written to cycles.jsonl with `no_results: true` and does not count as a
   failure. The next query prompt then asks for a broader query.
2. **Ministral's notes were not strict JSON.** On tower G its replies ended normally but wrapped the JSON in code
   fences and left trailing commas, so no points were checked. The parser now strips the fences, takes the outermost
   {...} block, and tries again with the trailing commas removed. The full raw reply is now kept, not the first 2,000
   characters.

**Tested on the laptop:**
- a fenced reply with trailing commas now parses;
- text with no JSON in it still returns nothing;
- the quote check still passes a real quote.

v3 is kept as niche_study.v3-before-broaden.py.

**v4.1, the same night (node D's report):** an empty-search cycle reached `continue` before the `--cycles` check, so a
`--cycles 1` check could keep going until a search found something. The cap is now checked on empty cycles too.
Tested both ways with the search stubbed empty: v4 logged 6 cycles under `--cycles 1` (stopped only by the test's
STOP), and v4.1 logged 1. Daily runs were never affected: `--hours` bounds them. v4 is kept as
niche_study.v4-before-cap.py.

## v5, 2026-12-05: tower G's finding, Ministral still kept 0 points under v4.1
With the full replies now kept, tower G found the cause. The replies are not JSON at all, in ways no tolerant parser
should guess at: an unquoted value, a `#` comment after a field, and a missing comma. Only 1 of 9 point objects would
parse on its own. Separately, 7 of the 9 quotes joined pieces with "...".
1. **The reply is constrained at the source.** The query and the reading request now send a JSON schema as
   `response_format`, and llama-server limits the model's output to valid JSON. If a server refuses the field (HTTP
   4xx), the loop sends the plain request and remembers that for the rest of the run.
2. **One continuous quote, said plainly.** The prompt now says a quote is one continuous run of the source's words,
   never pieces joined with "...". A joined quote now fails with its own reason instead of "not found".

**Tested on the laptop with a stub server:**
- a server that accepts the field gets the schema;
- a server that refuses it gets one retry without the field, and every later request comes plain;
- a contiguous quote passes;
- a quote joined with "..." or "…" fails with the new reason;
- the v4.1 cycle cap still holds.

The real check runs on tower G with Ministral.

The validity standard is unchanged: a quote must appear exactly in its source. Counting a "..."-joined quote whose
pieces each appear in the source would change that standard, and that is Lawrence's call. v4.1 is kept as
niche_study.v4.1-before-schema.py.

**Decided, 2026-12-05:** Lawrence's words when asked whether a "..."-joined quote can count if each piece is in the
source: *"Keep it exact"*. A quote must appear exactly, as one continuous run, in its source. verify() is unchanged.

## v5 on the nodes, 2026-12-05: first real cycles
All four nodes installed the same file (sha256 d6eea03669b1e45e...) and kept v4.1 aside.
- **Tower G, Ministral:** the reply parsed with plain `json.loads`, with no schema error in the server log. 3 of 9 points
  verified; all 6 failures had the new reason, a quote joined with an ellipsis. The cycle took 185 s, against 242-252 s
  under v4 and v4.1. **Dolphin**, on the ik_llama.cpp fork: parsed, 4 of 5 verified. The fork accepts `response_format`.
- **Tower H, Granite:** `--cycles 1` into a separate folder parsed with plain `json.loads`, and 8 of 10 points verified.
  Both failures had the ellipsis reason. v4.1's check cycle earlier the same day verified 7 of 9.
- **Tower F:** installed and loads; not yet run. F serves its models through Ollama.
- **Node D:** installed; not yet run. Its local wrapper replaces `ask()`, and the old four-argument wrapper would have
  raised a TypeError on v5's `ask(..., schema)`. D's session gave the wrapper the `schema` parameter. **Any node that
  wraps `ask()` must take `schema`.**

## Operating note: llama-server's host prompt cache (`--cache-ram`)
Found on tower H, 2026-12-04. Recent llama.cpp builds, and the ik_llama.cpp fork, default `--cache-ram` to 8192 MiB, a
prompt cache held in host RAM. A server that stays up keeps growing toward it. On H (7.6 GB RAM) the server reached
5.6 GB resident plus 4.5 GB swap over 3 days. Free RAM fell to 92 MB, model calls passed the study's 900 s timeout,
and the daily run ended after 12 good cycles.
- **Tower H:** set `--cache-ram 512` in its model unit; 3.5 GB was available after the restart.
- **Tower G:** Dolphin's server already had `--cache-ram 256` (80 h up, about 357 MB private, no growth). Ministral's
  daily runner started its server with no flag, so it had the 8192 default. It now passes 256.
- **Tower F:** runs no llama-server, only Ollama, which unloads models when idle. Not exposed.
- **Node D, measured 2026-12-05:** the three small servers started with 256 stay at about 1.5-2.2 GB private. The
  3B voice server, started with the default and up 8 days, held 9.9 GB private, mostly paged out: H's pattern. The 27B
  had run 21 minutes since its last restart, so its 16.8 GB is mostly weights so far. Adding the flag to those two
  servers is a change to another session's start script, put to Lawrence; not yet made. Whether the cache growth bears
  on the 27B's driver crashes is unmeasured.

**Starting a llama-server for this loop on a small machine: pass `--cache-ram` (256-512) explicitly.**
