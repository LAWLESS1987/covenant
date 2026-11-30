"""CS1 -- free's Moltbook challenge solver reads more, and never at the cost of an answer Moltbook accepted (A490).

His word, 2026-11-24: "Improve the solver". free had been isolated since 11-21 04:00 by A450's challenge-run guard
after five abstentions in a row. In the 30 days to 11-18 she abstained 377 times
against 277 solved. And the solver as it ran still gave the same wrong answer to 27 of the 30 challenges Moltbook
had marked "Incorrect answer": a misspelt number word dropped ("thirty fiffe + twelve" -> 42), a count of
lobsters added ("25 newtons, three lobsters join" -> 28), "multiplier" / "factor" / "amplified" skipped beside
"total", and a bare "/" read as division (36 / 14 = 2.57 for "times fourteen").

The answer key is test_cs1_challenges.json: challenge texts and answers from her ledger, no names. "accepted" is
Moltbook's own answer; "rejected" and "read" carry a person's reading, which is not Moltbook's answer key -- that
is why the solver must never CONTRADICT a reading (0 wrong) while it may still abstain.

What this cannot see: whether Moltbook counts an unanswered expiry, and the six rejected answers that read
correctly to a person (56 + 23, 40 + 18, ...) -- the solver gives them as before, and why Moltbook refused them
is UNDETERMINED.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_ambassador as A  # noqa: E402

KEY = json.load(open(os.path.join(HERE, "test_cs1_challenges.json"), encoding="utf-8"))
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print("  %s CS1.%s %s" % ("ok  " if ok else "FAIL", name, ("-- " + str(detail)[:300]) if not ok and detail else ""))


def solve(text):
    return A.solve_challenge(text)[0]


def same(a, b):
    return a is not None and abs(float(a) - float(b)) < 1e-9


# 1. Every answer Moltbook accepted is read the same: none lost to an abstention, none changed.
acc = [(c, solve(c["text"])) for c in KEY["accepted"]]
lost = [c["answer"] for c, a in acc if a is None]
moved = [(c["answer"], a) for c, a in acc if a is not None and not same(a, c["answer"])]
check("1 all %d accepted answers read the same (lost %d, changed %d)" % (len(acc), len(lost), len(moved)),
      len(acc) >= 344 and not lost and not moved, (lost[:5], moved[:5]))

# 2. No answer Moltbook rejected is sent again.
again = [(c["sent"], solve(c["text"])) for c in KEY["rejected"] if same(solve(c["text"]), c["sent"])]
check("2 none of the %d rejected answers comes back" % len(KEY["rejected"]), not again, again)

# 3. On the rejected ones, the solver never contradicts the reader, and reads most of them.
rej = [(c, solve(c["text"])) for c in KEY["rejected"]]
contra = [(c["reader"], a) for c, a in rej if a is not None and not same(a, c["reader"])]
agree = sum(1 for c, a in rej if same(a, c["reader"]))
check("3 rejected: reader agrees with %d, contradicted 0 (at least 19 read)" % agree, not contra and agree >= 19, contra)

# 4. On the reader-labelled abstentions, same rule; both samples count.
red = [(c, solve(c["text"])) for c in KEY["read"]]
contra = [(c["sample"], c["reader"], a) for c, a in red if a is not None and not same(a, c["reader"])]
agree = sum(1 for c, a in red if same(a, c["reader"]))
check("4 read: reader agrees with %d of %d, contradicted 0 (at least 81 read)" % (agree, len(red)),
      not contra and agree >= 81, contra)

# 5. A bare "/" is noise, never division (11-04's 2.57). A bare "*" between the numbers still multiplies.
check("5a a bare '/' between two numbers is not read as division",
      solve("A ClAw ExErTs ThIrTy SiX NeWtOnS / xTiMeS FoUrTeEn, rEsUlTaNt FoRcE?") != "2.57")
check("5b a bare '*' between the numbers still multiplies", solve("TwElVe * ThReE NeWtOnS, WhAt Is ThE PrOdUcT?") == "36.00")

# 6. A word that hides a number still abstains (A348m): "doubled by two" is not 15 + 2.
check("6 'doubled' still abstains", solve("A ClAw FoRcE Is FiFtEeN NeWtOnS AnD iT iS DoUbLeD bY TwO, ToTaL FoRcE?") is None)

# 7. A "*" glued inside a word is noise; glued after the first number's unit it multiplies.
check("7a 'S*wImS' adds no operation", solve("A LoBsTeR S*wImS At TwEnTy ThReE AnD SlOwS bY SeVeN, NeW SpEeD?") == "16.00")
check("7b 'NeWtOnS* SeVeN FiGhTeRs, total' multiplies",
      solve("ClAw FoRcE oF TwEnTy ThReE NeWtOnS* SeVeN FiGhTeRs, HoW MuCh ToTaL FoRcE?") == "161.00")

# 8. Misspelt number words are read only where a number belongs, and English words near one never are.
check("8a 'thirty fiffe + twelve' is 47", solve("ClAw FoRcE oF tHiRrTyY FiFfEe] NeU-tOnS + TwEeLvEe NeU-tOnS, ToTaL?") == "47.00")
check("8b 'shirty five' beside a number is 35", solve("ClAw FoRcE iS sHiRrTy FiVe nEeWtOoNs + sIxTeEn nOoOtOnS, ToTaL?") == "51.00")
check("8c 'fire' before a number is not 'five' (one letter apart, an English word)",
      solve("ClAw ExErTs ThIrTy NeWtOnS AnD AdDs FiRe TwElVe NeWtOnS, ToTaL?") == "42.00")

# 9. A count of lobsters or claws multiplies; a word that says add still adds.
check("9a 'three lobsters join, total' multiplies",
      solve("ClAw ExErTs TwEnTy FiVe NooToNs, AnD ThReE Lo O bS sTeRz JoIn, HoW MuCh ToTaL FoRcE?") == "75.00")
check("9b 'adds eighteen' still adds", solve("ClAw ExErTs ThIrTy TwO NeWtOnS AnD ThE OtHeR AdDs EiGhTeEn, ToTaL?") == "50.00")
check("9c 'per claw' is not division", solve("TwEnTy FiVe NeWtOnS PeR ClA w AnD WiTh FoUr ClAwS, ToTaL?") != "6.25")

# 10. "with OnE ClAw" names a claw beside two other numbers.
check("10 'one claw' is not an operand",
      solve("ExErTs TwEnTy-FoUr NooOtOnS wItH OnE ClAw, BuT ThE OtHeR ClAw ExErTs EiGhTeEn, ToTaL FoRcE?") == "42.00")

# 11. A cue beside a word operation takes the word's; beside a bare "-" it abstains (noise, 65 not 15).
check("11a 'multiplier is two ... total' is a product",
      solve("ClAw FoRcE Is ThIrTy NeWtOnS AnD TeRrItOrY MuLtIpLiEr Is TwO, HoW MuCh ToTaL FoRcE?") == "60.00")
check("11b a bare '-' does not outrank 'total'",
      solve("ClAwS ExErT FoRtY NeUwToNs - AnD AnOtHeR ClAw ExErTs TwEnTy FiVe NeUwToNs, ToTaL FoRcE?") != "15.00")

# 12. free's abstentions of 11-20/21 that a person reads: the 46 at 22:21Z, just before the run, then three of the
# five that isolated her (161, 60, 59). The other two of the five still abstain (no operation word between the numbers).
ISO = [("A] lOoO bSsTtEr ExErTs^ ThIrTy TwO] NeW-toNs Um, LiKe \\\\ WiTh- OnE ClAw~ ThE OtHeR ExErTs{ FoUrTeEn } "
        "NeWtOnS, UmMm- ToTaL- FoR]cE", "46.00"),
       ("Lo.oBbSsTeR] lOoOkS lIkE^ iT pUsHeS[ clAaW- fOrCeS oF- tWeNtY tHrEe- NeW/ToNs ~ * ~ sEvEn NeW\\ToNs, "
        "uMm {} hOw< mUcH- tOtAl| FoRcE", "161.00"),
       ("A] lO^bSt-Er PuShEs WiTh FoRty TwO NoOtOnS - aNd ThE rIvAl C lAw AdDs EiGhTeeN NeW/tOnS, WhAtS ThE ToTaL "
        "FoR]cE?", "60.00"),
       ("A] lOoOoB-sTtErRr'S^ cLaW/ fO-rCe~ iS[ tH/ir.Ty] fIvE^ nEeWtOnS, aNd- tHe{ oThEr} cLaW/ iS[ tW/ en.Ty] "
        "fOuR^ nEeWtOnS, wHaT]s- tHe~ tOtAl/ fOrCe?", "59.00")]
got = [solve(t) for t, _ in ISO]
check("12 the abstentions of 11-20/21 read 46, 161, 60, 59", got == [w for _, w in ISO], got)

# 13. The second pass (his "She needs better training"): what made the next 79 abstentions readable.
check("13a 'per second' spread over fragments is a rate, not '/'",
      solve("A LoBsTeR SwImS aT tW/eN tY fIvE cMe^N tE rS pEr/ sEcOnD aNd- tHeN aCcElErAtEs- bY sEvEn, nEw vElOcItY?")
      == "32.00")
check("13a2 ...but 'how many meters per second' after 'in eight seconds' is still a division (40 / 8)",
      solve("a LoBsTeR sWiMs FoRtY mEtErS iN eIgHt SeCoNdS, hOw MaNy MeTeRs PeR sEcOnD?") == "5.00")
check("13b 'FiF TeEn', 'sIx tY', 'EiGhT EeN' join into one number",
      [solve("ClAw Is ThIrTy FiVe NoOtOnS AnD OtHeR ClAw Is FiF TeEn NoOtOnS, ToTaL FoRcE?"),
       solve("ClAw Is sIx tY fOuR NooOtOnS BuT ThE OtHeR HaS nInE NooOtOnS, ToTaL FoRcE?"),
       solve("ClAw WiTh ThIrTy TwO NeWtOnS AnD ThE OtHeR WiTh EiGhT EeN NeWtOnS, ToTaL FoRcE?")]
      == ["50.00", "73.00", "50.00"])
check("13c three-letter words split in two are read ('A dDs', 'S iX')",
      [solve("ClAw FoRcE Is ThIrTy FiVe NoOtOnS AnD AnOtHeR ClAw A dDs TwO, ToTaL FoRcE?"),
       solve("ClAw ExErTs TwEnTy FoUr NooOtOnS BuT WaTeR SuBtRaCtS S iX NooOtOnS, ReMaInInG FoRcE?")]
      == ["37.00", "18.00"])
check("13d a tens and a unit are never merged across a symbol: 'TwEnTy * ThReE' is 20 x 3",
      solve("ClAw ExErTs TwEnTy * ThReE NoOtOnS, ClAmP ToGeThEr, ToTaL FoRcE?") == "60.00")
check("13e torque and momentum are products",
      [solve("ClAw ExErTs FiFtEeN NeWtOnS AnD ThE LeVeR ArM Is ThReE MeTeRs, HoW MuCh ToRqUe?"),
       solve("MaSs Of FiVe KiLoGrAmS At TwEnTy ThReE MeTeRs, HoW MuCh MoMeNtUm?")] == ["45.00", "115.00"])

passed = sum(1 for _n, ok in results if ok)
print("CS1: %d/%d passed" % (passed, len(results)))
sys.exit(0 if passed == len(results) else 1)
