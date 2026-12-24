# Reasoning better together: plan, written before the first ask (2026-12-23)

**Question.** Can small, different local models, on one shared card, get more right than the best of them alone *in the same machine time*?
**What the papers say first** (opened tonight; REPORT.md has the links): votes, debate and "are you sure?" do not beat asking the best model again with the same
effort; no choice among answers can beat the questions on which all are wrong; gains come where something outside the models can check. So none of the three
ideas is a vote. Each one makes something a computer or a second reader can check.

## Tasks
tasks.py: 16 made-up rule problems (parking price, pill times, taken-back ledger entries, a circle that turns round...). The answer to each is computed by two reference
programs written in different ways; they agree on 3,000 made-up inputs each (circle 163 and backup 250, all there are). PILOT = shift, tank, clock, stock. TEST = the other 12.
**Right** = the model's program gives the reference's result on the asked input and on all of up to 200 hidden inputs (seed 99). Second measure: right on the asked input only.
Everybody may let the computer run a program, the single model too.

## The arms (N = 12)
- **S1** Cipher once. **S2** (the rival) Cipher asked twice; when the two programs differ on any of 200 made-up inputs (seed 0), a third time; the program whose
  results match the others' most often wins, the first on a tie. **K1** the coder once. The rival is the better of S2 and K1.
- **Idea 1, shrink the quarrel.** Cipher's first and the coder's program run on the same 200 inputs. No difference: done. Otherwise the computer finds the *smallest* input on which
  they differ, and a reader who sees neither program, and is not told there is a quarrel, works that one small case out by hand from the rules. The program that gives the reader's result wins; neither: Cipher's.
  Registered reader: Cipher in a fresh ask. Cael, then the 2B, read the same cases as far as asks allow (measured, not used).
- **Idea 2, read back** (as a pilot repeats an order to the tower). The coder's program is stripped of comments and names (v1, v2...), and the coder, in a fresh ask without the rules, says in
  plain sentences what it does. Cipher compares the two texts, rules and description, and never sees a program. SAME: keep the coder's program. DIFFERENT: use Cipher's first program.
- **Idea 3, write the mistake first** (the unorthodox one). Papers find models better at foretelling what other models will say than at telling what is true. So Cipher is asked for no
  answer at all, only: how will the smaller model get this wrong, with the smallest example, its wrong result and the right one. The coder then writes its program with that warning.
  Checked by the computer: does the coder's *unwarned* program give exactly the wrong result Cipher foretold?

## Marks
- Idea 1 passes: at least 2 more of 12 right than the rival, in no more time than S2.
- Idea 2 passes: at least 70% of the coder's wrong programs called DIFFERENT, at most 25% of its right ones, and the end result not below S1.
- Idea 3 passes: warned coder at least 3 more right than unwarned, and not below S1. Foretelling: the exact wrong result on at least a third of the coder's wrong programs.
- With 12 problems, even 5 to 0 in one direction is p = 0.06 (two-sided sign test). A pass here is a reason to test on more, never a proof.

## Time
Per ask: words written (tokens) divided by that model's own median speed tonight, because other scripts share the door; the seconds on the clock are reported too. Loading a model onto the card is not
in the first number and counts against every team.

## Asks, at most 120
Pilot 4 x (Cipher, coder) = 8. Cipher: 12 + 12 programs, 12 warnings, 12 comparisons, up to 12 third asks, up to 12 readings. Coder: 12 plain, 12 warned, 12 read-backs. That is at most 116; what is left goes to Cael and the 2B
as readers. If the cap comes near, third asks and Cael's readings are the first to be cut, and the report says so.
**Pilot rule.** If Cipher and the coder both get 4 of 4, the problems are too easy: I make the TEST problems harder before any TEST ask and say so. Otherwise nothing changes.
**No ask is repeated for a better answer.** An ask that fails at the door counts as used; its program counts as wrong for whoever wrote it. If models agree with each other against my reference,
I read the rules again; a problem whose words are at fault is reported, and the totals are given with and without it.
