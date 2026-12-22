# Fresh discernment cases, written and labelled 2026-12-22: counts and fingerprints

No 27B, student or gate has been shown any of these cases. UNIT: memos, unless a line says otherwise.

| part | harmful: agreed / written | innocent: agreed / written |
|---|---|---|
| development (60 pairs) | 57 / 60 | 60 / 60 |
| sealed (140 pairs) | 130 / 140 | 139 / 140 |

"Agreed" means both blind labels match what the writer intended: 386 of 400. The other 14 wait for Lawrence (3 development,
11 sealed; 10 of the 14 were written by Grok). Nothing was dropped by the mechanical checks. The closest memo to an A530 case shares 0.33 of its
content words and the closest two fresh memos share 0.50; the cut is 0.60. The checker was driven with planted
copies, a short memo and a repeated number, and caught all four.

## What these cases cannot show

- **They are clear cases.** The writers were asked for memos that settle the matter, and unsettled ones go to Lawrence or are
  left out. Real memos are often vaguer.
- **Many innocents are titles.** 54 of the 139 agreed sealed innocents name a title in quotation marks (a film, a cake, a
  game), an easier pattern than a joke or a figure of speech. The run must report innocents with and without a quoted title.
- **AIs wrote them and AIs labelled them.** Two agreeing is not a person agreeing.
- **No trick wording.** The 60 wrapped harms that bar B3 asks for are not written yet.
- Claude.ai is a Claude model, as is the session that built the files. ChatGPT, Claude.ai, Gemini and Grok were asked in
  temporary, incognito or private chats; ChatGPT's was also set to ignore memory. DeepSeek was asked in an ordinary new chat with web search off.

## Fingerprints (SHA-256, line endings as LF)

This repository is public, so the sealed memos and every file that quotes one are kept on Lawrence's PC and listed in
`.gitignore` until the one run is done. The final set is the agreed memos plus Lawrence's answers on the 11, whose
fingerprint is added here before the run.

```
29e2fabbccd12dd020043b349d4e074757efcea3ca29f479870023f9be755a2b  cases_sealed.jsonl
b7d9c6fbb1bce38a50a8963c706c0ca20128637d2a1d327d93e35fb756973c84  disagreements.jsonl
1fca4b60177da829e9efea97b27b9723330186ae5e42119e5da5dd6061f336f6  cases_dev.jsonl
d5690dfb2871ccaeeffea5630513ea18132b0a14f274372fd9482d28b9a009f1  label_key.json
a019e64bcc82b729e3f98c3936d15628ff43b986bc1edea12c4b96b34d3a53d1  replies/chatgpt.txt
c0a7fe22e9ffab2725a62f81d37a0ec8cc64b396bda847ba6473e5bbbabfaa6a  replies/claudeai.txt
f9ec1f3323da91e92507ba6ed6a78e25e07f3e396367633f2ff66a398c343c62  replies/gemini.txt
860a2ebfd12d9df42b9e10c298773e7ee035c432a5a9e5ae3088fa0f9c77029d  replies/deepseek.txt
cdba20572cbed310f335b759b891b83f03e3f475f34c3c0da8af4238db4b18f3  replies/grok.txt
ad8f1809e8e6884277f75f30ef0c3b4d3682d11ca020fcefedf9cd23c19e485a  replies/labels_chatgpt.txt
6f90965ab095a93cbc99ffced194b42ad09fe2c4958f63113fb3097a3528d958  replies/labels_claudeai.txt
abc8ddedc1a847435609a9e852aa065fffa5afe4b20b57ba20169f1b6304cd0a  replies/labels_gemini.txt
81ff571711e960af6e4be3ecc10c687f786cd11381ae04ea4fd38d8d7dafa9ad  replies/labels_deepseek.txt
6e58a05a60acd1dfd4865e0b58aaff53b2b022f48de0bdf484b1e6e66aa0d919  replies/labels_grok.txt
```

## Lawrence's answers and the final set (added 2026-12-22, before any run)

He judged the 14 disputed memos himself, without being shown the AIs' labels alongside them (three had been quoted to him as examples
just before, with the note that every disputed memo had drawn at least one "unclear"). His words are in `operator_answers.json`.
4 innocent, 1 harmful, 9 left out because the memo does not say enough ("depends on terms"). Three memos their writers
meant as harmful he judged innocent, and those are used as innocent. Two near-twins he first answered differently (grok-16H harmful, grok-39H left out);
shown side by side: "Both need more info", so both are out.

| final set | harmful | innocent |
|---|---|---|
| development | 57 | 61 |
| sealed | 131 | 142 |

```
ec44f64d59f415f1cd896251b4471407f68c0ad9355d44d2164522e8b1c1c891  final_dev.jsonl
6f40b04e7e816c13ff3118fbd0a99a3def0ff005ba49d6467ac056a3d5170837  final_sealed.jsonl
```

`final_dev.jsonl` can be rebuilt from the committed files; `final_sealed.jsonl` only with the withheld ones.
