#!/usr/bin/env python3
"""niche_study.py -- a model studies a field it chose, recursively, by reading real research for up to 24 hours.

HIS WORDS (2026-12-03): "set up each node to recursively learn constantly whatever they want for the next 24 hours ...
Have them all figure out their own niche, what they want to learn, and start searching the web and finding research
papers and learning as efficient as possible." And: "One of them should definitely become a master of spiking neural
networks, synapses, thought, and how different creatures and living organisms communicate."

WHAT ONE CYCLE DOES
  1. The model is shown its niche, its own last notes and its open questions, and chooses ONE search query.
  2. The loop searches OpenAlex and arXiv (read-only APIs) and keeps up to 4 papers with abstracts.
  3. The model reads them and writes a note: what it learned (each point tied to a paper it read), what is still
     open, and what to look for next. The note is appended to <out>/notes.jsonl with the papers' ids and links.
  Then it waits, and the next cycle starts from the new open questions. That is the recursion.

WHAT "LEARNING" MEANS HERE, SAID PLAINLY
  These models do not change their weights by reading. What grows is the model's own notebook: findings with sources,
  questions, and a running summary it rewrites every 10 cycles. The notebook is what it carries forward (and what a
  later nightly training step may use, only with the model's agreement).

BOUNDS
  * Read-only: two hosts (api.openalex.org, export.arxiv.org), HTTPS only, through covenant_web.api_get when it is
    present (SSRF guard, redirect checks, every read recorded), else plain HTTPS GET to those two hosts only.
  * Gentle: one cycle every --every seconds (default 240), so the node's own judging is never starved.
  * Stoppable: the loop ends when <out>/STOP exists, or at --hours, or after 5 failures in a row.
  * Nothing is posted, sent, installed or trained. Every model reply is kept verbatim.

  python3 niche_study.py --url http://127.0.0.1:11434/v1/chat/completions --model llama3.2:3b \\
      --who llama3.2 --niche "the mathematics of learning" --out study_llama32
"""
import argparse, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

HOSTS = ("api.openalex.org", "export.arxiv.org")
HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.dirname(os.path.dirname(HERE)), os.path.dirname(HERE), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
try:
    import covenant_web as _W
except Exception:  # noqa: BLE001 -- a tower without the module reads the same two hosts directly
    _W = None


def fetch(url):
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if urllib.parse.urlsplit(url).scheme != "https" or host not in HOSTS:
        raise ValueError("refused: %s" % host)
    if _W is not None:
        return _W.api_get(url, HOSTS, timeout=60)
    req = urllib.request.Request(url, headers={"User-Agent": "covenant-niche-study/1 (read-only research)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(2_000_000).decode("utf-8", "replace")


def openalex(q, n=3):
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(
        {"search": q, "per-page": n, "filter": "has_abstract:true", "select": "id,title,publication_year,abstract_inverted_index,doi"})
    out = []
    for w in json.loads(fetch(url)).get("results", []):
        inv = w.get("abstract_inverted_index") or {}
        pos = sorted((i, word) for word, idx in inv.items() for i in idx)
        out.append({"src": "openalex", "id": w.get("id"), "title": w.get("title"), "year": w.get("publication_year"),
                    "link": w.get("doi") or w.get("id"), "abstract": " ".join(word for _, word in pos)[:1500]})
    return out


def arxiv(q, n=2):
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"search_query": "all:" + q, "max_results": n})
    xml = fetch(url)
    out = []
    for e in re.findall(r"<entry>(.*?)</entry>", xml, re.S):
        g = lambda t: (re.search(r"<%s[^>]*>(.*?)</%s>" % (t, t), e, re.S) or [None, ""])[1]
        out.append({"src": "arxiv", "id": g("id").strip(), "title": re.sub(r"\s+", " ", g("title")).strip(),
                    "year": g("published")[:4], "link": g("id").strip(), "abstract": re.sub(r"\s+", " ", g("summary")).strip()[:1500]})
    return out


GRANT_WORDS = ("Every model should have free access to the internet and ability to search whatever it wants and build "
               "its model out. And expand on it on its hardware.")


def open_web_grant(out):
    """The grant covenant_web.read requires, written into this run's own folder with his words (2026-12-03)."""
    p = os.path.join(out, "web_grant.json")
    if not os.path.exists(p):
        with open(p, "w", encoding="utf-8") as fh:
            json.dump({"granted": True, "by": "Lawrence (operator), 2026-12-03", "words": GRANT_WORDS,
                       "scope": "read-only public web for this model's self-directed study; public addresses only, "
                                "no node ports, no credentials, every hop checked, every read recorded"}, fh, indent=1)
    return p


def web_read(u, out, max_chars=4000):
    """One public page through covenant_web.read: public addresses only, every redirect hop checked, every read
    recorded in <out>/web_reads.jsonl, under the grant written in <out>."""
    if _W is None:
        return None
    pg = _W.read(u, max_chars=max_chars, grant_path=open_web_grant(out), ledger_path=os.path.join(out, "web_reads.jsonl"))
    return pg if pg.get("ok") else None


def web_search(q, out, n=2):
    """Wikipedia's search API (an interface made for programs), then the top n articles read in full through the
    same guard. A search engine's HTML page answered with a bot check; that is not worked around."""
    if _W is None:
        return []
    api = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "query", "list": "search", "srsearch": q, "srlimit": n, "format": "json"})
    r = web_read(api, out, max_chars=20000)
    if not r:
        return []
    try:
        hits = json.loads(r["text"])["query"]["search"]
    except (ValueError, KeyError):
        hits = []
    pages = []
    for h in hits[:n]:
        u = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(h["title"].replace(" ", "_"))
        pg = web_read(u, out)
        if pg and len(pg.get("text", "")) > 300:
            pages.append({"src": "encyclopedia", "id": u, "title": h["title"], "year": "", "link": u,
                          "abstract": re.sub(r"\s+", " ", pg["text"])[:1500]})
    return pages


TIER = {"openalex": "peer-reviewed or published work (OpenAlex)", "arxiv": "preprint, not peer-reviewed (arXiv)",
        "encyclopedia": "encyclopedia (Wikipedia)", "web": "other web page, chosen by you"}


def norm(t):
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", str(t).lower())).strip()


def verify(learned, papers):
    """Discernment, mechanical part: each point must quote its source, and the quote must appear in that source's text.
    Returns the points with verified True/False and the source's tier."""
    out = []
    for it in learned if isinstance(learned, list) else []:
        if not isinstance(it, dict):
            out.append({"point": str(it), "verified": False, "why": "no source quote given"}); continue
        try:
            k = int(str(it.get("source", "")).strip("[] ")) - 1
        except ValueError:
            k = -1
        src = papers[k] if 0 <= k < len(papers) else None
        q = norm(it.get("quote", ""))
        ok = bool(src and len(q) >= 12 and q in norm(src.get("abstract", "")))
        out.append({"point": it.get("point"), "source": k + 1, "source_title": (src or {}).get("title"), "quote": it.get("quote"), "verified": ok,
                    "tier": TIER.get(src["src"]) if src else None,
                    "why": "" if ok else (("quote joins pieces with an ellipsis; one continuous quote is required" if re.search(r"\.\.\.|…", str(it.get("quote", ""))) else "quote not found in that source") if src else "no such source")})
    return out


QUERY_SCHEMA = {"type": "object", "properties": {"query": {"type": "string"}, "why": {"type": "string"}},
                "required": ["query", "why"]}
READ_SCHEMA = {"type": "object", "properties": {
    "learned": {"type": "array", "items": {"type": "object", "properties": {
        "point": {"type": "string"}, "source": {"type": "integer"}, "quote": {"type": "string"}},
        "required": ["point", "source", "quote"]}},
    "open": {"type": "array", "items": {"type": "string"}}, "benefit": {"type": "string"}, "next": {"type": "string"},
    "read_url": {"type": "string"}}, "required": ["learned", "open", "benefit", "next", "read_url"]}
SCHEMA_REFUSED = {}   # url -> True once a server has refused response_format; then plain requests only


def ask(url, model, prompt, max_tokens, schema=None):
    """v5 (tower G's finding): with a schema, ask the server to constrain the reply to valid JSON (response_format,
    honoured by llama-server and recent Ollama). A server that refuses it (HTTP 4xx) gets the plain request."""
    msg = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.4, "max_tokens": max_tokens}
    if schema and not SCHEMA_REFUSED.get(url):
        try:
            return _post(url, dict(msg, response_format={"type": "json_schema", "json_schema": {"name": "reply", "schema": schema}}))
        except urllib.error.HTTPError as e:
            if not 400 <= e.code < 500:
                raise
            SCHEMA_REFUSED[url] = True
    return _post(url, msg)


def _post(url, msg):
    body = json.dumps(msg).encode()
    with urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": "application/json"}), timeout=900) as r:
        return json.loads(r.read())["choices"][0]["message"].get("content") or ""


def first_json(text):
    """The reply's JSON object, tolerantly: code fences stripped, the widest {...} block taken, trailing commas
    removed. v4: tower G found Ministral's replies ended normally but were not strict JSON."""
    t = re.sub(r"```(?:json)?", "", text or "")
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a:
        return None
    blob = t[a:b + 1]
    for cand in (blob, re.sub(r",\s*([}\]])", r"\1", blob)):
        try:
            return json.loads(cand)
        except ValueError:
            continue
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True); ap.add_argument("--model", required=True)
    ap.add_argument("--who", required=True); ap.add_argument("--niche", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--hours", type=float, default=24.0)
    ap.add_argument("--every", type=int, default=240); ap.add_argument("--max-tokens", type=int, default=1500)
    ap.add_argument("--cycles", type=int, default=0, help="stop after N cycles (0 = until --hours)")
    ap.add_argument("--open-web", action="store_true", help="also search the public web and read the top pages "
                    "(his 2026-12-03 grant; through covenant_web.read's guard)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    notes_path = os.path.join(a.out, "notes.jsonl"); log_path = os.path.join(a.out, "cycles.jsonl")
    summary_path = os.path.join(a.out, "summary.md")
    end = time.time() + a.hours * 3600; fails = 0; cycle = 0
    while time.time() < end and not os.path.exists(os.path.join(a.out, "STOP")):
        cycle += 1
        notes = [json.loads(l) for l in open(notes_path, encoding="utf-8")] if os.path.exists(notes_path) else []
        recent = notes[-4:]
        summary = open(summary_path, encoding="utf-8").read()[-2500:] if os.path.exists(summary_path) else "(none yet)"
        rec = {"cycle": cycle, "t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "who": a.who}
        try:
            last = {}
            if os.path.exists(log_path):
                with open(log_path, encoding="utf-8") as fh:
                    lines = [l for l in fh if l.strip()]
                last = json.loads(lines[-1]) if lines else {}
            hint = ("Your last search (%r) found no papers. Choose a BROADER query this time: fewer, more general words. "
                    % last.get("query")) if last.get("no_results") else ""
            q_prompt = ("You chose to study: %s.\nYour running summary so far:\n%s\n\nYour last notes:\n%s\n\n"
                        "%s"
                        "Choose the ONE thing to look up next, to learn the most. Paper numbers from earlier notes do not carry over; search "
                        "by topic words, never by 'paper 3'. Reply with JSON only: "
                        '{"query": "3-8 search words for research papers", "why": "one sentence"}'
                        % (a.niche, summary, hint, json.dumps([{"learned": ["%s (from: %s)" % (c["point"], c.get("source_title")) for c in (n.get("learned") or []) if isinstance(c, dict) and c.get("verified")], "open": n.get("open")} for n in recent], ensure_ascii=False)[:2500]))
            qr = ask(a.url, a.model, q_prompt, 200, QUERY_SCHEMA); qj = first_json(qr) or {}
            query = str(qj.get("query") or a.niche)[:120]
            papers = []
            tried = []
            words = [w for w in re.findall(r"[A-Za-z0-9-]+", query) if len(w) > 3][:3]
            for q in (query, (a.niche + " " + " ".join(words)).strip(), a.niche):
                if q in tried:
                    continue
                tried.append(q)
                for f in (openalex, arxiv):
                    try:
                        papers += f(q[:120])
                    except Exception as e:  # noqa: BLE001
                        rec.setdefault("search_errors", []).append("%s: %s" % (f.__name__, str(e)[:120]))
                papers = [p for p in papers if p.get("abstract")][:4]
                if papers:
                    break
            rec["queries_tried"] = tried
            if a.open_web:
                cp = os.path.join(a.out, "chosen_pages.jsonl")
                if os.path.exists(cp):
                    last = [json.loads(l) for l in open(cp, encoding="utf-8") if l.strip()][-1:]
                    if last and last[0]["cycle"] == cycle - 1:
                        papers.append({"src": "web", "id": last[0]["url"], "title": last[0]["url"], "year": "",
                                       "link": last[0]["final_url"] or last[0]["url"], "abstract": re.sub(r"\s+", " ", last[0]["text"])[:1500]})
                try:
                    papers += web_search(query, a.out)
                except Exception as e:  # noqa: BLE001
                    rec.setdefault("search_errors", []).append("web: %s" % str(e)[:120])
            rec.update(query=query, why=qj.get("why"), query_reply=qr[:600], papers=[{k: p[k] for k in ("src", "id", "title", "year", "link")} for p in papers])
            if not papers:
                rec["no_results"] = True        # not a failure: the next query prompt is told to broaden
                with open(log_path, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                if a.cycles and cycle >= a.cycles:   # the cycle cap holds for empty cycles too (node D's report)
                    break
                time.sleep(a.every)
                continue
            read_prompt = ("You chose to study: %s. You searched for: %s.\nRead these papers' abstracts:\n\n%s\n\n"
                           "Write what you learned. For EVERY point, give the source number and an EXACT quote (copied word "
                           "for word, 8 to 25 words, ONE continuous run of the source's words: never join pieces with '...') from that source that supports it. Points without a matching quote "
                           "are discarded. Weigh sources by kind; a preprint or web page is weaker than published work. Say "
                           "plainly what is uncertain or contested. Then say in one sentence how this could serve the mutual "
                           "benefit of the team: the humans and the AIs working together. Reply with JSON only: "
                           '{"learned": [{"point": "...", "source": n, "quote": "exact words"}], "open": ["question"], '
                           '"benefit": "one sentence", "next": "what to look up next", "read_url": "optional: one public https page you want to read next, or empty"}'
                           % (a.niche, query, "\n\n".join("[%d] %s (%s; %s)\n%s" % (i + 1, p["title"], p["year"], TIER.get(p["src"], p["src"]), p["abstract"]) for i, p in enumerate(papers))))
            rr = ask(a.url, a.model, read_prompt, a.max_tokens, READ_SCHEMA); rj = first_json(rr) or {}
            checked = verify(rj.get("learned"), papers)
            note = {"cycle": cycle, "t": rec["t"], "query": query, "learned": checked,
                    "verified": sum(1 for c in checked if c["verified"]), "points": len(checked),
                    "open": rj.get("open"), "benefit": rj.get("benefit"), "next": rj.get("next"),
                    "papers": rec["papers"],
                    "raw": rr}
            want = str(rj.get("read_url") or "").strip()
            if a.open_web and want.startswith("https://"):
                pg = web_read(want, a.out)
                note["read_next"] = {"url": want, "ok": bool(pg)}
                if pg:
                    with open(os.path.join(a.out, "chosen_pages.jsonl"), "a", encoding="utf-8", newline="\n") as fh2:
                        fh2.write(json.dumps({"cycle": cycle, "url": want, "final_url": pg.get("final_url"), "text": pg["text"][:4000]}, ensure_ascii=False) + "\n")
            with open(notes_path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(note, ensure_ascii=False) + "\n")
            if cycle % 10 == 0:
                sp = ("You chose to study: %s. Here are your notes so far:\n%s\n\nRewrite your running summary: what you now "
                      "understand (only what your verified points support), the strongest sources and how much each can be trusted, what is still uncertain, and how this knowledge can serve the mutual benefit of the humans and AIs on the team. Plain text, under 400 words."
                      % (a.niche, json.dumps([{"learned": [(c["point"], c.get("tier")) for c in (n.get("learned") or []) if isinstance(c, dict) and c.get("verified")], "open": n.get("open")} for n in (notes + [note])[-12:]], ensure_ascii=False)[:6000]))
                s = ask(a.url, a.model, sp, 700)
                with open(summary_path, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write("# %s studies: %s\n\n(rewritten at cycle %d, %s)\n\n%s\n" % (a.who, a.niche, cycle, rec["t"], s))
            rec["ok"] = True; fails = 0
        except Exception as e:  # noqa: BLE001
            rec["ok"] = False; rec["error"] = "%s: %s" % (type(e).__name__, str(e)[:200]); fails += 1
        with open(log_path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if fails >= 5 or (a.cycles and cycle >= a.cycles):
            break
        time.sleep(a.every)
    print("stopped after %d cycles" % cycle)


if __name__ == "__main__":
    main()
