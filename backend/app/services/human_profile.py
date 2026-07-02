"""Human-like timing profile (ported from crawl humanize/profile.py)."""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(slots=True)
class HumanizationProfile:
    seed: int
    action_pause_min: float
    action_pause_max: float
    micro_pause_probability: float
    micro_pause_min: float
    micro_pause_max: float
    key_delay_min: float
    key_delay_max: float
    space_pause_min: float
    space_pause_max: float
    click_pause_min: float
    click_pause_max: float
    scroll_probability: float
    scroll_distance_min: int
    scroll_distance_max: int
    click_offset_ratio: float
    scroll_pause_min: float
    scroll_pause_max: float
    dwell_seconds_min: float
    dwell_seconds_max: float


def build_humanization_profile(
    *,
    seed: int | None = None,
    dwell_seconds_min: float = 15,
    dwell_seconds_max: float = 90,
    speed_mode: str = "natural_balanced",
) -> HumanizationProfile:
    system_random = random.SystemRandom()
    profile_seed = seed if seed is not None else system_random.randrange(10_000, 99_999_999)
    rng = random.Random(profile_seed)

    speed_multiplier = {
        "natural_fast": 0.42,
        "natural_balanced": 0.72,
        "natural_careful": 1.0,
    }.get(speed_mode, 0.42)

    target_seconds = rng.uniform(8.0, 25.0)
    target_scale = max(0.55, min(1.45, (target_seconds / 10.0) * speed_multiplier))

    def clamp(value: float, minimum: float, maximum: float) -> float:
        return max(minimum, min(maximum, value))

    return HumanizationProfile(
        seed=profile_seed,
        action_pause_min=clamp(0.04 * target_scale, 0.03, 0.10),
        action_pause_max=clamp(0.10 * target_scale, 0.08, 0.22),
        micro_pause_probability=clamp(0.18 + rng.uniform(0.0, 0.12), 0.18, 0.30),
        micro_pause_min=clamp(0.015 * target_scale, 0.01, 0.04),
        micro_pause_max=clamp(0.04 * target_scale, 0.03, 0.09),
        key_delay_min=clamp(0.010 * target_scale, 0.008, 0.03),
        key_delay_max=clamp(0.028 * target_scale, 0.02, 0.06),
        space_pause_min=clamp(0.02 * target_scale, 0.015, 0.05),
        space_pause_max=clamp(0.06 * target_scale, 0.04, 0.12),
        click_pause_min=clamp(0.03 * target_scale, 0.02, 0.07),
        click_pause_max=clamp(0.08 * target_scale, 0.05, 0.16),
        scroll_probability=clamp(0.18 + rng.uniform(0.0, 0.12), 0.18, 0.32),
        scroll_distance_min=int(round(clamp(80 * target_scale, 60, 180))),
        scroll_distance_max=int(round(clamp(220 * target_scale, 140, 420))),
        click_offset_ratio=clamp(0.10 + rng.uniform(0.02, 0.08), 0.10, 0.22),
        scroll_pause_min=clamp(0.02 * target_scale, 0.01, 0.05),
        scroll_pause_max=clamp(0.05 * target_scale, 0.03, 0.10),
        dwell_seconds_min=dwell_seconds_min,
        dwell_seconds_max=dwell_seconds_max,
    )
