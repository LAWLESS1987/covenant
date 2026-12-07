import json, os, time, tempfile

def write_state(d):
    """Persist the cooldown before any spawn; propagate failure to the guard."""
    import tempfile
    # Same directory for atomic replacement. A failed attempt leaves its pending
    # record for inspection rather than replacing the last valid cooldown.
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="\n", dir=os.path.dirname(os.path.abspath(STATE)),
        prefix="guard_state.", suffix=".pending", delete=False
    ) as fh:
        json.dump(d, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
        pending = fh.name
    os.replace(pending, STATE)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    status_only = "--status" in argv

    text = ""
    try:
        with open(WD_LOG, encoding="utf-8", errors="replace") as fh:
            try:
                fh.seek(0, 2)
                fh.seek(max(0, fh.tell() - 65536))
            except OSError:
                pass
            text = fh.read()
    except OSError:
        pass
    stamp = last_stamp(text)
    gap = (time.time() - stamp) if stamp is not None else None

    pid, alive = None, False
    try:
        with open(WD_PID, encoding="utf-8") as fh:
            pid = int(fh.read().strip())
        alive = pid_alive(pid)
    except (OSError, ValueError):
        pass

    state = read_state()
    last_attempt = state.get("last_attempt_epoch")
    attempt_age = (time.time() - last_attempt) if last_attempt else None

    compiles = True
    if gap is not None and gap > GAP_DEAD_S and not alive:
        try:
            py_compile.compile(WD_SRC, doraise=True)
        except Exception as e:                              # noqa: BLE001
            compiles = False
            glog(f"WATCHDOG SOURCE BROKEN: {type(e).__name__}: {e}")

    action, why = decide(gap, GAP_DEAD_S, alive, attempt_age, COOLDOWN_S,
                         compiles)

    # What the nodes are doing, on every pass, whatever the verdict about
    # the watchdog. A guard that reports the supervisor as healthy while the
    # three things it supervises are dead is technically correct and
    # practically useless.
    up, down = node_report()
    if down:
        glog(f"NODES DOWN {down} (up {up or 'none'}) -- not this guard's to "
             f"restart; the watchdog owns that, with its 3-strike judgement")

    if action == "healthy":
        # Quiet on the console, one line in the file: a guard that logs
        # nothing cannot prove IT ran, and a dead guard beside a dead
        # watchdog is the 08-24 silence one layer up.
        glog(f"ok: {why}" + (f" | nodes up {up}" if up else " | NO node up"))
        return 0 if not down else 1
    if status_only or action in ("hold", "report-only"):
        glog(f"{action.upper()}: {why}")
        return 0 if action == "hold" else 1
    # revive
    state["last_attempt_epoch"] = time.time()
    state["attempts"] = int(state.get("attempts", 0)) + 1
    try:
        write_state(state)                 # BEFORE the spawn: cooldown is a prerequisite
    except OSError as e:
        glog(f"HOLD: watchdog cooldown not persisted ({type(e).__name__}); no revival attempted")
        return 1
    new_pid = revive()
    glog(f"REVIVED the watchdog (pid {new_pid}): {why} -- attempt "
         f"#{state['attempts']}. The revived process heals the nodes itself; "
         f"this guard touched nothing else.")
    return 0
