"""FastAPI router exposing all PC-hub REST endpoints."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, File, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

from pc_app.config.logging_setup import get_recent_logs
from pc_app.config.network_utils import get_lan_ips, get_primary_lan_ip

if TYPE_CHECKING:
    from pc_app.server.app import AppContainer


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    speak: bool = True
    source: str = "dashboard"


class OledCommandRequest(BaseModel):
    view: str | None = None
    expr: str | None = None
    gesture: str | None = None
    gimmick: str | None = None
    text: str | None = None
    duration_ms: int = 0


class RelayRequest(BaseModel):
    channel: int = Field(ge=0, le=4)
    action: str = Field(pattern="^(on|off|toggle)$")


class RelayRenameRequest(BaseModel):
    channel: int = Field(ge=1, le=4)
    name: str = Field(min_length=1, max_length=32)


class TimerCreateRequest(BaseModel):
    duration_sec: int = Field(ge=1, le=86400)
    label: str = "Timer"


class TimerActionRequest(BaseModel):
    action: str = Field(pattern="^(pause|resume|reset|cancel|edit)$")
    duration_sec: int | None = None
    label: str | None = None


class AlarmCreateRequest(BaseModel):
    time_hhmm: str = Field(pattern=r"^\d{2}:\d{2}$")
    label: str = "Alarm"
    repeat_days: list[str] = Field(default_factory=list)
    snooze_minutes: int = Field(default=5, ge=1, le=60)


class ReminderCreateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=120)
    remind_at: str


class MusicPlayRequest(BaseModel):
    query: str | None = None
    provider: str = "youtube"
    track: dict[str, str] | None = None


class MusicControlRequest(BaseModel):
    action: str
    volume: int | None = None


class SpeakerSelectRequest(BaseModel):
    speaker: str


def build_api_router(app_state: "AppContainer") -> APIRouter:
    router = APIRouter(prefix="/api")

    def _check_pin(x_dashboard_pin: str | None) -> None:
        pin = app_state.config.env.dashboard_pin
        if pin and x_dashboard_pin != pin:
            raise HTTPException(status_code=401, detail="Invalid dashboard PIN")

    @router.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "ok": True,
            "service": "c3bot-pc-server",
            "lan_ip": get_primary_lan_ip(),
            "port": app_state.config.env.bot_port,
            "bot_connected": app_state.devices.bot_info.connected,
            "light_node_online": app_state.smart_home.get_state()["online"],
        }

    @router.get("/state")
    async def full_state(x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        return {
            "clock": app_state.scheduler.get_clock_snapshot(),
            "bot_status": app_state.devices.bot_info.model_dump(),
            "oled_state": app_state.devices.oled_state.model_dump(),
            "smart_home": app_state.smart_home.get_state(),
            "music": app_state.music.get_state(),
            "speakers": app_state.music.list_speakers(),
            "timers": app_state.scheduler.list_timers(),
            "alarms": app_state.scheduler.list_alarms(),
            "reminders": app_state.scheduler.list_reminders(),
            "active_alarm": app_state.scheduler.active_alarm_ringing,
            "conversations": app_state.db.get_conversations(limit=40),
            "command_history": app_state.db.get_command_history(limit=30),
            "config": app_state.config.runtime.model_dump(),
            "network": {
                "lan_ips": get_lan_ips(),
                "port": app_state.config.env.bot_port,
                "dashboard_url": f"http://{get_primary_lan_ip()}:{app_state.config.env.bot_port}",
                "ws_bot_url": f"ws://{get_primary_lan_ip()}:{app_state.config.env.bot_port}/ws/bot",
            },
            "capabilities": {
                "ai_provider": app_state.ai.active_provider(),
                "stt": app_state.stt.available_backends(),
                "pin_required": bool(app_state.config.env.dashboard_pin),
            },
            "logs": get_recent_logs(80),
        }

    # === AI & Command Chat ===
    @router.post("/chat")
    async def chat(req: ChatRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        return await app_state.router.handle_command(req.text, source=req.source, speak_reply=req.speak)

    @router.delete("/chat/history")
    async def clear_history(x_dashboard_pin: str | None = Header(default=None)) -> dict[str, bool]:
        _check_pin(x_dashboard_pin)
        app_state.db.clear_conversations()
        await app_state.devices.broadcast_dashboard("conversations", [])
        return {"ok": True}

    # === Voice / Audio Input ===
    @router.post("/voice/upload")
    async def upload_voice(
        file: UploadFile = File(...),
        x_dashboard_pin: str | None = Header(default=None),
    ) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        data = await file.read()
        await app_state.audio.ingest_wav_upload(data, source="browser_upload")
        return {"ok": True, "bytes": len(data)}

    @router.post("/voice/ptt/{action}")
    async def trigger_ptt(action: str, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        if action == "start":
            await app_state.audio.start_ptt()
            return {"ok": True, "ptt": True}
        if action == "stop":
            wav = await app_state.audio.stop_ptt()
            return {"ok": True, "ptt": False, "captured_bytes": len(wav) if wav else 0}
        raise HTTPException(status_code=400, detail="Action must be start or stop")

    # === OLED Display Controls ===
    @router.post("/oled/command")
    async def oled_command(req: OledCommandRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        state = await app_state.devices.send_oled_command(
            view=req.view,
            expr=req.expr,
            gesture=req.gesture,
            gimmick=req.gimmick,
            text=req.text,
            duration_ms=req.duration_ms,
        )
        return {"ok": True, "oled_state": state.model_dump()}

    @router.post("/oled/config")
    async def oled_config(patch: dict[str, Any], x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        cfg = app_state.config.update_runtime({"oled": patch})
        state = await app_state.devices.push_oled_config()
        return {"ok": True, "oled": cfg.oled.model_dump(), "oled_state": state.model_dump()}

    # === Web Search ===
    @router.post("/search")
    async def search(req: ChatRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        res = await app_state.search.search(req.text)
        return res

    # === Music & Speakers ===
    @router.get("/music/search")
    async def music_search(q: str, provider: str = "youtube") -> dict[str, Any]:
        items = await app_state.music.search(q, provider=provider)
        return {"ok": True, "results": items}

    @router.post("/music/play")
    async def music_play(req: MusicPlayRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        if req.track:
            return await app_state.music.play_track(req.track)
        if req.query:
            return await app_state.music.play_query(req.query, provider=req.provider)
        raise HTTPException(status_code=400, detail="Provide track or query")

    @router.post("/music/control")
    async def music_control(req: MusicControlRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        state = await app_state.music.control(req.action, volume=req.volume)
        return {"ok": True, "music": state}

    @router.post("/music/speaker")
    async def music_speaker(req: SpeakerSelectRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        state = await app_state.music.select_speaker(req.speaker)
        return {"ok": True, "music": state}

    # === Smart Home (ESP8266 4CH Relay) ===
    @router.get("/smart_home")
    async def get_smart_home() -> dict[str, Any]:
        return app_state.smart_home.get_state()

    @router.post("/smart_home/relay")
    async def set_relay(req: RelayRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        return await app_state.smart_home.set_relay(req.channel, req.action)

    @router.post("/smart_home/rename")
    async def rename_relay(req: RelayRenameRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        state = await app_state.smart_home.rename_relay(req.channel, req.name)
        return {"ok": True, "state": state}

    @router.post("/smart_home/poll")
    async def poll_smart_home() -> dict[str, Any]:
        return await app_state.smart_home.poll_node()

    # === Timers / Alarms / Reminders ===
    @router.get("/timers")
    async def list_timers() -> list[dict[str, Any]]:
        return app_state.scheduler.list_timers()

    @router.post("/timers")
    async def create_timer(req: TimerCreateRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        return await app_state.scheduler.create_timer(req.duration_sec, req.label)

    @router.post("/timers/{timer_id}")
    async def update_timer(timer_id: str, req: TimerActionRequest, x_dashboard_pin: str | None = Header(default=None)) -> list[dict[str, Any]]:
        _check_pin(x_dashboard_pin)
        return await app_state.scheduler.update_timer(timer_id, req.action, req.duration_sec, req.label)

    @router.get("/alarms")
    async def list_alarms() -> list[dict[str, Any]]:
        return app_state.scheduler.list_alarms()

    @router.post("/alarms")
    async def create_alarm(req: AlarmCreateRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        return await app_state.scheduler.create_alarm(req.time_hhmm, req.label, req.repeat_days, req.snooze_minutes)

    @router.patch("/alarms/{alarm_id}")
    async def patch_alarm(alarm_id: str, patch: dict[str, Any], x_dashboard_pin: str | None = Header(default=None)) -> list[dict[str, Any]]:
        _check_pin(x_dashboard_pin)
        return await app_state.scheduler.update_alarm(alarm_id, patch)

    @router.post("/alarms/snooze")
    async def snooze_alarm(x_dashboard_pin: str | None = Header(default=None)) -> dict[str, str]:
        _check_pin(x_dashboard_pin)
        return {"message": await app_state.scheduler.snooze_alarm()}

    @router.post("/alarms/stop")
    async def stop_alarm(x_dashboard_pin: str | None = Header(default=None)) -> dict[str, str]:
        _check_pin(x_dashboard_pin)
        return {"message": await app_state.scheduler.stop_alarm()}

    @router.delete("/alarms/{alarm_id}")
    async def delete_alarm(alarm_id: str, x_dashboard_pin: str | None = Header(default=None)) -> list[dict[str, Any]]:
        _check_pin(x_dashboard_pin)
        return await app_state.scheduler.delete_alarm(alarm_id)

    @router.get("/reminders")
    async def list_reminders() -> list[dict[str, Any]]:
        return app_state.scheduler.list_reminders()

    @router.post("/reminders")
    async def create_reminder(req: ReminderCreateRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        return await app_state.scheduler.create_reminder(req.text, req.remind_at)

    @router.patch("/reminders/{reminder_id}")
    async def patch_reminder(reminder_id: str, patch: dict[str, Any], x_dashboard_pin: str | None = Header(default=None)) -> list[dict[str, Any]]:
        _check_pin(x_dashboard_pin)
        return await app_state.scheduler.update_reminder(reminder_id, patch)

    @router.delete("/reminders/{reminder_id}")
    async def delete_reminder(reminder_id: str, x_dashboard_pin: str | None = Header(default=None)) -> list[dict[str, Any]]:
        _check_pin(x_dashboard_pin)
        return await app_state.scheduler.delete_reminder(reminder_id)

    # === System & Config ===
    @router.get("/system/logs")
    async def system_logs(limit: int = 120) -> list[dict[str, str]]:
        return get_recent_logs(limit)

    @router.get("/system/config")
    async def get_config(x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        return app_state.config.runtime.model_dump()

    @router.patch("/system/config")
    async def patch_config(patch: dict[str, Any], x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        cfg = app_state.config.update_runtime(patch)
        if "oled" in patch:
            await app_state.devices.push_oled_config()
        if "voice" in patch:
            await app_state.devices.push_voice_config()
        if "timezone" in patch or "clock_24h" in patch:
            clk = app_state.scheduler.get_clock_snapshot()
            await app_state.devices.send_clock_sync(clk["time"], clk["short_date"], clk["clock_24h"])
        await app_state.devices.broadcast_dashboard("config", cfg.model_dump())
        return {"ok": True, "config": cfg.model_dump()}

    @router.post("/system/test_tts")
    async def test_tts(req: ChatRequest, x_dashboard_pin: str | None = Header(default=None)) -> dict[str, Any]:
        _check_pin(x_dashboard_pin)
        path = await app_state.tts.speak(req.text, play_on_pc=True)
        return {"ok": path is not None, "file": str(path) if path else ""}

    return router
