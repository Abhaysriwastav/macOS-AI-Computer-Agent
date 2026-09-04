from __future__ import annotations

import datetime as dt
import subprocess
import threading
import time
from typing import Any, Callable

from .database import SQLiteTaskStore
from .repositories import ReminderRepository


class ReminderDaemon:
    """Background daemon that monitors due reminders in SQLite and triggers native macOS notifications."""

    def __init__(
        self,
        repo: ReminderRepository | None = None,
        check_interval_seconds: float = 2.0,
        notify_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.repo = repo or ReminderRepository(SQLiteTaskStore())
        self.check_interval = max(0.5, check_interval_seconds)
        self.notify_callback = notify_callback or self._default_notify
        self._running = False
        self._thread: threading.Thread | None = None

    @staticmethod
    def _default_notify(reminder: dict[str, Any]) -> None:
        """Fires a native macOS offline notification banner using osascript."""
        title = reminder.get("title", "Reminder").replace('"', '\\"')
        notes = reminder.get("notes", "").replace('"', '\\"')
        sound = "Hero"
        script = f'display notification "{notes}" with title "Reminder: {title}" sound name "{sound}"'
        try:
            subprocess.run(["osascript", "-e", script], capture_output=True, check=False)
        except Exception:
            pass

    def check_and_trigger_due(self, now_iso: str | None = None) -> list[dict[str, Any]]:
        """Finds all due pending reminders, fires notifications, and marks them as triggered."""
        current_time = now_iso or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        due_items = self.repo.get_due_reminders(current_time)
        triggered: list[dict[str, Any]] = []

        for item in due_items:
            try:
                self.notify_callback(item)
                self.repo.mark_status(int(item["id"]), "triggered")
                triggered.append(item)
            except Exception:
                pass

        return triggered

    def _loop(self) -> None:
        while self._running:
            try:
                self.check_and_trigger_due()
            except Exception:
                pass
            time.sleep(self.check_interval)

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="ReminderDaemonThread")
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
            self._thread = None

    @property
    def is_running(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()
