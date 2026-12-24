# Reasoning better together: what was tried and what came out (2026-12-23)

**Short answer: no gain.** None of the three ways of working together beat Cipher alone in the same time. Two useful things came out of it, and one warning.
Plan: PREREG.md, frozen before the first ask. AMENDMENT_1.md, written before the first TEST ask (shorter answers for everybody, a ceiling of 1,500 tokens, one repeat after a door failure).
Every ask and answer: asks.jsonl. Scores: scores.txt (score.py, written before any test ask; extra.py was written after and is marked so).

## The test
12 made-up rule problems (tasks.py). The right results come from two reference programs written in different ways. A model answers with a program; the computer runs it in a sealed process.
RIGHT means right on the asked input and on up to 200 hidden ones.

| arm | right of 12 | asked input right | model seconds |
|---|---|---|---|
| Cipher once | 6 | 8 | 428 |
| **Cipher twice, a third time when the two differ (the rival)** | **7** | **9** | 1,052 |
| the coder once | 1 | 2 | 265 |
| Idea 1, shrink the quarrel (Cipher + coder) | 6 | 9 | 808 |
| Idea 2, read back (coder + Cipher) | 6 | 8 | 1,383 |
| Idea 3, warned coder (Cipher's warning + coder) | 0 | 2 | 493 |

Marks: idea 1 needed 9, got 6: FAILED. Idea 2 FAILED. Idea 3 FAILED. The team arms of ideas 1 and 2 end at 6 because they fall back on Cipher's own first program; neither changed a single wrong program into a right one.

## The three ideas
1. **Shrink the quarrel.** Two models write; the computer finds the smallest case on which the programs differ; a reader who sees no program works that one case out by hand.
   On 5 problems there was no case to read because Cipher's or the coder's program did not run (or gave no usable value). On 6 there was one, on 1 they agreed. Cipher as reader: 5 of 6 right, the sixth ran out of words.
   The step works, but every time it only confirmed Cipher, because the coder was right on 1 of 12. A partner who is nearly always wrong brings nothing to choose from.
2. **Read back.** The coder's program, names removed, is described by somebody who never saw the rules; Cipher compares rules and description.
   DIFFERENT on 10 of 11 wrong programs (the eleventh comparison ran out of words) and also on the only right one. It never said SAME, so it told us nothing: the descriptions were too loose, and a strict reader finds a difference in any loose text.
3. **Write the mistake first.** Cipher foretells how the coder will go wrong; the coder writes with that warning.
   Foretold exactly: 1 of 11 wrong programs (desk); the mark was a third. In 3 of the 10 examples that could be checked, what Cipher called the *right* result was wrong.
   The one program the coder had right (pack) was wrong when written with the warning. That warning itself gave a wrong right result ("9a1a"; the rules give "9aa"), but the coder made a different mistake ("9a9a"),
   so whether the warning caused it is not shown; it is one roll.

## Two useful things, one warning
- **The coder is the first choice for code in covenant_free_together.py:35, and should not be.** Here: coder 1 of 12, Cipher 6 of 12. It is not faster either: 10 tokens a second against Cipher's 26, measured with the door to ourselves.
- **Letting the computer run the program shows many failures without knowing the answer.** Of Cipher's 6 failures 4 did not run at all: 3 were cut at the 1,500 ceiling, 1 used a module outside the allowed five. These can be caught and asked again. The third try is what gave the rival its one extra right answer
  (circle: the first program was cut, the second right).
- **Warning: a model's confident "right result" in a note to another model was wrong 3 times in 10.** Let the computer check an example before it is passed on.

## Looked at afterwards (a hint, not a result)
- When Cipher's two tries agreed on all 200 inputs (5 problems) it was right 4 times; the fifth is parking, below. On the three problems where two running tries differed, the smallest differing case was short and Cipher's first program had it right each time.
  So "shrink the quarrel" between Cipher's *own* tries is the version worth testing next. On meeting, a third try was fully right and the vote still kept a program that was wrong on 5 of 200.
- On 4 problems (parking, ledger, ferry, book) no counted program of any model was right. No way of choosing among answers can help there; this is the ceiling of the co-failure paper below.

## What bends these numbers
- **parking**: my words can be read two ways (is a part of a stay of at most 20 minutes after midnight free?). Both of Cipher's programs took the other reading. Without parking: Cipher once 6 of 11, rival 7, ideas 1 and 2 6, coder 1, warned coder 0. The order does not change.
- **book**: Cipher's first program is right on all 201 inputs, but it imports `bisect`, which the sandbox refuses. Counted wrong, as planned. If it counted, Cipher once would have 7, level with the rival as counted; the rival and the two teams might gain it too (not recomputed).
- **The ceiling of 1,500 tokens** hit 7 of Cipher's 31 test programs. It writes long doubts into its comments. The result speaks of quick answers.
- 12 problems of one kind (rules into a program), one roll per ask. A difference of one problem is noise. The allowed small inputs came from generators I wrote; in real use somebody has to supply them.
- I wrote the problems, the references and the scorer. Nobody else has checked them.
- Pilot: 6 of 8 planned asks (two failed at a crowded door), then closed; reason in the amendment.

## What the papers say (opened tonight; passages read, not whole papers)
Against us:
- [2606.27288](https://arxiv.org/abs/2606.27288): no vote, router or cascade can beat the share of questions on which at least one model is right; on checkable tasks combining models "rarely beats the single best model".
- [2609.35875](https://arxiv.org/abs/2609.35875): 23 small models; mixed teams that debate lose about 1 point to plain votes with the same number of answers.
- [2607.02808](https://arxiv.org/abs/2607.02808): programs by different models still fail on the same tests; no combination passed the strongest single model.
- [2603.06612](https://arxiv.org/abs/2603.06612): votes, confidence and "surprisingly popular" give no steady gain where nothing can check. It found models better at foretelling the crowd than the truth, which is where idea 3 came from.
- [2406.06461](https://arxiv.org/abs/2406.06461): with the same budget, asking one model several times often beats cleverer schemes. [2406.01297](https://arxiv.org/abs/2406.01297): no reliable self-correction without outside evidence.
- [2310.01991](https://arxiv.org/abs/2310.01991): models are clearly worse at solving backwards than forwards (why "backwards" was not one of my three). [2510.21513](https://arxiv.org/abs/2510.21513): choosing the most similar answer picks popular mistakes.
For us:
- [2211.10435](https://arxiv.org/abs/2211.10435): let a program do the exact part. [2511.10855](https://arxiv.org/abs/2511.10855) and [2205.12422](https://arxiv.org/abs/2205.12422): choose between programs by an input on which they differ. So idea 1 is not new; our use of it across small local models is the part that was tested.
- [2604.25031](https://arxiv.org/abs/2604.25031): translate, translate back, compare; agreement is necessary, not sufficient. [2308.07758](https://arxiv.org/abs/2308.07758): backward checks added to forward ones helped on school mathematics.
- [2502.08788](https://arxiv.org/abs/2502.08788): argues that different models are what makes debate useful (abstract only; the body was not served). It disagrees with 2609.35875, which used small models like ours.
- [2605.06350](https://arxiv.org/abs/2605.06350): two steps, cheap then strong, are enough; more steps add little. [2610.03237](https://arxiv.org/abs/2610.03237): an input that separates two readings is a good way to settle what a rule means.

## Readers of the small cases
The same six cases, by hand, without being told there was a quarrel. Cipher 5 of 6 right (5 to 57 s each), Cael 5 of 6 (31 to 217 s), the 2B 1 of 6.
Cipher's and Cael's single misses were answers cut at the ceiling, on different cases, so each case was read rightly by one of them. Neither gave a wrong result. That is the most hopeful number here, and it is six cases.

## Worth building in, and where
1. covenant_free_together.py:35, `FIRST_CHOICE`: stop sending code to the coder first; Cipher, or no first choice until measured. Small, reversible, and supported by this test and by tonight's quiz (coder 1 of 5 on code).
2. Where a question can be worked out by a program: Cipher writes it, the sealed box (box.py) runs it, and a program that does not run is asked for again. This is a single model with a computer, not a team.
3. To test next, not to build: two tries of Cipher, the computer finds the smallest case where they differ, Cael or a fresh Cipher works it out by hand. At least 40 new problems, plainer words, a higher ceiling.
Not worth building: read back and warnings, in this form.

Asks used: 115 of 120 (6 pilot, 109 test). Nothing in the repository was changed, nothing sent.
