#!/usr/bin/env python3
"""Prepare review-only changes against the pinned Covenant source, never deploy.

With no arguments, reconstruct the repaired excerpts in this packet.
With --checkout PATH, verify exact Git blob IDs and emit a unified diff; do not
modify the checkout. The existing IM3 assertions remain unchanged; its injected
sink now acknowledges the simulated queue explicitly.
"""
import argparse
import difflib
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIN = 'd8cf3ecf8ed5f1ceb09afce49542f99b9692d502'
BLOBS = {
    'covenant_watchdog_guard.py': 'd6dc60b3349edfb4b215f15f3fd769ccc1d58917',
    'linux/tower_service.sh': 'd5247934f0e2333ce847f9860ab684d62f6442fb',
    'covenant_improve.py': 'efc245620c15c0b7d39d495356040e44da49909e',
    'test_im3_improve_nightly.py': 'fe204698d714530ef7a834dc0db6571b8af053b6',
}

def replace_once(s, old, new):
    if s.count(old) != 1:
        raise ValueError('expected precisely one old block: ' + repr(old[:100]))
    return s.replace(old, new, 1)


def watchdog(s):
    s = replace_once(s, '''def write_state(d):
    try:
        with open(STATE, "w", encoding="utf-8", newline="\\n") as fh:
            json.dump(d, fh, indent=1)
    except OSError:
        pass''', '''def write_state(d):
    """Persist the cooldown before any spawn; propagate failure to the guard."""
    import tempfile
    # Same directory for atomic replacement. A failed attempt leaves its pending
    # record for inspection rather than replacing the last valid cooldown.
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\\n", dir=os.path.dirname(os.path.abspath(STATE)),
        prefix="guard_state.", suffix=".pending", delete=False
    ) as fh:
        json.dump(d, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
        pending = fh.name
    os.replace(pending, STATE)''')
    return replace_once(s, '''    write_state(state)                     # BEFORE the spawn: a guard that
    new_pid = revive()                     # dies mid-spawn must not retry hot''', '''    try:
        write_state(state)                 # BEFORE the spawn: cooldown is a prerequisite
    except OSError as e:
        glog(f"HOLD: watchdog cooldown not persisted ({type(e).__name__}); no revival attempted")
        return 1
    new_pid = revive()''')


def tower(s):
    return replace_once(s, '''    out="$($TOWER status 2>&1)"
    t="$(now)"
    if ! grep -q 'DOWN *$' <<<"$out"; then''', '''    if ! out="$($TOWER status 2>&1)"; then
        wlog "status UNKNOWN: launcher status failed; no recovery or restart inferred"
        return 1
    fi
    # The launcher emits one node-status line; ambiguity is not a recovery.
    if [[ "$out" == *$'\\n'* ]]; then
        wlog "status UNKNOWN: multiple status lines; no recovery or restart inferred"
        return 1
    fi
    t="$(now)"
    if grep -Eq '^[[:space:]]*node [[:alnum:]_-]+ on [^[:space:]]+: height [0-9]+ peers( |$)' <<<"$out"; then''').replace('''        return 0
    fi
    misses=$((misses+1))''', '''        return 0
    fi
    if ! grep -Eq '^[[:space:]]*node [[:alnum:]_-]+ on [^[:space:]]+: DOWN[[:space:]]*$' <<<"$out"; then
        wlog "status UNKNOWN: unrecognized node status; no recovery or restart inferred"
        return 1
    fi
    misses=$((misses+1))''',1)


def improve(s):
    s = replace_once(s, '''        covenant_contact.say(body)
    except Exception as e:                                      # noqa: BLE001 -- a failed notify never fails the cycle
        say("improve: digest not delivered (%s); it is in %s" % (type(e).__name__, os.path.basename(BACKLOG)))
    return body''', '''        row = covenant_contact.say(body, why="weekly improvement candidates")
        if not isinstance(row, dict) or not row.get("id"):
            say("improve: digest not queued; contact returned no receipt")
            return False
        return True
    except Exception as e:                                      # noqa: BLE001 -- a failed notify never fails the cycle
        say("improve: digest not queued (%s)" % type(e).__name__)
        return False''')
    s = replace_once(s, '''        digest(ready[:DIGEST_CAP], say)
        emitted = min(len(ready), DIGEST_CAP)
        say("improve: weekly digest emitted (%d of %d backlog-ready)" % (emitted, len(ready)))''', '''        # A digest callback must explicitly acknowledge a successful queue write.
        # This is not evidence of receipt by the phone or by a person.
        try:
            queued = digest(ready[:DIGEST_CAP], say) is True
        except Exception as e:
            queued = False
            say("improve: digest callback failed (%s)" % type(e).__name__)
        if queued:
            emitted = min(len(ready), DIGEST_CAP)
            say("improve: weekly digest queued (%d of %d backlog-ready)" % (emitted, len(ready)))
        else:
            say("improve: weekly digest not queued; candidates remain in backlog")''')
    return s


def im3_fixture(s):
    old = 'digest=lambda top, say: digested.append(list(top)),'
    assert s.count(old) == 4, 'expected four existing IM3 sink fixtures'
    return s.replace(old, 'digest=lambda top, say: (digested.append(list(top)) or True),')


def full_tower(s):
    s = tower(s)
    return replace_once(s, '''#  ending "DOWN" is a miss; anything else is an answer and clears the count.''', '''#  ending "DOWN" is a miss; a recognized height reply clears the count.
#  A failed or ambiguous status command is UNKNOWN and leaves the count alone.''')

TRANSFORMS = {
    'covenant_watchdog_guard.py': watchdog,
    'linux/tower_service.sh': full_tower,
    'covenant_improve.py': improve,
    'test_im3_improve_nightly.py': im3_fixture,
}

def git_blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--checkout', type=Path)
    a = p.parse_args()
    if a.checkout is None:
        for name, transform in [('watchdog.py', watchdog), ('tower.sh', tower), ('improve.py', improve)]:
            source = (HERE / 'as-written' / name).read_text()
            (HERE / 'repaired' / name).write_text(transform(source))
        return
    changes = []
    for path, f in TRANSFORMS.items():
        raw = (a.checkout / path).read_bytes()
        if git_blob(raw) != BLOBS[path]:
            raise SystemExit(f'Hold: {path} does not match pinned blob {BLOBS[path]}; review a new base.')
        old = raw.decode('utf-8')
        new = f(old)
        changes.extend(difflib.unified_diff(old.splitlines(True), new.splitlines(True), 'a/'+path, 'b/'+path))
    print(''.join(changes), end='')

if __name__ == '__main__':
    main()
