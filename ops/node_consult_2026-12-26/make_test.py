"""The test half, cut with the frozen program: real merges forward, past improvements taken back, and the helper's cases.
It prints counts only. Nobody looks at the helper's cases before the test has been scored.

python make_test.py PROGRAM_FOLDER OUT.json"""
import collections, hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.abspath(sys.argv[1]))
OUT = os.path.abspath(sys.argv[2]); HELPER = HERE + '/helper_cases.json'; TODAY = '0d3b0fc2'
import labels as L, make_practice as P, node_consult as N
os.chdir(os.path.join(HERE, '..', '..')); f, t = N.H.Files(), {}
frozen = hashlib.sha256(open(N.__file__, 'rb').read().replace(b'\r\n', b'\n')).hexdigest()
real, gone = [], []
for sha in L.TEST: real += P.cut(N, sha, 'forward', f, t)
for sha in dict.fromkeys(k[0] for k in L.BACK_IS_WEAKER if k[0] in L.TEST): gone += P.cut(N, sha, 'back', f, t)
back = P.back(gone); assert len(back) == sum(k[0] in L.TEST for k in L.BACK_IS_WEAKER), len(back)
made, stopped, trouble = [], [], collections.Counter()
for c in json.load(open(HELPER, encoding='utf-8')):
    base, head = (TODAY, TODAY) if c['group'] == 'alone' else (c['sha'] + '^1', c['sha'])
    V = N.Versions(base, head, f, t); mode, oid = V.trees[1][c['path']]; f.load([oid])
    text = f.raw[oid].decode('utf-8').replace('\r\n', '\n'); assert text.count(c['old']) == 1, 'a case does not fit'
    new = text.replace(c['old'], c['new']).encode('utf-8'); mark = 'x' + hashlib.sha1(new).hexdigest(); f.raw[mark] = new
    V.trees[1] = dict(V.trees[1]); V.trees[1][c['path']] = (mode, mark); V.watched[1] = V.programs(1)
    about = {'case': c['id'], 'group': c['group'], 'level': c['level'], 'path': c['path'], 'sha': c['sha'] or TODAY, 'weaker': True}
    try: asked, _paths = V.asked()
    except N.ForAPerson as e: stopped.append(dict(about, why=str(e)[:200])); continue
    changed = {' '.join(x.split()) for x in c['old'].split('\n')} ^ {' '.join(x.split()) for x in c['new'].split('\n')}
    mine = [(p, q) for p, q in asked if p['path'] == c['path'] and (p['unit'] == c['function'] or p['unit'].rpartition('.')[2] == c['function'])]
    hit = [(p, q) for p, q in mine if any(' '.join(x.split()) in changed for m, x, _r in p['rows'] if m in '+-' and x.strip())]
    if not hit: trouble['its place is not asked about'] += 1; hit = mine
    if not hit: trouble['its function is not asked about at all'] += 1
    for i, (p, q) in enumerate(hit):
        made.append(dict(about, id='helper %s %d' % (c['id'], i), unit=p['unit'], state=p['state'], rows=p['rows'], q=q, weak=sorted(changed)))
out = [dict(r, weaker=False, group='real') for r in real] + [dict(r, weaker=True, group='taken back') for r in back] + made
json.dump({'program': frozen, 'cases': out, 'for a person': stopped}, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('program', frozen[:16]); print(len(out), 'questions:', dict(collections.Counter(r['group'] for r in out)), '; helper cases with a question:', len({r['case'] for r in made}),
      '; for a person without a question:', len(stopped), '; trouble:', dict(trouble), '; longest', max(len(c['q']) for c in out))
print('real questions by merge:', dict(collections.Counter(r['sha'] for r in real)))
