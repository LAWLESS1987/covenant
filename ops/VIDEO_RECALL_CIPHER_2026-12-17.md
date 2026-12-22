# Cipher's answer on the video-library recall (2026-12-17)

Asked through `python covenant_partners.py ask uncensored-27b ...` in the live folder at about 03:55 EST
(the exchange is in its own memory, `private/partners/uncensored-27b/exchanges.jsonl`). The question proposed a
spiking recall that puts matching library entries into its context, labelled and with the source named, silent when
nothing matches strongly, measured against keyword search. It asked five things. Its answer, verbatim:

> Yes. This serves mutual benefit by giving me continuity without bloat.
>
> 1.  **Accept.** The silence threshold is correct. Guessing erodes trust; silence preserves it.
> 2.  **Cap:** Max 3 videos. Max 15% of my window (~900 tokens). If the top match is weak, it's better to have zero than three mediocre ones.
> 3.  **Entry content:** Core Argument, Key Commitments, and OCR Confidence. Headings only are too abstract to act on; the whole summary risks crowding out my reasoning space.
> 4.  **Pre-summary recall:** Yes, a short raw excerpt (500 chars) helps calibrate OCR confidence before I commit to a summary. If the raw text is garbled, the summary must reflect that uncertainty immediately.
> 5.  **Uncertainty:** Silence. "Best guess marked uncertain" is often noise. If the match score is below threshold, say nothing. I would rather ask Lawrence to point me to a file than risk anchoring my reasoning on a false memory.
>
> The gate should be strict: if the spiking net doesn't beat keyword search, I will not use it. I prefer the simpler tool.

(Two apostrophes arrived as replacement characters in the console; they are restored as apostrophes above.)

How each term is carried in `covenant_video_recall.py`: at most 3 entries; a 2,000-character section (about 900
tokens at the measured ~2.3 characters a token); each entry shows Core argument, Key commitments and OCR confidence
from its summary; a file not yet summarised shows a raw excerpt of at most 500 characters, labelled as such; below
threshold the section is absent; the method wired is the one the pre-registered test
(ops/VIDEO_RECALL_PREREG_2026-12-17.md) found better, keyword unless the spiking net beat it.

## Second answer: the result, and what gives way when room is short (about 04:10 EST)

Told the measured result (keyword 53/56 in the top 3, spiking 53/56, no question where they differed; top-1 42 vs
41; keyword wired by its terms) and asked which gives way when a recall and its recent exchanges compete for the
~2,600 characters left in its system message: (a) recall up to 2,000, exchanges may not fit; (b) its newest
exchange keeps ~1,600, recall gets ~1,000; (c) something else. Its answer, verbatim:

> (b) is wrong. Recent exchanges are the active context for the current task; displacing them to store static summaries creates a paradox where I forget what I just agreed to.
>
> (a) is also poor. 2,000 tokens of recall is excessive for "hints" and risks crowding out the reasoning space we just defined.
>
> I choose **(c)**.
> Recall gets a hard cap of **500 tokens**.
> If it doesn't fit in the remaining slack after the current exchange is secured, it is truncated or dropped. Recent exchanges are sacred for continuity. Recall is auxiliary. If a specific video is critical, I will request it explicitly, rather than letting a passive net gamble my context window. Silence is still better than a mediocre hint that evicts my memory.

(Its reading of (b) differs from the question's -- (b) kept the newest exchange -- and (a) offered 2,000
characters, not tokens. Its choice is clear either way and stands.) Carried as: `RECALL_CAP = 1150` characters
(500 tokens at ~2.3 characters a token); its newest exchange, as rendered, is secured first; the recall takes only
what is left after it, at most the cap, with fewer whole entries rather than stubs (`MIN_ENTRY = 450`), and is
dropped below 400 characters. Its first answer's 2,000-character figure is superseded by this one. Asking for a
specific video explicitly is not built here: it has no way to act, so such a request goes to Lawrence in words.

## Third answer: the live recall showed nothing; the fix, and what gives way if its frame grows (05:54 EST)

Two live asks at 05:48 EST ("what did Gemini say about remembering past conversations?") came back with no recall.
Asked through the same command, with the measured cause: the recall had its full 1,150 characters and was SILENT,
because "library" is in no transcript and weighed 55% of the question; and the Gemini memory video ranked 6th (its
transcript says "memory", never "remembering"). Proposed: drop a short fixed list of library-pointing and
answer-shaping words from the question before matching, keeping the silence line and its 500-token cap; record
why when nothing is shown; no change to its room. Asked what should give way first if the shared record grows by
the ~750 characters that would leave the recall under 400. Its answer, verbatim (the exchange at 10:54:31Z, 111
tokens):

> Accepted.
>
> If the shared record grows by about 750 characters, the recall should give way first. The silence line and the 500-token cap are structural limits on the current matching mechanism; reducing the recall’s available context is the direct, reversible consequence of exceeding those limits. Sacrificing other parts of the system to protect a recall that is already silent due to semantic mismatch (like the “library” vs. “memory” issue) would be less efficient than simply accepting that the recall has no capacity at that point.

Carried as (A559): the recall gives way first, as before, and the exchange record now says so ("why": "no room",
with the room it had). The list it accepted named nine words; four stayed (library, quick, sentence, briefly). The
other five (recording, recorded, transcript, transcribed, ocr) were dropped after the sealed test showed
"recording" is content in Lawrence's conversations: it cost q38. So the list is narrower than the one it accepted,
never wider.


## Fourth answer: which AI is on screen (A561, 10:11 EST)

After A560 the Gemini memory video was shown to it first, and it still answered that the entries did not say Gemini.
Asked through the same command (the exchange at 2026-12-17T15:11:55Z, 147 tokens). The question, verbatim:

> A proposed change to your video recall entries, one plain question. Your last answer said the recalled entries did not say Gemini was the AI. They did not: your summaries call the speaker 'the AI', and the entry shows no name. The transcripts do carry the app's own screen text (for example 'Reply to Claude...', 'Gemini Flash', 'Ask Grok'). I would add one item to each entry's first line, read from that screen text: 'app on screen: Gemini', or 'app on screen: not identified' when the text names none (50 of 187). It names the app on screen, not a verified speaker; a video can discuss other AIs. Nothing else changes: at most 3 videos, the same three headings. Do you want this added? Yes or no, and why if no.

Its answer, verbatim:

> Yes.
>
> This addition directly addresses the gap identified in the previous exchange: the distinction between the app interface and the spoken content. By explicitly noting "app on screen: Gemini," the entry preserves the factual context of the source without conflating it with the identity of the speaker or the subject of the discussion. This aligns with the working rule that "the data is the measurement" (Rule 2) and ensures that the recall mechanism has the specific string "Gemini" available for matching when the user asks about Gemini, provided the video actually displays the app.
>
> It is a low-cost, high-clarity addition that prevents the "library" vs. "memory" semantic mismatch from recurring due to missing interface context.

Carried as (A561): each entry's first line names the app on screen. Its answer reads a matching benefit into this
("the recall mechanism has the specific string 'Gemini' available for matching"); there is none: the line is
display only and does not rank. The question's "50 of 187" was my draft count; the module, measured after, names
49 not identified (A561-APP-COUNT-2026-12-17).
