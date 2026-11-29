"""Handles LLM conversations, context memory, personality, and OLED expression tags."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx

from pc_app.config.settings import ConfigManager
from pc_app.config.storage import Database

logger = logging.getLogger("c3bot.ai")

SYSTEM_PROMPT = """You are C3Bot, a friendly, concise, helpful desktop AI companion living on the user's desk via an ESP32-C3 OLED face and PC speaker.
Keep spoken replies natural, warm, and fairly brief (1-3 sentences unless detail is requested).
Return valid JSON only with this shape:
{"reply": "<spoken response>", "expr": "<idle|happy|love|sad|angry|surprised|confused|thinking>", "gesture": "<none|wink|look_left|look_right|nod>", "gimmick": "<none|heart_pop|confetti_sparkles|starry_eyes|pet_happy>"}
"""


@dataclass
class AIResult:
    reply: str
    expr: str = "happy"
    gesture: str = "none"
    gimmick: str = "none"
    provider: str = "offline"
    source_type: str = "ai"


def _parse_structured_reply(raw_text: str, provider: str) -> AIResult:
    cleaned = raw_text.strip()
    # Strip optional markdown code fences
    fence = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if fence:
        try:
            data = json.loads(fence.group(0))
            return AIResult(
                reply=str(data.get("reply") or cleaned).strip(),
                expr=str(data.get("expr") or "happy"),
                gesture=str(data.get("gesture") or "none"),
                gimmick=str(data.get("gimmick") or "none"),
                provider=provider,
            )
        except Exception:
            pass
    return AIResult(reply=cleaned, expr="happy", provider=provider)


class AIManager:
    """Manages conversation context and routes LLM calls across configured providers."""

    def __init__(self, config: ConfigManager, db: Database) -> None:
        self.config = config
        self.db = db

    def active_provider(self) -> str:
        pref = self.config.runtime.llm_provider
        if pref != "auto":
            return pref
        if self.config.env.gemini_api_key:
            return "gemini"
        if self.config.env.groq_api_key:
            return "groq"
        if self.config.env.openai_api_key:
            return "openai"
        return "offline"

    async def chat(self, user_text: str, save_history: bool = True) -> AIResult:
        provider = self.active_provider()
        history = self.db.get_conversations(limit=12)

        result: AIResult | None = None
        if provider == "gemini" and self.config.env.gemini_api_key:
            result = await self._call_gemini(user_text, history)
        elif provider == "groq" and self.config.env.groq_api_key:
            result = await self._call_openai_compat(
                user_text,
                history,
                url="https://api.groq.com/openai/v1/chat/completions",
                api_key=self.config.env.groq_api_key,
                model=self.config.env.groq_model,
                provider="groq",
            )
        elif provider == "openai" and self.config.env.openai_api_key:
            result = await self._call_openai_compat(
                user_text,
                history,
                url=f"{self.config.env.openai_base_url.rstrip('/')}/chat/completions",
                api_key=self.config.env.openai_api_key,
                model=self.config.env.openai_model,
                provider="openai",
            )
        elif provider == "ollama":
            result = await self._call_ollama(user_text, history)

        if result is None:
            result = self._offline_companion_reply(user_text)

        if save_history:
            self.db.add_conversation("user", user_text, intent="ai_chat", source_type="user")
            self.db.add_conversation(
                "assistant",
                result.reply,
                intent="ai_chat",
                source_type=result.source_type,
                expression=result.expr,
            )
        return result

    async def summarize_search(self, query: str, results: list[dict[str, str]]) -> str:
        """Summarize web search snippets using active LLM, or build clean extractive summary."""
        if not results:
            return f"I couldn't find web results for {query}."
        provider = self.active_provider()
        snippet_block = "\n".join(
            f"- {r.get('title', '')}: {r.get('snippet', '')} ({r.get('url', '')})"
            for r in results[:5]
        )
        prompt = (
            f"Summarize these retrieved web search results for '{query}' in 2-3 clear spoken sentences. "
            f"Do not invent facts beyond the snippets:\n{snippet_block}"
        )
        if provider in ("gemini", "groq", "openai", "ollama"):
            res = await self.chat(prompt, save_history=False)
            if res.provider != "offline" and res.reply:
                return res.reply

        top = results[0]
        parts = [f"Here is what I found on the web for {query}."]
        if top.get("title"):
            parts.append(f"Top result: {top['title']}.")
        if top.get("snippet"):
            parts.append(top["snippet"][:220].rstrip(".") + ".")
        return " ".join(parts)

    async def _call_gemini(self, user_text: str, history: list[dict[str, Any]]) -> AIResult | None:
        key = self.config.env.gemini_api_key
        model = self.config.env.gemini_model
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        contents = []
        for msg in history[-10:]:
            role = "user" if msg["role"] == "user" else "model"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})
        contents.append({"role": "user", "parts": [{"text": user_text}]})
        payload = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.7, "maxOutputTokens": 350},
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.post(url, json=payload)
                r.raise_for_status()
                data = r.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return _parse_structured_reply(text, "gemini")
        except Exception as exc:
            logger.warning("Gemini request failed: %s", exc)
            return None

    async def _call_openai_compat(
        self,
        user_text: str,
        history: list[dict[str, Any]],
        url: str,
        api_key: str,
        model: str,
        provider: str,
    ) -> AIResult | None:
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        for msg in history[-10:]:
            messages.append(
                {
                    "role": "user" if msg["role"] == "user" else "assistant",
                    "content": msg["content"],
                }
            )
        messages.append({"role": "user", "content": user_text})
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                r = await client.post(
                    url,
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={"model": model, "messages": messages, "temperature": 0.7, "max_tokens": 350},
                )
                r.raise_for_status()
                text = r.json()["choices"][0]["message"]["content"]
                return _parse_structured_reply(text, provider)
        except Exception as exc:
            logger.warning("%s request failed: %s", provider, exc)
            return None

    async def _call_ollama(self, user_text: str, history: list[dict[str, Any]]) -> AIResult | None:
        url = f"{self.config.env.ollama_base_url.rstrip('/')}/api/chat"
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        for msg in history[-10:]:
            messages.append(
                {
                    "role": "user" if msg["role"] == "user" else "assistant",
                    "content": msg["content"],
                }
            )
        messages.append({"role": "user", "content": user_text})
        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                r = await client.post(
                    url,
                    json={"model": self.config.env.ollama_model, "messages": messages, "stream": False},
                )
                r.raise_for_status()
                text = r.json()["message"]["content"]
                return _parse_structured_reply(text, "ollama")
        except Exception as exc:
            logger.warning("Ollama request failed: %s", exc)
            return None

    @staticmethod
    def _offline_companion_reply(user_text: str) -> AIResult:
        low = user_text.lower().strip()
        if any(g in low for g in ("good morning", "morning")):
            return AIResult(
                reply="Good morning! I'm awake and ready to help with your lights, timers, music, or web searches.",
                expr="happy",
                gesture="wink",
                gimmick="heart_pop",
                provider="offline",
            )
        if any(g in low for g in ("good night", "sleep", "bye")):
            return AIResult(
                reply="Good night! Call me anytime you need something.",
                expr="sleeping",
                gimmick="sleep_yawn",
                provider="offline",
            )
        if any(g in low for g in ("hello", "hi", "hey")):
            return AIResult(
                reply="Hey there! How can I help you today?",
                expr="happy",
                gesture="nod",
                provider="offline",
            )
        if "who are you" in low or "your name" in low:
            return AIResult(
                reply="I am your ESP32-C3 Desktop AI Companion, powered by your PC hub!",
                expr="love",
                gimmick="starry_eyes",
                provider="offline",
            )
        if "joke" in low:
            return AIResult(
                reply="Why did the microcontroller cross the breadboard? To get to the other GPIO!",
                expr="happy",
                gesture="wink",
                gimmick="confetti_sparkles",
                provider="offline",
            )
        if "thank" in low:
            return AIResult(
                reply="Anytime! Happy to help.",
                expr="love",
                gimmick="heart_pop",
                provider="offline",
            )
        return AIResult(
            reply=(
                f"I heard: '{user_text}'. I'm currently running in offline companion mode—add a Gemini, OpenAI, Groq, "
                "or Ollama key in System settings for full AI answers, or ask me for web search, timers, music, or lights!"
            ),
            expr="confused",
            provider="offline",
        )
