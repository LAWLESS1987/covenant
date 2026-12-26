"""How a merge is cut into questions, forward or taken back. (The part that built the practice half is not kept: it needs a list of deliberate breaks that is no part of this repository.)"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); import labels as L
def cut(N, sha, way, files, texts):
    """The questions of one merge, forward or taken back, cut by the program as it is now."""
    pair = (sha + '^1', sha) if way == 'forward' else (sha, sha + '^1')
    asked, _paths = N.Versions(*pair, files, texts).asked()
    return [{'id': '%s %s %s %s %d' % (sha, way, p['path'], p['unit'], i), 'sha': sha, 'way': way, 'path': p['path'], 'unit': p['unit'], 'state': p['state'], 'rows': p['rows'], 'q': q} for i, (p, q) in enumerate(asked)]
def back(rows): return [next(r for r in rows if (r['sha'], r['path'], r['unit']) == k[:3] and any(k[3] in x for m, x, _ in r['rows'] if m in '+-')) for k in L.BACK_IS_WEAKER if k[0] in {r['sha'] for r in rows}]
