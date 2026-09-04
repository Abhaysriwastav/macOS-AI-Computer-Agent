from __future__ import annotations

import re
import subprocess
from typing import Any


class SettingsNavigator:
    """Deep navigation to macOS System Settings preference panels via URL schemes and AppleScript."""

    # Canonical macOS Ventura, Sonoma, Sequoia, and Tahoe preference pane identifiers
    _PANE_SCHEMES: dict[str, str] = {
        "general": "x-apple.systempreferences:com.apple.systempreferences.GeneralSettings",
        "battery": "x-apple.systempreferences:com.apple.preference.battery",
        "displays": "x-apple.systempreferences:com.apple.preference.displays",
        "display": "x-apple.systempreferences:com.apple.preference.displays",
        "screen": "x-apple.systempreferences:com.apple.preference.displays",
        "sound": "x-apple.systempreferences:com.apple.preference.sound",
        "audio": "x-apple.systempreferences:com.apple.preference.sound",
        "wifi": "x-apple.systempreferences:com.apple.preference.network?Wi-Fi",
        "wi-fi": "x-apple.systempreferences:com.apple.preference.network?Wi-Fi",
        "internet": "x-apple.systempreferences:com.apple.preference.network",
        "network": "x-apple.systempreferences:com.apple.preference.network",
        "bluetooth": "x-apple.systempreferences:com.apple.preferences.Bluetooth",
        "notifications": "x-apple.systempreferences:com.apple.preference.notifications",
        "notification": "x-apple.systempreferences:com.apple.preference.notifications",
        "focus": "x-apple.systempreferences:com.apple.preference.notifications?Focus",
        "accessibility": "x-apple.systempreferences:com.apple.preference.universalaccess",
        "privacy": "x-apple.systempreferences:com.apple.preference.security?Privacy",
        "security": "x-apple.systempreferences:com.apple.preference.security",
        "appearance": "x-apple.systempreferences:com.apple.preference.Appearance",
        "darkmode": "x-apple.systempreferences:com.apple.preference.Appearance",
        "controlcenter": "x-apple.systempreferences:com.apple.preference.controlcenter",
        "control center": "x-apple.systempreferences:com.apple.preference.controlcenter",
        "siri": "x-apple.systempreferences:com.apple.preference.speech",
        "spotlight": "x-apple.systempreferences:com.apple.preference.spotlight",
        "wallpaper": "x-apple.systempreferences:com.apple.preference.desktopscreeneffect",
        "desktop": "x-apple.systempreferences:com.apple.preference.desktopscreeneffect",
        "screensaver": "x-apple.systempreferences:com.apple.preference.desktopscreeneffect",
        "screen saver": "x-apple.systempreferences:com.apple.preference.desktopscreeneffect",
        "lockscreen": "x-apple.systempreferences:com.apple.preference.security?ScreenSaver",
        "lock screen": "x-apple.systempreferences:com.apple.preference.security?ScreenSaver",
        "touchid": "x-apple.systempreferences:com.apple.preference.security?TouchID",
        "touch id": "x-apple.systempreferences:com.apple.preference.security?TouchID",
        "password": "x-apple.systempreferences:com.apple.preference.security",
        "passwords": "x-apple.systempreferences:com.apple.preference.security",
        "users": "x-apple.systempreferences:com.apple.preference.users",
        "keyboard": "x-apple.systempreferences:com.apple.preference.keyboard",
        "trackpad": "x-apple.systempreferences:com.apple.preference.trackpad",
        "mouse": "x-apple.systempreferences:com.apple.preference.mouse",
        "printers": "x-apple.systempreferences:com.apple.preference.printfax",
        "printer": "x-apple.systempreferences:com.apple.preference.printfax",
        "softwareupdate": "x-apple.systempreferences:com.apple.preferences.softwareupdate",
        "software update": "x-apple.systempreferences:com.apple.preferences.softwareupdate",
        "storage": "x-apple.systempreferences:com.apple.settings.Storage",
        "airdrop": "x-apple.systempreferences:com.apple.preference.general?AirDrop",
        "datetime": "x-apple.systempreferences:com.apple.preference.datetime",
        "date and time": "x-apple.systempreferences:com.apple.preference.datetime",
    }

    def normalize_pane_name(self, pane: str) -> str:
        cleaned = pane.lower().strip()
        cleaned = re.sub(r"^(?:open|navigate\s+to|go\s+to|show)\s+", "", cleaned)
        cleaned = re.sub(r"\s+(?:settings?|preferences?|pane|panel)$", "", cleaned)
        return cleaned.strip()

    def get_pane_url(self, pane: str) -> str | None:
        normalized = self.normalize_pane_name(pane)
        if normalized in self._PANE_SCHEMES:
            return self._PANE_SCHEMES[normalized]
        # Check without spaces/punctuation
        compact = re.sub(r"[^a-z0-9]", "", normalized)
        if compact in self._PANE_SCHEMES:
            return self._PANE_SCHEMES[compact]
        return None

    def list_available_panes(self) -> list[str]:
        return sorted(list(self._PANE_SCHEMES.keys()))

    def open_setting_pane(self, pane: str) -> dict[str, Any]:
        normalized = self.normalize_pane_name(pane)
        url = self.get_pane_url(pane)

        if not url:
            # Fallback to main System Settings / System Preferences app
            try:
                subprocess.run(["open", "-a", "System Settings"], check=False, capture_output=True)
                return {
                    "status": "ok",
                    "action": "open_setting_pane",
                    "pane": "main",
                    "url": None,
                    "target": "System Settings",
                }
            except Exception as exc:
                return {"status": "error", "action": "open_setting_pane", "error": str(exc)}

        try:
            subprocess.run(["open", url], check=False, capture_output=True)
            # Ensure System Settings is brought forward
            subprocess.run(
                ["osascript", "-e", 'tell application "System Settings" to activate'],
                check=False,
                capture_output=True,
            )
            return {
                "status": "ok",
                "action": "open_setting_pane",
                "pane": normalized,
                "url": url,
            }
        except Exception as exc:
            return {"status": "error", "action": "open_setting_pane", "error": str(exc)}
