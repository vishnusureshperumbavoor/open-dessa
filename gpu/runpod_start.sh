#!/usr/bin/env bash
# Moshi server entrypoint for a Runpod pod (manual/console use).
# Pod docker command:  bash -c "$(curl -fsSL https://raw.githubusercontent.com/vishnusureshperumbavoor/open-dessa/main/gpu/runpod_start.sh)"
# Expose port 6006/http on the pod. State persists under /workspace
# (pod volume disk survives stop/start of the same pod).
set -uo pipefail

export HF_HOME=/workspace/hf-cache
export PIP_CACHE_DIR=/workspace/.cache/pip
mkdir -p /workspace/logs /workspace/hf-cache
LOG=/workspace/logs/startup.log
echo "=== startup $(date -Is) ===" >>"$LOG"

pkill -f moshi-server-py 2>/dev/null || true

VENV=/workspace/moshi-venv
if [ ! -x "$VENV/bin/moshi-server-py" ]; then
  echo "creating venv and installing moshi..." >>"$LOG"
  python3 -m venv "$VENV" >>"$LOG" 2>&1
  "$VENV/bin/pip" install --quiet moshi >>/workspace/logs/moshi-install.log 2>&1
  echo "pip install moshi exit: $?" >>"$LOG"
fi

echo "launching moshi-server-py..." >>"$LOG"
exec "$VENV/bin/moshi-server-py" --host 0.0.0.0 --port 6006 --static none \
  >>/workspace/logs/moshi.log 2>&1
