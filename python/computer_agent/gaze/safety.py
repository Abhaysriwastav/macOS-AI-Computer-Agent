from __future__ import annotations

import logging
import math
import time
from typing import Any, Callable

# Silence pynput untrusted accessibility warning logs
logging.getLogger("pynput").setLevel(logging.ERROR)

try:
    from pynput import keyboard, mouse
except ImportError:
    keyboard = None
    mouse = None



class PhysicalMouseMonitor:
    """Detects physical trackpad/mouse motion to yield priority back to human hardware."""

    def __init__(self, override_cooldown: float = 1.5) -> None:
        self.override_cooldown = override_cooldown
        self.last_physical_move_time: float = 0.0
        self._listener: mouse.Listener | None = None
        self._last_x: float | None = None
        self._last_y: float | None = None
        self._ignore_synthetic: bool = False

    def start(self) -> None:
        if mouse is None or self._listener is not None:
            return
        try:
            self._listener = mouse.Listener(on_move=self._on_move)
            self._listener.daemon = True
            self._listener.start()
        except Exception:
            self._listener = None

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None

    def _on_move(self, x: float, y: float) -> None:
        if self._ignore_synthetic:
            return
        if self._last_x is not None and self._last_y is not None:
            dist = math.hypot(x - self._last_x, y - self._last_y)
            if dist > 2.0:
                self.last_physical_move_time = time.time()
        self._last_x = x
        self._last_y = y

    def mark_synthetic_warp(self, x: float, y: float) -> None:
        """Notifies monitor of synthetic warp so it doesn't trigger physical override."""
        self._last_x = x
        self._last_y = y

    def is_physical_override_active(self) -> bool:
        """Returns True if the user recently moved the physical mouse/trackpad."""
        return (time.time() - self.last_physical_move_time) < self.override_cooldown


class GazeHotkeyManager:
    """Manages global keyboard shortcuts (e.g. F12 or Alt+G) to toggle gaze tracking on/off."""

    def __init__(self, toggle_key: str = "f12", on_toggle: Callable[[bool], None] | None = None) -> None:
        self.toggle_key = toggle_key.lower()
        self.on_toggle = on_toggle
        self.is_enabled: bool = True
        self.is_holding_modifier: bool = False
        self._listener: keyboard.Listener | None = None

    def start(self) -> None:
        if keyboard is None or self._listener is not None:
            return
        try:
            self._listener = keyboard.Listener(
                on_press=self._on_press,
                on_release=self._on_release,
            )
            self._listener.daemon = True
            self._listener.start()
        except Exception:
            self._listener = None

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None

    def _on_press(self, key: Any) -> None:
        key_str = self._key_to_str(key)
        # Check hold modifier
        if key_str in ("alt", "alt_l", "alt_r", "option", "ctrl", "ctrl_l", "ctrl_r", "caps_lock"):
            self.is_holding_modifier = True

        # Check toggle shortcut
        if key_str == self.toggle_key or (self.toggle_key == "f12" and str(key) == "Key.f12"):
            self.is_enabled = not self.is_enabled
            if self.on_toggle:
                self.on_toggle(self.is_enabled)

    def _on_release(self, key: Any) -> None:
        key_str = self._key_to_str(key)
        if key_str in ("alt", "alt_l", "alt_r", "option", "ctrl", "ctrl_l", "ctrl_r", "caps_lock"):
            self.is_holding_modifier = False

    def _key_to_str(self, key: Any) -> str:
        if hasattr(key, "name") and key.name:
            return str(key.name).lower()
        if hasattr(key, "char") and key.char:
            return str(key.char).lower()
        return str(key).lower().replace("key.", "")


class DwellFixationDetector:
    """Detects deliberate gaze dwell/fixation on a target before triggering action."""

    def __init__(self, dwell_time_ms: float = 350.0, fixation_radius_px: float = 35.0) -> None:
        self.dwell_time_sec = dwell_time_ms / 1000.0
        self.fixation_radius_px = fixation_radius_px
        self.anchor_x: float | None = None
        self.anchor_y: float | None = None
        self.fixation_start_time: float | None = None

    def update(self, x: float, y: float) -> bool:
        """Returns True once gaze has remained fixated within radius for dwell duration."""
        now = time.time()
        if self.anchor_x is None or self.anchor_y is None:
            self.anchor_x = x
            self.anchor_y = y
            self.fixation_start_time = now
            return False

        dist = math.hypot(x - self.anchor_x, y - self.anchor_y)
        if dist <= self.fixation_radius_px:
            if self.fixation_start_time and (now - self.fixation_start_time) >= self.dwell_time_sec:
                return True
        else:
            # Reset anchor on saccade
            self.anchor_x = x
            self.anchor_y = y
            self.fixation_start_time = now

        return False

    def reset(self) -> None:
        self.anchor_x = None
        self.anchor_y = None
        self.fixation_start_time = None


class GazeSafetyController:
    """Master controller enforcing deadzones, hotkey toggles, hold keys, and physical mouse override."""

    def __init__(
        self,
        *,
        deadzone_px: float = 15.0,
        enable_physical_override: bool = True,
        override_cooldown: float = 1.5,
        toggle_hotkey: str = "f12",
        require_hold_key: bool = False,
        dwell_ms: float = 0.0,
    ) -> None:
        self.deadzone_px = deadzone_px
        self.require_hold_key = require_hold_key
        self.dwell_ms = dwell_ms

        self.mouse_monitor = PhysicalMouseMonitor(override_cooldown=override_cooldown) if enable_physical_override else None
        self.hotkey_manager = GazeHotkeyManager(toggle_key=toggle_hotkey)
        self.dwell_detector = DwellFixationDetector(dwell_time_ms=dwell_ms) if dwell_ms > 0 else None

        self.last_applied_x: float | None = None
        self.last_applied_y: float | None = None

    def start(self) -> None:
        if self.mouse_monitor:
            self.mouse_monitor.start()
        self.hotkey_manager.start()

    def stop(self) -> None:
        if self.mouse_monitor:
            self.mouse_monitor.stop()
        self.hotkey_manager.stop()

    def should_apply_gaze(self, pixel_x: float, pixel_y: float, face_detected: bool = True) -> tuple[bool, str]:
        """Evaluates all safety constraints.

        Returns (can_apply, reason).
        """
        # 1. Check face detection
        if not face_detected:
            return False, "face_lost"

        # 2. Check toggle hotkey (e.g. F12)
        if not self.hotkey_manager.is_enabled:
            return False, "toggled_off"

        # 3. Check hold key requirement (e.g. Option/Alt held down)
        if self.require_hold_key and not self.hotkey_manager.is_holding_modifier:
            return False, "hold_key_not_pressed"


        # 4. Check physical mouse / trackpad override
        if self.mouse_monitor and self.mouse_monitor.is_physical_override_active():
            return False, "physical_mouse_override"

        # 5. Check deadzone
        if self.last_applied_x is not None and self.last_applied_y is not None:
            delta = math.hypot(pixel_x - self.last_applied_x, pixel_y - self.last_applied_y)
            if delta < self.deadzone_px:
                return False, "within_deadzone"

        # 6. Check dwell threshold if configured
        if self.dwell_detector:
            is_fixated = self.dwell_detector.update(pixel_x, pixel_y)
            if not is_fixated:
                return False, "dwelling"

        return True, "ok"


    def record_applied(self, pixel_x: float, pixel_y: float) -> None:
        self.last_applied_x = pixel_x
        self.last_applied_y = pixel_y
        if self.mouse_monitor:
            self.mouse_monitor.mark_synthetic_warp(pixel_x, pixel_y)
