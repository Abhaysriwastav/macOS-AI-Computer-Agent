from __future__ import annotations

from typing import Any


class PermissionManager:
    """Controls action safety based on risk class and tool policy."""

    _risk_matrix = {
        "low": "ALLOW",
        "medium": "CONFIRM",
        "high": "CONFIRM",
        "critical": "DENY",
    }

    def evaluate(self, action_name: str, risk: str, *, user_confirmed: bool = False) -> dict[str, Any]:
        normalized = (risk or "low").lower()
        decision = self._risk_matrix.get(normalized, "CONFIRM")

        if decision == "DENY":
            if user_confirmed:
                return {"action": action_name, "risk": normalized, "decision": "ALLOW", "reason": "critical action authorized by explicit user confirmation"}
            return {"action": action_name, "risk": normalized, "decision": "DENY", "reason": "critical action blocked without explicit user confirmation"}

        if decision == "CONFIRM" and not user_confirmed:
            return {"action": action_name, "risk": normalized, "decision": "CONFIRM", "reason": "requires explicit user confirmation"}

        return {"action": action_name, "risk": normalized, "decision": "ALLOW", "reason": "allowed"}
