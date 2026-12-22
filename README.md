# open-dessa

Open-source full-duplex speech-to-speech voice agent, built on Kyutai's
[Moshi](https://github.com/kyutai-labs/moshi) model. Inspired by Block's
Dessa (Oct 2026) — a full-duplex model trained only on human conversation,
whose weights and architecture have **not** been released. open-dessa
recreates the same interaction paradigm — listen and speak simultaneously,
natural interruption, ~80ms audio frames — with fully open models instead.
It is not affiliated with Block, and it is not Dessa's architecture: Moshi
uses an inner-monologue text stream alongside audio tokens, where Dessa is
speech-only.

## How it works

```
Browser (React)                      Local backend (FastAPI)              GPU server (Moshi)
PCM16 16kHz chunks ── JSON WS ──▶   moshi_bridge.py                      moshi-server-py
                                   ▸ 16k→24k resample                  ▸ Mimi codec (encode)
                                   ▸ PCM → Opus (sphn)  ── binary WS ─▶▸ 7B LM step per frame
PCM16 24kHz chunks ◀─ JSON WS ──   ◂ Opus → PCM (sphn)  ◂── binary WS ─▸ Mimi decode → Opus
transcript + agent_state ◀───────   ◂ text tokens → transcript msgs
```

- True full-duplex session: mic audio streams in while model audio streams
  out; uplink and downlink run as concurrent tasks, so barge-in works by
  Moshi hearing you talk over it (the frontend also flushes local playback
  on interrupt).
- The stock Moshi server serializes sessions with a lock — one conversation
  at a time. Fine for demos; production needs a session-per-request server.

## Engine modes

| Mode | Set via | Behaviour |
|---|---|---|
| `moshi` | `OPEN_DESSA_MOSHI_URL=wss://<gpu-host>/api/chat` | Real Moshi inference on a GPU server |
| `mock` (default when no URL) | `OPEN_DESSA_MODE=mock` | Local demo responder, no GPU, no model |
| `colab` | `OPEN_DESSA_MODE=colab` | Legacy turn-based GLM-4-Voice demo via Colab MCP bridge |

## Quick start (mock, no GPU)

```bash
./all_start            # backend :8000 + frontend :5173
# open http://localhost:5173 and allow microphone access
```

## Real Moshi on JarvisLabs GPU

```bash
# 1. create a GPU container (24GB+ VRAM required for Moshi 7B bf16; L4/A100 class)
jl create --gpu A100 --region IN2 --name open-dessa --yes --json

# 2. run the Moshi server on it (installs moshi, downloads weights on first load)
jl run gpu/run_moshi.sh --on <machine_id> --json --yes

# 3. get the HTTPS endpoint for port 6006 from `jl get <id> --json` (endpoints[0]),
#    then point the local backend at it:
export OPEN_DESSA_MOSHI_URL="wss://<endpoint-host>/api/chat"
./backend_start
```

## Real Moshi on Runpod

```bash
export RUNPOD_API_KEY=...   # console -> Settings -> API Keys; never commit it
python3 gpu/runpod_deploy.py           # creates an L40S pod (24GB+), waits for Moshi
export OPEN_DESSA_MOSHI_URL="wss://<pod-id>-6006.proxy.runpod.net/api/chat"
./backend_start
python3 gpu/runpod_deploy.py --stop <pod_id>       # stop (disk kept)
python3 gpu/runpod_deploy.py --terminate <pod_id>  # terminate (disk gone)
```

Manual console alternative: create a Pod from the `runpod/pytorch` template
with port `6006/http` exposed and this Docker command:
`bash -c "$(curl -fsSL https://raw.githubusercontent.com/vishnusureshperumbavoor/open-dessa/main/gpu/runpod_start.sh)"`
— the venv/weights persist under `/workspace` across stop/start of the same pod.

Any machine with a CUDA GPU works the same way:
`pip install moshi && moshi-server-py --host 0.0.0.0 --port 6006 --static none`.

## Environment

| Variable | Meaning |
|---|---|
| `OPEN_DESSA_MODE` | `moshi` \| `mock` \| `colab` (default: moshi if URL set, else mock) |
| `OPEN_DESSA_MOSHI_URL` | Full Moshi WS URL, or just the host (bridge appends `/api/chat`) |

`GET /api/engine/status` reports the active mode (never the URL itself).

## Limitations (honest list)

- Moshi is English-centric and text+speech; it is not Dessa's speech-only model.
- One conversation at a time (stock Moshi server lock).
- Frontend captures with ScriptProcessorNode (deprecated) at 16kHz, resampled
  to 24kHz in the bridge — fine for demos, AudioWorklet is the upgrade path.
- Mock mode proves the audio pipeline only; it generates chime tones, not speech.

## Credits / licenses

- Moshi code: MIT; Moshi weights: CC BY 4.0 — Kyutai Labs. This repo relies on
  `pip install moshi` at deploy time and downloads weights from
  `kyutai/moshiko-pytorch-bf16` on first run.
- Dessa is a trademark/product of Block, Inc.; referenced for comparison only.
