from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp


SHANGHAI = ZoneInfo("Asia/Shanghai")


class TianyuanCrawler:
    def __init__(
        self,
        base_url: str,
        data_dir: Path,
        timeout: int = 30,
        concurrency: int = 4,
    ) -> None:
        self.base_url = (base_url or "https://tianyuanzhiyi.com").rstrip("/")
        self.data_dir = data_dir
        self.raw_dir = data_dir / "snapshots"
        self.timeout = timeout
        self.semaphore = asyncio.Semaphore(max(1, concurrency))
        self.raw_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def default_data_date(now: datetime | None = None) -> str:
        current = now or datetime.now(SHANGHAI)
        # 天元英雄榜通常在次日凌晨更新，10点任务取昨日更稳定。
        target = current.date() - timedelta(days=1)
        return target.isoformat()

    async def _get_json(self, session: aiohttp.ClientSession, path: str) -> Any:
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        async with self.semaphore:
            async with session.get(
                url,
                headers={
                    "User-Agent": "AstrBot-KingGlory/0.1",
                    "Accept": "application/json,text/plain,*/*",
                    "Referer": f"{self.base_url}/",
                },
            ) as resp:
                text = await resp.text(encoding="utf-8", errors="replace")
                if resp.status >= 400:
                    raise RuntimeError(f"GET {path} failed: {resp.status} {text[:160]}")
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    return text

    async def fetch_snapshot(
        self,
        date: str | None = None,
        game_modes: list[int] | None = None,
        main_game_mode: int = 5,
        equipment_fetch_limit: int = 0,
    ) -> dict[str, Any]:
        date = date or self.default_data_date()
        game_modes = game_modes or [main_game_mode]
        timeout = aiohttp.ClientTimeout(total=self.timeout)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            heroes_by_mode: dict[str, Any] = {}
            for mode in game_modes:
                heroes_by_mode[str(mode)] = await self._get_json(
                    session, f"/api/herostats?date={date}&gameMode={mode}"
                )

            main_heroes = heroes_by_mode.get(str(main_game_mode)) or []
            hero_ids = [h.get("heroId") for h in main_heroes if h.get("heroId")]
            if equipment_fetch_limit > 0:
                hero_ids = hero_ids[:equipment_fetch_limit]

            tasks = {
                "tier": self._get_json(session, f"/api/global/tier?date={date}"),
                "global_winrate": self._get_json(session, f"/api/global/winrate?date={date}"),
                "top_power": self._get_json(session, f"/api/global/toppower?date={date}"),
                "skills": self._get_json(session, f"/api/skill/global?date={date}"),
                "masterscore": self._get_json(session, f"/api/global/masterscore?date={date}"),
                "topban_ban_blue": self._get_json(
                    session, f"/api/global/topban?date={date}&camp=blue&metric=ban"
                ),
                "topban_ban_red": self._get_json(
                    session, f"/api/global/topban?date={date}&camp=red&metric=ban"
                ),
                "topban_pick_blue": self._get_json(
                    session, f"/api/global/topban?date={date}&camp=blue&metric=pick"
                ),
                "topban_pick_red": self._get_json(
                    session, f"/api/global/topban?date={date}&camp=red&metric=pick"
                ),
            }
            results = await asyncio.gather(*tasks.values(), return_exceptions=True)
            extra = {
                key: ({"error": str(value)} if isinstance(value, Exception) else value)
                for key, value in zip(tasks.keys(), results)
            }

            equipment: dict[str, Any] = {}
            equip_tasks = [
                self._get_json(session, f"/api/hero/equip?heroId={hero_id}&date={date}")
                for hero_id in hero_ids
            ]
            equip_results = await asyncio.gather(*equip_tasks, return_exceptions=True)
            for hero_id, value in zip(hero_ids, equip_results):
                equipment[str(hero_id)] = (
                    {"error": str(value)} if isinstance(value, Exception) else value
                )

        snapshot = {
            "source": self.base_url,
            "date": date,
            "fetched_at": datetime.now(SHANGHAI).isoformat(),
            "game_modes": game_modes,
            "main_game_mode": main_game_mode,
            "heroes": heroes_by_mode,
            "equipment": equipment,
            **extra,
        }
        self.save_snapshot(snapshot)
        return snapshot

    def snapshot_path(self, date: str) -> Path:
        return self.raw_dir / f"{date}.json"

    def save_snapshot(self, snapshot: dict[str, Any]) -> None:
        text = json.dumps(snapshot, ensure_ascii=False, indent=2)
        self.snapshot_path(snapshot["date"]).write_text(text, encoding="utf-8")
        (self.data_dir / "latest.json").write_text(text, encoding="utf-8")

    def load_snapshot(self, date: str | None = None) -> dict[str, Any] | None:
        path = self.snapshot_path(date) if date else self.data_dir / "latest.json"
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def load_previous_snapshot(self, date: str) -> dict[str, Any] | None:
        target = datetime.fromisoformat(date).date() - timedelta(days=1)
        for _ in range(10):
            snapshot = self.load_snapshot(target.isoformat())
            if snapshot:
                return snapshot
            target -= timedelta(days=1)
        return None
