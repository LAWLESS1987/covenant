"""python ask_rule.py CASES.json OUT.jsonl [LIMIT_S]: put every question of a case file through the program's own rule.

What runs is the program's settle() and ask_node(). Two kinds of lines are written: every raw answer as it
came ("ask"), and one result per question ("result": none / objection / unclear / no answer, with the objection). A question
that has a result is not asked again, so the run can be stopped (a file STOP) and gone on with. As in the program, a lost ask
puts its question at the end, and more than LOST of them in one run end it."""
import json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True
sys.path.insert(0, HERE + '/../..'); sys.path.insert(0, HERE + '/../../tools')
import covenant_tetsu_client as C, node_consult as N
cases, out = json.load(open(sys.argv[1], encoding='utf-8')), sys.argv[2]; limit = float(sys.argv[3]) if len(sys.argv) > 3 else 1e9
(name, model), = N.READERS; t0, asks, lost = time.time(), 0, 0
def write(**row): open(out, 'a', encoding='utf-8', newline='\n').write(json.dumps(row, ensure_ascii=False) + '\n')
done = {json.loads(l)['id'] for l in open(out, encoding='utf-8') if '"result"' in l and 'result' in json.loads(l)} if os.path.exists(out) else set()
real, now = C.consult, {}
def listen(question, **k):
    """The door, unchanged; what it brings back is written down before the program sees it."""
    t = time.time(); r = dict(ask=now['n'], id=now['id'], at=time.strftime('%Y-%m-%dT%H:%M:%S'), look='second' if 'A FIRST READER' in question else 'short' if N.SHORTLY in question else 'first')
    now['n'] += 1
    try: got = real(question, **k)
    except Exception as e: write(**r, error='%s: %s' % (type(e).__name__, str(e)[:200]), s=round(time.time() - t, 1)); raise
    a = [x for x in (got.get('result') or {}).get('answers') or [] if x.get('model') == model] or [{}]
    write(**r, answer=a[0].get('answer'), error=a[0].get('error'), tokens=a[0].get('tokens'), s=round(time.time() - t, 1)); return got
C.consult = listen
assert all(c['q'].endswith(N.ASK) for c in cases), 'these questions were cut with another wording'
todo = [c for c in cases if c['id'] not in done]; print(len(cases), 'questions,', len(done), 'done before', flush=True)
while todo:
    if time.time() - t0 > limit or os.path.exists(HERE + '/STOP'): print('stopped,', len(todo), 'left after', asks, 'asks'); sys.exit(3)
    c = todo.pop(0); now.update(id=c['id'], n=1)
    try: got, n = N.settle(c['q'], c['rows'], lambda q: N.ask_node(model, q))
    except Exception as e:
        lost += 1; print('lost:', type(e).__name__, str(e)[:120], flush=True)
        if lost > N.LOST: print('too many lost asks,', len(todo) + 1, 'left'); sys.exit(4)
        todo.append(c); continue
    asks += n; write(id=c['id'], result='none' if got is None else 'objection' if got else 'unclear', asks=n, **({'said': got} if got else {}))
print('all settled:', asks, 'asks in %.0f s,' % (time.time() - t0), lost, 'lost')
