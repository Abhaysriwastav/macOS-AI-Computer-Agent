from __future__ import annotations

import math
import re
from typing import Any


class ElementSnapper:
    """Snaps raw gaze coordinates to nearest interactive UI element bounding boxes in the accessibility tree."""

    def __init__(self, snap_radius: float = 0.08) -> None:
        self.snap_radius = snap_radius

    def snap(
        self,
        gaze_point: tuple[float, float],
        elements: list[dict[str, Any]] | None,
    ) -> tuple[tuple[float, float], dict[str, Any] | None, float]:
        """Snaps gaze coordinates to the closest UI element bounding box.

        Returns (snapped_coord, matched_element, confidence).
        """
        if not elements:
            return gaze_point, None, 0.75

        gx, gy = gaze_point
        best_element: dict[str, Any] | None = None
        best_center: tuple[float, float] | None = None
        min_dist = float("inf")
        direct_hit = False

        for el in elements:
            bounds = el.get("bounds") or el.get("frame")
            if bounds and len(bounds) >= 4:
                bx, by, bw, bh = bounds[0], bounds[1], bounds[2], bounds[3]
                cx = bx + bw / 2.0
                cy = by + bh / 2.0

                # 1. Direct bounding box containment
                if bx <= gx <= (bx + bw) and by <= gy <= (by + bh):
                    return (cx, cy), el, 0.98

                # 2. Distance to nearest element edge / center
                dist = math.hypot(gx - cx, gy - cy)
                if dist < min_dist:
                    min_dist = dist
                    best_element = el
                    best_center = (cx, cy)
            elif "x" in el and "y" in el:
                cx = float(el["x"])
                cy = float(el["y"])
                dist = math.hypot(gx - cx, gy - cy)
                if dist < min_dist:
                    min_dist = dist
                    best_element = el
                    best_center = (cx, cy)

        # 3. Gravitational snap within snap_radius
        if best_element and best_center and min_dist <= self.snap_radius:
            pull_factor = (self.snap_radius - min_dist) / self.snap_radius
            snapped_x = gx + pull_factor * (best_center[0] - gx)
            snapped_y = gy + pull_factor * (best_center[1] - gy)
            confidence = 0.88 + 0.10 * pull_factor
            return (snapped_x, snapped_y), best_element, confidence

        return gaze_point, None, 0.75


class GazeFusion:
    """Multimodal fusion resolver that fuses user eye-gaze coordinates with spoken commands and snaps to UI elements."""

    _DEICTIC_PATTERNS = {
        "open": re.compile(r"\b(?:open|launch|start|display|view)\s+(?:this|that|here|the\s+selected)\b", re.IGNORECASE),
        "click": re.compile(r"\b(?:click|tap|press|select|hit)\s+(?:this|that|here|on\s+this|on\s+that)\b", re.IGNORECASE),
        "double_click": re.compile(r"\b(?:double\s+click|double\s+tap)\s+(?:this|that|here)\b", re.IGNORECASE),
        "read": re.compile(r"\b(?:read|summarize|explain|what\s+is)\s+(?:this|that|here)\b", re.IGNORECASE),
        "close": re.compile(r"\b(?:close|dismiss|hide)\s+(?:this|that)\b", re.IGNORECASE),
        "focus": re.compile(r"\b(?:focus|switch\s+to|bring\s+up)\s+(?:this|that)\b", re.IGNORECASE),
    }

    def __init__(self, snapper: ElementSnapper | None = None) -> None:
        self.snapper = snapper or ElementSnapper()

    def _match_intent(self, transcript: str) -> str:
        text = transcript.lower().strip()
        for intent_name, pattern in self._DEICTIC_PATTERNS.items():
            if pattern.search(text):
                return intent_name
        if "open" in text and "this" in text:
            return "open"
        if "click" in text or "tap" in text:
            return "click"
        if "read" in text or "summarize" in text:
            return "read"
        return "general"

    def resolve(
        self,
        *,
        transcript: str,
        gaze_point: tuple[float, float],
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        context = context or {}
        lower = (transcript or "").lower().strip()
        intent = self._match_intent(lower)

        elements = context.get("elements") or context.get("ui_tree", {}).get("children")
        if not isinstance(elements, list):
            elements = None

        snapped_coord, matched_element, snap_confidence = self.snapper.snap(gaze_point, elements)

        if matched_element:
            resolution = matched_element.get("title") or matched_element.get("role") or "current_element"
            confidence = snap_confidence
        elif gaze_point[0] > 0.75 or gaze_point[1] > 0.75:
            resolution = "active_window"
            confidence = 0.82
        elif gaze_point[0] > 0.5:
            resolution = "current_element"
            confidence = 0.78
        else:
            resolution = "current_element"
            confidence = 0.74

        action_map = {
            "open": "open_target",
            "click": "click_element",
            "double_click": "double_click_element",
            "read": "read_document",
            "close": "close_window",
            "focus": "focus_target",
            "general": "general",
        }
        resolved_action = action_map.get(intent, "general")

        action_payload: dict[str, Any] = {
            "action": resolved_action,
            "target": resolution,
            "gaze_coords": snapped_coord,
            "raw_gaze_coords": gaze_point,
        }
        if matched_element:
            action_payload["element"] = matched_element
        if "window_title" in context:
            action_payload["window_title"] = context["window_title"]

        return {
            "status": "ok",
            "target": resolution,
            "confidence": confidence,
            "gaze_point": snapped_coord,
            "raw_gaze_point": gaze_point,
            "context": context,
            "intent": resolved_action,
            "action_payload": action_payload,
            "resolved_element": matched_element,
            "snapped": matched_element is not None,
        }
