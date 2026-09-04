from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np

from .calibration import GazeCalibration


class LowPassFilter:
    """Standard exponential low-pass filter."""

    def __init__(self, alpha: float = 0.5, init_value: float = 0.0) -> None:
        self.alpha = alpha
        self.value = init_value
        self.has_value = False

    def filter(self, value: float, alpha: float | None = None) -> float:
        if alpha is not None:
            self.alpha = alpha
        if not self.has_value:
            self.value = value
            self.has_value = True
            return value
        self.value = self.alpha * value + (1.0 - self.alpha) * self.value
        return self.value

    def reset(self) -> None:
        self.has_value = False


class OneEuroFilter:
    """One-Euro filter tuned for ultra-stable resting eye fixation and smooth saccades.

    Based on the 1€ Filter algorithm (Casiez et al., CHI 2012).
    """

    def __init__(
        self,
        freq: float = 30.0,
        min_cutoff: float = 0.20,
        beta: float = 0.002,
        d_cutoff: float = 1.0,
    ) -> None:
        self.freq = max(1e-5, freq)
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff

        self.x_filter = LowPassFilter()
        self.dx_filter = LowPassFilter()
        self.last_time: float | None = None

    def _alpha(self, cutoff: float, dt: float) -> float:
        tau = 1.0 / (2.0 * math.pi * cutoff)
        return 1.0 / (1.0 + tau / dt)

    def filter(self, x: float, timestamp: float | None = None) -> float:
        if self.last_time is None or timestamp is None:
            dt = 1.0 / self.freq
        else:
            dt = max(1e-4, timestamp - self.last_time)
        self.last_time = timestamp if timestamp is not None else time.time()

        # Estimate derivative of the signal
        prev_x = self.x_filter.value if self.x_filter.has_value else x
        dx = (x - prev_x) / dt
        edx = self.dx_filter.filter(dx, self._alpha(self.d_cutoff, dt))

        # Dynamic cutoff frequency based on velocity
        cutoff = self.min_cutoff + self.beta * abs(edx)
        return self.x_filter.filter(x, self._alpha(cutoff, dt))

    def reset(self) -> None:
        self.x_filter.reset()
        self.dx_filter.reset()
        self.last_time = None


@dataclass
class WeightedMovingAverageFilter:
    """Weighted moving-average buffer over coordinate frames."""

    window_size: int = 8
    _history_x: list[float] = field(default_factory=list)
    _history_y: list[float] = field(default_factory=list)

    def filter(self, point: tuple[float, float]) -> tuple[float, float]:
        self._history_x.append(point[0])
        self._history_y.append(point[1])
        if len(self._history_x) > self.window_size:
            self._history_x.pop(0)
            self._history_y.pop(0)

        n = len(self._history_x)
        # Triangular weights: 1, 2, 3, ... n
        weights = [float(i + 1) for i in range(n)]
        total_w = sum(weights)

        weighted_x = sum(x * w for x, w in zip(self._history_x, weights)) / total_w
        weighted_y = sum(y * w for y, w in zip(self._history_y, weights)) / total_w

        return (max(0.0, min(1.0, weighted_x)), max(0.0, min(1.0, weighted_y)))

    def reset(self) -> None:
        self._history_x.clear()
        self._history_y.clear()


@dataclass
class MovingAverageFilter:
    """Simple windowed moving-average filter."""

    window_size: int = 5
    _history_x: list[float] = field(default_factory=list)
    _history_y: list[float] = field(default_factory=list)

    def filter(self, point: tuple[float, float]) -> tuple[float, float]:
        self._history_x.append(point[0])
        self._history_y.append(point[1])
        if len(self._history_x) > self.window_size:
            self._history_x.pop(0)
            self._history_y.pop(0)

        avg_x = sum(self._history_x) / len(self._history_x)
        avg_y = sum(self._history_y) / len(self._history_y)
        return (max(0.0, min(1.0, avg_x)), max(0.0, min(1.0, avg_y)))

    def reset(self) -> None:
        self._history_x.clear()
        self._history_y.clear()


class DeadzoneFixationFilter:
    """Filters micro-saccadic eye tremor by holding fixation when gaze remains within deadzone."""

    def __init__(self, deadzone_px: float = 30.0, decay_rate: float = 0.08) -> None:
        self.deadzone_px = deadzone_px
        self.decay_rate = decay_rate
        self.fixation_x: float | None = None
        self.fixation_y: float | None = None

    def filter(self, pixel_x: float, pixel_y: float) -> tuple[float, float]:
        if self.fixation_x is None or self.fixation_y is None:
            self.fixation_x = pixel_x
            self.fixation_y = pixel_y
            return (pixel_x, pixel_y)

        dist = math.hypot(pixel_x - self.fixation_x, pixel_y - self.fixation_y)
        if dist < self.deadzone_px:
            # Strong resting anchor
            self.fixation_x += (pixel_x - self.fixation_x) * self.decay_rate
            self.fixation_y += (pixel_y - self.fixation_y) * self.decay_rate
            return (self.fixation_x, self.fixation_y)

        # Smooth glide towards saccade destination
        glide_rate = 0.35
        self.fixation_x += (pixel_x - self.fixation_x) * glide_rate
        self.fixation_y += (pixel_y - self.fixation_y) * glide_rate
        return (self.fixation_x, self.fixation_y)

    def reset(self) -> None:
        self.fixation_x = None
        self.fixation_y = None
