from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any


from computer_agent.tools.os_adapter import OSAdapter


class FileAgent:
    """Agent for deterministic file system operations, file searching, directory listing, and file creation."""

    def __init__(self, adapter: OSAdapter | None = None) -> None:
        self.adapter = adapter or OSAdapter()

    def find_file(self, filename: str, search_dir: str = "~") -> dict[str, Any]:
        """Locates a file across the macOS filesystem using Spotlight mdfind and recursive search."""
        target = filename.strip()
        expanded_dir = os.path.expanduser(search_dir)

        # 1. Direct path check
        direct = Path(os.path.expanduser(target))
        if direct.exists():
            return {
                "status": "ok",
                "agent": "file",
                "action": "find_file",
                "filename": direct.name,
                "path": str(direct.resolve()),
                "found": True,
            }

        # 2. Spotlight metadata search (mdfind)
        try:
            cmd = ["mdfind", "-onlyin", expanded_dir, f'kMDItemFSName == "*{target}*"c']
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            lines = [l.strip() for l in proc.stdout.splitlines() if l.strip()]
            if lines:
                return {
                    "status": "ok",
                    "agent": "file",
                    "action": "find_file",
                    "filename": target,
                    "path": lines[0],
                    "all_matches": lines[:5],
                    "found": True,
                }
        except Exception:
            pass

        # 3. Fallback scan across common user directories with depth limit
        user_dirs = [
            os.path.expanduser("~/Desktop"),
            os.path.expanduser("~/Documents"),
            os.path.expanduser("~/Downloads"),
            "/tmp",
            tempfile.gettempdir(),
            os.getcwd(),
        ]
        if search_dir and os.path.expanduser(search_dir) not in user_dirs:
            user_dirs.insert(0, os.path.expanduser(search_dir))

        for sdir in user_dirs:
            if not os.path.exists(sdir):
                continue
            base_depth = sdir.rstrip(os.path.sep).count(os.path.sep)
            for root, dirs, files in os.walk(sdir):
                cur_depth = root.count(os.path.sep) - base_depth
                if cur_depth >= 2:
                    dirs.clear()
                for f in files:
                    if target.lower() in f.lower():
                        full = os.path.join(root, f)
                        return {
                            "status": "ok",
                            "agent": "file",
                            "action": "find_file",
                            "filename": target,
                            "path": full,
                            "found": True,
                        }



        return {
            "status": "not_found",
            "agent": "file",
            "action": "find_file",
            "filename": target,
            "path": None,
            "found": False,
        }

    def list_dir(self, path: str = "~") -> dict[str, Any]:
        """Lists directory contents."""
        items = self.adapter.list_dir(path)
        return {
            "status": "ok",
            "agent": "file",
            "action": "list_dir",
            "path": os.path.expanduser(path),
            "items": items,
        }

    def create_file(self, path: str, content: str = "") -> dict[str, Any]:
        """Creates a new file with specified content."""
        res = self.adapter.write_file(path, content)
        return {
            "status": "ok",
            "agent": "file",
            "action": "create_file",
            "path": os.path.expanduser(path),
            "bytes_written": res.get("bytes_written", len(content)),
        }

    def read_file(self, path: str) -> dict[str, Any]:
        """Reads file content."""
        content = self.adapter.read_file(path)
        return {
            "status": "ok",
            "agent": "file",
            "action": "read_file",
            "path": os.path.expanduser(path),
            "content": content,
        }

    def execute(self, task: str, **kwargs: Any) -> dict[str, Any]:
        """Dispatches file tasks based on intent or arguments."""
        action = kwargs.get("action")
        path = kwargs.get("path") or "/tmp"

        if action == "find_file" or "find" in task.lower() or "search" in task.lower():
            fname = kwargs.get("filename") or kwargs.get("name") or task.replace("find", "").replace("search", "").strip()
            return self.find_file(fname, search_dir=kwargs.get("search_dir", "~"))
        if action == "create_file" or "create" in task.lower() or "touch" in task.lower():
            return self.create_file(path, content=kwargs.get("content", ""))
        if action == "read_file" or "read" in task.lower():
            return self.read_file(path)

        return self.list_dir(path)
