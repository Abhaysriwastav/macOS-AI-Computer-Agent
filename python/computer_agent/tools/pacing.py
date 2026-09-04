from __future__ import annotations

import random
import time
from typing import Callable, Sequence


class NaturalPacer:
    """Provides human-like randomized micro-delays and realistic typing cadences."""

    def __init__(self, enabled: bool = True, base_delay_range: tuple[float, float] = (0.15, 0.40)) -> None:
        self.enabled = enabled
        self.base_delay_range = base_delay_range

    def micro_delay(self, min_s: float | None = None, max_s: float | None = None) -> float:
        """Applies a randomized organic micro-delay between distinct tool actions."""
        if not self.enabled:
            return 0.0
        low = min_s if min_s is not None else self.base_delay_range[0]
        high = max_s if max_s is not None else self.base_delay_range[1]
        duration = random.uniform(max(0.0, low), max(low, high))
        time.sleep(duration)
        return duration

    def simulate_typing(
        self,
        text: str,
        type_fn: Callable[[str], None] | None = None,
        char_delay_range: tuple[float, float] = (0.035, 0.085),
        punctuation_pause: float = 0.150,
    ) -> list[float]:
        """Simulates variable human typing cadence with micro-pauses on punctuation and spaces."""
        delays: list[float] = []
        if not text:
            return delays

        for char in text:
            if not self.enabled:
                delay = 0.0
            else:
                delay = random.uniform(char_delay_range[0], char_delay_range[1])
                # Add natural pause for sentence boundaries and punctuation
                if char in {".", "!", "?", "\n"}:
                    delay += punctuation_pause
                elif char in {",", ";", ":", "-", " "}:
                    delay += punctuation_pause * 0.5
                time.sleep(delay)

            delays.append(delay)
            if type_fn is not None:
                type_fn(char)

        return delays
