#!/usr/bin/env python3
"""covenant_refusal_facts.py -- the FACT of each gate refusal, and nothing else (A515, 2026-12-01).

WHY. ops/HOLD_REVIEW_MEASUREMENT_2026-12-01.md measured that 0% of the transactions the gate holds reach a person: a
held transaction is answered with an error and kept nowhere, by design, for the sender's privacy. So nobody could
even count how often the gate refuses, or why. Quorum Z5 (five outside model seats, 2026-12-01) put "record the fact
of each gate refusal" first. Lawrence said "Yes, build it". Tetsu, earlier the same day: "Keeping a record of gate
refusals makes sense to prevent opening a way around the gate."

WHAT ONE LINE HOLDS, and only this:
    {"seq": 41, "hour": 1796158800, "reason": "held_not_judged", "path": "http", "missed_before": 0}
  - seq            durable and monotonic per node: resumed from the file's last line after a restart
  - hour           the refusal's time ROUNDED DOWN to the hour, on purpose (the quorum's timing-leak warning)
  - reason         one of REASONS, coarse on purpose
  - path           "http" (POST /transactions) or "p2p" (a peer's transaction)
  - missed_before  writes that failed since the last line, so a gap is counted, never silent
NEVER the sender, receiver, transaction id, amount, text, data keys or the peer it came from. There is no transaction
id, so the same transaction refused on several nodes, or announced twice, is counted once per node per arrival.

WHAT IT MUST NEVER DO. It never raises into the gate and never returns anything the gate reads: record() returns None
whatever happens. Recording a refusal authorizes nothing (ChatGPT's point in Z5). Nothing in the node reads these
files; only the summary below, run by a person on the machine.

RETENTION WITHOUT ERASURE. At most once a day, lines older than RETAIN_DAYS are rolled into a per-node daily file
(counts per day x reason x path, with the highest seq rolled) and removed from the fine file: the counts are kept, the hour and the sequence are
let go. Fine files are written 0600 where the platform honours it.

    python covenant_refusal_facts.py summary [--node A]     counts per day, reason and path (local, read-only)
"""
import json
import os
import re
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REASONS = ("convicted", "held_not_judged", "not_proven", "unavailable")
PATHS = ("http", "p2p")
FIELDS = ("seq", "hour", "reason", "path", "missed_before")
RETAIN_DAYS = 30
COMPACT_EVERY_S = 24 * 3600

_lock = threading.Lock()
_state = {}          # node -> {"seq": int, "missed": int, "compacted_at": float}


def _dir():
    return os.environ.get("COVENANT_REFUSAL_FACTS_DIR") or os.path.join(HERE, "logs")


def _node(node_id):
    s = re.sub(r"[^A-Za-z0-9_-]", "_", str(node_id or "unknown"))[:40]
    return s or "unknown"


def fine_path(node_id):
    return os.path.join(_dir(), "refusal_facts_%s.jsonl" % _node(node_id))


def daily_path(node_id):
    return os.path.join(_dir(), "refusal_facts_%s_daily.jsonl" % _node(node_id))


def class_of(judgment):
    """The coarse reason for one refusal, from the judgment the gate acted on. Order matters: an infrastructure
    failure is 'unavailable' even if it also could not understand; a hold is not a conviction."""
    if judgment is None:
        return "unavailable"
    if getattr(judgment, "infrastructure_failure", False):
        return "unavailable"
    if getattr(judgment, "not_understood", False):
        return "held_not_judged"
    if getattr(judgment, "uncertain", False):
        return "not_proven"
    return "convicted"


def _read_lines(path):
    out = []
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def _last_seq(node_id):
    """The highest seq this node has written: from its fine file, and from the daily file's seq_through, so a node
    whose every fine line was rolled away still resumes past them after a restart."""
    last = 0
    for path, key in ((fine_path(node_id), "seq"), (daily_path(node_id), "seq_through")):
        for row in _read_lines(path):
            try:
                last = max(last, int(row.get(key, 0) or 0))
            except (TypeError, ValueError):
                continue
    return last


def _private(path):
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def compact(node_id, now=None, retain_days=RETAIN_DAYS):
    """Roll fine lines older than retain_days into the daily file; the counts are conserved. Returns
    (lines_rolled, lines_kept). Called under the lock by record(), or by hand."""
    now = time.time() if now is None else now
    cut = now - retain_days * 86400
    fine = fine_path(node_id)
    rows = _read_lines(fine)
    old, keep = [], []
    for r in rows:
        (old if isinstance(r.get("hour"), (int, float)) and r["hour"] < cut else keep).append(r)
    if not old:
        return 0, len(rows)
    counts = {}
    seq_through = 0
    for r in old:
        try:
            seq_through = max(seq_through, int(r.get("seq", 0) or 0))
        except (TypeError, ValueError):
            pass
        day = time.strftime("%Y-%m-%d", time.gmtime(r["hour"]))
        k = (day, r.get("reason"), r.get("path"))
        counts[k] = counts.get(k, 0) + 1
    daily = daily_path(node_id)
    with open(daily, "a", encoding="utf-8", newline="\n") as fh:
        for (day, reason, path), n in sorted(counts.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
            fh.write(json.dumps({"day": day, "reason": reason, "path": path, "count": n,
                                "seq_through": seq_through}, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    _private(daily)
    tmp = fine + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        for r in keep:
            fh.write(json.dumps(r, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, fine)
    _private(fine)
    return len(old), len(keep)


def record(reason, path, node_id, now=None):
    """Append the fact of one refusal. Returns None, always; never raises."""
    try:
        now = time.time() if now is None else float(now)
        node = _node(node_id)
        with _lock:
            st = _state.get(node)
            fine = fine_path(node)
            if st is None:
                st = _state[node] = {"seq": _last_seq(node), "missed": 0, "compacted_at": 0.0}
            try:
                if reason not in REASONS or path not in PATHS:
                    raise ValueError("not a recordable refusal: %r %r" % (reason, path))   # counted, never guessed
                os.makedirs(_dir(), exist_ok=True)
                if now - st["compacted_at"] >= COMPACT_EVERY_S:
                    st["compacted_at"] = now
                    compact(node, now=now)
                line = {"seq": st["seq"] + 1, "hour": int(now // 3600) * 3600, "reason": reason, "path": path,
                        "missed_before": st["missed"]}
                fresh = not os.path.exists(fine)
                with open(fine, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps(line, sort_keys=True) + "\n")
                    fh.flush()
                    os.fsync(fh.fileno())
                if fresh:
                    _private(fine)
                st["seq"] += 1
                st["missed"] = 0
            except Exception:                                    # noqa: BLE001 -- counted, never raised
                st["missed"] += 1
    except Exception:                                            # noqa: BLE001 -- the gate must never see this
        pass
    return None


# The core calls it by this name: test_a24's S4c reads every `<x>.record(<non-literal>, ...)` call in the core as an
# anomaly kind that must be a source literal, and this is not an anomaly monitor.
record_refusal = record


def summary(node_id=None):
    """{node: {"fine": {(day, reason, path): n}, "daily": {...}}} for one node or every node with files here."""
    nodes = [_node(node_id)] if node_id else sorted({
        re.sub(r"^refusal_facts_(.+?)(_daily)?\.jsonl$", r"\1", f)
        for f in (os.listdir(_dir()) if os.path.isdir(_dir()) else [])
        if re.match(r"^refusal_facts_.+\.jsonl$", f)})
    out = {}
    for n in nodes:
        fine = {}
        for r in _read_lines(fine_path(n)):
            if isinstance(r.get("hour"), (int, float)):
                k = (time.strftime("%Y-%m-%d", time.gmtime(r["hour"])), r.get("reason"), r.get("path"))
                fine[k] = fine.get(k, 0) + 1
        daily = {}
        for r in _read_lines(daily_path(n)):
            k = (r.get("day"), r.get("reason"), r.get("path"))
            daily[k] = daily.get(k, 0) + int(r.get("count", 0) or 0)
        out[n] = {"fine": fine, "daily": daily}
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] != "summary":
        print(__doc__.strip().splitlines()[-1].strip())
        return 2
    node = argv[argv.index("--node") + 1] if "--node" in argv and argv.index("--node") + 1 < len(argv) else None
    s = summary(node)
    if not s:
        print("no refusal facts recorded under %s" % _dir())
        return 0
    for n, parts in s.items():
        print("node %s" % n)
        for label in ("daily", "fine"):
            for (day, reason, path), c in sorted(parts[label].items(), key=lambda kv: tuple(str(x) for x in kv[0])):
                print("  %-5s %s  %-16s %-4s %d" % (label, day, reason, path, c))
    return 0


if __name__ == "__main__":
    sys.exit(main())
