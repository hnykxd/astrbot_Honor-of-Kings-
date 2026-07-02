from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.star import Context, Star
from astrbot.core.utils.astrbot_path import get_astrbot_data_path

from .analyzer import format_report, high_value_heroes, recommend_payload
from .calculator import calculate_power
from .crawler import TianyuanCrawler
from .agnes import AgnesClient


SHANGHAI = ZoneInfo("Asia/Shanghai")


class KingGloryPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        self.data_dir = Path(get_astrbot_data_path()) / "plugin_data" / self.name
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.crawler = TianyuanCrawler(
            base_url=self._cfg("site_base_url", "https://tianyuanzhiyi.com"),
            data_dir=self.data_dir,
            timeout=int(self._cfg("request_timeout", 30)),
            concurrency=int(self._cfg("max_concurrency", 4)),
        )
        self.agnes = AgnesClient(
            api_key=self._cfg("agnes_api_key", ""),
            base_url=self._cfg("agnes_base_url", "https://apihub.agnes-ai.com/v1"),
            model=self._cfg("agnes_model", "agnes-2.0-flash"),
            timeout=int(self._cfg("request_timeout", 30)),
            enabled=bool(self._cfg("agnes_enabled", True)),
        )
        self._daily_task = asyncio.create_task(self._daily_loop())

    def _cfg(self, key: str, default: Any) -> Any:
        try:
            value = self.config.get(key, default)
        except Exception:
            value = default
        return default if value is None else value

    def _target_origins(self) -> list[str]:
        value = self._cfg("target_origins", [])
        return list(value) if isinstance(value, list) else []

    def _save_targets(self, targets: list[str]) -> None:
        self.config["target_origins"] = sorted(set(targets))
        self.config.save_config()

    async def _snapshot(self, refresh: bool = False) -> dict[str, Any]:
        date = self.crawler.default_data_date()
        existing = self.crawler.load_snapshot(date)
        if existing and not refresh:
            return existing
        return await self.crawler.fetch_snapshot(
            date=date,
            game_modes=[int(x) for x in self._cfg("game_modes", [1, 3, 4, 5])],
            main_game_mode=int(self._cfg("main_game_mode", 5)),
            equipment_fetch_limit=int(self._cfg("equipment_fetch_limit", 0)),
        )

    async def _build_report(self, refresh: bool = False) -> str:
        current = await self._snapshot(refresh=refresh)
        previous = self.crawler.load_previous_snapshot(current["date"])
        payload = recommend_payload(current)
        payload["changesBasis"] = previous.get("date") if previous else None
        ai_text = await self.agnes.brief_report(payload)
        return format_report(
            current=current,
            previous=previous,
            min_pick_rate=float(self._cfg("min_pick_rate", 2.0)),
            high_win_rate=float(self._cfg("high_win_rate", 52.0)),
            top_n=int(self._cfg("report_top_n", 8)),
            ai_text=ai_text,
        )

    async def _daily_loop(self) -> None:
        await asyncio.sleep(5)
        while True:
            try:
                now = datetime.now(SHANGHAI)
                target = now.replace(
                    hour=int(self._cfg("daily_hour", 10)),
                    minute=int(self._cfg("daily_minute", 0)),
                    second=0,
                    microsecond=0,
                )
                if target <= now:
                    target += timedelta(days=1)
                await asyncio.sleep((target - now).total_seconds())
                report = await self._build_report(refresh=True)
                for origin in self._target_origins():
                    try:
                        await self.context.send_message(origin, MessageChain().message(report))
                    except Exception as exc:
                        logger.error(f"king glory daily push failed: {origin} {exc}")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error(f"king glory daily loop error: {exc}")
                await asyncio.sleep(300)

    @filter.command("king", alias={"王者"})
    async def king(
        self,
        event: AstrMessageEvent,
        action: str = "",
        arg1: str = "",
        arg2: str = "",
        arg3: str = "",
        arg4: str = "",
    ):
        """王者荣耀数据日报、推荐、战力计算。"""
        action = (action or "").strip().lower()
        if action in {"help", "帮助"}:
            yield event.plain_result(self._help())
            return

        if action in {"bind", "绑定"}:
            targets = self._target_origins()
            targets.append(event.unified_msg_origin)
            self._save_targets(targets)
            yield event.plain_result("已绑定当前会话，之后每天 10:00 自动推送王者荣耀数据日报。")
            return

        if action in {"unbind", "解绑"}:
            targets = [x for x in self._target_origins() if x != event.unified_msg_origin]
            self._save_targets(targets)
            yield event.plain_result("已解绑当前会话。")
            return

        if action in {"refresh", "刷新"}:
            yield event.plain_result("开始刷新天元之弈数据，稍等一下。")
            yield event.plain_result(await self._build_report(refresh=True))
            return

        if action in {"recommend", "推荐"}:
            snapshot = await self._snapshot(refresh=False)
            heroes = high_value_heroes(
                snapshot,
                float(self._cfg("min_pick_rate", 2.0)),
                float(self._cfg("high_win_rate", 52.0)),
                int(self._cfg("report_top_n", 8)),
            )
            payload = recommend_payload(snapshot)
            ai_text = await self.agnes.advice(payload)
            lines = [f"今日宜上分英雄 {snapshot.get('date')}"]
            lines.extend(
                f"{idx}. {hero.get('heroName')} 胜率{hero.get('winRate')}% "
                f"出场{hero.get('pickRate')}% Ban{hero.get('banRate')}% 梯队{hero.get('tier') or '-'}"
                for idx, hero in enumerate(heroes, 1)
            )
            if ai_text:
                lines.append(ai_text)
            yield event.plain_result("\n".join(lines))
            return

        if action in {"power", "战力"}:
            try:
                performance = float(arg1)
                peak_score = float(arg2)
                wins = float(arg3 or 0)
                start_score = float(arg4) if arg4 else peak_score
            except Exception:
                yield event.plain_result(
                    "用法：/king power 表现分 巅峰分 挑战赛胜场 [挑战赛开启巅峰分]\n"
                    "例：/king power 6100 2100 6 2100"
                )
                return
            result = calculate_power(performance, peak_score, wins, start_score)
            yield event.plain_result(
                "战力估算：\n"
                f"最终战力：{round(result.final_score):,}\n"
                f"表现分：{result.performance:.0f}\n"
                f"巅峰系数：{result.peak_coefficient * 100:.2f}%\n"
                f"挑战赛系数：{result.challenge_coefficient * 100:.2f}%\n"
                f"合计：{result.performance:.0f} x {result.total_coefficient * 100:.2f}%\n"
                "计算结果仅供参考，请以游戏内为准。"
            )
            return

        yield event.plain_result(await self._build_report(refresh=False))

    def _help(self) -> str:
        return (
            "/king 查看日报\n"
            "/king bind 绑定当前群/会话每日推送\n"
            "/king refresh 手动刷新数据\n"
            "/king recommend 推荐今日上分英雄\n"
            "/king power 表现分 巅峰分 挑战赛胜场 [开启巅峰分]"
        )

    async def terminate(self):
        if self._daily_task:
            self._daily_task.cancel()
            try:
                await self._daily_task
            except asyncio.CancelledError:
                pass
