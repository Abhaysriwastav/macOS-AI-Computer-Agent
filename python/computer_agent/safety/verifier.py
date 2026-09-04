from __future__ import annotations

from typing import Any


class ActionVerifier:
    """Verifies the observable state after an action to decide retry or block."""

    def verify(
        self,
        *,
        action_name: str,
        action_args: dict[str, Any],
        expected_state: dict[str, Any],
        observed_state: dict[str, Any],
    ) -> dict[str, Any]:
        if observed_state == expected_state:
            return {
                "status": "verified",
                "action": action_name,
                "retriable": False,
                "observed_state": observed_state,
            }
        return {
            "status": "retry",
            "action": action_name,
            "retriable": True,
            "expected_state": expected_state,
            "observed_state": observed_state,
            "retry_args": action_args,
        }
