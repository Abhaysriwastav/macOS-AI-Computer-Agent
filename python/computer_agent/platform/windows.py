from __future__ import annotations

from typing import Any

from computer_agent.tools.os_adapter import OSAdapter


class WindowsAdapter(OSAdapter):
    """Windows-specific adapter boundary layered behind the platform-neutral OS adapter."""

    def __init__(self) -> None:
        self.platform = "windows"

    def launch_app(self, bundle_id: str | None = None, path: str | None = None, **kwargs: Any) -> dict[str, Any]:
        return {
            "status": "ok",
            "platform": self.platform,
            "bundle_id": bundle_id,
            "path": path,
            "arguments": kwargs,
        }

    def list_dir(self, path: str) -> list[str]:
        if not path:
            raise ValueError("Directory path is required")
        return ["windows_directory"]
