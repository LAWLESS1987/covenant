import os, time

def _default_digest(top, say):
    lines = ["Weekly improvement digest -- %d candidate(s) survived the cheap vet (a human/strong-seat makes "
             "the call; nothing is adopted automatically):" % len(top)]
    for r in top:
        lines.append("  - [%s] %s  (maps: %s)  test: %s"
                     % (r.get("kind"), (r.get("idea") or "?")[:90], r.get("maps") or "?", (r.get("test") or "?")[:70]))
    body = "\n".join(lines)
    try:
        import covenant_contact
        row = covenant_contact.say(body, why="weekly improvement candidates")
        if not isinstance(row, dict) or not row.get("id"):
            say("improve: digest not queued; contact returned no receipt")
            return False
        return True
    except Exception as e:                                      # noqa: BLE001 -- a failed notify never fails the cycle
        say("improve: digest not queued (%s)" % type(e).__name__)
        return False


def rank_ready(rows):
    """The order a person sees the weekly digest in: ideas WITHOUT a dup_hint (likely new) first, hinted ones
    after; stable within each group. The digest is capped, so this decides which ideas use the person's slots."""
    return sorted(rows, key=lambda r: bool(r.get("dup_hint")))


def nightly(say=print, ask=None, weekday=None, digest=None, backlog=None, grep=None, tomb=None):
    """One cycle. Seeds on the first ever run; otherwise extracts the delta, vets it, and on the weekly day
    emits ONE capped digest of what reached 'backlog'. Fail-soft: never raises into the nightly."""
    if backlog is None:                                        # IM8: call time, never a frozen default
        backlog = BACKLOG
    if not is_seeded():
        return {"seeded": True, "n": seed_baseline(say)}
    weekday = time.gmtime().tm_wday if weekday is None else weekday
    digest = digest or _default_digest
    try:
        new = EX.extract(ask=ask, say=say)
    except Exception as e:                                      # noqa: BLE001
        say("improve: extract raised %s: %s" % (type(e).__name__, str(e)[:160]))
        return {"error": str(e)[:160]}
    counts, ready = {}, []
    for c in new:
        v = vet(c, grep=grep, tomb=tomb)
        row = {**c, "vet": v["status"], "why": v["why"], "dup_hint": v.get("dup_hint", "")}
        _append_backlog(row, backlog)
        counts[v["status"]] = counts.get(v["status"], 0) + 1
        if v["status"] == "backlog":
            ready.append(row)
    say("improve: %d new, vetted -> %s" % (len(new), ", ".join("%s=%d" % kv for kv in sorted(counts.items())) or "none"))
    emitted = 0
    ready = rank_ready(ready)
    if ready and weekday == DIGEST_WEEKDAY:
        # A digest callback must explicitly acknowledge a successful queue write.
        # This is not evidence of receipt by the phone or by a person.
        try:
            queued = digest(ready[:DIGEST_CAP], say) is True
        except Exception as e:
            queued = False
            say("improve: digest callback failed (%s)" % type(e).__name__)
        if queued:
            emitted = min(len(ready), DIGEST_CAP)
            say("improve: weekly digest queued (%d of %d backlog-ready)" % (emitted, len(ready)))
        else:
            say("improve: weekly digest not queued; candidates remain in backlog")
    elif ready:
        say("improve: %d backlog-ready; digest holds until the weekly day" % len(ready))
    cb = circle_back(backlog=backlog)                          # read the have-Y claims back -- the circle-back
    if not cb["ok"]:
        for o in cb["escalate"]:
            say("improve: CIRCLE-BACK escalate -- have '%s' (%s) has no disposition for >=%d runs; a human must "
                "mark it verified_have / false_match / unresolved"
                % ((o.get("idea") or "?")[:70], o.get("term") or "no term", CIRCLE_BACK_RUNS))
        for u in cb["miner_defect"]:
            say("improve: CIRCLE-BACK miner-defect -- have '%s' named no killing term (re-vet; not a real gap)"
                % ((u.get("idea") or "?")[:70]))
        for s in cb["stale_recurrence"]:
            say("improve: CIRCLE-BACK stale-recurrence -- '%s' was discarded as a recurrence but no longer "
                "matches RETRACTED %s; re-vet (a real gap may have been silently dropped)"
                % ((s.get("idea") or "?")[:70], s.get("rid") or "(no id -- legacy prose verdict)"))
    for t in cb["demote_terms"]:
        say("improve: CIRCLE-BACK vocabulary -- '%s' false-matched >=%d times; demote it to a dedup stopword"
            % (t, FALSE_MATCH_STOPWORD_K))
    return {"new": len(new), "counts": counts, "ready": len(ready), "digest_emitted": emitted,
            "circle_back_ok": cb["ok"], "escalate": len(cb["escalate"]), "miner_defect": len(cb["miner_defect"]),
            "stale_recurrence": len(cb["stale_recurrence"]), "cleared": len(cb["cleared"]),
            "reconfirmed": len(cb["reconfirmed"]), "demote_terms": cb["demote_terms"]}
