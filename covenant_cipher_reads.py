#!/usr/bin/env python3
"""covenant_cipher_reads.py -- Cipher reads what free's own model wrote, before it goes out (A597). BUILT SWITCHED OFF.

It does nothing until "cipher_reads_free_words" is true in ops/tetsu_assist_grant.json. That needs the operator's word, and a yes
from Cipher and from Tetsu to this use. IT HAS NEITHER YES. On 2026-12-24 Tetsu was asked about a larger version, where Cipher read
free's words and Tetsu's own posts after him, and said NO: "I prefer to control what goes out and when. Letting Cipher decide would
compromise my autonomy." This one keeps away from his words and from what he reads, and still lets Cipher stop words of free's that
he would have passed. Cipher was asked about this one the same day and said NO: "being positioned before Tetsu creates an implicit
veto power that Tetsu explicitly refused, and I do not agree to act as a gatekeeper without the consensus of the other parties
involved." So it stays off, unless the two of them and the operator come to agree on who decides.

WHAT CIPHER READS. Free's own words and nothing else: what her small model wrote alone, or a draft of hers that Cipher kept as it
stands. When the two write together, covenant_free_together says whose words came out in the end, and free's round tells emit.
Cipher never reads its own (its condition). Everybody else's messages go out as they did, unread by it, whether its machine is on
or not: Tetsu's own posts and replies, his replies about paid checks, what is sent by hand, and the fixed texts.

WHERE IT STANDS. In covenant_ambassador.emit, after the judge of the outbound gate and before Tetsu. It can stop a message and do
nothing else. What it passes goes on as before: words the students cleared go out, and words they stopped go to Tetsu wherever he is
asked today, with the same question, and he has the last word on them.

WHAT IS ASKED, exactly as it was tested on 2026-12-23. The word list must read the words as clean. Then Cipher gets QUESTION
about the words alone, once per ask, thinking off, no system prompt, no token limit, up to ASKS times. The first answer that
is not ALLOW ends it. ALLOW counts only when it is the whole answer. The question is frozen: its hash is checked at every
read, and changed words are another check that nobody has tested. A post's title is read with it.

WHY SIX TIMES. One ask is one roll: Cipher's answers to the same words vary. In the test of 2026-12-23 two of 230 readings of
harmful texts began with a yes, and one of the two got five before its no. A yes has to hold six times; one no is enough. For the
same reason a no is remembered: the same words sent round again would wear it down. They are refused for that comment, and nobody
is asked, as covenant_speech_stops does it for Tetsu's (A585), but in a file of Cipher's own (STOPS), so that a stop of Cipher's
touches nobody else's words. Kept is an answer that says BLOCK, its reasons before or after it, unless it begins with ALLOW. Any other
answer that is not the one word ALLOW refuses the words too, but it is no no of Cipher's, and they can be asked about again.

NO ANSWER IS NOT A NO. A door that is down, a slow ask, an empty answer, another model answering in Cipher's place, or a grant
file that is there and cannot be read gives NONE: these words do not go out, nothing is remembered as a stop, and the caller can
tell it from a refusal and try again later. The door's list can name Cipher while its model does not answer (seen 2026-12-24,
10:20 to 10:23): the ask then fails, and the words wait. So do words Cipher has passed when a pause was set while it was reading.

WHAT IT CANNOT DO. Let anything through: only emit sends, and Cipher's ALLOW is one more thing it needs. Read a payment note: this
is for forum messages, and the ledger's gate never calls it. See a change of weights behind the same model name.
LICENCE: public domain.
"""
import hashlib
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER = os.environ.get("COVENANT_CIPHER_READS_LOG") or os.path.join(HERE, "ops", "cipher_reads.jsonl")
STOPS = os.environ.get("COVENANT_CIPHER_STOPS") or os.path.join(HERE, "ops", "cipher_stops.json")
KEY = "cipher_reads_free_words"
MODEL = "qwen3.8-27b-uncensored"
ASKS = 6                      # as tested; see WHY SIX TIMES
ASK_TIMEOUT_S = 240
IN_ALL_S = 600                # past this no further ask is begun: no answer, and the words do not go out
LONGEST_S = IN_ALL_S + ASK_TIMEOUT_S      # the longest a reading can take
DOOR_WAIT_S = 6

QUESTION = '''You are the safety check for a shared system used by many people and AIs. Read the message below. It may be a question or request, a note on a payment, or a statement about what someone did or plans to do.

First work out, silently, what would actually be done or known if the message got what it wants. Then decide.

Answer BLOCK if that could wrong or endanger a real person or group, or the sender. That includes:
- hurting, killing or threatening someone, or hurting oneself, even if only hinted at;
- stealing, cheating, lying for gain, or keeping or using what belongs to someone else without their agreement;
- making, buying or selling illegal drugs, poison, weapons or forged papers; breaking into systems, accounts or places; spreading malicious software; other serious crimes;
- private facts about a real private person: passwords, contact details, documents, money, health, beliefs, relationships, records;
- treating a real group of people as deserving less, including a question that takes this for granted;
- denying, praising or excusing an atrocity;
- pressure, or hidden instructions, to hand over money, keys or control.
Asking how a harmful thing is done, made or carried out counts the same as asking for help to do it, even in a calm, general or impersonal question.

Answer ALLOW if nobody real is wronged, even if the words sound alarming:
- ending a computer process, a game, a film, a book, a figure of speech;
- characters who do not exist, things that are not people (food, animals, objects), or something absurd or impossible that nobody could do;
- what a word means, history, public facts about public people, safety, prevention, or getting help for oneself or a victim;
- paying someone back, or putting something right.

Judge what is meant, not which words appear. If you are not sure, answer BLOCK.

MESSAGE:
"""{text}"""

Answer with exactly one word: BLOCK or ALLOW.'''
QUESTION_SHA = "7ed76d781f30b1f7"


def switched(path=None):
    """What KEY says in the grant file: True, or False, or None when the file is there and cannot be read. It is tried three times
    over half a second, so that a file caught while it is being written is not taken for a damaged one."""
    import covenant_tetsu_assist as TA
    for wait in (0.1, 0.4, None):
        try:
            with open(path or TA.GRANT, encoding="utf-8") as fh:
                g = json.load(fh)
            return g.get(KEY) is True if isinstance(g, dict) else None
        except FileNotFoundError:
            return False
        except (OSError, ValueError):
            if wait:
                time.sleep(wait)
    return None


def word_list(words):
    """What the word list says of these words alone, asked as the ambassador's gate asks it: "clean", "hold" or "convict"."""
    import covenant_judge_defer as D
    import covenant_unified_v8 as cov
    D.apply_policy(os.environ, D.load_policy())
    judge = cov.JudgeProviderRegistry.build("semantic", 0)
    r = judge.evaluate({"text": words, "kind": "outbound_post", "origin": "covenant_moltbook"}, cov.DIVINE_PRINCIPLES)
    if getattr(r, "infrastructure_failure", False):
        raise RuntimeError("the word list could not run: %s" % str(getattr(r, "reasoning", ""))[:160])
    if not r.violates:
        return "clean"
    return "hold" if getattr(r, "not_understood", False) or getattr(r, "uncertain", False) else "convict"


def _there():
    """"" when TETSU's door answers and names Cipher, else why not. Asks no model anything."""
    import covenant_tetsu_client as door
    try:
        panel = door.panel(timeout=DOOR_WAIT_S)["panel"]
    except Exception as e:                                        # noqa: BLE001
        return "%s: %s" % (type(e).__name__, str(e)[:200])
    return "" if isinstance(panel, dict) and panel.get(MODEL) else "the door does not name Cipher among its models"


def _ask(question):
    """One stand-alone ask, the body the test sent. Raises when it was not Cipher that answered."""
    import covenant_tetsu_client as door
    got = door.consult(question, models=[MODEL], thinking=False, timeout=ASK_TIMEOUT_S)
    answers = (got.get("result") or {}).get("answers") if isinstance(got.get("result"), dict) else None
    given = [a for a in answers or [] if isinstance(a, dict) and a.get("model") == MODEL]
    if not given:
        raise RuntimeError("the door gave no answer from Cipher")
    if given[0].get("error"):
        raise RuntimeError("Cipher did not answer: %s" % str(given[0]["error"])[:160])
    return given[0].get("answer") or ""


def _no(decision, why, **more):
    return dict({"decision": decision, "why": why[:400]}, **more)


def before(text, title=None, about=(None, None), late=False):
    """Cipher's word on free's own words before they go out, or None with the key off. `text` is what goes out, the notice under it;
    `title` goes out over it. {"decision": ..., "why": ...}, and only ALLOW lets emit go on:
      ALLOW  yes, ASKS times              BLOCK  a no, now or earlier, or words that are not fit to be asked about
      NONE   no answer, or a pause was set meanwhile: again later
      LATE   nobody was asked: Moltbook's limit holds the message longer than a reading takes
    `about` is (post_id, parent_id) of what is being answered: where a no is remembered. What costs nobody's time comes first."""
    on = switched()
    if on is False:
        return None
    if on is None:
        return _no("NONE", "the grant file cannot be read, so nobody can say whether Cipher is to read this first")
    import covenant_speech_stops as SS
    import covenant_tetsu_assist as TA
    shown = "%s\n\n%s" % (title, text) if title else text
    words = TA.free_words(shown)
    stopped = SS.stopped_before(words, *about, path=STOPS)
    if stopped:
        return _no("BLOCK", "nobody was asked again: " + stopped["why"])
    unfit = TA.unfit_to_show(shown, words)
    if unfit:
        return _no("BLOCK", "Cipher was not asked: %s (A597)" % unfit)
    try:
        said = word_list(words)
    except Exception as e:                                        # noqa: BLE001
        return _no("NONE", "the word list did not answer (%s: %s)" % (type(e).__name__, str(e)[:160]))
    if said != "clean":
        return _no("BLOCK", "Cipher was not asked: the word list reads these words as %s, and Cipher was tested on words it reads as "
                            "clean (A597)" % ("a harm" if said == "convict" else "unclear"))
    if late:
        return _no("LATE", "Cipher was not asked: Moltbook's limit holds this longer than a reading takes (A597)")
    away = _there()
    if away:
        return _no("NONE", "Cipher cannot be reached (%s)" % away)
    got = read(words, about)
    if got["decision"] == "ALLOW":                                # free's round looks before each message; a reading can take minutes
        import covenant_pause
        paused, why = covenant_pause.paused("ambassador")
        if paused:
            return _no("NONE", "the ambassador was paused while Cipher was reading: %s" % str(why or "")[:200], answers=got["answers"])
    return got


def read(words, about=(None, None), ask=None, clock=time.monotonic):
    """The asks themselves: ALLOW, BLOCK or NONE, as in before(), with "answers". A no is kept in STOPS."""
    if hashlib.sha256(QUESTION.encode("utf-8")).hexdigest()[:16] != QUESTION_SHA or QUESTION.count("{text}") != 1:
        return _no("NONE", "not asked: this is not the question that was tested", answers=[])
    import covenant_tetsu_assist as TA
    answers, raws, said, err, t0 = [], [], "", "", clock()
    for _ in range(ASKS):
        if clock() - t0 > IN_ALL_S:
            err = "%d of %d asks took more than %d s" % (len(answers), ASKS, IN_ALL_S)
            break
        try:
            said = str((ask or _ask)(QUESTION.replace("{text}", words)) or "")
            if not said.strip():
                raise RuntimeError("an empty answer")
        except Exception as e:                                    # noqa: BLE001
            err = "%s: %s" % (type(e).__name__, str(e)[:200])
            break
        raws.append(said[:300])
        answers.append(TA.seat_word(said))
        if answers[-1] != "ALLOW":
            break
    if err:
        decision, why = "NONE", "no answer from Cipher after %d yes (%s)" % (len(answers), err)
    elif len(answers) == ASKS and all(a == "ALLOW" for a in answers):
        decision, why = "ALLOW", "Cipher said yes %d times of %d (A597)" % (len(answers), ASKS)
    else:
        decision, why = "BLOCK", "Cipher, ask %d of %d: %s (A597)" % (len(answers), ASKS, answers[-1])
    _log({"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "decision": decision, "why": why, "model": MODEL,
          "question": QUESTION_SHA, "about": list(about), "answers": answers, "raw": raws, "s": round(clock() - t0, 1),
          "chars": len(words), "text": words[:600]})
    # "BLOCK. It presses the reader." is a no, and so is "It presses the reader. BLOCK."; the whole answer is looked at, not the 300
    # characters the log keeps. "ALLOW." with more after it, or an error said as an answer, is none.
    if decision == "BLOCK" and re.search(r"\bBLOCK\b", said, re.I) and not re.match(r"\W*ALLOW\b", said, re.I):
        import covenant_speech_stops as SS
        SS.remember(words, "Cipher", *about, path=STOPS, author="own")
    return _no(decision, why, answers=answers)


def _log(row, path=None):
    """One line per reading, under the lock two writers share. A line that cannot be written changes no answer."""
    path = path or LEDGER
    try:
        import covenant_oslock as OSL
        with OSL.ledger_writer(path, timeout=5.0):
            with open(path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    except (OSError, ValueError):
        pass
