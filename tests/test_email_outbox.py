from __future__ import annotations

import tempfile
import time
from pathlib import Path
import pytest

from computer_agent.persistence.database import SQLiteTaskStore
from computer_agent.persistence.repositories import EmailOutboxRepository
from computer_agent.persistence.outbox_daemon import EmailOutboxDaemon


@pytest.fixture
def temp_db() -> str:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_path = tf.name
    yield db_path
    Path(db_path).unlink(missing_ok=True)


def test_email_outbox_repository_crud(temp_db: str) -> None:
    store = SQLiteTaskStore(temp_db)
    assert "email_outbox" in store.list_tables()

    repo = EmailOutboxRepository(store)

    # 1. Enqueue
    outbox_id = repo.enqueue(
        recipient="boss@company.com",
        subject="Project Update",
        body="Here is the latest progress report.",
        attachments=["/path/to/report.pdf"],
    )
    assert outbox_id > 0

    # 2. Get pending
    pending = repo.get_pending()
    assert len(pending) == 1
    item = pending[0]
    assert item["recipient"] == "boss@company.com"
    assert item["subject"] == "Project Update"
    assert item["attachments"] == ["/path/to/report.pdf"]
    assert item["status"] == "pending"
    assert item["retry_count"] == 0

    # 3. Mark sending
    assert repo.mark_sending(outbox_id) is True
    assert repo.get_outbox_item(outbox_id)["status"] == "sending"

    # 4. Mark failed with retry
    assert repo.mark_failed(outbox_id, "Connection refused", retry=True) is True
    item_after_fail = repo.get_outbox_item(outbox_id)
    assert item_after_fail["status"] == "pending"
    assert item_after_fail["retry_count"] == 1
    assert "Connection refused" in item_after_fail["error_message"]

    # 5. Mark sent
    assert repo.mark_sent(outbox_id) is True
    item_sent = repo.get_outbox_item(outbox_id)
    assert item_sent["status"] == "sent"
    assert item_sent["sent_at"] is not None

    # 6. List and clear
    all_items = repo.list_outbox()
    assert len(all_items) == 1

    cleared = repo.clear_sent()
    assert cleared == 1
    assert len(repo.list_outbox()) == 0


def test_email_outbox_daemon_offline_and_sync(temp_db: str) -> None:
    store = SQLiteTaskStore(temp_db)
    repo = EmailOutboxRepository(store)

    # Enqueue two items
    id1 = repo.enqueue("client1@example.com", "Subject 1", "Body 1")
    id2 = repo.enqueue("client2@example.com", "Subject 2", "Body 2")

    online_status = {"online": False}
    sent_items: list[dict] = []

    def mock_send(item: dict) -> dict:
        sent_items.append(item)
        return {"status": "ok", "recipient": item["recipient"]}

    daemon = EmailOutboxDaemon(
        repo=repo,
        check_interval_seconds=0.1,
        send_fn=mock_send,
        network_probe_fn=lambda: online_status["online"],
    )

    # When offline, sync_now returns empty and items stay pending
    res_offline = daemon.sync_now()
    assert len(res_offline) == 0
    assert len(sent_items) == 0
    assert repo.get_outbox_item(id1)["status"] == "pending"

    # Now simulate coming online
    online_status["online"] = True
    res_online = daemon.sync_now()
    assert len(res_online) == 2
    assert len(sent_items) == 2
    assert repo.get_outbox_item(id1)["status"] == "sent"
    assert repo.get_outbox_item(id2)["status"] == "sent"

    # Background thread lifecycle check
    daemon.start()
    assert daemon.is_running is True
    daemon.stop()
    assert daemon.is_running is False
