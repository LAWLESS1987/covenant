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
