from __future__ import annotations

import datetime as dt
import time
from unittest.mock import MagicMock

from computer_agent.persistence.database import SQLiteTaskStore
from computer_agent.persistence.reminders import ReminderDaemon
from computer_agent.persistence.repositories import ReminderRepository


def test_reminder_repository_crud() -> None:
    store = SQLiteTaskStore(path=":memory:")
    repo = ReminderRepository(store)

    now_iso = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    future_iso = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).isoformat(timespec="seconds")

    rem_id1 = repo.create_reminder("Check server logs", now_iso, notes="Urgent check")
    rem_id2 = repo.create_reminder("Team meeting", future_iso)

    assert rem_id1 > 0
    assert rem_id2 > rem_id1

    # Get single reminder
    r1 = repo.get_reminder(rem_id1)
    assert r1 is not None
    assert r1["title"] == "Check server logs"
    assert r1["status"] == "pending"

    # Query due reminders
    due = repo.get_due_reminders(now_iso)
    assert len(due) == 1
    assert due[0]["id"] == rem_id1

    # Mark status
    repo.mark_status(rem_id1, "triggered")
    due_after = repo.get_due_reminders(now_iso)
    assert len(due_after) == 0

    # Cancel reminder
    repo.cancel_reminder(rem_id2)
    r2 = repo.get_reminder(rem_id2)
    assert r2["status"] == "cancelled"


def test_reminder_daemon_check_and_trigger() -> None:
    store = SQLiteTaskStore(path=":memory:")
    repo = ReminderRepository(store)

    mock_notify = MagicMock()
    daemon = ReminderDaemon(repo=repo, check_interval_seconds=0.1, notify_callback=mock_notify)

    now_iso = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    rem_id = repo.create_reminder("Take a stretch", now_iso, notes="Stand up")

    triggered = daemon.check_and_trigger_due(now_iso)
    assert len(triggered) == 1
    assert triggered[0]["id"] == rem_id
    mock_notify.assert_called_once()

    # Reminder should now be marked triggered
    r = repo.get_reminder(rem_id)
    assert r["status"] == "triggered"

    # Subsequent check should find 0 due
    assert len(daemon.check_and_trigger_due(now_iso)) == 0


def test_reminder_daemon_lifecycle() -> None:
    store = SQLiteTaskStore(path=":memory:")
    repo = ReminderRepository(store)
    daemon = ReminderDaemon(repo=repo, check_interval_seconds=0.2)

    assert not daemon.is_running
    daemon.start()
    assert daemon.is_running
    time.sleep(0.1)
    daemon.stop()
    assert not daemon.is_running
