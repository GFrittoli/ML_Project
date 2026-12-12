#!/usr/bin/env bash
# Keep the laptop awake while project work runs.
#
#   scripts/keep_awake.sh some command --with args   # awake until that command ends
#   scripts/keep_awake.sh                            # awake while any project job runs
#
# Two layers, both temporary (normal settings return when this script ends):
#  - gnome-session-inhibit: GNOME may not blank/lock the screen or start its
#    own idle suspend (the screen going black after 5 minutes looks like sleep);
#  - systemd-inhibit: the system may not sleep, suspend on idle, or suspend
#    when the lid is closed.
set -euo pipefail

WHAT="sleep:idle:handle-lid-switch"
WHO="ML_Project"

# Layer 1 runs in the background; the trap stops it when this script exits.
gnome-session-inhibit --inhibit idle --inhibit suspend --app-id ML_Project \
  --reason "project jobs running" --inhibit-only &
GNOME_PID=$!
trap 'kill "$GNOME_PID" 2>/dev/null || true' EXIT

if [[ $# -gt 0 ]]; then
  systemd-inhibit --what="$WHAT" --who="$WHO" --why="running: $*" --mode=block "$@"
  exit $?
fi

# No command given: stay awake while any download/processing/training script runs.
PATTERN='scripts/(fetch_dma_ais|download_s1|process_scenes|detect_ships|overlay_ais|train)'
systemd-inhibit --what="$WHAT" --who="$WHO" --why="project jobs running" --mode=block \
  bash -c "echo 'Keeping the laptop awake while project jobs run...';
           while pgrep -f '$PATTERN' >/dev/null; do sleep 60; done;
           echo 'No project jobs left: normal sleep settings are back.'"
