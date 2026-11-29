"""Manages PC clock sync, concurrent timers, repeating alarms, and time-based reminders."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from dateutil import parser as dateutil_parser

from pc_app.config.settings import ConfigManager
from pc_app.config.storage import Database, utc_now_iso
from pc_app.device_manager.manager import DeviceManager
from pc_app.text_to_speech.tts import TTSManager

logger = logging.getLogger("c3bot.scheduler")

WEEKDAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def parse_duration_seconds(text: str) -> int:
    """Parse phrases like '10 minutes', '1 hour 20 min', '45 sec' into total seconds."""
    low = text.lower()
    total = 0
    for val, unit in re.findall(r"(\d+)\s*(hours?|hrs?|hr|h|minutes?|mins?|min|m|seconds?|secs?|sec|s)\b", low):
        n = int(val)
        if unit.startswith("h"):
            total += n * 3600
        elif unit.startswith("m"):
            total += n * 60
        else:
            total += n
    if total == 0:
        m = re.search(r"\b(\d+)\b", low)
        if m:
            total = int(m.group(1)) * 60
    return max(0, total)


def parse_alarm_hhmm(text: str) -> str | None:
    low = text.lower().strip()
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", low)
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    ampm = m.group(3)
    if ampm == "pm" and hour < 12:
        hour += 12
    elif ampm == "am" and hour == 12:
        hour = 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


def parse_reminder_datetime(text: str, now: datetime) -> tuple[datetime, str]:
    """Extract target datetime and clean reminder text from 'Remind me to study at 8 PM'."""
    low = text.lower()
    rel = re.search(r"\bin\s+(\d+\s*(?:hours?|hrs?|minutes?|mins?|seconds?|secs?))\b", low)
    if rel:
        sec = parse_duration_seconds(rel.group(1))
        target = now + timedelta(seconds=sec)
        cleaned = re.sub(r"\b(?:remind me(?: to)?|in\s+\d+\s*(?:hours?|hrs?|minutes?|mins?|seconds?|secs?))\b", "", text, flags=re.I).strip(" ,.")
        return target, cleaned or text

    at_match = re.search(r"\b(at|on|tomorrow)\b(.+)$", text, flags=re.I)
    if at_match:
        time_part = at_match.group(0)
        try:
            parsed = dateutil_parser.parse(time_part, default=now.replace(second=0, microsecond=0), fuzzy=True)
            if "tomorrow" in time_part.lower() and parsed <= now:
                parsed += timedelta(days=1)
            elif parsed <= now:
                parsed += timedelta(days=1)
            cleaned = text[: at_match.start()].strip()
            cleaned = re.sub(r"^(?:remind me(?: to)?|set a reminder(?: to)?)\s*", "", cleaned, flags=re.I).strip(" ,.")
            return parsed, cleaned or text
        except Exception:
            pass

    return now + timedelta(minutes=15), re.sub(r"^(?:remind me(?: to)?)\s*", "", text, flags=re.I).strip() or text


class SchedulerManager:
    """Runs background 1-second tick loop for clock, timers, alarms, and reminders."""

    def __init__(
        self,
        config: ConfigManager,
        db: Database,
        devices: DeviceManager,
        tts: TTSManager,
    ) -> None:
        self.config = config
        self.db = db
        self.devices = devices
        self.tts = tts
        self._task: asyncio.Task[None] | None = None
        self._running = False
        self.active_alarm_ringing: dict[str, Any] | None = None
        self._tick_count = 0

    def local_now(self) -> datetime:
        tz_name = self.config.runtime.timezone
        try:
            return datetime.now(ZoneInfo(tz_name))
        except Exception:
            return datetime.now().astimezone()

    def get_clock_snapshot(self) -> dict[str, Any]:
        now = self.local_now()
        use_24h = self.config.runtime.clock_24h
        time_fmt = "%H:%M" if use_24h else "%I:%M %p"
        return {
            "time": now.strftime(time_fmt).lstrip("0") if not use_24h else now.strftime(time_fmt),
            "time_with_seconds": now.strftime("%H:%M:%S" if use_24h else "%I:%M:%S %p"),
            "date": now.strftime("%Y-%m-%d"),
            "day": now.strftime("%A"),
            "short_date": now.strftime("%a, %b %d"),
            "timezone": self.config.runtime.timezone,
            "clock_24h": use_24h,
        }

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._running = True
            self._task = asyncio.create_task(self._loop(), name="c3bot-scheduler")

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        while self._running:
            try:
                await self._tick()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("Scheduler tick error: %s", exc)
            await asyncio.sleep(1.0)

    async def _tick(self) -> None:
        self._tick_count += 1
        now = self.local_now()

        # Sync clock every 30 seconds
        if self._tick_count % 30 == 1:
            clk = self.get_clock_snapshot()
            await self.devices.send_clock_sync(clk["time"], clk["short_date"], clk["clock_24h"])

        # Tick running timers
        timers = self.db.fetch_all("SELECT * FROM timers ORDER BY created_at ASC")
        timers_changed = False
        completed_timers: list[dict[str, Any]] = []
        for t in timers:
            if t["status"] == "running":
                rem = int(t["remaining_sec"]) - 1
                timers_changed = True
                if rem <= 0:
                    self.db.execute(
                        "UPDATE timers SET remaining_sec = 0, status = 'completed', updated_at = ? WHERE id = ?",
                        (utc_now_iso(), t["id"]),
                    )
                    completed_timers.append(t)
                else:
                    self.db.execute(
                        "UPDATE timers SET remaining_sec = ?, updated_at = ? WHERE id = ?",
                        (rem, utc_now_iso(), t["id"]),
                    )

        if timers_changed:
            current_timers = self.list_timers()
            await self.devices.broadcast_dashboard("timers", current_timers)
            if self._tick_count % 5 == 0 or completed_timers:
                await self.devices.send_timer_sync(current_timers)

        for t in completed_timers:
            msg = f"Timer {t['label']} finished!"
            logger.info(msg)
            await self.devices.send_oled_command(
                view="alarm", expr="surprised", text=msg, duration_ms=6000
            )
            await self.devices.broadcast_dashboard("alert", {"kind": "timer", "message": msg})
            await self.tts.play_sound("timer")
            await self.tts.speak(msg)

        # Check alarms once per 2 seconds
        if self._tick_count % 2 == 0:
            await self._check_alarms(now)
            await self._check_reminders(now)

    async def _check_alarms(self, now: datetime) -> None:
        hhmm = now.strftime("%H:%M")
        today_str = now.strftime("%Y-%m-%d")
        weekday = WEEKDAY_NAMES[now.weekday()]
        alarms = self.db.fetch_all("SELECT * FROM alarms WHERE enabled = 1")
        for a in alarms:
            days = json.loads(a["repeat_days_json"] or "[]")
            snoozed_until = a.get("snoozed_until") or ""
            trigger = False
            if snoozed_until:
                try:
                    if now >= datetime.fromisoformat(snoozed_until):
                        trigger = True
                        self.db.execute("UPDATE alarms SET snoozed_until = '' WHERE id = ?", (a["id"],))
                except Exception:
                    pass
            elif a["time_hhmm"] == hhmm and a.get("last_triggered_date") != today_str:
                if not days or weekday in days:
                    trigger = True
                    self.db.execute(
                        "UPDATE alarms SET last_triggered_date = ? WHERE id = ?",
                        (today_str, a["id"]),
                    )
                    if not days:
                        # One-time alarm disables after firing
                        self.db.execute("UPDATE alarms SET enabled = 0 WHERE id = ?", (a["id"],))

            if trigger:
                self.active_alarm_ringing = {
                    "id": a["id"],
                    "label": a["label"],
                    "time_hhmm": a["time_hhmm"],
                }
                msg = f"Alarm: {a['label']}"
                logger.info("Triggering %s", msg)
                await self.devices.send_oled_command(view="alarm", expr="surprised", text=msg)
                await self.devices.broadcast_dashboard("alarms", self.list_alarms())
                await self.devices.broadcast_dashboard("alert", {"kind": "alarm", "message": msg, "alarm": self.active_alarm_ringing})
                await self.tts.play_sound("alarm")
                await self.tts.speak(msg)

    async def _check_reminders(self, now: datetime) -> None:
        reminders = self.db.fetch_all(
            "SELECT * FROM reminders WHERE completed = 0 AND announced = 0"
        )
        for r in reminders:
            try:
                due = datetime.fromisoformat(r["remind_at"])
                if due.tzinfo is None:
                    due = due.replace(tzinfo=now.tzinfo)
                if now >= due:
                    self.db.execute("UPDATE reminders SET announced = 1 WHERE id = ?", (r["id"],))
                    msg = f"Reminder: {r['text']}"
                    logger.info(msg)
                    await self.devices.send_oled_command(
                        view="text", expr="happy", text=msg, duration_ms=6000
                    )
                    await self.devices.broadcast_dashboard("reminders", self.list_reminders())
                    await self.devices.broadcast_dashboard("alert", {"kind": "reminder", "message": msg})
                    await self.tts.play_sound("reminder")
                    await self.tts.speak(msg)
            except Exception as exc:
                logger.debug("Reminder date parse skip %s: %s", r["id"], exc)

    # === Timers CRUD ===
    def list_timers(self) -> list[dict[str, Any]]:
        return self.db.fetch_all("SELECT * FROM timers ORDER BY created_at DESC")

    async def create_timer(self, duration_sec: int, label: str = "Timer") -> dict[str, Any]:
        tid = f"t-{uuid.uuid4().hex[:6]}"
        now = utc_now_iso()
        self.db.execute(
            """
            INSERT INTO timers (id, label, duration_sec, remaining_sec, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'running', ?, ?)
            """,
            (tid, label[:40], duration_sec, duration_sec, now, now),
        )
        timers = self.list_timers()
        await self.devices.broadcast_dashboard("timers", timers)
        await self.devices.send_timer_sync(timers)
        return self.db.fetch_one("SELECT * FROM timers WHERE id = ?", (tid,)) or {}

    async def update_timer(self, timer_id: str, action: str, duration_sec: int | None = None, label: str | None = None) -> list[dict[str, Any]]:
        now = utc_now_iso()
        if action == "pause":
            self.db.execute("UPDATE timers SET status = 'paused', updated_at = ? WHERE id = ?", (now, timer_id))
        elif action == "resume":
            self.db.execute("UPDATE timers SET status = 'running', updated_at = ? WHERE id = ?", (now, timer_id))
        elif action == "reset":
            t = self.db.fetch_one("SELECT * FROM timers WHERE id = ?", (timer_id,))
            if t:
                self.db.execute(
                    "UPDATE timers SET remaining_sec = ?, status = 'paused', updated_at = ? WHERE id = ?",
                    (t["duration_sec"], now, timer_id),
                )
        elif action == "edit":
            if duration_sec is not None and duration_sec > 0:
                self.db.execute(
                    "UPDATE timers SET duration_sec = ?, remaining_sec = ?, updated_at = ? WHERE id = ?",
                    (duration_sec, duration_sec, now, timer_id),
                )
            if label is not None:
                self.db.execute("UPDATE timers SET label = ?, updated_at = ? WHERE id = ?", (label[:40], now, timer_id))
        elif action == "cancel":
            self.db.execute("DELETE FROM timers WHERE id = ?", (timer_id,))
        timers = self.list_timers()
        await self.devices.broadcast_dashboard("timers", timers)
        await self.devices.send_timer_sync(timers)
        return timers

    # === Alarms CRUD ===
    def list_alarms(self) -> list[dict[str, Any]]:
        rows = self.db.fetch_all("SELECT * FROM alarms ORDER BY time_hhmm ASC")
        for r in rows:
            r["repeat_days"] = json.loads(r.pop("repeat_days_json", "[]"))
            r["enabled"] = bool(r["enabled"])
        return rows

    async def create_alarm(
        self,
        time_hhmm: str,
        label: str = "Alarm",
        repeat_days: list[str] | None = None,
        snooze_minutes: int = 5,
    ) -> dict[str, Any]:
        aid = f"a-{uuid.uuid4().hex[:6]}"
        self.db.execute(
            """
            INSERT INTO alarms (id, label, time_hhmm, repeat_days_json, enabled, snooze_minutes, created_at)
            VALUES (?, ?, ?, ?, 1, ?, ?)
            """,
            (aid, label[:40], time_hhmm, json.dumps(repeat_days or []), snooze_minutes, utc_now_iso()),
        )
        alarms = self.list_alarms()
        await self.devices.broadcast_dashboard("alarms", alarms)
        return next((a for a in alarms if a["id"] == aid), {})

    async def update_alarm(self, alarm_id: str, patch: dict[str, Any]) -> list[dict[str, Any]]:
        if "enabled" in patch:
            self.db.execute("UPDATE alarms SET enabled = ? WHERE id = ?", (1 if patch["enabled"] else 0, alarm_id))
        if "time_hhmm" in patch:
            self.db.execute("UPDATE alarms SET time_hhmm = ? WHERE id = ?", (patch["time_hhmm"], alarm_id))
        if "label" in patch:
            self.db.execute("UPDATE alarms SET label = ? WHERE id = ?", (str(patch["label"])[:40], alarm_id))
        if "repeat_days" in patch:
            self.db.execute("UPDATE alarms SET repeat_days_json = ? WHERE id = ?", (json.dumps(patch["repeat_days"]), alarm_id))
        if "snooze_minutes" in patch:
            self.db.execute("UPDATE alarms SET snooze_minutes = ? WHERE id = ?", (int(patch["snooze_minutes"]), alarm_id))
        alarms = self.list_alarms()
        await self.devices.broadcast_dashboard("alarms", alarms)
        return alarms

    async def snooze_alarm(self, alarm_id: str | None = None) -> str:
        target_id = alarm_id or (self.active_alarm_ringing or {}).get("id")
        self.tts.player.stop_all()
        if not target_id:
            return "No active alarm to snooze."
        alarm = self.db.fetch_one("SELECT * FROM alarms WHERE id = ?", (target_id,))
        mins = int(alarm["snooze_minutes"]) if alarm else 5
        snooze_at = (self.local_now() + timedelta(minutes=mins)).isoformat()
        self.db.execute("UPDATE alarms SET snoozed_until = ?, enabled = 1 WHERE id = ?", (snooze_at, target_id))
        self.active_alarm_ringing = None
        await self.devices.send_oled_command(view="face", expr=self.config.runtime.oled.idle_face)
        await self.devices.broadcast_dashboard("alarms", self.list_alarms())
        return f"Alarm snoozed for {mins} minutes."

    async def stop_alarm(self, alarm_id: str | None = None) -> str:
        self.tts.player.stop_all()
        self.active_alarm_ringing = None
        if alarm_id:
            self.db.execute("UPDATE alarms SET snoozed_until = '' WHERE id = ?", (alarm_id,))
        await self.devices.send_oled_command(view="face", expr=self.config.runtime.oled.idle_face)
        await self.devices.broadcast_dashboard("alarms", self.list_alarms())
        return "Alarm stopped."

    async def delete_alarm(self, alarm_id: str) -> list[dict[str, Any]]:
        self.db.execute("DELETE FROM alarms WHERE id = ?", (alarm_id,))
        alarms = self.list_alarms()
        await self.devices.broadcast_dashboard("alarms", alarms)
        return alarms

    # === Reminders CRUD ===
    def list_reminders(self) -> list[dict[str, Any]]:
        rows = self.db.fetch_all("SELECT * FROM reminders ORDER BY remind_at ASC")
        for r in rows:
            r["completed"] = bool(r["completed"])
            r["announced"] = bool(r["announced"])
        return rows

    async def create_reminder(self, text: str, remind_at: str) -> dict[str, Any]:
        rid = f"r-{uuid.uuid4().hex[:6]}"
        self.db.execute(
            """
            INSERT INTO reminders (id, text, remind_at, completed, announced, created_at)
            VALUES (?, ?, ?, 0, 0, ?)
            """,
            (rid, text[:120], remind_at, utc_now_iso()),
        )
        reminders = self.list_reminders()
        await self.devices.broadcast_dashboard("reminders", reminders)
        return next((r for r in reminders if r["id"] == rid), {})

    async def update_reminder(self, reminder_id: str, patch: dict[str, Any]) -> list[dict[str, Any]]:
        if "completed" in patch:
            self.db.execute("UPDATE reminders SET completed = ? WHERE id = ?", (1 if patch["completed"] else 0, reminder_id))
        if "text" in patch:
            self.db.execute("UPDATE reminders SET text = ? WHERE id = ?", (str(patch["text"])[:120], reminder_id))
        if "remind_at" in patch:
            self.db.execute("UPDATE reminders SET remind_at = ?, announced = 0 WHERE id = ?", (patch["remind_at"], reminder_id))
        reminders = self.list_reminders()
        await self.devices.broadcast_dashboard("reminders", reminders)
        return reminders

    async def delete_reminder(self, reminder_id: str) -> list[dict[str, Any]]:
        self.db.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
        reminders = self.list_reminders()
        await self.devices.broadcast_dashboard("reminders", reminders)
        return reminders
