from __future__ import annotations

import time

from computer_agent.tools.pacing import NaturalPacer


def test_natural_pacer_micro_delay() -> None:
    pacer = NaturalPacer(enabled=True, base_delay_range=(0.02, 0.05))
    start = time.time()
    elapsed = pacer.micro_delay()
    actual = time.time() - start

    assert 0.015 <= elapsed <= 0.06
    assert actual >= 0.015


def test_natural_pacer_disabled() -> None:
    pacer = NaturalPacer(enabled=False)
    elapsed = pacer.micro_delay(0.1, 0.2)
    assert elapsed == 0.0


def test_natural_pacer_simulate_typing() -> None:
    typed_chars: list[str] = []

    def callback(c: str) -> None:
        typed_chars.append(c)

    pacer = NaturalPacer(enabled=True)
    text = "Hello, world!"
    delays = pacer.simulate_typing(text, type_fn=callback, char_delay_range=(0.001, 0.005), punctuation_pause=0.01)

    assert "".join(typed_chars) == text
    assert len(delays) == len(text)
    # Comma and exclamation point should have received additional pause
    comma_idx = text.index(",")
    excl_idx = text.index("!")
    h_idx = text.index("H")
    assert delays[comma_idx] > delays[h_idx]
    assert delays[excl_idx] > delays[h_idx]
