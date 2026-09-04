from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger("computer_agent.vision_ocr")


class VisionOCRBridge:
    """Offline visual OCR bridge powered by Apple's native Vision framework (VNRecognizeTextRequest).

    Used as an automatic fallback when standard accessibility trees (System Events) cannot locate
    non-standard, custom, or web/Electron UI elements.
    """

    def __init__(self, binary_path: str | Path | None = None) -> None:
        if binary_path:
            self.binary_path = Path(binary_path)
        else:
            # Look relative to repo root
            root = Path(__file__).resolve().parents[4]  # python/computer_agent/macos/vision_ocr.py -> repo root
            compiled = root / "macos" / "VisionBridge" / "bin" / "vision_ocr"
            swift_src = root / "macos" / "VisionBridge" / "VisionOCR.swift"
            if compiled.exists() and os.access(compiled, os.X_OK):
                self.binary_path = compiled
            else:
                self.binary_path = swift_src

    def recognize(self, image_path: str | Path, search_term: str | None = None) -> dict[str, Any]:
        """Runs offline Vision framework OCR over the specified image."""
        img_str = str(image_path)
        if not os.path.exists(img_str):
            return {"status": "error", "error": f"Image not found: {img_str}", "matches": []}

        cmd: list[str]
        if str(self.binary_path).endswith(".swift"):
            cmd = ["swift", str(self.binary_path), img_str]
        else:
            cmd = [str(self.binary_path), img_str]

        if search_term:
            cmd.append(search_term)

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=10.0)
            if res.returncode != 0:
                logger.warning("Vision OCR failed with exit code %d: %s", res.returncode, res.stderr)
                return {"status": "error", "error": res.stderr.strip() or "Vision OCR error", "matches": []}

            data = json.loads(res.stdout)
            return data
        except Exception as exc:
            logger.error("Vision OCR execution error: %s", exc)
            return {"status": "error", "error": str(exc), "matches": []}

    def find_element(self, text: str, image_path: str | Path | None = None) -> dict[str, Any] | None:
        """Locates the bounding box and screen center coordinates of text on screen or image."""
        temp_img: str | None = None
        target_path = image_path
        if not target_path:
            tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
            temp_img = tmp.name
            tmp.close()
            # Capture silent screen snapshot
            subprocess.run(["screencapture", "-x", temp_img], check=False, capture_output=True)
            target_path = temp_img

        try:
            ocr_res = self.recognize(target_path, search_term=text)
            matches = ocr_res.get("matches", [])
            if not matches:
                return None

            # Sort by confidence descending and pick highest confidence match
            sorted_matches = sorted(matches, key=lambda m: m.get("confidence", 0.0), reverse=True)
            best = sorted_matches[0]
            box = best.get("box", {})
            return {
                "text": best.get("text", text),
                "confidence": best.get("confidence", 1.0),
                "center_x": float(box.get("center_x", 0.0)),
                "center_y": float(box.get("center_y", 0.0)),
                "box": box,
            }
        finally:
            if temp_img and os.path.exists(temp_img):
                try:
                    os.unlink(temp_img)
                except Exception:
                    pass

    def click_text(self, text: str, image_path: str | Path | None = None) -> dict[str, Any]:
        """Locates text via Vision OCR and clicks its center coordinates."""
        elem = self.find_element(text, image_path=image_path)
        if not elem:
            return {
                "status": "not_found",
                "action": "click_element_by_ocr",
                "target_text": text,
                "reason": f"Vision OCR found no visual match for text {text!r}",
            }

        cx = elem["center_x"]
        cy = elem["center_y"]

        # Click using AppleScript / CoreGraphics
        click_script = f'''
tell application "System Events"
    do shell script "python3 -c 'import Quartz; evt = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseDown, ({cx}, {cy}), Quartz.kCGMouseButtonLeft); Quartz.CGEventPost(Quartz.kCGHIDEventTap, evt); evt = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseUp, ({cx}, {cy}), Quartz.kCGMouseButtonLeft); Quartz.CGEventPost(Quartz.kCGHIDEventTap, evt)'"
end tell
'''
        subprocess.run(["osascript", "-e", click_script], check=False, capture_output=True)

        return {
            "status": "ok",
            "action": "click_element_by_ocr",
            "target_text": text,
            "matched_text": elem["text"],
            "confidence": elem["confidence"],
            "coordinates": (cx, cy),
            "ocr_fallback": True,
        }
