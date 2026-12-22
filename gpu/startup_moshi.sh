#!/usr/bin/env bash
# JarvisLabs container startup script: install Moshi (persisted in /home venv)
# and serve it on :6006. Runs at every container start; no SSH needed.
set -uo pipefail

export HF_HOME=/home/hf-cache
mkdir -p /home/hf-cache /home/logs
LOG=/home/logs/startup.log
echo "=== startup $(date -Is) ===" >>"$LOG"

pkill -f moshi-server-py 2>/dev/null || true

VENV=/home/moshi-venv
if [ ! -x "$VENV/bin/moshi-server-py" ]; then
  echo "creating venv and installing moshi..." >>"$LOG"
  python3 -m venv "$VENV" >>"$LOG" 2>&1
  "$VENV/bin/pip" install --quiet moshi >>/home/logs/moshi-install.log 2>&1
  echo "pip install moshi exit: $?" >>"$LOG"
fi

echo "launching moshi-server-py..." >>"$LOG"
# Voice checkpoint: moshika = female voice, moshiko = male voice (both Kyutai).
MOSHI_HF_REPO="${MOSHI_HF_REPO:-kyutai/moshika-pytorch-bf16}"
setsid nohup "$VENV/bin/moshi-server-py" --host 0.0.0.0 --port 6006 --static none \
  --hf-repo "$MOSHI_HF_REPO" >>/home/logs/moshi.log 2>&1 </dev/null &
echo "launched $(date -Is)" >>"$LOG"
