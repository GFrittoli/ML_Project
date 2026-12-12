#!/usr/bin/env bash
# Keep the laptop awake while project work runs.
#
#   scripts/keep_awake.sh some command --with args   # awake until that command ends
#   scripts/keep_awake.sh                            # awake while any project job runs
#
# Uses systemd-inhibit: it asks the system "don't sleep, don't suspend on idle,
# and ignore closing the lid" until the wrapped command exits. Nothing is
# changed permanently: when the command ends, normal power settings return.
set -euo pipefail

WHAT="sleep:idle:handle-lid-switch"
WHO="ML_Project"

if [[ $# -gt 0 ]]; then
  exec systemd-inhibit --what="$WHAT" --who="$WHO" --why="running: $*" --mode=block "$@"
fi

# No command given: stay awake while any download/processing/training script runs.
PATTERN='scripts/(fetch_dma_ais|download_s1|process_scenes|detect_ships|overlay_ais|train)'
exec systemd-inhibit --what="$WHAT" --who="$WHO" --why="project jobs running" --mode=block \
  bash -c "echo 'Keeping the laptop awake while project jobs run...';
           while pgrep -f '$PATTERN' >/dev/null; do sleep 60; done;
           echo 'No project jobs left: normal sleep settings are back.'"
