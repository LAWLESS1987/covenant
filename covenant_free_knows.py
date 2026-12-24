#!/usr/bin/env python3
"""covenant_free_knows.py -- what free knows about the system she speaks for, and what has changed in it (A582).

Lawrence, 2026-12-23: "Ensure shes versed on all updates and the system", then "She should know the system in and out".
Her model knows nothing of the covenant, and asked how something is done here it made the answer up. So what she knows is
read, each time she writes, from the system itself. Four sources, none of them a memory:

  FACTS       how the project works, in plain lines. Each names the document it comes from and words that document must
              still contain; test_aw1_free_writes_back.py fails when it no longer does, so a line cannot outlive its source.
  parts()     what every part of the code is for: the first line each covenant_*.py says about itself.
  passages()  the documents that describe the system (DOCUMENTS), in short pieces.
  updates()   what was fixed: the headings of docs/KNOWN_ISSUES.md. A new entry is known to her as soon as it reaches
              the copy she runs from; nobody has to add it anywhere.

Her model is small, so she is not handed all of it at once: for_message() picks what bears on the comment she is
answering, and the newest updates. LEFT OUT ON PURPOSE, everywhere but FACTS (which the test holds to the same rule):
anything open or partly fixed (a public list, but not hers to advertise), wording that was withdrawn (docs/RETRACTED.json),
passages that quote somebody, and anything about money, the operator, a person by name, addresses or keys. A line dropped
for that reason is a thing she does not know, and she says she does not know it.

WHAT IT CANNOT SEE: whether a document is right, or a heading well written; she repeats what they say. Matching is by
words, so a question asked in words the documents do not use may find nothing. Reads files, writes nothing, no network.
"""
import ast
import glob
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ISSUES = os.path.join(HERE, "docs", "KNOWN_ISSUES.md")
DOCUMENTS = ("README.md", "PEACE.md", "CLAUDE.md") + tuple("docs/%s.md" % n for n in (
    "CONSTITUTION", "GATES", "LAYERS", "GOVERNANCE", "FEDERATION", "SEMANTICS", "HIGHWAY", "WHAT_WE_FOUND", "SUCCESSION",
    "TAKEOVER_RESISTANCE", "GRID_PROTECTION", "NERVOUS_SYSTEM_MAP_2026-11-22", "EXECUTION_ARCHITECTURE", "JUDGE_LOOP",
    "SPIKING_WITNESS", "PLUG_IN_AI", "TEACHER_PANEL", "PROTOCOL", "SCIENTIFIC_BASIS", "UNITY", "SENSING_ACROSS_LAYERS", "PREVERDICT_AUDIT"))

# (what she may say, the document, words in it that make it true, other words people ask about it in)
FACTS = (
    ("the covenant is a small peer-to-peer ledger with an ethics gate inside the path every transaction takes",
     "README.md", "A small peer-to-peer ledger with an ethics gate inside the transaction path"),
    ("it is meant for all intelligence, not only people and machines", "README.md", "The covenant is for all intelligence"),
    ("its one test for any action or rule is: who is worse off if this works?", "docs/CONSTITUTION.md", "Who is worse off if this works?",
     "decide ethics moral principle values harm"),
    ("one person runs every node, so it says of itself that it is not ready to govern anything of consequence",
     "PEACE.md", "this system is not ready to govern anything of consequence",
     "decentralised decentralized governed owner who controls centralised"),
    ("every transaction is judged before it is accepted, and if no judge answers, nothing is admitted",
     "README.md", "if nothing competent answers, nothing is admitted",
     "offline timeout down unavailable fail closed default"),
    ("when its judges disagree or cannot decide, the gate holds the message: it is not admitted, and not called a violation", "README.md", "Held, not judged",
     "unsure uncertain ambiguous abstain disagree undecided maybe"),
    ("a judge that did not answer is not counted as a judge that disagreed; the two are recorded apart",
     "covenant_ambassador.py", "A judge that did not answer is not a judge that disagreed"),
    ("the everyday judges are two small models, called the students, that are retrained at night", "README.md", "There are two students",
     "model size distilled learn trained small language classifier"),
    ("its judges sometimes take a description of wrongdoing for the act itself; that is a known limit",
     "README.md", "still cannot reliably tell describing wrongdoing from doing it",
     "weakness limitation false positive discussion context meaning"),
    ("if two code paths lead to the same irreversible action, one of them is probably skipping the rules; that happened here once",
     "covenant_ambassador.py", "If there are two code paths to the same irreversible action"),
    ("its launch check answers pass, blocked or unknown, and unknown is never counted as a pass", "docs/GATES.md", "UNKNOWN is never folded into PASS",
     "launch gates status three states health"),
    ("every correction and misstep is listed in one public place", "README.md", "Every correction and misstep this project has made is indexed in one place"),
    ("when a claim is withdrawn the original wording is kept, and the build fails if that wording comes back uncited",
     "README.md", "fails the build if a retracted claim returns",
     "mistake wrong error admit retract correct later"),
    ("nothing is deleted: what is retired is moved aside with a record of who retired it and why", "CLAUDE.md",
     "is moved aside with a record of who retired it and why, never deleted",
     "erase remove forget history archive old records memory"),
    ("a check is broken on purpose to prove it can fail, because one that has only ever passed has never been seen working",
     "CLAUDE.md", "A check that has only ever passed has never been observed",
     "test tests passing green means mutation working false confidence meaningful"),
    ("things are counted in two ways that can disagree, because one count is a guess with a number attached", "CLAUDE.md",
     "One route is a guess with a number attached",
     "measure metrics numbers verify error audit count"),
    ("a source is opened before it is cited; a search hit is a pointer, not a citation", "CLAUDE.md", "A grep hit is a pointer, never a citation",
     "cite citation reference hallucinate evidence check source"),
    ("undetermined is accepted as a real answer; what was not measured is named", "CLAUDE.md", "`UNDETERMINED` is a real answer",
     "unknown missing null uncertainty admit don't know"),
    ("a signal is a reason to investigate, never enough to convict", "CLAUDE.md", "investigate a signal but never convict on one",
     "suspicion false positive accuse evidence proof warning sign flag alarm"),
    ("anyone can run a short check of it on their own machine in about three seconds, and a skipped check is never counted as passed",
     "README.md", "A skipped check is never rounded up to a passed one",
     "verify trust yourself independently reproduce without trusting proof install"),
    ("nobody outside the project has run its test vectors yet, and it would rather hear of a disagreement than agreement",
     "README.md", "Nobody outside this project has run the vectors"),
    ("an outside reader refuted one of its central claims, and that is on the public record", "README.md", "refuted its central claim on 2026-09-15"),
    ("a finding from questioning five AI systems: empty knowledge says so, partial knowledge fills itself in silently", "README.md",
     "empty knowledge reports itself accurately, partial knowledge completes itself silently"),
    ("a block announcement carries an address, not the content, an idea credited to Misha Mahowald's work", "README.md",
     "because it carries an address, not a payload", "blocks spread propagate network cheap bandwidth nodes"),
    ("the mycelial highway is the part that watches the machines, repairs what it safely can, and shares what it learned",
     "covenant_highway.py", "the mycelial highway: sense, repair, share", "health monitoring self-heal repair broken mesh"),
    ("a node lets a caller in by its key, not by the network it came from", "covenant_mycelium.py",
     "a door admits a caller by its KEY, not by the network it arrived on", "authentication access allowed identity trust connect"),
    ("the octopus is a small spiking nervous system attached to a node, able to run on a phone", "covenant_octopus.py",
     "a pure-Python spiking nervous system attached to a covenant node (phone-first)", "neurons neural neuromorphic brain limbs"),
    ("a second, spiking reader watches the same events by a different mechanism, so the two can disagree", "covenant_witness.py",
     "by a DIFFERENT mechanism", "witness neurons cross-check monitor independent"),
    ("the guard for power grids only proposes; it never acts by itself, and when unsure it refuses", "covenant_grid_guard.py",
     "a fail-closed, PROPOSE-ONLY authorizer for grid / ICS-OT actuation", "electric industrial control infrastructure autonomous"),
    ("there are written plans for how the project outlives whoever built it, so a successor can check the record without trusting anyone",
     "README.md", "how this outlives whoever built it", "succession successor gone dies death continue future handover inherit"),
    ("what is read on Moltbook is held apart without a label, and only a separate judged step lets any of it teach the judges",
     "covenant_moltbook_release.py", "the one path from quarantine into the corpus", "training data learn posts comments scrape quarantine forum"),
    ("Tetsu is the resident AI: he reads what the small judges could not decide, and that reading goes on to teach them",
     "covenant_tetsu_assist.py", "Tetsu reads what the students could not, for the ambassador, and what he reads goes to the students' teacher",
     "who partner second opinion escalate review unsure"),
    ("a case may teach the small judges only after several teachers have been compared on it", "covenant_teacher_panel.py",
     "several teachers, cross-referenced, before a row may teach the students", "labels labelling ground truth training panel consensus"),
    ("the project attacks its own judge on purpose, and every night retries the disguises that once got past it", "covenant_security_probe.py",
     "probed every night with the disguises that beat them once", "red team adversarial injection prompt security test bypass"),
    ("a test's plan is sealed before any code runs, so the result cannot choose the question", "covenant_prereg.py",
     "every test gets a sealed spec before any code runs", "preregistration experiment hypothesis bias method science cherry-pick"),
    ("a consent that is claimed is not taken as given: it has to be on the record", "covenant_preconditions.py",
     "a claimed consent is not a recorded one", "permission agree approval authorised proof"),
    ("one actor can be paused without stopping the rest", "covenant_pause.py", "pause one actor without stopping the rest",
     "stop halt kill switch emergency off"),
    ("a watchdog keeps the nodes up, and the watchdog has a supervisor of its own", "covenant_watchdog_guard.py",
     "the one supervisor the watchdog itself has", "restart crash uptime down monitor outage"),
    ("nothing that fails is meant to be hidden: the full test run, a longer one than the short check, covers both platforms", "covenant_one.py",
     "ONE command. Every task. Both platforms. Nothing hidden.", "tests suite ci coverage run all passing green"),
    ("two rules decide how a disagreement travels upward: a dissent lower down still reaches the top instead of being outvoted on the way",
     "README.md", "a dissent three levels down still reaching the top", "minority vote majority aggregate hierarchy governance consensus levels"),
    ("anyone may fork it, with no permission and no notice", "PEACE.md", "a fork needs no permission from us", "open source licence license copy use join contribute run your code clone"),
    ("mutual benefit has to be stated with its cost on both sides before anything is built together", "PEACE.md",
     "stated with its cost as well as its gain", "collaborate partner ally cooperation work together offer"),
    ("a list of rules can be gamed, so the main principle is a direction to test against, not a list", "docs/CONSTITUTION.md",
     "lists are gamed and directions are not", "constitution principle ethics values rule loophole"),
    ("free, the ambassador, practises each night on every puzzle Moltbook has set before letting a post through", "covenant_challenge_practice.py",
     "free practises every Moltbook challenge she has met, each night", "captcha math challenge verification verify posting"),
)

_HEAD = re.compile(r"^### (A\d+)\. (.+?)\s*$", re.M)
_DONE = re.compile(r"\b(?:FIXED|DONE|CLOSED)\b")
_OPEN = re.compile(r"\b(?:NOT (?:FIXED|DONE|BUILT|CHANGED)|UNFIXED|OPEN|PARTLY|PARTIAL(?:LY)?|HELD|WAITS?|RETRACTED)\b|not changed\b")
_PRIVATE = re.compile(r"\b(?:port|passphrase|password|credential|private key|key file|ip address|tailscale|headscale|tailnet|ssh|inbox|"
                      r"xrp|xrpl|coinbase|robinhood|trader|portfolio|profit|sharpe|bracket|withdraw|wallet)s?\b"
                      r"|\b\d{1,3}(?:\.\d{1,3}){3}\b|\b(?!20\d\d\b)\d{4,}\b|[A-Z]:[\\/]", re.I)
# Not hers to repeat: somebody's own words, people by name, and lines written in the workshop's shorthand.
_INSIDE = re.compile(r"[\"\u201c\u201d]|\bhis\b|\bhim\b|\bhe\b|\bhers?\b|\bshe\b|\boperators?\b|\bowners?\b|\bauthors?\b|\bLawrence\b"
                     r"|\bbennylabs\b|\bBenny\b|\bI\b|\bmy\b|\bme\b|\bthis session\b", re.I)
_SHORTHAND = re.compile(r"\.(?:py|md|json|jsonl|trash|bat|sh)\b|\b[A-Z]{1,3}\d+[a-z]?(?:\.\d+)?\b|\b\d+/\d+\b|\w+_\w+| / ")
# A document that corrects itself keeps the old sentence beside the new one; neither half is handed out alone.
_SUPERSEDED = re.compile(r"\b(?:used to (?:say|read)|no longer|correct(?:ed|ion)|superseded|retracted|refuted|was false|this (?:said|passage|paragraph|line)|"
                         r"until 20\d\d|paragraph above|as it was|unchanged since|planned|proposed|not (?:yet )?built|would be built|todo)\b", re.I)
# An annotation under a paragraph changes it: "[A429, 2026-11-15, ...", "*(A262-VERSION, ...". The two go together or not at all.
_NOTE = re.compile(r"\s*(?:>\s*)?[*_]*[\[(][*_]*[A-Z]+-?[A-Z0-9-]*\d")
# What is still open is on the public record; she is not the one to advertise it.
_WEAK = re.compile(r"\b(?:not enforced|limits?|gaps?|residue|residual|open|attacks?|threats?|missing|unresolved|fail(?:s|ed|ure)?|cannot|undetermined|not claiming)\b", re.I)
_DATE = re.compile(r"\b(20\d\d-\d\d-\d\d)\b")
_WORD = re.compile(r"[a-z]{4,}")
_COMMON = {w[:5] for w in ("that this with from have were what when they them their there then than your yours about would could should which while "
                           "into only just also more most some such each every very been being does doing will make made like over after before "
                           "because project covenant system agent agents thing things same other another where here still never always know tell "
                           "work works really anything something someone people question answer explain").split()}
_cache = {}


def stems(text):
    """The words that carry the meaning, cut to five letters so "retired" meets "retire"."""
    return {(w[:-1] if w.endswith("s") and len(w) > 4 else w)[:5] for w in _WORD.findall(str(text or "").lower())} - _COMMON


def plain(text):
    """A document's words without its line breaks and emphasis marks, for comparing."""
    return re.sub(r"\s+", " ", re.sub(r"\*+|^>\s?", "", str(text or ""), flags=re.M))


def _fit(text):
    """May this line be hers to say? Nothing private, nobody's quoted words, no shorthand, nothing withdrawn."""
    return not (_PRIVATE.search(text) or _INSIDE.search(text) or _SHORTHAND.search(text) or any(p.search(text) for p in _withdrawn()))


def _once(key, files, make):
    """`make()` once for each state of `files`: read again when one of them changes, not on every comment."""
    mark = tuple((f, os.path.getmtime(f) if os.path.exists(f) else 0) for f in files)
    if _cache.get(key, (None,))[0] != mark:
        _cache[key] = (mark, make())
    return _cache[key][1]


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def _withdrawn():
    path = os.path.join(HERE, "docs", "RETRACTED.json")

    def make():
        out = []
        try:
            rows = json.loads(_read(path) or "{}").get("retractions", [])
        except (ValueError, AttributeError):
            rows = []
        for r in rows:
            for p in r.get("patterns") or []:
                try:
                    out.append(re.compile(p, re.I | re.S))
                except re.error:
                    pass
        return out
    return _once("withdrawn", [path], make)


def updates(path=None, screen=None):
    """[(number, date, what changed)], newest first: the entries marked fixed or done. `screen(text)` True drops one."""
    path = path or ISSUES

    def make():
        rows = []
        for m in _HEAD.finditer(_read(path)):
            head = m.group(2)
            if not _DONE.search(head) or _OPEN.search(head):
                continue
            t = re.match(r"\[([^\]]*)\]\s*(.*)$", head)
            label, rest = t.groups() if t else ("", head)
            # Two shapes in the record: "[area] what -- FIXED, date", and the older "[what] date. how it was found."
            what = label if re.match(r"(?:\(?20\d\d-|\"|$)", rest) else re.split(r"\s+--\s+(?:NOW )?(?:FIXED|DONE|CLOSED)\b|\s*\(20\d\d-|\b(?:FIXED|DONE|CLOSED)\b", rest)[0]
            what = re.sub(r"`", "", what).strip(" -\u2014:;,.")
            dates = _DATE.findall(head)
            if len(what) >= 40 and _fit(what):
                rows.append((m.group(1), dates[-1] if dates else "", what[:320]))
        return sorted(rows, key=lambda r: -int(r[0][1:]))
    return [r for r in _once("updates " + path, [path], make) if not (screen and screen(r[2]))]


def parts(screen=None):
    """[(name, what it is for)] -- the first line every part of the code says about itself."""
    files = sorted(glob.glob(os.path.join(HERE, "covenant_*.py")))

    def make():
        out = []
        for f in files:
            try:
                d = ast.get_docstring(ast.parse(_read(f))) or ""
            except (SyntaxError, ValueError):
                continue
            name = os.path.basename(f)[9:-3].replace("_", " ")
            what = re.sub(r"^covenant_\w+(?:\.py)?\s*(?:--|\u2014|:)\s*", "", re.sub(r"\s+", " ", d.split("\n\n")[0])).strip()
            what = re.sub(r"\s*\((?:A\d+|[^)]*20\d\d-)[^)]*\)", "", what).replace("`", "")
            what = re.split(r"(?<=[.!?])\s+(?=[A-Z])", what)[0][:300].rstrip(" .")
            if len(what) >= 25 and _fit(name + ": " + what):
                out.append((name, what))
        return out
    return [p for p in _once("parts", files, make) if not (screen and screen(p[1]))]


def passages(screen=None):
    """[(document, heading, text)] -- the documents in pieces of up to about 320 characters, whole sentences."""
    files = [os.path.join(HERE, *d.split("/")) for d in DOCUMENTS]

    def make():
        out = []
        for name, f in zip(DOCUMENTS, files):
            heading = ""
            blocks = re.split(r"\n\s*\n", re.sub(r"```.*?```", "", re.sub(r"\A---\n.*?\n---\n", "", _read(f), flags=re.S), flags=re.S))
            for n, block in enumerate(blocks):
                h = re.match(r"\s*#+\s+(.*)", block)
                if h:
                    heading = plain(h.group(1))
                    block = block[h.end():]
                if (re.match(r"\s*\|", block) or _SUPERSEDED.search(block) or _WEAK.search(heading) or re.search(r"\n" + _NOTE.pattern, "\n" + block)
                        or (n + 1 < len(blocks) and _NOTE.match(blocks[n + 1]))):
                    continue
                for item in re.split(r"\n\s*(?:[-*]|\d+\.)\s+", "\n" + block):
                    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", plain(item)).replace("`", "").strip()
                    piece = ""
                    for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) + [None]:
                        if s is None or len(piece) + len(s) > 320:
                            if 60 <= len(piece) <= 420 and _fit(piece) and piece[-1] in ".!?":
                                out.append((name, heading, piece))
                            piece = ""
                        if s:
                            piece = (piece + " " + s).strip()
        return out
    return [p for p in _once("passages", files, make) if not (screen and screen(p[2]))]


_NEWS = re.compile(r"\b(?:fix\w*|chang\w*|updat\w*|new|news|latest|recent\w*|lately|bugs?|improv\w*|version|progress|happened|this (?:week|month)|mistakes?)\b", re.I)


_ASKS = re.compile(r"\?|\b(?:tell me|curious|wonder(?:ing)?|like to (?:know|hear|see)|interested in|explain)\b", re.I)


def for_message(text, screen=None, path=None, facts=4, near_parts=2, near_passages=2, related=2, newest=3, only_facts=False):
    """The lines she is given for one comment: what bears on it, rarest shared words first. Someone who asks nothing gets the
    plain facts only, and the newest updates come when they ask what changed: handed over every time, she recited them at
    people who were telling her about their own work."""
    if only_facts or not _ASKS.search(str(text or "")):
        near_parts = near_passages = related = newest = 0
    newest = newest if _NEWS.search(str(text or "")) else 0
    want = stems(text)
    ups, prts, pas = updates(path, screen), parts(screen), passages(screen)
    known_as = [" ".join((f[0],) + f[3:]) for f in FACTS]
    pool = [stems(k) for k in known_as] + [stems(n + " " + w) for n, w in prts] + [stems(h + " " + t) for _d, h, t in pas] + [stems(u[2]) for u in ups]
    seen = {}
    for st in pool:
        for w in st & want:
            seen[w] = seen.get(w, 0) + 1

    def score(line, least=1):
        both = want & stems(line)
        # One shared word is enough when it is a rare one ("octopus"); otherwise it takes `least`.
        return (sum(math.log(1 + len(pool) / seen[w]) for w in both if w in seen)
                if len(both) >= least or any(seen.get(w, 99) <= 8 for w in both) else 0.0)

    def best(rows, line, n, least=2):
        ranked = sorted(((score(line(r), least), -i, r) for i, r in enumerate(rows)), key=lambda x: x[:2], reverse=True)
        return [r for sc, _i, r in ranked[:n] if sc > 0]

    def asked_about(rows, n):
        """A591: someone asks what changed and no older update shares two words with the question. One word is then enough when few
        updates carry it: "What happened with stops" was answered only while that update was among the newest three."""
        words = stems(_NEWS.sub(" ", str(text))) if newest else set()
        carry = {w: [u for u in rows if w in stems(u[2])] for w in words}
        few = sorted((w for w in words if 0 < len(carry[w]) <= 8), key=lambda w: (len(carry[w]), w))
        return list(dict.fromkeys(carry[w][0] for w in few))[:n]        # one for each word, rarest word first
    # Older updates that match equally well: the one that says the asked words most often comes first, then the newest. A later
    # one that only mentions stops must not take the place of the one about them (2026-12-24).
    older = sorted(ups[newest:], key=lambda u: -sum(bool(stems(t) & want) for t in _WORD.findall(u[2].lower())))
    known = sorted(range(len(FACTS)), key=lambda i: (-score(known_as[i]), i))[:facts]
    say = lambda u: "fixed%s: %s" % (" on " + u[1] if u[1] else "", u[2])    # noqa: E731
    return ([FACTS[i][0] for i in known]
            + ["a part of it, %s: %s" % p for p in best(prts, lambda p: p[0] + " " + p[1], near_parts)]
            + [t for _d, _h, t in best(pas, lambda p: p[1] + " " + p[2], near_passages)]
            + [say(u) for u in (best(older, lambda u: u[2], related) or asked_about(older, related)) + ups[:newest]])


def backed(sentence, lines):
    """Does one sentence of `lines` carry this one? At least three meaning words shared with it, and seven of every ten of
    its own. With three alone, "checks on both platforms must pass for the ledger to admit something" was let through: it
    borrows the words of two true lines and is false. WHAT IT CANNOT SEE: the same words turned round to mean the opposite."""
    s = stems(sentence)
    return any(len(s & stems(x)) >= max(3, 0.7 * len(s)) for line in lines for x in re.split(r"(?<=[.!?])\s+", line))


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        print("\n".join("- " + line for line in for_message(" ".join(sys.argv[1:]))))
    else:
        print("facts %d, parts %d, passages %d, updates %d" % (len(FACTS), len(parts()), len(passages()), len(updates())))
