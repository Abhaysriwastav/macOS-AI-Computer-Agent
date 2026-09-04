from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ToolSchema:
    """Typed metadata describing a tool and user confirmation requirements."""

    name: str
    description: str
    parameters: dict[str, Any] = field(default_factory=dict)
    risk: str = "low"
    requires_confirmation: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "risk": self.risk,
            "requires_confirmation": self.requires_confirmation,
        }
