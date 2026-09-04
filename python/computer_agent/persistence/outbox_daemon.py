from __future__ import annotations

import socket
import threading
import time
from typing import Any, Callable

from .database import SQLiteTaskStore
from .repositories import EmailOutboxRepository


def is_network_available(host: str = "1.1.1.1", port: int = 53, timeout: float = 1.0) -> bool:
    """Quick socket check to verify internet reachability without sending HTTP requests."""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect((host, port))
        sock.close()
        return True
    except Exception:
        return False


class EmailOutboxDaemon:
    """Background daemon that monitors offline email outbox queue and auto-syncs when online."""

    def __init__(
        self,
        repo: EmailOutboxRepository | None = None,
        check_interval_seconds: float = 3.0,
        send_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        network_probe_fn: Callable[[], bool] | None = None,
    ) -> None:
        self.repo = repo or EmailOutboxRepository(SQLiteTaskStore())
        self.check_interval = max(0.5, check_interval_seconds)
        self.send_fn = send_fn or self._default_send
        self.network_probe_fn = network_probe_fn or is_network_available
        self._running = False
        self._thread: threading.Thread | None = None

    @staticmethod
    def _default_send(item: dict[str, Any]) -> dict[str, Any]:
        """Default SMTP dispatch using email_tools."""
        from computer_agent.tools.email_tools import send_smtp_email

        return send_smtp_email(
            to=item["recipient"],
            subject=item["subject"],
            body=item["body"],
            attachments=item.get("attachments") or [],
        )

    def sync_now(self) -> list[dict[str, Any]]:
        """Synchronizes pending outbox items immediately if online. Returns list of processed items."""
        if self.network_probe_fn and not self.network_probe_fn():
            return []

        pending = self.repo.get_pending(limit=10)
        processed: list[dict[str, Any]] = []

        for item in pending:
            item_id = int(item["id"])
            self.repo.mark_sending(item_id)
            try:
                result = self.send_fn(item)
                if result.get("status") == "ok":
                    self.repo.mark_sent(item_id)
                    processed.append({"id": item_id, "status": "sent", "result": result})
                else:
                    err = result.get("error", "Failed to send email")
                    self.repo.mark_failed(item_id, err, retry=True)
                    processed.append({"id": item_id, "status": "failed", "error": err})
            except Exception as exc:
                self.repo.mark_failed(item_id, str(exc), retry=True)
                processed.append({"id": item_id, "status": "failed", "error": str(exc)})

        return processed

    def _loop(self) -> None:
        while self._running:
            try:
                self.sync_now()
            except Exception:
                pass
            time.sleep(self.check_interval)

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="EmailOutboxDaemonThread")
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
            self._thread = None

    @property
    def is_running(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()
