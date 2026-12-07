do_check() {
    local out misses=0 last=0 t
    [ -f "$STATE" ] && read -r misses last < "$STATE"
    case "$misses" in ''|*[!0-9]*) misses=0 ;; esac
    case "$last" in ''|*[!0-9]*) last=0 ;; esac
    out="$($TOWER status 2>&1)"
    t="$(now)"
    if ! grep -q 'DOWN *$' <<<"$out"; then
        [ "$misses" -gt 0 ] && wlog "answered again after $misses miss(es)"
        mkdir -p "$HERE/logs"; printf '0 %s\n' "$last" > "$STATE"
        return 0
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
