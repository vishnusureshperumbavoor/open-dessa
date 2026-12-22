"""
open-dessa duplex bridge: frontend PCM/JSON protocol <-> Moshi binary protocol.

Frontend (unchanged): audio_chunk = base64 PCM16 mono 16 kHz in, 24 kHz out.
Moshi server: binary WS, 0x01 + Opus audio / 0x02 + utf8 text tokens, 24 kHz.

Modes (OPEN_DESSA_MODE): moshi | mock | colab (legacy turn-based demo).
Default: moshi when OPEN_DESSA_MOSHI_URL is set, otherwise mock.
"""

import asyncio
import json
import os
import time
import uuid
import wave
from urllib.parse import urlparse, urlunparse

import numpy as np
from fastapi import WebSocket, WebSocketDisconnect

from audio_utils import (
    calculate_rms_level,
    decode_pcm_base64,
    encode_pcm_base64,
    generate_chime_pcm_chunks,
)

FRONTEND_RATE = 16000
MOSHI_RATE = 24000


def get_mode() -> str:
    mode = os.environ.get("OPEN_DESSA_MODE", "").strip().lower()
    if mode in ("moshi", "mock", "colab"):
        return mode
    return "moshi" if moshi_url() else "mock"


def moshi_url() -> str:
    url = os.environ.get("OPEN_DESSA_MOSHI_URL", "").strip()
    if not url:
        return ""
    url = url.rstrip("/")
    if url.endswith("/api/chat"):
        return url
    parsed = urlparse(url)
    if parsed.path in ("", "/"):
        return urlunparse(parsed._replace(path="/api/chat"))
    return url


def engine_status(connected: bool, status: str, message: str, gpu: str, model_ready: bool):
    return {
        "connected": connected,
        "status": status,
        "message": message,
        "gpu": gpu,
        "vramTotal": "",
        "modelReady": model_ready,
    }


class LinearResampler:
    """Streaming linear resampler keeping boundary samples between chunks."""

    def __init__(self, in_rate: int, out_rate: int):
        self.ratio = in_rate / out_rate
        self._tail = np.empty(0, dtype=np.float32)
        self._pos = 0.0

    def process(self, x: np.ndarray) -> np.ndarray:
        if len(x) == 0:
            return np.empty(0, dtype=np.float32)
        buf = np.concatenate((self._tail, x)) if len(self._tail) else x.astype(np.float32, copy=False)
        out = []
        pos = self._pos
        last = len(buf) - 1
        while pos < last:
            i = int(pos)
            frac = pos - i
            out.append(buf[i] * (1.0 - frac) + buf[i + 1] * frac)
            pos += self.ratio
        cut = int(pos)
        self._tail = buf[cut:].copy()
        self._pos = pos - cut
        return np.array(out, dtype=np.float32)


async def _send_state(websocket: WebSocket, state: str):
    await websocket.send_json({"type": "agent_state", "state": state})


async def _moshi_session(websocket: WebSocket, url: str):
    import sphn
    import websockets

    opus_writer = sphn.OpusStreamWriter(MOSHI_RATE)
    opus_reader = sphn.OpusStreamReader(MOSHI_RATE)
    resampler = LinearResampler(FRONTEND_RATE, MOSHI_RATE)

    text_parts: list[str] = []
    mic_buf = bytearray()
    ai_buf = bytearray()
    state = {"speaking": False, "listening": False, "muted": False, "last_audio_at": 0.0, "last_text_at": 0.0,
             "last_uplink_at": 0.0, "recording": False, "rec_id": None}

    async def flush_text():
        text = "".join(text_parts).strip()
        text_parts.clear()
        if text:
            await websocket.send_json({"type": "transcript", "sender": "agent", "text": text})

    async def start_recording():
        state["recording"] = True
        state["rec_id"] = uuid.uuid4().hex[:12]
        mic_buf.clear()
        ai_buf.clear()
        await websocket.send_json({"type": "recording_started", "id": state["rec_id"]})

    async def stop_recording():
        if not state["recording"]:
            return
        state["recording"] = False
        mic = np.frombuffer(bytes(mic_buf), dtype=np.int16)
        ai = np.frombuffer(bytes(ai_buf), dtype=np.int16)
        n = min(len(mic), len(ai))
        mixed = (
            np.clip(mic[:n].astype(np.int32) + ai[:n].astype(np.int32), -32768, 32767).astype(np.int16)
            if n
            else np.empty(0, dtype=np.int16)
        )
        rec_dir = os.path.join(os.path.dirname(__file__), "recordings")
        os.makedirs(rec_dir, exist_ok=True)
        with wave.open(os.path.join(rec_dir, f"{state['rec_id']}.wav"), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(MOSHI_RATE)
            wf.writeframes(mixed.tobytes())
        await websocket.send_json({
            "type": "recording_ready",
            "id": state["rec_id"],
            "url": f"/api/recordings/{state['rec_id']}.wav",
            "durationSec": round(n / MOSHI_RATE, 2),
        })

    async def downlink(mws):
        try:
            await _downlink_loop(mws)
        except Exception as exc:
            print(f"open-dessa downlink error: {exc!r}", flush=True)

    async def _downlink_loop(mws):
        async for msg in mws:
            if isinstance(msg, str) or not msg:
                continue
            kind = msg[0]
            if kind == 1:  # audio (Opus)
                pcm = opus_reader.append_bytes(msg[1:])
                if len(pcm) == 0 or state["muted"]:
                    continue
                pcm16 = np.clip(pcm * 32767.0, -32768, 32767).astype(np.int16)
                # Moshi emits silent padding frames continuously; only audible
                # audio counts as "speaking" (else the UI blinks state rapidly).
                if calculate_rms_level(pcm16) > 0.03:
                    if not state["speaking"]:
                        state["speaking"] = True
                        state["listening"] = False
                        await _send_state(websocket, "speaking")
                    state["last_audio_at"] = time.monotonic()
                if state["recording"]:
                    ai_buf.extend(pcm16.tobytes())
                await websocket.send_json({"type": "audio_chunk", "chunk": encode_pcm_base64(pcm16)})
            elif kind == 2:  # text token
                token = msg[1:].decode("utf-8", errors="ignore")
                if token:
                    text_parts.append(token)
                    state["last_text_at"] = time.monotonic()
                    if any(c in token for c in ".!?") or len("".join(text_parts)) >= 140:
                        await flush_text()

    async def flush_loop():
        while True:
            await asyncio.sleep(1.0)
            now = time.monotonic()
            if text_parts and now - state["last_text_at"] >= 1.2:
                await flush_text()
            if state["speaking"] and now - state["last_audio_at"] >= 4.0:
                state["speaking"] = False
                if now - state["last_uplink_at"] < 1.0:
                    # Mic still streaming: in-conversation pause -> listening, not idle.
                    state["listening"] = True
                    await _send_state(websocket, "listening")
                else:
                    state["listening"] = False
                    await _send_state(websocket, "idle")

    # ping_interval=None: JL's proxy does not answer WS pings, so the client's
    # default keepalive kills idle sessions after ~20s (reconnect loop).
    async with websockets.connect(url, max_size=2**22, ping_interval=None, ping_timeout=None) as mws:
        await websocket.send_json({
            "type": "colab_status",
            "payload": engine_status(False, "pairing", "Connecting to JarvisLabs GPU…", "Moshi on GPU", False),
        })
        # Moshi sends a b"\x00" handshake only after acquiring its single-session
        # lock; sending audio before it can be buffered/dropped behind the lock.
        handshake = await asyncio.wait_for(mws.recv(), timeout=45)
        print(f"open-dessa moshi handshake: {handshake!r}", flush=True)
        await websocket.send_json({
            "type": "colab_status",
            "payload": engine_status(True, "connected", "Moshi connected (JarvisLabs GPU)", "Moshi on GPU", True),
        })
        await _send_state(websocket, "idle")
        tasks = [asyncio.create_task(downlink(mws)), asyncio.create_task(flush_loop())]
        silence_chunks = 0
        try:
            while True:
                data = json.loads(await websocket.receive_text())
                msg_type = data.get("type")
                if msg_type == "audio_chunk":
                    pcm16 = decode_pcm_base64(data.get("chunk", ""))
                    if len(pcm16) == 0:
                        continue
                    state["last_uplink_at"] = time.monotonic()
                    if calculate_rms_level(pcm16) > 0.008:
                        silence_chunks = 0
                        if not state["speaking"] and not state["listening"]:
                            state["listening"] = True
                            await _send_state(websocket, "listening")
                    else:
                        silence_chunks += 1
                        if state["muted"] and silence_chunks >= 2:
                            state["muted"] = False
                    pcm24 = resampler.process(pcm16.astype(np.float32) / 32768.0)
                    if len(pcm24):
                        if state["recording"]:
                            mic_buf.extend(
                                np.clip(pcm24 * 32767.0, -32768, 32767).astype(np.int16).tobytes()
                            )
                        opus = opus_writer.append_pcm(pcm24)
                        if opus:
                            await mws.send(b"\x01" + opus)
                elif msg_type == "interrupt":
                    # Moshi handles barge-in natively from mic audio; locally we
                    # mute playback until the user pauses, frontend already flushed.
                    state["muted"] = True
                    silence_chunks = 0
                    state["speaking"] = False
                    await _send_state(websocket, "listening")
                elif msg_type == "record_toggle":
                    if data.get("recording"):
                        await start_recording()
                    else:
                        await stop_recording()
                elif msg_type == "text_input":
                    await websocket.send_json({
                        "type": "transcript",
                        "sender": "system",
                        "text": "Moshi mode is voice-only — use your microphone.",
                    })
                # update_settings: Moshi voice is fixed by the checkpoint; ignored.
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            try:
                await stop_recording()
            except Exception:
                pass
            try:
                await flush_text()
            except Exception:
                pass


async def _mock_session(websocket: WebSocket):
    await websocket.send_json({
        "type": "colab_status",
        "payload": engine_status(
            True, "connected",
            "Mock engine (no GPU) — set OPEN_DESSA_MOSHI_URL for real Moshi speech",
            "Local mock", True,
        ),
    })
    await _send_state(websocket, "idle")
    audio_buffer = 0
    silence_frames = 0
    try:
        while True:
            data = json.loads(await websocket.receive_text())
            msg_type = data.get("type")
            if msg_type == "audio_chunk":
                pcm = decode_pcm_base64(data.get("chunk", ""))
                if calculate_rms_level(pcm) > 0.008:
                    audio_buffer += 1
                    silence_frames = 0
                    if audio_buffer == 1:
                        await _send_state(websocket, "listening")
                elif audio_buffer > 0:
                    silence_frames += 1
                if (audio_buffer >= 2 and silence_frames >= 2) or audio_buffer >= 8:
                    audio_buffer = 0
                    silence_frames = 0
                    await _send_state(websocket, "thinking")
                    await websocket.send_json({
                        "type": "transcript",
                        "sender": "agent",
                        "text": "Mock mode: pipeline works, but no model is connected. "
                                "Set OPEN_DESSA_MOSHI_URL to a Moshi server for real conversation.",
                    })
                    await _send_state(websocket, "speaking")
                    for chunk in generate_chime_pcm_chunks(duration_sec=1.2, sample_rate=24000):
                        await websocket.send_json({"type": "audio_chunk", "chunk": chunk})
                        await asyncio.sleep(0.045)
                    await _send_state(websocket, "idle")
            elif msg_type == "text_input":
                await websocket.send_json({
                    "type": "transcript",
                    "sender": "agent",
                    "text": "Mock mode is voice-only — speak into the microphone.",
                })
    except WebSocketDisconnect:
        raise


_moshi_session_lock = asyncio.Lock()


async def handle_duplex_session(websocket: WebSocket, mode: str):
    """Entry point used by main.py for moshi/mock modes."""
    try:
        if mode == "moshi":
            url = moshi_url()
            if not url:
                raise RuntimeError("OPEN_DESSA_MOSHI_URL is not set")
            if _moshi_session_lock.locked():
                await websocket.send_json({
                    "type": "colab_status",
                    "payload": engine_status(
                        False, "error",
                        "Another open-dessa session is already active — close other tabs",
                        "Moshi on GPU", False,
                    ),
                })
                await _send_state(websocket, "idle")
                return
            async with _moshi_session_lock:
                await _moshi_session(websocket, url)
        else:
            await _mock_session(websocket)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        print(f"open-dessa {mode} session error: {exc}")
        try:
            await websocket.send_json({
                "type": "colab_status",
                "payload": engine_status(False, "error", f"{mode} error: {exc}", "Not Connected", False),
            })
            await _send_state(websocket, "idle")
        except Exception:
            pass
