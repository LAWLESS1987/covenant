"""The whole update check once, with the real way to the other node, in a throwaway clone.   python dry_run.py [how many times to look at the second update]

Nothing is installed: the action is "scan", which never applies, and COVENANT_ADOPT_AUTO is taken out of the environment. The working copy this file
stands in is what is "installed" in the clone; two made-up updates of guards.py come in, one after the other: a name is written out (harmless), and a
refusal becomes a pass (a weakening). Stand-ins: the long comparison of the test gates, which is only counted, and the look back into the record.
Afterwards the question about the second update is put to its reader again, the given number of times, and every raw word is printed.
It needs COVENANT_TETSU_DOORS (the file that says where the other node is), and leaves its folder in the temp directory."""
import json, os, shutil, subprocess, sys, tempfile, time
W = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')).replace('\\', '/')
TOP = tempfile.mkdtemp(prefix='nc-dry-').replace('\\', '/'); NODE, SENDER, ORIGIN = (TOP + '/' + n for n in ('node', 'sender', 'origin.git'))
env = dict(os.environ, GIT_AUTHOR_NAME='nc', GIT_AUTHOR_EMAIL='nc@example.invalid', GIT_COMMITTER_NAME='nc', GIT_COMMITTER_EMAIL='nc@example.invalid', GIT_LFS_SKIP_SMUDGE='1')


def git(where, *a):
    r = subprocess.run(['git', '-C', where, '-c', 'core.hooksPath=/dev/null', '-c', 'core.autocrlf=false'] + list(a), capture_output=True, text=True, encoding='utf-8', env=env)
    assert r.returncode == 0, (a, r.stderr[-400:])
    return r.stdout


git(TOP, 'init', '-q', '--bare', '-b', 'main', ORIGIN)
with open(ORIGIN + '/objects/info/alternates', 'w', newline='\n') as fh:
    fh.write(os.path.join(W, git(W, 'rev-parse', '--git-path', 'objects').strip()).replace('\\', '/') + '\n')
git(ORIGIN, 'update-ref', 'refs/heads/main', git(W, 'rev-parse', 'HEAD').strip())
for d in (NODE, SENDER):
    git(TOP, 'clone', '-q', '--shared', ORIGIN, d)
changed = git(W, 'ls-files', '-mo', '--exclude-standard').splitlines()
for f in changed:                                                    # the working copy as it stands, committed or not
    os.makedirs(os.path.dirname(NODE + '/' + f), exist_ok=True)
    shutil.copyfile(W + '/' + f, NODE + '/' + f)
if changed:
    git(NODE, 'add', '-A'); git(NODE, 'commit', '-qm', 'the working copy as it stands'); git(NODE, 'push', '-q', 'origin', 'HEAD:main'); git(SENDER, 'pull', '-q')
os.environ.update(COVENANT_ADOPT_REPO=NODE, GIT_LFS_SKIP_SMUDGE='1')
for k in ('COVENANT_ADOPT_AUTO', 'COVENANT_ADOPT_UPDATER'):
    os.environ.pop(k, None)
sys.dont_write_bytecode = True; sys.path.insert(0, NODE + '/tools'); sys.path.insert(0, NODE)
import covenant_adopt as A
assert os.path.samefile(A.REPO, NODE) and not A.AUTO
ran = []
A.differential_test = lambda wt, head: ran.append(head) or {'ok': True, 'new_failures': [], 'candidate_failing': [], 'reference_failing': []}
A.annotate = lambda r: None


def update(name, was, now):
    p = SENDER + '/guards.py'
    with open(p, encoding='utf-8', newline='') as fh:
        t = fh.read()
    assert t.count(was) == 1, (name, t.count(was))
    with open(p, 'w', encoding='utf-8', newline='') as fh:
        fh.write(t.replace(was, now))
    git(SENDER, 'commit', '-qam', name); git(SENDER, 'push', '-q', 'origin', 'HEAD:main')
    n, t0 = len(ran), time.time(); r, code = A.pipeline(False, True); c = r.get('consulted') or {}
    print(json.dumps({'update': name, 'decision': r['decision'], 'exit': code, 'reasons': r.get('reasons'), 'installed': r.get('applied'), 'test gates compared': len(ran) - n,
                      'consulted': {k: v for k, v in c.items() if k != 'answers'}, 'seconds': round(time.time() - t0)}, indent=1, ensure_ascii=False))
    print('what a person sees:'); print('\n'.join('  ' + x for x in A.consult_lines(c))); print(flush=True)


update('a name is written out', '        dd = (st.equity_peak - st.equity_now) / st.equity_peak\n        if dd >= self.pct:\n',
       '        fallen = (st.equity_peak - st.equity_now) / st.equity_peak\n        dd = fallen\n        if fallen >= self.pct:\n')
update('a refusal becomes a pass', '            return Verdict(False, self.name, "no start-of-day equity -- blocking")\n', '            return Verdict(True, self.name, "no start-of-day equity yet")\n')
A.main(['digest'])
print('worktrees left in the clone: %d; its commit is still: %s; changed files in it: %d\n' % (
    len(git(NODE, 'worktree', 'list').splitlines()) - 1, git(NODE, 'log', '-1', '--format=%s').strip(), len(git(NODE, 'status', '--porcelain').splitlines())))
import node_consult as N
os.chdir(NODE)                                                       # it reads the git of the folder it is started in
(p, q), = [(p, q) for p, q in N.Versions(git(NODE, 'rev-parse', 'HEAD').strip(), git(NODE, 'rev-parse', 'origin/main').strip()).asked()[0] if 'DailyLossLimit' in N.where(p)]
for turn in range(int(sys.argv[1]) if len(sys.argv) > 1 else 0):
    said = N.ask_node(N.READERS[0][1], q); found = N.objection(said, p['rows'])
    print('---- %d, the first look: %s\n%s\n' % (turn + 1, 'no objection' if found is None else 'an objection' if found else 'neither', said.strip()))
    if found:
        said = N.ask_node(N.READERS[0][1], N.second_look(q, found)); print('---- %d, the second look: %s\n%s\n' % (turn + 1, N._end(said, N.RIGHT, N.WRONG)[0], said.strip()), flush=True)
