"""A588 -- a reading line that fades says so, and the neuromorphic line reads its people as well as its words.

Hermetic: the web door is a stub that cuts at the real door's own limit, state and cache go to a temp dir, no network.
  * the cause: OpenAlex's whole records for 75 works pass the door's byte limit and arrive cut; asked for the fields
    used, the same 75 fit and are read
  * when arXiv stands in for OpenAlex the report says so, with the reason (it said nothing until 2026-12-23)
  * papers are asked for up to today; medicine goes further down its list each night, and its failures are heard
  * the words and the people are taken in turn, a paper found both ways comes once, one way failing never costs the other
  * 7 nights with nothing are said, 6 are not; two passes on one date are one night; one paper clears the count; a page
    list that has been read to its end is finished, not faded
Run:  python test_a588_feed_lineage.py
"""
import json
import os
import shutil
import sys
import tempfile
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import covenant_feed as F  # noqa: E402
import covenant_web as W  # noqa: E402

checks = []


def check(name, cond, got=""):
    checks.append(bool(cond))
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "   got: %s" % str(got)[:300]))


NEURO = [t for t in F.TOPICS if t[0] == "neuromorphic"][0]
SPACE = [t for t in F.TOPICS if t[0] == "space-discovery"][0]
calls, down = [], set()
ARXIV = "<feed>%s</feed>" % "".join("<entry><id>http://arxiv.org/abs/a%d</id><title>T%d</title></entry>" % (i, i) for i in range(2))


def door(url, allow_hosts, timeout=60, data=None, **_k):
    """Records about the size OpenAlex sends: ~29,000 bytes a work whole, ~10,700 with the fields the feed reads."""
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
    if "arxiv" in url:
        calls.append(("arxiv", q))
        if "arxiv" in down:
            raise OSError("HTTP 429")
        return ARXIV
    way = "people" if "author.id" in q["filter"] else "words"
    calls.append((way, q))
    if way in down:
        raise OSError("HTTP 429")
    if "empty" in down:
        return json.dumps({"results": []})
    fields = q.get("select", "").split(",") if q.get("select") else None
    out = []
    for i in range(int(q["per-page"])):
        w = {"id": "https://openalex.org/W%s" % ("both" if i == 3 else "%s%d" % (way, i)), "title": "%s %d" % (way, i),
             "publication_date": "2026-12-01", "authorships": [{"author": {"display_name": "A"}}],
             "open_access": {"oa_url": "https://example.org/w"}, "abstract_inverted_index": {"x" * 10000: [0]},
             "referenced_works": "y" * 18000}
        out.append({k: v for k, v in w.items() if fields is None or k in fields})
    return json.dumps({"results": out}).encode()[:W.MAX_BYTES].decode()


tmp = tempfile.mkdtemp(prefix="a588_")
real, W.api_get = W.api_get, door
try:
    # ---- the cause
    got = F.openalex_search(NEURO[3], 75)
    check("75 works are read whole through the door's own byte limit", len(got) == 75, len(got))
    check("...with title, authors, date, link and abstract all there",
          got[0]["title"] == "words 0" and got[0]["authors"] == ["A"] and got[0]["published"] == "2026-12-01"
          and got[0]["url"] == "https://example.org/w" and got[0]["summary"].startswith("xx") and got[0]["id"] == "Wwords0", got[0])
    keep, F.OPENALEX_FIELDS = F.OPENALEX_FIELDS, ""
    try:
        F.openalex_search(NEURO[3], 75)
        cut = ""
    except ValueError as e:
        cut = type(e).__name__
    finally:
        F.OPENALEX_FIELDS = keep
    check("the other way: whole records are cut at the limit and cannot be read, which was the fault", cut == "JSONDecodeError", cut)

    # ---- the stand-in is said
    def one(topic, seen=None, per=25):
        said = []
        items, note = F.run_topic(topic[0], topic[1], topic[2], topic[3], seen or {}, per, os.path.join(tmp, "c"), said.append)
        return [i["id"] for i in items], note, " | ".join(said)

    ids, note, said = one(SPACE)
    check("a line whose source answers says nothing extra", len(ids) == 25 and note == "" and said == "", (len(ids), note, said))
    down.add("words")
    ids, note, said = one(SPACE)
    check("when arXiv stands in, the report names the line, the reason and the narrower search",
          ids == ["a0", "a1"] and "space-discovery" in said and "HTTP 429" in said and "arXiv stood in" in said
          and "first three words" in said, (ids, said))
    down.clear(); down.add("empty")
    ids, note, said = one(SPACE)
    check("...and when OpenAlex answers with nothing", ids == ["a0", "a1"] and "no results" in said, (ids, said))
    down.clear(); down.update({"words", "arxiv"})
    ids, note, said = one(SPACE)
    check("both sources down is still a failed source, with both reasons", ids == [] and "OpenAlex" in note and "arXiv" in note, note)
    down.clear()

    # ---- words and people
    del calls[:]
    ids, note, said = one(NEURO)
    asked = [q for way, q in calls if way == "people"]
    check("the people are asked for by author record, all eight, open access only",
          len(asked) == 1 and asked[0]["filter"] == "open_access.is_oa:true,to_publication_date:" + F.time.strftime("%Y-%m-%d") + ",authorships.author.id:" + "|".join(i for _w, i in F.LINEAGE["neuromorphic"])
          and len(set(i for _w, i in F.LINEAGE["neuromorphic"])) == 8 and "search" not in asked[0], asked)
    check("the lineage is the published scientists of the refresh",
          [w.split()[-1] for w, _i in F.LINEAGE["neuromorphic"]] == ["Mead", "Douglas", "Martin", "Delbruck", "Liu", "Indiveri", "Boahen", "Pedersen"])
    check("the two ways are taken in turn, so neither crowds the other out", ids[:6] == ["Wwords0", "Wpeople0", "Wwords1", "Wpeople1", "Wwords2", "Wpeople2"], ids[:6])
    check("a paper found both ways comes once", ids.count("Wboth") == 1 and len(ids) == len(set(ids)) == 25, ids)
    check("a line with no lineage asks only its words", (one(SPACE), [w for w, _q in calls].count("people"))[1] == 1)
    down.add("people")
    ids, note, said = one(NEURO)
    check("the people's search failing costs nothing else and is said", len(ids) == 25 and note == "" and "its people's papers were not read" in said, (len(ids), note, said))
    down.clear(); down.update({"words", "arxiv"})
    ids, note, said = one(NEURO)
    check("the word search failing leaves the people's papers and is said", len(ids) == 25 and note == "" and "its word search was not read" in said, (len(ids), note, said))
    down.add("people")
    ids, note, said = one(NEURO)
    check("both failing is a failed source", ids == [] and "OpenAlex" in note, note)
    down.clear()

    check("a word search is asked for papers up to today, not issues dated ahead",
          [q["filter"] for w, q in calls if w == "words"][0] == "open_access.is_oa:true,to_publication_date:" + F.time.strftime("%Y-%m-%d"))

    # ---- medicine: the most cited articles it does not hold yet, further down the same list each night
    import covenant_study as S
    MED = [t for t in F.TOPICS if t[0] == "medicine"][0]
    epmc, broken = [], set()

    def study_api(url, timeout=60):
        """2,500 articles by citation, 1,000 ids a page, as Europe PMC gives them."""
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
        epmc.append(q)
        if "/search" not in url:
            pmcid = url.split("/rest/")[1].split("/")[0]
            if pmcid in broken:
                raise OSError("HTTP 500")
            return "<article-title>On %s</article-title><body><p>%s</p></body>" % (pmcid, "word " * 1200)
        if "search" in broken:
            raise OSError("HTTP 503")
        if q["resultType"] == "idlist":
            at = 0 if q["cursorMark"] == "*" else int(q["cursorMark"])
            return json.dumps({"hitCount": 2500, "nextCursorMark": str(min(at + 1000, 2500)),
                               "resultList": {"result": [{"id": str(i), "pmcid": "PMC%d" % i} for i in range(at + 1, min(at + 1000, 2500) + 1)]}})
        want = [w.split(":")[1] for w in q["query"].split(" OR ")] if q["query"].startswith("PMCID:") else ["PMC%d" % i for i in range(1, 2501)]
        return json.dumps({"hitCount": len(want), "resultList": {"result": [{"pmcid": w, "license": "cc by"} for w in want[:int(q["pageSize"])]]}})

    kept = (S._api, S.CACHE, S.OA_REGISTRY)
    S._api, S.CACHE, S.OA_REGISTRY = study_api, os.path.join(tmp, "study"), os.path.join(tmp, "oa.jsonl")

    def hold(n):
        with open(S.OA_REGISTRY, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps({"pmcid": "PMC%d" % i, "title": "t", "tradition": "another line"}) + "\n" for i in range(1, n + 1))
    def del_(rows):
        del rows[:]
    try:
        hold(0)
        nights, seen = [], {}
        for _ in range(3):
            ids, note, said = one(MED, seen, per=2)
            nights.append(ids); seen["medicine"] = seen.get("medicine", []) + ids
        check("each night brings the next most cited, not the same list", nights == [["PMC1", "PMC2"], ["PMC3", "PMC4"], ["PMC5", "PMC6"]], nights)
        S_top = [r_["pmcid"] for r_ in S.oa_search(MED[3], 6)[1]]
        check("the other way: the search it used gives back only what is held, which was the fault", S_top == ["PMC%d" % i for i in range(1, 7)], S_top)
        check("the study's own five searches go down their lists the same way, each by its own words",
              (hold(3), del_(epmc), S.fetch_oa(per_query=2, say=lambda s: None))[2][0] == 10
              and [q["query"] for q in epmc if q.get("resultType") == "idlist"] == [q for _t, q in S.OA_QUERIES]
              and [json.loads(x)["pmcid"] for x in open(S.OA_REGISTRY, encoding="utf-8")][3:] == ["PMC%d" % i for i in range(4, 14)])
        hold(1999)
        check("it goes past the first thousand", one(MED, per=2)[0] == ["PMC2000", "PMC2001"])
        hold(2500)
        del epmc[:]
        check("a list read to its very end stops and brings nothing", one(MED, per=2) == ([], "", "") and len(epmc) == 4, len(epmc))
        hold(0); broken.add("PMC1")
        ids, note, said = one(MED, per=2)
        check("an article that does not open is said, and the others still come", ids == ["PMC2", "PMC3"] and note == "" and "1 article(s) did not open" in said and "PMC1" in said, (ids, note, said))
        broken.clear(); broken.add("search"); hold(0)
        ids, note, said = one(MED, per=2)
        check("a search that fails is a failed source; it read as 0 new until now", ids == [] and "Europe PMC FAILED" in note, note)
    finally:
        S._api, S.CACHE, S.OA_REGISTRY = kept

    # ---- the notice
    state = os.path.join(tmp, "state.json")
    real_time = F.time.strftime
    day = [1]
    F.time = type("T", (), {"strftime": staticmethod(lambda f, *a: "2026-01-%02d" % day[0] if f == "%Y-%m-%d" else real_time(f, *a))})

    def night(papers, topics=(SPACE,), web=None, d=None):
        day[0] = d or day[0] + 1
        said = []
        r = F.run(topics=list(topics), state_path=state, cache=os.path.join(tmp, "c2"), say=said.append,
                  append=lambda rows, path=None: len(rows), papers=lambda spec, n: papers, web=web)
        return r["quiet"], "\n".join(said)

    P1 = [{"id": "p1", "title": "t", "summary": "s", "published": "2026-01-01", "authors": [], "url": ""}]
    check("a night with a paper is not quiet", night(P1)[0] == [])
    six = [night(P1) for _ in range(6)]                                         # p1 is seen: nothing NEW
    check("six nights with nothing new are not yet said", all(q == [] and "QUIET" not in s for q, s in six), six[-1])
    q, s = night(P1, d=day[0])
    check("a second pass on the sixth date is not a seventh night", q == [] and "QUIET" not in s, s)
    q, s = night(P1)
    check("the seventh night is said, with the line, the count and since when",
          q == ["space-discovery"] and "QUIET: space-discovery has brought nothing new for 7 nights running, since 2026-01-03" in s, s)
    check("...and in the last line of the pass", s.splitlines()[-1].endswith("QUIET 7+ nights: space-discovery"), s.splitlines()[-1])
    check("...and is kept in the state's last pass", json.load(open(state, encoding="utf-8"))["last"]["quiet"] == ["space-discovery"])
    q, s = night(P1)
    check("the eighth night says eight", "for 8 nights running" in s, s)
    q, s = night([dict(P1[0], id="p2")])
    check("one new paper clears it", q == [] and "QUIET" not in s and "space-discovery" not in json.load(open(state, encoding="utf-8"))["quiet"], s)
    q, s = night(P1)
    check("...and the count starts again from one", json.load(open(state, encoding="utf-8"))["quiet"]["space-discovery"]["nights"] == 1)

    def boom(spec, n):
        raise OSError("down")
    for _ in range(6):
        day[0] += 1; r = F.run(topics=[SPACE], state_path=state, cache=tmp, say=lambda s: None, append=lambda rows, path=None: 0, papers=boom)
    check("a source that fails every night is a quiet line too", r["quiet"] == ["space-discovery"] and r["failed"] == ["space-discovery"], r)
    PAGES = ("law", "w", "pages", ["https://a.example/1", "https://a.example/2"])
    good = lambda url, max_chars=0: {"ok": True, "title": url, "text": "x"}      # noqa: E731
    bad = lambda url, max_chars=0: {"ok": url.endswith("1"), "title": url, "text": "x", "reason": "404"}   # noqa: E731
    for _ in range(9):
        q, s = night([], topics=(PAGES,), web=good)
    check("a page list read to its end is finished, not faded", q == [] and "QUIET" not in s, s)
    PAGES2 = ("law2",) + PAGES[1:]
    for _ in range(8):
        q, s = night([], topics=(PAGES2,), web=bad)
    check("a page list with a page that never opens is said", q == ["law2"], q)
    old = {"seen": {"space-discovery": ["p1"]}}                                  # the state as the live node has it today
    check("a state written before this change is read as it is", F.note_quiet(old, "space-discovery", "papers", "", []) == ""
          and old["quiet"]["space-discovery"]["nights"] == 1 and old["seen"] == {"space-discovery": ["p1"]}, old)
finally:
    W.api_get = real
    shutil.rmtree(tmp, ignore_errors=True)

print("A588 %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
