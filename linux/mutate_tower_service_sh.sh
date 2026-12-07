#!/usr/bin/env bash
# Twelve deliberate breaks of linux/tower_service.sh (A510); each must turn its check red.
# Usage: bash linux/mutate_tower_service_sh.sh <repo root>
SRC="$1"; TEST="$SRC/linux/test_tower_service_sh.sh"
run_mut() {  # name  sed-expression  expected-FAIL-text
  M="$(mktemp -d /tmp/covtsmut.XXXX)"; mkdir -p "$M/linux"
  sed "$2" "$SRC/linux/tower_service.sh" > "$M/linux/tower_service.sh"
  if cmp -s "$SRC/linux/tower_service.sh" "$M/linux/tower_service.sh"; then echo "MUTATION DID NOT APPLY: $1"; rm -rf "$M"; return; fi
  out="$(bash "$TEST" "$M" 2>&1)"
  if grep -q "FAIL  $3" <<<"$out"; then echo "CAUGHT    $1  -> $(grep -m1 "FAIL  $3" <<<"$out")"; else echo "MISSED    $1"; fi
  grep RESULT <<<"$out"
  rm -rf "$M"
}
run_mut "plain install enables the timer" 's#^        echo "Nothing is enabled. To enable:  linux/tower_service.sh enable"#        "$SYSTEMCTL" --user enable --now tower-health.timer#' "plain install enabled"
run_mut "restart on the first miss" 's#^MISSES_TO_RESTART=3$#MISSES_TO_RESTART=1#' "restarted before the third miss"
run_mut "no 10-minute gap between restarts" 's#^RESTART_GAP_S=600$#RESTART_GAP_S=0#' "restarted again within 10 min"
run_mut "remove deletes instead of moving aside" 's#mkdir -p "$aside" \&\& mv "$UNIT_DIR/$u" "$aside/"#rm -f "$UNIT_DIR/$u"#' "remove: "
run_mut "installs where the launcher refuses" 's#^    if \[ "$rc" -eq 2 \]; then$#    if false; then#' "refused install"
run_mut "the node is killed when its launcher exits" 's#^KillMode=process$#KillMode=control-group#' "node unit KillMode"
# A531 (2026-12-07): the line this mutation broke ("if ! grep -q 'DOWN *$' ..., anything else is an answer") was
# replaced by a check that recognises the launcher's height line; the same break is now made on the new line.
run_mut "a DOWN line counts as an answer" '/: height \[0-9\]+ peers/s#if grep -Eq#if true || grep -Eq#' "third miss"
run_mut "a failed status command counts as an answer" 's#^    if ! out="$($TOWER status 2>&1)"; then$#    out="$($TOWER status 2>\&1)"; if false; then#' "unreadable status (rcfail)"
run_mut "two status lines are read as one" '/if \[\[ "$out" == \*/s#.*#    if false; then#' "unreadable status (double)"
run_mut "an unrecognised line counts as a miss" '/: DOWN\[\[:space:\]\]\*\$/s#if ! grep -Eq#if false \&\& grep -Eq#' "unreadable status (odd)"
run_mut "the check restarts the node by hand under systemd" 's#if \[ -n "${INVOCATION_ID:-}" \] \&\& \[ -e "$UNIT_DIR/tower-node.service" \]; then#if false; then#' "systemd restart path"
run_mut "the health unit kills a node it starts" '/^# a node this check starts by hand/,/^KillMode=process$/{/^KillMode=process$/d}' "health unit KillMode"
