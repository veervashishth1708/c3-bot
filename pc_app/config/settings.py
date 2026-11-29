"""Application settings and persistent runtime configuration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
PC_APP_DIR = ROOT_DIR / "pc_app"
DATA_DIR = PC_APP_DIR / "data"
LOGS_DIR = PC_APP_DIR / "logs"
RUNTIME_CONFIG_PATH = DATA_DIR / "runtime_config.json"


class OledPreferences(BaseModel):
    """Persistent display preferences pushed to ESP32-C3."""

    idle_face: str = "idle"
    brightness: int = Field(default=200, ge=10, le=255)
    animation_speed: float = Field(default=1.0, ge=0.25, le=3.0)
    sleep_timeout_sec: int = Field(default=120, ge=0, le=3600)
    show_clock_on_idle: bool = True


class VoicePreferences(BaseModel):
    """Persistent voice capture preferences."""

    activation_mode: str = "ptt"  # ptt | wake_word | vad
    wake_word: str = "hey bot"
    vad_threshold: int = Field(default=450, ge=50, le=5000)
    silence_timeout_ms: int = Field(default=900, ge=250, le=4000)


class RuntimeConfig(BaseModel):
    """User-editable settings persisted across restarts."""

    timezone: str = "Asia/Kolkata"
    clock_24h: bool = False
    llm_provider: str = "offline"
    stt_provider: str = "auto"
    tts_provider: str = "auto"
    tts_voice: str = "en-US-AriaNeural"
    search_provider: str = "duckduckgo"
    speaker_device: str = "Default Windows Output"
    volume: int = Field(default=80, ge=0, le=100)
    light_node_url: str = "http://192.168.1.50"
    light_node_simulate: bool = True
    oled: OledPreferences = Field(default_factory=OledPreferences)
    voice: VoicePreferences = Field(default_factory=VoicePreferences)


class Settings(BaseSettings):
    """Environment-backed application configuration."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_host: str = "0.0.0.0"
    bot_port: int = 8000
    device_token: str = "c3bot-dev-token"
    dashboard_pin: str = ""

    llm_provider: str = "offline"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    stt_provider: str = "auto"
    stt_model: str = "base"
    tts_provider: str = "auto"
    tts_voice: str = "en-US-AriaNeural"

    search_provider: str = "duckduckgo"
    tavily_api_key: str = ""
    serper_api_key: str = ""

    spotify_client_id: str = ""
    spotify_client_secret: str = ""

    light_node_url: str = "http://192.168.1.50"
    light_node_token: str = "c3bot-light-token"
    light_node_simulate: bool = True

    timezone: str = "Asia/Kolkata"
    clock_24h: bool = False


class ConfigManager:
    """Loads env settings and persists mutable runtime preferences."""

    def __init__(self, config_path: Path = RUNTIME_CONFIG_PATH) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        self.env = Settings()
        self.config_path = config_path
        self.runtime = self._load_runtime()

    def _load_runtime(self) -> RuntimeConfig:
        defaults = RuntimeConfig(
            timezone=self.env.timezone,
            clock_24h=self.env.clock_24h,
            llm_provider=self.env.llm_provider,
            stt_provider=self.env.stt_provider,
            tts_provider=self.env.tts_provider,
            tts_voice=self.env.tts_voice,
            search_provider=self.env.search_provider,
            light_node_url=self.env.light_node_url,
            light_node_simulate=self.env.light_node_simulate,
        )
        if not self.config_path.exists():
            self._save_runtime(defaults)
            return defaults
        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            return RuntimeConfig.model_validate(raw)
        except Exception:
            self._save_runtime(defaults)
            return defaults

    def _save_runtime(self, cfg: RuntimeConfig) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        self.config_path.write_text(
            cfg.model_dump_json(indent=2),
            encoding="utf-8",
        )

    def update_runtime(self, patch: dict[str, Any]) -> RuntimeConfig:
        """Deep-merge allowed fields into runtime config and persist."""
        current = self.runtime.model_dump()
        for key, value in patch.items():
            if isinstance(value, dict) and isinstance(current.get(key), dict):
                current[key].update(value)
            elif key in current:
                current[key] = value
        self.runtime = RuntimeConfig.model_validate(current)
        self._save_runtime(self.runtime)
        return self.runtime
