#!/usr/bin/env python3
"""Offline regression probes. Run identical assertions on pinned excerpts and proposed repairs.
No live service, network, or repository is touched. Only fixture state is written.
"""
import json, os, subprocess, sys, tempfile, time, types
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent

def load(mode, name, extra):
    path = HERE / mode / name
    ns = dict(extra, __name__='offline_fixture')
    exec(compile(path.read_text(), str(path), 'exec'), ns)
    return ns

def watchdog(mode, root, fail):
    root.mkdir()
    calls, logs = [], []
    state_path = root / 'guard_state.json'
    if fail:
        state_path.mkdir() # actual open/replace failure, not a simulated successful write
    else:
        state_path.write_text('{"attempts": 2}')
    ns = load(mode, 'watchdog.py', dict(
        STATE=str(state_path), WD_LOG=str(root/'watchdog.log'), WD_PID=str(root/'watchdog.pid'),
        WD_SRC=str(root/'watchdog.py'), last_stamp=lambda text: time.time()-500,
        pid_alive=lambda pid: False, read_state=lambda: {'attempts': 2},
        GAP_DEAD_S=180, COOLDOWN_S=900, py_compile=types.SimpleNamespace(compile=lambda *a, **k: None),
        decide=lambda *a: ('revive','fixture'), node_report=lambda: ([],[]), glog=logs.append, sys=sys))
    def spawn():
        try: saved=json.loads(state_path.read_text())
        except OSError: saved=None
        calls.append(saved)
        return 12345
    ns['revive']=spawn
    rc=ns['main']([])
    if fail:
        return rc != 0 and not calls, {'rc':rc,'spawn_calls':len(calls),'logs':logs}
    return rc == 0 and len(calls)==1 and calls[0] and calls[0]['attempts']==3, {'rc':rc,'spawn_calls':len(calls),'saved_before_spawn':calls[0] if calls else None}

def tower(mode, root, status, rc, initial='2 100\n'):
    root.mkdir(); (root/'logs').mkdir(); (root/'logs'/'tower_watch.state').write_text(initial)
    src=(HERE/mode/'tower.sh').read_text()
    env=dict(os.environ, FIX_ROOT=str(root), FIX_STATUS=status, FIX_RC=str(rc)); env.pop('INVOCATION_ID',None)
    script='''set -u
HERE="$FIX_ROOT"; STATE="$HERE/logs/tower_watch.state"; WLOG="$HERE/logs/tower_watch.log"; UNIT_DIR="$HERE/units"
TOWER=fake_tower; SYSTEMCTL=fake_tower; MISSES_TO_RESTART=3; RESTART_GAP_S=600
now() { echo 1000; }
wlog() { printf '%s\\n' "$1" >> "$WLOG"; }
fake_tower() { if [ "$1" = status ]; then printf '%s\\n' "$FIX_STATUS"; return "$FIX_RC"; fi; echo "$*" >> "$HERE/actions"; }
'''+src+'\ndo_check\n'
    p=subprocess.run(['bash','-c',script],env=env,capture_output=True,text=True,timeout=3)
    state=(root/'logs'/'tower_watch.state').read_text(); logs=(root/'logs'/'tower_watch.log').read_text() if (root/'logs'/'tower_watch.log').exists() else ''; actions=(root/'actions').read_text() if (root/'actions').exists() else ''
    return {'rc':p.returncode,'state':state,'logs':logs,'actions':actions}

def digest(mode, root, outcome):
    root.mkdir(); calls=[]; rows=[]; logs=[]
    def contact(text, why, actor='system'):
        calls.append({'why':why})
        if outcome=='exception': raise OSError('fixture queue failure')
        return {'id':'fixture-receipt'} if outcome=='accept' else None
    ns=load(mode,'improve.py',dict(BACKLOG=str(root/'backlog.jsonl'), DIGEST_CAP=5, DIGEST_WEEKDAY=0,
       is_seeded=lambda: True, EX=types.SimpleNamespace(extract=lambda **kw:[{'id':'fixture','kind':'gap','idea':'local repair'}]),
       vet=lambda *a,**k:{'status':'backlog','why':'fixture'}, _append_backlog=lambda row,path:rows.append(row),
       circle_back=lambda **kw:dict(ok=True,escalate=[],miner_defect=[],stale_recurrence=[],cleared=[],reconfirmed=[],demote_terms=[]), FALSE_MATCH_STOPWORD_K=2,CIRCLE_BACK_RUNS=3))
    with patch.dict(sys.modules,{'covenant_contact':types.SimpleNamespace(say=contact)}):
        result=ns['nightly'](say=logs.append,weekday=0)
    expected=1 if outcome=='accept' else 0
    ok=result['digest_emitted']==expected and len(calls)==1 and len(rows)==1
    return ok, {'contact_calls':calls,'emitted':result['digest_emitted'],'backlog_rows':len(rows),'logs':logs}

def run(mode, parent):
    parent.mkdir(); results=[]
    def record(name, ok, details): results.append(dict(mode=mode,case=name,passed=bool(ok),details=details))
    for label, fail in [('guard_write_failure',True),('guard_persist_before_spawn',False)]:
        ok,d=watchdog(mode,parent/label,fail);record(label,ok,d)
    for label,status,rc,expected in [
        ('tower_error','launcher refused configuration',2,('unknown','2 100\n')),
        ('tower_empty','',0,('unknown','2 100\n')),
        ('tower_ambiguous','node E on fixture:5100: height 5 peers 3\nnode E on fixture:5100: DOWN',0,('unknown','2 100\n')),
        ('tower_up','node E on fixture:5100: height 5 peers 3',0,('up','0 100\n')),
        ('tower_down','node E on fixture:5100: DOWN',0,('down','0 1000\n'))]:
        d=tower(mode,parent/label,status,rc); kind,state=expected
        ok=d['state']==state and (d['rc']!=0 and not d['actions'] if kind=='unknown' else d['rc']==0 and (d['actions']=='stop\nstart\n' if kind=='down' else not d['actions']))
        record(label,ok,d)
    for outcome in ['accept','refuse','exception']:
        ok,d=digest(mode,parent/('digest_'+outcome),outcome);record('digest_'+outcome,ok,d)
    return results

def main():
    with tempfile.TemporaryDirectory(prefix='covenant_fixture_') as d:
        all_rows=run('as-written',Path(d)/'a')+run('repaired',Path(d)/'b')
    for r in all_rows: print(json.dumps(r,sort_keys=True))
    for m in ['as-written','repaired']:
        rr=[r for r in all_rows if r['mode']==m];print(f"{m}: {sum(r['passed'] for r in rr)}/{len(rr)} passed",file=sys.stderr)
    return 0 if all(r['passed'] for r in all_rows if r['mode']=='repaired') else 1
if __name__=='__main__': raise SystemExit(main())
