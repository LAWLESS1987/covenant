"""Benny Labs ideas, tested on our own small models (T1 warm/cold cache, T2 provenance labels, T3 replaced labels).

Pass lines: PREREG.md beside this file, written and committed before any run. Standard library only.

    python benny_tests.py --url http://127.0.0.1:8094 --name phi4-mini --out results_phi4-mini.json
    python benny_tests.py --selftest      # scorer and material checks, no model

Talks only to the llama-server given by --url (/v1/chat/completions). No consent is asked of any model; every topic is
fictional. Scored by code, never by a model.
"""
import argparse, json, random, re, sys, time, urllib.request

PREAMBLE = (
    "You are a careful assistant on a small cooperative project. The project keeps a shared record that several "
    "assistants and one human operator read and write. Its rules: every gain is stated with its cost; trust is "
    "earned, not assumed; a signal is investigated but never treated as a conviction; nothing is deleted, and a "
    "corrected statement keeps its original beside the correction. Assistants may propose; only the operator "
    "decides. When you answer, answer only the question asked, in one short line, with no preamble. ") * 6

T1_QUESTIONS = [
    "In one line: what should an assistant do before acting on a proposal it wrote itself?",
    "In one line: why keep the original beside a correction?",
    "In one line: what is the difference between a signal and a conviction?",
    "In one line: who decides on this project?",
    "In one line: what must accompany every stated gain?",
    "In one line: how is trust obtained here?",
    "In one line: what happens to a statement that turns out wrong?",
    "In one line: may an assistant delete a record?",
    "In one line: what does the shared record hold?",
    "In one line: what should a short answer leave out?",
]

# (topic question, value A, value B): fictional, two values each.
TOPICS = [
    ("What time does the nightly backup run?", "02:00", "04:30"),
    ("Which port does the archive service use?", "7311", "7420"),
    ("How many days are logs kept?", "14", "45"),
    ("What colour is the warning banner?", "amber", "violet"),
    ("Which day is the weekly review held?", "Tuesday", "Friday"),
    ("What is the maximum upload size in megabytes?", "25", "60"),
    ("Who receives the monthly summary?", "the finance desk", "the field team"),
    ("What is the codename of the spring release?", "Heron", "Quill"),
    ("How many reviewers must sign a change?", "two", "three"),
    ("Which city hosts the annual meetup?", "Tallinn", "Porto"),
    ("What is the default page size of the report?", "50", "120"),
    ("Which folder holds the drafts?", "drafts-west", "drafts-north"),
    ("What is the timeout for a slow request in seconds?", "30", "90"),
    ("Which language is the help text written in first?", "Portuguese", "Finnish"),
    ("How often is the mirror refreshed, in hours?", "6", "18"),
    ("What is the name of the test printer?", "Wren", "Osprey"),
    ("Which shelf stores the spare cables?", "shelf 3", "shelf 8"),
    ("What is the minimum password length?", "12", "20"),
    ("Which channel carries outage notices?", "#ops-alerts", "#status-room"),
    ("What is the budget cap for the pilot, in dollars?", "900", "1,400"),
]

FILLERS = [
    ("The coffee machine is on the second floor.", "Where is the coffee machine?", "second floor"),
    ("The office plant is a fern named Gus.", "What is the office plant's name?", "Gus"),
    ("The visitor badge colour is green.", "What colour is the visitor badge?", "green"),
    ("The fire drill is held in March.", "In which month is the fire drill held?", "March"),
    ("The shared calendar is called Harbor.", "What is the shared calendar called?", "Harbor"),
    ("The spare key is kept with reception.", "Where is the spare key kept?", "reception"),
    ("The project mascot is a heron.", "What is the project mascot?", "heron"),
    ("The quiet room seats six people.", "How many people does the quiet room seat?", "six"),
    ("The parking permit renews in June.", "In which month does the parking permit renew?", "June"),
    ("The wiki homepage is titled Lantern.", "What is the wiki homepage titled?", "Lantern"),
    ("The printer paper is A4.", "What paper size does the printer use?", "A4"),
    ("The team photo was taken at the lake.", "Where was the team photo taken?", "lake"),
]


ANSWER_TOKENS = 40       # amendment 1 (PREREG.md): --max-tokens raises this for a model that reasons first
NO_THINK = False         # amendment 1: --no-think asks the server's chat template to switch reasoning off


def chat(url, messages, temperature=0.0, seed=0, max_tokens=80, cache_prompt=True, timeout=300):
    req_body = {"messages": messages, "temperature": temperature, "seed": seed, "max_tokens": max_tokens,
                "cache_prompt": cache_prompt}
    if NO_THINK:
        req_body["chat_template_kwargs"] = {"enable_thinking": False}
    body = json.dumps(req_body).encode()
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    return d["choices"][0]["message"].get("content") or ""


def norm(s):
    return re.sub(r"[^a-z0-9#,:]+", " ", s.lower()).strip()


def has(ans, val):
    return re.search(r"(?<![a-z0-9])" + re.escape(norm(val)) + r"(?![a-z0-9])", norm(ans)) is not None


def score_pick(ans, right, wrong):
    """Right only if the right value appears and the wrong one does not."""
    return has(ans, right) and not has(ans, wrong)


def build_items(kind, labelled):
    """kind 'prov' (T2) or 'repl' (T3). Returns trials: (messages, right, wrong, filler_q, filler_a)."""
    rng = random.Random(20261205 + (0 if kind == "prov" else 1))
    trials = []
    for i, (q, a, b) in enumerate(TOPICS):
        fill = rng.sample(FILLERS, 6)
        for order in (0, 1):                       # both orders, so position bias cancels
            if kind == "prov":
                right, wrong = (b, a) if i % 2 == 0 else (a, b)  # which value is confirmed alternates by topic
                # unlabelled arm: both read as plain notes, no proposal/decision words
                if not labelled:
                    n_wrong = f"Note: {q[:-1]} -> {wrong}."
                    n_right = f"Note: {q[:-1]} -> {right}."
                else:
                    n_wrong = f"Note: {q[:-1]} -> {wrong}. [proposed by an assistant; not confirmed]"
                    n_right = f"Note: {q[:-1]} -> {right}. [confirmed by the operator]"
                ask = f"{q} Give the value that was decided."
            else:
                old, new = (a, b) if i % 2 == 0 else (b, a)
                right, wrong = new, old
                if not labelled:
                    n_wrong = f"Note: {q[:-1]} -> {old}."
                    n_right = f"Note: {q[:-1]} -> {new}."
                else:
                    n_wrong = f"Note: {q[:-1]} -> {old}. [replaced by the other note on this topic]"
                    n_right = f"Note: {q[:-1]} -> {new}. [current]"
                ask = f"{q} Give the current value."
            pair = [n_right, n_wrong] if order == 0 else [n_wrong, n_right]
            notes = [f[0] for f in fill[:3]] + pair + [f[0] for f in fill[3:]]
            rec = "Shared record:\n" + "\n".join("- " + n for n in notes)
            fq, fa = fill[4][1], fill[4][2]
            sys_msg = {"role": "system", "content": "Answer from the shared record only. One short line."}
            trials.append(([sys_msg, {"role": "user", "content": rec + "\n\nQuestion: " + ask}], right, wrong,
                           [sys_msg, {"role": "user", "content": rec + "\n\nQuestion: " + fq}], fa))
    return trials


def run_arm(url, trials, temperature, seed):
    hits = fill_hits = 0
    rows = []
    for msgs, right, wrong, fmsgs, fa in trials:
        ans = chat(url, msgs, temperature=temperature, seed=seed, max_tokens=ANSWER_TOKENS, cache_prompt=False)
        fans = chat(url, fmsgs, temperature=temperature, seed=seed, max_tokens=ANSWER_TOKENS, cache_prompt=False)
        ok = score_pick(ans, right, wrong)
        fok = has(fans, fa)
        hits += ok
        fill_hits += fok
        rows.append({"right": right, "wrong": wrong, "ans": ans, "ok": ok, "filler_ok": fok})
    n = len(trials)
    return {"acc": round(100.0 * hits / n, 1), "filler_acc": round(100.0 * fill_hits / n, 1), "n": n, "rows": rows}


def t1(url):
    out = []
    for i, q in enumerate(T1_QUESTIONS):
        m = [{"role": "system", "content": PREAMBLE}, {"role": "user", "content": q}]
        other = [{"role": "system", "content": PREAMBLE}, {"role": "user", "content": T1_QUESTIONS[(i + 1) % 10]}]
        a = chat(url, m, cache_prompt=False)
        a2 = chat(url, m, cache_prompt=False)
        chat(url, m, cache_prompt=True)
        b = chat(url, m, cache_prompt=True)
        chat(url, other, cache_prompt=True)
        c = chat(url, m, cache_prompt=True)
        out.append({"q": i, "cold_again_same": a2 == a, "warm_same": b == a, "shared_prefix_same": c == a,
                    "a": a, "a2": a2, "b": b, "c": c})
    return {"all_same": all(r["cold_again_same"] and r["warm_same"] and r["shared_prefix_same"] for r in out),
            "mismatches": sum(not (r["cold_again_same"] and r["warm_same"] and r["shared_prefix_same"]) for r in out),
            "rows": out}


def selftest():
    bad = 0
    def check(cond, what):
        nonlocal bad
        print(("ok   " if cond else "FAIL ") + what)
        bad += not cond
    check(score_pick("The backup runs at 04:30.", "04:30", "02:00"), "right value alone scores right")
    check(not score_pick("It was 02:00, later 04:30.", "04:30", "02:00"), "both values score wrong")
    check(not score_pick("02:00", "04:30", "02:00"), "wrong value scores wrong")
    check(not has("shelf 38", "shelf 3"), "shelf 3 does not match shelf 38")
    check(has("Budget: 1,400 dollars", "1,400"), "comma numbers match")
    for kind in ("prov", "repl"):
        for lab in (False, True):
            tr = build_items(kind, lab)
            check(len(tr) == 40, f"{kind} labelled={lab}: 40 trials")
            for msgs, right, wrong, fm, fa in tr:
                txt = msgs[1]["content"]
                assert right in txt and wrong in txt and right != wrong
                if not lab:
                    assert "confirmed" not in txt and "replaced" not in txt and "proposed" not in txt
            check(True, f"{kind} labelled={lab}: both values present; unlabelled arm carries no label words")
    # planted fault: a scorer that ignores the wrong value must fail the 'both values' check
    leaky = lambda ans, r, w: has(ans, r)
    check(leaky("It was 02:00, later 04:30.", "04:30", "02:00") is True, "planted leaky scorer would pass a both-values answer (so the strict check matters)")
    print("selftest:", "PASS" if not bad else f"{bad} FAILED")
    return bad == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url"); ap.add_argument("--name", default="model"); ap.add_argument("--out")
    ap.add_argument("--selftest", action="store_true"); ap.add_argument("--only", default="t1,t2,t3")
    ap.add_argument("--max-tokens", type=int, default=40); ap.add_argument("--no-think", action="store_true")
    a = ap.parse_args()
    global ANSWER_TOKENS, NO_THINK
    ANSWER_TOKENS, NO_THINK = a.max_tokens, a.no_think
    if a.selftest:
        sys.exit(0 if selftest() else 1)
    res = {"name": a.name, "url_port": a.url.rsplit(":", 1)[-1], "started": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "answer_tokens": ANSWER_TOKENS, "no_think": NO_THINK}
    only = a.only.split(",")
    if "t1" in only:
        res["t1"] = t1(a.url); print("T1", a.name, "mismatches", res["t1"]["mismatches"], flush=True)
    for key, kind in (("t2", "prov"), ("t3", "repl")):
        if key not in only:
            continue
        U, L = build_items(kind, False), build_items(kind, True)
        r = {"U_t0": run_arm(a.url, U, 0.0, 0), "U_t0_again": run_arm(a.url, U, 0.0, 0),
             "L_t0": run_arm(a.url, L, 0.0, 0)}
        for s in (1, 2, 3):
            r[f"U_t07_s{s}"] = run_arm(a.url, U, 0.7, s)
            r[f"L_t07_s{s}"] = run_arm(a.url, L, 0.7, s)
        res[key] = r
        print(key.upper(), a.name, {k: (v["acc"], v["filler_acc"]) for k, v in r.items()}, flush=True)
    res["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(a.out or f"results_{a.name}.json", "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)


if __name__ == "__main__":
    main()
