from __future__ import annotations

import datetime as dt
import json
from typing import Any


from .database import SQLiteTaskStore


class TaskRepository:
    def __init__(self, store: SQLiteTaskStore) -> None:
        self.store = store

    def create_task(self, title: str, description: str | None = None, status: str = "pending") -> int:
        cursor = self.store.execute(
            "INSERT INTO tasks (title, description, status) VALUES (?, ?, ?)",
            (title, description, status),
        )
        self.store.commit()
        return int(cursor.lastrowid)

    def get_task(self, task_id: int) -> dict[str, Any]:
        row = self.store.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(row) if row else {}

    def update_task_status(self, task_id: int, status: str) -> None:
        self.store.execute("UPDATE tasks SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (status, task_id))
        self.store.commit()


class EventRepository:
    def __init__(self, store: SQLiteTaskStore) -> None:
        self.store = store

    def log_event(self, task_id: int, event_type: str, payload: dict[str, Any] | None = None) -> int:
        cursor = self.store.execute(
            "INSERT INTO events (task_id, event_type, payload) VALUES (?, ?, ?)",
            (task_id, event_type, json.dumps(payload or {})),
        )
        self.store.commit()
        return int(cursor.lastrowid)

    def get_events(self, task_id: int) -> list[dict[str, Any]]:
        rows = self.store.execute("SELECT * FROM events WHERE task_id = ? ORDER BY id ASC", (task_id,)).fetchall()
        return [
            {"id": row["id"], "task_id": row["task_id"], "event_type": row["event_type"], "payload": json.loads(row["payload"] or "{}"), "created_at": row["created_at"]}
            for row in rows
        ]


class MemoryRepository:
    def __init__(self, store: SQLiteTaskStore) -> None:
        self.store = store

    def add_memory(self, key: str, content: str) -> int:
        cursor = self.store.execute(
            "INSERT INTO memories (key, content) VALUES (?, ?)",
            (key, content),
        )
        self.store.commit()
        return int(cursor.lastrowid)

    def list_memories(self) -> list[dict[str, Any]]:
        rows = self.store.execute("SELECT * FROM memories ORDER BY id ASC").fetchall()
        return [{"id": row["id"], "key": row["key"], "content": row["content"], "created_at": row["created_at"]} for row in rows]


class ReminderRepository:
    """Persistent SQLite repository for local reminders."""

    def __init__(self, store: SQLiteTaskStore) -> None:
        self.store = store

    def create_reminder(self, title: str, due_at: str, notes: str | None = None, status: str = "pending") -> int:
        cursor = self.store.execute(
            "INSERT INTO reminders (title, due_at, notes, status) VALUES (?, ?, ?, ?)",
            (title, due_at, notes or "", status),
        )
        self.store.commit()
        return int(cursor.lastrowid)

    def get_reminder(self, reminder_id: int) -> dict[str, Any] | None:
        row = self.store.execute("SELECT * FROM reminders WHERE id = ?", (reminder_id,)).fetchone()
        return dict(row) if row else None

    def get_due_reminders(self, current_time_iso: str) -> list[dict[str, Any]]:
        rows = self.store.execute(
            "SELECT * FROM reminders WHERE status = 'pending' AND due_at <= ? ORDER BY due_at ASC",
            (current_time_iso,),
        ).fetchall()
        return [dict(r) for r in rows]

    def mark_status(self, reminder_id: int, status: str) -> bool:
        cursor = self.store.execute("UPDATE reminders SET status = ? WHERE id = ?", (status, reminder_id))
        self.store.commit()
        return cursor.rowcount > 0

    def list_reminders(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if status:
            rows = self.store.execute(
                "SELECT * FROM reminders WHERE status = ? ORDER BY due_at ASC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = self.store.execute(
                "SELECT * FROM reminders ORDER BY due_at ASC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def cancel_reminder(self, reminder_id: int) -> bool:
        return self.mark_status(reminder_id, "cancelled")


class EmailOutboxRepository:
    """Manages offline queueing, delivery status tracking, and retries for outbound emails."""

    def __init__(self, store: SQLiteTaskStore) -> None:
        self.store = store

    def enqueue(
        self,
        recipient: str,
        subject: str,
        body: str,
        attachments: list[str] | None = None,
        max_retries: int = 5,
    ) -> int:
        serialized_attachments = json.dumps(attachments or [])
        cursor = self.store.execute(
            """
            INSERT INTO email_outbox (recipient, subject, body, attachments, status, max_retries)
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (recipient, subject, body, serialized_attachments, max_retries),
        )
        self.store.commit()
        return int(cursor.lastrowid)

    def get_pending(self, limit: int = 10) -> list[dict[str, Any]]:
        rows = self.store.execute(
            """
            SELECT * FROM email_outbox
            WHERE status = 'pending' AND retry_count < max_retries
            ORDER BY created_at ASC LIMIT ?
            """,
            (limit,),
        ).fetchall()
        results = []
        for r in rows:
            item = dict(r)
            if item.get("attachments"):
                try:
                    item["attachments"] = json.loads(item["attachments"])
                except Exception:
                    item["attachments"] = []
            results.append(item)
        return results

    def get_outbox_item(self, item_id: int) -> dict[str, Any] | None:
        row = self.store.execute("SELECT * FROM email_outbox WHERE id = ?", (item_id,)).fetchone()
        if not row:
            return None
        item = dict(row)
        if item.get("attachments"):
            try:
                item["attachments"] = json.loads(item["attachments"])
            except Exception:
                item["attachments"] = []
        return item

    def mark_sending(self, item_id: int) -> bool:
        cursor = self.store.execute(
            "UPDATE email_outbox SET status = 'sending' WHERE id = ?",
            (item_id,),
        )
        self.store.commit()
        return cursor.rowcount > 0

    def mark_sent(self, item_id: int, sent_at: str | None = None) -> bool:
        ts = sent_at or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        cursor = self.store.execute(
            "UPDATE email_outbox SET status = 'sent', sent_at = ?, error_message = NULL WHERE id = ?",
            (ts, item_id),
        )
        self.store.commit()
        return cursor.rowcount > 0

    def mark_failed(self, item_id: int, error_message: str, retry: bool = True) -> bool:
        item = self.get_outbox_item(item_id)
        if not item:
            return False

        new_retry = item.get("retry_count", 0) + 1
        max_retries = item.get("max_retries", 5)
        new_status = "pending" if (retry and new_retry < max_retries) else "failed"

        cursor = self.store.execute(
            """
            UPDATE email_outbox
            SET status = ?, retry_count = ?, error_message = ?
            WHERE id = ?
            """,
            (new_status, new_retry, str(error_message), item_id),
        )
        self.store.commit()
        return cursor.rowcount > 0

    def list_outbox(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        if status:
            rows = self.store.execute(
                "SELECT * FROM email_outbox WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = self.store.execute(
                "SELECT * FROM email_outbox ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        results = []
        for r in rows:
            item = dict(r)
            if item.get("attachments"):
                try:
                    item["attachments"] = json.loads(item["attachments"])
                except Exception:
                    item["attachments"] = []
            results.append(item)
        return results

    def clear_sent(self) -> int:
        cursor = self.store.execute("DELETE FROM email_outbox WHERE status = 'sent'")
        self.store.commit()
        return cursor.rowcount


