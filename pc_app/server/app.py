"""Main FastAPI app wiring all PC modules, WebSocket endpoints, and mobile dashboard."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from pc_app.ai_manager.ai import AIManager
from pc_app.api.routes import build_api_router
from pc_app.audio_input.manager import AudioInputManager
from pc_app.command_router.router import CommandRouter
from pc_app.config.logging_setup import setup_logging
from pc_app.config.network_utils import get_primary_lan_ip
from pc_app.config.settings import PC_APP_DIR, ConfigManager
from pc_app.config.storage import Database
from pc_app.device_manager.manager import DeviceManager
from pc_app.music_manager.music import MusicManager
from pc_app.scheduler.scheduler import SchedulerManager
from pc_app.search_manager.search import SearchManager
from pc_app.smart_home.smart_home import SmartHomeManager
from pc_app.speech_to_text.stt import SpeechToTextService
from pc_app.text_to_speech.tts import TTSManager

logger = logging.getLogger("c3bot.server")
DASHBOARD_DIR = PC_APP_DIR / "dashboard"


class AppContainer:
    """Dependency container holding all initialized PC modules."""

    def __init__(self, db_path: Path | None = None, config_path: Path | None = None) -> None:
        self.ring_handler = setup_logging()
        self.config = ConfigManager(config_path=config_path) if config_path else ConfigManager()
        self.db = Database(db_path=db_path)
        self.devices = DeviceManager(self.config)
        self.stt = SpeechToTextService(self.config)
        self.tts = TTSManager(self.config)
        self.ai = AIManager(self.config, self.db)
        self.search = SearchManager(self.config, self.ai)
        self.music = MusicManager(self.config, self.devices)
        self.smart_home = SmartHomeManager(self.config, self.db, self.devices)
        self.scheduler = SchedulerManager(self.config, self.db, self.devices, self.tts)
        self.audio = AudioInputManager(self.config, self.devices)
        self.router = CommandRouter(
            config=self.config,
            db=self.db,
            devices=self.devices,
            ai=self.ai,
            search=self.search,
            music=self.music,
            smart_home=self.smart_home,
            scheduler=self.scheduler,
            tts=self.tts,
        )
        self.audio.set_utterance_callback(self._handle_captured_audio)

    async def _handle_captured_audio(self, wav_bytes: bytes, source: str) -> None:
        await self.devices.send_oled_command(view="face", expr="thinking", text="Transcribing...")
        stt_res = await self.stt.transcribe(wav_bytes)
        transcript = stt_res.get("text", "").strip()
        if not transcript:
            err = stt_res.get("error") or "Could not hear speech clearly."
            logger.info("STT empty (%s): %s", source, err)
            await self.devices.send_oled_command(
                view="face", expr="confused", text=err[:80], duration_ms=3000
            )
            await self.devices.broadcast_dashboard(
                "alert", {"kind": "stt", "message": err}
            )
            return

        # Optional wake-word filtering in wake_word mode
        voice_cfg = self.config.runtime.voice
        if source == "esp32_vad" and voice_cfg.activation_mode == "wake_word":
            wake = voice_cfg.wake_word.lower().strip()
            low = transcript.lower()
            if wake and wake not in low:
                logger.debug("Ignoring speech without wake word '%s': %s", wake, transcript)
                await self.devices.send_oled_command(
                    view="face", expr=self.config.runtime.oled.idle_face
                )
                return
            transcript = low.replace(wake, "", 1).strip(" ,.") or "Hello"

        await self.router.handle_command(transcript, source=source, speak_reply=True)


def create_app(db_path: Path | None = None, config_path: Path | None = None) -> FastAPI:
    container = AppContainer(db_path=db_path, config_path=config_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        loop = asyncio.get_running_loop()

        def _forward_log(entry: dict[str, str]) -> None:
            loop.call_soon_threadsafe(
                lambda: asyncio.create_task(container.devices.broadcast_dashboard("log", entry))
            )

        container.ring_handler.add_listener(_forward_log)
        container.scheduler.start()
        lan_ip = get_primary_lan_ip()
        logger.info(
            "C3Bot PC Server started on http://%s:%d (bind %s:%d)",
            lan_ip,
            container.config.env.bot_port,
            container.config.env.bot_host,
            container.config.env.bot_port,
        )
        try:
            yield
        finally:
            await container.scheduler.stop()
            container.db.close()

    app = FastAPI(
        title="ESP32-C3 Desktop AI Bot — PC Hub",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.container = container

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(build_api_router(container))

    static_dir = DASHBOARD_DIR / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/")
    async def serve_dashboard() -> FileResponse:
        return FileResponse(DASHBOARD_DIR / "index.html")

    @app.websocket("/ws/bot")
    async def ws_bot(ws: WebSocket) -> None:
        token = ws.query_params.get("token") or ws.headers.get("x-device-token") or ""
        expected = container.config.env.device_token
        if expected and token != expected:
            await ws.close(code=4401)
            return

        await ws.accept()
        client_ip = ws.client.host if ws.client else "unknown"
        await container.devices.register_bot(ws, client_ip)
        try:
            while True:
                msg = await ws.receive()
                if msg.get("bytes") is not None:
                    await container.audio.ingest_pcm_chunk(msg["bytes"])
                elif msg.get("text") is not None:
                    try:
                        data = json.loads(msg["text"])
                    except Exception:
                        continue
                    mtype = data.get("type", "")
                    if mtype == "hello":
                        await container.devices.register_bot(ws, client_ip, data)
                    elif mtype == "heartbeat":
                        container.devices.update_bot_heartbeat(data)
                        await ws.send_json({"type": "pong"})
                    elif mtype == "ptt_start":
                        await container.audio.start_ptt()
                    elif mtype == "ptt_stop":
                        await container.audio.stop_ptt()
                    elif mtype == "ack":
                        container.devices.record_ack(str(data.get("cmd_id", "")))
        except WebSocketDisconnect:
            pass
        finally:
            await container.devices.unregister_bot(ws)

    @app.websocket("/ws/dashboard")
    async def ws_dashboard(ws: WebSocket) -> None:
        await container.devices.register_dashboard(ws)
        try:
            while True:
                text = await ws.receive_text()
                if text == "ping":
                    await ws.send_text("pong")
        except WebSocketDisconnect:
            pass
        finally:
            container.devices.unregister_dashboard(ws)

    return app
