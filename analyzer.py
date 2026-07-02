from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any


TIER_ORDER = {"T0": 0, "T0.5": 1, "T1": 2, "T2": 3, "T3": 4, "T4": 5, "T5": 6}


def pct(value: Any) -> str:
    try:
        return f"{float(value):.2f}%"
    except Exception:
        return "-"


def num(value: Any, digits: int = 1) -> str:
    try:
        return f"{float(value):.{digits}f}"
    except Exception:
        return "-"


def main_heroes(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    mode = str(snapshot.get("main_game_mode", 5))
    return list(snapshot.get("heroes", {}).get(mode) or [])


def tier_map(snapshot: dict[str, Any]) -> dict[int, dict[str, Any]]:
    tiers = (snapshot.get("tier") or {}).get("tiers") or []
    best: dict[int, dict[str, Any]] = {}
    for item in tiers:
        hero_id = item.get("heroId")
        if not hero_id:
            continue
        old = best.get(hero_id)
        if old is None or (item.get("finalNormalizedTierScore") or 0) > (
            old.get("finalNormalizedTierScore") or 0
        ):
            best[hero_id] = item
    return best


def merged_heroes(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    tiers = tier_map(snapshot)
    merged = []
    for hero in main_heroes(snapshot):
        hero_id = hero.get("heroId")
        tier = tiers.get(hero_id, {})
        merged.append(
            {
                **hero,
                "tier": tier.get("tierInRole"),
                "tierRole": tier.get("role"),
                "tierScore": tier.get("finalNormalizedTierScore"),
                "heroPower": tier.get("trueHeroPowerInRole"),
                "highBan": tier.get("highBan"),
                "lowPick": tier.get("lowPick"),
            }
        )
    return merged


def high_value_heroes(
    snapshot: dict[str, Any],
    min_pick_rate: float = 2.0,
    high_win_rate: float = 52.0,
    top_n: int = 8,
) -> list[dict[str, Any]]:
    heroes = merged_heroes(snapshot)
    candidates = []
    for hero in heroes:
        tier = hero.get("tier")
        win_rate = float(hero.get("winRate") or 0)
        pick_rate = float(hero.get("pickRate") or 0)
        if pick_rate < min_pick_rate:
            continue
        if win_rate >= high_win_rate or tier in {"T0", "T0.5", "T1"}:
            candidates.append(hero)
    candidates.sort(
        key=lambda h: (
            TIER_ORDER.get(str(h.get("tier")), 9),
            -float(h.get("winRate") or 0),
            -float(h.get("pickRate") or 0),
        )
    )
    return candidates[:top_n]


def hero_index(snapshot: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {h.get("heroId"): h for h in merged_heroes(snapshot) if h.get("heroId")}


def compare_snapshots(current: dict[str, Any], previous: dict[str, Any] | None) -> list[str]:
    if not previous:
        return ["暂无前一日快照，今天起开始累计对比。"]

    current_idx = hero_index(current)
    previous_idx = hero_index(previous)
    changes = []

    for hero_id, hero in current_idx.items():
        old = previous_idx.get(hero_id)
        if not old:
            continue
        name = hero.get("heroName", str(hero_id))
        win_delta = float(hero.get("winRate") or 0) - float(old.get("winRate") or 0)
        ban_delta = float(hero.get("banRate") or 0) - float(old.get("banRate") or 0)
        old_tier = old.get("tier") or "-"
        new_tier = hero.get("tier") or "-"
        if abs(win_delta) >= 1.0 or old_tier != new_tier or abs(ban_delta) >= 2.0:
            parts = []
            if abs(win_delta) >= 1.0:
                parts.append(f"胜率{win_delta:+.2f}%")
            if abs(ban_delta) >= 2.0:
                parts.append(f"Ban{ban_delta:+.2f}%")
            if old_tier != new_tier:
                parts.append(f"梯队{old_tier}->{new_tier}")
            changes.append((abs(win_delta) + abs(ban_delta) + (3 if old_tier != new_tier else 0), f"{name}: " + "，".join(parts)))

    changes.sort(key=lambda item: item[0], reverse=True)
    return [text for _, text in changes[:8]] or ["主要英雄数据较昨日变化不大。"]


def recommend_payload(snapshot: dict[str, Any], top_n: int = 12) -> dict[str, Any]:
    heroes = high_value_heroes(snapshot, top_n=top_n)
    return {
        "date": snapshot.get("date"),
        "heroes": [
            {
                "hero": h.get("heroName"),
                "roles": h.get("roles"),
                "winRate": h.get("winRate"),
                "pickRate": h.get("pickRate"),
                "banRate": h.get("banRate"),
                "tier": h.get("tier"),
                "tierScore": h.get("tierScore"),
            }
            for h in heroes
        ],
        "globalWinrate": snapshot.get("global_winrate"),
    }


def equipment_trends(snapshot: dict[str, Any], limit: int = 8) -> list[str]:
    names = Counter()
    hero_examples: dict[str, set[str]] = defaultdict(set)
    heroes = {str(h.get("heroId")): h.get("heroName") for h in main_heroes(snapshot)}

    def walk(value: Any, hero_name: str) -> None:
        if isinstance(value, dict):
            name = (
                value.get("equipName")
                or value.get("equipmentName")
                or value.get("itemName")
                or value.get("name")
            )
            if name and isinstance(name, str) and len(name) <= 12:
                names[name] += 1
                if len(hero_examples[name]) < 3:
                    hero_examples[name].add(hero_name)
            for child in value.values():
                walk(child, hero_name)
        elif isinstance(value, list):
            for child in value:
                walk(child, hero_name)

    for hero_id, value in (snapshot.get("equipment") or {}).items():
        if isinstance(value, dict) and value.get("error"):
            continue
        walk(value, heroes.get(str(hero_id), str(hero_id)))

    lines = []
    for name, count in names.most_common(limit):
        examples = "、".join(sorted(hero_examples[name]))
        lines.append(f"{name}: 出现{count}次，样本英雄 {examples}")
    return lines


def format_report(
    current: dict[str, Any],
    previous: dict[str, Any] | None,
    min_pick_rate: float,
    high_win_rate: float,
    top_n: int,
    ai_text: str = "",
) -> str:
    heroes = high_value_heroes(current, min_pick_rate, high_win_rate, top_n)
    changes = compare_snapshots(current, previous)
    equip = equipment_trends(current, limit=5)

    lines = [f"王者荣耀数据日报 {current.get('date')}", "高胜率/高梯队英雄："]
    if heroes:
        for idx, hero in enumerate(heroes, 1):
            lines.append(
                f"{idx}. {hero.get('heroName')}({hero.get('roles') or hero.get('tierRole') or '-'}) "
                f"胜率{pct(hero.get('winRate'))} 出场{pct(hero.get('pickRate'))} "
                f"Ban{pct(hero.get('banRate'))} 梯队{hero.get('tier') or '-'} "
                f"梯度分{num(hero.get('tierScore'))}"
            )
    else:
        lines.append("暂无满足阈值的英雄。")

    lines.append("较前一日变化：")
    lines.extend(f"- {line}" for line in changes)

    if equip:
        lines.append("出装趋势样本：")
        lines.extend(f"- {line}" for line in equip[:5])

    if ai_text:
        lines.append("Agnes 推测：")
        lines.append(ai_text.strip())

    lines.append("数据源：天元之弈；仅供参考，请以游戏内实际情况为准。")
    return "\n".join(lines)
