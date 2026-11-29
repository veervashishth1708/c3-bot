"""Converts captured WAV audio utterances to text."""

from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path
from typing import Any

import httpx

from pc_app.config.settings import ConfigManager

logger = logging.getLogger("c3bot.stt")


class SpeechToTextService:
    """Modular STT service supporting OpenAI/Groq Whisper API and local faster-whisper."""

    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self._whisper_model: Any = None

    def available_backends(self) -> dict[str, bool]:
        has_faster_whisper = False
        try:
            import faster_whisper  # noqa: F401

            has_faster_whisper = True
        except ImportError:
            pass
        return {
            "openai_whisper": bool(self.config.env.openai_api_key),
            "groq_whisper": bool(self.config.env.groq_api_key),
            "faster_whisper": has_faster_whisper,
        }

    async def transcribe(self, wav_bytes: bytes) -> dict[str, str]:
        """Return {'text': ..., 'provider': ...} or empty text with diagnostic reason."""
        preferred = self.config.runtime.stt_provider

        if preferred in ("auto", "groq") and self.config.env.groq_api_key:
            text = await self._transcribe_whisper_api(
                wav_bytes,
                url="https://api.groq.com/openai/v1/audio/transcriptions",
                api_key=self.config.env.groq_api_key,
                model="whisper-large-v3-turbo",
            )
            if text:
                return {"text": text, "provider": "groq_whisper"}

        if preferred in ("auto", "openai") and self.config.env.openai_api_key:
            base = self.config.env.openai_base_url.rstrip("/")
            text = await self._transcribe_whisper_api(
                wav_bytes,
                url=f"{base}/audio/transcriptions",
                api_key=self.config.env.openai_api_key,
                model="whisper-1",
            )
            if text:
                return {"text": text, "provider": "openai_whisper"}

        if preferred in ("auto", "faster_whisper"):
            text = await self._transcribe_faster_whisper(wav_bytes)
            if text:
                return {"text": text, "provider": "faster_whisper"}

        return {
            "text": "",
            "provider": "unconfigured",
            "error": "No STT provider configured. Set GROQ_API_KEY, OPENAI_API_KEY, install faster-whisper, or use dashboard browser speech/text input.",
        }

    async def _transcribe_whisper_api(
        self, wav_bytes: bytes, url: str, api_key: str, model: str
    ) -> str:
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {api_key}"},
                    data={"model": model},
                    files={"file": ("speech.wav", wav_bytes, "audio/wav")},
                )
                resp.raise_for_status()
                return str(resp.json().get("text", "")).strip()
        except Exception as exc:
            logger.warning("Cloud Whisper STT failed (%s): %s", url, exc)
            return ""

    async def _transcribe_faster_whisper(self, wav_bytes: bytes) -> str:
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            return ""

        def _run_sync() -> str:
            if self._whisper_model is None:
                self._whisper_model = WhisperModel(
                    self.config.env.stt_model, device="cpu", compute_type="int8"
                )
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                tf.write(wav_bytes)
                tmp_path = Path(tf.name)
            try:
                segments, _ = self._whisper_model.transcribe(str(tmp_path), beam_size=1)
                return " ".join(seg.text.strip() for seg in segments).strip()
            finally:
                tmp_path.unlink(missing_ok=True)

        try:
            return await asyncio.to_thread(_run_sync)
        except Exception as exc:
            logger.warning("faster-whisper failed: %s", exc)
            return ""
