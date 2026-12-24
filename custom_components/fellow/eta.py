"""Heating rate and time to target, estimated from polled temperatures.

The kettle doesn't report either. While it heats, the integration polls
every 5 s, and the slope of the last minute of readings gives the rate.
The time to target assumes that rate holds, so it's an estimate: the kettle
slows down as it nears the target, and the reading stays flat for the first
~20 s of a boil (see rise.py), when there's no estimate at all.

No Home Assistant imports, so the tests can load it directly.
"""
from __future__ import annotations

import math
from collections import deque
from typing import Deque, Optional, Tuple

WINDOW_SECONDS = 60.0
# Fewer seconds than this of readings gives too noisy a slope.
MIN_SPAN_SECONDS = 15.0
# Below this (°C/s) the water isn't really heating: a flat start, or the
# kettle easing in at the target. No time to target then.
MIN_RATE_C_PER_S = 0.02
# Within this of the target, the water is there.
AT_TARGET_C = 0.5


class HeatingEstimator:
    """Track a boil's temperature and estimate its rate and time to target."""

    def __init__(self, window: float = WINDOW_SECONDS,
                 min_span: float = MIN_SPAN_SECONDS):
        self.window = window
        self.min_span = min_span
        self._samples: Deque[Tuple[float, float]] = deque()
        self.rate: Optional[float] = None  # °C/s
        self.seconds_to_target: Optional[float] = None

    def reset(self) -> None:
        self._samples.clear()
        self.rate = None
        self.seconds_to_target = None

    def update(self, now: float, temp_c: Optional[float], heating: bool,
               target_c: Optional[float]) -> None:
        """Record a poll: `heating` is whether the kettle is in a heat cycle."""
        if not heating or temp_c is None or math.isnan(temp_c):
            self.reset()
            return
        self._samples.append((now, temp_c))
        while now - self._samples[0][0] > self.window:
            self._samples.popleft()
        self.rate = self._slope()
        self.seconds_to_target = self._eta(temp_c, target_c)

    def _slope(self) -> Optional[float]:
        """Least-squares slope of the window, in °C/s; less jumpy than end to end."""
        first_t = self._samples[0][0]
        if self._samples[-1][0] - first_t < self.min_span:
            return None
        n = len(self._samples)
        mean_t = sum(t - first_t for t, _ in self._samples) / n
        mean_c = sum(c for _, c in self._samples) / n
        var = sum((t - first_t - mean_t) ** 2 for t, _ in self._samples)
        if var == 0:
            return None
        cov = sum((t - first_t - mean_t) * (c - mean_c) for t, c in self._samples)
        return cov / var

    def _eta(self, temp_c: float, target_c: Optional[float]) -> Optional[float]:
        if (self.rate is None or self.rate < MIN_RATE_C_PER_S
                or target_c is None or temp_c >= target_c - AT_TARGET_C):
            return None
        return (target_c - temp_c) / self.rate
