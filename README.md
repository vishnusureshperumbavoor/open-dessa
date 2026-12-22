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

## Demo

![Open-dessa live demo](https://github.com/vishnusureshperumbavoor/open-dessa/releases/download/demo-v1/open-dessa-demo.mp4)

*Live full-duplex conversation with Moshi (mixed mic + AI audio, captions appear as spoken).*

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
  Moshi hearing you talk over it.
- The stock Moshi server serializes sessions with a lock — one conversation
  at a time. The bridge enforces this locally too: a second tab/session is
  rejected immediately with an "already active" message instead of queueing.
  Fine for demos; production needs a session-per-request server.
- UI state is backend-driven and debounced: `listening` while your mic
  stream is live, `speaking` only on audible reply audio, `idle` only when
  the mic stream stops — no per-chunk label flicker.

## Engine modes

| Mode | Set via | Behaviour |
|---|---|---|
| `moshi` | `OPEN_DESSA_MOSHI_URL=wss://<gpu-host>/api/chat` | Real Moshi inference on a GPU server |
| `mock` (default when no URL) | `OPEN_DESSA_MODE=mock` | Local demo responder, no GPU, no model |
| `colab` | `OPEN_DESSA_MODE=colab` | Legacy turn-based GLM-4-Voice demo via Colab MCP bridge |

## Quick start (mock, no GPU)

Prerequisites: Python 3.12 (backend venv in `.venv` with
`backend/requirements.txt` installed) and Node.js (`npm install` in the
repo root on first run).

```bash
./all_start            # backend :8000 + frontend :5173
# open http://localhost:5173 and allow microphone access
```

## Real Moshi on JarvisLabs GPU

Moshi needs a **24GB VRAM** GPU (L4/A30 class is enough; larger cards are
only needed for training). The default voice is **Moshika (female)** —
`kyutai/moshika-pytorch-bf16`; set `MOSHI_HF_REPO=kyutai/moshiko-pytorch-bf16`
for the male voice.

Preferred (no SSH needed — works even where outbound port 22 is blocked):

```bash
# 1. create a GPU container and register the startup script
jl create --gpu L4 --region IN2 --name open-dessa --yes --json
jl scripts add gpu/startup_moshi.sh --name open-dessa-moshi --json   # note the script_id

# 2. pause + resume with the script attached (it runs at every start;
#    venv + weights persist under /home, so warm resumes take ~2 min,
#    first boot downloads ~15GB of weights and takes ~10 min)
jl pause <machine_id> --yes
jl resume <machine_id> --script-id <script_id> --yes --json

# 3. point the local backend at the port-6006 HTTPS endpoint
export OPEN_DESSA_MOSHI_URL="wss://<endpoint-host>/api/chat"
./backend_start
```

The endpoint returns HTTP 502 until Moshi finishes loading — probe the
WebSocket handshake instead of assuming failure. Pause the instance when
done (`jl pause <id>`); resume returns a new machine_id but keeps the
same endpoint URL.

Alternative with SSH access: `jl run gpu/run_moshi.sh --on <machine_id> --json --yes`
runs the same server directly. Any CUDA machine works too:
`pip install moshi && moshi-server-py --host 0.0.0.0 --port 6006 --static none --hf-repo kyutai/moshika-pytorch-bf16`.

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
  `kyutai/moshika-pytorch-bf16` on first run.
- Dessa is a trademark/product of Block, Inc.; referenced for comparison only.
