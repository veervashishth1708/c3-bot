"""Performs live web searches, weather lookups, and GitHub searches while retaining source links."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from pc_app.ai_manager.ai import AIManager
from pc_app.config.settings import ConfigManager

logger = logging.getLogger("c3bot.search")


class SearchManager:
    """Retrieves real-time information from the web with source citations."""

    def __init__(self, config: ConfigManager, ai: AIManager) -> None:
        self.config = config
        self.ai = ai

    async def search(self, query: str, max_results: int = 5) -> dict[str, Any]:
        low = query.lower()
        results: list[dict[str, str]] = []
        category = "web"

        if "weather" in low:
            category = "weather"
            weather_res = await self._search_weather(query)
            if weather_res:
                results = weather_res

        if not results and "github" in low:
            category = "github"
            results = await self._search_github(query, max_results)

        if not results:
            pref = self.config.runtime.search_provider
            if pref == "tavily" and self.config.env.tavily_api_key:
                results = await self._search_tavily(query, max_results)
            elif pref == "serper" and self.config.env.serper_api_key:
                results = await self._search_serper(query, max_results)
            else:
                results = await self._search_ddg(query, max_results)

        if category == "weather" and results:
            summary = results[0]["snippet"]
        else:
            summary = await self.ai.summarize_search(query, results)

        return {
            "query": query,
            "category": category,
            "source_type": "web_search",
            "summary": summary,
            "sources": results,
        }

    async def _search_ddg(self, query: str, max_results: int) -> list[dict[str, str]]:
        def _run_ddg() -> list[dict[str, str]]:
            from ddgs import DDGS

            out: list[dict[str, str]] = []
            with DDGS() as ddgs:
                for item in ddgs.text(query, max_results=max_results):
                    out.append(
                        {
                            "title": str(item.get("title", "")),
                            "url": str(item.get("href", "")),
                            "snippet": str(item.get("body", "")),
                        }
                    )
            return out

        try:
            return await asyncio.to_thread(_run_ddg)
        except Exception as exc:
            logger.warning("DuckDuckGo search failed: %s", exc)
            return []

    async def _search_tavily(self, query: str, max_results: int) -> list[dict[str, str]]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(
                    "https://api.tavily.com/search",
                    json={
                        "api_key": self.config.env.tavily_api_key,
                        "query": query,
                        "max_results": max_results,
                    },
                )
                r.raise_for_status()
                return [
                    {
                        "title": str(x.get("title", "")),
                        "url": str(x.get("url", "")),
                        "snippet": str(x.get("content", "")),
                    }
                    for x in r.json().get("results", [])
                ]
        except Exception as exc:
            logger.warning("Tavily search failed: %s", exc)
            return []

    async def _search_serper(self, query: str, max_results: int) -> list[dict[str, str]]:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": self.config.env.serper_api_key},
                    json={"q": query, "num": max_results},
                )
                r.raise_for_status()
                return [
                    {
                        "title": str(x.get("title", "")),
                        "url": str(x.get("link", "")),
                        "snippet": str(x.get("snippet", "")),
                    }
                    for x in r.json().get("organic", [])[:max_results]
                ]
        except Exception as exc:
            logger.warning("Serper search failed: %s", exc)
            return []

    async def _search_github(self, query: str, max_results: int) -> list[dict[str, str]]:
        clean = query.lower().replace("github", "").replace("repositories", "").replace("repo", "").strip()
        if not clean:
            clean = "esp32"
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                r = await client.get(
                    "https://api.github.com/search/repositories",
                    params={"q": clean, "sort": "stars", "per_page": max_results},
                    headers={"Accept": "application/vnd.github+json"},
                )
                r.raise_for_status()
                return [
                    {
                        "title": f"{repo['full_name']} ({repo['stargazers_count']}★)",
                        "url": repo["html_url"],
                        "snippet": str(repo.get("description") or "No description"),
                    }
                    for repo in r.json().get("items", [])
                ]
        except Exception as exc:
            logger.warning("GitHub search failed: %s", exc)
            return []

    async def _search_weather(self, query: str) -> list[dict[str, str]]:
        # Extract city after 'in' if provided, otherwise wttr.in uses IP location
        location = ""
        if " in " in query.lower():
            location = query.lower().split(" in ", 1)[1].strip(" ?!.")
        url = f"https://wttr.in/{location}?format=j1"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(url)
                r.raise_for_status()
                data = r.json()
                cur = data["current_condition"][0]
                area = data.get("nearest_area", [{}])[0].get("areaName", [{}])[0].get("value", location or "your area")
                desc = cur["weatherDesc"][0]["value"]
                temp_c = cur["temp_C"]
                feels = cur["FeelsLikeC"]
                hum = cur["humidity"]
                snippet = f"Current weather in {area}: {desc}, {temp_c}°C (feels like {feels}°C), humidity {hum}%."
                return [{"title": f"Weather in {area}", "url": f"https://wttr.in/{location}", "snippet": snippet}]
        except Exception as exc:
            logger.debug("wttr.in weather lookup failed: %s", exc)
            return []
