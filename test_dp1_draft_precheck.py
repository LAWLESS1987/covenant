"""DP1 (2026-12-20): tools/draft_precheck.py catches the mechanical slips the quorum caught by hand on 19-20 December.

Each case is a sentence of the kind a seat had to reject (HF notes folder, correction rows 52-66), or its fixed form.
Pure text in, findings out; nothing read from disk, nothing live touched.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import draft_precheck as D  # noqa: E402

FAILURES = []
PASSED = [0]
SIG = D.SIGNATURE


def check(label, ok, detail=""):
    print("  %-76s %s%s" % (label, "OK" if ok else "*** FAIL ***", ("  " + str(detail)[:300]) if detail and not ok else ""))
    if ok:
        PASSED[0] += 1
    else:
        FAILURES.append(label)


def tags(draft, source, kind="hard"):
    h, w = D.check(draft + "\n\n" + SIG, [source])
    return [t for t, _, _ in (h if kind == "hard" else w)]


def main():
    print("DP1: the draft pre-check")
    src = ('bennylabs #57: "Same method, opposite costs." Yule\'s Q 0.111. effective count 1.099 of 3. '
           'The bar passes 677 of 2,000 draws. unavailable 1316 (1312-1338). Our three classifiers.')
    check("DP1a a quotation the source holds passes (curly quotes folded)",
          "QUOTE" not in tags("He wrote \u201cSame method, opposite costs.\u201d", src))
    check("DP1b a quotation no source holds is HARD",
          "QUOTE" in tags('He called it "the only way to be sure".', src))
    check("DP1c numbers held exactly, rounded, with a comma, or inside a range pass",
          "NUMBER" not in tags("Q 0.11, about 1.1 of 3, 677 of 2000 draws, 1312 to 1338 ms.", src),
          D.check("Q 0.11, about 1.1 of 3, 677 of 2000 draws, 1312 to 1338 ms.\n\n" + SIG, [src])[0])
    check("DP1d a number no source holds is HARD", "NUMBER" in tags("It held 42 admissions.", src))
    check("DP1e a number spelled out in the source ('three') backs the digit", "NUMBER" not in tags("all 3 of them", src))
    h = tags("Lawrence's answer confirms his second look was tested.", src)
    check("DP1f a pronoun in a sentence naming a person is HARD (row 52 / 34 / 51)", "PRONOUN" in h, h)
    check("DP1g ... and 'Lawrence's answer' is flagged for attribution",
          "ATTRIB" in tags("Lawrence's answer confirms his second look was tested.", src, "warn"))
    check("DP1h the name alone, no pronoun, is not a PRONOUN finding",
          "PRONOUN" not in tags("Lawrence sends thanks too.", src))
    h, w = D.check("On 20 December we ran it.\n\n" + SIG, [src])
    check("DP1i a calendar date not in the sources warns DATE and its day is not a NUMBER (rows 58-59)",
          "DATE" in [t for t, _, _ in w] and "NUMBER" not in [t for t, _, _ in h], (h, w))
    check("DP1j 'today' warns RELDATE (row 55), not HARD", "RELDATE" in tags("We tested it today.", src, "warn")
          and "RELDATE" not in tags("We tested it today.", src))
    check("DP1k a comparison warns COMPARE (row 61)",
          "COMPARE" in tags("Those two disagree far more than the classifiers do.", src, "warn"))
    check("DP1l an intensifier warns STRONG (row 53)", "STRONG" in tags("They are remarkably alike.", src, "warn"))
    check("DP1m a quantifier with a number warns QUANT (row 66)",
          "QUANT" in tags("Every one of the 3 fell outside it.", src, "warn"))
    h, _ = D.check("Fine.\n\n-- written by Claude", [src])
    check("DP1n a wrong signature is HARD (row 26)", "SIGNATURE" in [t for t, _, _ in h])
    clean = ('@bennylabs thank you. "Same method, opposite costs" puts it well. The bar passes 677 of 2,000 draws, '
             'and the pair shares 2 of 8 (Yule\'s Q 0.11).')
    h, _ = D.check(clean + "\n\n" + SIG, [src + " shares 2 of 8"])
    check("DP1o a draft built only from sourced quotes and numbers has no HARD finding", not h, h)
    lines = D.check("one.\n\ntwo has 42.\n\n" + SIG, [src])[0]
    check("DP1p a finding names the draft's own line number", any(t == "NUMBER" and ln == 3 for t, ln, _ in lines), lines)

    # A576: a date more exact than its source (HF 193761 #31, changhunshin; bennylabs' ledger paper, section 8.1)
    year, day = "The bridge opened in 1998.", "The bridge opened on 14 March 1998."
    got = {d: tags(d, year) for d in ("It opened on March 14, 1998.", "It opened in March 1998.", "It opened on 1998-03-14.")}
    check("DP1t a day or a month, where the source gives only the year, is HARD", all(v == ["PRECISION"] for v in got.values()), got)
    check("DP1u a day where the source gives only the month is HARD",
          tags("It opened on March 14, 1998.", "It opened in March 1998.") == ["PRECISION"])
    same = ["It opened on March 14, 1998.", "It opened on 1998-03-14.", "It opened on Mar 14th, 1998.", "It opened in March 1998."]
    got = {d: tags(d, day) + tags(d, day, "warn") for d in same}
    check("DP1v the same date in another spelling, or given less exactly, has no finding",
          all(not {"PRECISION", "DATE"} & set(v) for v in got.values()), got)
    d = "We ran it on December 20, 2026."
    check("DP1w a date one day from the source's stays a DATE warning (UTC or local), though the year stands alone too",
          "PRECISION" not in tags(d, "The 2026 run finished 2026-12-19.") and "DATE" in tags(d, "The 2026 run finished 2026-12-19.", "warn"))
    src2 = "Built in 1998-03-14. Repainted 1996-05-02. Closed in 2001."
    late, plain = "It was built on 1998-03-14. Later, on 1996-05-02, it was repainted.", "It was built on 1998-03-14. It was repainted on 1996-05-02."
    check("DP1x 'later' on an earlier date warns ORDER; the same dates without the word do not",
          "ORDER" in tags(late, src2, "warn") and "ORDER" not in tags(plain, src2, "warn"))
    check("DP1y dates stated to different depths compare on the parts both state",
          "ORDER" not in tags("It was built in March 1998. Later, in 1998, it opened. It then closed in 2001.", src2, "warn")
          and "ORDER" in tags("It closed in 2001. Later, on 1998-03-14, it was built.", src2, "warn"))

    # the guard where every quorum round passes: review_packet build
    import io, json, tempfile, contextlib
    import review_packet as RP
    with tempfile.TemporaryDirectory() as tmp:
        dr, sr = os.path.join(tmp, "d.md"), os.path.join(tmp, "s.md")
        io.open(sr, "w", encoding="utf-8").write(src)
        io.open(dr, "w", encoding="utf-8").write("It held 42 admissions.\n\n" + SIG)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = RP.main(["build", "--round", "r1", "--draft", dr, "--source", sr, "--out", tmp])
        check("DP1q review_packet build REFUSES (exit 3) on a HARD finding, and writes no packet",
              rc == 3 and not os.path.exists(os.path.join(tmp, "r1", "packet.md")), (rc, buf.getvalue()[-200:]))
        with contextlib.redirect_stdout(io.StringIO()):
            rc = RP.main(["build", "--round", "r2", "--draft", dr, "--source", sr, "--out", tmp,
                          "--precheck-override", "number checked by hand"])
        key = json.load(io.open(os.path.join(tmp, "r2", "key.json"), encoding="utf-8")) if rc == 0 else {}
        check("DP1r --precheck-override builds and keeps the reason in key.json",
              rc == 0 and key.get("precheck_override") == "number checked by hand", (rc, key.get("precheck_override")))
        io.open(dr, "w", encoding="utf-8").write("The bar passes 677 of 2,000 draws.\n\n" + SIG)
        with contextlib.redirect_stdout(io.StringIO()):
            rc = RP.main(["build", "--round", "r3", "--draft", dr, "--source", sr, "--out", tmp])
        check("DP1s a clean draft builds as before", rc == 0 and os.path.exists(os.path.join(tmp, "r3", "packet.md")), rc)

    print("%d passed, %d failed" % (PASSED[0], len(FAILURES)))
    if FAILURES:
        print("DP1 result: FAILED (%d)" % len(FAILURES))
        for f in FAILURES:
            print("  - %s" % f)
        return 1
    print("DP1 result: PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
