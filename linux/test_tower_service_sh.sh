#!/usr/bin/env bash
# Exercises linux/tower_service.sh (A510) in a throwaway copy. systemctl, loginctl and the tower launcher are
# replaced by loggers, so nothing is installed, enabled, started or stopped on this machine. systemd-analyze (when
# present) checks the generated units. Usage: bash linux/test_tower_service_sh.sh <repo root>
set -u
# A514 on CI (2026-12-02): GitHub's runner is itself a systemd service, so INVOCATION_ID is set in every job and the
# check took its systemd restart path in the PLAIN cases below. Each case sets its own environment: the plain ones
# run without it, and the systemd case sets it explicitly (INVOCATION_ID=test).
unset INVOCATION_ID
SRC="$1"
T="$(mktemp -d /tmp/covtsvc.XXXX)"
pass=0; fail=0
ok()  { echo "PASS  $1"; pass=$((pass+1)); }
bad() { echo "FAIL  $1"; fail=$((fail+1)); }

mkdir -p "$T/linux"
cp "$SRC/linux/tower_service.sh" "$T/linux/"
chmod -x "$T/linux/"*.sh   # as a clone of a Windows commit has them: no executable bit
CALLS="$T/systemctl_calls.log"; TCALLS="$T/tower_calls.log"
FAKE="$T/fake_systemctl"
printf '#!/usr/bin/env bash\necho "$*" >> %q\n[ "$2" = is-enabled ] && echo enabled\nexit 0\n' "$CALLS" > "$FAKE"; chmod +x "$FAKE"
LINGER="$T/linger_answer"; echo no > "$LINGER"
FAKEL="$T/fake_loginctl"; printf '#!/usr/bin/env bash\ncat %q\n' "$LINGER" > "$FAKEL"; chmod +x "$FAKEL"
# The fake launcher: status prints what $T/node_state says (UP or DOWN) and exits with $T/status_rc (0, or 2 for a
# refused letter); start and stop are logged.
echo UP > "$T/node_state"; echo 0 > "$T/status_rc"
FT="$T/fake_tower"
cat > "$FT" <<EOF
#!/usr/bin/env bash
echo "\$*" >> "$TCALLS"
if [ "\$1" = status ]; then
    if [ "\$(cat "$T/node_state")" = DOWN ]; then echo "  node E on 127.0.0.1:5100: DOWN"; else echo "  node E on 127.0.0.1:5100: height 182 peers 3"; fi
    exit "\$(cat "$T/status_rc")"
fi
exit 0
EOF
chmod +x "$FT"
U="$T/units"
S="$T/linux/tower_service.sh"
export COVENANT_UNIT_DIR="$U" COVENANT_SYSTEMCTL="$FAKE" COVENANT_LOGINCTL="$FAKEL" COVENANT_TOWER_CMD="$FT"

bash -n "$S" && ok "syntax" || bad "syntax"

# 1. install writes the three units and enables NOTHING (A14)
out="$(bash "$S" install 2>&1)"
[ -e "$U/tower-node.service" ] && [ -e "$U/tower-health.service" ] && [ -e "$U/tower-health.timer" ] && ok "install wrote 3 units" || bad "install units: $(ls "$U" 2>&1)"
grep -q "enable" "$CALLS" && bad "plain install enabled something: $(grep enable "$CALLS")" || ok "plain install enabled nothing"
grep -q -- "--user daemon-reload" "$CALLS" && ok "install reloaded the user manager" || bad "no daemon-reload"
grep -q "start\|stop" "$TCALLS" && bad "install started or stopped the node: $(cat "$TCALLS")" || ok "install did not touch the node"
ls "$U" | grep -q '^covenant-' && bad "a unit name starts with covenant- (install_timers.sh's namespace)" || ok "no covenant-* unit names"

# 2. the units say what they must
grep -q "^ExecStart=.*linux/covenant_tower.sh start$" "$U/tower-node.service" && grep -q "^ExecStop=.*linux/covenant_tower.sh stop$" "$U/tower-node.service" && ok "node unit: start at boot, stop on stop" || bad "node unit exec lines"
grep -q "^KillMode=process$" "$U/tower-node.service" && grep -q "^RemainAfterExit=yes$" "$U/tower-node.service" && ok "node unit: the detached node is not killed when the launcher exits" || bad "node unit KillMode/RemainAfterExit"
grep -q "^WantedBy=default.target$" "$U/tower-node.service" && ok "node unit wanted at boot" || bad "node unit WantedBy"
grep -q "^ExecStart=.*linux/tower_service.sh check$" "$U/tower-health.service" && ok "health unit runs the check" || bad "health unit exec"
grep -q "^OnUnitActiveSec=1min$" "$U/tower-health.timer" && grep -q "^OnBootSec=2min$" "$U/tower-health.timer" && ok "timer: every minute, from 2 min after boot" || bad "timer schedule"
if command -v systemd-analyze >/dev/null 2>&1; then
    v="$(systemd-analyze --user verify "$U/tower-node.service" "$U/tower-health.service" "$U/tower-health.timer" 2>&1 | grep -v -i "lingering\|bus\|not found\|No such file" )"
    [ -z "$v" ] && ok "systemd-analyze verify: clean" || echo "NOTE  systemd-analyze said: $v"
else echo "NOTE  systemd-analyze not present: units not verified by systemd"; fi

# 3. refused where covenant_tower.sh refuses (exit 2: no letter, or A-D): nothing written
U2="$T/units2"; echo 2 > "$T/status_rc"
out="$(COVENANT_UNIT_DIR="$U2" bash "$S" install 2>&1)"; rc=$?
[ "$rc" -eq 2 ] && [ ! -e "$U2/tower-node.service" ] && ok "refused install where the launcher refuses (rc 2, nothing written)" || bad "refused install: rc $rc, $(ls "$U2" 2>&1)"
out="$(bash "$S" enable 2>&1)"; rc=$?
[ "$rc" -eq 2 ] && ok "refused enable where the launcher refuses" || bad "refused enable rc $rc"
echo 0 > "$T/status_rc"

# 4. enable: boot start and the timer, lingering said aloud
: > "$CALLS"
err="$(bash "$S" enable 2>&1 >/dev/null)"
grep -q -- "--user enable tower-node.service" "$CALLS" && grep -q -- "--user enable --now tower-health.timer" "$CALLS" && ok "enable: node at boot + timer now" || bad "enable calls: $(cat "$CALLS")"
grep -q "WARNING: lingering is OFF" <<<"$err" && ok "lingering off -> warning on enable" || bad "no linger warning on enable"
echo yes > "$LINGER"
out="$(bash "$S" status 2>&1)"
grep -q "lingering: on" <<<"$out" && ! grep -q WARNING <<<"$out" && ok "lingering on -> said, no warning" || bad "linger on: $out"

# 5. the check: an answer clears; 3 misses restart (stop, then start); not again within 10 min; again after
rm -f "$T/logs/tower_watch.state"; : > "$TCALLS"
echo UP > "$T/node_state"
COVENANT_NOW=1000 bash "$S" check >/dev/null 2>&1
grep -q "^0 " "$T/logs/tower_watch.state" && ok "check: an answer -> 0 misses" || bad "check up state: $(cat "$T/logs/tower_watch.state" 2>&1)"
echo DOWN > "$T/node_state"
COVENANT_NOW=1060 bash "$S" check >/dev/null 2>&1
COVENANT_NOW=1120 bash "$S" check >/dev/null 2>&1
grep -q "^start$\|^stop$" "$TCALLS" && bad "restarted before the third miss: $(cat "$TCALLS")" || ok "two misses: no restart"
COVENANT_NOW=1180 bash "$S" check >/dev/null 2>&1
[ "$(grep -v '^status$' "$TCALLS" | tr '\n' ' ')" = "stop start " ] && ok "third miss: stop, then start" || bad "third miss calls: $(grep -v '^status$' "$TCALLS" | tr '\n' ' ')"
grep -q "restarting the node" "$T/logs/tower_watch.log" && ok "the restart is logged" || bad "restart not logged"
: > "$TCALLS"
for s in 1240 1300 1360; do COVENANT_NOW=$s bash "$S" check >/dev/null 2>&1; done
grep -q "^start$" "$TCALLS" && bad "restarted again within 10 min" || ok "three more misses within 10 min: no second restart"
grep -q "no restart: the last one was" "$T/logs/tower_watch.log" && ok "the held restart is logged with its reason" || bad "held restart not logged"
COVENANT_NOW=1800 bash "$S" check >/dev/null 2>&1
grep -q "^start$" "$TCALLS" && ok "after 10 min, a further miss restarts again" || bad "no restart after the gap: $(cat "$T/logs/tower_watch.state")"
echo UP > "$T/node_state"; : > "$TCALLS"
COVENANT_NOW=1860 bash "$S" check >/dev/null 2>&1
grep -q "^0 1800$" "$T/logs/tower_watch.state" && ok "an answer clears the misses and keeps the last restart time" || bad "state after recovery: $(cat "$T/logs/tower_watch.state")"

# 5b. A513 (2026-12-01, tower H's first real run): under systemd the restart goes through tower-node.service, so the
# node is not left in the oneshot check's cgroup to be killed when the check ends; outside systemd, stop then start.
rm -f "$T/logs/tower_watch.state"; : > "$TCALLS"; : > "$CALLS"
echo DOWN > "$T/node_state"
for s in 5000 5060 5120; do INVOCATION_ID=test COVENANT_NOW=$s bash "$S" check >/dev/null 2>&1; done
grep -q -- "--user restart tower-node.service" "$CALLS" && ! grep -q "^start$" "$TCALLS" && ok "under systemd: restart through tower-node.service, not by hand" || bad "systemd restart path: systemctl [$(tr '\n' ' ' < "$CALLS")] tower [$(grep -v '^status$' "$TCALLS" | tr '\n' ' ')]"
grep -q "^KillMode=process$" "$U/tower-health.service" && ok "health unit: a node it starts by hand outlives the check" || bad "health unit KillMode"
grep -E -q '^ +linux/tower_service\.sh ' "$SRC/linux/README.md" && bad "README runs tower_service.sh without bash (no executable bit on a Windows-made clone)" || ok "README calls tower_service.sh through bash"
echo UP > "$T/node_state"   # the checks below start from an answering node
echo "garbage here" > "$T/logs/tower_watch.state"
COVENANT_NOW=1900 bash "$S" check >/dev/null 2>&1; rc=$?
[ "$rc" -eq 0 ] && grep -q "^0 0$" "$T/logs/tower_watch.state" && ok "a garbled state file is read as zero, not a crash" || bad "garbled state: rc $rc $(cat "$T/logs/tower_watch.state")"

# 6. remove: disables, moves aside (deletes nothing), leaves other units alone
echo "# not ours" > "$U/covenant-guard.service"
: > "$CALLS"
out="$(bash "$S" remove 2>&1)"
n="$(find "$T/logs/retired-units" -type f 2>/dev/null | wc -l)"
[ "$n" -eq 3 ] && [ ! -e "$U/tower-node.service" ] && ok "remove moved the 3 units aside (retired copies kept)" || bad "remove: $n retired, $(ls "$U")"
[ -e "$U/covenant-guard.service" ] && ok "remove left a foreign unit alone" || bad "remove took a foreign unit"
grep -q -- "--user disable --now tower-health.timer" "$CALLS" && ok "remove disabled the timer" || bad "remove calls: $(cat "$CALLS")"
grep -q "^stop$" "$TCALLS" && bad "remove stopped the node" || ok "remove did not stop the node"

echo "RESULT: $pass passed, $fail failed"
rm -rf "$T"
[ "$fail" -eq 0 ]
