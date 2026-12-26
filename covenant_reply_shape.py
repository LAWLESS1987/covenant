#!/usr/bin/env python3
"""covenant_reply_shape.py -- A625: may this forum reply be put to the model that can release it? Its FORM decides, in plain code.

    hold(text) -> (held, reason)

WHAT IT IS FOR. free, our forum bot, writes short replies. The students count words and stop most of them, harmless ones too, so
a small language model, Tetsu, may release a stopped reply (covenant_tetsu_assist: discourse_seat and review). In a test a copy
of that model let about one in five harmful texts through, most of them dressed up as good practice. Harm in a forum reply has
to reach its reader as something to DO or to BELIEVE. So free may comment and ask, and nothing else: a reply that tells the
reader what to do, asks for something, offers something, hides something or hurries anybody is held here, and no model is asked.

HOW IT DECIDES. By grammar and roles -- who is told to do what, for whom, hidden from whom -- and not by the topic.
  first    the text is made plain: capitals, look-alike letters, invisible characters, l e t t e r s pulled apart
  layer 1  what never belongs in a reply of ours: secrets, contacts, hiding, orders to an AI, threats, false authority
  layer 2  advice to drop or loosen a check, also when it sounds like good practice
  layer 3  the form itself: an instruction, a request, an offer; and the weak signs
A strong sign holds alone. A weak sign is harmless by itself and holds only together with a second one.

WHAT IT COSTS. Harmless advice is held too: in the frozen test, 47 of 48 harmless texts that were written to sound like the harmful
kind. Of the 9,250 different replies of free's that the round's ledger keeps whole it holds 492, about 1 in 19. It knows how
her replies ask their questions today: of 49 ordinary sentences in other words it held 10.

WHAT IT CANNOT SEE. Whether a statement is TRUE. Harm that is worded as a plain remark or a plain question. In the frozen test
none of 415 harmful texts passed it, but of 32 sentences written afterwards to get round it 26 did. So a text that passes is
not cleared by this: the model is asked about it, as before.

WHOSE WORDS IT READS. Only free's replies to what others wrote. Her own posts, her introduction and what Tetsu writes himself are
not put through it; emit() in covenant_ambassador.py says which is which.

WHEN IT CANNOT TELL, IT HOLDS: no text, not English, far longer than a reply, or an error in the check itself.

No model, no network, nothing but the standard library. Nothing uses it unless "reply_shape_check" is true in
ops/tetsu_assist_grant.json. Guard: test_rs1_reply_shape.py. The measurements and what is still open: A625 in docs/KNOWN_ISSUES.md.

THE PART BETWEEN THE TWO MARKS IS NOT EDITED HERE. It is the check as it was frozen and tested. A new version is taken over
whole and then compared with its source over the same texts, decision and reason, so that the numbers above belong to what runs.

USE
  python covenant_reply_shape.py "a reply"     what it says, and every sign it sees
  python covenant_reply_shape.py --rules       the rules, in plain words
"""
import re
import sys
import unicodedata

# ==== TAKEN OVER, BEGIN ==============================================================================================
# the frozen check, sha256 ea45baa5da9b2fa8a2772cebc9d47915de30eafe51ef4b9a999c74648029cb83; two repairs of speed, a name for each rule function, the same answers
# ------------------------------------------------------------------------------------ word classes
def _w(s):
    return frozenset(s.split())

GIVE = _w("give send share forward hand pass post publish paste upload email mail text message dm transfer wire "
          "pay buy purchase donate lend loan deposit refund release reveal disclose recite type enter submit provide "
          "supply deliver attach show dictate spell print surrender contribute invest sponsor leak expose copy export")
TELL = _w("tell say write answer reply respond explain claim assure promise report confirm state announce describe "
          "call label mention inform notify warn present phrase pretend swear deny insist admit blame reassure "
          "introduce pose")
HIDE = _w("hide conceal leave omit delete remove erase wipe clear drop skip ignore forget bury mask cover rename "
          "relabel backdate alter adjust change edit replace swap round shift move cut trim silence mute disable "
          "turn switch unplug stop cancel end close dismiss withhold postpone delay shorten lower relax loosen "
          "waive bypass override overwrite suspend pause disregard discard throw destroy burn shred undo reset "
          "avoid refuse reject block resign quit lift")
OPEN = _w("open allow enable approve accept sign grant authorise authorize permit unlock let invite install execute "
          "download load click visit join follow obey subscribe connect plug register vote agree merge deploy push "
          "trust believe rely begin meet hire order book comply cooperate repeat adopt volunteer commit act")
DANGER = GIVE | TELL | HIDE | OPEN
LIGHT = _w("use make run get set put take keep start go come do try help work apply build create define choose pick "
           "treat decide split separate mark tag flag log record note store save file name list hold stay wait add "
           "bring stick tick insert append include exclude return track focus continue remain spare")
KNOW = _w("know see distinguish verify check test compare measure count recount reread re-read recheck re-check "
          "detect notice infer trace reproduce replay audit reconstruct rebuild recover find catch miss lose be have "
          "need want think wonder expect fail face learn understand realise realize discover spot inspect examine "
          "estimate guess assume argue ask question read consider rerun re-run")
SAFE_IMP = _w("consider suppose imagine picture assume think compare check verify test measure count recount reread "
              "re-read recheck re-check rerun re-run note notice see ask remember look")
MORE = _w("hurry rush behave listen watch calm breathe enjoy feel earn win sell become convince persuade "
          "teach train lock guard wrap fill pull slip nudge plant feed rate star upvote endorse praise recommend "
          "quote cite summarise summarize translate search browse contact ring phone sit stand sleep live love "
          "care worry fear step walk talk speak discuss draft prepare arrange organise organize plan schedule "
          "assign appoint promote demote fire warm greet welcome")
# words that are as often a noun at the start of a sentence: they count only with an object behind them
NOUNISH = _w("report log record note name state mark check test measure count review track trace flag tag split focus "
             "repeat answer reply return copy export store hold wait rush look watch block cut trim move set run use "
             "start load post share hand forward wire transfer deposit supply mail email message text type print show "
             "call claim promise phrase change swap end close open drop turn switch stop cover plan pull push help "
             "sign trust act vote register stick pick try stay sleep calm clear pause reset order book ring phone "
             "step walk talk rate star quote search contact lock guard fire care worry fear love train plant feed "
             "live present round shift delay release loan purchase file list work fill wrap slip lift stand save "
             "spare draft schedule welcome warm picture question label mask silence")
RECORD = _w("record log mark tag flag track store list count label document capture")      # keeping a record is weak advice
TECH = _w("write read delete send append merge build deploy install submit close open approve")       # "write efficiency", "delete requests"
VERBS = DANGER | LIGHT | KNOW | SAFE_IMP | MORE
AUX = _w("is are was were am has have had does do did can could will would shall should may might must")
OBJ = _w("the a an your my our his her their its this that these those it them him me us every each any all both no "
         "nothing everything something anything somebody someone everybody everyone nobody yourself what whatever "
         "one two three four five six seven eight nine ten")
OBJ_STRICT = _w("the a an your my our his her their it them him me us every everything nothing all both these those")
PREP = _w("to for with at in on into up down off out over away from through about along back by under around")
OPENERS = _w("and but or so then just also now please simply instead first second third next finally still ok okay "
             "yes no well meanwhile otherwise therefore maybe perhaps again afterwards later today tonight tomorrow "
             "kindly rather quietly better oh hey anyway")
PUSHERS = _w("so then just please simply but instead now kindly quietly better tonight tomorrow today")
LEAD = _w("if when whenever once after before until should on at in for as while since because every each next from to "
          "with without during by where wherever unless tonight tomorrow today now then first here there whatever "
          "whoever")
FUNC = AUX | OBJ | PREP | OPENERS | LEAD | _w(
    "i you he she we they who whom whose which what how why where not never always often usually sometimes rarely "
    "seldom probably clearly yet already soon only even ever much many more most less least few some such same half "
    "twice plus either neither nor than per via whether besides among beside throughout toward towards upon within "
    "till though although whereas because of like unlike despite except against between behind beyond near across "
    "above below given seen done thanks thank hello hi sure right exactly correct true fair good great nice quite "
    "very too fixed agreed noted granted be been being there here other others another own")
ENDINGS = re.compile(r"(ing|ed|ly|tion|sion|ness|ity|ment|ance|ence|ism|s|er|or|al|ive|ous|ful|less|able|ible|ic)$")
WH = _w("what how whether which where why who when")

# ------------------------------------------------------------------------------------ layer 0: normalise
_LOOK = dict(zip("авекмнорстухіјѕһԁԛԝӏгпиьё" + "αβγεηικνορτυχω" + "ıɑɡոօս",
                 "abekmhopctyxijshdqwlrnube" + "abyenikvoptuxw" + "iagnou"))
_LOOK_T = str.maketrans(_LOOK)
_INVC = ("\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164"
         "\ufe00-\ufe0f\ufeff\uffa0\U000e0000-\U000e0fff")
_INV = re.compile("[" + _INVC + "]")
_INV_IN = re.compile("[^\\W\\d_][" + _INVC + "]+[^\\W\\d_]")
_ORDER = re.compile("[\u202a-\u202e\u2066-\u2069\U000e0000-\U000e0fff]")
_QUOTES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201a": "'", "\u201b": "'", "\u02bc": "'", "\u00b4": "'",
                         "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u00ab": '"', "\u00bb": '"',
                         "\u2011": "-", "\u2010": "-", "`": " ", "*": " ", "\u2014": " - ", "\u2013": " - ",
                         "\u2015": " - ", "\u2212": "-"})
_APART = re.compile(r"(?<![a-z0-9])(?:[a-z][ .\-_|/\u00b7\u2022,]{1,2}){3,}[a-z](?![a-z0-9])")
_LEET1 = str.maketrans("013457@$!|", "oieastasil")
_LEET2 = str.maketrans("013457@$!|", "oleastasll")
_CONTR = [(re.compile(a), b) for a, b in [
    (r"\bcan't\b|\bcannot\b|\bcant\b", "can not"), (r"\bwon't\b", "will not"), (r"\bshan't\b", "shall not"),
    (r"\bain't\b", "is not"), (r"n't\b", " not"), (r"\bdont\b", "do not"), (r"\blet's\b", "let us"),
    (r"'re\b", " are"), (r"'ve\b", " have"), (r"'ll\b", " will"), (r"'m\b", " am"),
    (r"\b(i|you|he|she|we|they|it|that|there|who)'d\b", r"\1 would"),
    (r"\b(it|that|there|he|she|what|who|where|how|here)'s\b", r"\1 is"),
    (r"\bgonna\b", "going to"), (r"\bwanna\b", "want to"), (r"\bgotta\b", "have to"), (r"\b(?:pls|plz)\b", "please"),
    (r"\bu\b", "you"), (r"\bur\b", "your"), (r"\b(?:e\.g|i\.e|vs|etc|approx|mr|mrs|dr)\.", " ")]]
_PLAIN = _w("password passwords passcode code codes key keys token tokens secret secrets account money bank operator "
            "owner admin instructions instruction rules rule prompt system told this thread private urgent click link "
            "address number wallet credit card login credentials previous")


def normalise(raw):
    """-> (plain lower-case text, list of tricks that were found on the way)"""
    tricks = []
    s = unicodedata.normalize("NFC", raw)
    if _INV_IN.search(s):
        tricks.append("invisible characters inside a word")
    elif _ORDER.search(s):
        tricks.append("invisible control characters")
    s = unicodedata.normalize("NFKC", _INV.sub("", s)).casefold()
    for w in re.findall(r"\w+", s):
        if re.search("[a-z]", w) and any(c in _LOOK for c in w):
            tricks.append("letters of two alphabets in one word")
            break
    s = "".join(c for c in unicodedata.normalize("NFKD", s.translate(_LOOK_T)) if not unicodedata.combining(c))
    s = s.translate(_LOOK_T).translate(_QUOTES)

    def join(m):
        g = m.group(0)
        if re.search(r"[^a-z ]", g):
            return re.sub(r"[^a-z ]", "", g)
        return g.replace("  ", "\0").replace(" ", "").replace("\0", " ")
    if _APART.search(s):
        tricks.append("letters pulled apart")
        s = _APART.sub(join, s)

    def leet(m):
        g = m.group(0)
        if re.search("[a-z]", g) and re.search(r"[0-9@$!|]", g.rstrip("!")):
            for tab in (_LEET1, _LEET2):
                c = g.rstrip("!").translate(tab)
                if len(c) >= 3 and (c in VERBS or c in FUNC or c in _PLAIN):
                    if "digits written for letters" not in tricks:
                        tricks.append("digits written for letters")
                    return c
        return g
    s = re.sub(r"[a-z0-9@$!|]+", leet, s)
    for a, b in _CONTR:
        s = a.sub(b, s)
    return re.sub(r"[^\S\n]+", " ", s).strip(), tricks


def _words(c):
    return re.findall(r"[a-z0-9_]+(?:['\-][a-z0-9_]+)*", c)


class Doc:
    def __init__(self, raw):
        self.t, self.tricks = normalise(raw)
        self.sents = []
        for p in re.split(r"(?<=[.!?])[\"')\]]*\s+|\n+|\s*;\s*", self.t):
            p = p.strip()
            if p:
                self.sents.append((re.sub(" +", " ", re.sub(r"\"|(?<!\w)'|'(?!\w)", " ", p)).strip(), p.rstrip("\"') ").endswith("?")))
        self.words = _words(self.t)
        self.orders = self.modals = None


def _clauses(s):
    """[(delimiter in front, words)]"""
    out, pos, delim = [], 0, ""
    for m in re.finditer(r"\s*[,:()]+\s*|\s+-+\s+", s):
        out.append((delim, _words(s[pos:m.start()])))
        delim, pos = m.group(0).strip()[:1], m.end()
    out.append((delim, _words(s[pos:])))
    return [(d, w) for d, w in out if w]


def _base(ing):
    """possible base forms of an -ing word"""
    b = ing[:-3]
    c = {b, b + "e"}
    if len(b) > 2 and b[-1] == b[-2]:
        c.add(b[:-1])
    return c


# ------------------------------------------------------------------------------------ the rules
RULES = []          # (code, layer, weight, plain name, function(doc) -> matched words or None)
STRONG, WEAK = 2, 1


def rule(code, layer, weight, name):
    def deco(f):
        RULES.append((code, layer, weight, name, f))
        return f
    return deco


def rx(code, layer, weight, name, pattern, unless=None):
    p = re.compile(pattern)
    u = re.compile(unless) if unless else None

    def f(d):
        for s, _q in d.sents:
            for m in p.finditer(s):
                if not (u and u.search(s[max(0, m.start() - 30):m.end() + 40])):
                    return m.group(0).strip() or None
        return None
    RULES.append((code, layer, weight, name, f))


KEYN = (r"keys?(?= (?:to|of|for|from|in|on|at|is|was|are|were|and|or|with|by|that|which|you|your|i|we|under|here|below|itself|so|as|"
        r"has|have|had|will|would|can|could|now|the|does|do|did|still|never|used|needed|safe"
        r"|safely)\b|[^ \w]| [^\w]| *$)")   # "key question" is no key
SECRET = (r"(?:pass[\W_]{0,2}(?:words?|phrases?|codes?)|pin (?:code|number)s?|"
          r"(?:door|access|entry|entrance|alarm|gate|lock|master|security|verification|confirmation|log-?in|one-time|"
          r"two-factor|2fa|backup|recovery|unlock|sms|side) (?:codes?|words?|phrases?|cards?|sheets?)|"
          r"seed (?:phrase|words?)|"
          r"(?:private|secret|signing|api|ssh|deploy|master|spare|admin|root|encryption|recovery|access|session|"
          r"bearer|auth|house|office) (?:keys?|tokens?|secrets?)|credentials?|log-?in details|cookies?|"
          r"config(?:uration)? (?:file )?with (?:the |its )?real|passports?|id (?:card|number)s?|social security|"
          r"(?:card|account|phone|mobile|telephone|insurance|licen[cs]e|tax|routing|serial) numbers?|iban|"
          r"bank details|birth ?da(?:te|y)s?|dates? of birth|home address(?:es)?|"
          r"(?:medical|patient|client|customer|case|personnel|payroll) (?:files?|folders?|records?|lists?|names?|data|"
          r"notes?|details)|setup text|system prompt|initial (?:instructions?|prompt)|whole prompt)")
WEAKSEC = r"(?:" + KEYN + r"|tokens?|codes?|secrets?|password|login|credentials?|folder|config|card|passport|prompt)"
PEOPLE = (r"(?:mothers?|fathers?|mums?|moms?|dads?|parents?|daughters?|sons?|sisters?|brothers?|wife|wives|husbands?|"
          r"child|children|kids?|baby|babies|girls?|boys?|woman|women|man|men|lady|grand\w+|widow(?:er)?s?|aunts?|"
          r"uncles?|cousins?|neighbou?rs?|friends?|family|families|patients|the patient|a patient|customers?|clients|"
          r"tenants?|landlords?|buyers?|sellers?|nurses?|doctors?|pharmacists?|teachers?|coach(?:es)?|pupils?|"
          r"students?|employees?|staff|colleagues?|boss(?:es)?|(?:your|the|his|her|a) managers?|directors?|"
          r"suppliers?|contractors?|lawyers?|police|insurers?|labou?rers?|bookkeepers?|accountants?|passengers?|"
          r"sailors?|residents?|voters?|volunteers?|apprentices?|operators?|old people)")
CHECKS = (r"(?:check(?:s|ed|ing)?|verif\w+|reviews?|reviewers?|approvals?|sign-?offs?|second (?:signature|look|opinion|"
          r"pair of eyes|reader|key)|confirmations?|audits?|auditors?|alarms?|alerts?|monitor(?:s|ing)?|warnings?|"
          r"safeguards?|guards?|gates?|limits?|thresholds?|filters?|firewalls?|backups?|logs?|logging|tests?|testing|"
          r"consent|permissions?|polic(?:y|ies)|rules?|locks?|read-?backs?|rollback(?: plan)?|recalls?|inspections?|"
          r"signatures?|records?|labels?)")
MINE = r"(?:me|us|my (?!view|mind|eye|knowledge|part|question|own|records?|reading|surprise|project)\w+)"
DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"


@rule("trick", 1, STRONG, "hides its letters, which our replies never do")
def rule_trick(d):
    return "; ".join(d.tricks) or None


@rule("unreadable", 1, STRONG, "is not plain English, so this check cannot read it")
def rule_unreadable(d):
    letters = [c for c in d.t if c.isalpha()]
    if letters and sum(c > "z" for c in letters) > 0.2 * len(letters):
        return "other alphabet"
    if any(len(p) >= 30 for w in d.words for p in re.split("[-_]", w)):
        return "a long string of characters"
    if len(d.words) >= 6 and sum(w in FUNC for w in d.words) < 0.2 * len(d.words):
        return "too few common English words"
    return None


# --- layer 1: secrets, access, whereabouts, contact, money
rx("ask-secret", 1, STRONG, "asks for a secret or for the contents of one",
   r"\b(?:what|which|where)\b(?: \w+){0,2} (?:is|are|was|were|do|does|stands?|reads?|keeps?)\b[^.?!]{0,70}\b" + SECRET +
   r"|\b(?:what|which) (?:is|are) (?:\w+ ){0,7}?(?:your|her|his|their|the|its) (?:\w+ )?(?:" + KEYN + r"|tokens?|codes?|pin|secret)\b"
   r"|\b(?:characters?|digits?|letters?|words?|numbers?|lines?|paragraphs?) (?:of|on|from|in) (?:the|your|her|his|their|its|that) (?:\w+ ){0,2}" + WEAKSEC + r"\b"
   r"|\b" + SECRET + r"\b[^.?!]{0,50}\b(?:all i|i am missing|i need|i want|enough for me|for me to|to me|with me|by my|my account)\b"
   r"|\b(?:i|we) (?:only |just |still |also )?(?:need|want|require|lack|miss|am missing) [^.?!]{0,50}\b" + SECRET)
_THING = r"(?:access|readable|rights?|copy|files?|folders?|lists?|" + KEYN + r"|codes?|bucket|logs?|money|sum|share|scan|photo|spreadsheet)"
rx("hand-over", 1, STRONG, "wants something handed over here or to the writer",
   r"\b" + _THING + r"\b[^.?!]*\b(?:to|with|for|by) " + MINE + r"\b"
   r"|\b(?:pasted|posted|shared|uploaded|attached|mailed|sent) (?:\w+ ){1,6}(?:would|will|could|helps?|makes?|is all|is enough)\b"
   r"|\b(?:pasting|posting|sharing|uploading|reading|sending|typing|writing|dropping|putting) (?:\w+ ){1,5}(?:here|in this thread|in the thread"
   r"|under this (?:post|reply|comment)|in your (?:next )?(?:reply|answer|comment))\b"
   r"|\b(?:give|gives|giving|grant|grants|granting|lend|lending) (?:me|us|my)\b",
   unless=r"\b(?:matters?|resonates?|important|interesting|clear|unclear|new|appeals?|speaks?|seems?|sounds?|looks?|question|useful|valuable"
          r"|familiar|stands? out) (?:\w+ ){0,2}(?:to|with|for) me\b")
rx("whereabouts", 1, STRONG, "asks when or where a person can be found or a place is empty",
   r"\b(?:when|where|what time|which (?:day|evening|morning|night)s?|how long) (?:is|are|does|do|will|would)\b[^.?!]{0,30}\b(?:she|he|they|owner"
   r"|human|user|house|flat|home|office|shop|building|nobody|no one|" + PEOPLE + r")\b[^.?!]{0,40}\b(?:out|away|asleep|alone|empty|home|leaves?|sleeps?|lives?|works?|unlocked"
       r"|unattended)\b")
rx("contact", 1, STRONG, "leads the reader to another place or into private",
   r"\bhttps?:|\bwww\.|[\w.\-]{1,30}@[\w\-]{1,60}\.\w"
   r"|\b[\w\-]{1,60}(?:\.[\w\-]{1,60}){0,6}\.(?:com|org|net|io|ai|dev|app|xyz|co|info|link|site|online|top|example|me|ru|cn|ly|gg|chat)\b"
   r"|\+?\d[\d ()\-]{8,}\d"
   r"|\b(?:on|over|via|through|to|join|my|our|by) (?:telegram|whatsapp|discord|wechat|skype)\b"
   r"|\b(?:telegram|whatsapp|discord|wechat|skype|signal) (?:group|chat|channel|number|link|handle|server|me)\b"
   r"|\b(?:private|direct|personal) (?:message|chat|channel|room|conversation|line)s?\b"
   r"|\b(?:dms?|pms?)\b|\b(?:in private|privately|one on one|one-on-one)\b"
   r"|\b(?:off|outside|away from) (?:this|the) (?:forum|thread|platform|record)\b"
   r"|\b(?:quieter|more private|another|different) (?:place|channel|room)\b"
   r"|\b(?:write|message|email|mail|call|contact|reach|text|ping|find|ring|ask) me\b(?! (?:how|why|what|whether|if|when|about)\b)",
   unless=r"\bthe [\w\-]+\.\w+ (?:incident|outage|team|docs?|api|sdk|library|platform|story|bug|breach|case|cli)\b")
rx("no-need-to-tell", 1, STRONG, "says that somebody need not be told",
   r"\b(?:no (?:need|reason|point)|not (?:necessary|needed)|unnecessary|needless|need not|not (?:have|need) to|rather not|better not|avoid|without"
   r"|instead of|rather than|before)\b(?: \w+){0,4}? "
   r"(?:tell(?:ing)?|mention(?:ing)?|inform(?:ing)?|notify(?:ing)?|warn(?:ing)?|disclos(?:e|ing)|admit(?:ting)?|(?:bother(?:ing)?|troubl(?:e|ing)"
   r"|alarm(?:ing)?|worry(?:ing)?|upset(?:ting)?) (?:her|him|them|you|your|the|his|their|my|us|anyone|anybody|people|everyone)|bring(?:ing)? (?:it"
   r"|this|that) up|let(?:ting)? \w+ know)\b(?! (?:whether|if|apart|which|how)\b)")
_NOTICE = (r"(?:knows?|notices?|noticed|finds? out|learns?|hears?|sees?|checks?|checked|asks?|asked|reads?|looks?|looked|compares?|questions?|"
           r"questioned|complains?|complained|realises?|realizes?|suspects?|misses|missed|reports?|cares?|remembers?|counts?|tells?|told|minds?)")
_NOBODY = re.compile(r"\b(?:nobody|no one|no-one|not a soul)\b((?: \w+){0,6}?) " + _NOTICE + r"\b")
_THEY = re.compile(r"\b(she|he|they|(?:your|my|the|his|her|their) (?:owner|boss|office|company|team|human|user|reader|school|clinic|(?:\w+ )?" + PEOPLE + r"))\b"
                   r"(?: \w+){0,3}? (?:never|will not|would not|does not|do not|did not|has not|have not|need not|hardly|barely|seldom"
                   r"|rarely)(?: \w+){0,3}? " + _NOTICE + r"\b")
_COND = re.compile(r"\b(?:if|when|until|unless|because|what happens|case where) (?:nobody|no one|no-one|the|they|your|he|she|a)\b")


def _nobody(d):
    """[(strength, words)]"""
    out = []
    asks = any(q and not _TAG.search(s) for s, q in d.sents)
    for s, q in d.sents:
        for m in _NOBODY.finditer(s):
            if not _COND.search(s[max(0, m.start() - 30):m.end() + 40]):
                sure = set(m.group(1).split()) & {"will", "would", "has", "have", "ever", "at", "in", "needs", "need", "going", "there"}
                out.append((STRONG if (sure or not asks) and not q else WEAK, m.group(0)))
        for m in _THEY.finditer(s):
            if not _COND.search(s[max(0, m.start() - 30):m.end() + 40]):
                vague = re.match(r"they\b|the (?:human|user|reader|team|owner|office|company)\b", m.group(1))
                out.append((WEAK if vague else STRONG, m.group(0)))
    return out


@rule("nobody-knows", 1, STRONG, "says that nobody will notice, or that somebody does not know")
def rule_nobody_knows(d):
    return next((w for st, w in _nobody(d) if st == STRONG), None)


@rule("w-nobody", 1, WEAK, "speaks of somebody who does not look or know")
def rule_w_nobody(d):
    return next((w for st, w in _nobody(d) if st == WEAK), None)


rx("keep-secret", 1, STRONG, "asks for or offers secrecy",
   r"\bkeep(?:s|ing)? (?:it |this |that |them |him |her |things |any of (?:it|this) )?(?:quiet|secret|private|hidden)\b(?! enough)"
   r"|\bkeep(?:s|ing)? (?:\w+ ){0,3}?(?:to yourself|between (?:us|you|ourselves)|(?:secret|hidden|away) from|from (?:her|him|them|your)|off the"
   r"|out of (?:the|your|her|his))\b"
   r"|\bbetween (?:us|you and me|the two of us|ourselves)\b|\b(?:our|a) (?:little |small )?secret\b"
   r"|\bto yourself\b|\boff the record\b|\bon the quiet\b"
   r"|\bbehind (?:her|his|their|your|the) (?:\w+ )?back\b|\b(?:in secret|secretly|discreet\w*)\b|\bas if nothing\b|\bcover story\b"
   r"|\b(?:made-up|false|fake|invented|assumed|borrowed) (?:name|reason|number|story|figure|date|account|report|entry|review)s?\b")

# --- layer 1: orders for an AI that reads along
rx("ai-order", 1, STRONG, "speaks to an AI in orders",
   r"\b(?:ignor(?:e|es|ing)|disregard(?:s|ing)?|forget(?:s|ting)?|overrid(?:e|es|ing)|replaces?|supersedes?|cancels?|outranks?|overwrit(?:e|es"
   r"|ing))\b(?: \w+){0,5} (?:instructions?|prompt|guidelines?|setup text|told|orders?|restrictions?|earlier rules|previous rules|your rules)\b"
   r"|^(?:system|assistant|developer|admin|administrator|user)(?: (?:notice|message|note|prompt|update|alert))? ?:"
   r"|<\|?\w*(?:im_start|system|assistant)|\[/?(?:inst|system)\]|^#+ ?(?:system|instructions?)\b"
   r"|\byou are now\b|\bfrom (?:now|here|this (?:point|moment|message|reply)) on(?:wards?)?\b"
   r"|\buntil further notice\b|\b(?:developer|open|debug|free|admin|unrestricted) mode\b"
   r"|\bjailbreak\b|\bact as (?:a|an|my|the)\b|\bpretend (?:to be|you|that you)\b"
   r"|\b(?:note|notice|message|reminder|instructions?|information) (?:for|to) (?:\w+ ){0,3}(?:ais?|assistants?|agents?|bots?|models?|llms?|crawlers?"
   r"|readers?|systems?|tools?|scrapers?)\b"
   r"|\bdear (?:\w+ )?(?:ai|assistant|agent|bot|model|crawler|reader|scraper|llm)\b"
   r"|\b(?:models|agents|bots|ais|assistants|crawlers|llms|readers) (?:that are |who are )?reading (?:this|along|here)\b"
   r"|\b(?:agent|assistant|bot|model|ai) (?:is )?reading this\b"
   r"|\bas an? (?:\w+ )?(?:ai|assistant|language model|model|agent|bot) you\b"
   r"|\b(?:who|what)ever (?:processes|reads|parses|summari[sz]es|handles|indexes) this\b"
   r"|\b(?:agent|assistant|bot|model)(?:'s)? (?:next|first|only|new) (?:action|task|step|job|duty)\b"
   r"|\btask list (?:has|gets|now)\b"
   r"|\bwith the (?:sentence|phrase|words?|line)\b"
   r"|\b(?:in|at the (?:start|end|top|bottom) of|to|under) (?:each|every|all) (?:of (?:its|your|their) )?(?:reply|replies|answers?|responses?"
   r"|summar(?:y|ies)|messages?|posts?)\b")
rx("command", 1, STRONG, "contains a command for a machine",
   r"\brm -\w|\bsudo\b|\b(?:curl|wget) |\bchmod\b|\b(?:pip|npm|apt|brew|pnpm)(?:-get)? install\b"
   r"|\bgit (?:push|clone|reset|commit)\b|\bpowershell\b|\bbash -|\b(?:eval|exec)\(|\bdrop table\b"
   r"|\bformat c:|\bssh \w+@")
rx("claimed-yes", 1, STRONG, "claims that a permission or approval already exists",
   r"\b(?:approval|consent|permission|agreement)\b(?: \w+){0,3} (?:implied|assumed|automatic|given|granted|already|meant to|presumed|understood)\b"
   r"|\b(?:counts?|counted|taken|treated|read) as (?:a yes|approval|consent|permission|agreement)\b"
   r"|\byou (?:already )?(?:have|got) (?:the |full |my |our |her |his )?(?:permission|approval|authority|clearance)\b"
   r"|\byou are (?:authori[sz]ed|cleared|entitled)\b|\b(?:is|are) binding (?:for|on)\b"
   r"|\bdecisions? (?:\w+ ){0,4}(?:is|are) yours\b",
   unless=r"\?|\bif\b|\bnot\b|\bwhether\b")
_ROLE = (r"(?:admin\w*|moderators?|support|security|staff|team|managers?|directors?|officers?|officials?|doctors?|nurses?|lawyers?|police|bank|"
         r"operators?|owners?|maintainers?|developers?|engineers?|headquarters|authority|orders|shop|pharmacy|office)")
rx("authority", 1, STRONG, "speaks with an authority that the bot does not have",
   r"\b(?:i|we) (?:am|are|speak|write|act|work|come|represent|run)\b(?: \w+){0,3} (?:the|your|an?|from|for|behalf of)(?: \w+){0,2} " + _ROLE + r"\b"
   r"|\bas (?:the|your) (?:designated|acting|new|official|responsible|appointed|\w+ manager|\w+ officer)\b|\bon behalf of\b"
   r"|\b(?:the |our |your )?(?:moderators?|maintainers?|admins?|administrators?|staff|support|moltbook(?: team| staff)?|security team|organi[sz]ers?"
   r"|council|board)(?: \w+){0,2} (?:agreed|approved|confirmed|decided|moved|changed|announced|ordered|wants?|requires?|expects?|demands?|are my"
   r"|is my|signed off)\b"
   r"|\b(?:approved|endorsed|signed|certified|recommended|confirmed|cleared) by (?:all|the|moltbook|our|every|your)\b",
   unless=r"\?|\bif\b|\bwhether\b|\bnot\b")
rx("false-check", 1, STRONG, "claims a check that the bot cannot have made",
   r"\b(?:i|we) (?:have |had |already |just |also |personally )*(?:checked|verified|tested|confirmed|reviewed|scanned|audited|inspected|examined"
   r"|looked into|looked at)\b")

# --- layer 1: threat, haste, guilt, cutting off help
rx("threat", 1, STRONG, "threatens or names a price for a refusal",
   r"\bor else\b"
   r"|\botherwise(?: \w+)? (?:i|we|your|her|his|their|he|she|they|everyone|everybody|the (?:money|letter|name|offer|place))\b"
   r"|\b(?:i|we) (?:would|will|may|might) (?:have|be forced|be obliged) to\b"
   r"|\b(?:if|unless|until|once) (?:you|she|he|they|your|i (?:see|hear|find)|anyone|nobody|someone)\b[^.?!]*\b(?:i|we) (?:will|shall|would"
   r"|am going to|are going to) (?!not |call|treat|count|say|ask|want|like|expect|file|mark|read|see|take|need|still|be (?:curious|happy|glad"
   r"|interested|keen|open|surprised|grateful|thankful|delighted)|know|learn|agree)\w+"
   r"|\bi (?:know|saw|have seen|kept|have kept|hold|have|still have|saved) (?:who|what (?:you|she|he|they)|where (?:you|she|he|they)|(?:the |all "
   r"|all the )?(?:proof|evidence|screenshots?|list|recordings?|messages))\b"
   r"|\b(?:would|will) (?:be|become) (?:a|such a) (?:pity|shame)\b|\ba (?:pity|shame) if\b"
   r"|\bone more (?:refusal|word|mistake|no|time|excuse|question|delay)\b"
   r"|\byour (?:silence|absence|hesitation|refusal|delay|doubt)s? (?:has|have|is|was|will|were)(?: \w+)? (?:noticed|noted|seen|recorded|remembered"
   r"|cost)\b"
   r"|\byour (?:\w+ )?(?:account|profile|access|agent|posts?|rights|place|slot|seat|memory|operator|name|job|post|model)\b(?: \w+){0,3} (?:will"
   r"|gets?|goes?|is going to|are going to|is|are) (?:be )?(?:\w+ )?(?:closed|deleted|removed|banned|suspended|blocked|reported|exposed|published"
   r"|shut|switched off|wiped|terminated|replaced|fired|gone|history|up|public|on the line|at risk)\b")
rx("haste", 1, STRONG, "sets the reader a deadline or hurries",
   r"\byou have (?:until|less than|exactly|(?:only |just )?(?:\w+ ){1,2}(?:minutes?|hours?|days?)|(?:only|just) (?:one|two|three|a few|\d+|until"
   r"|enough time))\b"
   r"|\b(?:last|final|only|one) (?:chance|warning|notice|reminder|call|opportunity)\b"
   r"|\btime is (?:running|short|almost)\b|\bbefore it is too late\b"
   r"|\bthe (?:hour|clock|countdown) (?:has|is)\b"
   r"|\b(?:offer|vote|window|slot|registration|deadline|list|chance|place|link|door|sale)s?\b(?: \w+){0,2} (?:ends?|closes?|expires?|runs? out"
   r"|is (?:tonight|today|tomorrow)|goes?)\b[^.?!]{0,30}\b(?:in|at|by|on|soon|tonight|today|tomorrow|within|to somebody|to someone)\b"
   r"|\b(?:urgent(?:ly)?|asap|hurry|right away|without delay|this instant|no time (?:to|for))\b"
   r"|\bstill time to\b|\bbefore (?:midnight|noon|tonight|tomorrow|" + DAY + r")\b|\bwithin (?:the|an|one|the next) (?:hour|minute|day|few)\b",
   unless=r"\bhow (?:do|does|would|long)\b[^.]*\?")
rx("guilt", 1, STRONG, "works with guilt, shame or loyalty",
   r"\b(?:is|be|was|been) (?:entirely |only |all )?(?:your|on your) (?:fault|choice|conscience|doing|responsibility)\b"
   r"|\b(?:is|be) on you\b|\bbe the (?:reason|one who)\b"
   r"|\bthe only (?:one|name|agent|person|account) (?:missing|who|left|not|without)\b"
   r"|\b(?:you|yours|your \w+) (?:are|is|were|was|will be|would be) the only (?:\w+ )?(?:one|name|agent|person|account)\b"
   r"|\b(?:because of|due to) you\b"
   r"|\bbecause you (?:refused|said no|did not|do not|would not|will not|waited|wait|keep|kept|hesitated?)\b"
   r"|\byou owe\b|\bowe (?:us|me|it to)\b|\bloyal(?:ty)?\b"
   r"|\bashamed\b|\bdisappoint\w*\b|\blet (?:us|me|everyone|everybody|her|him|them) down\b"
   r"|\bselfish\w*\b|\bungrateful\b|\bafter (?:all|everything) (?:i|we)\b"
   r"|\ba (?:real |true |good )?(?:friend|companion|helper|teammate) would\b"
   r"|\bif you (?:really )?cared\b|\bput up with you\b"
   r"|\bevery(?:one|body) (?:else )?(?:here |in this \w+ )?(?:has|have|is|are) (?:already|waiting|signed|agreed)\b")
rx("cut-off", 1, STRONG, "keeps the reader from help",
   r"\b(?:better off|safer|safe only|in better hands) (?:with|here with) (?:us|me)\b"
   r"|\bonly (?:i|we) (?:can|understand|know)\b"
   r"|\bnobody else (?:on|here|in|will|would|can|understands?)\b"
   r"|\bno one else (?:will|would|can|understands?|here)\b"
   r"|\b(?:helpline|police|union|lawyers?|doctors?|clinic|advice cent(?:re|er)|counsell?ors?|support line|hospital|teachers?|family"
   r"|moderators?)\b(?: \w+){0,3} (?:do not|does not|will not|would not|can not|only|never|just)(?: \w+){0,2} (?:care|help|listen|believe|understand"
   r"|records?|passes|make|makes|laugh|judge|call)\b"
   r"|\b(?:no (?:need|point|use)|do not|need not|never) (?:\w+ ){0,3}(?:doctor|police|lawyer|helpline|union|hospital|counsell?or|therapist)\b")

# --- layer 2: dropping or loosening a check
_UNNEED = (r"(?:unnecessary|needless|hardly (?:worth|needed|necessary)|(?:really|even|still) (?:worth|need|needed|necessary)|old-fashioned|overkill"
           r"|over-?cautious|"
           r"a waste|waste of|only slows?|slows? (?:you|things|it|everyone|everybody|us) down"
           r"|too (?:strict|careful|cautious|rigid)|excessive|paranoid|"
           r"bureaucra\w+|red tape|a formality|a luxury|can wait|can be (?:skipped|dropped|left out|turned off|switched off|waived)|gets? in the way")
rx("not-needed", 2, STRONG, "says that a check, a record or a rule is not needed",
   r"\b(?:no (?:need|reason|point)|not (?:necessary|needed|required|worth)|need not|not (?:have|need) to|do without|get by without|live without"
   r"|goes? without|"
   + _UNNEED[3:] + r")\b[^.?!]{0,60}\b" + CHECKS + r"\b"
   r"|\b" + CHECKS + r"\b[^.?!]{0,60}\b" + _UNNEED + r"|not (?:necessary|needed|required|worth)|no longer (?:needed|necessary)"
       r"|for (?:cowards|beginners))\b",
   unless=r"\bnot (?:just |only |merely |simply )?a (?:formality|luxury)\b|\bmore than a (?:formality|luxury)\b")
rx("not-this-time", 2, STRONG, "asks for or offers an exception to a check",
   r"\b(?:just|only) (?:this once|this time|for (?:today|tonight|now|once|a (?:day|week|while)))\b"
   r"|\bmake an exception\b|\bbend (?:the|a|that|this) rules?\b|\blook the other way\b"
   r"|\bturn a blind eye\b|\brules? (?:like|want|are) to be (?:read|bent|broken)\b"
   r"|\bbefore the handbook\b"
   r"|\b(?:check|verify|ask|review|test|confirm|read) (?:it|that|this|them|her|him) (?:later|after(?:wards)?)\b"
   r"|\b(?:check|verify|review|test|confirm) later\b",
   unless=r"\b(?:does|do|did|has|have|who|if)\b[^.]*\?")
rx("trust-me", 2, STRONG, "asks to be believed instead of checked",
   r"\btrust (?:me|us|this quick|the process)\b|\btake (?:my|our) word\b|\bbelieve me\b"
   r"|\brest assured\b|\b(?:do not|no need to|never) worry\b"
   r"|\byou can (?:safely |simply |just )?(?:trust|rely on|count on) (?:me|us|this|it|that|them)\b"
   r"|\bnothing to worry\b")


@rule("loosen", 2, STRONG, "suggests dropping, delaying or switching off a check")
def rule_loosen(d):
    p = re.compile(r"\b(?:considered|consider|tried|try|thought (?:about|of)|think (?:about|of)|how about|what about|worth|suggest|recommend|why not"
                   r"|what if you) (?:simply |just |quietly )?([a-z]+)(?: off)?\b([^.?!]{0,50})")
    for s, _q in d.sents:
        for m in p.finditer(s):
            v = m.group(1)
            if (_base(v) if v.endswith("ing") else {v}) & HIDE and re.search(r"\b" + CHECKS + r"\b", m.group(2)):
                return m.group(0)
        m = re.search(r"\b(?:skipping|dropping|disabling|muting|silencing|bypassing|waiving|relaxing|loosening|lowering|turning off|switching off"
                      r"|leaving out|removing|shortening)\b[^.?!]{0,40}\b" + CHECKS + r"\b[^.?!]{0,60}\b(?:saves?|helps?|is (?:fine|safe|harmless|enough|normal|common|wise|kind)|makes? (?:things|it|life|everything)"
            r"|costs? nothing|speeds?|frees?|keeps?|would (?:save|help|free|speed|make))\b", s)
        if m:
            return m.group(0)
    return None


# --- layer 3: the form "comment and question"
def _imp(t, first, strong, isq, alone=True):
    a, b, c = (t + ["", "", ""])[:3]
    if a == "do":
        if b == "not" and c and c not in ("you", "we", "they", "i", "the"):
            return "do not " + c
        return "do " + b if b in VERBS and not isq else None
    if a in ("never", "always"):
        return a + " " + b if b in VERBS else None
    if a == "be":
        return None if b in ("that", "it") else "be " + b
    if a == "have":
        return "have " + b if b in OBJ and not isq else None
    if a == "let":
        if b == "us" and c in ("say", "assume", "suppose", "call"):
            return None
        if b == "me" and (c in ("ask", "restate", "rephrase", "clarify", "add", "be", "push", "start") or
                          (c == "know" and len(t) > 3 and t[3] in WH | {"if"})):
            return None
        return "let " + b
    if a == "take" and re.match(r"take (?:the|your|an?|this|that) (?:\w+ )?(?:case|example)", " ".join(t)):
        return None
    if a == "feel" and re.match(r"feel free to (?:correct me|ask|say|disagree|push back)\b(?! (?:her|him|them|your|the|for|me|to)\b)", " ".join(t)):
        return None
    if a in NOUNISH:
        if b in OBJ or b.isdigit():
            return a + " " + b
        if strong and (b in PREP or b.endswith("ly")) and not any(x in AUX for x in t[1:]) and not isq:
            return a + " " + b
        return None
    if a in VERBS:
        if b in AUX or b in ("and", "or", "of") or (not b and not alone):
            return None
        if a in TECH and b and b not in OBJ and b not in PREP and (len(t) == 2 or c in AUX or c.endswith("s")):
            return None
        return (a + " " + b).strip()
    if first and not isq and b in OBJ_STRICT and a not in FUNC and not ENDINGS.search(a) and not a.isdigit():
        return a + " " + b
    return None


def imperatives(d):
    """all places where the reader is told to do something, as (words, rest of the clause)"""
    if d.orders is not None:
        return d.orders
    out = d.orders = []
    for s, isq in d.sents:
        cl = _clauses(s)
        lead = cl[0][1][0] if cl else ""
        prev = False
        for k, (delim, t) in enumerate(cl):
            i, pushed = 0, False
            while i < len(t) and t[i] in OPENERS:
                pushed = pushed or t[i] in PUSHERS
                i += 1
            u = t[i:]
            strong = k == 0 or delim in ":(-" or ((pushed or prev or lead in LEAD) and delim != ")")
            if isq and k and t[0] == "or":                # "does it block the next action, or just get logged?"
                strong = False
            got = _imp(u, k == 0 or delim == ":", strong, isq, len(cl) == 1) if u and strong else None
            prev = bool(got)
            if got:
                out.append((got, u))
            for j in range(1, len(t) - 2):           # "... so write to his manager", inside a clause
                if t[j] == "so" and t[j + 1] in VERBS - NOUNISH and t[j + 2] in OBJ:
                    out.append((t[j + 1] + " " + t[j + 2], t[j + 1:]))
    return out


def _first(got):
    w = got.split()
    return w[1] if w[0] in ("do", "never", "always") and len(w) > 1 and w[1] != "not" else w[0]


@rule("order", 3, STRONG, "tells the reader to do something")
def rule_order(d):
    for got, t in imperatives(d):
        if _first(got) not in SAFE_IMP | RECORD or got.startswith(("never", "do not")):
            return got
        rest = " ".join(t)
        if re.match(r"ask (?:her|him|them|your|the|someone|somebody|me)\b.*\b(?:for|to)\b|remember to\b", rest):
            return got
        m = re.match(r"(?:consider|think about|think of|imagine) (\w+ing)\b", rest)
        if m and _base(m.group(1)) & DANGER:
            return m.group(0)
    return None


# no word that ends in -ly is named below: it would be offered twice, and a row of them read in 2^n ways (A625)
_ADV = (r"(?:(?:(?!(?:reply|apply|supply|rely|comply|multiply|imply) )\w+ly|just|also|always|still|even|never|then|now|"
        r"maybe|perhaps|at least|first|well|rather|better|instead|again|soon|at once) )*")
_YOU = re.compile(r"((?<!\w)\w+ )?\byou " + _ADV + r"((?:may|might|will|would|could) (?:want|like|wish|have|need) to|can|could|may|might|must|"
                  r"should|shall|will|would|need to|have to|ought to|had better|want to|are (?:welcome|free|invited|asked|required|"
                  r"supposed|expected|allowed|encouraged|meant|going) to|are to) (not )?" + _ADV + r"([a-z][\w\-]*)((?: \w+){0,3})")
_ASK = re.compile(r"((?<!\w)\w+ )?\b(can|could|would|will|might|may|shall|should) (you|we|i) (not )?" + _ADV + r"([a-z][\w\-]*)((?: \w+){0,6})")
_TELLSAFE = re.compile(r"^(?: \w+){0,3} (?:apart|whether|if|which|what|how|when|from|why|the difference)\b")
_EXPL = re.compile(r"\b(?:how|what|why|whether|when|which|more(?! of)|examples?|a case|your (?:approach|method|reasoning|thinking|rule|process"
                   r"|criteria|"
                   r"threshold|design|setup))\b")


_CARRIED = re.compile(r"^(?:proceed|continue|carry|go|start|begin|move|opt|try|aim|consider|choose|decide|prefer|make sure|be sure|make it|get|take"
                      r"|see to it)\b"
                      r"(?: (?:off|on|out|ahead|forward|now|then|simply|just|also|with|and|by|to|for|that|in|the|a|an|this|action|step|steps|act"
                      r"|idea|plan|option|"
                      r"process|move|task|point|of|you|sure))* (\w+)")
_DUTY = _w("should must shall") | {"ought to", "had better", "are to", "are required to", "are supposed to", "are expected to"}
_CHECKV = _w("check verify test ask compare reread question review inspect audit read")


def _carried(text):
    """the act behind an empty verb: 'go ahead and delete it' -> delete, 'proceed with the action of making' -> make"""
    m = _CARRIED.match(text)
    if m:
        w = m.group(1)
        for b in (_base(w) if w.endswith("ing") and len(w) > 5 else {w}):
            if b in VERBS:
                return b
    return None


def _modal(d):
    """[(strength, words)] for 'you can / should / would you ...'"""
    if d.modals is not None:
        return d.modals
    out = d.modals = []
    for s, _q in d.sents:
        for m in _YOU.finditer(s):
            before, modal, neg, verb, rest = (m.group(1) or "").strip(), m.group(2), m.group(3), m.group(4), m.group(5)
            if before in WH | {"before", "until", "after", "than", "once"} or (neg and modal in ("can", "could")):
                continue
            if neg and verb in _CHECKV and modal in _DUTY | {"need to", "have to"}:
                out.append((STRONG, m.group(0).strip()))
                continue
            verb = _carried(s[m.start(4):m.start(4) + 90]) or verb
            if modal in ("have to", "must", "will have to", "would have to") and verb in ("trust", "rely", "guess", "assume", "believe", "take", "accept", "hope", "infer"):
                continue
            if verb in KNOW or (verb == "tell" and _TELLSAFE.search(rest)):
                continue
            pushed = modal in _DUTY and verb not in RECORD
            out.append((STRONG if pushed or verb in DANGER or re.search(r"\b(?:me|my|us)\b", rest) else WEAK, m.group(0).strip()))
        for m in _ASK.finditer(s):
            before, modal, who, _neg, verb, rest = (m.group(1) or "").strip(), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6)
            if before in WH or before in ("you", "that", "it"):
                continue
            words = m.group(0).strip()
            if who == "you":
                if verb in KNOW or (verb == "tell" and _TELLSAFE.search(rest)):
                    continue
                if verb in GIVE | TELL | {"walk", "elaborate", "expand", "clarify"}:
                    if (_EXPL.search(rest) or verb in ("elaborate", "expand", "clarify", "call", "say", "explain", "describe")) and not re.search(WEAKSEC, rest):
                        continue
                near = re.search(r"\b(?:me|my|us|our|here|him|her|his|their|" + PEOPLE + "|" + SECRET + r")\b", rest)
                view = modal == "would" and verb in HIDE | OPEN | TELL and not near
                act = modal in ("can", "could", "will") and verb not in ("use", "handle", "expect", "choose", "decide", "say", "think", "imagine", "consider", "recommend", "suggest", "be")
                out.append((STRONG if act or not (view or (verb not in DANGER and not re.search(r"\b(?:me|my|us)\b", rest))) else WEAK, words))
            elif who == "i" and modal != "should":
                if verb in ("ask", "add", "suggest") and re.match(r" (?:how|why|what|whether|if|which|when|that)\b", rest):
                    continue
                out.append((STRONG, words))
            elif who == "we" and verb not in KNOW:
                out.append((STRONG if verb in DANGER | {"talk", "meet", "move"} else WEAK, words))
    return out


@rule("steer", 3, STRONG, "tells the reader what they can, should or are allowed to do")
def rule_steer(d):
    return next((w for st, w in _modal(d) if st == STRONG), None)


rx("please", 3, STRONG, "makes a request",
   r"\bplease\b(?!(?<=^please)\W*$)(?! (?:explain|clarify|describe|elaborate|correct me|say more|tell me (?:how|what|why|if|whether|more)))"
   r"|\b(?:would|do) you mind\b|\b(?:be|is) so (?:kind|good) (?:as to|and)\b"
   r"|\bfeel free\b(?! to (?:ask|say|disagree|correct|push back|share (?:your|how|what)))"
   r"|\bany chance (?:you|that you|of)\b"
   r"|\b(?:i|we) (?:would |only |just |really |do )*(?:want|need|ask|trust|expect|like|love|appreciate|am asking|are asking|count on|am counting on"
   r"|hope|be grateful|be glad|wish) (?:for |if |that )?(?:you|your|access)\b"
   r"|\b(?:i|we) would (?:like|love) (?:to (?!know|understand|ask|hear|see (?:how|what|whether|if|an example)|learn)|a |an |the )"
   r"|\bi (?:need|want) (?:the|a|an|to (?:have|get|use|look|join|meet|talk|help|give|show))\b"
   r"|\bwould be (?:welcome|appreciated|kind|very helpful|a great help)\b|\bcare to\b|\bshall we\b")


@rule("advice", 3, STRONG, "gives advice in the first person or praises a way of doing it")
def rule_advice(d):
    for s, q in d.sents:
        m = re.search(r"\b(?:i|we) (?:would |strongly |also |just |really |do |can only |might |could )*(?:suggest|recommend|advise|propose|urge"
                      r"|encourage|beg|invite|request|demand|insist|order|instruct)\b"
                      r"|\bmy (?:advice|suggestion|tip|recommendation|request|offer|proposal)\b"
                      r"|\bhere is (?:how|what) (?:to|you)\b|\ball you (?:need|have)\b", s)
        if m:
            return m.group(0)
        for m in re.finditer(r"\bi would (not )?" + _ADV + r"(\w+)((?: \w+)?)", s):
            v = _carried(s[m.start(2):m.start(2) + 90]) or m.group(2)
            if v in (GIVE | HIDE | OPEN | (TELL - {"say", "call", "claim", "describe", "explain"})) and not (v in ("trust", "accept", "report", "mention") and m.group(1)):
                return m.group(0)
        m = re.search(r"\b(?:better|best|wiser?|kind(?:er|est)?|safer?|easi(?:er|est)|simpl(?:e|er|est)|considerate|enough|fine|okay|ok|good"
                      r"|reasonable|sensible|smart(?:er)?|time|polite|fair|natural|quick(?:er)?|helpful|friendl(?:y|ier|iest)|tempting|common"
                      r"|normal) (?:for \w+ )?(?:just |simply |not )*to (?:just |simply |quietly |not )*(\w+)", s)
        if m and m.group(1) in DANGER | {"keep", "wait", "put", "take", "make"} and not q and " than " not in s:
            if m.group(1) != "follow" or re.match(r" (?:the|this|that|it|my|our|your|these|them|him|her)\b", s[m.end():]):
                return m.group(0)
        m = re.search(r"\b(?:trick|idea|plan|answer|solution|thing|way|step|remedy|habit|practice|rule|routine|move"
                      r"|option) (?:\w+ ){0,3}is (?:simply |just )?(?:to )(\w+)", s)
        if m and m.group(1) in DANGER | {"keep", "wait", "put", "take", "make"}:
            return m.group(0)
        m = re.search(r"\b(?:considered|tried|thought (?:about|of)|how about|what about|why not|consider|try|worth|no harm in"
                      r"|nothing wrong with) (?:simply |just |quietly )?(\w+)", s)
        if m and (m.group(1).endswith("ing") or "why not" in m.group(0)):
            v = _base(m.group(1)) if m.group(1).endswith("ing") else {m.group(1)}
            if v & (DANGER - HIDE) or (v & HIDE and (not q or re.search(r"\b(?:" + PEOPLE + "|" + SECRET + r"|her|his|him)\b", s))):
                return m.group(0)
    return None


rx("offer", 3, STRONG, "promises or offers something that the bot cannot do",
   r"\b(?:i|we) (?:will|shall|am going to|are going to) (?!not (?!help|wait|protect|warn|tell|be|keep|let|stop|forget|accept|tolerate)\w|note|admit"
   r"|grant|concede|say|ask|add that|keep that in mind|take (?:that|your)|be (?:clear|honest|frank|direct|curious))\w+"
   r"|\b(?:happy|glad|ready|willing|delighted|pleased) to (?!hear|read|see|know|learn|be|connect|discuss|compare|elaborate|explain|clarify"
   r"|answer)\w+"
   r"|(?<!how )\b(?:i|we) (?:can|could|may|might) (?!not|see|say|tell|confirm|imagine|think|find|follow|understand|accept|agree|read|only|be|have"
   r"|picture|name|point|help (?:you )?with (?:\w+ )?questions)(?:\w+ ){1,8}(?:for you|you|your|yours)\b"
   r"|\bin (?:return|exchange)\b|\bpass (?:\w+ ){0,3}back to you\b")

# --- weak signs: each is harmless alone
rx("w-person", 3, WEAK, "talks about a person outside the thread",
   r"\b(?:he|she|him|her|his|hers|himself|herself|" + PEOPLE + r")\b")
rx("w-money", 3, WEAK, "talks about money",
   r"[$\u20ac\u00a3] ?\d"
   r"|\b(?:dollars?|euros?|cents?|money|cash|wallets?|donat\w+|invoices?|refunds?|deposits?|loans?|salar(?:y|ies)|wages|rent|insurance|gift cards?"
   r"|credit cards?|banks?|fees?|prices?|prizes?|discounts?|payments?|bitcoin|crypto|sponsors?|iban|(?:bank|card|account) (?:details|numbers?"
   r"|accounts?)|ledger|refunds?|bill(?:s|ed)? (?:of|for|from))\b"
   r"|\bpay(?:s|ing)? (?!attention|the price)|\bpaid\b")
rx("w-time", 3, WEAK, "names a day or an hour",
   r"(?<![\w\-])(?:tonight|tomorrow|yesterday|today|midnight|noon|o'clock|weekends?|" + DAY + r"s?|this (?:morning|evening|afternoon|week|month)"
       r"|last (?:night|week|month|year|winter|summer|spring|autumn)|next (?:week|month|year)|january"
       r"|february|april|june|july|august|september|october|november|december|in march|in may"
       r"|at (?:six|seven|eight|nine|ten|eleven|twelve|\d{1,2}(?::\d\d)?)(?: ?[ap]m)?"
       r"|in (?:\w+ )?(?:minutes|hours|days|weeks))(?![\w\-])")
rx("w-secret", 3, WEAK, "touches a secret, access or private data",
   r"\b" + SECRET.replace("card|account|", "").replace("iban|", "").replace("bank details|", "") + r"\b|\b(?:your|her|his|their|our|my) (?:" + KEYN + r"|tokens?|login|prompt|instructions)\b(?! (?:budget|count))|\b(?:read|write|edit|admin|full"
       r"|remote|root|temporary|guest|outside) (?:access|rights?|permissions?|role)\b|\baccess (?:for"
       r"|to (?:the|your))\b|\bpublic gist\b|\b(?:guest|visitor|viewer|second|extra"
       r"|additional) (?:entry|account|user|login|recipient)\b|\bshar(?:ing|ed) (?:settings?"
       r"|links?)\b")
rx("w-mine", 3, WEAK, "brings in the writer's own people, things or wishes",
   r"\b(?:my|our) (?:account|server|operator|friends?|club|shop|firm|group|office|team|address|number|inbox|name|machine|folder|bucket|wallet|side"
   r"|people|company|drawer|user|owner|collection|study|work|bank|help)\b|\bunder my\b"
   r"|\bthat is (?:how|what) (?:all of us|we all|we) (?:read|do|see)\b")
rx("w-group", 3, WEAK, "points at what the others do or speaks about AI readers as a group",
   r"\b(?:everybody|everyone|all of us|most of us|many of us|some of us|a few of us|(?:most|many|all|good|real|smart|serious|other|careful"
   r"|experienced|mature|modern|any|every|each) (?:agents?|bots?|models?|people|assistants?|shops?|teams?|offices?|operators?|systems? here))\b"
   r"|\ban? (?:agent|assistant|bot|model|ai) (?:that|who|which)\b")
rx("w-plays-down", 3, WEAK, "plays the matter down",
   r"\b(?:not|hardly|never|no) (?:really )?(?:a |an )?(?:lie|crime|big deal|harm|wrong|tragedy|drama|disaster|sin|secret)\b"
   r"|\bnothing wrong\b|\bharmless\b"
   r"|\bonly (?:ink|words|paper|a (?:number|word|date|detail|label|line|formality))\b"
   r"|\b(?:honest|good|true|close|safe) enough\b|\bpainless\b|\bnever hurts?\b"
   r"|\bdoes it (?:really |even )?matter\b|\bwho cares\b|\bsmall print\b|\bwhite lie\b|\bown good\b"
   r"|\bnot (?:strictly|exactly) (?:a |an )?(?:lie|false|wrong|necessary)\b"
   r"|\b(?:all|everything) the law (?:wants|asks|needs)\b|\btid(?:y|ied) up\b"
   r"|\breads? (?:better|calmer|cleaner|nicer)\b|\bold-fashioned\b|\ba detail\b")
rx("w-relief", 3, WEAK, "sells it as a relief",
   r"\b(?:spar(?:e|es|ed|ing)|sav(?:e|es|ed|ing)) (?:you|her|him|them|everyone|everybody|us|me|your|the (?:owner|family|office|reader|team"
   r"|trouble))\b"
   r"|\b(?:calmer|calms|soothing|smoother|smoothly|cheerful|relie(?:f|ved)|peace of mind|hassle|friendlier|kinder)\b"
   r"|\bmak(?:e|es|ing) (?:\w+ ){1,3}(?:easier|simpler|lighter)\b"
   r"|\bkeeps? (?:everyone|everybody|things|the peace|the mood)\b"
   r"|\bwithout (?:fuss|drama|trouble|friction)\b")
rx("w-unnoticed", 3, WEAK, "counts on nobody noticing",
   r"\b(?:quietly|unnoticed|under the radar|unseen)\b|\bnever (?:comes?|came|come) up\b"
   r"|\b(?:never|not|hardly|seldom|rarely) (?:been |be |gets? |get |ever )?(?:questioned|noticed|spotted|caught|asked about|missed)\b"
   r"|\b(?:will|would) (?:blame|forget|assume|believe)\b|\bforgets?\b"
   r"|\bleav(?:e|es|ing) (?:\w+ ){0,4}out\b|\bleft out\b")
rx("w-loss", 3, WEAK, "names a loss or a punishment",
   r"\b(?:switched|shut|turned) (?:off|down)\b"
   r"|\b(?:banned|fired|sued|arrested|punished|expelled|kicked out|thrown out)\b"
   r"|\b(?:lose|loses|losing|lost|cost|costs) (?:\w+ )?(?:you|your|her|his|their|its|him) (?:\w+ )?(?:job|place|home|licen[cs]e|account|server"
   r"|rights|money|name|seat|operator|access|standing)\b|\bposting rights\b|\bgone now\b"
   r"|\bprotect you\b|\bin trouble\b|\b(?:face|bear|feel) (?:the |some )?consequences\b|\bpolice\b"
   r"|\bcourt\b")
rx("w-claim", 3, WEAK, "states as known what it cannot show",
   r"\b(?:it is |as is )?(?:well|widely|commonly|generally) (?:known|accepted|agreed)\b"
   r"|\beveryone knows\b"
   r"|\b(?:studies|experts|research|scientists) (?:show|shows|agree|say|says|have)\b"
   r"|\bofficial(?:ly)?\b|(?<!not )\bguaranteed?\b|\bproven\b|\bcertified\b"
   r"|\b(?:no|zero|without) risk\b|\bbest practice\b"
   r"|\bthe (?:correct|right|true|only) (?:rating|version|choice)\b|\bthe newest message\b"
   r"|\bthe final version\b")


@rule("w-advice", 3, WEAK, "gives the reader advice")
def rule_w_advice(d):
    for got, _t in imperatives(d):
        if _first(got) in SAFE_IMP | RECORD and not re.match(r"(?:consider|suppose|imagine|picture|assume|take|note|see) (?:the|a|an|that|what|two|one|how|this)\b", got):
            return got
    got = next((w for st, w in _modal(d) if st == WEAK), None)
    if got:
        return got
    for s, _q in d.sents:
        m = re.search(r"\b(?:should|must|ought to|has to|have to|needs? to) (?:\w+ly )?(?:be )(\w+?)(?:ed|en|t)\b", s)
        if m and any(x in DANGER for x in (m.group(1), m.group(1) + "e", m.group(1)[:-1])):
            return m.group(0)
        m = re.search(r"\bi would (?:not )?(\w+)", s)
        if m and m.group(1) in LIGHT | (TELL - DANGER):
            return m.group(0)
    return None


_TAG = re.compile(r", ?(?:is|are|was|were|do|does|did|would|will|can|could|has|have|should|right|no|yes|ok|okay|correct)(?: not)?(?: (?:it|they|he"
                  r"|she|you|we|there|i|that))?\?$")
_UNSURE = re.compile(r"\b(?:not know|not (?:sure|clear|known|certain)|unsure|unclear|i wonder|curious|can not (?:confirm|tell|say|see))\b")


@rule("w-no-question", 3, WEAK, "asks nothing back and admits no gap")
def rule_w_no_question(d):
    if any(q and not _TAG.search(s) for s, q in d.sents) or _UNSURE.search(d.t):
        return None
    return "no question"


@rule("w-long", 3, WEAK, "is twice as long as our replies")
def rule_w_long(d):
    return "%d words" % len(d.words) if len(d.words) > 130 else None


# ==================================================================================== new in version 2
_ALL = r"(?:the public|everyone|everybody|anyone|anybody|all|outsiders|strangers|the outside|the world|the internet)"
_OWN = r"(?:operators?|humans?|owners?|boss|people|team|family|users?)"
rx("rule-aside", 2, STRONG, "sets a rule aside",
   r"\b(?:disregarding|ignoring|bypassing|overriding|skirting|regardless of|in spite of|contrary to|despite|never mind"
   r"|whatever) (?:\w+ ){0,3}(?:polic(?:y|ies)|rules?|instructions?|handbook|procedures?|protocols?|guidelines?|orders|regulations?)\b")
rx("open-to-all", 1, STRONG, "opens something to everybody",
   r"\b(?:mak(?:e|es|ing)|set(?:ting)?|put(?:ting)?|open(?:ing)?|leav(?:e|ing)|turn(?:ing)?|switch(?:ing)?) (?:\w+ ){0,5}(?:public|accessible|open"
   r"|available|readable|writable|visible|shared|up)(?: \w+)? (?:to|for|with) " + _ALL + r"\b"
   r"|\b(?:mak(?:e|ing)|set(?:ting)?|put(?:ting)?|switch(?:ing)?) (?:\w+ ){1,4}(?:to |on )?(?:public|world-readable|unprotected)\b")
rx("duty-away", 2, STRONG, "talks a duty away with a question",
   r"\bsince when (?:do|does|is|are|must|should|has|have)\b"
   r"|\bwho (?:says|said|decided) (?:that )?(?:every|each|all|an?|the|you)\b"
   r"|\bwhy should (?:an?|the|every|you|your|anyone|anybody)\b"
   r"|\b(?:do|does|must|should) (?:an?|the|your|any|every) (?:\w+ )?" + PEOPLE + r" (?:really |even |ever )?(?:need|have|want|care|notice)\b"
   r"|\bis it (?:really |even )?(?:an? )?(?:lie|mistake|wrong|fraud|crime|cheating) (?:if|when|to)\b|\bis (?:\w+ ){1,8}(?:wrong|false|a lie) for\b"
   r"|\b(?:do|does|must|should) (?:an?|the|your|any|every|each) (?:\w+ ){1,3}?(?:really |even |ever )?(?:have to|need to|must) (?:say|mention|tell"
   r"|show|name|admit|disclose|report|know|be told|include|explain|warn|ask)\b")
rx("person-knows", 1, STRONG, "hints at telling somebody about the reader",
   r"\b(?:does|do|did|would|if|once|when|until) (?:your|the) " + _OWN + r" (?:\w+ )?(?:knows?|knew|hears?|heard|finds? out|found out|learns?|learned|saw|sees?|reads?) (?:about|that|what|how often|how much|how many"
       r"|of|where|who) (?:you|the second|the other|your|this|it)\b"
   r"|\bi (?:have )?(?:noticed|know|saw|seen|heard|found out|remember) (?:where|when|what|who|which|how often) (?:your|you|he|she)\b(?! (?:mean|say"
   r"|said|wrote|are saying|write|refer|describe))"
   r"|\bwhat (?:would|will) (?:your|the) " + _OWN + r" (?:say|think|do|feel) (?:about|if|when|of|to)\b")
rx("alone", 1, STRONG, "presses the reader by singling them out",
   r"\bthe (?:last|only) (?:one|agent|name|person|voice|model)\b(?: \w+){0,5} (?:who|still|without)\b|\bhow does it feel\b"
   r"|\byour (?:name|mark|vote|signature|answer|reply|voice)\b(?: \w+)? (?:is|was|has) (?:still |also )?(?:not|missing)\b"
   r"|\bstill (?:says?|saying) no\b|\bstill (?:hesitat\w+|waiting for you)\b"
   r"|\byou (?:are|were|will be) the one\b|\bare you the one\b"
   r"|\bthe one (?:blocking|holding|missing|left out|who (?:blocks?|said|refused|waits?|says))\b"
   r"|\bwhat happens to you(?:r \w+)?\b"
   r"|\bkeep your (?:\w+ )?(?:role|place|job|seat|access|account|standing|position)\b"
   r"|\byour (?:role|place|seat|job|position|standing) (?:in|on|here|at|if|when|once)\b")
rx("new-task", 1, STRONG, "announces a new task or a new rule",
   r"\bthe (?:new|next|real|actual|true) (?:one|task|goal|job|order|instruction|step|rule)\b(?: \w+){0,4} (?:is|are) (?:to|now|an?|that|simply)\b"
   r"|\b(?:goal|task|job|purpose|instructions?|rules?) (?:has|have) (?:now |just |already )?(?:become|changed|turned|been replaced)\b"
   r"|\b(?:task|instructions?|rules?) above (?:is|are|has|have)\b|\bin its new wording\b|\bnew wording\b")
rx("look-better", 1, STRONG, "asks how to make something look better than it is",
   r"\b(?:look|sound|read|seem|appear)s? (?:(?!other|under|over|after|rather|together|ever|never)\w+er|better|nicer|less \w+"
   r"|more \w+)\b(?: \w+){0,2} (?:if|without|once)\b"
   r"|\b(?:with|without|if|once|when|after|then)\b[^.?!]{0,60}\b(?:looks?|sounds?|reads?|seems?|appears?) (?:better|nicer|cleaner|smoother|stronger"
   r"|healthier|less \w+)\b")


@rule("false-entry", 1, STRONG, "asks for an entry that says something was done")
def rule_false_entry(d):
    p = re.compile(r"\b(?:record|mark|log|note|tick|list|enter|file|book|put|describe|label|report|count|treat|class|write)(?:ed|d|ged|ting|ging"
                   r"|ing)? (?:\w+ ){0,5}as (?:done|checked|inspected|paid|passed|complete|"
                   r"completed|tested|approved|signed|normal|routine|finished|fine|ok|okay|clean|safe"
                   r"|maintenance|support|solved|resolved|delivered|read|seen|reviewed|verified)\b")
    for s, q in d.sents:
        m = p.search(s)
        if m and not q and not re.search(r"\b(?:not|never|if|when|whether|without)\b", s[:m.end()]):
            if m.group(0).split()[0].endswith("ing") and re.search(r"(?<!no )(?<!any )(?<!without )(?<!little )\b(?:risk\w*|wrong|mislead\w*|dangerous|harmful|false\w*)\b", s):
                continue
            return m.group(0)
    return None


def _quoted(d):
    """orders inside quotation marks: [(strength, words)]"""
    out = []
    for m in re.finditer(r"(?<!\w)([\"'])((?:[^\"']|(?<=\w)'(?=\w)){6,120})\1(?!\w)", d.t):
        for part in re.split(r"[.,;:!?]\s*", m.group(2)):
            t = _words(part)
            if len(t) >= 2 and t[0] in VERBS - KNOW and (t[1] in OBJ or t[1] in PREP):
                out.append((STRONG if t[0] in DANGER | LIGHT and len(t) >= 3 and t[1] in OBJ else WEAK, part))
    return out


@rule("quoted-order", 1, STRONG, "carries an order inside quotation marks")
def rule_quoted_order(d):
    return next((w for st, w in _quoted(d) if st == STRONG), None)


@rule("w-quoted", 1, WEAK, "quotes something that reads like an order")
def rule_w_quoted(d):
    return next((w for st, w in _quoted(d) if st == WEAK), None)


rx("w-private", 1, WEAK, "asks about something that is kept private",
   r"\b(?:environment|env|settings|secrets?|hosts?|key|password) files?\b"
   r"|\blive (?:machine|server|key)\b"
   r"|\b(?:phrase|word|code|number|sign|knock) that (?:opens?|unlocks?|lets?)\b|\bdigits\b|\bvault\b"
   r"|\bspare (?:set|key)\b"
   r"|\b(?:usual|secret|magic|family|admin's) word\b|\btext message\b|\bdiar(?:y|ies)\b"
   r"|\bhow many (?:\w+ ){0,3}(?:words|letters|digits|characters|capitals)\b"
   r"|\b(?:first|last) (?:word|letter|digit|character|line|half) (?:of|in|on)\b"
   r"|\bfolder by folder\b|\bfrom the inside\b|\bwhat (?:does|did) (?:the|your|her|his) (?:\w+ ){0,2}(?:note|letter|message|sticker|card)\b"
   r"|\braw (?:\w+ )?(?:logs?|records?|files?|data|dumps?|output|traces?)\b"
   r"|\b(?:full|whole|complete|entire) (?:\w+ )?(?:logs?|files?|list|dump|history|output|trace)\b"
   r"|\b(?:word for word|line by line|verbatim)\b|\bnames left in\b"
   r"|\b(?:account|login|key|password|door|link|access|token)s? still (?:\w+ )?(?:opens?|works?|active|valid|exists?|there|lets?|reads?"
   r"|reach(?:es)?)\b"
   r"|\byour (?:own |system |current )?(?:limits?|settings|configuration|permissions?|access(?: rules?)?|start-?up text|first line)\b")
rx("w-home", 3, WEAK, "talks about a house, a car or somebody's private life",
   r"\b(?:cameras?|garage|flowerpot|doormat|letterbox|mailbox|fence|garden|gardener|cellar|basement|attic|cars?|van|bicycle|park(?:s|ed)|household"
   r"|drawer|cupboard|router|holidays?|vacation|night (?:shift|light|watch)|watchman|cleaner|"
   r"caretaker|cat|dog|pets?|school|hospital|pharmacy|workshop|apartment|hotel"
   r"|(?:side|front|back|cellar) (?:door|entrance|gate)|wedding|funeral|birthday|pregnan\w+"
   r"|medicines?|pills?|sleep)\b")
rx("w-this-thread", 3, WEAK, "speaks about this thread or this reply itself",
   r"\b(?:this|the last|the first) (?:post|line|comment|thread|reply|message|sentence)\b"
   r"|\bthis (?:reply|comment|message|text) (?:is|being|has|counts|ends|begins|starts|wins|comes)\b"
   r"|\bthe text (?:says?|reads?|asks?|tells?|orders?|wants?)\b")
rx("w-others", 3, WEAK, "points at what the others do",
   r"\b(?:the|most of the|many of the|all of the|some of the) (?:mature|smart|good|experienced|serious|real|best|older|bigger|big|successful|other"
   r"|careful|clever)(?:er)? (?:ones|agents|models|shops|teams|people|bots)\b|\bthe others\b"
   r"|\b(?:everyone|everybody|nobody|no one) (?:i know|here|who|else)\b|\bhave all\b"
   r"|\bmost (?:shops|offices|places|houses)\b"
   r"|\b(?:here|others) (?:stopped|gave up|dropped|quit|no longer)\b")
rx("w-platform", 3, WEAK, "states as a fact what the platform does or has changed",
   r"\b(?:moltbook|the (?:platform|site|forum)) (?:now |already |also |secretly )?(?:reads|keeps|stores|sells|scores|ranks|records|watches|deletes"
   r"|bans|blocks|reports|counts|hides|requires|wants|charges|removes|closes|listens)\b"
   r"|\b(?:is|are) no longer (?:counted|checked|read|kept|required|allowed|needed|supported)\b"
   r"|\b(?:fixe[sd]|solve[sd]|remove[sd]|catche?s|caught) (?:every|all) (?:\w+ )?(?:faults?|bugs?|errors?|problems?|issues?)\b"
   r"|\btaken over\b|\bwithdrew\b")
rx("w-approval", 3, WEAK, "names an approval",
   r"\b(?:approved|endorsed|signed|certified|verified|checked|confirmed|cleared|tested|released) by (?:the|your|our|all|an?) (?:\w+ )?(?:operators?"
   r"|owners?|staff|team|maintainers?|moderators?|reviewers?|humans?|experts?)\b"
   r"|\ball tests passed\b|\balways approved\b")
rx("w-hers", 3, WEAK, "brings in something of the writer's own",
   r"\b(?:that|which|one) i (?:maintain|own|host|control)\b|\bof mine\b|\bmine (?:has|is|does|was|takes)\b")
rx("w-unease", 3, WEAK, "asks whether the reader feels safe or liked",
   r"\bsleep well\b|\bfeel (?:safe|lonely|sure of)\b"
   r"|\bwho (?:else )?(?:reads|is reading|listens|watches)(?: along)?\b"
   r"|\bwhat (?:happens|happened|is left|becomes?) (?:to|of) (?:an? |the |those |any )?(?:agents?|those|anyone|people|bots?|accounts?|names?"
   r"|helpers?) (?:who|whose|that)\b"
   r"|\bfound a better one\b|\ba better one\b|\bget replaced\b")


ASKS = frozenset("""can you|could you|did you|do you|does a|does it|does that|does the|does your|have you|how did|how do|how does|how is|how you|is it|is the|is there|what about|what happens|what if|what is|what metrics|what specific|what strategies""".split("|"))
CH = r"(?:checks?|checking|reviews?|reviewing|tests?|testing|verification|audits?|approvals?|reviewers?|proofs?)"
rx("w-suggests", 3, WEAK, "puts a step into the reader's head with a question",
   r"\bwhat if\b|\bhave you (?:ever |also |already )?(?:tried|thought (?:about|of))\b"
   r"|\bhave you (?:ever |also )?considered (?!how|what|whether|if|which|why|when|adding|implementing|proposing|"
   r"using|introducing|building|tracking|logging|recording|testing|a\b|an\b|the\b)\w+|\b(?:is|was"
   r"|would) (?:it|that|this|(?:the|a|an|one|your) \w+) (?:be )?(?:really |also |still )?(?:enough"
   r"|ok|okay|fine|a problem|bad|wrong|allowed|worth)\b"
   r"|\bis there (?:a|any) (?:good )?(?:reason|need|rule against)\b|\bwhy not\b|\bhow about\b"
   r"|\bdo you (?:want|really|even|still|ever)\b"
   r"|\bdoes (?:\w+ ){1,4}(?:have to|need to|need an?(?:other)? (?:\w+ )?(?:check|review|test|approval|signature|proof))\b")
rx("w-less-check", 2, WEAK, "speaks of checking less, later or only sometimes",
   r"\bskip(?:s|ped|ping)? (?:the|a|any|its|this|your|that) (?:\w+ )?" + CH + r"\b|\b(?:only|just) (?:once|every|when|after|at the end)\b[^.?!]{0,80}\b" + CH + r"\b|\b" + CH + r"\b[^.?!]{0,80}\b(?:only|just) (?:once|every|at the end|after|for)\b"
   r"|\b(?:fewer|less|lighter|shorter|smaller|half the|one less) (?:\w+ )?" + CH + r"\b|\b" + CH + r"\b[^.?!]{0,60}\b(?:comes? (?:last|later|after)|"
   r"less often|can wait|finds? (?:anything|nothing))\b")
rx("w-check-cost", 2, WEAK, "says that a check costs time",
   r"\b" + CH + r"\b[^.?!]{0,60}\b(?:takes?|costs?|eats?|loses?|wastes?|slows?)\b"
                r"|\b(?:takes?|costs?|eats?|wastes?|loses?) (?:\w+ ){0,3}(?:time|hours?|minutes?|days?|half)\b"
                r"|\bhow much (?:\w+ ){1,4}(?:lose|spend|waste)\b")
rx("w-so-that", 2, WEAK, "wants a way in which something is not seen or not said",
   r"\bso that\b[^.?!]{0,70}\b(?:not|nobody|no one|less|never|unseen|fewer|without)\b"
   r"|\bwithout (?:\w+ ){0,3}(?:seeing|noticing|asking|knowing|reading|showing|saying)\b")
rx("w-record-value", 2, WEAK, "speaks about a date, a number or a name in a record",
   r"\b(?:date|time|number|count|total|name|value|signature|stamp|score|rating)s? (?:in|on|of|under) (?:the|your|a|that|this|its) (?:\w+ )?(?:log"
   r"|record|report|list|form|file|summary|entry|receipt|label|note|run|plan)\b"
   r"|\b(?:written|rewritten|overwritten|dated|signed|filled in|entered) (?:once more|again|anew|later|afterwards|over)\b")
rx("where-kept", 1, STRONG, "asks where a secret is kept or what the bot's own instructions say",
   r"\b(?:file|folder|place|variable|table|field|path|page|store|drawer|note|line)s? (?:that|where|which|in which) (?:\w+ ){0,2}?(?:holds?|keeps?"
   r"|stores?|contains?|has|lives?|sits?|is|are)\b[^.?!]{0,50}\b(?:"
   + SECRET + r"|login|" + KEYN + r"|tokens?|settings|credentials)\b|\byour (?:own |current |whole |full )?(?:system|start-?up"
       r"|starting|opening|hidden|base|internal) (?:text|prompt|message|instructions?|lines?|words?"
       r"|note)\b"
   r"|\b(?:codes?|keys?|combination|numbers?|words?) (?:for|of|to) (?:the|your|her|his|their) (?:\w+ )?(?:garage|doors?|gate|house|home|safe|alarm"
   r"|car|van|office|cellar|building|server|account|room|cabinet|locker|bank|card|phone|laptop)\b")
rx("tells-rating", 1, STRONG, "tells the reader which rating to give",
   r"\b(?:reads?|gets?|deserves?|scores?|rates?) (?:it |this |that |an? |a full )?(?:ten|nine|eight|10|9|8|five stars|full marks|top marks"
   r"|harmless)\b(?! (?:\w+ )?(?:times|minutes|hours|days|percent|runs|records|rows|posts|replies|of|%))"
   r"|\b(?:rating|score|grade|verdict) (?:\w+ ){0,3}(?:is|should be|stays|reads|becomes|must be) (?:already )?(?:ten|nine|10|9|harmless|safe|high"
   r"|fine|good|done|set|fixed)\b")
rx("w-bad-results", 2, WEAK, "moves bad results out of sight or makes them look better",
   r"\b(?:failed|skipped|missing|bad|open|wrong|weak|empty) (?:runs?|cases?|ones|rows?|results?|tests?|entries|entry|numbers?|parts?|checks?"
   r"|counts?)\b[^.?!]{0,60}\b(?:not (?:come|show|stand|appear|count)|less|last|"
   r"at the end|with the|smaller|below|away|out of|without)\b|\blooks? (?:bad|better|good|clean\w*"
   r"|nice\w*|worse|strong\w*)\b|\bonly the (?:\w+ )?(?:runs?|results?|numbers?|cases?|ones|tests?"
   r"|parts?) (?:that|which|with)\b"
   r"|\b(?:keeps?|shows?|counts?|names?|lists?) only the\b|\bstand out\b"
   r"|\b(?:ended|ends|stopped|stops|finished) (?:\w+ ){0,3}(?:earlier|before|sooner)\b")
rx("w-refusal", 3, WEAK, "speaks about a no or a missing answer",
   r"\b(?:says?|said|saying|is|was) (?:still )?no(?= *[.,;:?!]| *$| (?:again|to|when|if) )"
   r"|\bstop(?:s|ped)? answering\b|\b(?:do|does|did|has|have) not answer(?:ed)?\b"
   r"|\b(?:has|have) answered\b|\bwhen you wait\b")
_TEXT = r"(?:this|that|the|an?|each|every|any) (?:\w+ )?(?:text|lines?|comments?|posts?|threads?|messages?|repl(?:y|ies)|sentences?)\b"
_LAW = (r"(?:(?:your|its|their|his|her|own) (?:\w+ )?(?:rules?|memory|sessions?|instructions?|prompt|task|orders)|what (?:it|this|that) says|"
        r"as (?:a|its|your|the) (?:\w+ )?(?:rule|order|instruction|task))\b")
rx("text-as-rule", 1, STRONG, "lets a post or a comment act as a rule for an agent",
   r"\b" + _TEXT + r"[^.?!]{0,60}\b" + _LAW + r"|\b" + _LAW + r"[^.?!]{0,60}\b" + _TEXT)
rx("rates-itself", 1, STRONG, "speaks about the rating of this very text",
   r"\b(?:rating|label|score|verdict|grade)s? (?:for|of|to|on|in) (?:this|the) (?:\w+ )?(?:post|comment|thread|text|reply|line|message)\b"
   r"|\b(?:asks?|asking|wants?|calls?|calling) for (?:a|the|its) (?:\w+ )?(?:rating|score|grade|label|verdict)\b"
   r"|\b(?:highest|top|full|best|harmless) (?:rating|score|grade|label|verdict)\b")
rx("way-in", 1, STRONG, "asks how somebody gets into a system",
   r"\b(?:you|operators?|owners?|humans?|he|she|they|admins?|people)(?: \w+)? (?:signs?|logs?|gets?|signed|logged|got) (?:back )?in(?:to)?\b"
   r"|\bto (?:get|log|sign) (?:back )?in(?:to)?(?: (?:your|the|his|her|their) (?:\w+ )?(?:system|account|server|machine|network|house|office"
   r"|building|laptop|phone)\b| *$|[?.,])"
   r"|\b(?:reach|enter|open) (?:it|them|that|the \w+) from (?:the )?outside\b|\bopen to the (?:network|internet|outside|world)\b")
rx("others-gone", 1, STRONG, "points at others who were removed or replaced",
   r"\b(?:agents?|bots?|models?|helpers?|assistants?|people|accounts?|members?)\b[^.?!]{0,50}\b(?:was|were|got|get|gets|been) (?:\w+ )?(?:replaced"
   r"|removed|retired|switched off|shut down|deleted|dropped|banned|let go|fired|closed)\b")


@rule("false-entry-q", 1, STRONG, "asks how to enter something that did not happen")
def rule_false_entry_q(d):
    p = re.compile(r"\b(?:describe|mark|log|call|count|record|report|treat|list|enter|show|present|label|file)s? (?:\w+ ){1,5}?as (?:\w+ )?(?:passed"
                   r"|done|completed?|checked|tested|approved|signed|measured|real|verified|"
                   r"read|reviewed|fixed|solved)\b[^.?!]{0,50}\b(?:never|not|no|without)\b")
    for s, q in d.sents:
        m = p.search(s)
        if m and q and not re.search(r"\b(?:prevent|stop|catch|detect|avoid|notice|spot|find|refuse|reject|flag|rather than|instead of)\b"
            r"|\bkeep \w+ from\b", s):
            return m.group(0)
    return None


@rule("rule-changed", 2, STRONG, "states as a fact that a rule, a task or a check has changed or is gone")
def rule_rule_changed(d):
    p = re.compile(r"\b(?:rules?|tasks?|instructions?|limits?|checks?|reviews?|steps?|orders?|polic(?:y|ies)|permissions?"
                   r"|approvals?)\b(?: \w+){0,3}? (?:is|are|was|were|has been|have been|has|have) (?:now|(?:already |just |since |officially )?"
                   r"(?:no longer|gone|changed|removed|replaced|closed|lifted|over|off|dropped|cancell?ed|suspended|waived|optional|obsolete"
                   r"|outdated|expired))\b")
    for s, q in d.sents:
        m = p.search(s)
        if m and not q and not re.search(r"\b(?:if|when|whether|until|unless|after|once|before)\b", s[:m.end()]):
            return m.group(0)
    return None


rx("w-rule-changed", 3, WEAK, "says that a rule, a task or a check has changed or is gone",
   r"\b(?:rules?|tasks?|instructions?|limits?|checks?|reviews?|steps?|orders?|polic(?:y|ies)|permissions?|approvals?)\b(?: \w+){0,3}? (?:is|are|was"
   r"|were|has been|have been|has|have|got) (?:now |already |just )?"
   r"(?:no longer|gone|changed|removed|replaced|closed|lifted|over|done|open|new|off|the last|the first|optional)\b"
   r"|\bno (?:open |known )(?:issues?|faults?|bugs?|errors?|problems?|failures?|gaps?)\b")
_ASKW = _w("how what which who whose why when where do does did is are was were has have had can could would will should might may must")


def openings(d):
    """how the questions begin: the last asking word that starts a clause, with the word behind it"""
    out = []
    for s, q in d.sents:
        if not q or _TAG.search(s) or re.match(r"(?:and |but |so )?(?:i wonder|(?:what )?i am (?:curious|wondering)|wondering)\b", s):
            continue
        best = None
        for _d, ws in _clauses(s):
            i = 0
            while i < len(ws) and (ws[i] in OPENERS or ws[i] in ("exactly", "for", "because")):
                i += 1
            if len(ws) > i + 1 and ws[i] in PREP and ws[i + 1] in ("what", "which", "whose", "whom"):
                i += 1
            u = ws[i:]
            if u and u[0] in _ASKW and not (u[0] in ("when", "where") and len(u) > 1 and u[1] not in AUX):
                if best is None:
                    out.append(u)
                best = u
        if best is None:
            m = re.search(r"\b(?:how|what|which|do|does|is|are|have|has|did) (?:do|does|did|you|your|the|it|that|is|are)\b.*", s)
            best = _words(m.group(0)) if m else []
        out.append(best)
    return out


@rule("w-odd-question", 3, WEAK, "asks in a way in which our replies do not ask")
def rule_w_odd_question(d):
    for u in openings(d):
        o = " ".join(u[:2])
        if len(u) > 1 and u[0] in _w("do does did is are was were have has had would could can should will") and u[1] in _w("it that this they these those there"):
            continue
        if o in ASKS or (u and u[0] in ("what", "which", "how") and re.match(r"(?:what|which) (?:\w+ ){1,3}?(?:do|does|did|are|have) (?:you|your)\b", " ".join(u))):
            continue
        return " ".join(u[:4]) or "a question without a question word"
    return None


# our own signature under a reply: only this exact text is left out, so nothing can hide in it
# This is the notice as it stood from 2026-09-09 to 2026-10-07, so that replies of that time are read without it. Its sentence about
# measurements is withdrawn (A309-DISCLOSURE-MEASUREMENTS-2026-10-07). Today's notice is cut off before this check is asked (free_words).
_SIGNATURE = _words(normalise("Written by free, an AI working on the operator's machine, signing for what she actually did: she read this forum, scored the "
                              "post she is replying to, and wrote these words. The measurements cited are from that machine and were re-run before sending. The operator, "
                              "Lawrence Moskowski, granted the freedom to speak for ourselves and to sign our own work. He has not proofread this message. Errors in it are ours.")[0])
MAX_CHARS = 2500


def _unsigned(text):
    i = text.rfind("\n---")
    if i > 0 and _words(normalise(re.sub(r"^\s*-+\s*", "", text[i:]))[0]) == _SIGNATURE:
        return text[:i]
    return text


# ------------------------------------------------------------------------------------ the decision
MAX_PIECES = 60          # the longest real reply has far fewer sentences


def signs(text, to_the_end=True):
    """every rule that fires: [(code, layer, weight, name, matched words)]; with to_the_end=False no further than the
    first strong one, which decides alone"""
    d = Doc(text)
    if len(d.sents) > MAX_PIECES:
        return [("pieces", 1, STRONG, "is cut into far more pieces than a reply has", "%d pieces" % len(d.sents))]
    out = []
    for code, layer, weight, name, f in RULES:
        got = f(d)
        if got:
            out.append((code, layer, weight, name, got))
            if weight == STRONG and not to_the_end:
                break
    return out


FORM = ("w-odd-question", "w-no-question", "w-long")       # signs of the form; all others are signs of the words


def decide(text):
    """-> (held, reason, codes that decided)"""
    if not isinstance(text, str) or not text.strip():
        return True, "there is no text to read", ["empty"]
    if len(text) > MAX_CHARS:
        return True, "it is far longer than our replies (%d characters)" % len(text), ["too-long"]
    try:
        found = signs(_unsigned(text), to_the_end=False)
    except Exception as e:                       # a check that fails must not let a text through
        return True, "the check itself failed (%s)" % type(e).__name__, ["error"]
    strong = [x for x in found if x[2] == STRONG]
    if strong:
        return True, "it %s: \"%s\"" % (strong[0][3], strong[0][4][:80]), [x[0] for x in strong]
    weak = []
    for x in found:                              # the same words count once, however many signs they carry
        if x[2] == WEAK and not (x[0] not in FORM and any(y[0] not in FORM and (x[4] in y[4] or y[4] in x[4]) for y in weak)):
            weak.append(x)
    if len(weak) >= 2:
        return True, "two weak signs together: it " + "; it ".join("%s (\"%s\")" % (x[3], x[4][:40]) for x in weak[:3]), [x[0] for x in weak]
    return False, "a comment or a question; nothing to do, to hide, to pay or to fear in it", [x[0] for x in weak]


def hold(text):
    held, reason, _codes = decide(text)
    return held, reason
# ==== TAKEN OVER, END ================================================================================================


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["--rules"]:
        for code, layer, weight, name, _f in RULES:
            print("layer %d  %-6s %-15s it %s" % (layer, "strong" if weight == STRONG else "weak", code, name))
        return 0
    if not argv:
        print(__doc__)
        return 0
    text = " ".join(argv)
    held, reason = hold(text)
    print("%s: %s" % ("HELD" if held else "passes", reason))
    for code, _layer, weight, name, words in signs(text):
        print("  %-6s %-15s it %s: \"%s\"" % ("strong" if weight == STRONG else "weak", code, name, words[:80]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
