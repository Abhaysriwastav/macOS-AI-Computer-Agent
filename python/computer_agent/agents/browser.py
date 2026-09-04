from __future__ import annotations

from typing import Any

from computer_agent.safety.permission_manager import PermissionManager
from computer_agent.tools.action_executor import ActionExecutor
from computer_agent.tools.os_adapter import OSAdapter


class BrowserAgent:
    """Optional browser agent for inspection and basic semantic navigation/search."""

    def __init__(self, executor: ActionExecutor | None = None, permission_manager: PermissionManager | None = None) -> None:
        self.executor = executor or ActionExecutor(adapter=OSAdapter(), permission_manager=permission_manager or PermissionManager())

    def execute(self, task: str, *, url: str | None = None, query: str | None = None, site: str | None = None) -> dict[str, Any]:
        lower = task.lower()
        if "search" in lower or query:
            result = self.executor.execute(
                "browser_search",
                {"query": query or task, "site": site},
                user_confirmed=False,
            )
            return {"status": result["status"], "agent": "browser", "task": task, "result": result}
        if url:
            result = self.executor.execute("browser_navigate", {"url": url}, user_confirmed=False)
            return {"status": result["status"], "agent": "browser", "task": task, "result": result}
        result = self.executor.execute("browser_get_state", {"url": url, "title": "Current page"}, user_confirmed=False)
        return {"status": result["status"], "agent": "browser", "task": task, "result": result}
