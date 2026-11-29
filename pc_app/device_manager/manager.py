"""Manages ESP32-C3 bot WebSocket session, OLED command dispatch, and dashboard live events."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket
from pydantic import BaseModel, Field

from pc_app.config.settings import ConfigManager

logger = logging.getLogger("c3bot.device_manager")

VALID_VIEWS = {"face", "clock", "timer", "music", "text", "loading", "alarm"}
VALID_EXPRESSIONS = {
    "idle",
    "listening",
    "thinking",
    "speaking",
    "happy",
    "love",
    "sad",
    "angry",
    "surprised",
    "confused",
    "sleeping",
    "error",
}
VALID_GESTURES = {"none", "wink", "look_left", "look_right", "look_up", "look_down", "nod"}
VALID_GIMMICKS = {
    "none",
    "heart_pop",
    "confetti_sparkles",
    "matrix_rain",
    "glitch",
    "sleep_yawn",
    "starry_eyes",
    "dizzy_spin",
    "pet_happy",
}


class OledState(BaseModel):
    view: str = "face"
    expr: str = "idle"
    gesture: str = "none"
    gimmick: str = "none"
    text: str = ""
    duration_ms: int = 0
    brightness: int = 200
    animation_speed: float = 1.0
    idle_face: str = "idle"
    sleep_timeout_sec: int = 120
    clock_text: str = ""
    date_text: str = ""
    timers: list[dict[str, Any]] = Field(default_factory=list)
    music: dict[str, Any] = Field(default_factory=dict)
    updated_at: str = ""


class BotConnectionInfo(BaseModel):
    connected: bool = False
    device_id: str = "esp32c3-bot"
    ip: str = ""
    rssi: int | None = None
    firmware_version: str = ""
    mic_active: bool = False
    ptt_pressed: bool = False
    last_seen: str = ""
    acks_received: int = 0
    commands_sent: int = 0


class DeviceManager:
    """Coordinates ESP32-C3 WebSocket link, OLED commands, and dashboard clients."""

    def __init__(self, config: ConfigManager) -> None:
        self.config = config
        self.bot_ws: WebSocket | None = None
        self.dashboard_clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()
        oled_cfg = config.runtime.oled
        self.oled_state = OledState(
            expr=oled_cfg.idle_face,
            idle_face=oled_cfg.idle_face,
            brightness=oled_cfg.brightness,
            animation_speed=oled_cfg.animation_speed,
            sleep_timeout_sec=oled_cfg.sleep_timeout_sec,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )
        self.bot_info = BotConnectionInfo()

    async def register_bot(self, ws: WebSocket, ip: str, metadata: dict[str, Any] | None = None) -> None:
        async with self._lock:
            self.bot_ws = ws
            self.bot_info.connected = True
            self.bot_info.ip = ip
            self.bot_info.last_seen = datetime.now(timezone.utc).isoformat()
            if metadata:
                self.bot_info.device_id = str(metadata.get("device_id", self.bot_info.device_id))
                self.bot_info.rssi = metadata.get("rssi", self.bot_info.rssi)
                self.bot_info.firmware_version = str(
                    metadata.get("firmware_version", self.bot_info.firmware_version)
                )
        logger.info("ESP32-C3 bot connected from %s (%s)", ip, self.bot_info.device_id)
        await self.push_oled_config()
        await self.broadcast_dashboard("bot_status", self.bot_info.model_dump())

    async def unregister_bot(self, ws: WebSocket) -> None:
        async with self._lock:
            if self.bot_ws is ws:
                self.bot_ws = None
                self.bot_info.connected = False
                self.bot_info.mic_active = False
                self.bot_info.ptt_pressed = False
        logger.info("ESP32-C3 bot disconnected")
        await self.broadcast_dashboard("bot_status", self.bot_info.model_dump())

    def update_bot_heartbeat(self, payload: dict[str, Any]) -> None:
        self.bot_info.last_seen = datetime.now(timezone.utc).isoformat()
        if "rssi" in payload:
            self.bot_info.rssi = payload["rssi"]
        if "firmware_version" in payload:
            self.bot_info.firmware_version = str(payload["firmware_version"])

    def record_ack(self, cmd_id: str) -> None:
        self.bot_info.acks_received += 1
        logger.debug("ESP32-C3 ACK received for %s", cmd_id)

    async def register_dashboard(self, ws: WebSocket) -> None:
        await ws.accept()
        self.dashboard_clients.add(ws)
        await ws.send_json(
            {
                "type": "snapshot",
                "data": {
                    "bot_status": self.bot_info.model_dump(),
                    "oled_state": self.oled_state.model_dump(),
                },
            }
        )

    def unregister_dashboard(self, ws: WebSocket) -> None:
        self.dashboard_clients.discard(ws)

    async def broadcast_dashboard(self, event_type: str, data: Any) -> None:
        if not self.dashboard_clients:
            return
        dead: list[WebSocket] = []
        message = {"type": event_type, "data": data}
        for client in list(self.dashboard_clients):
            try:
                await client.send_json(message)
            except Exception:
                dead.append(client)
        for client in dead:
            self.dashboard_clients.discard(client)

    async def _send_to_bot(self, payload: dict[str, Any]) -> bool:
        if self.bot_ws is None:
            return False
        try:
            await self.bot_ws.send_json(payload)
            self.bot_info.commands_sent += 1
            return True
        except Exception as exc:
            logger.warning("Failed sending command to ESP32-C3: %s", exc)
            return False

    async def send_oled_command(
        self,
        view: str | None = None,
        expr: str | None = None,
        gesture: str | None = None,
        gimmick: str | None = None,
        text: str | None = None,
        duration_ms: int = 0,
    ) -> OledState:
        if view and view in VALID_VIEWS:
            self.oled_state.view = view
        if expr and expr in VALID_EXPRESSIONS:
            self.oled_state.expr = expr
        if gesture and gesture in VALID_GESTURES:
            self.oled_state.gesture = gesture
        elif gesture is None:
            self.oled_state.gesture = "none"
        if gimmick and gimmick in VALID_GIMMICKS:
            self.oled_state.gimmick = gimmick
        elif gimmick is None:
            self.oled_state.gimmick = "none"
        if text is not None:
            self.oled_state.text = text[:160]
        self.oled_state.duration_ms = max(0, duration_ms)
        self.oled_state.updated_at = datetime.now(timezone.utc).isoformat()

        cmd = {
            "type": "oled_cmd",
            "cmd_id": f"oled-{uuid.uuid4().hex[:8]}",
            "view": self.oled_state.view,
            "expr": self.oled_state.expr,
            "gesture": self.oled_state.gesture,
            "gimmick": self.oled_state.gimmick,
            "text": self.oled_state.text,
            "duration_ms": self.oled_state.duration_ms,
        }
        await self._send_to_bot(cmd)
        await self.broadcast_dashboard("oled_state", self.oled_state.model_dump())
        return self.oled_state

    async def push_oled_config(self) -> OledState:
        oled_cfg = self.config.runtime.oled
        self.oled_state.brightness = oled_cfg.brightness
        self.oled_state.animation_speed = oled_cfg.animation_speed
        self.oled_state.idle_face = oled_cfg.idle_face
        self.oled_state.sleep_timeout_sec = oled_cfg.sleep_timeout_sec
        self.oled_state.updated_at = datetime.now(timezone.utc).isoformat()

        await self._send_to_bot(
            {
                "type": "oled_config",
                "cmd_id": f"cfg-{uuid.uuid4().hex[:8]}",
                "brightness": oled_cfg.brightness,
                "animation_speed": oled_cfg.animation_speed,
                "idle_face": oled_cfg.idle_face,
                "sleep_timeout_sec": oled_cfg.sleep_timeout_sec,
                "show_clock_on_idle": oled_cfg.show_clock_on_idle,
            }
        )
        await self.broadcast_dashboard("oled_state", self.oled_state.model_dump())
        return self.oled_state

    async def send_clock_sync(self, clock_text: str, date_text: str, clock_24h: bool) -> None:
        self.oled_state.clock_text = clock_text
        self.oled_state.date_text = date_text
        await self._send_to_bot(
            {
                "type": "clock_sync",
                "time": clock_text,
                "date": date_text,
                "clock_24h": clock_24h,
            }
        )

    async def send_timer_sync(self, timers: list[dict[str, Any]]) -> None:
        self.oled_state.timers = timers
        await self._send_to_bot({"type": "timer_sync", "timers": timers})
        await self.broadcast_dashboard("oled_state", self.oled_state.model_dump())

    async def send_music_sync(self, music_state: dict[str, Any]) -> None:
        self.oled_state.music = music_state
        await self._send_to_bot({"type": "music_sync", "music": music_state})
        await self.broadcast_dashboard("oled_state", self.oled_state.model_dump())

    async def push_voice_config(self) -> None:
        v = self.config.runtime.voice
        await self._send_to_bot(
            {
                "type": "mic_config",
                "activation_mode": v.activation_mode,
                "vad_threshold": v.vad_threshold,
            }
        )
