from __future__ import annotations

import subprocess
import time
from typing import Any

from computer_agent.macos.accessibility import AccessibilityBridgeClient
from computer_agent.macos.vision_ocr import VisionOCRBridge
from computer_agent.tools.pacing import NaturalPacer


class UIInteractionAgent:
    """Specialized worker agent for UI automation, accessibility clicking, typing, and menu navigation."""

    def __init__(
        self,
        accessibility_client: AccessibilityBridgeClient | None = None,
        pacer: NaturalPacer | None = None,
        vision_ocr: VisionOCRBridge | None = None,
    ) -> None:
        self.accessibility = accessibility_client or AccessibilityBridgeClient()
        self.pacer = pacer or NaturalPacer()
        self.vision_ocr = vision_ocr or VisionOCRBridge()

    def click_element(self, text: str, role: str | None = None, app: str | None = None) -> dict[str, Any]:
        """Clicks a button, tab, checkbox, or UI element matching visible title text with visual OCR fallback."""
        self.pacer.micro_delay()
        res = self.accessibility.click_element_by_text(text, role=role, app=app)
        if res.get("status") in ("not_found", "error") and self.vision_ocr:
            ocr_res = self.vision_ocr.click_text(text)
            if ocr_res.get("status") == "ok":
                return {
                    "status": "ok",
                    "agent": "ui_interaction",
                    "action": "click_element",
                    "text": text,
                    "result": ocr_res,
                    "ocr_fallback": True,
                }
        return {
            "status": res.get("status", "ok"),
            "agent": "ui_interaction",
            "action": "click_element",
            "text": text,
            "result": res,
        }

    def open_menu(self, menu_name: str, item_name: str | None = None, app: str | None = None) -> dict[str, Any]:
        """Clicks a top menu bar item (e.g. File, Edit) or nested sub-menu item."""
        self.pacer.micro_delay()
        res = self.accessibility.open_menu_item(menu_name, item_name=item_name, app=app)
        return {
            "status": res.get("status", "ok"),
            "agent": "ui_interaction",
            "action": "open_menu",
            "menu": menu_name,
            "item": item_name,
            "result": res,
        }

    def type_text(self, text: str, target: str | None = None, press_enter: bool = False) -> dict[str, Any]:
        """Types text with natural human typing cadence and optional Return/Enter key."""
        if not text:
            return {"status": "ok", "agent": "ui_interaction", "action": "type_text", "chars_typed": 0}

        def _send_char(c: str) -> None:
            # AppleScript keystroke
            if c == '"':
                esc = '\\"'
            elif c == '\\':
                esc = '\\\\'
            else:
                esc = c
            subprocess.run(["osascript", "-e", f'tell application "System Events" to keystroke "{esc}"'], check=False, capture_output=True)

        # Simulate typing with natural cadence
        delays = self.pacer.simulate_typing(text, type_fn=_send_char)

        if press_enter:
            time.sleep(0.15)
            subprocess.run(["osascript", "-e", 'tell application "System Events" to key code 36'], check=False, capture_output=True)

        return {
            "status": "ok",
            "agent": "ui_interaction",
            "action": "type_text",
            "text": text,
            "press_enter": press_enter,
            "chars_typed": len(text),
            "total_typing_time_ms": sum(delays) * 1000,
        }


    def clear_text(self) -> dict[str, Any]:
        """Selects all text and deletes it in the active field (Command + A, Delete)."""
        self.pacer.micro_delay()
        script = '''
tell application "System Events"
    keystroke "a" using {command down}
    delay 0.05
    key code 51
end tell
'''
        proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)
        return {
            "status": "ok" if proc.returncode == 0 else "failed",
            "agent": "ui_interaction",
            "action": "clear_text",
        }

    def delete_word(self) -> dict[str, Any]:
        """Deletes the previous word in the active field (Option + Delete)."""
        self.pacer.micro_delay()
        script = 'tell application "System Events" to key code 51 using {option down}'
        proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)
        return {
            "status": "ok" if proc.returncode == 0 else "failed",
            "agent": "ui_interaction",
            "action": "delete_word",
        }

    def delete_line(self) -> dict[str, Any]:
        """Deletes the entire line in the active field (Command + Delete)."""
        self.pacer.micro_delay()
        script = 'tell application "System Events" to key code 51 using {command down}'
        proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)
        return {
            "status": "ok" if proc.returncode == 0 else "failed",
            "agent": "ui_interaction",
            "action": "delete_line",
        }

    def backspace(self, count: int = 1) -> dict[str, Any]:
        """Sends one or more backspace keypresses."""
        self.pacer.micro_delay()
        script = "\n".join(['tell application "System Events" to key code 51' for _ in range(max(1, min(count, 50)))])
        proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)
        return {
            "status": "ok" if proc.returncode == 0 else "failed",
            "agent": "ui_interaction",
            "action": "backspace",
            "count": count,
        }

    def press_hotkey(self, keys: list[str]) -> dict[str, Any]:

        """Sends native macOS keyboard shortcut (e.g. ['command', 's'], ['command', 'w'])."""
        if not keys:
            return {"status": "error", "agent": "ui_interaction", "error": "No keys provided"}

        key_char = keys[-1].lower()
        modifiers: list[str] = []
        for k in keys[:-1]:
            kl = k.lower()
            if kl in ("command", "cmd"):
                modifiers.append("command down")
            elif kl in ("option", "alt"):
                modifiers.append("option down")
            elif kl in ("control", "ctrl"):
                modifiers.append("control down")
            elif kl in ("shift",):
                modifiers.append("shift down")

        mod_str = " using {" + ", ".join(modifiers) + "}" if modifiers else ""
        script = f'tell application "System Events" to keystroke "{key_char}"{mod_str}'
        proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)

        return {
            "status": "ok" if proc.returncode == 0 else "failed",
            "agent": "ui_interaction",
            "action": "press_hotkey",
            "keys": keys,
        }

    def focus_window(self, app_name: str) -> dict[str, Any]:
        """Foregrounds target application window."""
        script = f'tell application "{app_name}" to activate'
        proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)
        return {
            "status": "ok" if proc.returncode == 0 else "failed",
            "agent": "ui_interaction",
            "action": "focus_window",
            "app": app_name,
        }

    def execute(self, task: str, **kwargs: Any) -> dict[str, Any]:
        """Generic dispatch for UI interaction tasks."""
        action = kwargs.get("action")
        if action == "click_element" or "click" in task.lower():
            text = kwargs.get("text") or kwargs.get("target") or task.replace("click", "").strip()
            return self.click_element(text, role=kwargs.get("role"), app=kwargs.get("app"))
        if action == "open_menu" or "menu" in task.lower():
            menu = kwargs.get("menu") or kwargs.get("menu_name") or "File"
            return self.open_menu(menu, item_name=kwargs.get("item"), app=kwargs.get("app"))
        if action == "type_text" or "type" in task.lower() or "write" in task.lower():
            text = kwargs.get("text") or task.replace("type", "").replace("write", "").strip()
            press_enter = bool(kwargs.get("press_enter", False)) or ("search" in task.lower() or "enter" in task.lower())
            return self.type_text(text, target=kwargs.get("target"), press_enter=press_enter)

        if action == "press_hotkey" or "hotkey" in task.lower() or "shortcut" in task.lower():
            keys = kwargs.get("keys") or ["command", "s"]
            return self.press_hotkey(keys)
        if action == "focus_window" or "focus" in task.lower():
            app = kwargs.get("app") or task.replace("focus", "").strip()
            return self.focus_window(app)

        return self.click_element(task)
