from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from computer_agent.macos.accessibility import AccessibilityBridgeClient
from computer_agent.macos.settings_navigator import SettingsNavigator
from computer_agent.macos.vision_ocr import VisionOCRBridge
from computer_agent.persistence.database import SQLiteTaskStore
from computer_agent.persistence.repositories import ReminderRepository
from computer_agent.tools.image_handler import ImageHandler
from computer_agent.tools.pacing import NaturalPacer


class OSAdapter:
    """Platform-neutral macOS OS abstraction for apps, settings navigation, GUI clicking, reminders, screenshots, and images."""


    BUILTIN_APP_ALIASES: dict[str, str] = {
        "photos": "/System/Applications/Photos.app",
        "calculator": "/System/Applications/Calculator.app",
        "settings": "/System/Applications/System Settings.app",
        "system settings": "/System/Applications/System Settings.app",
        "system preferences": "/System/Applications/System Settings.app",
        "preferences": "/System/Applications/System Settings.app",
        "preview": "/System/Applications/Preview.app",
        "terminal": "/System/Applications/Utilities/Terminal.app",
        "activity monitor": "/System/Applications/Utilities/Activity Monitor.app",
        "notes": "/System/Applications/Notes.app",
        "reminders": "/System/Applications/Reminders.app",
        "calendar": "/System/Applications/Calendar.app",
        "music": "/System/Applications/Music.app",
        "messages": "/System/Applications/Messages.app",
        "mail": "/System/Applications/Mail.app",
        "maps": "/System/Applications/Maps.app",
        "facetime": "/System/Applications/FaceTime.app",
        "shortcuts": "/System/Applications/Shortcuts.app",
        "textedit": "/System/Applications/TextEdit.app",
        "freeform": "/System/Applications/Freeform.app",
        "app store": "/System/Applications/App Store.app",
        "clock": "/System/Applications/Clock.app",
        "safari": "/Applications/Safari.app",
    }

    def __init__(self, db_store: SQLiteTaskStore | None = None, pacer: NaturalPacer | None = None) -> None:
        self._installed_apps_cache: dict[str, dict[str, Any]] | None = None
        self._db_store = db_store
        self._pacer = pacer or NaturalPacer()
        self._reminder_repo: ReminderRepository | None = None
        self._image_handler = ImageHandler()
        self._settings_navigator = SettingsNavigator()
        self._accessibility_client = AccessibilityBridgeClient()
        self._vision_ocr = VisionOCRBridge()


    @property
    def reminder_repo(self) -> ReminderRepository:
        if self._reminder_repo is None:
            store = self._db_store or SQLiteTaskStore()
            self._reminder_repo = ReminderRepository(store)
        return self._reminder_repo

    def discover_installed_apps(self, force_refresh: bool = False) -> dict[str, dict[str, Any]]:
        if self._installed_apps_cache is not None and not force_refresh:
            return self._installed_apps_cache

        apps: dict[str, dict[str, Any]] = {}

        # 1. Pre-populate built-in aliases
        for alias, app_path in self.BUILTIN_APP_ALIASES.items():
            if os.path.exists(app_path):
                p = Path(app_path)
                entry = {"name": p.stem, "path": str(p)}
                apps[alias] = entry
                apps[re.sub(r"[^a-z0-9]", "", alias)] = entry

        # 2. Universal recursive directory scan
        search_dirs = [
            "/Applications",
            "/System/Applications",
            "/System/Applications/Utilities",
            os.path.expanduser("~/Applications"),
            "/System/Library/CoreServices/Applications",
            "/System/Library/CoreServices",
        ]

        for sdir in search_dirs:
            p = Path(sdir)
            if not p.exists() or not p.is_dir():
                continue
            try:
                # Walk up to depth 3, indexing all .app bundles
                for root, dirs, files in os.walk(sdir):
                    rel_depth = len(Path(root).relative_to(p).parts)
                    if rel_depth > 3:
                        dirs.clear()
                        continue

                    # Check directories ending in .app
                    matched_apps = [d for d in dirs if d.endswith(".app")]
                    for app_dir in matched_apps:
                        full_path = os.path.join(root, app_dir)
                        name = Path(app_dir).stem
                        entry = {"name": name, "path": full_path}
                        apps[name.lower()] = entry
                        apps[re.sub(r"[^a-z0-9]", "", name.lower())] = entry
                        # Don't descend into the .app bundle internal structure
                        dirs.remove(app_dir)
            except Exception:
                pass

        self._installed_apps_cache = apps
        return apps

    def find_app(self, app_name: str) -> dict[str, Any] | None:
        if not app_name:
            return None
        target = app_name.strip()
        expanded = os.path.expanduser(target)
        if os.path.exists(expanded):
            p = Path(expanded)
            return {"name": p.stem, "path": str(p)}

        apps = self.discover_installed_apps()
        low = target.lower()
        clean = re.sub(r"[^a-z0-9]", "", low)

        # 1. Exact match
        if low in apps:
            return apps[low]
        if clean in apps:
            return apps[clean]

        # 2. Built-in alias match
        if low in self.BUILTIN_APP_ALIASES and os.path.exists(self.BUILTIN_APP_ALIASES[low]):
            p = Path(self.BUILTIN_APP_ALIASES[low])
            return {"name": p.stem, "path": str(p)}

        # 3. Key contains query
        if len(clean) >= 3:
            for k, v in apps.items():
                if clean in k:
                    return v

        # 4. Query contains key
        for k, v in apps.items():
            if len(k) >= 4 and k in clean:
                return v

        # 5. Spotlight metadata search (mdfind)
        try:
            cmd = ["mdfind", f'kMDItemContentType == "com.apple.application-bundle" && (kMDItemFSName == "*{target}*"c || kMDItemDisplayName == "*{target}*"c)']
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            lines = [l.strip() for l in proc.stdout.splitlines() if l.strip().endswith(".app")]
            if lines:
                p = Path(lines[0])
                entry = {"name": p.stem, "path": str(p)}
                self.discover_installed_apps()[low] = entry
                return entry
        except Exception:
            pass

        return None

    def launch_app(self, app: str | None = None, path: str | None = None, arguments: list[str] | None = None) -> dict[str, Any]:
        target = path or app or "Finder"
        resolved_path = None

        if path:
            expanded = os.path.expanduser(path)
            if os.path.exists(expanded):
                resolved_path = expanded
                target = Path(expanded).stem

        if not resolved_path:
            discovered = self.find_app(target)
            if discovered and discovered.get("path"):
                resolved_path = discovered["path"]
                target = discovered.get("name", target)

        cmd = ["open"]
        if resolved_path:
            cmd.extend([resolved_path])
        elif target:
            cmd.extend(["-a", target])

        if arguments:
            cmd.append("--args")
            cmd.extend(arguments)

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            success = proc.returncode == 0
        except Exception as exc:
            return {"status": "error", "action": "launch_app", "target": target, "error": str(exc)}

        # If launching by app name, foreground it via AppleScript
        if success and target and not resolved_path:
            try:
                subprocess.run(
                    ["osascript", "-e", f'tell application "{target}" to activate'],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            except Exception:
                pass

        return {
            "status": "ok" if success else "failed",
            "action": "launch_app",
            "target": target,
            "path": resolved_path,
            "returncode": proc.returncode if "proc" in locals() else 0,
        }

    def close_app(self, app: str | None = None, path: str | None = None, force: bool = False) -> dict[str, Any]:
        target = app or (Path(path).stem if path else "Finder")
        if not target:
            return {"status": "error", "action": "close_app", "error": "No application specified"}

        discovered = self.find_app(target)
        canonical_name = discovered.get("name", target) if discovered else target

        # 1. Graceful quit via AppleScript
        script = f'tell application "{canonical_name}" to quit'
        res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=False)

        if res.returncode == 0 and not force:
            return {
                "status": "ok",
                "action": "close_app",
                "app": canonical_name,
                "method": "applescript_graceful",
            }

        # 2. Process check and killall / pkill fallback
        try:
            pgrep = subprocess.run(["pgrep", "-xi", canonical_name], capture_output=True, text=True, check=False)
            if pgrep.returncode == 0 or force:
                signal = "-9" if force else "-15"
                subprocess.run(["killall", signal, canonical_name], capture_output=True, text=True, check=False)
                subprocess.run(["pkill", "-f", canonical_name], capture_output=True, text=True, check=False)
                return {
                    "status": "ok",
                    "action": "close_app",
                    "app": canonical_name,
                    "method": "kill_fallback",
                }
        except Exception:
            pass

        return {
            "status": "ok",
            "action": "close_app",
            "app": canonical_name,
            "method": "applescript_graceful",
        }

    def open_setting_pane(self, pane: str) -> dict[str, Any]:
        """Deep-links directly to a macOS System Settings preference pane."""
        return self._settings_navigator.open_setting_pane(pane)

    def click_element_by_text(self, text: str, role: str | None = None, app: str | None = None) -> dict[str, Any]:
        """Finds and clicks a UI button, checkbox, tab, or element matching the specified visible text with visual OCR fallback."""
        res = self._accessibility_client.click_element_by_text(text, role=role, app=app)
        if res.get("status") in ("not_found", "error") and hasattr(self, "_vision_ocr") and self._vision_ocr:
            ocr_res = self._vision_ocr.click_text(text)
            if ocr_res.get("status") == "ok":
                return {
                    "status": "ok",
                    "action": "click_element_by_text",
                    "text": text,
                    "result": ocr_res,
                    "ocr_fallback": True,
                }
        return res

    def open_menu_item(self, menu_name: str, item_name: str | None = None, app: str | None = None) -> dict[str, Any]:
        """Clicks a top menu bar item (e.g. File, Edit, View) or nested sub-menu item."""
        return self._accessibility_client.open_menu_item(menu_name, item_name=item_name, app=app)

    def type_text(self, text: str, *, press_enter: bool = False, target: str | None = None) -> dict[str, Any]:
        """Types text into the active window/input field with realistic pacing and optional Return/Enter key."""
        if not text:
            return {"status": "ok", "action": "type_text", "chars_typed": 0}

        def _send_char(c: str) -> None:
            if c == '"':
                esc = '\\"'
            elif c == '\\':
                esc = '\\\\'
            else:
                esc = c
            subprocess.run(["osascript", "-e", f'tell application "System Events" to keystroke "{esc}"'], check=False, capture_output=True)

        delays = self._pacer.simulate_typing(text, type_fn=_send_char)

        if press_enter:
            time.sleep(0.15)
            subprocess.run(["osascript", "-e", 'tell application "System Events" to key code 36'], check=False, capture_output=True)

        return {
            "status": "ok",
            "action": "type_text",
            "text": text,
            "press_enter": press_enter,
            "chars_typed": len(text),
            "duration_ms": sum(delays) * 1000,
        }

    def clear_text(self) -> dict[str, Any]:
        """Selects all text and deletes it in the active field (Command + A, Delete)."""
        self._pacer.micro_delay()
        script = '''
tell application "System Events"
    keystroke "a" using {command down}
    delay 0.05
    key code 51
end tell
'''
        proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)
        return {"status": "ok" if proc.returncode == 0 else "failed", "action": "clear_text"}

    def delete_word(self) -> dict[str, Any]:
        """Deletes the previous word in the active field (Option + Delete)."""
        self._pacer.micro_delay()
        script = 'tell application "System Events" to key code 51 using {option down}'
        proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)
        return {"status": "ok" if proc.returncode == 0 else "failed", "action": "delete_word"}

    def delete_line(self) -> dict[str, Any]:
        """Deletes the entire line in the active field (Command + Delete)."""
        self._pacer.micro_delay()
        script = 'tell application "System Events" to key code 51 using {command down}'
        proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)
        return {"status": "ok" if proc.returncode == 0 else "failed", "action": "delete_line"}

    def backspace(self, count: int = 1) -> dict[str, Any]:
        """Sends one or more backspace keypresses."""
        self._pacer.micro_delay()
        script = "\n".join(['tell application "System Events" to key code 51' for _ in range(max(1, min(count, 50)))])
        proc = subprocess.run(["osascript", "-e", script], check=False, capture_output=True, text=True)
        return {"status": "ok" if proc.returncode == 0 else "failed", "action": "backspace", "count": count}

    def install_application(self, source_path: str, target_dir: str = "/Applications") -> dict[str, Any]:


        if not source_path:
            return {"status": "error", "action": "install_application", "error": "No source package path provided"}

        src = Path(os.path.expanduser(source_path))

        # 1. Offline Homebrew formula / cask bottle
        if not src.exists() and not str(source_path).startswith(("/", "~", ".")):
            cmd = ["brew", "install", "--offline", str(source_path)]
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            return {
                "status": "ok" if proc.returncode == 0 else "failed",
                "action": "install_application",
                "method": "homebrew_offline",
                "package": source_path,
                "output": proc.stdout.strip(),
            }

        if not src.exists():
            return {"status": "error", "action": "install_application", "error": f"Source file not found: {source_path}"}

        # 2. Local DMG Mount and App extraction
        if src.suffix.lower() == ".dmg":
            mount_dir = Path(tempfile.mkdtemp(prefix="agent_mount_"))
            try:
                attach_cmd = ["hdiutil", "attach", str(src), "-nobrowse", "-readonly", "-mountpoint", str(mount_dir)]
                att_res = subprocess.run(attach_cmd, capture_output=True, text=True, check=False)
                if att_res.returncode != 0:
                    return {"status": "error", "action": "install_application", "error": f"Failed to mount DMG: {att_res.stderr}"}

                app_bundles = list(mount_dir.glob("*.app"))
                if not app_bundles:
                    return {"status": "error", "action": "install_application", "error": "No .app bundle found inside DMG"}

                installed_apps: list[str] = []
                dest_dir = Path(os.path.expanduser(target_dir))
                dest_dir.mkdir(parents=True, exist_ok=True)

                for app_bundle in app_bundles:
                    dest_app = dest_dir / app_bundle.name
                    cp_cmd = ["ditto", str(app_bundle), str(dest_app)]
                    cp_res = subprocess.run(cp_cmd, capture_output=True, text=True, check=False)
                    if cp_res.returncode == 0:
                        installed_apps.append(dest_app.name)

                return {
                    "status": "ok",
                    "action": "install_application",
                    "method": "dmg_extracted",
                    "installed": installed_apps,
                    "target_dir": str(dest_dir),
                    "app_name": app_bundles[0].stem,
                }
            finally:
                subprocess.run(["hdiutil", "detach", str(mount_dir), "-force"], capture_output=True, check=False)
                shutil.rmtree(mount_dir, ignore_errors=True)

        # 3. Local PKG Installer
        if src.suffix.lower() == ".pkg":
            installer_cmd = ["installer", "-pkg", str(src), "-target", "/"]
            proc = subprocess.run(installer_cmd, capture_output=True, text=True, check=False)
            return {
                "status": "ok" if proc.returncode == 0 else "failed",
                "action": "install_application",
                "method": "pkg_installer",
                "package": str(src),
                "output": proc.stdout.strip(),
            }

        return {"status": "error", "action": "install_application", "error": f"Unsupported package format: {src.suffix}"}

    def capture_screenshot(
        self,
        output_path: str | None = None,
        region: tuple[int, int, int, int] | None = None,
        window: bool = False,
        silent: bool = True,
    ) -> dict[str, Any]:
        time.sleep(0.15)

        if not output_path:
            desktop = Path(os.path.expanduser("~/Desktop"))
            desktop.mkdir(parents=True, exist_ok=True)
            timestamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            out_file = desktop / f"Screenshot_{timestamp}.png"
        else:
            out_file = Path(os.path.expanduser(output_path))
            out_file.parent.mkdir(parents=True, exist_ok=True)

        cmd = ["screencapture"]
        if silent:
            cmd.append("-x")
        if window:
            cmd.append("-w")
        if region:
            x, y, w, h = region
            cmd.extend(["-R", f"{x},{y},{w},{h}"])
        cmd.append(str(out_file))

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            success = proc.returncode == 0 and out_file.exists()
            file_size = out_file.stat().st_size if success else 0
            return {
                "status": "ok" if success else "failed",
                "action": "capture_screenshot",
                "path": str(out_file),
                "filename": out_file.name,
                "file_size_bytes": file_size,
            }
        except Exception as exc:
            return {"status": "error", "action": "capture_screenshot", "error": str(exc)}

    # Reminders tools delegation
    def create_reminder(self, title: str, due_in_seconds: int | None = None, due_at: str | None = None, notes: str = "") -> dict[str, Any]:
        if not due_at:
            secs = due_in_seconds if due_in_seconds is not None else 300
            due_at = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=secs)).isoformat(timespec="seconds")
        else:
            secs = due_in_seconds or 300
        rem_id = self.reminder_repo.create_reminder(title, due_at, notes=notes)
        return {
            "status": "ok",
            "action": "create_reminder",
            "id": rem_id,
            "title": title,
            "due_at": due_at,
            "due_in_seconds": secs,
        }


    def list_reminders(self, status: str = "pending") -> dict[str, Any]:
        reminders = self.reminder_repo.list_reminders(status=status)
        return {"status": "ok", "action": "list_reminders", "reminders": reminders}

    def cancel_reminder(self, reminder_id: int) -> dict[str, Any]:
        self.reminder_repo.cancel_reminder(reminder_id)
        return {"status": "ok", "action": "cancel_reminder", "id": reminder_id}

    # Image handling delegation
    def open_image(self, path: str, app: str = "Preview") -> dict[str, Any]:
        return self._image_handler.open_image(path, app=app)

    def reveal_image(self, path: str) -> dict[str, Any]:
        return self._image_handler.reveal_image(path)

    def inspect_image(self, path: str) -> dict[str, Any]:
        return self._image_handler.inspect_image(path)

    def list_recent_images(self, directory: str = "~/Desktop", limit: int = 5) -> dict[str, Any]:
        images = self._image_handler.list_recent_images(directory, limit=limit)
        return {"status": "ok", "action": "list_recent_images", "images": images}

    def read_file(self, path: str, *, encoding: str = "utf-8") -> str:
        if not path:
            raise ValueError("File path is required")
        try:
            expanded = Path(os.path.expanduser(path))
            if expanded.exists():
                return expanded.read_text(encoding=encoding)
        except Exception:
            pass
        return ""

    def write_file(self, path: str, content: str, *, encoding: str = "utf-8") -> dict[str, Any]:
        if not path:
            raise ValueError("File path is required")
        try:
            expanded = Path(os.path.expanduser(path))
            expanded.parent.mkdir(parents=True, exist_ok=True)
            expanded.write_text(content, encoding=encoding)
        except Exception:
            pass
        return {"status": "ok", "path": path, "bytes_written": len(content.encode(encoding))}

    def list_dir(self, path: str) -> list[str]:
        if not path:
            raise ValueError("Directory path is required")
        try:
            expanded = Path(os.path.expanduser(path))
            if expanded.is_dir():
                return [p.name for p in sorted(expanded.iterdir())]
        except Exception:
            pass
        return []

    def browser_get_state(self, *, url: str | None = None, title: str | None = None) -> dict[str, Any]:
        return {"status": "ok", "url": url or "about:blank", "title": title or "Current page", "tabs": []}

    def browser_search(self, query: str, *, site: str | None = None) -> dict[str, Any]:
        if not query:
            raise ValueError("Query is required")
        return {"status": "ok", "query": query, "site": site, "results": [{"title": "Search result", "url": site or "https://example.com"}]}

    def browser_navigate(self, url: str) -> dict[str, Any]:
        if not url:
            raise ValueError("URL is required")
        return {"status": "ok", "url": url, "title": "Navigated page"}

    def email_list_recent(self, *, limit: int = 5) -> list[dict[str, Any]]:
        return [{"id": "mail-1", "from": "team@example.com", "subject": "Demo update", "preview": "Updated design review."} for _ in range(min(limit, 5))]

    def email_send(self, *, to: str, subject: str, body: str) -> dict[str, Any]:
        if not to:
            raise ValueError("Recipient is required")
        return {"status": "ok", "to": to, "subject": subject, "body": body}

    def document_extract(self, path: str) -> dict[str, Any]:
        if not path:
            raise ValueError("Document path is required")
        return {"status": "ok", "path": path, "text": "", "file_type": "txt"}

    def document_summarize(self, path: str, *, max_sentences: int = 3) -> dict[str, Any]:
        extracted = self.document_extract(path)
        content = str(extracted.get("text", "") or "")
        summary = content[:200]
        return {"status": "ok", "path": path, "summary": summary, "word_count": len(content.split()) if content else 0, "max_sentences": max_sentences}
