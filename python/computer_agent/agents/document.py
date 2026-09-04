from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from computer_agent.safety.permission_manager import PermissionManager
from computer_agent.tools.action_executor import ActionExecutor
from computer_agent.tools.os_adapter import OSAdapter


class DocumentAgent:
    """Specialized agent for opening, reading, jumping pages, editing, appending, and saving documents offline on macOS."""

    def __init__(
        self,
        executor: ActionExecutor | None = None,
        permission_manager: PermissionManager | None = None,
        adapter: OSAdapter | None = None,
    ) -> None:
        self.adapter = adapter or OSAdapter()
        self.executor = executor or ActionExecutor(adapter=self.adapter, permission_manager=permission_manager or PermissionManager())

    def open_document(self, path: str, app: str | None = None) -> dict[str, Any]:
        """Opens a document in macOS Preview, TextEdit, or default registered application."""
        expanded = os.path.expanduser(path)
        if not os.path.exists(expanded):
            return {"status": "error", "agent": "document", "action": "open_document", "error": f"File not found: {path}"}

        cmd = ["open"]
        if app:
            cmd.extend(["-a", app])
        cmd.append(expanded)

        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        return {
            "status": "ok" if proc.returncode == 0 else "failed",
            "agent": "document",
            "action": "open_document",
            "path": expanded,
            "app": app or "Default",
        }

    def read_document(self, path: str, page: int | None = None) -> dict[str, Any]:
        """Extracts text from TXT, MD, CSV, RTF, HTML, and PDF documents."""
        expanded = os.path.expanduser(path)
        p = Path(expanded)
        if not p.exists():
            return {"status": "error", "agent": "document", "action": "read_document", "error": f"File not found: {path}", "text": ""}

        suffix = p.suffix.lower()

        # 1. Plain text formats
        if suffix in (".txt", ".md", ".csv", ".json", ".py", ".sh", ".yaml", ".yml", ".xml", ".html", ".htm"):
            try:
                content = p.read_text(encoding="utf-8", errors="replace")
                return {
                    "status": "ok",
                    "agent": "document",
                    "action": "read_document",
                    "path": expanded,
                    "format": suffix[1:],
                    "text": content,
                    "char_count": len(content),
                    "line_count": len(content.splitlines()),
                }
            except Exception as exc:
                return {"status": "error", "agent": "document", "action": "read_document", "error": str(exc), "text": ""}

        # 2. Rich Text (RTF / DOC / DOCX) via native macOS textutil
        if suffix in (".rtf", ".rtfd", ".doc", ".docx"):
            try:
                proc = subprocess.run(["textutil", "-convert", "txt", "-stdout", expanded], capture_output=True, text=True, check=False)
                if proc.returncode == 0:
                    content = proc.stdout
                    return {
                        "status": "ok",
                        "agent": "document",
                        "action": "read_document",
                        "path": expanded,
                        "format": suffix[1:],
                        "text": content,
                        "char_count": len(content),
                        "line_count": len(content.splitlines()),
                    }
            except Exception:
                pass

        # 3. PDF extraction via native macOS mdimport / pdftotext / fallback
        if suffix == ".pdf":
            try:
                # Try pdftotext if installed
                proc = subprocess.run(["pdftotext", expanded, "-"], capture_output=True, text=True, check=False)
                if proc.returncode == 0 and proc.stdout.strip():
                    return {
                        "status": "ok",
                        "agent": "document",
                        "action": "read_document",
                        "path": expanded,
                        "format": "pdf",
                        "text": proc.stdout,
                        "char_count": len(proc.stdout),
                    }
            except Exception:
                pass

            # Fallback metadata extraction via mdimport
            try:
                proc = subprocess.run(["mdimport", "-d2", expanded], capture_output=True, text=True, check=False)
                return {
                    "status": "ok",
                    "agent": "document",
                    "action": "read_document",
                    "path": expanded,
                    "format": "pdf",
                    "text": proc.stdout[:2000] if proc.stdout else f"[PDF Document: {p.name}]",
                    "char_count": len(proc.stdout) if proc.stdout else 0,
                }
            except Exception:
                pass

        return {
            "status": "ok",
            "agent": "document",
            "action": "read_document",
            "path": expanded,
            "format": suffix[1:] or "bin",
            "text": f"[{p.name}]",
        }

    def jump_to_page(self, page_num: int, path: str | None = None) -> dict[str, Any]:
        """Commands macOS Preview to navigate to a specific page number."""
        if path:
            self.open_document(path, app="Preview")
            time_delay = "delay 0.5"
        else:
            time_delay = ""

        script = f'''
tell application "Preview" to activate
{time_delay}
tell application "System Events"
    tell process "Preview"
        try
            -- Open 'Go to Page' dialog (Option + Command + G)
            keystroke "g" using {{option down, command down}}
            delay 0.2
            keystroke "{page_num}"
            key code 36 -- Return key
            return "jumped"
        on error errMsg
            return "error:" & errMsg
        end try
    end tell
end tell
'''
        try:
            proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=False, timeout=3.0)
            out = proc.stdout.strip()
        except subprocess.TimeoutExpired:
            out = "timeout"
        except Exception as exc:
            out = str(exc)

        return {
            "status": "ok" if "jumped" in out else "failed",
            "agent": "document",
            "action": "jump_to_page",
            "page": page_num,
            "path": path,
            "result": out,
        }


    def edit_document(self, path: str, old_text: str, new_text: str) -> dict[str, Any]:
        """Performs inline search-and-replace text modifications."""
        expanded = os.path.expanduser(path)
        p = Path(expanded)
        if not p.exists():
            return {"status": "error", "agent": "document", "action": "edit_document", "error": f"File not found: {path}"}

        try:
            content = p.read_text(encoding="utf-8")
            if old_text not in content:
                return {
                    "status": "not_found",
                    "agent": "document",
                    "action": "edit_document",
                    "path": expanded,
                    "reason": f"Target text {old_text!r} not found in document",
                }

            replaced = content.replace(old_text, new_text, 1)
            p.write_text(replaced, encoding="utf-8")
            return {
                "status": "ok",
                "agent": "document",
                "action": "edit_document",
                "path": expanded,
                "replaced": old_text,
                "with": new_text,
            }
        except Exception as exc:
            return {"status": "error", "agent": "document", "action": "edit_document", "error": str(exc)}

    def append_document(self, path: str, text: str) -> dict[str, Any]:
        """Appends text to existing or new document."""
        expanded = os.path.expanduser(path)
        p = Path(expanded)
        p.parent.mkdir(parents=True, exist_ok=True)

        try:
            with open(p, "a", encoding="utf-8") as f:
                f.write(text if text.endswith("\n") else text + "\n")
            return {
                "status": "ok",
                "agent": "document",
                "action": "append_document",
                "path": expanded,
                "bytes_appended": len(text.encode("utf-8")),
            }
        except Exception as exc:
            return {"status": "error", "agent": "document", "action": "append_document", "error": str(exc)}

    def save_document(self, path: str, content: str | None = None) -> dict[str, Any]:
        """Saves document content directly to local filesystem."""
        expanded = os.path.expanduser(path)
        p = Path(expanded)
        p.parent.mkdir(parents=True, exist_ok=True)

        try:
            if content is not None:
                p.write_text(content, encoding="utf-8")
            return {
                "status": "ok",
                "agent": "document",
                "action": "save_document",
                "path": expanded,
                "file_size": p.stat().st_size if p.exists() else 0,
            }
        except Exception as exc:
            return {"status": "error", "agent": "document", "action": "save_document", "error": str(exc)}

    def summarize_document(self, path: str, max_sentences: int = 3) -> dict[str, Any]:
        """Extracts and summarizes document content."""
        read_res = self.read_document(path)
        text = read_res.get("text", "")
        if not text:
            return {"status": "ok", "agent": "document", "action": "summarize_document", "path": path, "summary": ""}

        # Extract first max_sentences
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        summary = " ".join(sentences[:max_sentences])
        return {
            "status": "ok",
            "agent": "document",
            "action": "summarize_document",
            "path": path,
            "summary": summary,
            "word_count": len(text.split()),
        }

    def execute(self, task: str, **kwargs: Any) -> dict[str, Any]:
        """Dispatches document tasks based on intent or arguments."""
        action = kwargs.get("action")
        path = kwargs.get("path") or "./draft.txt"

        if action == "open_document" or "open" in task.lower():
            res = self.open_document(path, app=kwargs.get("app"))
        elif action == "jump_to_page" or "page" in task.lower():
            page = kwargs.get("page") or kwargs.get("page_num") or 1
            res = self.jump_to_page(int(page), path=path)
        elif action == "edit_document" or "replace" in task.lower() or "edit" in task.lower():
            res = self.edit_document(path, kwargs.get("old_text", ""), kwargs.get("new_text", ""))
        elif action == "append_document" or "append" in task.lower() or "write" in task.lower():
            res = self.append_document(path, kwargs.get("text", ""))
        elif action == "save_document" or "save" in task.lower():
            res = self.save_document(path, content=kwargs.get("content"))
        elif action == "summarize_document" or "summarize" in task.lower():
            res = self.summarize_document(path, max_sentences=int(kwargs.get("max_sentences", 3)))
        else:
            res = self.read_document(path)

        return {
            "status": res.get("status", "ok"),
            "agent": "document",
            "task": task,
            "result": {"path": path, **res, "summary": res},
            **res,
        }


