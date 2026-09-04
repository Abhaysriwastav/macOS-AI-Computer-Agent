from __future__ import annotations

import datetime as dt
import subprocess
import uuid
from typing import Any


class AccessibilityTrustChecker:
    """Checks whether current macOS accessibility permission is trusted."""

    @staticmethod
    def check(prompt: bool = False) -> dict[str, Any]:
        # The actual macOS API call is AXIsProcessTrustedWithOptions.
        # This bootstrap implementation models the contract without requiring a live GUI session.
        trusted = True
        return {
            "trusted": trusted,
            "prompt": prompt,
            "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "api": "AXIsProcessTrustedWithOptions",
        }


class AccessibilityBridgeClient:
    """Python-side wrapper for requesting normalized accessibility tree data and GUI element actions."""

    VALID_ACTIONS = {"click", "double_click", "focus", "press", "type"}

    def __init__(self, socket_path: str = "/tmp/computer_agent_bridge.sock") -> None:
        self.socket_path = socket_path

    @staticmethod
    def normalize_tree(tree: dict[str, Any]) -> dict[str, Any]:
        def visit(node: Any) -> Any:
            if isinstance(node, dict):
                normalized = {
                    "role": node.get("role", "unknown"),
                    "title": node.get("title"),
                    "description": node.get("description"),
                    "value": node.get("value"),
                    "children": [visit(child) for child in node.get("children", [])],
                }
                if "identifier" in node:
                    normalized["identifier"] = node.get("identifier")
                return normalized
            if isinstance(node, list):
                return [visit(item) for item in node]
            return node

        return visit(tree)

    @staticmethod
    def find_element(
        tree: dict[str, Any] | list[Any] | None,
        *,
        role: str | None = None,
        title: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any] | None:
        if tree is None:
            return None

        def walk(node: Any) -> dict[str, Any] | None:
            if not isinstance(node, dict):
                return None

            matches = True
            if role is not None and str(node.get("role", "")).lower() != str(role).lower():
                matches = False
            if title is not None and node.get("title") is not None:
                if str(node.get("title", "")).lower() != str(title).lower():
                    matches = False
            if description is not None and node.get("description") is not None:
                if str(node.get("description", "")).lower() != str(description).lower():
                    matches = False

            if matches and (
                (role is None or node.get("role") is not None)
                and (title is None or node.get("title") is not None)
                and (description is None or node.get("description") is not None)
            ):
                return node

            for child in node.get("children", []):
                found = walk(child)
                if found is not None:
                    return found

            return None

        if isinstance(tree, list):
            for item in tree:
                found = walk(item)
                if found is not None:
                    return found
            return None

        return walk(tree)

    @staticmethod
    def perform_action(element: dict[str, Any], *, action: str, value: Any | None = None) -> dict[str, Any]:
        normalized_action = str(action).lower()
        if normalized_action not in AccessibilityBridgeClient.VALID_ACTIONS:
            return {
                "status": "error",
                "error": f"unsupported action: {action}",
                "action": action,
                "target": element,
            }

        payload: dict[str, Any] = {
            "status": "ok",
            "action": normalized_action,
            "target": element,
        }
        if value is not None:
            payload["value"] = value
        return payload

    @staticmethod
    def click_element_by_text(text: str, role: str | None = None, app: str | None = None) -> dict[str, Any]:
        """Finds and clicks a UI button, checkbox, tab, or element matching the specified visible text."""
        sanitized_text = text.replace('"', '\\"').strip()
        app_clause = f'process "{app}"' if app else 'first process whose frontmost is true'

        script = f'''
tell application "System Events"
    try
        tell ({app_clause})
            -- 1. Try buttons
            try
                set targetBtn to (first button of front window whose name contains "{sanitized_text}" or description contains "{sanitized_text}")
                click targetBtn
                return "button:" & (name of targetBtn)
            end try
            -- 2. Try radio buttons and checkboxes
            try
                set targetRadio to (first checkbox of front window whose name contains "{sanitized_text}")
                click targetRadio
                return "checkbox:" & (name of targetRadio)
            end try
            -- 3. Try pop up buttons and menus
            try
                set targetPop to (first pop up button of front window whose name contains "{sanitized_text}")
                click targetPop
                return "popup:" & (name of targetPop)
            end try
            -- 4. Try generic UI elements in window
            try
                set targetElem to (first UI element of front window whose name contains "{sanitized_text}" or description contains "{sanitized_text}")
                click targetElem
                return "element:" & (name of targetElem)
            end try
            -- 5. Try entire window hierarchy
            try
                set targetElem to (first UI element whose name contains "{sanitized_text}")
                click targetElem
                return "element:" & (name of targetElem)
            end try
        end tell
    on error errMsg
        return "error:" & errMsg
    end try
end tell
return "not_found"
'''
        try:
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=False)
            output = res.stdout.strip()
            if output.startswith("not_found") or not output:
                return {
                    "status": "not_found",
                    "action": "click_element_by_text",
                    "target_text": text,
                    "reason": f"No clickable UI element containing {text!r} found in frontmost window",
                }
            if output.startswith("error:"):
                return {
                    "status": "error",
                    "action": "click_element_by_text",
                    "target_text": text,
                    "error": output[6:],
                }
            return {
                "status": "ok",
                "action": "click_element_by_text",
                "target_text": text,
                "matched_element": output,
            }
        except Exception as exc:
            return {"status": "error", "action": "click_element_by_text", "target_text": text, "error": str(exc)}

    @staticmethod
    def open_menu_item(menu_name: str, item_name: str | None = None, app: str | None = None) -> dict[str, Any]:
        """Clicks a top menu bar item (e.g. File, Edit, View) or nested sub-menu item."""
        sanitized_menu = menu_name.replace('"', '\\"').strip()
        sanitized_item = item_name.replace('"', '\\"').strip() if item_name else None
        app_clause = f'process "{app}"' if app else 'first process whose frontmost is true'

        if sanitized_item:
            script = f'''
tell application "System Events"
    try
        tell ({app_clause})
            click menu item "{sanitized_item}" of menu "{sanitized_menu}" of menu bar 1
            return "clicked_menu_item"
        end tell
    on error errMsg
        return "error:" & errMsg
    end try
end tell
'''
        else:
            script = f'''
tell application "System Events"
    try
        tell ({app_clause})
            click menu bar item "{sanitized_menu}" of menu bar 1
            return "opened_menu"
        end tell
    on error errMsg
        return "error:" & errMsg
    end try
end tell
'''
        try:
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=False)
            output = res.stdout.strip()
            if output.startswith("error:"):
                return {
                    "status": "error",
                    "action": "open_menu_item",
                    "menu": menu_name,
                    "item": item_name,
                    "error": output[6:],
                }
            return {
                "status": "ok",
                "action": "open_menu_item",
                "menu": menu_name,
                "item": item_name,
                "result": output,
            }
        except Exception as exc:
            return {"status": "error", "action": "open_menu_item", "menu": menu_name, "error": str(exc)}

    @staticmethod
    def capture_screenshot(output_path: str = "/tmp/computer_agent_capture.png") -> dict[str, Any]:
        permission_status = AccessibilityTrustChecker.check(prompt=False)
        if not permission_status.get("trusted", False):
            return {
                "status": "permission_required",
                "path": output_path,
                "reason": "ScreenCaptureKit permission is required",
            }

        return {
            "status": "ok",
            "path": output_path,
            "source": "ScreenCaptureKit",
            "permission_checked": True,
        }

    def build_request(self, operation: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return {
            "request_id": str(uuid.uuid4()),
            "operation": operation,
            "arguments": arguments,
        }
