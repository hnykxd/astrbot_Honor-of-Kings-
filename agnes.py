from __future__ import annotations

import asyncio
import json
import os
from typing import Any

import aiohttp


class AgnesClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout: int = 60,
        enabled: bool = True,
    ) -> None:
        self.api_key = api_key or os.getenv("AGNES_API_KEY", "")
        self.base_url = (base_url or "https://apihub.agnes-ai.com/v1").rstrip("/")
        self.model = model or "agnes-2.0-flash"
        self.timeout = timeout
        self.enabled = enabled

    @property
    def available(self) -> bool:
        return bool(self.enabled and self.api_key)

    async def complete(self, system: str, prompt: str, max_tokens: int = 700) -> str:
        if not self.available:
            return ""

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.7,
            "top_p": 0.95,
            "max_tokens": max_tokens,
            "stream": False,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self.base_url}/chat/completions"
        timeout = aiohttp.ClientTimeout(total=self.timeout)
        for attempt in range(2):
            try:
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.post(url, headers=headers, json=payload) as resp:
                        text = await resp.text()
                        if resp.status >= 400:
                            raise RuntimeError(f"Agnes API {resp.status}: {text[:200]}")
                        data = json.loads(text)
                        message = data.get("choices", [{}])[0].get("message", {})
                        content = (message.get("content") or "").strip()
                        if content:
                            return content
                        provider_fields = message.get("provider_specific_fields") or {}
                        return (
                            message.get("reasoning_content")
                            or provider_fields.get("reasoning")
                            or ""
                        ).strip()
            except Exception:
                if attempt == 1:
                    return ""
                await asyncio.sleep(1.2)
        return ""

    async def brief_report(self, payload: dict[str, Any]) -> str:
        system = (
            "你是王者荣耀数据分析助手。根据给出的结构化数据写群聊日报补充。"
            "要求：中文、短、谨慎，不编造不存在的数据；最多5行。"
        )
        prompt = (
            "请基于这些数据给出今日上分判断、风险提醒和出装趋势推测：\n"
            f"{json.dumps(payload, ensure_ascii=False)[:9000]}"
        )
        return await self.complete(system, prompt, max_tokens=650)

    async def advice(self, payload: dict[str, Any]) -> str:
        system = (
            "你是王者荣耀上分教练。只根据输入数据推荐英雄和打法注意点，"
            "不要输出长篇解释，不能保证胜率。"
        )
        prompt = f"请给出今日宜上分英雄和简短理由：\n{json.dumps(payload, ensure_ascii=False)[:7000]}"
        return await self.complete(system, prompt, max_tokens=450)
