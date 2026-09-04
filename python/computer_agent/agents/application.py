from __future__ import annotations

import re
from typing import Any

from computer_agent.tools.os_adapter import OSAdapter


class ApplicationAgent:
    """Agent for dynamic application discovery, launching, and closing on macOS."""

    _CLOSE_PATTERN = re.compile(r"\b(?:close|quit|exit|terminate|kill|stop|shut\s+down)\b", re.IGNORECASE)

    def __init__(self, adapter: OSAdapter | None = None) -> None:
        self.adapter = adapter or OSAdapter()

    def _extract_app_name(self, task: str) -> str:
        cleaned = re.sub(r"[^a-z0-9\s]", " ", task.lower())
        cleaned = re.sub(
            r"^(?:please\s+|can\s+you\s+|could\s+you\s+|would\s+you\s+|to\s+|just\s+|open\s+|launch\s+|start\s+|run\s+|show\s+|display\s+|close\s+|quit\s+|exit\s+|terminate\s+|kill\s+|stop\s+)+",
            "",
            cleaned,
        ).strip()
        cleaned = re.sub(
            r"(?:\s+the|\s+please|\s+for\s+me|\s+now|\s+app|\s+application|\s+folder|\s+directory|\s+window)+$",
            "",
            cleaned,
        ).strip()
        cleaned = re.sub(r"^(?:the\s+)+", "", cleaned).strip()
        return cleaned.title() if cleaned else "Finder"

    def execute(self, task: str) -> dict[str, Any]:
        is_close = bool(self._CLOSE_PATTERN.search(task))
        app_name = self._extract_app_name(task)
        app_info = self.adapter.find_app(app_name) if hasattr(self.adapter, "find_app") else None
        resolved_name = app_info.get("name", app_name) if app_info else app_name

        action_name = "close_app" if is_close else "launch_app"
        result_payload: dict[str, Any] = {
            "action": action_name,
            "app": resolved_name,
        }
        if app_info and app_info.get("path"):
            result_payload["path"] = app_info["path"]

        return {
            "status": "ok",
            "agent": "application",
            "task": task,
            "result": result_payload,
        }
