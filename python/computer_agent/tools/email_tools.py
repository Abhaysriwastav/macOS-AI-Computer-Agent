from __future__ import annotations

import email
import imaplib
import mimetypes
import os
import smtplib
import socket
from email.header import decode_header
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from computer_agent.safety.credentials import get_email_credentials


def _decode_header_str(val: str | None) -> str:
    if not val:
        return ""
    parts = decode_header(val)
    decoded = []
    for content, encoding in parts:
        if isinstance(content, bytes):
            decoded.append(content.decode(encoding or "utf-8", errors="replace"))
        else:
            decoded.append(str(content))
    return "".join(decoded)


def send_smtp_email(
    to: str,
    subject: str,
    body: str,
    attachments: list[str] | None = None,
    from_addr: str | None = None,
    smtp_config: dict[str, Any] | None = None,
    timeout: float = 5.0,
    smtp_client_cls: Any = None,
) -> dict[str, Any]:
    """Sends an email alert or notification via SMTP, securely resolving credentials from Keychain if omitted."""
    cfg = smtp_config or get_email_credentials() or {}

    sender = from_addr or cfg.get("account") or os.environ.get("COMPUTER_AGENT_EMAIL_FROM", "agent@localhost")
    smtp_host = cfg.get("smtp_host", "localhost")
    smtp_port = int(cfg.get("smtp_port", 587))
    password = cfg.get("password")
    use_tls = cfg.get("use_tls", True)

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)

    # Attachments
    if attachments:
        for file_path in attachments:
            p = Path(file_path)
            if p.is_file():
                ctype, encoding = mimetypes.guess_type(str(p))
                if ctype is None or encoding is not None:
                    ctype = "application/octet-stream"
                maintype, subtype = ctype.split("/", 1)
                try:
                    with p.open("rb") as fp:
                        msg.add_attachment(
                            fp.read(),
                            maintype=maintype,
                            subtype=subtype,
                            filename=p.name,
                        )
                except Exception as att_err:
                    return {
                        "status": "failed",
                        "error": f"Failed attaching file {p.name}: {att_err}",
                        "recipient": to,
                    }

    try:
        if smtp_client_cls:
            server = smtp_client_cls(smtp_host, smtp_port, timeout=timeout)
        elif smtp_port == 465:
            server = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=timeout)
        else:
            server = smtplib.SMTP(smtp_host, smtp_port, timeout=timeout)

        server.ehlo()
        if use_tls and smtp_port != 465 and not smtp_client_cls:
            server.starttls()
            server.ehlo()

        if password and sender and sender != "agent@localhost":
            server.login(sender, password)

        server.send_message(msg)
        server.quit()

        return {
            "status": "ok",
            "action": "send_smtp_email",
            "recipient": to,
            "subject": subject,
            "attachments_count": len(attachments or []),
        }
    except (socket.timeout, socket.gaierror, ConnectionRefusedError, OSError) as net_err:
        return {
            "status": "failed",
            "offline": True,
            "error": f"Network/SMTP host unreachable: {net_err}",
            "recipient": to,
        }
    except Exception as exc:
        return {
            "status": "failed",
            "offline": False,
            "error": f"SMTP error: {exc}",
            "recipient": to,
        }


def fetch_imap_messages(
    folder: str = "INBOX",
    limit: int = 10,
    unread_only: bool = False,
    imap_config: dict[str, Any] | None = None,
    timeout: float = 5.0,
    imap_client_cls: Any = None,
) -> dict[str, Any]:
    """Fetches and parses messages from an IMAP mailbox, using Keychain credentials if available."""
    cfg = imap_config or get_email_credentials() or {}

    username = cfg.get("account") or os.environ.get("COMPUTER_AGENT_EMAIL_ACCOUNT")
    password = cfg.get("password")
    imap_host = cfg.get("imap_host", "localhost")
    imap_port = int(cfg.get("imap_port", 993))
    use_tls = cfg.get("use_tls", True)

    if not username or not password:
        return {
            "status": "error",
            "error": "No email credentials configured. Use store_email_credentials first.",
            "messages": [],
        }

    try:
        if imap_client_cls:
            client = imap_client_cls(imap_host, imap_port)
        elif use_tls:
            client = imaplib.IMAP4_SSL(imap_host, imap_port)
        else:
            client = imaplib.IMAP4(imap_host, imap_port)

        client.login(username, password)
        client.select(folder, readonly=True)

        criterion = "UNSEEN" if unread_only else "ALL"
        status, message_ids = client.search(None, criterion)

        if status != "OK" or not message_ids or not message_ids[0]:
            client.logout()
            return {"status": "ok", "folder": folder, "messages": [], "count": 0}

        id_list = message_ids[0].split()
        target_ids = id_list[-limit:]  # most recent items
        target_ids.reverse()

        messages: list[dict[str, Any]] = []

        for mid in target_ids:
            res, data = client.fetch(mid, "(RFC822)")
            if res != "OK" or not data or not data[0]:
                continue

            raw_email = data[0][1]
            if not isinstance(raw_email, bytes):
                continue

            msg = email.message_from_bytes(raw_email)
            subject = _decode_header_str(msg.get("Subject", "No Subject"))
            sender = _decode_header_str(msg.get("From", "Unknown Sender"))
            date_str = msg.get("Date", "")

            # Extract body snippet
            body_text = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        payload = part.get_payload(decode=True)
                        if payload:
                            body_text = payload.decode(errors="replace")
                            break
            else:
                payload = msg.get_payload(decode=True)
                if payload:
                    body_text = payload.decode(errors="replace")

            snippet = body_text.strip()[:200].replace("\n", " ") if body_text else ""

            messages.append({
                "id": mid.decode("utf-8") if isinstance(mid, bytes) else str(mid),
                "from": sender,
                "subject": subject,
                "date": date_str,
                "snippet": snippet,
            })

        client.close()
        client.logout()

        return {
            "status": "ok",
            "folder": folder,
            "count": len(messages),
            "messages": messages,
        }
    except (socket.timeout, socket.gaierror, ConnectionRefusedError, OSError) as net_err:
        return {
            "status": "failed",
            "offline": True,
            "error": f"IMAP server unreachable: {net_err}",
            "messages": [],
        }
    except Exception as exc:
        return {
            "status": "failed",
            "offline": False,
            "error": f"IMAP error: {exc}",
            "messages": [],
        }
