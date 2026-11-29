"""TTS synthesis (edge-tts + Windows SAPI fallback), speaker playback, and notification tones."""

from __future__ import annotations

import asyncio
import ctypes
import logging
import math
import struct
import subprocess
import uuid
import wave
from pathlib import Path

from pc_app.config.settings import DATA_DIR, ConfigManager

logger = logging.getLogger("c3bot.tts")

SOUNDS_DIR = DATA_DIR / "sounds"


def _write_tone_wav(path: Path, notes: list[tuple[float, float]], sample_rate: int = 22050) -> None:
    """Synthesize a clean multi-note chime/alarm WAV file without external tools."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = bytearray()
    for freq, dur in notes:
        total = int(sample_rate * dur)
        for i in range(total):
            t = i / sample_rate
            fade_in = min(1.0, i / (sample_rate * 0.015))
            fade_out = min(1.0, (total - i) / (sample_rate * 0.03))
            env = fade_in * fade_out
            val = int(14000 * env * math.sin(2 * math.pi * freq * t)) if freq > 0 else 0
            frames.extend(struct.pack("<h", val))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


def ensure_default_sounds() -> dict[str, Path]:
    SOUNDS_DIR.mkdir(parents=True, exist_ok=True)
    files = {
        "chime": SOUNDS_DIR / "chime.wav",
        "timer": SOUNDS_DIR / "timer_done.wav",
        "alarm": SOUNDS_DIR / "alarm.wav",
        "reminder": SOUNDS_DIR / "reminder.wav",
    }
    if not files["chime"].exists():
        _write_tone_wav(files["chime"], [(587.3, 0.11), (880.0, 0.18)])
    if not files["timer"].exists():
        _write_tone_wav(
            files["timer"],
            [(880.0, 0.14), (0, 0.06), (880.0, 0.14), (0, 0.06), (1174.7, 0.28)],
        )
    if not files["alarm"].exists():
        _write_tone_wav(
            files["alarm"],
            [(987.8, 0.18), (784.0, 0.18), (987.8, 0.18), (784.0, 0.18), (987.8, 0.3)],
        )
    if not files["reminder"].exists():
        _write_tone_wav(files["reminder"], [(523.3, 0.12), (659.3, 0.12), (784.0, 0.22)])
    return files


class WindowsAudioPlayer:
    """Plays MP3/WAV through Windows audio output (default / paired Bluetooth speaker)."""

    def __init__(self) -> None:
        self._alias = "c3bot_audio"
        self._lock = asyncio.Lock()
        self.is_playing = False

    @staticmethod
    def list_output_devices() -> list[str]:
        """Query Windows audio playback devices via PowerShell/CIM (best effort)."""
        devices = ["Default Windows Output"]
        try:
            ps = (
                "Get-CimInstance Win32_SoundDevice | "
                "Where-Object {$_.Status -eq 'OK'} | Select-Object -ExpandProperty Name"
            )
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                text=True,
                timeout=4,
            )
            for line in res.stdout.splitlines():
                name = line.strip()
                if name and name not in devices:
                    devices.append(name)
        except Exception:
            pass
        return devices

    def _mci(self, cmd: str) -> int:
        try:
            return ctypes.windll.winmm.mciSendStringW(cmd, None, 0, None)
        except Exception:
            return -1

    async def play_file(self, path: Path, volume: int = 80) -> bool:
        if not path.exists():
            return False
        async with self._lock:
            self.is_playing = True
            alias = f"c3_{uuid.uuid4().hex[:6]}"
            try:
                def _play_sync() -> None:
                    self._mci(f'open "{path}" alias {alias}')
                    mci_vol = max(0, min(1000, int(volume * 10)))
                    self._mci(f"setaudio {alias} volume to {mci_vol}")
                    self._mci(f"play {alias} wait")
                    self._mci(f"close {alias}")

                await asyncio.to_thread(_play_sync)
                return True
            except Exception as exc:
                logger.warning("Audio playback error for %s: %s", path, exc)
                return False
            finally:
                self.is_playing = False

    def stop_all(self) -> None:
        self._mci("stop all")
        self._mci("close all")
        self.is_playing = False


class TTSManager:
    """Synthesizes speech using edge-tts with Windows SAPI offline fallback."""

    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self.player = WindowsAudioPlayer()
        self.sounds = ensure_default_sounds()
        self.tts_dir = DATA_DIR / "tts_cache"
        self.tts_dir.mkdir(parents=True, exist_ok=True)
        self.last_audio_file: Path | None = None

    async def synthesize(self, text: str) -> Path | None:
        clean = text.strip()
        if not clean:
            return None
        preferred = self.config.runtime.tts_provider

        if preferred in ("auto", "edge_tts"):
            mp3_path = await self._synthesize_edge_tts(clean)
            if mp3_path:
                self.last_audio_file = mp3_path
                return mp3_path

        wav_path = await self._synthesize_windows_sapi(clean)
        if wav_path:
            self.last_audio_file = wav_path
            return wav_path
        return None

    async def speak(self, text: str, play_on_pc: bool = True) -> Path | None:
        path = await self.synthesize(text)
        if path and play_on_pc:
            await self.player.play_file(path, volume=self.config.runtime.volume)
        return path

    async def play_sound(self, kind: str) -> None:
        sound = self.sounds.get(kind, self.sounds["chime"])
        await self.player.play_file(sound, volume=self.config.runtime.volume)

    async def _synthesize_edge_tts(self, text: str) -> Path | None:
        try:
            import edge_tts

            out = self.tts_dir / f"tts_{uuid.uuid4().hex[:8]}.mp3"
            voice = self.config.runtime.tts_voice or "en-US-AriaNeural"
            communicate = edge_tts.Communicate(text, voice)
            await communicate.save(str(out))
            self._cleanup_old_cache()
            return out if out.exists() and out.stat().st_size > 0 else None
        except Exception as exc:
            logger.debug("edge-tts unavailable/offline (%s), falling back to Windows SAPI", exc)
            return None

    async def _synthesize_windows_sapi(self, text: str) -> Path | None:
        out = self.tts_dir / f"sapi_{uuid.uuid4().hex[:8]}.wav"
        safe_text = text.replace("'", "''").replace("\n", " ")[:800]
        ps = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.SetOutputToWaveFile('{out}'); "
            f"$s.Speak('{safe_text}'); "
            "$s.Dispose()"
        )
        try:
            await asyncio.to_thread(
                subprocess.run,
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True,
                timeout=15,
                check=True,
            )
            self._cleanup_old_cache()
            return out if out.exists() and out.stat().st_size > 0 else None
        except Exception as exc:
            logger.warning("Windows SAPI TTS failed: %s", exc)
            return None

    def _cleanup_old_cache(self, keep: int = 12) -> None:
        files = sorted(self.tts_dir.glob("*.*"), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[keep:]:
            old.unlink(missing_ok=True)
