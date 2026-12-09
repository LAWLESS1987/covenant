#!/usr/bin/env bash
# ============================================================================
#  linux/tower_service.sh -- start a tower's node at boot, and restart it when
#  it stops answering. A510 (2026-12-01): linux/README.md's step 7, "not in
#  this repository yet", which tower F made by hand. Written from what F
#  measured: a user service that runs covenant_tower.sh start with lingering
#  on, and a 1-minute /health check that restarts the node after three misses,
#  at most once every 10 minutes. Unit names do not start with covenant-.
#
#  USAGE
#    linux/tower_service.sh install     write the three unit files; enable NOTHING (A14)
#    linux/tower_service.sh enable      enable both: the node at boot, the 1-minute check
#    linux/tower_service.sh disable     stop the check and boot start (the node keeps running)
#    linux/tower_service.sh status      what is installed, the check's state, lingering
#    linux/tower_service.sh remove      disable, move the unit files aside (deletes nothing)
#    linux/tower_service.sh check       one check: what the timer runs every minute
#
#  UNITS   tower-node.service     oneshot at boot: covenant_tower.sh start. The node
#                                 is detached; stopping the unit runs covenant_tower.sh stop.
#          tower-health.service   oneshot: tower_service.sh check
#          tower-health.timer     every minute, from 2 minutes after boot
#
#  THE CHECK. It asks covenant_tower.sh status, which reads ops/tower.env the
#  same way start does, so the check watches the node start launched. A line
#  ending "DOWN" is a miss; a recognized height reply clears the count.
#  A failed or ambiguous status command is UNKNOWN and leaves the count alone.
#  After 3 misses in a row it runs stop, then start -- unless a restart
#  happened in the last 10 minutes (a node catching up can take that long to
#  answer; restarting it again would only start the catch-up over). Every
#  miss and every restart is one line in logs/tower_watch.log.
#
#  It refuses to install where covenant_tower.sh itself refuses (no letter,
#  or a production node's letter), so the laptop's A, B and C and the main
#  PC's D are never put under it. It starts nothing at install.
#
#  User units run only while you are logged in, unless lingering is on:
#    loginctl enable-linger "$USER"
#  This script says so loudly; it does not turn lingering on for you.
#
#  For the tests: COVENANT_UNIT_DIR, COVENANT_SYSTEMCTL, COVENANT_LOGINCTL as in
#  install_timers.sh; COVENANT_TOWER_CMD replaces "bash linux/covenant_tower.sh";
#  COVENANT_NOW replaces the clock (seconds).
# ============================================================================
set -u

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
UNIT_DIR="${COVENANT_UNIT_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user}"
SYSTEMCTL="${COVENANT_SYSTEMCTL:-systemctl}"
LOGINCTL="${COVENANT_LOGINCTL:-loginctl}"
BASH_BIN="$(command -v bash)"
TOWER="${COVENANT_TOWER_CMD:-$BASH_BIN $HERE/linux/covenant_tower.sh}"
UNITS="tower-node.service tower-health.service tower-health.timer"
STATE="$HERE/logs/tower_watch.state"
WLOG="$HERE/logs/tower_watch.log"
MISSES_TO_RESTART=3
RESTART_GAP_S=600

case "$HERE" in
    *[[:space:]]*) echo "the repository path contains a space; systemd's ExecStart would split it. Move the checkout (e.g. ~/covenant)." >&2; exit 2 ;;
esac

now() { printf '%s' "${COVENANT_NOW:-$(date +%s)}"; }
wlog() { mkdir -p "$HERE/logs"; printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" >> "$WLOG"; printf '%s\n' "$1"; }

linger_check() {
    local v
    v="$("$LOGINCTL" show-user "${USER:-$(id -un)}" -p Linger --value 2>/dev/null)"
    if [ "$v" = "yes" ]; then
        echo "lingering: on (the node starts after a reboot with nobody logged in)"
    else
        echo "WARNING: lingering is OFF for ${USER:-$(id -un)} (loginctl said: ${v:-nothing})." >&2
        echo "WARNING: the node will NOT start after a reboot, and the check stops at logout. To fix: loginctl enable-linger \"\$USER\"" >&2
    fi
}

# The same refusal covenant_tower.sh makes: its status exits 2 on a missing or production letter.
tower_ok() {
    local out rc
    out="$($TOWER status 2>&1)"; rc=$?
    if [ "$rc" -eq 2 ]; then
        echo "refused: covenant_tower.sh refuses this machine's settings, so nothing is installed: $out" >&2
        return 1
    fi
    return 0
}

write_units() {
    mkdir -p "$UNIT_DIR"
    cat > "$UNIT_DIR/tower-node.service" <<EOF
# Written by linux/tower_service.sh (A510). Starts this tower's node at boot.
[Unit]
Description=Covenant tower node (linux/covenant_tower.sh)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=$HERE
ExecStart=$BASH_BIN $HERE/linux/covenant_tower.sh start
ExecStop=$BASH_BIN $HERE/linux/covenant_tower.sh stop
# the node is detached (setsid); only the launcher is this unit's main process
KillMode=process
TimeoutStartSec=2min

[Install]
WantedBy=default.target
EOF
    cat > "$UNIT_DIR/tower-health.service" <<EOF
# Written by linux/tower_service.sh (A510). One /health check; restarts the node after 3 misses.
[Unit]
Description=Covenant tower node health check

[Service]
Type=oneshot
WorkingDirectory=$HERE
ExecStart=$BASH_BIN $HERE/linux/tower_service.sh check
# a node this check starts by hand must outlive the check (the restart goes through tower-node.service when it exists)
KillMode=process
TimeoutStartSec=3min
EOF
    cat > "$UNIT_DIR/tower-health.timer" <<EOF
# Written by linux/tower_service.sh (A510). Every minute, from 2 minutes after boot.
[Unit]
Description=Covenant tower node health check, every minute

[Timer]
OnBootSec=2min
OnUnitActiveSec=1min
AccuracySec=5s

[Install]
WantedBy=timers.target
EOF
    echo "wrote $UNITS to $UNIT_DIR (none enabled by this step)"
}

do_check() {
    local out misses=0 last=0 t
    [ -f "$STATE" ] && read -r misses last < "$STATE"
    case "$misses" in ''|*[!0-9]*) misses=0 ;; esac
    case "$last" in ''|*[!0-9]*) last=0 ;; esac
    if ! out="$($TOWER status 2>&1)"; then
        wlog "status UNKNOWN: launcher status failed; no recovery or restart inferred"
        return 1
    fi
    # The launcher emits one node-status line; ambiguity is not a recovery.
    if [[ "$out" == *$'\n'* ]]; then
        wlog "status UNKNOWN: multiple status lines; no recovery or restart inferred"
        return 1
    fi
    t="$(now)"
    if grep -Eq '^[[:space:]]*node [[:alnum:]_-]+ on [^[:space:]]+: height [0-9]+ peers( |$)' <<<"$out"; then
        [ "$misses" -gt 0 ] && wlog "answered again after $misses miss(es)"
        mkdir -p "$HERE/logs"; printf '0 %s\n' "$last" > "$STATE"
        return 0
    fi
    if ! grep -Eq '^[[:space:]]*node [[:alnum:]_-]+ on [^[:space:]]+: DOWN[[:space:]]*$' <<<"$out"; then
        wlog "status UNKNOWN: unrecognized node status; no recovery or restart inferred"
        return 1
    fi
    misses=$((misses+1))
    wlog "miss $misses of $MISSES_TO_RESTART: $(printf '%s' "$out" | tail -n 1)"
    if [ "$misses" -ge "$MISSES_TO_RESTART" ]; then
        if [ $((t - last)) -lt "$RESTART_GAP_S" ]; then
            wlog "no restart: the last one was $((t - last)) s ago (gap $RESTART_GAP_S s)"
        else
            if [ -n "${INVOCATION_ID:-}" ] && [ -e "$UNIT_DIR/tower-node.service" ]; then
                # Under systemd, restart through the node's own unit. A node started from here would sit in
                # this oneshot check's cgroup and be killed when the check ends (tower H measured it on its first
                # real run, 2026-12-01: 0 survivors with the default KillMode, 1 with KillMode=process).
                wlog "restarting the node through tower-node.service"
                "$SYSTEMCTL" --user restart tower-node.service >> "$WLOG" 2>&1
            else
                wlog "restarting the node: stop, then start"
                $TOWER stop >> "$WLOG" 2>&1
                $TOWER start >> "$WLOG" 2>&1
            fi
            last="$t"; misses=0
        fi
    fi
    mkdir -p "$HERE/logs"; printf '%s %s\n' "$misses" "$last" > "$STATE"
    return 0
}

case "${1:-}" in
    install)
        tower_ok || exit 2
        write_units
        "$SYSTEMCTL" --user daemon-reload
        echo "Nothing is enabled. To enable:  linux/tower_service.sh enable"
        linger_check
        ;;
    enable)
        tower_ok || exit 2
        [ -e "$UNIT_DIR/tower-node.service" ] || { echo "not installed: run linux/tower_service.sh install first" >&2; exit 2; }
        "$SYSTEMCTL" --user enable tower-node.service && echo "enabled tower-node.service (starts the node at boot)"
        "$SYSTEMCTL" --user enable --now tower-health.timer && echo "enabled tower-health.timer (checks every minute)"
        linger_check
        ;;
    disable)
        "$SYSTEMCTL" --user disable --now tower-health.timer && echo "disabled tower-health.timer"
        "$SYSTEMCTL" --user disable tower-node.service && echo "disabled tower-node.service (the node keeps running; covenant_tower.sh stop stops it)"
        ;;
    status)
        for u in $UNITS; do
            if [ -e "$UNIT_DIR/$u" ]; then echo "  $u: installed, $("$SYSTEMCTL" --user is-enabled "$u" 2>/dev/null || echo unknown)"
            else echo "  $u: not installed"; fi
        done
        if [ -f "$STATE" ]; then read -r m l < "$STATE"; echo "  check: $m miss(es) in a row; last restart ${l:-0} (epoch s)"; else echo "  check: has not run"; fi
        linger_check
        ;;
    remove)
        "$SYSTEMCTL" --user disable --now tower-health.timer >/dev/null 2>&1
        "$SYSTEMCTL" --user disable tower-node.service >/dev/null 2>&1
        aside="$HERE/logs/retired-units/$(date '+%Y%m%d-%H%M%S')"
        moved=0
        for u in $UNITS; do
            [ -e "$UNIT_DIR/$u" ] || continue
            mkdir -p "$aside" && mv "$UNIT_DIR/$u" "$aside/" && moved=$((moved+1))
        done
        "$SYSTEMCTL" --user daemon-reload
        if [ "$moved" -gt 0 ]; then echo "disabled; moved $moved unit files to $aside (the node keeps running)"; else echo "nothing installed"; fi
        ;;
    check)
        do_check
        ;;
    *)
        awk 'NR > 2 && /^# ====/ { exit } NR > 2' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
        exit 2
        ;;
esac
