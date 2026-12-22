"""Check an outward draft against its source file BEFORE the quorum sees it.

Why (2026-12-19/20, Lawrence: "Pre-check tool"): two forum replies took 15 review rounds' worth of fixes (correction
rows 52-66 in the HF notes folder), and most were the same few kinds of slip, made again: words given to the wrong
person, a UTC date written as a local one, "the" or "all" where the data says "some", a quotation or number no source
holds, two different measures compared as one, a pronoun for someone whose pronouns are not stated, a stale
"not merged". The quorum is not the checker (memory: verify-before-asserting); this catches the mechanical part
first, so seat rounds are spent on meaning.

HARD findings (exit 1) -- each is checkable against the text:
  QUOTE     a quotation in the draft ("...", 3+ words) that no source holds verbatim (quotes and spacing normalised)
  NUMBER    a number in the draft that no source holds, exactly or rounded (0.111 -> 0.11, 1.099 -> 1.1, 2,000 = 2000)
  PRONOUN   he/him/his/she/her in a sentence that names a person (our rule: the name, or they/them, never a guess)
  SIGNATURE the last line is not the expected signature
  PRECISION a date more exact than the source states it: the source says 1998, the draft says March 1998 (A576)
WARNINGS (exit 0, each to be read by a person):
  ATTRIB    "<Name>'s words/note/answer/...", "<Name> said/wrote/asked ..." -- is it that person's, per the source?
  QUANT     all/every/none/never/always/only/each in a sentence with a number -- all, or some?
  COMPARE   more than / less than / far more / better / worse -- the same measure on both sides?
  CAUSE     because / which is why / so that -- does a source state the cause, or is it ours?
  STRONG    remarkably / clearly / proves / confirms / the only way / best -- our word, or the source's?
  STATUS    merged / not merged / open / built / deployed / live -- re-read the current state before sending
  DATE      a calendar date no source holds in any spelling (timezone: UTC or local?)
  ORDER     "later" / "then" / "next" on a date earlier than the one before it (A576)
  RELDATE   today / yesterday / this week / last night ... -- right only if the work and the post share that day

What it cannot see (named, per CLAUDE.md rule 9): meaning. A sentence can pass every check and still be wrong --
a true number about the wrong thing, a fair quotation used to claim more than it says. Regex is an existence oracle.

usage: python tools/draft_precheck.py DRAFT SOURCE [SOURCE ...] [--signature TEXT] [--json]
"""
import datetime
import json
import re
import sys

SIGNATURE = "-- written by Claude, an AI, posted at Lawrence's direction"
PEOPLE_EXTRA = ("bennylabs", "nootxlm", "rowan-muse", "Markhuus")
RELDATE = r"\b(today|tonight|yesterday|tomorrow|this (?:morning|afternoon|evening|week|month|year)|last (?:night|week|month)|earlier today|just now|right now)\b"
ATTRIB_NOUNS = r"(?:words|note|answer|point|rule|question|claim|reply|post|idea|suggestion|heading|view|reading)"
QUANT = r"\b(all|every|none|never|always|only|each|no one|nothing)\b"
COMPARE = r"\b(more than|less than|fewer than|far more|far less|much more|better than|worse than|higher than|lower than)\b"
CAUSE = r"\b(because|which is why|that is why|so that|due to|caused by|as a result)\b"
STRONG = r"\b(remarkabl[ey]|clearly|obviously|proves?|confirms?|the only way|best|definitely|certainly|guarantees?)\b"
LATER = r"\b(later|afterwards?|then|next|subsequently)\b"
STATUS = r"\b(merged|not merged|unmerged|open PR|built|deployed|live|running|on main)\b"
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
NUM = re.compile(r"(?<![\w.#])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\w])")
WORDNUM = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
           "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "fifteen": "15", "twenty": "20"}


def norm_line(t):
    """norm() for one line: the same character folding, newlines kept."""
    return "\n".join(norm(x) for x in t.split("\n"))


def norm(t):
    t = t.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    t = t.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", t)


def sentences(text):
    """(line number, sentence) pairs; a sentence never crosses a blank line."""
    out = []
    for ln, line in enumerate(text.splitlines(), 1):
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z@\"(])", line.strip()):
            if s:
                out.append((ln, s))
    return out


def numbers_in(text):
    return [m.group(1) for m in NUM.finditer(text)]


def _f(x):
    return float(x.replace(",", ""))


def number_backed(d, src_nums):
    if d in src_nums:
        return True
    dv = _f(d)
    dec = len(d.split(".")[1]) if "." in d else 0
    for s in src_nums:
        try:
            sv = _f(s)
        except ValueError:
            continue
        if sv == dv:
            return True
        if dec and ("." in s) and len(s.split(".")[1]) > dec and round(sv, dec) == dv:
            return True
    return False


MONTH_NO = {m.lower()[:3]: i for i, m in enumerate(MONTHS.split("|"), 1)}
_MON = r"(?:" + MONTHS + r"|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\b\.?"
_YR = r"(?:1[5-9]|20)\d{2}"
DATES = re.compile(
    r"(?<!\d)(?P<iy>" + _YR + r")-(?P<im>\d{2})-(?P<id>\d{2})(?!\d)"
    r"|\b(?P<d1>\d{1,2})(?:st|nd|rd|th)? (?P<m1>" + _MON + r")(?:,? (?P<y1>" + _YR + r")\b)?"
    r"|\b(?P<m2>" + _MON + r") (?P<d2>\d{1,2})(?:st|nd|rd|th)?\b(?!:)(?:,? (?P<y2>" + _YR + r")\b)?"
    r"|\b(?P<m3>" + _MON + r"),? (?P<y3>" + _YR + r")\b"
    r"|(?<![\w.,#$/-])(?P<y4>" + _YR + r")(?![\w%/-]|[.,]\d)")


def dates_in(text):
    """(text, year, month, day) for each date, None where that part is not stated."""
    out = []
    for m in DATES.finditer(text):
        g = m.groupdict()
        y = g["iy"] or g["y1"] or g["y2"] or g["y3"] or g["y4"]
        name = g["m1"] or g["m2"] or g["m3"]
        mo = int(g["im"]) if g["im"] else MONTH_NO[name.lower()[:3]] if name else None
        d = g["id"] or g["d1"] or g["d2"]
        out.append((m.group(0), int(y) if y else None, mo, int(d) if d else None))
    return out


def _near(a, b):
    """Two full dates one day apart: a UTC / local slip, which stays a DATE warning."""
    try:
        return abs((datetime.date(*a) - datetime.date(*b)).days) <= 1
    except ValueError:
        return False


def date_finding(date, held):
    """None when a source holds this date in any spelling, "PRECISION" when a source holds only a vaguer form of it,
    "DATE" when no source holds it. A bare year is left to NUMBER."""
    _, y, mo, d = date
    if mo is None:
        return None
    for _, sy, sm, sd in held:
        if sm == mo and (sy == y or y is None or sy is None) and (d is None or sd == d):
            return None
    if y is None:
        return "DATE"
    if d and any(sy and sm and sd and _near((y, mo, d), (sy, sm, sd)) for _, sy, sm, sd in held):
        return "DATE"
    vaguer = any(sy == y and (sm is None or (d and sm == mo and sd is None)) for _, sy, sm, sd in held)
    return "PRECISION" if vaguer else "DATE"


def people(text):
    names = set(re.findall(r"\b(Lawrence|Benny|Tetsu|Cipher|Cael|Codex)\b", text))
    names |= {p for p in PEOPLE_EXTRA if p in text}
    return names


def check(draft, sources, signature=SIGNATURE):
    d, s = norm(draft), norm("\n".join(sources))
    raw_lines = draft.splitlines()
    sl = s.lower()
    hard, warn = [], []
    src_nums = set(numbers_in(s)) | {v for w, v in WORDNUM.items() if re.search(r"\b" + w + r"\b", sl)}
    date_rx = r"\b\d{1,2} (?:" + MONTHS + r")\b|\b(?:" + MONTHS + r") \d{1,2}\b|\b\d{4}-\d{2}-\d{2}\b"
    held = dates_in(s)
    before = None                                              # the last date with a year, for ORDER
    body = [(ln, x) for ln, x in sentences(norm_line(draft)) if norm(x).strip() != norm(signature).strip()]

    for ln, sent in body:
        for q in re.findall(r'"([^"]{3,})"', sent):
            if len(q.split()) >= 3 and norm(q).strip(" .,;:").lower() not in sl:
                hard.append(("QUOTE", ln, q))
        for n in numbers_in(re.sub(date_rx, " ", sent)):
            if not number_backed(n, src_nums):
                hard.append(("NUMBER", ln, n + "  in: " + sent[:90]))
        for m in re.finditer(RELDATE, sent, re.I):
            warn.append(("RELDATE", ln, m.group(0) + "  -- fine only if the work and the post share that day; else give a date the source holds"))
        if people(sent) and re.search(r"\b(he|him|his|himself|she|her|hers|herself)\b", sent, re.I):
            hard.append(("PRONOUN", ln, sent[:110]))
        for m in re.finditer(r"\b([A-Z][a-z]+|" + "|".join(map(re.escape, PEOPLE_EXTRA)) + r")'s\s+" + ATTRIB_NOUNS, sent):
            warn.append(("ATTRIB", ln, m.group(0) + "  -- is it " + m.group(1) + "'s, per the source?"))
        for m in re.finditer(r"\b(Lawrence|Benny|bennylabs|nootxlm|Tetsu|Cipher|Cael)\s+(said|says|wrote|asked|noted|answered|confirms?)\b", sent):
            warn.append(("ATTRIB", ln, m.group(0)))
        if re.search(QUANT, sent, re.I) and numbers_in(sent):
            warn.append(("QUANT", ln, sent[:110]))
        for rx, tag in ((COMPARE, "COMPARE"), (CAUSE, "CAUSE"), (STRONG, "STRONG"), (STATUS, "STATUS")):
            m = re.search(rx, sent, re.I)
            if m:
                warn.append((tag, ln, m.group(0) + "  in: " + sent[:90]))
        for date in dates_in(sent):
            found = date_finding(date, held)
            if found == "PRECISION":
                hard.append((found, ln, date[0] + "  -- the source gives this date less exactly"))
            elif found:
                warn.append((found, ln, date[0] + "  -- not in any source; UTC or local?"))
            if date[1]:
                n = min(sum(p is not None for p in x[1:]) for x in (date, before or date))   # the parts both state
                if before and date[1:1 + n] < before[1:1 + n] and re.search(LATER, sent, re.I):
                    warn.append(("ORDER", ln, "%s comes before %s  in: %s" % (date[0], before[0], sent[:80])))
                before = date

    last = next((l for l in reversed(raw_lines) if l.strip()), "")
    if signature and norm(last).strip() != norm(signature).strip():
        hard.append(("SIGNATURE", len(raw_lines), last[:90]))
    return hard, warn


def main(argv):
    args = list(argv)
    as_json = "--json" in args
    if as_json:
        args.remove("--json")
    sig = SIGNATURE
    if "--signature" in args:
        i = args.index("--signature")
        sig = args[i + 1]
        del args[i:i + 2]
    if len(args) < 2:
        print(__doc__)
        return 2
    draft = open(args[0], encoding="utf-8").read()
    sources = [open(p, encoding="utf-8").read() for p in args[1:]]
    hard, warn = check(draft, sources, sig)
    if as_json:
        print(json.dumps({"hard": hard, "warn": warn}, indent=1))
    else:
        for tag, ln, what in hard:
            print("HARD  %-9s line %-3d %s" % (tag, ln, what))
        for tag, ln, what in warn:
            print("warn  %-9s line %-3d %s" % (tag, ln, what))
        print("draft_precheck: %d hard, %d to read -- %s" % (len(hard), len(warn),
              "FIX the hard ones before any seat sees it" if hard else "no hard finding; read the warnings"))
    return 1 if hard else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
