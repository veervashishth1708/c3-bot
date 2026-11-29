"""Handles YouTube & Spotify search, Windows media playback controls, and speaker device selection."""

from __future__ import annotations

import asyncio
import ctypes
import logging
import subprocess
import webbrowser
from typing import Any

import httpx

from pc_app.config.settings import ConfigManager
from pc_app.device_manager.manager import DeviceManager
from pc_app.text_to_speech.tts import WindowsAudioPlayer

logger = logging.getLogger("c3bot.music")

# Windows Virtual-Key codes for system-wide media control (Spotify / Browser / Media Player)
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3


def _send_media_key(vk_code: int) -> None:
    try:
        ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk_code, 0, 2, 0)
    except Exception as exc:
        logger.debug("Media key %s failed: %s", vk_code, exc)


class MusicManager:
    """Manages YouTube/Spotify search, Windows playback, and speaker metadata sync."""

    def __init__(self, config: ConfigManager, devices: DeviceManager) -> None:
        self.config = config
        self.devices = devices
        self._spotify_token: str = ""
        self._spotify_token_exp: float = 0.0
        self._player_proc: subprocess.Popen[bytes] | None = None
        self.state: dict[str, Any] = {
            "playing": False,
            "provider": "youtube",
            "title": "Nothing playing",
            "artist": "",
            "url": "",
            "speaker": config.runtime.speaker_device,
            "volume": config.runtime.volume,
        }

    def get_state(self) -> dict[str, Any]:
        self.state["speaker"] = self.config.runtime.speaker_device
        self.state["volume"] = self.config.runtime.volume
        return dict(self.state)

    def list_speakers(self) -> list[str]:
        return WindowsAudioPlayer.list_output_devices()

    async def select_speaker(self, speaker_name: str) -> dict[str, Any]:
        self.config.update_runtime({"speaker_device": speaker_name})
        self.state["speaker"] = speaker_name
        await self.devices.broadcast_dashboard("music", self.get_state())
        return self.get_state()

    async def search(self, query: str, provider: str = "youtube", limit: int = 5) -> list[dict[str, str]]:
        if provider == "spotify" and self.config.env.spotify_client_id and self.config.env.spotify_client_secret:
            res = await self._search_spotify(query, limit)
            if res:
                return res
        return await self._search_youtube(query, limit)

    async def play_query(self, query: str, provider: str = "youtube") -> dict[str, Any]:
        results = await self.search(query, provider=provider, limit=1)
        if not results:
            return {"ok": False, "message": f"Could not find '{query}' on {provider}."}
        track = results[0]
        return await self.play_track(track)

    async def play_track(self, track: dict[str, str]) -> dict[str, Any]:
        url = track.get("url", "")
        self.state.update(
            {
                "playing": True,
                "provider": track.get("provider", "youtube"),
                "title": track.get("title", "Unknown Track"),
                "artist": track.get("artist", ""),
                "url": url,
            }
        )
        if url:
            try:
                await asyncio.to_thread(webbrowser.open, url)
            except Exception as exc:
                logger.warning("Failed opening track URL %s: %s", url, exc)

        await self.devices.send_music_sync(self.get_state())
        await self.devices.send_oled_command(
            view="music",
            expr="happy",
            text=f"{self.state['title']} - {self.state['artist']}".strip(" -"),
        )
        await self.devices.broadcast_dashboard("music", self.get_state())
        return {"ok": True, "track": self.get_state()}

    async def control(self, action: str, volume: int | None = None) -> dict[str, Any]:
        act = action.lower().strip()
        if act in ("play", "pause", "resume", "toggle"):
            _send_media_key(VK_MEDIA_PLAY_PAUSE)
            if act == "pause":
                self.state["playing"] = False
            elif act in ("play", "resume"):
                self.state["playing"] = True
            else:
                self.state["playing"] = not self.state["playing"]
        elif act == "stop":
            _send_media_key(VK_MEDIA_STOP)
            self.state["playing"] = False
        elif act == "next":
            _send_media_key(VK_MEDIA_NEXT_TRACK)
        elif act in ("prev", "previous"):
            _send_media_key(VK_MEDIA_PREV_TRACK)
        elif act == "mute":
            _send_media_key(VK_VOLUME_MUTE)
        elif act == "volume_up":
            _send_media_key(VK_VOLUME_UP)
            new_vol = min(100, self.config.runtime.volume + 10)
            self.config.update_runtime({"volume": new_vol})
        elif act == "volume_down":
            _send_media_key(VK_VOLUME_DOWN)
            new_vol = max(0, self.config.runtime.volume - 10)
            self.config.update_runtime({"volume": new_vol})
        elif act == "volume" and volume is not None:
            clamped = max(0, min(100, int(volume)))
            self.config.update_runtime({"volume": clamped})

        await self.devices.send_music_sync(self.get_state())
        await self.devices.broadcast_dashboard("music", self.get_state())
        return self.get_state()

    async def _search_youtube(self, query: str, limit: int) -> list[dict[str, str]]:
        def _yt() -> list[dict[str, str]]:
            import yt_dlp

            opts = {
                "quiet": True,
                "no_warnings": True,
                "extract_flat": True,
                "skip_download": True,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
                entries = info.get("entries", []) if info else []
                out: list[dict[str, str]] = []
                for e in entries:
                    vid = e.get("id", "")
                    out.append(
                        {
                            "provider": "youtube",
                            "title": str(e.get("title", "YouTube Track")),
                            "artist": str(e.get("uploader") or e.get("channel") or "YouTube"),
                            "url": e.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else ""),
                            "duration": str(e.get("duration") or ""),
                        }
                    )
                return out

        try:
            return await asyncio.to_thread(_yt)
        except Exception as exc:
            logger.warning("YouTube search failed: %s", exc)
            return [
                {
                    "provider": "youtube",
                    "title": query,
                    "artist": "YouTube Search",
                    "url": f"https://www.youtube.com/results?search_query={query.replace(' ', '+')}",
                }
            ]

    async def _search_spotify(self, query: str, limit: int) -> list[dict[str, str]]:
        import time

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                if not self._spotify_token or time.time() >= self._spotify_token_exp:
                    auth_resp = await client.post(
                        "https://accounts.spotify.com/api/token",
                        data={"grant_type": "client_credentials"},
                        auth=(self.config.env.spotify_client_id, self.config.env.spotify_client_secret),
                    )
                    auth_resp.raise_for_status()
                    tok = auth_resp.json()
                    self._spotify_token = tok["access_token"]
                    self._spotify_token_exp = time.time() + int(tok.get("expires_in", 3600)) - 30

                r = await client.get(
                    "https://api.spotify.com/v1/search",
                    headers={"Authorization": f"Bearer {self._spotify_token}"},
                    params={"q": query, "type": "track", "limit": limit},
                )
                r.raise_for_status()
                items = r.json().get("tracks", {}).get("items", [])
                return [
                    {
                        "provider": "spotify",
                        "title": t["name"],
                        "artist": ", ".join(a["name"] for a in t.get("artists", [])),
                        "url": t.get("external_urls", {}).get("spotify", ""),
                    }
                    for t in items
                ]
        except Exception as exc:
            logger.warning("Spotify search failed: %s", exc)
            return []
