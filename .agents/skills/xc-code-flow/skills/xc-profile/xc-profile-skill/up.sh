#!/bin/sh
# 本机启动 OpenCode 执行器，容器里只跑网页。
set -eu
SKILL=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$SKILL/../../.." && pwd)
RUNDIR="$ROOT/.xflow/xc/xtemp/flow-console"
mkdir -p "$RUNDIR/jobs"
PIDFILE="$RUNDIR/host-runner.pid"
LOG="$RUNDIR/host-runner.log"
running=0
if [ -f "$PIDFILE" ]; then
  old=$(cat "$PIDFILE" 2>/dev/null || true)
  if [ -n "$old" ] && kill -0 "$old" 2>/dev/null; then
    running=1
    echo "本机执行器已在运行 pid $old"
  fi
fi
if [ "$running" -eq 0 ]; then
  py -3 "$SKILL/scripts/host_runner.py" >> "$LOG" 2>&1 &
  echo $! > "$PIDFILE"
  echo "本机执行器 pid $(cat "$PIDFILE")，日志 $LOG"
fi
export XC_UID="$(id -u)"
export XC_GID="$(id -g)"
exec docker compose -f "$SKILL/docker-compose.yml" up --build "$@"
