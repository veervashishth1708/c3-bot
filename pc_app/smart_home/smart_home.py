"""Controls the ESP8266 4-channel light/relay node over LAN HTTP (with built-in simulator mode)."""

from __future__ import annotations

import logging
import uuid
from typing import Any

import httpx

from pc_app.config.settings import ConfigManager
from pc_app.config.storage import Database, utc_now_iso
from pc_app.device_manager.manager import DeviceManager

logger = logging.getLogger("c3bot.smart_home")


class SmartHomeManager:
    """Manages 4 relay channels on the secondary ESP8266 node from the PC."""

    def __init__(self, config: ConfigManager, db: Database, devices: DeviceManager) -> None:
        self.config = config
        self.db = db
        self.devices = devices
        self.node_online = bool(config.runtime.light_node_simulate)
        self.last_seen = utc_now_iso() if self.node_online else ""
        self.last_error = ""

    def get_state(self) -> dict[str, Any]:
        relays = self.db.fetch_all("SELECT * FROM relay_states ORDER BY channel ASC")
        return {
            "node_url": self.config.runtime.light_node_url,
            "simulate": self.config.runtime.light_node_simulate,
            "online": True if self.config.runtime.light_node_simulate else self.node_online,
            "last_seen": self.last_seen,
            "last_error": self.last_error,
            "relays": [
                {
                    "channel": r["channel"],
                    "name": r["name"],
                    "gpio": r["gpio"],
                    "is_on": bool(r["is_on"]),
                    "updated_at": r["updated_at"],
                }
                for r in relays
            ],
        }

    async def set_relay(self, channel: int, state: str) -> dict[str, Any]:
        """Set channel (1..4, or 0 for all) to 'on', 'off', or 'toggle'."""
        relays = self.db.fetch_all("SELECT * FROM relay_states ORDER BY channel ASC")
        targets = relays if channel == 0 else [r for r in relays if r["channel"] == channel]
        if not targets:
            raise ValueError(f"Unknown relay channel: {channel}")

        cmd_id = f"sh-{uuid.uuid4().hex[:8]}"
        simulate = self.config.runtime.light_node_simulate

        if not simulate:
            ok, err = await self._send_esp8266_http(cmd_id, channel, state)
            if not ok:
                self.node_online = False
                self.last_error = err
                await self.devices.broadcast_dashboard("smart_home", self.get_state())
                return {"ok": False, "error": err, "state": self.get_state()}
            self.node_online = True
            self.last_error = ""
            self.last_seen = utc_now_iso()

        now = utc_now_iso()
        for r in targets:
            if state == "on":
                new_val = 1
            elif state == "off":
                new_val = 0
            else:
                new_val = 0 if r["is_on"] else 1
            self.db.execute(
                "UPDATE relay_states SET is_on = ?, updated_at = ? WHERE channel = ?",
                (new_val, now, r["channel"]),
            )

        snapshot = self.get_state()
        await self.devices.broadcast_dashboard("smart_home", snapshot)
        return {"ok": True, "cmd_id": cmd_id, "state": snapshot}

    async def rename_relay(self, channel: int, name: str) -> dict[str, Any]:
        clean = name.strip().replace(" ", "_")[:32]
        if clean:
            self.db.execute(
                "UPDATE relay_states SET name = ?, updated_at = ? WHERE channel = ?",
                (clean, utc_now_iso(), channel),
            )
        snapshot = self.get_state()
        await self.devices.broadcast_dashboard("smart_home", snapshot)
        return snapshot

    async def poll_node(self) -> dict[str, Any]:
        if self.config.runtime.light_node_simulate:
            self.node_online = True
            self.last_seen = utc_now_iso()
            self.last_error = ""
            return self.get_state()

        url = f"{self.config.runtime.light_node_url.rstrip('/')}/api/status"
        try:
            async with httpx.AsyncClient(timeout=3.5) as client:
                r = await client.get(
                    url,
                    headers={"X-Device-Token": self.config.env.light_node_token},
                )
                r.raise_for_status()
                data = r.json()
                self.node_online = True
                self.last_seen = utc_now_iso()
                self.last_error = ""
                for item in data.get("relays", []):
                    self.db.execute(
                        "UPDATE relay_states SET is_on = ?, updated_at = ? WHERE channel = ?",
                        (1 if item.get("is_on") else 0, self.last_seen, int(item["channel"])),
                    )
        except Exception as exc:
            self.node_online = False
            self.last_error = str(exc)
        snapshot = self.get_state()
        await self.devices.broadcast_dashboard("smart_home", snapshot)
        return snapshot

    async def _send_esp8266_http(self, cmd_id: str, channel: int, action: str) -> tuple[bool, str]:
        url = f"{self.config.runtime.light_node_url.rstrip('/')}/api/relay"
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                r = await client.post(
                    url,
                    headers={"X-Device-Token": self.config.env.light_node_token},
                    json={"cmd_id": cmd_id, "channel": channel, "action": action},
                )
                r.raise_for_status()
                data = r.json()
                if not data.get("ok", True):
                    return False, str(data.get("error", "ESP8266 rejected command"))
                return True, ""
        except Exception as exc:
            logger.warning("ESP8266 command failed (%s): %s", url, exc)
            return False, f"ESP8266 unreachable at {url}: {exc}"

    def resolve_voice_command(self, text: str) -> tuple[int, str, str]:
        """Parse voice command into (channel 0=all/1..4, action on|off|toggle, human label)."""
        low = text.lower()
        action = "toggle"
        if any(w in low for w in ("turn on", "switch on", "enable", "power on", " on")):
            action = "on"
        elif any(w in low for w in ("turn off", "switch off", "disable", "power off", " off")):
            action = "off"

        if "all" in low or "lights" in low or "everything" in low:
            return 0, action, "all lights"

        relays = self.db.fetch_all("SELECT * FROM relay_states ORDER BY channel ASC")
        for r in relays:
            spoken_name = r["name"].replace("_", " ").lower()
            if spoken_name in low or f"channel {r['channel']}" in low or f"light {r['channel']}" in low:
                return int(r["channel"]), action, spoken_name

        if "desk" in low or "lamp" in low:
            return 2, action, "desk lamp"
        if "strip" in low or "led" in low:
            return 3, action, "strip light"
        if "fan" in low or "aux" in low or "appliance" in low:
            return 4, action, "aux appliance"
        return 1, action, "room light"
