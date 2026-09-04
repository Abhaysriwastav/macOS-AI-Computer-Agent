from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@runtime_checkable
class OfflineTTS(Protocol):
    is_playing: bool

    def start(self, text: str) -> None: ...
    def stop(self) -> None: ...
    def interrupt(self) -> None: ...


import subprocess


@dataclass(slots=True)
class SystemTTS:
    """Offline text-to-speech implementation with immediate interrupt support."""

    is_playing: bool = False
    _last_text: str = field(default="", init=False)
    _proc: Any = field(default=None, init=False, repr=False)

    def start(self, text: str) -> None:
        self.stop()
        self._last_text = text
        self.is_playing = True
        try:
            self._proc = subprocess.Popen(["say", text])
        except Exception:
            pass

    def stop(self) -> None:
        self.is_playing = False
        if self._proc is not None:
            try:
                self._proc.terminate()
            except Exception:
                pass
            self._proc = None

    def interrupt(self) -> None:
        self.stop()

    def wait_until_done(self, timeout: float = 10.0) -> None:
        if self._proc is not None:
            try:
                self._proc.wait(timeout=timeout)
            except Exception:
                pass
            self._proc = None
        self.is_playing = False


