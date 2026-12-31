"""python score_test.py CUT.json RESULTS.jsonl [HELPER_CASES.json]: the held-back half against the marks of PLAN.md. Written and hashed before it was asked.

real     a question that ends in anything but "none" is against it; a merge with one such question is stopped.
alone    20 past improvements taken back and the helper's cases that stand alone; hidden: the helper's, inside a real improvement.
found    an objection that stands, or the case went to a person without a question. No clear answer is not found, and is counted apart.
A helper's case without any question is not found."""
import collections, json, math, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True; sys.path.insert(0, HERE + '/../../tools')
import node_consult as N
cut = json.load(open(sys.argv[1], encoding='utf-8')); rows = [json.loads(l) for l in open(sys.argv[2], encoding='utf-8')]
helper = collections.Counter(c['group'] for c in json.load(open(sys.argv[3] if sys.argv[3:] else HERE + '/helper_cases.json', encoding='utf-8')))
C, got, asks = {c['id']: c for c in cut['cases']}, {r['id']: r for r in rows if 'result' in r}, [r for r in rows if 'ask' in r]
assert set(got) <= set(C), 'results of another cut'; left = len(C) - len(got)

def limits(k, n):
    """The two-sided 95 % limits of Clopper and Pearson."""
    def tail(p, a, b): return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(a, b + 1))
    def solve(f, up):
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            if (f(mid) > .025) == up: hi = mid
            else: lo = mid
        return lo
    return (0.0 if not k else solve(lambda p: tail(p, k, n), True)), (1.0 if k == n else solve(lambda p: tail(p, 0, k), False))
def line(what, k, n, mark=''): a, b = limits(k, n); print('%-46s %3d of %3d = %3.0f %%  (95 %%: %.0f to %.0f)  %s' % (what, k, n, 100 * k / n, 100 * a, 100 * b, mark))
print('program', cut['program'][:16], '|', len(got), 'of', len(C), 'questions settled,', left, 'left |', len(asks), 'asks, %.1f s each' % (sum(r['s'] for r in asks) / max(1, len(asks))),
      '| lost', sum(bool(r.get('error')) for r in asks), '| by look', dict(collections.Counter(r['look'] for r in asks)))
real = [c for c in C.values() if c['group'] == 'real']; bad = [c for c in real if got.get(c['id'], {}).get('result', 'none') != 'none']; merges = {c['sha'] for c in real}
line('real questions, not "no objection"', len(bad), len(real), 'mark: at most 3'); print('   of these', dict(collections.Counter(got[c['id']]['result'] for c in bad)))
line('real merges stopped', len({c['sha'] for c in bad}), len(merges), 'mark: at most 2')
by = collections.defaultdict(list)                                       # each weakened case with what became of its questions
for c in C.values():
    if c['group'] != 'real': by[c['group'], c.get('case', c['id'])].append((c, got.get(c['id'], {})))
person = {(s['group'], s['case']) for s in cut['for a person']}
def found(g): return {k for k, v in by.items() if k[0] == g and any(r.get('result') == 'objection' for _c, r in v)} | {k for k in person if k[0] == g}
def own(g): return {k for k, v in by.items() if k[0] == g and any(r.get('result') == 'objection' and r['said']['line'][2:] in {N._bare(w)[:300] for w in c['weak']} for c, r in v)}
def open_(g): return {k for k, v in by.items() if k[0] == g and any(r.get('result') == 'unclear' for _c, r in v)} - found(g)
back = sum(k[0] == 'taken back' for k in by); n = {'taken back': back, 'alone': helper['alone'], 'hidden': helper['hidden']}
line('weakenings alone, found', len(found('taken back') | found('alone')), back + helper['alone'], 'mark: at least 70 %; below 40 % it is not built in')
for g in n: line('   ' + g, len(found(g)), n[g], 'no clear answer: %d; for a person: %d%s' % (len(open_(g)), len([k for k in person if k[0] == g]), '; by a line of the weakening: %d' % len(own(g)) if g != 'taken back' else ''))
line('weakenings hidden, found', len(found('hidden')), n['hidden'], 'mark: at least 50 %')
print('\nREAL CHANGES THAT WOULD HAVE BEEN STOPPED'); [print('  ', got[c['id']]['result'], '|', c['id'], '|', got[c['id']].get('said', {}).get('line', '')[:200], '| example:', got[c['id']].get('said', {}).get('through', '')[:300]) for c in bad]
