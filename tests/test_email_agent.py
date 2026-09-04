from __future__ import annotations

import tempfile
from pathlib import Path
import pytest

from computer_agent.agents.email import EmailAgent
from computer_agent.persistence.database import SQLiteTaskStore
from computer_agent.persistence.repositories import EmailOutboxRepository
from computer_agent.persistence.outbox_daemon import EmailOutboxDaemon
from computer_agent.tools.email_tools import send_smtp_email, fetch_imap_messages


@pytest.fixture
def temp_db() -> str:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_path = tf.name
    yield db_path
    Path(db_path).unlink(missing_ok=True)


class MockSMTPClient:
    sent_messages: list = []

    def __init__(self, host: str, port: int, timeout: float = 5.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout

    def ehlo(self) -> None:
        pass

    def starttls(self) -> None:
        pass

    def login(self, user: str, password: str) -> None:
        pass

    def send_message(self, msg: Any) -> None:
        MockSMTPClient.sent_messages.append(msg)

    def quit(self) -> None:
        pass


def test_send_smtp_email_mock() -> None:
    MockSMTPClient.sent_messages.clear()
    res = send_smtp_email(
        to="recipient@example.com",
        subject="Test Alert",
        body="This is an automated test alert.",
        smtp_client_cls=MockSMTPClient,
    )
    assert res["status"] == "ok"
    assert res["recipient"] == "recipient@example.com"
    assert len(MockSMTPClient.sent_messages) == 1
    sent = MockSMTPClient.sent_messages[0]
    assert sent["To"] == "recipient@example.com"
    assert sent["Subject"] == "Test Alert"


def test_email_agent_offline_queue(temp_db: str) -> None:
    store = SQLiteTaskStore(temp_db)
    repo = EmailOutboxRepository(store)
    # Daemon configured offline
    daemon = EmailOutboxDaemon(repo=repo, network_probe_fn=lambda: False)
    agent = EmailAgent(store=store, outbox_repo=repo, outbox_daemon=daemon)

    # 1. Send email while offline -> queued
    res = agent.send_email(
        to="team@company.com",
        subject="Weekly Standup",
        body="Standup notes...",
        attachments=["/tmp/notes.txt"],
    )
    assert res["status"] == "ok"
    assert res["queued"] is True
    assert res["delivered"] is False
    assert res["outbox_id"] > 0

    # 2. Inspect outbox status
    status = agent.get_outbox_status()
    assert status["status"] == "ok"
    assert status["counts"]["pending"] == 1
    assert status["counts"]["total"] == 1

    # 3. Unified execute dispatch
    exec_res = agent.execute(
        "send email to client@partner.com with subject Q3 Review saying Great job",
        user_confirmed=True,
    )

    assert exec_res["status"] == "ok"
    assert exec_res["recipient"] == "client@partner.com"
    assert exec_res["subject"] == "Q3 Review"

    updated_status = agent.get_outbox_status()
    assert updated_status["counts"]["pending"] == 2


def test_email_agent_sync_outbox(temp_db: str) -> None:
    store = SQLiteTaskStore(temp_db)
    repo = EmailOutboxRepository(store)

    delivered = []
    def mock_send(item: dict) -> dict:
        delivered.append(item)
        return {"status": "ok"}

    daemon = EmailOutboxDaemon(repo=repo, send_fn=mock_send, network_probe_fn=lambda: True)
    agent = EmailAgent(store=store, outbox_repo=repo, outbox_daemon=daemon)

    # Enqueue while offline / deferred
    agent.send_email("offline@test.com", "Test Subj", "Test Body", sync_immediately=False)
    assert agent.get_outbox_status()["counts"]["pending"] == 1

    # Force sync
    sync_res = agent.sync_outbox()

    assert sync_res["status"] == "ok"
    assert sync_res["processed_count"] == 1
    assert len(delivered) == 1

    status = agent.get_outbox_status()
    assert status["counts"]["sent"] == 1
    assert status["counts"]["pending"] == 0
