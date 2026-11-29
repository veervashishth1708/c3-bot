"""Classifies voice/text commands and orchestrates AI, Search, Music, Smart-Home, Scheduler, and OLED."""

from __future__ import annotations

import logging
import re
from typing import Any

from pc_app.ai_manager.ai import AIManager
from pc_app.config.settings import ConfigManager
from pc_app.config.storage import Database
from pc_app.device_manager.manager import VALID_EXPRESSIONS, VALID_GIMMICKS, DeviceManager
from pc_app.music_manager.music import MusicManager
from pc_app.scheduler.scheduler import (
    SchedulerManager,
    parse_alarm_hhmm,
    parse_duration_seconds,
    parse_reminder_datetime,
)
from pc_app.search_manager.search import SearchManager
from pc_app.smart_home.smart_home import SmartHomeManager
from pc_app.text_to_speech.tts import TTSManager

logger = logging.getLogger("c3bot.router")


class CommandRouter:
    """Central command pipeline connecting all PC modules and the ESP32-C3 OLED."""

    def __init__(
        self,
        config: ConfigManager,
        db: Database,
        devices: DeviceManager,
        ai: AIManager,
        search: SearchManager,
        music: MusicManager,
        smart_home: SmartHomeManager,
        scheduler: SchedulerManager,
        tts: TTSManager,
    ) -> None:
        self.config = config
        self.db = db
        self.devices = devices
        self.ai = ai
        self.search = search
        self.music = music
        self.smart_home = smart_home
        self.scheduler = scheduler
        self.tts = tts

    async def handle_command(
        self,
        text: str,
        source: str = "text",
        speak_reply: bool = True,
    ) -> dict[str, Any]:
        raw = text.strip()
        if not raw:
            return {"ok": False, "reply": "Empty command."}

        logger.info("Processing command (%s): %s", source, raw)
        await self.devices.send_oled_command(view="face", expr="thinking", text=raw[:60])

        low = raw.lower()
        intent = "ai_chat"
        module = "ai_manager"
        reply = ""
        expr = "happy"
        gesture = "none"
        gimmick = "none"
        view = "face"
        sources: list[dict[str, str]] = []
        source_type = "ai"
        extra: dict[str, Any] = {}

        # 1. Explicit OLED expression / gesture / gimmick / clock face commands
        if self._is_oled_command(low):
            intent = "oled_expression"
            module = "device_manager"
            expr, gesture, gimmick, view, reply = self._resolve_oled_command(low)
            await self.devices.send_oled_command(
                view=view, expr=expr, gesture=gesture, gimmick=gimmick, text=reply
            )

        # 2. Smart-Home light / relay commands
        elif any(
            k in low
            for k in ("light", "lights", "lamp", "relay", "strip", "appliance", "fan")
        ) and any(a in low for a in ("turn on", "turn off", "switch on", "switch off", "toggle", " on", " off")):
            intent = "smart_home"
            module = "smart_home"
            ch, act, label = self.smart_home.resolve_voice_command(raw)
            res = await self.smart_home.set_relay(ch, act)
            if res["ok"]:
                verb = "toggled" if act == "toggle" else f"turned {act}"
                reply = f"Done! I {verb} {label}."
                expr = "happy"
                gesture = "nod"
            else:
                reply = f"I couldn't reach the light controller: {res.get('error', 'unknown error')}"
                expr = "error"
            extra["smart_home"] = res

        # 3. Clock / Date query
        elif any(p in low for p in ("what time", "current time", "what's the time", "tell me the time", "what date", "what day is")):
            intent = "clock_query"
            module = "scheduler"
            clk = self.scheduler.get_clock_snapshot()
            reply = f"It is {clk['time']} on {clk['day']}, {clk['short_date']}."
            view = "clock"
            expr = "happy"
            await self.devices.send_clock_sync(clk["time"], clk["short_date"], clk["clock_24h"])

        # 4. Timers
        elif "timer" in low:
            intent = "timer"
            module = "scheduler"
            if any(k in low for k in ("cancel", "delete", "clear", "stop")) and self.scheduler.list_timers():
                first = self.scheduler.list_timers()[0]
                await self.scheduler.update_timer(first["id"], "cancel")
                reply = f"Cancelled timer {first['label']}."
            elif "pause" in low and self.scheduler.list_timers():
                first = self.scheduler.list_timers()[0]
                await self.scheduler.update_timer(first["id"], "pause")
                reply = f"Paused timer {first['label']}."
            elif "resume" in low and self.scheduler.list_timers():
                first = self.scheduler.list_timers()[0]
                await self.scheduler.update_timer(first["id"], "resume")
                reply = f"Resumed timer {first['label']}."
            else:
                secs = parse_duration_seconds(raw)
                if secs <= 0:
                    secs = 300
                t = await self.scheduler.create_timer(secs, label=f"{secs // 60}m Timer" if secs >= 60 else f"{secs}s Timer")
                mins, rem_s = divmod(secs, 60)
                human = f"{mins} minutes" if rem_s == 0 and mins > 0 else f"{secs} seconds"
                reply = f"Timer set for {human}."
                view = "timer"
                extra["timer"] = t

        # 5. Alarms
        elif "alarm" in low:
            intent = "alarm"
            module = "scheduler"
            if "snooze" in low:
                reply = await self.scheduler.snooze_alarm()
            elif "stop" in low or "dismiss" in low:
                reply = await self.scheduler.stop_alarm()
            else:
                hhmm = parse_alarm_hhmm(raw)
                if hhmm:
                    a = await self.scheduler.create_alarm(hhmm, label="Voice Alarm")
                    reply = f"Alarm set for {hhmm}."
                    extra["alarm"] = a
                else:
                    reply = "Tell me the time for the alarm, like 'Set an alarm for 7:30 AM'."
                    expr = "confused"

        # 6. Reminders
        elif low.startswith("remind me") or "reminder" in low:
            intent = "reminder"
            module = "scheduler"
            due_dt, clean_text = parse_reminder_datetime(raw, self.scheduler.local_now())
            rem = await self.scheduler.create_reminder(clean_text, due_dt.isoformat())
            reply = f"Okay, I'll remind you to {clean_text} at {due_dt.strftime('%I:%M %p').lstrip('0')}."
            extra["reminder"] = rem

        # 7. Music & Speaker Controls
        elif any(
            k in low
            for k in ("play ", "pause music", "resume music", "stop music", "next song", "next track", "previous track", "previous song", "volume up", "volume down", "spotify", "youtube")
        ):
            intent = "music"
            module = "music_manager"
            if "pause" in low:
                await self.music.control("pause")
                reply = "Music paused."
            elif "resume" in low:
                await self.music.control("resume")
                reply = "Resuming music."
            elif "stop" in low:
                await self.music.control("stop")
                reply = "Music stopped."
            elif "next" in low:
                await self.music.control("next")
                reply = "Skipping to next track."
            elif "previous" in low or "prev" in low:
                await self.music.control("previous")
                reply = "Playing previous track."
            elif "volume up" in low:
                await self.music.control("volume_up")
                reply = f"Volume increased to {self.config.runtime.volume}%."
            elif "volume down" in low:
                await self.music.control("volume_down")
                reply = f"Volume decreased to {self.config.runtime.volume}%."
            else:
                provider = "spotify" if "spotify" in low else "youtube"
                query = re.sub(r"\b(play|on youtube|on spotify|music|song)\b", "", raw, flags=re.I).strip() or "lofi chill beats"
                res = await self.music.play_query(query, provider=provider)
                if res.get("ok"):
                    t = res["track"]
                    reply = f"Playing {t['title']} via {provider}."
                    view = "music"
                    extra["track"] = t
                else:
                    reply = res.get("message", "Could not start playback.")
                    expr = "sad"

        # 8. Web Search
        elif any(
            low.startswith(p)
            for p in ("search ", "google ", "look up ", "find ", "latest ", "news ", "weather ")
        ) or any(k in low for k in ("latest news", "weather in", "github repo", "search for")):
            intent = "web_search"
            module = "search_manager"
            source_type = "web_search"
            await self.devices.send_oled_command(view="loading", expr="thinking", text="Searching web...")
            clean_q = re.sub(r"^(search(?: for)?|google|look up|find)\s+", "", raw, flags=re.I).strip()
            sres = await self.search.search(clean_q or raw)
            reply = sres["summary"]
            sources = sres["sources"]
            expr = "happy"
            extra["search"] = sres

        # 9. General AI Conversation
        else:
            intent = "ai_chat"
            module = "ai_manager"
            ai_res = await self.ai.chat(raw, save_history=False)
            reply = ai_res.reply
            expr = ai_res.expr
            gesture = ai_res.gesture
            gimmick = ai_res.gimmick
            source_type = ai_res.source_type
            extra["provider"] = ai_res.provider

        # Persist conversation & command history
        self.db.add_conversation("user", raw, intent=intent, source_type="user")
        self.db.add_conversation(
            "assistant",
            reply,
            intent=intent,
            source_type=source_type,
            sources=sources,
            expression=expr,
        )
        self.db.add_command_history(raw, intent, module, reply, source=source)

        # Update OLED speaking state -> speak -> return to requested face/view
        await self.devices.send_oled_command(
            view=view,
            expr="speaking" if speak_reply and view == "face" else expr,
            gesture=gesture,
            gimmick=gimmick,
            text=reply[:120],
        )

        if speak_reply and reply:
            await self.tts.speak(reply)
            if view == "face":
                await self.devices.send_oled_command(
                    view="face",
                    expr=expr,
                    gesture="none",
                    gimmick="none",
                    text="",
                )

        payload = {
            "ok": True,
            "transcript": raw,
            "intent": intent,
            "module": module,
            "source_type": source_type,
            "reply": reply,
            "sources": sources,
            "oled": {
                "view": view,
                "expr": expr,
                "gesture": gesture,
                "gimmick": gimmick,
            },
            **extra,
        }
        await self.devices.broadcast_dashboard("command_result", payload)
        return payload

    @staticmethod
    def _is_oled_command(low: str) -> bool:
        triggers = ("show ", "face", "wink", "gimmick", "matrix", "confetti", "dizzy", "yawn", "sleep mode")
        if any(t in low for t in triggers):
            for word in list(VALID_EXPRESSIONS) + list(VALID_GIMMICKS) + ["wink", "clock", "face", "matrix", "confetti"]:
                if word in low:
                    return True
        return False

    @staticmethod
    def _resolve_oled_command(low: str) -> tuple[str, str, str, str, str]:
        expr = "happy"
        gesture = "none"
        gimmick = "none"
        view = "face"

        if "clock" in low:
            view = "clock"
            return "idle", "none", "none", view, "Showing clock on OLED."
        if "wink" in low:
            gesture = "wink"
            return "happy", gesture, "none", "face", "Wink!"
        if "matrix" in low:
            gimmick = "matrix_rain"
            return "idle", "none", gimmick, "face", "Matrix mode activated!"
        if "confetti" in low or "party" in low:
            gimmick = "confetti_sparkles"
            return "happy", "none", gimmick, "face", "Party sparkles!"
        if "heart" in low:
            gimmick = "heart_pop"
            return "love", "none", gimmick, "face", "Sending hearts!"
        if "dizzy" in low:
            gimmick = "dizzy_spin"
            return "error", "none", gimmick, "face", "Whoa, feeling dizzy!"

        for candidate in VALID_EXPRESSIONS:
            if candidate in low:
                expr = candidate
                break
        return expr, gesture, gimmick, view, f"Showing {expr} expression."
