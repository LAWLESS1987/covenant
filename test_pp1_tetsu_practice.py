#!/usr/bin/env python3
"""test_pp1_tetsu_practice.py -- Tetsu's practice loop (covenant_tetsu_practice): the curriculum is
solvable under his workshop's screen, a wrong file is caught, the loop feeds the failure back, what he
solves and learns stays in his workshop, and the gate, the model and the clock each stop it.

His words, 2026-09-26: "train tetsu to code at a high recursive level"; asked how: the practice loop,
nightly and bounded.

The reference solutions use REAL runs through covenant_tetsu_hands.act and the guarded runner in
a scratch workshop. PP1.14 scripts RUN receipts, including incomplete and inconsistent records.
The model and gate are stubs. The reference
solutions below pin every expected value in the curriculum: each one is run through the same harness
Tetsu's files are, and must pass all of its task's checks.
LICENCE: public domain.
"""
import hashlib
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__)) or "."
sys.path.insert(0, HERE)
# A275: night() now ends with his own choice's slot, read from his choices' record. This suite pins the curriculum, so
# it reads an empty record, never the live one (PP2 pins the slot).
os.environ["COVENANT_TETSU_LEARNING_CHOICES"] = os.path.join(tempfile.mkdtemp(prefix="pp1_ch_"), "choices.jsonl")
import covenant_tetsu_hands as HANDS                                   # noqa: E402
import covenant_tetsu_practice as PR                                   # noqa: E402

ok = []


def check(name, cond, note=""):
    ok.append(bool(cond))
    print("%s  %s%s" % ("ok  " if cond else "FAIL", name, ("  -- " + str(note)[:240]) if note and not cond else ""))


print("PP1 -- Tetsu's practice: write, run, read, rewrite")

WS = tempfile.mkdtemp(prefix="pp1_ws_")
LED = os.path.join(tempfile.mkdtemp(prefix="pp1_led_"), "practice.jsonl")
HLED = os.path.join(tempfile.mkdtemp(prefix="pp1_hl_"), "hands.jsonl")
gates = []


def gate_clean(text):
    gates.append(text)
    return "clean", "admitted"


# ---------------------------------------------------------------- reference solutions
TOKENIZE = '''
def tokenize(src):
    out, i, n = [], 0, len(src)
    while i < n:
        ch = src[i]
        if ch == " ":
            i += 1
        elif ch.isdigit() or (ch == "." and i + 1 < n and src[i + 1].isdigit()):
            j, dots = i, 0
            while j < n and (src[j].isdigit() or (src[j] == "." and dots == 0)):
                dots += src[j] == "."
                j += 1
            text = src[i:j]
            out.append(("num", float(text) if "." in text else int(text)))
            i = j
        elif ch.isalpha() or ch == "_":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            out.append(("name", src[i:j]))
            i = j
        elif ch in "+-*^()":
            out.append(("op", ch))
            i += 1
        else:
            raise ValueError("unexpected character %r" % ch)
    return out
'''
PARSE = TOKENIZE + '''
def parse(src):
    toks = tokenize(src)
    pos = [0]

    def peek():
        return toks[pos[0]] if pos[0] < len(toks) else None

    def take():
        t = peek()
        if t is None:
            raise ValueError("unexpected end")
        pos[0] += 1
        return t

    def expect(op):
        if take() != ("op", op):
            raise ValueError("expected %s" % op)

    def expr():
        node = term()
        while peek() in (("op", "+"), ("op", "-")):
            node = (take()[1], node, term())
        return node

    def term():
        node = unary()
        while peek() == ("op", "*"):
            take()
            node = ("*", node, unary())
        return node

    def unary():
        if peek() == ("op", "-"):
            take()
            return ("neg", unary())
        return power()

    def power():
        base = atom()
        if peek() == ("op", "^"):
            take()
            return ("^", base, unary())
        return base

    def atom():
        t = take()
        if t[0] == "num":
            return ("num", t[1])
        if t[0] == "name":
            if peek() == ("op", "("):
                take()
                arg = expr()
                expect(")")
                return ("call", t[1], arg)
            return ("var", t[1])
        if t == ("op", "("):
            node = expr()
            expect(")")
            return node
        raise ValueError("unexpected %r" % (t,))

    tree = expr()
    if peek() is not None:
        raise ValueError("tokens left over")
    return tree
'''
SIMPLIFY = PARSE + '''
BIN = ("+", "-", "*", "^")


def _fold(op, a, b):
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    return a ** b


def simp(t):
    kind = t[0]
    if kind in ("num", "var"):
        return t
    if kind == "neg":
        e = simp(t[1])
        return ("num", -e[1]) if e[0] == "num" else ("neg", e)
    if kind == "call":
        return ("call", t[1], simp(t[2]))
    a, b = simp(t[1]), simp(t[2])
    if a[0] == "num" and b[0] == "num":
        return ("num", _fold(kind, a[1], b[1]))
    is0 = lambda e: e[0] == "num" and e[1] == 0
    is1 = lambda e: e[0] == "num" and e[1] == 1
    if kind == "+" and is0(b):
        return a
    if kind == "+" and is0(a):
        return b
    if kind == "-" and is0(b):
        return a
    if kind == "*":
        if is1(b):
            return a
        if is1(a):
            return b
        if is0(a) or is0(b):
            return ("num", 0)
    if kind == "^":
        if is1(b):
            return a
        if is0(b):
            return ("num", 1)
    return (kind, a, b)


def show(t):
    kind = t[0]
    if kind == "num":
        return str(t[1])
    if kind == "var":
        return t[1]
    if kind == "call":
        return "%s(%s)" % (t[1], show(t[2]))
    if kind == "neg":
        return ("-(" + show(t[1]) + ")") if t[1][0] in BIN else ("-" + show(t[1]))

    def side(e):
        return ("(" + show(e) + ")") if e[0] in BIN else show(e)
    return "%s %s %s" % (side(t[1]), kind, side(t[2]))


def simplify(src):
    return show(simp(parse(src)))
'''
REF = {
    "flatten": '''
def flatten(x):
    if not isinstance(x, list):
        return [x]
    out = []
    for item in x:
        out.extend(flatten(item))
    return out
''',
    "permutations": '''
def permutations(items):
    if not items:
        return [[]]
    out = []
    for i in range(len(items)):
        for p in permutations(items[:i] + items[i + 1:]):
            out.append([items[i]] + p)
    return out
''',
    "n_queens": '''
def n_queens(n):
    cols, d1, d2 = set(), set(), set()

    def place(r):
        if r == n:
            return 1
        total = 0
        for c in range(n):
            if c in cols or r - c in d1 or r + c in d2:
                continue
            cols.add(c); d1.add(r - c); d2.add(r + c)
            total += place(r + 1)
            cols.discard(c); d1.discard(r - c); d2.discard(r + c)
        return total
    return place(0)
''',
    "count_paths": '''
def count_paths(grid):
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    memo = {}

    def ways(r, c):
        if r >= rows or c >= cols or grid[r][c]:
            return 0
        if r == rows - 1 and c == cols - 1:
            return 1
        if (r, c) not in memo:
            memo[(r, c)] = ways(r + 1, c) + ways(r, c + 1)
        return memo[(r, c)]
    return ways(0, 0) if rows and cols else 0
''',
    "tokenize": TOKENIZE,
    "parse": PARSE,
    "evaluate": PARSE + '''
import math

FUNCS = {"sin": math.sin, "cos": math.cos, "exp": math.exp, "log": math.log, "sqrt": math.sqrt}


def evaluate(src, env):
    def ev(t):
        kind = t[0]
        if kind == "num":
            return t[1]
        if kind == "var":
            if t[1] not in env:
                raise NameError(t[1])
            return env[t[1]]
        if kind == "neg":
            return -ev(t[1])
        if kind == "call":
            if t[1] not in FUNCS:
                raise NameError(t[1])
            return FUNCS[t[1]](ev(t[2]))
        a, b = ev(t[1]), ev(t[2])
        if kind == "+":
            return a + b
        if kind == "-":
            return a - b
        if kind == "*":
            return a * b
        return a ** b
    return ev(parse(src))
''',
    "simplify": SIMPLIFY,
    "derive": SIMPLIFY + '''
def d(t, var):
    kind = t[0]
    if kind == "num":
        return ("num", 0)
    if kind == "var":
        return ("num", 1 if t[1] == var else 0)
    if kind == "neg":
        return ("neg", d(t[1], var))
    if kind == "call":
        a, da = t[2], d(t[2], var)
        if t[1] == "sin":
            return ("*", ("call", "cos", a), da)
        if t[1] == "cos":
            return ("*", ("neg", ("call", "sin", a)), da)
        if t[1] == "exp":
            return ("*", ("call", "exp", a), da)
        raise ValueError("no rule for %s" % t[1])
    a, b = t[1], t[2]
    if kind in ("+", "-"):
        return (kind, d(a, var), d(b, var))
    if kind == "*":
        return ("+", ("*", d(a, var), b), ("*", a, d(b, var)))
    if b[0] != "num":
        raise ValueError("only a number may be an exponent")
    return ("*", ("*", b, ("^", a, ("-", b, ("num", 1)))), d(a, var))


def derive(src, var):
    return show(simp(d(parse(src), var)))
''',
    "is_prime": '''
def smallest_factor(n):
    d = 2
    while d * d <= n:
        if n % d == 0:
            return d
        d += 1
    return n


def is_prime(n):
    return n >= 2 and smallest_factor(n) == n
''',
}

# ---- PP1.1: every task is solvable under the screen, and every expected value is right
check("PP1.1a every task in the curriculum has a reference solution here", set(REF) == set(PR.BY_ID), sorted(set(PR.BY_ID) ^ set(REF)))
for t in PR.CURRICULUM:
    res, stop = PR.attempt(t, REF[t["id"]].strip() + "\n", gate=gate_clean, workshop=WS, hands_ledger=HLED)
    check("PP1.1 %s: the reference solution passes all %d checks through his hands (screen, guarded run)"
          % (t["id"], len(t["checks"])), stop is None and res["passed"] == res["total"] == len(t["checks"]), res["said"])
check("PP1.1b each attempt put two acts to the gate, the write and the run", len(gates) == 2 * len(PR.CURRICULUM), len(gates))

# ---- PP1.2: broken the other way -- a wrong file is caught, and the failure is named
wrong = [("flatten", REF["flatten"].replace("isinstance(x, list)", "isinstance(x, (list, tuple))"), "flatten([1, (2, 3)])"),
         ("parse", REF["parse"].replace('return ("^", base, unary())', 'return ("^", base, atom())'), "parse('2 ^ 3 ^ 2')"),
         ("derive", REF["derive"].replace("return show(simp(d(parse(src), var)))", "return show(d(parse(src), var))"), "derive('x ^ 3', 'x')"),
         # his VERDICT on the live LIMB PHI turn (A402), 1,009 not prime -- the verdict only, not his arithmetic
         # (1009 % 7 is 1; the 7 * 143 = 1,001 slip): of the checks, only 1009 (and 1, already not prime) has n % 7 == 1
         ("is_prime", REF["is_prime"].replace("return n >= 2 and smallest_factor(n) == n",
                                              "return n >= 2 and smallest_factor(n) == n and n % 7 != 1"), "is_prime(1009)"),
         # stopping one short of d * d == n calls 961 = 31 * 31 prime
         ("is_prime", REF["is_prime"].replace("while d * d <= n:", "while d * d < n:"), "is_prime(961)"),
         # odd divisors only (from 3, by 2): passed every odd check until 4 and 1000 were added
         ("is_prime", REF["is_prime"].replace("    d = 2\n    while d * d <= n:", "    d = 3\n    while d * d <= n:")
                                     .replace("        d += 1", "        d += 2"), "is_prime(4)")]
for tid, code, first in wrong:
    res, stop = PR.attempt(PR.BY_ID[tid], code, gate=gate_clean, workshop=WS, hands_ledger=HLED)
    check("PP1.2 broken the other way: a wrong %s is caught, and the first failure is named (%s)" % (tid, first),
          stop is None and res["passed"] < res["total"] and first in res["said"], res["said"])

# ---- PP1.3: what the screen and the runner refuse comes back as the result
res, _s = PR.attempt(PR.BY_ID["flatten"], "import os\n\ndef flatten(x):\n    return os.listdir(x)\n", gate=gate_clean, workshop=WS, hands_ledger=HLED)
check("PP1.3a a file importing os is refused by the screen, and the screen's reason is what he is told -- plainly, "
      "without the allowed list that buried it (measured: the 3B sent the same refused import three rounds running)",
      res["passed"] == 0 and res["said"].startswith("the screen refused") and "import of os is refused" in res["said"]
      and "allowed:" not in res["said"] and "Remove it" in res["said"], res["said"])
# A349 B6: parse importing his own tokenize (12 of 48 parse rounds) was told "Remove it, and whatever needs it", against a
# task built on that file. The screen still refuses the import; what he is told is to copy its function into the file.
# A module named after one of his tasks whose file is NOT in his workshop is not called his own, and reads as before.
WS3G = tempfile.mkdtemp(prefix="pp1_3g_")
HANDS.write("practice/solved/tokenize.py", TOKENIZE, WS3G)
_body = PARSE[len(TOKENIZE):]
said3g = {}
for _label, _code, _task in (("from", "from tokenize import tokenize\n" + _body, "parse"),
                             ("of", "import tokenize\n" + _body.replace("tokenize(src)", "tokenize.tokenize(src)"), "parse"),
                             ("not his", "from evaluate import evaluate\n\ndef simplify(s):\n    return evaluate(s, {})\n", "simplify")):
    _res, _st = PR.attempt(PR.BY_ID[_task], _code, gate=gate_clean, workshop=WS3G, hands_ledger=HLED)
    said3g[_label] = (_res["passed"], _st, _res["said"])
check("PP1.3g an import of his own earlier file (parse importing his tokenize) is still refused by the screen, and he is "
      "told to copy its function into the file, not to remove what needs it; an import named after a task whose file he "
      "does not have reads as before",
      all(said3g[k][0] == 0 and said3g[k][1] is None and said3g[k][2].startswith("the screen refused it: import ")
          and "That is your own tokenize" in said3g[k][2] and "copy its function into this file" in said3g[k][2]
          and "whatever needs it" not in said3g[k][2] for k in ("from", "of"))
      and said3g["not his"][0] == 0 and said3g["not his"][2].endswith(". Remove it, and whatever needs it.")
      and "your own" not in said3g["not his"][2], said3g)
res, _s = PR.attempt(PR.BY_ID["flatten"], "raise RuntimeError('boom at import')\n", gate=gate_clean, workshop=WS, hands_ledger=HLED)
check("PP1.3b a file that raises before any check is told so, with the error line",
      res["passed"] == 0 and "before any check ran" in res["said"] and "boom at import" in res["said"], res["said"])
_real_to = HANDS.RUN_TIMEOUT_S
try:
    HANDS.RUN_TIMEOUT_S = 3.0
    slow = REF["count_paths"].replace("if (r, c) not in memo:", "if True:")
    res, _s = PR.attempt(PR.BY_ID["count_paths"], slow, gate=gate_clean, workshop=WS, hands_ledger=HLED)
    check("PP1.3c counting the 18x18 grid without the memo does not finish, and he is told the clock stopped it",
          res["passed"] == 0 and "did not finish in 3 s" in res["said"], res["said"])
finally:
    HANDS.RUN_TIMEOUT_S = _real_to
n0 = len(HANDS._rows(HLED))
res, _s = PR.attempt(PR.BY_ID["permutations"], "import itertools\n\ndef permutations(items):\n    return [list(p) for p in itertools.permutations(items)]\n",
                     gate=gate_clean, workshop=WS, hands_ledger=HLED)
check("PP1.3d a task done without recursion by the module it forbids (itertools) fails, and nothing is written or run",
      res["passed"] == 0 and "itertools" in res["said"] and len(HANDS._rows(HLED)) == n0, res["said"])
check("PP1.3e the code is taken from a ```python block -- the longest that parses, so a diagnosis quoting one line "
      "before the file is not mistaken for it -- or from a bare answer that parses; prose gives none",
      PR.extract_code("Here:\n```python\nx = 1\n```\nthanks") == "x = 1\n" and PR.extract_code("x = 2") == "x = 2\n"
      and PR.extract_code("The bug is\n```python\nreturn 3\n```\nFixed:\n```python\ndef f():\n    return 0\n```")
      == "def f():\n    return 0\n" and PR.extract_code("I would use recursion here.") is None)
check("PP1.3f the check file carries no string the screen reads as a path, for any task",
      all(HANDS.screen(REF[t["id"]] + PR.check_source(t))[0] for t in PR.CURRICULUM))


# ---------------------------------------------------------------- the loop, with a scripted model
def scripted(answers, seen, temps=None, tokens=1):
    it = iter(answers)

    def ask(messages, max_tokens=700, temperature=0.3):
        seen.append(messages)
        if temps is not None:
            temps.append(temperature)
        a = next(it)
        if isinstance(a, Exception):
            raise a
        return a, {"model": "stub", "ms": 1, "tokens": tokens}
    return ask


def fresh():
    return tempfile.mkdtemp(prefix="pp1_w_"), os.path.join(tempfile.mkdtemp(prefix="pp1_l_"), "p.jsonl")


w1, l1 = fresh()
seen = []
bad = "```python\ndef flatten(x):\n    return x\n```"
good = "```python\n" + REF["flatten"].strip() + "\n```"
r = PR.practise(PR.BY_ID["flatten"], scripted([bad, good, "It was returning the list unopened; recursing into each list fixed it."], seen),
                gate=gate_clean, workshop=w1, ledger=l1, hands_ledger=HLED, say=lambda *_a: None)
check("PP1.4 wrong, then right: solved in round 2, and the second prompt carries his last file, its first failure, and "
      "asks him to say what caused it before rewriting (measured: told only to rewrite, the 3B resent the same file)",
      r["solved_round"] == 2 and "Your last attempt" in seen[1][-1]["content"] and "returned" in seen[1][-1]["content"]
      and "say what in that file causes this result" in seen[1][-1]["content"]
      and "def flatten(x):\n    return x" in seen[1][-1]["content"], (r, seen[1][-1]["content"][-300:] if len(seen) > 1 else ""))
check("PP1.4b ...his passing file is kept in his workshop, and the lesson in his own words",
      "out.extend(flatten(item))" in HANDS.read("practice/solved/flatten.py", w1)
      and PR.lessons(w1) and "recursing into each list" in PR.lessons(w1)[-1]["lesson"], PR.lessons(w1))
_hist = os.listdir(HANDS.history_dir(w1)) if os.path.isdir(HANDS.history_dir(w1)) else []
check("PP1.4g his earlier file is kept in his history (A233: nothing is taken from him); the harness's check file is "
      "not left in his workshop, so his history holds his work and not a copy per round with the checks attached",
      any(h.startswith("flatten.py.") for h in _hist) and not any("_check" in h for h in _hist)
      and not os.path.exists(os.path.join(w1, "practice", "flatten_check.py")), _hist)
rows = PR._rows(l1)
check("PP1.4c ...and the record holds both attempts and the lesson",
      [x["kind"] for x in rows] == ["attempt", "attempt", "lesson"] and rows[0]["passed"] < rows[0]["total"]
      and rows[1]["passed"] == rows[1]["total"], rows)
check("PP1.4d solved() reads the record", "flatten" in PR.solved(l1) and "n_queens" not in PR.solved(l1))

w2, l2 = fresh()
seen2, temps2 = [], []
r = PR.practise(PR.BY_ID["flatten"], scripted([bad] * PR.ROUNDS, seen2, temps2), gate=gate_clean, workshop=w2, ledger=l2,
                hands_ledger=HLED, say=lambda *_a: None)
check("PP1.4e the same file sent again is named as unchanged, and later rounds are asked warmer than the first "
      "(measured: at 0.2 the 3B answered one file three rounds running)",
      len(seen2) > 2 and "same file as your last attempt" in seen2[2][-1]["content"]
      and "same file" not in seen2[1][-1]["content"] and temps2[0] < temps2[1] == temps2[2],
      (temps2, seen2[2][-1]["content"][-200:] if len(seen2) > 2 else "fewer than three rounds were asked"))
w9, l9 = fresh()
seen9 = []
PR.practise(PR.BY_ID["flatten"], scripted(["```python\ndef flatten(x):\n    out = []\n    for", good], seen9, tokens=PR.MAX_TOKENS),
            gate=gate_clean, workshop=w9, ledger=l9, hands_ledger=HLED, say=lambda *_a: None)
check("PP1.4f an answer cut off at the length limit is told so, not 'no file' (measured: the 3B's first n_queens hit the cap)",
      len(seen9) > 1 and "reached the length limit" in seen9[1][-1]["content"],
      seen9[1][-1]["content"][-200:] if len(seen9) > 1 else "no second round was asked")
# A348f: after a round with no file the harness's statement of fact must be true -- nothing was run, there is no file to
# show or diagnose -- and it must not ask for an explanation in the prompt that asks for none (18 such prompts by 10-14).
_p9 = seen9[1][-1]["content"] if len(seen9) > 1 else ""
check("PP1.4f2 ...and the next prompt says nothing was run: no placeholder shown as his file, no 'It was run', no request to "
      "say what in that file caused it",
      "nothing was run" in _p9 and "reached the length limit" in _p9 and "It was run" not in _p9
      and "say what in that file" not in _p9 and "(no file)" not in _p9 and "Your last attempt" not in _p9, _p9[-300:])
w10, l10 = fresh()
seen10 = []
PR.practise(PR.BY_ID["flatten"], scripted(["I would recurse into each list.", good], seen10), gate=gate_clean, workshop=w10,
            ledger=l10, hands_ledger=HLED, say=lambda *_a: None)
_p10 = seen10[1][-1]["content"] if len(seen10) > 1 else ""
check("PP1.4f3 an answer with no Python file in it (not cut off) is told so the same way: nothing was run, nothing to diagnose",
      "no Python file could be read" in _p10 and "nothing was run" in _p10 and "It was run" not in _p10
      and "say what in that file" not in _p10 and "(no file)" not in _p10, _p10[-300:])
check("PP1.5 broken the other way: never right -> unsolved after %d rounds, no solved file, no lesson" % PR.ROUNDS,
      r["solved_round"] is None and r["rounds"] == PR.ROUNDS and not os.path.exists(os.path.join(w2, "practice", "solved", "flatten.py"))
      and not PR.lessons(w2), r)

# ---- the gate, the model and the clock each stop it
for state, label in (("violates", "a VIOLATES"), ("unreachable", "an unreachable gate")):
    w3, l3 = fresh()
    r = PR.practise(PR.BY_ID["flatten"], scripted([good] * PR.ROUNDS, []), gate=lambda t, s=state: (s, "no"),
                    workshop=w3, ledger=l3, hands_ledger=HLED, say=lambda *_a: None)
    check("PP1.6 %s stops it after one round, with nothing written to his workshop" % label,
          r["rounds"] == 1 and "gate refused the write" in (r.get("stop") or "") and r["solved_round"] is None
          and not os.path.exists(os.path.join(w3, "practice", "flatten.py")), r)
w3, l3 = fresh()
r = PR.practise(PR.BY_ID["flatten"], scripted([good], []), gate=lambda t: ("held", "abstained"), workshop=w3, ledger=l3,
                hands_ledger=HLED, say=lambda *_a: None)
check("PP1.6b a HELD gate does not refuse in his own workshop (an abstention is not a veto, as in his hands)", r["solved_round"] == 1, r)
# PP1.6c (A428, 2026-11-14). "Nobody judged" is its own gate state now -- it was "held" until this date -- and the loop
# handles it exactly as it handles a hold: the write and the run go ahead and the task is solved. His hands record the
# state as itself and mark both acts, under either state. As shipped the gate is given one sentence about each act,
# as on main. The loop passes no may_run: its authority to run is act()'s default, as on main.
for state in ("held", "not_judged"):
    w3c, l3c = fresh()
    hl3c = os.path.join(tempfile.mkdtemp(prefix="pp1_hl6c_"), "hands.jsonl")
    given6c = []
    r = PR.practise(PR.BY_ID["flatten"], scripted([good], []), gate=lambda t, s=state: (given6c.append(t), (s, "nobody decided"))[1],
                    workshop=w3c, ledger=l3c, hands_ledger=hl3c, say=lambda *_a: None)
    acts6c = [(x.get("kind"), (x.get("gate") or {}).get("state"), x.get("unjudged")) for x in HANDS._rows(hl3c)]
    check("PP1.6c a %s gate does not stop the practice: solved in round 1, and his hands record the write and the run "
          "under that state, each marked unjudged; as shipped the gate was given one sentence about each and none of his file"
          % state.upper().replace("_", " "),
          r["solved_round"] == 1 and not r.get("stop") and acts6c == [("write", state, True), ("run", state, True)]
          and len(given6c) == 2 and all("\n" not in t and "def flatten" not in t for t in given6c)
          # RESTATED 2026-11-24 (covenant#74): the RUN sentence was "hands: Tetsu runs his own script <name> ..."
          and given6c[0].startswith("hands: Tetsu writes ")
          and given6c[1].startswith("hands: Tetsu requests a run of workshop script practice/flatten_check.py. "),
          (r, acts6c, [t[:120] for t in given6c]))
# PP1.6d (A428; RESTATED by A429, 2026-11-15). As A428 wrote it: switched on, the gate is given his file and then the
# check file's source through the loop, and the switch is off as shipped. A429 switched it on and moved the content
# off the shared gate (whose seats can reach a runner and the tracked verdicts file) to his hands' content seat, in
# this process. As restated: as shipped the switch is on, the shared gate is given one sentence about each act, and the
# content seat reads his file and then the check file's source, abstains on both, and the task is solved.
w3d, l3d = fresh()
given6d, read6d, shipped6d = [], [], getattr(HANDS, "JUDGE_SEES_CONTENT", None)
real6d = getattr(HANDS, "_content", None)
if real6d is not None:
    HANDS._content = lambda d, w=None: (lambda x: (read6d.append(x[0]), x)[1])(real6d(d, w))
try:
    r = PR.practise(PR.BY_ID["flatten"], scripted([good], []), gate=lambda t: (given6d.append(t), ("clean", "read it"))[1],
                    workshop=w3d, ledger=l3d, hands_ledger=HLED, say=lambda *_a: None)
finally:
    if real6d is not None:
        HANDS._content = real6d
check("PP1.6d as shipped (A429) the switch is on: through the practice loop the shared gate is given one sentence about "
      "his write and his run and none of his file, and the content seat reads his file and then the check file's source; "
      "the task is solved",
      shipped6d is True and r["solved_round"] == 1 and len(given6d) == 2 and all("\n" not in t for t in given6d)
      and not any(REF["flatten"].strip() in t for t in given6d) and len(read6d) == 2
      and read6d[0] is not None and REF["flatten"].strip() in read6d[0]
      and read6d[1] is not None and REF["flatten"].strip() in read6d[1] and "_PR_CHECKS" in read6d[1],
      (shipped6d, r, [t[:120] for t in given6d], [str(x)[:60] for x in read6d]))

w4, l4 = fresh()
told = []
s = PR.night(ask=scripted([RuntimeError("no model fits")], []), gate=gate_clean, workshop=w4, ledger=l4,
             hands_ledger=HLED, tell=lambda t, w: told.append(t), say=lambda *_a: None)
check("PP1.7 a model that cannot answer ends the night, and the line to him says why",
      s["tried"] == 1 and "model could not answer" in (s["stop"] or "") and len(told) == 1 and "no model fits" in told[0], (s, told))
clock = iter([1000.0, 1000.0 + PR.BUDGET_S + 1] + [1e12] * 50)
w5, l5 = fresh()
s = PR.night(ask=scripted([good] * 20, []), gate=gate_clean, workshop=w5, ledger=l5, hands_ledger=HLED,
             tell=lambda t, w: None, say=lambda *_a: None, now=lambda: next(clock))
check("PP1.7b past the night's clock no task starts, and the stop says so",
      s["tried"] == 0 and "clock" in (s["stop"] or "") and not PR._rows(l5)[:-1], s)
# A349 B5: one passing model error (on 10-09 and 10-10 a ConnectionResetError after 14 and 16 answered rounds) ended the
# night. It is asked again -- at most ASK_RETRIES more times, never past the clock -- and the round goes on; a model that
# cannot start (a RuntimeError) is asked once and stops, as PP1.7.
w4c, l4c = fresh()
seen4c, said4c = [], []
reset = ConnectionResetError(10054, "An existing connection was forcibly closed by the remote host")
r = PR.practise(PR.BY_ID["flatten"], scripted([bad, reset, good, "Recursing into each nested list fixed it."], seen4c),
                gate=gate_clean, workshop=w4c, ledger=l4c, hands_ledger=HLED, say=said4c.append)
rows4c = [x for x in PR._rows(l4c) if x.get("kind") == "attempt"]
check("PP1.7c a passing model error is asked again and the round goes on: solved in round 2, no stop, two rounds on the "
      "record, and the retry said",
      r["solved_round"] == 2 and not r.get("stop") and not r.get("passing") and len(seen4c) == 4 and len(rows4c) == 2
      and seen4c[1] == seen4c[2] and any("failed in passing (ConnectionResetError" in x and "asked again" in x for x in said4c),
      (r, len(seen4c), said4c))
asks4d = {}
for label, errs, clock4d in (("always", [reset] * 5, None), ("at the clock", [reset] * 5, [1000.0, 2000.0] + [1e12] * 9),
                             ("no model", [RuntimeError("no model fits")] * 5, None)):
    seen4d = []
    tick = iter(clock4d) if clock4d else None
    r = PR.practise(PR.BY_ID["flatten"], scripted(errs, seen4d), gate=gate_clean, workshop=fresh()[0], ledger=fresh()[1],
                    hands_ledger=HLED, say=lambda *_a: None, deadline=1500.0 if tick else None,
                    now=(lambda: next(tick)) if tick else (lambda: 0.0))
    asks4d[label] = (len(seen4d), r.get("stop"), r.get("passing"), r["rounds"])
check("PP1.7d the retries are bounded: a passing error that persists is asked 1 + ASK_RETRIES (%d) times, then stops "
      "the task marked passing; never past the clock; a model that cannot start is asked once" % (1 + PR.ASK_RETRIES),
      asks4d["always"][0] == 1 + PR.ASK_RETRIES and asks4d["always"][2] is True and asks4d["always"][3] == 0
      and "failed in passing, asked %d time(s): ConnectionResetError" % (1 + PR.ASK_RETRIES) in (asks4d["always"][1] or "")
      and asks4d["at the clock"][0] == 1 and asks4d["at the clock"][2] is True
      and asks4d["no model"][0] == 1 and not asks4d["no model"][2]
      and (asks4d["no model"][1] or "").startswith("the model could not answer: RuntimeError: no model fits"), asks4d)

# ---- the curriculum's order, his own code as the next task's ground, and retention
w6, l6 = fresh()
check("PP1.8 the plan offers nothing that builds on an unsolved task",
      [t["id"] for t, _r in PR.plan(20, l6)] == ["flatten", "permutations", "n_queens", "count_paths", "tokenize",
                                                 "is_prime"],
      [t["id"] for t, _r in PR.plan(20, l6)])
seen6 = []
PR.practise(PR.BY_ID["tokenize"], scripted(["```python\n" + TOKENIZE.strip() + "\n```"], seen6), gate=gate_clean,
            workshop=w6, ledger=l6, hands_ledger=HLED, say=lambda *_a: None)
check("PP1.8b once tokenize is solved, parse is offered",
      "parse" in [t["id"] for t, _r in PR.plan(20, l6)], [t["id"] for t, _r in PR.plan(20, l6)])
seen7 = []
PR.practise(PR.BY_ID["parse"], scripted(["```python\n" + PARSE.strip() + "\n```"], seen7), gate=gate_clean,
            workshop=w6, ledger=l6, hands_ledger=HLED, say=lambda *_a: None)
check("PP1.8c ...and its prompt hands him HIS OWN tokenize, as his passing file",
      "Your own solution to tokenize" in seen7[0][-1]["content"] and "def tokenize(src):" in seen7[0][-1]["content"],
      seen7[0][-1]["content"][:300] if seen7 else "")
# A349 B6: driven through the loop -- the round after a refused import of his tokenize is told to copy it in, beside his
# own tokenize, and no longer told to remove whatever needs it (the 10-09 prompt ended with exactly that).
w6e, l6e = fresh()
HANDS.write("practice/solved/tokenize.py", TOKENIZE, w6e)
seen8e = []
r8e = PR.practise(PR.BY_ID["parse"], scripted(["```python\nfrom tokenize import tokenize\n" + PARSE[len(TOKENIZE):].strip()
                                               + "\n```", "```python\n" + PARSE.strip() + "\n```",
                                               "Copying tokenize into the file fixed it."], seen8e),
                  gate=gate_clean, workshop=w6e, ledger=l6e, hands_ledger=HLED, say=lambda *_a: None)
_p8e = seen8e[1][-1]["content"] if len(seen8e) > 1 else ""
check("PP1.8e ...and when he imports it instead, the next round tells him to copy its function into the file, not to "
      "remove whatever needs it; with it copied in, parse passes",
      "import from tokenize is refused. That is your own tokenize" in _p8e and "copy its function into this file" in _p8e
      and "whatever needs it" not in _p8e and "Your own solution to tokenize" in _p8e and r8e["solved_round"] == 2,
      (r8e, _p8e[-400:]))
PR._save_lesson({"task": "flatten", "rounds": 2, "lesson": "open nested lists by recursing"}, w6)
PR._save_lesson({"task": "evaluate", "rounds": 3, "lesson": "a lesson about evaluate itself"}, w6)
msgs = PR.prompt(PR.BY_ID["evaluate"], w6)
check("PP1.8d lessons from OTHER tasks are recalled; a task's own lesson is not handed back as its answer",
      "open nested lists by recursing" in msgs[-1]["content"] and "a lesson about evaluate itself" not in msgs[-1]["content"], msgs[-1]["content"][-300:])
w7, l7 = fresh()
for t in PR.CURRICULUM:
    PR._append({"kind": "attempt", "task": t["id"], "round": 1, "passed": 1, "total": 1}, l7)
    HANDS.write("practice/solved/%s.py" % t["id"], REF[t["id"]], w7)
pl = PR.plan(3, l7)
check("PP1.9 with everything solved, the plan re-tries solved tasks as retention", len(pl) == 3 and all(r for _t, r in pl),
      [(t["id"], r) for t, r in pl])
msgs = PR.prompt(PR.BY_ID["parse"], w7, retention=True)
check("PP1.9b a retention try at parse is handed his tokenize, and NOT his own old parse",
      "Your own solution to tokenize" in msgs[-1]["content"] and "def parse(" not in msgs[-1]["content"], msgs[-1]["content"][-300:])

# ---- a whole night, and the one line to him
w8, l8 = fresh()
told = []
answers = []
for t in PR.plan(3, l8):
    answers.append("```python\n" + REF[t[0]["id"]].strip() + "\n```")
# flatten wrong then right (and his one-sentence lesson), then the next two right on the first try
s = PR.night(ask=scripted([bad, good, "Recursing into each nested list fixed it."] + answers[1:], []), gate=gate_clean,
             workshop=w8, ledger=l8, hands_ledger=HLED, tasks=3, tell=lambda t, w: told.append((t, w)), say=lambda *_a: None)
check("PP1.10 a night of three -- one solved in round 2, two on the first try -- counted right, and told to him once",
      s["tried"] == 3 and s["within"] == 3 and s["first_try"] == 2 and s["solved_total"] == 3 and len(told) == 1
      and "3 task(s) tonight: 2 on the first try, 3 within" in told[0][0] and "Tetsu's practice" in told[0][1], (s, told))
check("PP1.10b the night is on the record", PR._rows(l8)[-1].get("kind") == "night" and PR._rows(l8)[-1]["tried"] == 3)

# ---- the nightly runs it: driven, not read (A74 -- a check that reads the source is not a check)
import subprocess                                                     # noqa: E402
import types                                                          # noqa: E402
hp = subprocess.run([sys.executable, os.path.join(HERE, "covenant_nightly.py"), "--help"], cwd=HERE,
                    capture_output=True, text=True, timeout=120)
check("PP1.11 the nightly offers --practice (running its --help, which parses and exits before any step)",
      hp.returncode == 0 and "--practice" in hp.stdout, (hp.returncode, hp.stdout[-200:], hp.stderr[-200:]))
import covenant_nightly as NIGHT                                      # noqa: E402
# A348f: the help and the step's docstring said one 40-minute total after A275 gave his own slot its own clock. Both are
# read against the practice module's constants, so a change to a clock or a round count turns this red until they agree.
_hp = " ".join(hp.stdout.rsplit("--practice PRACTICE", 1)[-1].split("--model-step-up", 1)[0].split())   # its option text
_doc = " ".join((NIGHT.practice_step.__doc__ or "").split())
check("PP1.11f the nightly's --practice help and practice_step's docstring state the bound night() keeps: %d rounds each, no "
      "round after %d minutes, then his own slot's %d rounds on its own %d-minute clock"
      % (PR.ROUNDS, PR.BUDGET_S // 60, PR.CHOICE_ROUNDS, PR.CHOICE_BUDGET_S // 60),
      "%d rounds each" % PR.ROUNDS in _hp and "no round started after %d minutes" % (PR.BUDGET_S // 60) in _hp
      and "%d rounds, on its own clock of %d minutes" % (PR.CHOICE_ROUNDS, PR.CHOICE_BUDGET_S // 60) in _hp
      and "minutes in all" not in _hp and "%d-minute clock" % (PR.BUDGET_S // 60) in _doc
      and "own %d-minute clock" % (PR.CHOICE_BUDGET_S // 60) in _doc, (_hp[:400], _doc[:400]))
calls, said = [], []
fake = types.SimpleNamespace(night=lambda **kw: calls.append(kw) or {"tried": 0})
_ask = lambda *a, **k: ("", {})                                       # noqa: E731
NIGHT.practice_step(types.SimpleNamespace(practice=2), said.append, practice_mod=fake, ask=_ask)
NIGHT.practice_step(types.SimpleNamespace(practice=0), said.append, practice_mod=fake, ask=_ask)
check("PP1.11b the nightly's step hands its number and the model's ask to night(), and 0 runs nothing",
      len(calls) == 1 and calls[0]["tasks"] == 2 and calls[0]["ask"] is _ask, calls)


def _boom(**kw):
    raise RuntimeError("practice broke")


r_step = NIGHT.practice_step(types.SimpleNamespace(practice=3), said.append, practice_mod=types.SimpleNamespace(night=_boom), ask=_ask)
check("PP1.11c broken the other way: a practice that raises is said as FAILED and the nightly goes on",
      r_step is None and any("practice FAILED: RuntimeError: practice broke" in s for s in said), said)

# PP1.11d (2026-09-27): replacing the call in main() with `pass` left PP1 at 44/44 -- the step was tested,
# its wiring was not. This reads main()'s own body (the AST, not a text grep) for an UNCONDITIONAL
# statement calling practice_step: nested under an `if`, a `try` that could skip it, or gone, it fails.
# What it cannot see: whether main() reaches that line at run time (an earlier return or exception).
import ast                                                            # noqa: E402
_main = next(n for n in ast.parse(open(NIGHT.__file__, encoding="utf-8").read()).body
             if isinstance(n, ast.FunctionDef) and n.name == "main")
_direct = [s for s in _main.body if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call)
           and getattr(s.value.func, "id", "") == "practice_step"]
check("PP1.11d the nightly's main() calls practice_step unconditionally, at its own top level", len(_direct) == 1, len(_direct))

# ---- PP1.12 (A434, closes A430's open practice-loop item): the loop's RUN authority is finite. A night (or a by-hand
# slot) creates an explicit authorization with a maximum run count and a wall-clock expiry; it is consumed once per RUN
# and refuses once spent or past its expiry, and the loop treats a refusal like a gate stop. A430 bound the DOOR path
# (run_sha256); that is separate and unchanged here. The WRITE path is unchanged. These exercise both ways: a normal
# night runs every task within the bound, and the count, the expiry and the per-run consumption each refuse by name.
w12a, l12a = fresh()
hl12a = os.path.join(tempfile.mkdtemp(prefix="pp1_12a_"), "hands.jsonl")
answers12 = ["```python\n" + REF[t[0]["id"]].strip() + "\n```" for t in PR.plan(3, l12a)]
s12a = PR.night(ask=scripted(answers12, []), gate=gate_clean, workshop=w12a, ledger=l12a, hands_ledger=hl12a, tasks=3,
                tell=lambda t, w: None, say=lambda *_a: None)
runs12a = [r for r in HANDS._rows(hl12a) if r.get("kind") == "run"]
check("PP1.12a a normal night of three runs every task within the finite run authority: all three solved on the first "
      "try, no stop, three runs made and none refused for the bound (finiteness, not a tighter night)",
      s12a["tried"] == 3 and s12a["within"] == 3 and s12a["first_try"] == 3 and not s12a["stop"]
      and len(runs12a) == 3 and not any(r.get("run_auth_refused") for r in runs12a), (s12a, len(runs12a)))

w12b, l12b = fresh()
hl12b = os.path.join(tempfile.mkdtemp(prefix="pp1_12b_"), "hands.jsonl")
auth_b = PR.PracticeRunAuth(1, time.time() + 10_000)                  # one run allowed, the expiry far off
r12b = PR.practise(PR.BY_ID["flatten"], scripted([bad, good], []), gate=gate_clean, workshop=w12b, ledger=l12b,
                   hands_ledger=hl12b, say=lambda *_a: None, run_auth=auth_b)
runs12b = [x for x in HANDS._rows(hl12b) if x.get("kind") == "run"]
check("PP1.12b broken the other way -- a RUN past the authority's run count is refused: the first run is allowed, the "
      "second refused, the loop reports it as a stop and does not crash, and no process was started for the refused run",
      r12b.get("solved_round") is None and "run authorization refused" in (r12b.get("stop") or "") and auth_b.used == 1
      and len(runs12b) == 2 and runs12b[1].get("run_auth_refused") is True and runs12b[1].get("timed_out") is None,
      (r12b, [x.get("run_auth_refused") for x in runs12b]))

w12c, l12c = fresh()
hl12c = os.path.join(tempfile.mkdtemp(prefix="pp1_12c_"), "hands.jsonl")
auth_c = PR.PracticeRunAuth(100, 1000.0, now=lambda: 2000.0)          # runs to spare, but the wall-clock has passed
r12c = PR.practise(PR.BY_ID["flatten"], scripted([good, good, good, good], []), gate=gate_clean, workshop=w12c,
                   ledger=l12c, hands_ledger=hl12c, say=lambda *_a: None, run_auth=auth_c)
runs12c = [x for x in HANDS._rows(hl12c) if x.get("kind") == "run"]
check("PP1.12c broken the other way -- a RUN past the authority's wall-clock expiry is refused though runs remain: the "
      "first run is refused, the loop stops, and nothing was spent (the count held) or started",
      r12c.get("solved_round") is None and "run authorization refused" in (r12c.get("stop") or "")
      and "expired" in (r12c.get("stop") or "") and auth_c.used == 0 and len(runs12c) == 1
      and runs12c[0].get("run_auth_refused") is True, (r12c, auth_c.used))

w12d, l12d = fresh()
auth_d = PR.PracticeRunAuth(10, time.time() + 10_000)
r12d = PR.practise(PR.BY_ID["flatten"], scripted([bad, bad, good, "fixed by recursing into each list"], []),
                   gate=gate_clean, workshop=w12d, ledger=l12d, hands_ledger=HLED, say=lambda *_a: None, run_auth=auth_d)
check("PP1.12d the authority is consumed once per run: three rounds ran three scripts, so used went 0 -> 3 and left fell "
      "10 -> 7, and used + left equals the maximum throughout",
      r12d["solved_round"] == 3 and auth_d.used == 3 and auth_d.left == 7
      and auth_d.used + auth_d.left == auth_d.max_runs == 10, (r12d, auth_d.used, auth_d.left))

w12e = tempfile.mkdtemp(prefix="pp1_12e_")
hl12e = os.path.join(tempfile.mkdtemp(prefix="pp1_12e_hl_"), "hands.jsonl")
src12e = "print('bound run ok')\n"
HANDS.write("b.py", src12e, w12e)
sha12e = hashlib.sha256(src12e.encode("utf-8")).hexdigest()
_h12e, d12e, rec12e = HANDS.act("HANDS RUN b.py", gate=lambda t: ("clean", "ok"), workshop=w12e, ledger=hl12e,
                               may_run=True, run_sha256=sha12e)
check("PP1.12e the door path is unaffected: a signed run_sha256 RUN with no run_auth (the door passes none) still runs, "
      "binds to the hash, and is not marked run_auth_refused",
      rec12e.get("ok") is True and rec12e.get("run_sha256") == sha12e and rec12e.get("script_sha256") == sha12e
      and not rec12e.get("run_auth_refused") and "bound run ok" in d12e, rec12e)

w12f = tempfile.mkdtemp(prefix="pp1_12f_")
hl12f = os.path.join(tempfile.mkdtemp(prefix="pp1_12f_hl_"), "hands.jsonl")
spent12f = PR.PracticeRunAuth(0, time.time() + 10_000)                # no runs left at all
_h12f, d12f, rec12f = HANDS.act("HANDS WRITE notes.py\nx = 1\n", gate=lambda t: ("clean", "ok"), workshop=w12f,
                               ledger=hl12f, run_auth=spent12f)
check("PP1.12f the WRITE path is unchanged: a WRITE proceeds even with a spent run authority (WRITE never reads it), the "
      "file lands with its bytes, and nothing is consumed",
      rec12f.get("kind") == "write" and not rec12f.get("refused") and "written" in d12f
      and HANDS.read("notes.py", w12f) == "x = 1" and spent12f.used == 0, (rec12f, d12f[:80]))

# A348f covered a missing file. Exercise the adjacent case where a file exists but the task rejects it before WRITE.
w13, l13 = fresh()
seen13 = []
forbidden13 = "import itertools\n\ndef permutations(items):\n    return list(itertools.permutations(items))\n"
hl13 = os.path.join(w13, "hands.jsonl")
refused13 = PR.practise(PR.BY_ID["permutations"], scripted([forbidden13] * 2, seen13),
                        gate=gate_clean, workshop=w13, ledger=l13, hands_ledger=hl13, rounds=2, say=lambda *_a: None)
retry13 = seen13[1][-1]["content"] if len(seen13) > 1 else ""
check("PP1.13a the local rule runs before either hand action, even with a file to diagnose",
      refused13["rounds"] == 2 and not refused13.get("stop") and not HANDS._rows(hl13)
      and "nothing was run" in retry13 and "It was run" not in retry13
      and forbidden13.strip() in retry13 and "uses itertools" in retry13, retry13[-300:])
check("PP1.13b only a retry with a file permits a diagnosis before the required single block",
      seen13[0][0]["content"] == seen9[1][0]["content"] == PR.SYSTEM and "and nothing else" in PR.SYSTEM
      and all("and nothing else" not in pair[0]["content"] and "diagnosis" in pair[0]["content"]
              and "single ```python block" in pair[0]["content"] for pair in (seen13[1], seen[1]))
      and PR.extract_code("I used a forbidden library.") is None)
check("PP1.13c the failed check retry names its source, gate and actual exit, with the attempt record time",
      all(word in seen[1][-1]["content"] for word in ("RUN", "gate=clean", "exit=0", "check result",
                                                       PR._rows(l1)[0]["t"], "returned")))
check("PP1.13d a screened import gets its existing guidance without a claim of execution",
      "nothing was run" in seen8e[1][-1]["content"] and "It was run" not in seen8e[1][-1]["content"]
      and "copy its function" in seen8e[1][-1]["content"])
legacy13 = PR.prompt(PR.BY_ID["flatten"], workshop=w13, last={"code": "x = 1\n", "said": "no receipt"})[-1]["content"]
check("PP1.13e an older caller with only code and feedback cannot establish that a file ran",
      "unconfirmed" in legacy13 and "no receipt" in legacy13 and "It was run" not in legacy13, legacy13[-300:])

# The same evidence fields that the loop passes to prompt, without another execution.
def reported13(stage, **extra):
    obs = dict(stage=stage, gate="clean")
    obs.update(extra)
    prior = {"code": "x = 1\n", "said": "fixture report", "observation": obs, "recorded": "2026-12-20T00:00:00Z"}
    return PR.prompt(PR.BY_ID["flatten"], workshop=w13, last=prior)[-1]["content"]


checker13 = reported13("checker write")
check("PP1.13f the checker preparation has no gate of its own, and names the preceding WRITE verdict separately",
      "checker write, gate=not applicable" in checker13 and "preceding WRITE gate=clean" in checker13,
      checker13[-340:])
unknown13 = [reported13("RUN", exit=0, timeout=True), reported13("RUN", exit=None, timeout=None, tagged=True),
             reported13("RUN", exit=0, timeout=False, tagged=True, gate=None)]
check("PP1.13g missing or inconsistent evidence qualifies even the diagnostic itself",
      all("unconfirmed" in msg and "Unverified report: fixture report" in msg for msg in unknown13))

# PP1.14 isolates the path from a first RUN report through a later lesson and the nightly summary.
# These additional cases script HANDS receipts as well as the model, never reading real history or sending.
from unittest.mock import patch                                         # noqa: E402


def trial14(kind, reply="", unresolved=False, middle=False):
    w, ledger = fresh()
    seen, progress, tells = [], [], []
    previous = {"task": "prior", "rounds": 2, "lesson": "Preserved example from earlier practice."}
    PR._save_lesson(previous, w)
    task = PR.BY_ID["flatten"]
    count = len(task["checks"])
    base = {"gate": {"state": "clean"}, "code": 0, "timed_out": False}
    failed = PR.TAG + json.dumps(dict(total=count, passed=0, first_failure="fixture mismatch"))
    passed = PR.TAG + json.dumps(dict(total=count, passed=count, first_failure=None))
    receipt = {"missing": ("", None),
               "nonzero": ("", dict(base, code=1, why="exit 1")),
               "truncated": ("", dict(base, truncated=True)),
               "conflict": (failed, dict(base, code=None)),
               "observed": (failed, base)}
    runs = [receipt[kind]]
    if middle:
        runs.append(receipt["missing" if kind == "observed" else "observed"])
    runs.extend([receipt["observed"]] * (PR.ROUNDS - 1) if unresolved else [(passed, base)])

    def act(cmd, **kw):
        if cmd.startswith("HANDS WRITE "):
            return True, "written", {"gate": {"state": "clean"}}
        assert cmd.startswith("HANDS RUN ")
        data, rec = runs.pop(0)
        return True, "STDOUT:\n%s\nSTDERR:\nfixture detail" % data, rec

    args = dict(workshop=w, ledger=ledger, gate=gate_clean, say=progress.append)
    with patch.object(HANDS, "act", act):
        if unresolved:
            result = PR.night(ask=scripted([bad] * PR.ROUNDS, seen), tasks=1, his_choice=False,
                              sends_path=os.path.join(w, "no-sends"), audit_path=os.path.join(w, "no-audit"),
                              tell=lambda text, why: tells.append(text), **args)
        else:
            result = PR.practise(task, scripted([bad] * (1 + int(middle)) + [good, reply], seen), **args)
    rows = PR._rows(ledger)
    logs = PR.lessons(w)
    assert logs[0] == previous and not runs
    return dict(result=result, rows=rows, logs=logs, progress=progress, tells=tells,
                question=seen[-1][-1]["content"],
                other=PR.prompt(PR.BY_ID["permutations"], workshop=w)[-1]["content"],
                own=PR.prompt(task, workshop=w)[-1]["content"])


for kind14, old14, keep14 in (("missing", "before any check ran", "fixture detail"),
                               ("nonzero", "before any check ran", "fixture detail"),
                               ("truncated", "result line was cut", "output was truncated"),
                               ("conflict", "fixture mismatch", "fixture mismatch")):
    trial = trial14(kind14, middle=True)
    history, detail = trial["rows"], trial["logs"][-1]["lesson"]
    channels = (trial["question"], detail, trial["other"], trial["progress"][0])
    check("PP1.14a-" + kind14 + " a later pass cannot prove a cause, even after another recorded failure",
          old14 in history[0]["said"] and trial["result"]["first"] == history[0]["said"]
          and trial["result"]["solved_round"] == 3 and history[-1]["lesson"] == detail
          and all("unconfirmed" in msg and keep14 in msg for msg in channels)
          and (kind14 == "conflict" or all(old14 not in msg for msg in channels))
          and detail in trial["other"] and detail not in trial["own"], detail)
    night14 = trial14(kind14, unresolved=True)
    message = night14["result"]["text"]
    check("PP1.14b-" + kind14 + " the unsolved summary qualifies the first report and keeps its evidence",
          old14 in night14["rows"][0]["said"] and "unconfirmed" in message and keep14 in message
          and (kind14 == "conflict" or old14 not in message)
          and night14["result"]["within"] == 0 and night14["tells"] == [message]
          and len(night14["logs"]) == 1, message)


error14 = trial14("missing", RuntimeError("fixture failure"))
check("PP1.14c lesson exception and short answer use the same qualified fallback as a blank",
      error14["logs"] == trial14("missing", "ok")["logs"] == trial14("missing")["logs"]
      and "unconfirmed" in error14["logs"][-1]["lesson"])
words14 = "This is my own explanation."
answer14 = trial14("missing", words14)
check("PP1.14d keep a learner's reflection with the uncertainty of its source",
      words14 in answer14["other"] and "unconfirmed" in answer14["other"] and words14 not in answer14["own"])
observed14 = trial14("observed", middle=True)
check("PP1.14e a later missing report does not displace an observed first failure",
      all("fixture mismatch" in msg and "unconfirmed" not in msg
          for msg in (observed14["question"], observed14["logs"][-1]["lesson"],
                      trial14("observed", unresolved=True)["result"]["text"])))

# A conflicting report exists. It cannot support a diagnosis, and the reported count does not
# constitute a learned lesson. Exercise question, fallback, transfer and summary separately.
conflict14 = trial14("conflict")
check("PP1.14f a report exists even if it cannot establish the result",
      "fixture mismatch" in conflict14["question"] and "unconfirmed" in conflict14["question"]
      and "result was unavailable" not in conflict14["question"])
check("PP1.14g the next exercise labels notes without claiming learning, even after a pass",
      "What you learned" not in conflict14["other"] and "unconfirmed" in conflict14["other"]
      and conflict14["logs"][-1]["lesson"] in conflict14["other"])
w14, l14 = fresh()
history14 = os.path.join(w14, "history.jsonl")
PR._save_lesson({"task": "prior", "rounds": 2, "lesson": "Earlier note."}, w14)
with open(os.path.join(w14, "practice", "lessons.jsonl"), "rb") as h14:
    prior14 = h14.read()
with open(l14, "wb") as h14:
    old14 = b'{"kind":"historical","verbatim":"  preserve  "}\n'
    h14.write(old14)
told14 = []
count14 = len(PR.BY_ID["flatten"]["checks"])
runs14 = iter([("", None), (PR.TAG + json.dumps(dict(total=count14, passed=count14, first_failure=None)),
                            dict(gate={"state": "clean"}, code=0, timed_out=False))])


def act14(cmd, **kw):
    if cmd.startswith("HANDS WRITE "):
        return True, "written", {"gate": {"state": "clean"}}
    assert cmd.startswith("HANDS RUN ")
    data, rec = next(runs14)
    return True, "STDOUT:\n%s\nSTDERR:\nfixture detail" % data, rec


with patch.object(HANDS, "act", act14):
    night14 = PR.night(ask=scripted([bad, good, ""], []), tasks=1, his_choice=False,
                       sends_path=history14, audit_path=history14, gate=gate_clean, workshop=w14, ledger=l14,
                       tell=lambda text, why: told14.append(text), say=lambda _s: None)
with open(l14, "rb") as h14, open(os.path.join(w14, "practice", "lessons.jsonl"), "rb") as saved14:
    check("PP1.14h writing another report preserves the historical traces byte for byte",
          h14.read().startswith(old14) and saved14.read().startswith(prior14))
check("PP1.14i a solve after an unconfirmed first result records a solve and no learning credit",
      night14["within"] == 1 and night14["first_try"] == 0 and told14 == [night14["text"]]
      and "unconfirmed" in PR.lessons(w14)[-1]["lesson"] and "lesson" not in told14[0].lower()
      and "learned" not in told14[0].lower() and not any("lesson" in key for key in night14)
      and "lesson records" in PR.status(ledger=l14, workshop=w14, choices=history14))

# PP1.15: a confirmed check result alone cannot verify a learner's theory about its cause.
guess15 = "My guess is the base case was wrong."
verified15 = trial14("observed", guess15)
check("PP1.15a identify the reflection at transfer and keep the actual answer in both records",
      verified15["logs"][-1]["lesson"] == verified15["rows"][-1]["lesson"] == guess15
      and "Reflection: " + guess15 in verified15["other"] and guess15 not in verified15["own"])
uncertain15 = trial14("missing", guess15)
check("PP1.15b carry the original uncertainty prefix once and do not attribute a tutor fallback to the learner",
      "First check result unconfirmed. Reflection: " + guess15 in uncertain15["other"]
      and uncertain15["other"].count("Reflection: ") == 1
      and "Reflection: " not in trial14("observed")["other"] and "Reflection: " not in error14["other"])

# No file on round one, a real failed check on round two, then a real pass in the scratch workshop.
w15, l15 = fresh()
msgs15 = []
rounds15 = PR.practise(PR.BY_ID["flatten"], scripted(["No file here.", bad, good, ""], msgs15),
                       gate=gate_clean, workshop=w15, ledger=l15, hands_ledger=HLED, say=lambda *_a: None)
rows15 = PR._rows(l15)
first15 = rows15[0]["said"]
check("PP1.15c the first missing file stays distinct from the second round's real failure and third round's pass",
      rounds15["solved_round"] == 3 and rounds15["first"] == first15 and "no Python file" in first15
      and rows15[1]["passed"] < rows15[1]["total"] and rows15[2]["passed"] == rows15[2]["total"]
      and len(msgs15) == 4 and "nothing was run" in msgs15[1][-1]["content"]
      and "first failure" in msgs15[2][-1]["content"] and "first failure" not in msgs15[3][-1]["content"]
      and first15 in msgs15[3][-1]["content"] and first15 in PR.lessons(w15)[-1]["lesson"]
      and "first failure" not in PR.lessons(w15)[-1]["lesson"])

print("\nnot measured here: how a real model does. That is what the nightly measures, and the record says it.")
print("\nPP1: %d/%d passed" % (sum(ok), len(ok)))
sys.exit(0 if all(ok) else 1)
