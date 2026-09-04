from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any


class ImageHandler:
    """Local, offline macOS image inspection, viewer, and organization utilities."""

    SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".heic", ".tiff", ".bmp", ".gif"}

    def __init__(self) -> None:
        pass

    def open_image(self, path: str, app: str = "Preview") -> dict[str, Any]:
        """Opens a local image in native macOS Preview or specified application."""
        expanded = os.path.expanduser(path)
        if not os.path.exists(expanded):
            return {"status": "error", "message": f"Image file not found: {path}"}

        try:
            subprocess.run(["open", "-a", app, expanded], capture_output=True, check=False)
            return {"status": "ok", "action": "open_image", "path": expanded, "app": app}
        except Exception as err:
            return {"status": "error", "message": str(err)}

    def reveal_image(self, path: str) -> dict[str, Any]:
        """Reveals and selects the image file in macOS Finder."""
        expanded = os.path.expanduser(path)
        if not os.path.exists(expanded):
            return {"status": "error", "message": f"Image file not found: {path}"}

        try:
            subprocess.run(["open", "-R", expanded], capture_output=True, check=False)
            return {"status": "ok", "action": "reveal_image", "path": expanded}
        except Exception as err:
            return {"status": "error", "message": str(err)}

    def inspect_image(self, path: str) -> dict[str, Any]:
        """Extracts offline image metadata (dimensions, format, file size, color profile) via native macOS sips."""
        expanded = os.path.expanduser(path)
        p = Path(expanded)
        if not p.exists() or not p.is_file():
            return {"status": "error", "message": f"Image file not found: {path}"}

        file_size = p.stat().st_size
        metadata: dict[str, Any] = {
            "status": "ok",
            "path": str(p),
            "filename": p.name,
            "extension": p.suffix.lower(),
            "file_size_bytes": file_size,
            "width": None,
            "height": None,
            "format": p.suffix.lstrip(".").upper(),
            "color_space": None,
        }

        # Query native macOS sips tool for detailed geometry and color space
        try:
            proc = subprocess.run(["sips", "-g", "all", str(p)], capture_output=True, text=True, check=False)
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    line = line.strip()
                    if line.startswith("pixelWidth:"):
                        metadata["width"] = int(line.split(":", 1)[1].strip())
                    elif line.startswith("pixelHeight:"):
                        metadata["height"] = int(line.split(":", 1)[1].strip())
                    elif line.startswith("format:"):
                        metadata["format"] = line.split(":", 1)[1].strip().upper()
                    elif line.startswith("space:"):
                        metadata["color_space"] = line.split(":", 1)[1].strip()
        except Exception:
            pass

        return metadata

    def list_recent_images(self, directory: str = "~/Desktop", limit: int = 10) -> list[dict[str, Any]]:
        """Scans a local directory for recent images, ordered by modification time."""
        dir_path = Path(os.path.expanduser(directory))
        if not dir_path.exists() or not dir_path.is_dir():
            return []

        images: list[Path] = []
        try:
            for item in dir_path.iterdir():
                if item.is_file() and item.suffix.lower() in self.SUPPORTED_EXTENSIONS:
                    images.append(item)
        except Exception:
            return []

        # Sort newest first
        images.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        results: list[dict[str, Any]] = []
        for img in images[:limit]:
            results.append(
                {
                    "name": img.name,
                    "path": str(img),
                    "size_bytes": img.stat().st_size,
                    "modified_at": img.stat().st_mtime,
                }
            )
        return results
