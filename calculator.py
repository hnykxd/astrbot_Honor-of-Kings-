from __future__ import annotations

from dataclasses import dataclass


PEAK_COEFFICIENT_POINTS = [
    (1200, 100),
    (1300, 104.1),
    (1400, 110),
    (1500, 117.9),
    (1600, 127.6),
    (1650, 133.1),
    (1700, 139.1),
    (1750, 145.6),
    (1800, 152.6),
    (1850, 160),
    (1900, 167.9),
    (1950, 176.3),
    (2000, 185.2),
    (2050, 195.7),
    (2100, 206.3),
    (2150, 216.9),
    (2200, 227.6),
    (2250, 238.2),
    (2300, 248.8),
    (2350, 259.4),
    (2400, 270),
    (2450, 284.7),
    (2501, 299.6),
]

CHALLENGE_BANDS = [
    (0, 1499, 0.008),
    (1500, 1799, 0.010),
    (1800, 1999, 0.012),
    (2000, 2099, 0.014),
    (2100, 2199, 0.016),
    (2200, 2299, 0.018),
    (2300, 2399, 0.020),
    (2400, 5000, 0.024),
]


@dataclass
class PowerResult:
    performance: float
    peak_score: float
    challenge_wins: float
    challenge_start_score: float
    peak_coefficient: float
    challenge_coefficient: float
    total_coefficient: float
    final_score: float


def clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, value))


def peak_coefficient(peak_score: float) -> float:
    score = clamp(peak_score, 0, 3000)
    if score <= 1200:
        return 1.0

    previous = PEAK_COEFFICIENT_POINTS[0]
    last = PEAK_COEFFICIENT_POINTS[-1]
    percent = last[1]
    for current in PEAK_COEFFICIENT_POINTS[1:]:
        if score > current[0]:
            previous = current
            continue
        span = current[0] - previous[0]
        ratio = (score - previous[0]) / span
        percent = previous[1] + (current[1] - previous[1]) * ratio
        break

    if score > last[0]:
        extra = score - last[0]
        percent = last[1] + 0.2753 * extra + 0.000096 * extra * extra
    return round(percent * 10) / 1000


def challenge_per_win(start_score: float) -> float:
    score = clamp(start_score, 0, 5000)
    for low, high, per_win in CHALLENGE_BANDS:
        if low <= score <= high:
            return per_win
    return CHALLENGE_BANDS[-1][2]


def calculate_power(
    performance: float,
    peak_score: float,
    challenge_wins: float = 0,
    challenge_start_score: float | None = None,
) -> PowerResult:
    perf = clamp(performance, 0, 6100)
    peak = clamp(peak_score, 0, 3000)
    wins = clamp(challenge_wins, 0, 12)
    start = clamp(challenge_start_score if challenge_start_score is not None else peak, 0, 3000)
    peak_coef = peak_coefficient(peak)
    challenge_coef = challenge_per_win(start) * wins
    total = peak_coef + challenge_coef
    return PowerResult(
        performance=perf,
        peak_score=peak,
        challenge_wins=wins,
        challenge_start_score=start,
        peak_coefficient=peak_coef,
        challenge_coefficient=challenge_coef,
        total_coefficient=total,
        final_score=perf * total,
    )
