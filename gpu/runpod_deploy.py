#!/usr/bin/env python3
"""Deploy/stop the Moshi server on a Runpod GPU pod via REST API v2.

Requires RUNPOD_API_KEY in the environment (console -> Settings -> API Keys).
Never commit the key. Examples:

    python3 gpu/runpod_deploy.py --dry-run
    python3 gpu/runpod_deploy.py                      # create + wait + probe
    python3 gpu/runpod_deploy.py --status <pod_id>
    python3 gpu/runpod_deploy.py --stop <pod_id>      # stop (disk kept)
    python3 gpu/runpod_deploy.py --terminate <pod_id> # terminate (disk gone)

On success it prints the OPEN_DESSA_MOSHI_URL to export for the local backend.
"""

import argparse
import asyncio
import json
import os
import sys
import time
import urllib.error
import urllib.request

API = "https://api.runpod.io/v2"
IMAGE = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404"

# Mirrors gpu/runpod_start.sh (keep in sync).
START_COMMAND = (
    "export HF_HOME=/workspace/hf-cache PIP_CACHE_DIR=/workspace/.cache/pip; "
    "mkdir -p /workspace/logs /workspace/hf-cache; "
    "if [ ! -x /workspace/moshi-venv/bin/moshi-server-py ]; then "
    "python3 -m venv /workspace/moshi-venv && "
    "/workspace/moshi-venv/bin/pip install -q moshi >>/workspace/logs/moshi-install.log 2>&1; "
    "fi; "
    "exec /workspace/moshi-venv/bin/moshi-server-py --host 0.0.0.0 --port 6006 --static none "
    ">>/workspace/logs/moshi.log 2>&1"
)


def build_payload(name: str, gpu: str, cloud: str, disk: int) -> dict:
    return {
        "name": name,
        "image": IMAGE,
        "cloud": cloud,
        "gpu": {"id": gpu, "count": 1},
        "disk": disk,
        "ports": ["6006/http"],
        "entrypoint": ["/bin/bash", "-c"],
        "cmd": [START_COMMAND],
        "env": {"HF_HOME": "/workspace/hf-cache", "PIP_CACHE_DIR": "/workspace/.cache/pip"},
    }


def api(method: str, path: str, payload: dict | None = None) -> dict:
    key = os.environ.get("RUNPOD_API_KEY", "").strip()
    if not key:
        sys.exit(
            "RUNPOD_API_KEY is not set. Create one at "
            "https://www.runpod.io/console/settings/api-keys and export it "
            "(never commit it)."
        )
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        print(f"Runpod API {method} {path} -> HTTP {e.code}: {e.read().decode()[:500]}", file=sys.stderr)
        raise SystemExit(1)


async def probe_host(host: str) -> bool:
    import websockets

    try:
        async with websockets.connect(
            f"wss://{host}/api/chat", open_timeout=15, ping_interval=None, ping_timeout=None
        ) as ws:
            msg = await asyncio.wait_for(ws.recv(), timeout=20)
            return msg == b"\x00"
    except Exception:
        return False


async def wait_for_moshi(pod_id: str, wait_minutes: int) -> str | None:
    """Poll pod status + WS handshake until Moshi answers. Returns proxy host."""
    candidates = []
    for cand in (pod_id, pod_id.removeprefix("pod_")):
        host = f"{cand}-6006.proxy.runpod.net"
        if host not in candidates:
            candidates.append(host)
    deadline = time.time() + wait_minutes * 60
    first = True
    while time.time() < deadline:
        pod = api("GET", f"/pods/{pod_id}")
        status = str(pod.get("status", "")).upper()
        print(f"pod status: {status}", flush=True)
        if status in ("EXITED", "TERMINATED", "ERROR", "FAILED"):
            print(f"pod ended in state {status}; check /workspace/logs/moshi.log on the pod", file=sys.stderr)
            return None
        if status == "RUNNING":
            for host in candidates:
                if await probe_host(host):
                    print(f"Moshi handshake OK via {host}", flush=True)
                    return host
            if first:
                print("pod running; waiting for Moshi server (install + weights + warmup)...", flush=True)
                first = False
        time.sleep(30)
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--name", default="open-dessa")
    ap.add_argument("--gpu", default="NVIDIA L40S", help="Runpod GPU type id (24GB+ VRAM required for Moshi)")
    ap.add_argument("--cloud", default="SECURE", choices=["SECURE", "COMMUNITY"])
    ap.add_argument("--disk", type=int, default=80)
    ap.add_argument("--wait-minutes", type=int, default=20)
    ap.add_argument("--dry-run", action="store_true", help="print the create payload and exit (no API call)")
    ap.add_argument("--status", metavar="POD_ID")
    ap.add_argument("--stop", metavar="POD_ID")
    ap.add_argument("--terminate", metavar="POD_ID")
    args = ap.parse_args()

    if args.status:
        print(json.dumps(api("GET", f"/pods/{args.status}"), indent=1)[:3000])
        return
    for flag, pod_id in (("stop", args.stop), ("terminate", args.terminate)):
        if pod_id:
            print(api("POST", f"/pods/{pod_id}/action", {"action": flag}))
            return

    payload = build_payload(args.name, args.gpu, args.cloud, args.disk)
    if args.dry_run:
        print(json.dumps(payload, indent=1))
        return

    pod = api("POST", "/pods", payload)
    pod_id = pod.get("id", "")
    print(f"created pod {pod_id} (status={pod.get('status')})", flush=True)
    host = asyncio.run(wait_for_moshi(pod_id, args.wait_minutes)) if pod_id else None
    if host:
        print("\nMoshi is up. Point the local backend at it:")
        print(f'export OPEN_DESSA_MOSHI_URL="wss://{host}/api/chat"')
        print("./backend_start")
    else:
        print(
            f"\nPod {pod_id} did not answer in time. Check /workspace/logs/moshi.log on the pod, "
            f"then: python3 gpu/runpod_deploy.py --status {pod_id}",
            file=sys.stderr,
        )
        raise SystemExit(1)


if __name__ == "__main__":
    main()
