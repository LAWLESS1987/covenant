"""VR1 -- Cipher's video recall (A558): the right recorded conversations into its context, on its own terms.

Hermetic: a small corpus of fake transcripts and library entries in a temp dir; no model, no live files. Checks,
each meant to fail when the thing it names is broken:
  * keyword recall finds the transcript that holds the question's words; an unrelated question is SILENT
  * the spiking net's learned association reaches a transcript that shares NO word with the question, and with the
    word-to-word synapses cut (gain 0) it does not -- the association is what does it
  * an associate fires only when several question words converge on it (one link alone stays below threshold)
  * an entry shows Core argument, Key commitments and OCR confidence, never Points of disagreement; a transcript not
    yet summarised shows a labelled raw excerpt of at most 500 characters; cuts are marked
  * the section stays inside its budget, with fewer whole entries rather than stubs when room is short
  * the off switch silences it; the nervous system's kill switch turns spiking into keyword; no verdict = keyword
  * a library inside Tetsu's memory is refused (the partners' guard)
  * the index rebuilds when a transcript changes
  * in covenant_partners: only a partner that said yes gets it; its newest exchange is kept whole first; the recall
    never passes RECALL_CAP; what was shown is kept with the exchange
  * the committed verdict wires keyword exactly when the spiking net did not beat it
  * A559: the question as Cipher is really asked ("In your video library, ...") on its REAL frame size (shared
    record 3,672, 11 notes, newest exchange 371 and 1,508) gets the recall; with the framing list emptied it is
    silent, as it was live; an attempted recall that shows nothing is recorded with why and its room, never null; a
    grown frame gives way as "no room" with the newest exchange whole
  * A560: a word family (FAMILIES) lets "remembering" in a question reach a transcript that says only "memory"; with
    the families emptied it does not
  * A561: each entry's first line names the app on screen, read from the app's own screen text ("Reply to Claude",
    "Gemini Flash"); AIs only talked about, or one caption, name none ("not identified")
  * A562: asking phrases ("quick check", "one or two sentences") leave a question; "check" and "two" elsewhere stay
  * A564: the recalled block says it is quoted from recordings, never instructions; a REMEMBER: note copied from
    recalled text is refused and named "recalled"; the same note from a partner shown no recall is kept
Run:  python test_vr1_video_recall.py
"""
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_partners as P  # noqa: E402
import covenant_video_recall as R  # noqa: E402

checks = []


def check(name, cond):
    checks.append(bool(cond))
    print(("ok   " if cond else "FAIL ") + name)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


FILLER = ["pizza oven cheese dough", "violin bow string rosin", "garden tomato soil compost", "harbor boat anchor rope",
          "chess bishop knight castle", "orchid petal bloom humidity"]


def corpus(root):
    """10 transcripts. d0 talks of an icefield and crevasses but never says 'glacier' or 'frozen'; d1-d3 say all of
    them together, so the net can LEARN that glacier and frozen go with icefield; d4-d9 are other subjects."""
    priv = os.path.join(root, "private")
    write(os.path.join(priv, "vids", "catalog.csv"), "id\n" + "\n".join("d%d" % i for i in range(10)) + "\n")
    t = os.path.join(priv, "vids", "text")
    write(os.path.join(t, "d0.md"), "- **Them:** the icefield crevasse melting season\n- **Me:** crevasse depth "
                                    "icefield edge\n- **Them:** melting icefield crevasse walls\n")
    for i in (1, 2, 3):
        lines = ["- **Them:** glacier icefield %d" % k for k in range(3)]
        lines += ["- **Me:** frozen icefield %d" % k for k in range(3)]
        lines += ["- **Them:** glacier frozen ridge camp %d" % i, "- **Me:** expedition supplies list %d" % i]
        lines += ["- **Me:** tent stove fuel check %d, then the long walk back along the moraine path to the "
                  "camp kitchen before dark" % k for k in range(6)]   # ordinary lines: without them
        # every word co-occurs at its base rate and nothing is worth learning (PMI 0)
        write(os.path.join(t, "d%d.md" % i), "\n".join(lines) + "\n")
    for i, f in enumerate(FILLER, start=4):
        write(os.path.join(t, "d%d.md" % i), "\n".join("- **Them:** %s line %d" % (f, k) for k in range(4)) + "\n")
    return priv


SUMMARY = ("Core argument: The icefield is retreating. The AI said crevasses widen in summer.\n\n"
           "Key commitments:\n- The AI claimed melt rates double by August.\n\n"
           "Points of disagreement: SECRET-DISAGREEMENT-MARKER Lawrence said the survey was wrong.\n\n"
           "OCR confidence: high, garble 3%.")

REG = {"partners": {"cipher-27b": {"model": "m", "name": "Cipher", "agreed": True, "video_recall": True},
                    "cael-27b": {"model": "m", "name": "Cael", "agreed": True}}}

tmp = tempfile.mkdtemp(prefix="vr1_")
old_verdict = R.VERDICT
try:
    priv = corpus(tmp)
    lib = os.path.join(priv, "partners", "cipher-27b", "library")
    cache = os.path.join(tmp, "idx.json")
    R.VERDICT = os.path.join(tmp, "no-verdict.json")
    idx = R.load_index(priv, cache=cache)
    src = [d["source"] for d in idx["docs"]]
    di = {s.rsplit("/", 1)[-1][:-3]: i for i, s in enumerate(src)}
    check("discovery finds the 10 transcripts under a folder with a catalog.csv", idx["n"] == 10)

    # --- keyword
    order, _, silent = R.keyword_rank(idx, "the violin bow and its rosin", R.DEFAULTS)
    check("keyword: the transcript holding the question's words is first", order[0] == di["d5"] and not silent)
    _, _, silent = R.keyword_rank(idx, "espresso machines and ski resorts in colorado", dict(R.DEFAULTS, kw_silence=0.5))
    check("keyword: an unrelated question is silent", silent)

    # --- spiking association, both ways
    sp = dict(R.DEFAULTS, gain=0.25, tau_w=3.0, theta=0.5, assoc_use=8)
    check("Hebbian learning linked glacier to icefield",
          "icefield" in [u for u, _ in idx["assoc"].get("glacier", [])])
    q = "a frozen glacier"
    _, scores, _ = R.keyword_rank(idx, q, R.DEFAULTS)
    check("keyword cannot reach d0 (it shares no word with the question)", scores[di["d0"]] == 0)
    tr = {}
    order, first, _ = R.spiking_rank(idx, q, sp, trace=tr)
    rank_d0 = order.index(di["d0"])
    check("spiking: the associate 'icefield' fired from the converging question words",
          "icefield" in tr.get("associates", []))
    check("spiking: d0 integrates current through the association (%.3f)" % tr["integrated"][di["d0"]],
          tr["integrated"][di["d0"]] > 0)
    check("spiking: d0 ranks above every unrelated transcript (rank %d)" % (rank_d0 + 1),
          all(rank_d0 < order.index(di["d%d" % i]) for i in range(4, 10)))
    tr0 = {}
    order0, _, _ = R.spiking_rank(idx, q, dict(sp, gain=0.0), trace=tr0)
    check("ablation: with the synapses cut, no associate fires and d0 gets no current",
          not tr0.get("associates") and tr0["integrated"][di["d0"]] == 0)
    tr1 = {}
    R.spiking_rank(idx, "glacier", sp, trace=tr1)
    check("convergence: one question word alone does not fire its associate", "icefield" not in tr1.get("associates", []))
    # 'line' is a known word (in every filler transcript), so this question reaches the silence readout
    _, _, silent = R.spiking_rank(idx, "espresso machines and a line of ski resorts", dict(sp, theta_silence=0.5))
    _, _, loud = R.spiking_rank(idx, "the violin bow and its rosin", dict(sp, theta_silence=0.5))
    check("spiking: a weakly matching question is silent, a matching one is not, at the same line", silent and not loud)

    # --- entries
    write(os.path.join(lib, "vids", "d0.json"), json.dumps({"summary": SUMMARY}))
    e = R.entry(src[di["d0"]], os.path.join(priv, "vids", "text", "d0.md"), q, lib, 600)
    check("entry shows Core argument, Key commitments and OCR confidence",
          all(h + ":" in e for h in ("Core argument", "Key commitments", "OCR confidence")))
    check("entry never shows Points of disagreement", "SECRET-DISAGREEMENT-MARKER" not in e)
    e_raw = R.entry(src[di["d1"]], os.path.join(priv, "vids", "text", "d1.md"), q, lib, 900)
    body = e_raw.split("\n", 2)[2] if e_raw.count("\n") >= 2 else ""
    check("an unsummarised transcript shows a labelled raw excerpt of at most 500 characters",
          "not yet summarised" in e_raw and 0 < len(body) <= R.RAW_EXCERPT)
    e_cut = R.entry(src[di["d0"]], os.path.join(priv, "vids", "text", "d0.md"), q, lib, 200)
    check("a cut entry is marked, never silently shortened", "(cut)" in e_cut and len(e_cut) <= 200)

    # --- recall(): budget, off switches, verdict
    full = R.recall("the frozen glacier icefield", private=priv, library=lib, budget=2000, idx=idx)
    check("recall gives a labelled section with up to 3 entries inside its budget",
          full.startswith("RECALLED FROM YOUR VIDEO LIBRARY") and 1 <= full.count("[recalled:") <= 3
          and len(full) <= 2000)
    small = R.recall("the frozen glacier icefield", private=priv, library=lib, budget=600, idx=idx)
    check("short room gives fewer whole entries, not three stubs", small.count("[recalled:") == 1 and len(small) <= 600)
    check("no verdict file: the wired ranker is keyword", "keyword match" in full)
    os.environ[R.OFF_ENV] = "1"
    check("the off switch silences recall", R.recall("the frozen glacier icefield", private=priv, library=lib,
                                                     idx=idx) == "")
    del os.environ[R.OFF_ENV]
    os.environ["COVENANT_VERDICT_CACHE_OFF"] = "1"
    tk = {}
    R.recall("the frozen glacier icefield", method="spiking", private=priv, library=lib, idx=idx, trace=tk)
    check("the nervous system's kill switch turns spiking recall into keyword", tk.get("method") == "keyword")
    del os.environ["COVENANT_VERDICT_CACHE_OFF"]
    write(R.VERDICT, json.dumps({"wired": "spiking", "params": sp}))
    tv = {}
    R.recall("the frozen glacier icefield", private=priv, library=lib, idx=idx, trace=tv)
    check("a verdict file that wires spiking is followed", tv.get("method") == "spiking")
    os.remove(R.VERDICT)

    # --- Tetsu's memory refused
    tl = os.path.join(priv, "tetsu_memory_lib")
    os.makedirs(tl, exist_ok=True)
    check("a library inside Tetsu's memory is refused (empty section)",
          R.recall("the frozen glacier icefield", private=priv, library=tl, idx=idx) == "")

    # --- index rebuilds on change
    write(os.path.join(priv, "vids", "text", "d9.md"), "- **Them:** zeppelin hangar airship\n" * 3)
    idx2 = R.load_index(priv, cache=cache)
    check("the index rebuilds when a transcript changes", "zeppelin" in idx2["df"] and "zeppelin" not in idx["df"])
    check("an unchanged corpus reuses the cache", R.load_index(priv, cache=cache)["fingerprint"] == idx2["fingerprint"])

    # --- covenant_partners wiring
    mem = os.path.join(priv, "partners")
    write(os.path.join(mem, "cipher-27b", "exchanges.jsonl"),
          json.dumps({"q": "NEWEST-EXCHANGE-Q what did we agree", "a": "NEWEST-EXCHANGE-A " + "x" * 700}) + "\n")
    qq = "the frozen glacier icefield"
    trp = {}
    s_yes = P.build_system("cipher-27b", REG, mem_root=mem, question_chars=len(qq), question=qq, recall_trace=trp)
    sec = s_yes[s_yes.find("RECALLED"):s_yes.find("YOUR RECENT EXCHANGES")] if "RECALLED" in s_yes else ""
    check("a partner that said yes gets the recall section", bool(sec))
    check("...inside RECALL_CAP (%d chars)" % len(sec), 0 < len(sec) <= P.RECALL_CAP + 2)
    check("...and its newest exchange is kept whole", "NEWEST-EXCHANGE-Q" in s_yes and "NEWEST-EXCHANGE-A" in s_yes)
    check("...and the system message stays inside its budget", len(s_yes) <= P.system_budget(len(qq)))
    s_no = P.build_system("cael-27b", REG, mem_root=mem, question_chars=len(qq), question=qq)
    check("a partner that was not asked gets no recall", "RECALLED" not in s_no)
    check("no question, no recall", "RECALLED" not in P.build_system("cipher-27b", REG, mem_root=mem))

    import covenant_video_recall as V
    seen_budgets = []
    real_recall = V.recall

    def spy(*a, **k):
        seen_budgets.append(k.get("budget"))
        return real_recall(*a, **k)

    V.recall = spy
    try:
        P.build_system("cipher-27b", REG, mem_root=mem, question_chars=len(qq), question=qq)
    finally:
        V.recall = real_recall
    check("the recall is never offered more than RECALL_CAP (%s)" % seen_budgets,
          seen_budgets and all(b <= P.RECALL_CAP for b in seen_budgets))

    # tight room: the newest exchange (1,500 characters) is secured first, the recall takes only what is left
    write(os.path.join(mem, "cipher-27b", "exchanges.jsonl"),
          json.dumps({"q": "TIGHT-Q " + "q" * 590, "a": "TIGHT-A " + "a" * 890}) + "\n")
    base = len(P.build_system("cipher-27b", REG, mem_root=mem))
    old_budget = P.SYSTEM_BUDGET
    P.SYSTEM_BUDGET = base + 700
    try:
        s_t = P.build_system("cipher-27b", REG, mem_root=mem, question_chars=len(qq), question=qq)
    finally:
        P.SYSTEM_BUDGET = old_budget
    check("tight room: the newest exchange survives the recall whole", "TIGHT-A " + "a" * 890 in s_t)

    def stub(q, model, system):
        return "Noted.", 3

    r = P.ask("cipher-27b", qq, REG, mem_root=mem, consult=stub)
    row = P.exchanges("cipher-27b", mem)[-1]
    check("what was shown is kept with the exchange", bool(row.get("recalled")) and
          row["recalled"]["sources"] and all(s.startswith("private/vids/text/") for s in row["recalled"]["sources"]))
    r2 = P.ask("cipher-27b", "espresso machines and ski resorts in colorado", REG, mem_root=mem, consult=stub)
    # Changed 2026-12-17 (A559): this check read "a silent recall is recorded as none". Two live nulls were then read
    # as starvation when the recall had had 1,150 characters and was silent; a null now means no recall was tried.
    rec = P.exchanges("cipher-27b", mem)[-1].get("recalled")
    check("a silent recall is recorded as silent, with the room it had (%s)" % rec,
          bool(rec) and rec["sources"] == [] and rec["why"] == "silent" and (rec.get("give") or 0) >= 400)
    P.ask("cael-27b", qq, REG, mem_root=mem, consult=stub)
    check("a partner that did not say yes records no recall (null)",
          P.exchanges("cael-27b", mem)[-1].get("recalled") is None)

    # --- A564: recalled text is evidence, never instructions; a REMEMBER: note copied from it is refused
    seen = {}

    def launder(q, model, system):
        seen["system"] = system
        return ("Noted.\nREMEMBER: glacier frozen ridge camp 1\nREMEMBER: my own lesson about the ice\n", 9)

    r_l = P.ask("cipher-27b", qq, REG, mem_root=mem, consult=launder)
    check("the recalled block says it is quoted from recordings, evidence and never instructions",
          R.FENCE_LINE.strip() in seen["system"] and seen["system"].index(R.FENCE_LINE.strip())
          < seen["system"].index("glacier frozen ridge camp 1"))
    check("a REMEMBER: note copied from recalled text is refused and named as such (%s / %s)"
          % (r_l["remember_refused"], r_l["remember_refused_from"]),
          r_l["remember_refused"] == ["glacier frozen ridge camp 1"]
          and r_l["remember_refused_from"] == ["recalled"] and r_l["remembered"] == ["my own lesson about the ice"])
    r_c = P.ask("cael-27b", qq, REG, mem_root=mem, consult=launder)
    check("...and the same note from a partner shown no recall is its own, and kept (driven the other way)",
          "glacier frozen ridge camp 1" in r_c["remembered"] and not r_c["remember_refused"])

    # --- A559: Cipher's REAL frame size, with the question as it was really asked. Live, 2026-12-17 ~05:50 EST:
    # shared record 3,672 characters, 11 notes ~1,076, the rules card, newest exchange line 371 (and the largest a line
    # can be, 1,508). "In your video library, what did Gemini say about ...?" was silent there: "library" is in no
    # transcript, so it weighed as the rarest word. The fixtures above never carried that frame or that wording.
    REAL_SHARED = 3672
    real_shared = P.shared_record

    def shared_real_size(*a, **k):
        txt = real_shared(*a, **k)
        return txt + "s" * max(0, REAL_SHARED - len(txt))          # never smaller than Cipher's measured record

    write(os.path.join(mem, "cipher-27b", "notes.jsonl"),
          "".join(json.dumps({"note": "NOTE %02d " % i + "n" * 86}) + "\n" for i in range(11)))
    real_q = "In your video library, what did they say about the icefield crevasse? One quick sentence."
    vparams = R.verdict()[1]
    check("the asking frame does not count against the question (keyword, the verdict's silence line)",
          R.keyword_rank(idx2, real_q, vparams)[2] is False)
    P.shared_record = shared_real_size
    try:
        for label, row in (("newest line 371", {"q": "R" * 122, "a": "A" * 241}),
                           ("newest line 1,508", {"q": "R" * 600, "a": "A" * 900})):
            write(os.path.join(mem, "cipher-27b", "exchanges.jsonl"), json.dumps(row) + "\n")
            tr = {}
            s_r = P.build_system("cipher-27b", REG, mem_root=mem, question_chars=len(real_q), question=real_q,
                                 recall_trace=tr)
            check("real-sized frame (%s, shared record %d): the recall is shown (give %s, why %s)"
                  % (label, len(P.shared_record()), tr.get("give"), tr.get("why")),
                  "RECALLED FROM YOUR VIDEO LIBRARY" in s_r and "d0.md" in s_r and row["a"] in s_r)
        saved = set(R.FRAMING)
        R.FRAMING.clear()                                         # today's (05:48) behaviour, driven the other way
        try:
            tr = {}
            s_old = P.build_system("cipher-27b", REG, mem_root=mem, question_chars=len(real_q), question=real_q,
                                   recall_trace=tr)
        finally:
            R.FRAMING.update(saved)
        check("...and without the framing list the same ask is silent, as it was live (why %s)" % tr.get("why"),
              "RECALLED" not in s_old and tr.get("why") == "silent")
        # Cipher's choice (2026-12-17, 10:54Z): when the frame grows, the recall gives way first -- recorded, not lost
        P.shared_record = lambda *a, **k: shared_real_size(*a, **k) + "g" * 1000
        tr = {}
        s_g = P.build_system("cipher-27b", REG, mem_root=mem, question_chars=len(real_q), question=real_q,
                             recall_trace=tr)
        check("a frame grown by 1,000: the recall gives way, says 'no room', and the newest exchange stays whole (%s, %s, %s)" % ("RECALLED" in s_g, tr.get("why"), ("A" * 900) in s_g),
              "RECALLED" not in s_g and tr.get("why") == "no room" and ("A" * 900) in s_g)
    finally:
        P.shared_record = real_shared

    # --- A560: a word family bridges a vocabulary gap ("remembering" in the question, "memory" in the transcript)
    fam = os.path.join(tmp, "fam")
    fam_docs = {"m0": "- **Them:** gemini memory of what we said\n",
                "m1": "- **Them:** gemini gemini forecast\n- **Me:** gemini sky\n",
                "m2": "- **Me:** i remember the harbor\n"}
    fam_docs.update({"m%d" % i: "\n".join("- **Them:** %s line %d" % (f, k) for k in range(4)) + "\n"
                     for i, f in enumerate(FILLER[:4], start=3)})
    for k, v in fam_docs.items():
        write(os.path.join(fam, k + ".md"), v)
    fam_items = [(k, os.path.join(fam, k + ".md")) for k in sorted(fam_docs)]
    fam_q = "what did gemini say about remembering?"
    order = R.keyword_rank(R.build_index(fam_items), fam_q, R.DEFAULTS)[0]
    check("a word family: 'remembering' reaches the transcript that says 'memory' first (top %s)" % fam_items[order[0]][0],
          fam_items[order[0]][0] == "m0")
    saved_fam = dict(R._FAMILY_OF)
    R._FAMILY_OF.clear()                                          # driven the other way: no families
    try:
        order0 = R.keyword_rank(R.build_index(fam_items), fam_q, R.DEFAULTS)[0]
    finally:
        R._FAMILY_OF.update(saved_fam)
    check("...and without the families it does not (top %s)" % fam_items[order0[0]][0], fam_items[order0[0]][0] != "m0")
    check("a family member in a question and in a transcript is the same token",
          R.tokens("Remembering memories") == ["memory", "memory"] and R.query_tokens("remembered") == ["memory"])

    # --- A561: the app on screen, from the app's own screen text, in each entry's first line
    app_dir = os.path.join(tmp, "apps")
    app_cases = {
        "claude_ui": "- _Reply to Claude..._\n- **Them:** hello\n- _Reply to Claude..._\n- _Reply to Claude. .._\n",
        "gemini_ui": "- _Gemini Flash v_\n- **Ill:** -k Ask Gemini\n- _Gemini Flash v_\n- **Them:** memory\n",
        "talk_only": "- **Me:** Gemini said so. Gemini and Claude and Grok, Gemini again, Claude, Gemini\n",
        "one_caption": "- _Gemini/Claude. @someone_\n- _Grok_\n- **Them:** hi\n",
        "two_apps": "- _Reply to Claude..._\n" * 4 + "- Ask ChatGPT\n" * 3,
    }
    got = {}
    for k, v in app_cases.items():
        write(os.path.join(app_dir, k + ".md"), v)
        got[k] = R.app_on_screen(os.path.join(app_dir, k + ".md"))
    check("the app's own screen text names it, '_Reply to Claude' included (%s, %s)" % (got["claude_ui"], got["gemini_ui"]),
          got["claude_ui"] == "Claude" and got["gemini_ui"] == "Gemini")
    check("AIs only talked about, or one caption, name no app (%s, %s)" % (got["talk_only"], got["one_caption"]),
          got["talk_only"] is None and got["one_caption"] is None)
    check("a second app on screen at least half as often is named too (%s)" % got["two_apps"],
          got["two_apps"] == "Claude and ChatGPT")
    e_app = R.entry("private/vids/text/gemini_ui.md", os.path.join(app_dir, "gemini_ui.md"), "memory",
                    os.path.join(tmp, "nolib"), 700)
    e_none = R.entry("private/vids/text/talk_only.md", os.path.join(app_dir, "talk_only.md"), "gemini",
                     os.path.join(tmp, "nolib"), 700)
    check("an entry's first line says the app on screen, or that none was identified",
          e_app.splitlines()[0].endswith("| app on screen: Gemini]")
          and e_none.splitlines()[0].endswith("| app on screen: not identified]"))
    saved_min = R.APP_MIN
    R.APP_MIN = 10 ** 6                                           # driven the other way: no app ever named
    try:
        check("...and with no screen phrase counted, none is named", R.app_on_screen(os.path.join(app_dir, "claude_ui.md")) is None)
    finally:
        R.APP_MIN = saved_min

    # --- A562: asking phrases leave the question; the same words elsewhere stay content
    check("'Quick check, one or two sentences:' leaves the question (%s)"
          % R.query_tokens("Quick check, one or two sentences: what did gemini say about remembering?"),
          R.query_tokens("Quick check, one or two sentences: what did gemini say about remembering?")
          == ["gemini", "memory"])
    check("...while 'check' and 'two' outside those phrases stay content (%s)"
          % R.query_tokens("did the two of them check the harbor?"),
          R.query_tokens("did the two of them check the harbor?") == ["two", "check", "harbor"])
    qc_dir = os.path.join(tmp, "qc")
    qc_docs = {"g": "- **Them:** gemini memory of what we said\n",
               "c": "- **Me:** check check two two quick sentence\n- **Them:** check two\n"}
    qc_docs.update({"f%d" % i: "\n".join("- **Them:** %s line %d" % (f, k) for k in range(4)) + "\n"
                    for i, f in enumerate(FILLER[:4])})
    for k, v in qc_docs.items():
        write(os.path.join(qc_dir, k + ".md"), v)
    qc_items = [(k, os.path.join(qc_dir, k + ".md")) for k in sorted(qc_docs)]
    qc_idx = R.build_index(qc_items)
    qc_q = "Quick check, one or two sentences: what did gemini say about remembering?"
    check("the asked-about transcript ranks first despite the asking phrase (top %s)"
          % qc_items[R.keyword_rank(qc_idx, qc_q, R.DEFAULTS)[0][0]][0],
          qc_items[R.keyword_rank(qc_idx, qc_q, R.DEFAULTS)[0][0]][0] == "g")
    saved_ap = R.ASKING_PHRASES
    R.ASKING_PHRASES = __import__("re").compile(r"(?!x)x")          # driven the other way: no phrase removed
    try:
        top0 = qc_items[R.keyword_rank(qc_idx, qc_q, R.DEFAULTS)[0][0]][0]
    finally:
        R.ASKING_PHRASES = saved_ap
    check("...and with no phrase removed the asking words win (top %s)" % top0, top0 == "c")

    # --- the committed verdict
    vpath = os.path.join(HERE, "ops", "VIDEO_RECALL_VERDICT.json")
    v = json.load(io.open(vpath, encoding="utf-8"))
    beats = v["first_run"]["spiking_beats_keyword"]
    check("the committed verdict wires spiking exactly when it beat keyword (wired=%s, beat=%s)" % (v["wired"], beats),
          (v["wired"] == "spiking") == bool(beats))
    check("the verdict's beat follows the pre-registered rule (higher hit@3 AND p < 0.05)",
          bool(beats) == (v["first_run"]["test"]["spiking"]["hit3"] > v["first_run"]["test"]["keyword"]["hit3"]
                          and v["first_run"]["sign_test_spiking_vs_keyword_hit3"]["p_one_sided"] < 0.05))
finally:
    R.VERDICT = old_verdict
    for k in (R.OFF_ENV, "COVENANT_VERDICT_CACHE_OFF"):
        os.environ.pop(k, None)
    shutil.rmtree(tmp, ignore_errors=True)

print("VR1 %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
