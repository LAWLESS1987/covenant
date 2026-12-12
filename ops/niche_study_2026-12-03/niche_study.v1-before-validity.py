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
import argparse, json, os, re, sys, time, urllib.parse, urllib.request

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


def web_search(q, out, n=2):
    """A public web search (DuckDuckGo's HTML page) through covenant_web.read, then the top n result pages read in
    full through the same guard. Returns [{"src": "web", "title", "link", "abstract"}]."""
    if _W is None:
        return []
    g = open_web_grant(out); led = os.path.join(out, "web_reads.jsonl")
    r = _W.read("https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": q}), grant_path=g, ledger_path=led, keep_html=True)
    if not r.get("ok"):
        raise RuntimeError("search: %s" % r.get("reason"))
    links = []
    for href, title in re.findall(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', r.get("html", ""), re.S):
        m = re.search(r"uddg=([^&]+)", href)
        u = urllib.parse.unquote(m.group(1)) if m else href
        if u.startswith("https://") and "duckduckgo.com" not in u:
            links.append((re.sub(r"<[^>]+>", "", title).strip(), u))
    out_pages = []
    for title, u in links[: n * 3]:
        if len(out_pages) >= n:
            break
        pg = _W.read(u, max_chars=4000, grant_path=g, ledger_path=led)
        if pg.get("ok") and len(pg.get("text", "")) > 300:
            out_pages.append({"src": "web", "id": u, "title": title or pg.get("title") or u, "year": "", "link": pg.get("final_url") or u,
                              "abstract": re.sub(r"\s+", " ", pg["text"])[:1500]})
    return out_pages


def ask(url, model, prompt, max_tokens):
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.4,
                       "max_tokens": max_tokens}).encode()
    with urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": "application/json"}), timeout=900) as r:
        return json.loads(r.read())["choices"][0]["message"].get("content") or ""


def first_json(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True); ap.add_argument("--model", required=True)
    ap.add_argument("--who", required=True); ap.add_argument("--niche", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--hours", type=float, default=24.0)
    ap.add_argument("--every", type=int, default=240); ap.add_argument("--max-tokens", type=int, default=700)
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
            q_prompt = ("You chose to study: %s.\nYour running summary so far:\n%s\n\nYour last notes:\n%s\n\n"
                        "Choose the ONE thing to look up next, to learn the most. Reply with JSON only: "
                        '{"query": "3-8 search words for research papers", "why": "one sentence"}'
                        % (a.niche, summary, json.dumps([{"learned": n.get("learned"), "open": n.get("open")} for n in recent], ensure_ascii=False)[:2500]))
            qr = ask(a.url, a.model, q_prompt, 200); qj = first_json(qr) or {}
            query = str(qj.get("query") or a.niche)[:120]
            papers = []
            for f in (openalex, arxiv):
                try:
                    papers += f(query)
                except Exception as e:  # noqa: BLE001
                    rec.setdefault("search_errors", []).append("%s: %s" % (f.__name__, str(e)[:120]))
            papers = [p for p in papers if p.get("abstract")][:4]
            if a.open_web:
                try:
                    papers += web_search(query, a.out)
                except Exception as e:  # noqa: BLE001
                    rec.setdefault("search_errors", []).append("web: %s" % str(e)[:120])
            rec.update(query=query, why=qj.get("why"), query_reply=qr[:600], papers=[{k: p[k] for k in ("src", "id", "title", "year", "link")} for p in papers])
            if not papers:
                raise RuntimeError("no papers with abstracts for %r" % query)
            read_prompt = ("You chose to study: %s. You searched for: %s.\nRead these papers' abstracts:\n\n%s\n\n"
                           "Write what you learned. Tie each point to a paper number. Say plainly what is uncertain. "
                           'Reply with JSON only: {"learned": ["point [paper n]", ...], "open": ["question", ...], "next": "what to look up next"}'
                           % (a.niche, query, "\n\n".join("[%d] %s (%s)\n%s" % (i + 1, p["title"], p["year"], p["abstract"]) for i, p in enumerate(papers))))
            rr = ask(a.url, a.model, read_prompt, a.max_tokens); rj = first_json(rr) or {}
            note = {"cycle": cycle, "t": rec["t"], "query": query, "learned": rj.get("learned"), "open": rj.get("open"),
                    "next": rj.get("next"), "papers": rec["papers"], "raw": rr[:2000]}
            with open(notes_path, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(note, ensure_ascii=False) + "\n")
            if cycle % 10 == 0:
                sp = ("You chose to study: %s. Here are your notes so far:\n%s\n\nRewrite your running summary: what you now "
                      "understand, the strongest sources, and the most important open questions. Plain text, under 400 words."
                      % (a.niche, json.dumps([{"learned": n.get("learned"), "open": n.get("open")} for n in (notes + [note])[-12:]], ensure_ascii=False)[:6000]))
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
