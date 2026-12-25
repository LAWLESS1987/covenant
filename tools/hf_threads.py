"""Hugging Face forum look-back: every thread we have posted in, re-runnable.

    python tools/hf_threads.py            # discover, fetch, print the status table
    python tools/hf_threads.py --new      # only replies addressed to us that we have not answered

Discovery, not recall (CLAUDE.md rule 2): the topic list comes from the forum's own
record of what Lawless1987 posted (user_actions, filter 4=topic opened, 5=reply), not
from a list kept here. Two counts that can disagree (rule 3): our posts per the user
record vs our posts found by reading each topic. A gap means a post was deleted,
hidden or is still in moderation -- the tool says so instead of hiding it.

Full thread text (other people's words) goes to private/hf_threads/, which is
gitignored, so it is never republished through the public repo.

What this cannot see (rule 9): private messages and notifications (they need the
signed-in session), posts deleted before the run, and whether a reply that does not
quote or reply-to us is still meant for us -- "addressed to us" is reply_to one of our
posts, a reply to the topic itself in a topic we opened (Discourse leaves reply_to empty
for those), our name in the text, or the next post after ours from someone we answered.
Between our two latest posts in a topic, a post that replies to us or names us is also listed unless a later post
of ours replies to it directly or the reply ledger already decided it (2026-12-08, the 192924 #35 miss). Further back
than that it does not look: a post answered there without the reply button would read as unanswered forever.

Posts about us in topics we never wrote in (2026-12-23, the 194398 #3 miss: bennylabs linked our 193761 #41 and wrote
"Lawrence", and the topic list above never held 194398) come from three public feeds read by `outside_mentions`: the
forum's record of posts that link to ours, the back-links on our own posts, and a search for our name. A feed that
cannot be read is printed as NOT CHECKED, never as nothing found. Still not seen: a post that names us by first name
only, with no link, from someone who never posted in a topic of ours; and search returns one post per topic, one page.

Edited posts (2026-12-25, the 194407 #1 miss: its author added conditions to a call we had answered, under the same
post number and in a topic we never wrote in, so every check above stayed quiet). Each run compares the posts of others with
the copy the last run kept. A changed text, a post that is gone, and a new post in a topic we follow -- one the reply ledger
names as "<topic> #<post>" without a post of ours in it -- go into private/hf_threads/changes.jsonl with the old and the new
text, and are listed for a week, so that one unread run loses nothing, or until a ledger line names the topic, "#<post>" and,
for an edit, the word "edit". Not seen: a change made and taken back between two runs, and anything before the first copy.
Private messages are never looked at; every run says so.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

USER = "lawless1987"
BASE = "https://discuss.huggingface.co"
UA = {"User-Agent": "covenant-hf-lookback"}
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "private" / "hf_threads"


def _get(url: str):
    last = None
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.load(r)
        except Exception as e:  # rate limit or transient: back off
            last = e
            time.sleep(3 * (i + 1))
    raise last


def _text(cooked: str) -> str:
    t = re.sub(r"<br\s*/?>", "\n", cooked)
    t = re.sub(r"</p>|</li>|</h\d>|</blockquote>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    return html.unescape(t).strip()


def our_actions() -> list[dict]:
    rows, off = [], 0
    while True:
        page = _get(f"{BASE}/user_actions.json?username={USER}&filter=4,5&offset={off}")
        got = page.get("user_actions", [])
        if not got:
            return rows
        rows += got
        off += len(got)


def fetch_topic(tid: int) -> dict:
    d = _get(f"{BASE}/t/{tid}.json")
    posts = {p["id"]: p for p in d["post_stream"]["posts"]}
    missing = [i for i in d["post_stream"]["stream"] if i not in posts]
    for k in range(0, len(missing), 20):
        q = "&".join(f"post_ids[]={i}" for i in missing[k:k + 20])
        for p in _get(f"{BASE}/t/{tid}/posts.json?{q}")["post_stream"]["posts"]:
            posts[p["id"]] = p
    plist = sorted(posts.values(), key=lambda p: p["post_number"])
    return dict(
        id=tid, title=d["title"], url=f"{BASE}/t/{d['slug']}/{tid}", created=d["created_at"],
        posts_count=d["posts_count"],
        posts=[dict(n=p["post_number"], user=p["username"], at=p["created_at"],
                    reply_to=p.get("reply_to_post_number"), text=_text(p["cooked"]),
                    links_in=[l["url"] for l in p.get("link_counts") or [] if l.get("reflection")],
                    edited=p.get("updated_at"))
               for p in plist],
    )


LEDGER = ROOT / "ops" / "HF_REPLY_LEDGER.md"


def ledger_decided(path: Path = LEDGER):
    """A function (topic id, post number) -> True when one line of the reply ledger names both, e.g.
    '| 180706 Confidence Trap (ours) | #32, ...'. None when the ledger is missing."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None

    def decided(tid: int, n: int) -> bool:
        pat = re.compile(r"#%d\b" % n)
        return any(str(tid) in ln and pat.search(ln) for ln in lines)
    return decided


def followed_topics(ours, path: Path = LEDGER) -> list[int]:
    """Topics the reply ledger names as "<topic> #<post>" in which we have no post: read, maybe answered elsewhere."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    return sorted({int(m) for m in re.findall(r"(?<![\w#/.-])(\d{6}) #\d+\b", text)} - set(ours))


def changes(old: dict | None, new: dict, follow: bool = False) -> list[dict]:
    """What others changed in this topic since `old`, our last copy of it: text edited, post gone, and with `follow` a new post."""
    if old is None:
        return []
    was, now = ({p["n"]: p for p in t["posts"] if p["user"].lower() not in (USER, "system")} for t in (old, new))
    row = lambda kind, p, a, b: dict(topic=new["id"], n=p["n"], user=p["user"], kind=kind, at=p.get("edited") or p["at"], was=a, now=b)
    out = [row("EDITED", now[n], was[n]["text"], now[n]["text"]) for n in was if n in now
           and was[n]["text"].split() != now[n]["text"].split()]
    out += [row("GONE", was[n], was[n]["text"], "") for n in was if n not in now]
    out += [row("NEW IN A TOPIC WE FOLLOW", now[n], "", now[n]["text"]) for n in now
            if follow and n > max((p["n"] for p in old["posts"]), default=0)]
    return sorted(out, key=lambda r: r["n"])


def look(t: dict, follow: bool = False):
    """Compare a topic with our last copy, log what changed, then replace the copy. Returns what could not be compared, or None."""
    f, old, bad = OUT / f"{t['id']}.json", None, None
    try:
        old = json.loads(f.read_text(encoding="utf-8"))
        rows = changes(old, t, follow)
    except FileNotFoundError:
        rows = []                                                   # the first look: nothing to compare with
    except (ValueError, KeyError, TypeError) as e:
        rows, bad = [], f"edits in {t['id']}: our last copy cannot be read ({type(e).__name__}); it is kept as {f.name}.broken"
        os.replace(f, f"{f}.broken")
    if rows:
        with open(OUT / "changes.jsonl", "a", encoding="utf-8") as fh:
            fh.writelines(json.dumps(dict(r, seen=time.time(), title=t["title"]), ensure_ascii=False) + "\n" for r in rows)
    tmp = OUT / f"{t['id']}.json.tmp"
    tmp.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, f)                                              # after the log: a run that dies here reports it again
    return bad


def recent_changes(days: float = 7, path: Path = LEDGER) -> list[dict]:
    """The logged changes of the last `days`, one row per post and kind, without those the reply ledger names."""
    try:
        rows = [json.loads(x) for x in (OUT / "changes.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    except OSError:
        return []
    try:
        led = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        led = []

    def known(r):
        return any(str(r["topic"]) in ln and re.search(r"#%d\b" % r["n"], ln)
                   and (r["kind"] != "EDITED" or "edit" in ln.lower()) for ln in led)
    last = {(r["topic"], r["n"], r["kind"]): r for r in rows if r["seen"] > time.time() - days * 86400}
    return [r for r in last.values() if not known(r)]


def addressed_to_us_unanswered(t: dict, decided=None) -> list[dict]:
    ours = {p["n"] for p in t["posts"] if p["user"].lower() == USER}
    if not ours:
        return []
    last = max(ours)
    by_n = {p["n"]: p for p in t["posts"]}
    rt = by_n[last]["reply_to"]
    # the person our LAST post answered; their next post may answer us without reply_to
    answered = by_n[rt]["user"] if rt in by_n else None
    # Discourse leaves reply_to empty for a reply to the topic itself (post #1). In a topic
    # we opened, that is a reply to us (2026-11-09: 191599 #2 was missed this way).
    opened = 1 in ours
    # In someone else's topic, its opener posting to the whole thread (no reply_to) after our last post
    # answers the thread, us included (2026-11-13: Rickg434's 191438 #7 was missed this way for five days).
    opener = by_n[1]["user"] if 1 in by_n else None
    out, seen_answered = [], False
    for p in t["posts"]:
        if p["n"] <= last or p["user"].lower() in (USER, "system"):
            continue
        why = ("reply_to our #%d" % p["reply_to"] if p["reply_to"] in ours
               else "reply to our topic" if opened and p["reply_to"] is None
               else "topic opener's post to the thread" if (not opened and p["user"] == opener
                                                           and p["reply_to"] is None)
               else "names us" if USER in p["text"].lower()
               else "next post from %s, whom our #%d answered" % (answered, last)
               if p["user"] == answered and not seen_answered else None)
        if p["user"] == answered:
            seen_answered = True
        if why:
            out.append(dict(n=p["n"], user=p["user"], at=p["at"][:16], why=why))
    # Before our last post (2026-12-08): rowan-muse's 192924 #35 replied to #28 but named us, and our next post (#36)
    # answered #34, so the loop above never looked at #35; it surfaced only in the forum's mention notifications.
    # An earlier post that replies to one of ours or names us is still unanswered unless a later post of ours
    # replies to it directly.
    # Many older replies were answered by a post that did not use the reply button, or decided as "no reply owed";
    # one already decided in the reply ledger (its topic id and "#n" on one line) is skipped, so --new stays a list
    # of things to act on. Only this earlier-post check reads the ledger; the checks above are unchanged.
    # It looks back only to our second-latest post, the window #35 fell in: reaching further brought back 11 October
    # posts that may have been answered without the reply button, which would bury what is new. Said in the docstring.
    replied = {p["reply_to"] for p in t["posts"] if p["user"].lower() == USER and p["reply_to"]}
    earlier = sorted(ours)
    floor = earlier[-2] if len(earlier) >= 2 else 0
    for p in t["posts"]:
        if p["n"] >= last or p["n"] <= floor or p["user"].lower() in (USER, "system") or p["n"] in replied:
            continue
        if decided is not None and decided(t["id"], p["n"]):
            continue
        if not any(o > p["n"] for o in ours):
            continue
        why = ("reply_to our #%d" % p["reply_to"] if p["reply_to"] in ours
               else "names us" if USER in p["text"].lower() else None)
        if why:
            out.append(dict(n=p["n"], user=p["user"], at=p["at"][:16],
                            why=why + ", before our latest post, which did not reply to it"))
    return sorted(out, key=lambda d: d["n"])


FIRST_NAME = "Lawrence"
_POST_URL = re.compile(r"^(?:https://discuss\.huggingface\.co)?/t/(?:[^/]+/)?(\d+)/(\d+)(?:[?#].*)?$")


def feed_links() -> list[dict]:
    """Posts by others that link to one of ours, by the forum's own record (user_actions, filter 17)."""
    page = _get(f"{BASE}/user_actions.json?username={USER}&filter=17")
    return [dict(topic=r["topic_id"], n=r["post_number"], user=r["username"], at=r["created_at"], title=r["title"],
                 why="links to our post") for r in page["user_actions"]]


def feed_search(term: str, authors=None) -> list[dict]:
    """Newest posts the forum's search finds for `term`; only by `authors` (lower case) when given."""
    d = _get(f"{BASE}/search.json?q=" + urllib.parse.quote(f"{term} order:latest"))
    titles = {t["id"]: t["title"] for t in d.get("topics") or []}
    return [dict(topic=p["topic_id"], n=p["post_number"], user=p["username"], at=p["created_at"],
                 title=titles.get(p["topic_id"], ""), why=f"says {term}")
            for p in d["posts"] if authors is None or p["username"].lower() in authors]


def back_links(topics: list[dict]) -> list[dict]:
    """The same links read from the other side: the back-links the forum shows on our own posts."""
    out = []
    for t in topics:
        for p in t["posts"]:
            for m in map(_POST_URL.match, p.get("links_in", []) if p["user"].lower() == USER else []):
                if m:
                    out.append(dict(topic=int(m[1]), n=int(m[2]), user="", at="", title="",
                                    why=f"links to our {t['id']} #{p['n']}"))
    return out


def outside_mentions(topics: list[dict], listed: set, found: list[dict], decided=None) -> list[dict]:
    """Of the posts in `found`, those not ours, not already `listed` as (topic, n), not followed by a post of ours in
    the same topic, and not decided in the reply ledger. One row per post; its reasons are joined."""
    last = {t["id"]: max((p["n"] for p in t["posts"] if p["user"].lower() == USER), default=0) for t in topics}
    rows: dict = {}
    for f in found:
        k = (f["topic"], f["n"])
        if f["user"].lower() in (USER, "system") or k in listed or f["n"] < last.get(f["topic"], 0):
            continue
        if decided is not None and decided(*k):
            continue
        r = rows.setdefault(k, dict(topic=k[0], n=k[1], user="", at="", title="", why=[]))
        for key in ("user", "at", "title"):
            r[key] = r[key] or f[key]
        if f["why"] not in r["why"]:
            r["why"].append(f["why"])
    return sorted(rows.values(), key=lambda r: (r["at"], r["topic"], r["n"]))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", action="store_true", help="only unanswered replies addressed to us")
    a = ap.parse_args()

    acts = our_actions()
    by_user_record: dict[int, set[int]] = {}
    for r in acts:
        by_user_record.setdefault(r["topic_id"], set()).add(r["post_number"])
    OUT.mkdir(parents=True, exist_ok=True)

    total_record = sum(len(v) for v in by_user_record.values())
    total_read = 0
    rows, unread = [], []
    decided = ledger_decided(LEDGER)
    for tid in sorted(by_user_record):
        t = fetch_topic(tid)
        unread.append(look(t))
        ours = sorted(p["n"] for p in t["posts"] if p["user"].lower() == USER)
        total_read += len(ours)
        gap = sorted(by_user_record[tid] ^ set(ours))
        rows.append((t, ours, gap, addressed_to_us_unanswered(t, decided)))
        time.sleep(0.5)

    print(f"our posts: {total_record} by the forum's user record, {total_read} found reading "
          f"{len(rows)} topics" + ("" if total_record == total_read else "  <-- DISAGREE, see gap column"))
    for t, ours, gap, new in rows:
        if a.new and not new:
            continue
        print(f"\n{t['id']}  {t['title'][:70]}\n  {t['url']}\n  posts {t['posts_count']}, ours {ours}"
              + (f", gap {gap}" if gap else ""))
        for n in new:
            print(f"  NEW TO US  #{n['n']} {n['user']} {n['at']}  ({n['why']})")
    topics = [r[0] for r in rows]
    people = {p["user"].lower() for t in topics for p in t["posts"]} - {USER, "system"}
    found = back_links(topics)
    for name, feed in (("links to our posts", feed_links), ("search for our user name", lambda: feed_search("Lawless1987")),
                       ("search for our first name", lambda: feed_search(FIRST_NAME, people))):
        try:
            found += feed()
        except Exception as e:                                    # said out loud: an unread feed is not "no mentions"
            print(f"\nNOT CHECKED: {name} ({type(e).__name__}: {e})")
    out = outside_mentions(topics, {(t["id"], n["n"]) for t, _, _, new in rows for n in new}, found, decided)
    for r in out:
        if not r["user"]:                                         # a back-link names no author; ask the post itself
            try:
                p = next(p for p in fetch_topic(r["topic"])["posts"] if p["n"] == r["n"])
                r["user"], r["at"] = p["user"], p["at"]
            except Exception as e:
                print(f"\nNOT CHECKED: who wrote {r['topic']} #{r['n']} ({type(e).__name__}: {e})")
    for r in sorted((r for r in out if r["user"].lower() != USER), key=lambda r: r["at"]):
        print(f"\n{r['topic']}  {r['title'][:70]}\n  {BASE}/t/{r['topic']}/{r['n']}\n"
              f"  NAMES US ELSEWHERE  #{r['n']} {r['user']} {r['at'][:16]}  ({'; '.join(r['why'])})")
    for tid in followed_topics(by_user_record, LEDGER):
        try:
            unread.append(look(fetch_topic(tid), follow=True))
        except Exception as e:
            unread.append(f"topic {tid}, named in the reply ledger ({type(e).__name__}: {e})")
        time.sleep(0.5)
    for r in recent_changes(path=LEDGER):
        print(f"\n{r['topic']}  {r['title'][:70]}\n  {BASE}/t/{r['topic']}/{r['n']}\n"
              f"  {r['kind']}  #{r['n']} {r['user']} {(r['at'] or '')[:16]}  "
              f"({len(r['was'].split())} words before, {len(r['now'].split())} now; both texts in {OUT / 'changes.jsonl'})")
    for u in filter(None, unread):
        print(f"\nNOT CHECKED: {u}")
    print("\nNOT CHECKED: private messages. Only the signed-in browser shows them.")
    print(f"\nsnapshot: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
