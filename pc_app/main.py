"""Entrypoint to launch the ESP32-C3 Desktop AI Bot PC Hub."""

from __future__ import annotations

import uvicorn

from pc_app.config.settings import ConfigManager


def main() -> None:
    cfg = ConfigManager().env
    uvicorn.run(
        "pc_app.server.app:create_app",
        factory=True,
        host=cfg.bot_host,
        port=cfg.bot_port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
