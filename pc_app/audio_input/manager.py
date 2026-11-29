"""Handles 16kHz 16-bit mono PCM streaming from ESP32-C3 or browser mic uploads."""

from __future__ import annotations

import io
import logging
import math
import struct
import time
import wave
from typing import Awaitable, Callable

from pc_app.config.settings import DATA_DIR, ConfigManager
from pc_app.device_manager.manager import DeviceManager

logger = logging.getLogger("c3bot.audio_input")

SAMPLE_RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2  # 16-bit PCM


def pcm_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def compute_rms(pcm_bytes: bytes) -> float:
    count = len(pcm_bytes) // 2
    if count == 0:
        return 0.0
    samples = struct.unpack(f"<{count}h", pcm_bytes[: count * 2])
    mean_sq = sum(s * s for s in samples) / count
    return math.sqrt(mean_sq)


class AudioInputManager:
    """Buffers incoming microphone PCM chunks and emits completed utterances."""

    def __init__(
        self,
        config: ConfigManager,
        devices: DeviceManager,
        on_utterance: Callable[[bytes, str], Awaitable[None]] | None = None,
    ) -> None:
        self.config = config
        self.devices = devices
        self.on_utterance = on_utterance
        self._buffer = bytearray()
        self._ptt_active = False
        self._vad_speaking = False
        self._last_voice_ts = 0.0
        self._last_level_broadcast = 0.0
        self.current_level = 0.0
        self.last_utterance_path = DATA_DIR / "last_utterance.wav"

    def set_utterance_callback(self, cb: Callable[[bytes, str], Awaitable[None]]) -> None:
        self.on_utterance = cb

    async def start_ptt(self) -> None:
        self._buffer.clear()
        self._ptt_active = True
        self.devices.bot_info.ptt_pressed = True
        self.devices.bot_info.mic_active = True
        await self.devices.send_oled_command(view="face", expr="listening", text="Listening...")
        await self.devices.broadcast_dashboard("bot_status", self.devices.bot_info.model_dump())

    async def stop_ptt(self) -> bytes | None:
        self._ptt_active = False
        self.devices.bot_info.ptt_pressed = False
        self.devices.bot_info.mic_active = False
        await self.devices.broadcast_dashboard("bot_status", self.devices.bot_info.model_dump())
        if len(self._buffer) < SAMPLE_RATE // 4:  # < 0.125s
            self._buffer.clear()
            await self.devices.send_oled_command(view="face", expr=self.config.runtime.oled.idle_face)
            return None
        wav_bytes = pcm_to_wav_bytes(bytes(self._buffer))
        self._buffer.clear()
        self._save_last(wav_bytes)
        if self.on_utterance:
            await self.on_utterance(wav_bytes, "esp32_ptt")
        return wav_bytes

    async def ingest_pcm_chunk(self, chunk: bytes) -> None:
        """Process a raw 16kHz 16-bit mono PCM chunk from ESP32-C3."""
        if not chunk:
            return
        rms = compute_rms(chunk)
        # Normalize 0..100 for dashboard meter
        self.current_level = min(100.0, round((rms / 4000.0) * 100.0, 1))
        now = time.monotonic()
        if now - self._last_level_broadcast > 0.12:
            self._last_level_broadcast = now
            await self.devices.broadcast_dashboard(
                "audio_level",
                {
                    "level": self.current_level,
                    "rms": round(rms, 1),
                    "ptt": self._ptt_active,
                    "speaking": self._vad_speaking,
                },
            )

        mode = self.config.runtime.voice.activation_mode
        if self._ptt_active or mode == "ptt":
            if self._ptt_active:
                self._buffer.extend(chunk)
            return

        # Continuous VAD / wake-word mode
        threshold = self.config.runtime.voice.vad_threshold
        silence_sec = self.config.runtime.voice.silence_timeout_ms / 1000.0
        if rms >= threshold:
            if not self._vad_speaking:
                self._vad_speaking = True
                self._buffer.clear()
                self.devices.bot_info.mic_active = True
                await self.devices.send_oled_command(view="face", expr="listening")
            self._last_voice_ts = now
            self._buffer.extend(chunk)
        elif self._vad_speaking:
            self._buffer.extend(chunk)
            if now - self._last_voice_ts >= silence_sec:
                self._vad_speaking = False
                self.devices.bot_info.mic_active = False
                wav_bytes = pcm_to_wav_bytes(bytes(self._buffer))
                self._buffer.clear()
                if len(wav_bytes) > 8000:
                    self._save_last(wav_bytes)
                    if self.on_utterance:
                        await self.on_utterance(wav_bytes, "esp32_vad")
                else:
                    await self.devices.send_oled_command(
                        view="face", expr=self.config.runtime.oled.idle_face
                    )

    async def ingest_wav_upload(self, wav_bytes: bytes, source: str = "browser_mic") -> None:
        self._save_last(wav_bytes)
        if self.on_utterance:
            await self.on_utterance(wav_bytes, source)

    def _save_last(self, wav_bytes: bytes) -> None:
        try:
            self.last_utterance_path.write_bytes(wav_bytes)
        except Exception as exc:
            logger.warning("Could not save utterance WAV: %s", exc)
