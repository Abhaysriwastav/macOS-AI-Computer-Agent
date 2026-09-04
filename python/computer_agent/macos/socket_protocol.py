from __future__ import annotations

import json
from typing import Any


class UnixSocketProtocol:
    """Line-delimited JSON protocol used for Python <-> Swift bridge messaging."""

    @staticmethod
    def encode(payload: dict[str, Any]) -> str:
        return json.dumps(payload, separators=(",", ":")) + "\n"

    @staticmethod
    def decode(raw: str) -> dict[str, Any]:
        return json.loads(raw)
