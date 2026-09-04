from __future__ import annotations

import ctypes
import time
from ctypes import Structure, c_double, c_int, c_uint32, c_void_p

from .safety import GazeSafetyController


class CGPoint(Structure):
    _fields_ = [("x", c_double), ("y", c_double)]


class GazePointer:
    """macOS system mouse cursor and click controller with safety gates, hotkeys, and physical override."""

    def __init__(self, safety: GazeSafetyController | None = None) -> None:
        self.safety = safety or GazeSafetyController()
        self._cg = None
        try:
            self._cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            self._cg.CGWarpMouseCursorPosition.argtypes = [CGPoint]
            self._cg.CGWarpMouseCursorPosition.restype = c_int

            self._cg.CGEventCreateMouseEvent.argtypes = [c_void_p, c_uint32, CGPoint, c_uint32]
            self._cg.CGEventCreateMouseEvent.restype = c_void_p

            self._cg.CGEventPost.argtypes = [c_uint32, c_void_p]
            self._cg.CGEventPost.restype = None
        except Exception:
            self._cg = None

    def start(self) -> None:
        self.safety.start()

    def stop(self) -> None:
        self.safety.stop()

    def move_cursor(self, pixel_x: float, pixel_y: float) -> bool:
        """Unconditionally warps the macOS mouse cursor to target coordinates."""
        if self._cg is None:
            return False
        try:
            pt = CGPoint(x=c_double(pixel_x), y=c_double(pixel_y))
            res = self._cg.CGWarpMouseCursorPosition(pt)
            return res == 0
        except Exception:
            return False

    def move_cursor_safe(self, pixel_x: float, pixel_y: float, face_detected: bool = True) -> tuple[bool, str]:
        """Warps cursor only if all safety gates pass (deadzone, hotkey, physical mouse override)."""
        can_apply, reason = self.safety.should_apply_gaze(pixel_x, pixel_y, face_detected=face_detected)
        if not can_apply:
            return False, reason

        success = self.move_cursor(pixel_x, pixel_y)
        if success:
            self.safety.record_applied(pixel_x, pixel_y)
            return True, "applied"
        return False, "core_graphics_error"

    def click(self, pixel_x: float | None = None, pixel_y: float | None = None) -> bool:
        """Performs a native mouse left click at specified or current coordinates."""
        if self._cg is None:
            return False
        try:
            cur_x = pixel_x if pixel_x is not None else (self.safety.last_applied_x or 500.0)
            cur_y = pixel_y if pixel_y is not None else (self.safety.last_applied_y or 500.0)
            if pixel_x is not None and pixel_y is not None:
                self.move_cursor(pixel_x, pixel_y)

            pt = CGPoint(x=c_double(cur_x), y=c_double(cur_y))
            # kCGEventLeftMouseDown = 1, kCGEventLeftMouseUp = 2, kCGMouseButtonLeft = 0, kCGHIDEventTap = 0
            down_ev = self._cg.CGEventCreateMouseEvent(None, 1, pt, 0)
            up_ev = self._cg.CGEventCreateMouseEvent(None, 2, pt, 0)
            if down_ev and up_ev:
                self._cg.CGEventPost(0, down_ev)
                time.sleep(0.04)
                self._cg.CGEventPost(0, up_ev)
                return True
        except Exception:
            pass
        return False

    def double_click(self, pixel_x: float | None = None, pixel_y: float | None = None) -> bool:
        """Performs a native mouse double click at specified or current coordinates."""
        c1 = self.click(pixel_x, pixel_y)
        time.sleep(0.08)
        c2 = self.click(pixel_x, pixel_y)
        return c1 and c2
