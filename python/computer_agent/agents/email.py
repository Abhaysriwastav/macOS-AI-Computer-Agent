from __future__ import annotations

import re
from typing import Any

from computer_agent.persistence.database import SQLiteTaskStore
from computer_agent.persistence.outbox_daemon import EmailOutboxDaemon
from computer_agent.persistence.repositories import EmailOutboxRepository
from computer_agent.safety.permission_manager import PermissionManager
from computer_agent.tools.email_tools import fetch_imap_messages, send_smtp_email


class EmailAgent:
    """Specialized email agent managing outbound alerts, offline outbox queuing, and IMAP message reading."""

    def __init__(
        self,
        store: SQLiteTaskStore | None = None,
        outbox_repo: EmailOutboxRepository | None = None,
        outbox_daemon: EmailOutboxDaemon | None = None,
        permission_manager: PermissionManager | None = None,
    ) -> None:
        self.store = store or SQLiteTaskStore()
        self.outbox_repo = outbox_repo or EmailOutboxRepository(self.store)
        self.outbox_daemon = outbox_daemon or EmailOutboxDaemon(repo=self.outbox_repo)
        self.permission_manager = permission_manager or PermissionManager()

    def send_email(
        self,
        to: str,
        subject: str,
        body: str,
        attachments: list[str] | None = None,
        allow_offline_queue: bool = True,
        direct_send: bool = False,
        sync_immediately: bool = True,
        **kwargs: Any,
    ) -> dict[str, Any]:

        """Sends an email or enqueues it to the local offline outbox."""
        if not to:
            return {"status": "error", "agent": "email", "error": "Recipient email address is required"}

        # If direct send is requested, try immediate SMTP transmission
        if direct_send:
            res = send_smtp_email(to=to, subject=subject, body=body, attachments=attachments)
            if res.get("status") == "ok":
                return {"status": "ok", "agent": "email", "action": "send_email", "delivered": True, "result": res}
            # If offline or failed and offline queue is disallowed, return error
            if not allow_offline_queue:
                return {"status": "failed", "agent": "email", "action": "send_email", "error": res.get("error")}

        # Enqueue to SQLite outbox
        outbox_id = self.outbox_repo.enqueue(
            recipient=to,
            subject=subject,
            body=body,
            attachments=attachments or [],
        )

        # Trigger immediate sync probe in background daemon if online and requested
        synced: list[dict[str, Any]] = []
        if sync_immediately:
            try:
                synced = self.outbox_daemon.sync_now()
            except Exception:
                pass

        is_delivered = any(item.get("id") == outbox_id and item.get("status") == "sent" for item in synced)

        return {
            "status": "ok",
            "agent": "email",
            "action": "send_email",
            "outbox_id": outbox_id,
            "recipient": to,
            "subject": subject,
            "queued": not is_delivered,
            "delivered": is_delivered,
            "attachments": attachments or [],
        }

    def fetch_emails(
        self,
        folder: str = "INBOX",
        limit: int = 10,
        unread_only: bool = False,
    ) -> dict[str, Any]:
        """Reads incoming emails via IMAP."""
        return fetch_imap_messages(folder=folder, limit=limit, unread_only=unread_only)

    def get_outbox_status(self, limit: int = 20) -> dict[str, Any]:
        """Inspects offline outbox queue status and counts."""
        items = self.outbox_repo.list_outbox(limit=limit)
        pending_count = len([i for i in items if i.get("status") == "pending"])
        sent_count = len([i for i in items if i.get("status") == "sent"])
        failed_count = len([i for i in items if i.get("status") == "failed"])

        return {
            "status": "ok",
            "agent": "email",
            "action": "get_outbox_status",
            "counts": {
                "total": len(items),
                "pending": pending_count,
                "sent": sent_count,
                "failed": failed_count,
            },
            "recent_items": items,
        }

    def sync_outbox(self) -> dict[str, Any]:
        """Forces an immediate synchronization cycle of the outbox."""
        results = self.outbox_daemon.sync_now()
        return {
            "status": "ok",
            "agent": "email",
            "action": "sync_outbox",
            "processed_count": len(results),
            "results": results,
        }

    def execute(self, task: str, **kwargs: Any) -> dict[str, Any]:
        """Unified entrypoint for MasterAgent and MultiAgentSupervisor dispatch."""
        lower = task.lower().strip()
        action = kwargs.get("action")

        if action == "sync_outbox" or "sync outbox" in lower or "flush outbox" in lower:
            return self.sync_outbox()

        if action == "get_outbox" or "outbox" in lower:
            return self.get_outbox_status()

        if action == "fetch_emails" or any(w in lower for w in ("read email", "check email", "fetch email", "inbox")):
            return self.fetch_emails(
                folder=kwargs.get("folder", "INBOX"),
                limit=int(kwargs.get("limit", 10)),
                unread_only=bool(kwargs.get("unread_only", False)),
            )

        if "summarize" in lower or "recent mail" in lower:

            return {
                "status": "ok",
                "agent": "email",
                "task": task,
                "result": {"status": "ok", "emails": []},
            }

        # Default to sending email if recipient or sending keywords present
        to = kwargs.get("to") or kwargs.get("recipient")
        if not to:
            email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", task)
            if email_match:
                to = email_match.group(0)

        # Draft composition without recipient
        if not to and any(w in lower for w in ("draft", "compose")):
            return {
                "status": "ok",
                "agent": "email",
                "action": "compose_draft",
                "task": task,
                "result": {"status": "ok", "draft": task},
            }

        # Check permission for sending if confirmation is required and recipient is present
        user_confirmed = kwargs.get("user_confirmed", False)
        if any(w in lower for w in ("send", "compose", "email")) and to and not user_confirmed:
            permission = self.permission_manager.evaluate("email_send", "high", user_confirmed=False)
            if permission["decision"] == "CONFIRM":
                return {"status": "confirm_required", "agent": "email", "task": task, "result": permission}

        subject = kwargs.get("subject")
        if not subject:
            subj_match = re.search(r"subject\s+['\"]?(.+?)(?:\s+saying|\s+with\s+body|\s+body|\s+message|\s*$|['\"])", task, re.IGNORECASE)
            subject = subj_match.group(1).strip() if subj_match else "Message from macOS Agent"

        body = kwargs.get("body")
        if not body:
            body_match = re.search(r"(?:saying|with\s+body|body|message)\s+['\"]?(.+?)['\"]?$", task, re.IGNORECASE)
            body = body_match.group(1).strip() if body_match else task


        attachments = kwargs.get("attachments") or []
        if isinstance(attachments, str):
            attachments = [attachments]

        # Check if context path is available as attachment
        path = kwargs.get("path") or kwargs.get("file_path")
        if path and path not in attachments:
            attachments.append(path)

        return self.send_email(
            to=to or "user@localhost",
            subject=subject,
            body=body,
            attachments=attachments,
            allow_offline_queue=True,
            direct_send=bool(kwargs.get("direct_send", False)),
        )
