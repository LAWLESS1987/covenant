"""What the second look did, for each group: looked at after the score, so no mark depends on it.   python looks.py CASES.json ANSWERS.jsonl PROGRAM_FOLDER"""
import collections, json, sys
sys.path.insert(0, sys.argv[3])
import node_consult as N
cases = {c['id']: c for c in json.load(open(sys.argv[1], encoding='utf-8'))['cases']}
asks, result = collections.defaultdict(list), {}
for x in open(sys.argv[2], encoding='utf-8'):
    r = json.loads(x)
    if 'look' in r: asks[r['id']].append(r)
    else: result[r['id']] = r['result']
T = collections.defaultdict(collections.Counter)
for i, c in cases.items():
    t = T[c['group']]; t['questions'] += 1; t['result: %s' % result[i]] += 1
    for a in asks[i]:
        got = N.objection(a['answer'], c['rows']) if a['look'] != 'second' else None
        if a['look'] == 'first': t['first look: ' + ('no objection' if got is None else 'objection' if got else 'neither')] += 1
        if got: t['objections, at any look'] += 1
        if a['look'] == 'second': t['second look: ' + (N._end(a['answer'], N.RIGHT, N.WRONG)[0] or 'no clear end')] += 1
for g, t in T.items(): print(g, json.dumps(dict(sorted(t.items()))))
