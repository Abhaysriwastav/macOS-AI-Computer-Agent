from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from computer_agent.persistence.database import SQLiteTaskStore
from computer_agent.safety.permission_manager import PermissionManager
from computer_agent.tools.action_executor import ActionExecutor
from computer_agent.tools.os_adapter import OSAdapter
from computer_agent.tools.pacing import NaturalPacer


def test_close_app_execution() -> None:
    adapter = OSAdapter()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        res = adapter.close_app("Safari")
        assert res["status"] == "ok"
        assert res["action"] == "close_app"
        assert res["app"] == "Safari"


def test_capture_screenshot_execution(tmp_path: Path) -> None:
    adapter = OSAdapter()
    target_img = tmp_path / "test_screen.png"
    target_img.write_bytes(b"mock_png_bytes")

    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        res = adapter.capture_screenshot(output_path=str(target_img), silent=True)
        assert res["status"] == "ok"
        assert res["action"] == "capture_screenshot"
        assert res["path"] == str(target_img)


def test_install_application_dmg_mounting(tmp_path: Path) -> None:
    adapter = OSAdapter()
    dmg_file = tmp_path / "mock_app.dmg"
    dmg_file.write_bytes(b"mock_dmg_data")

    with patch("subprocess.run") as mock_run:
        # Mock hdiutil attach, ditto, hdiutil detach
        mock_run.return_value.returncode = 0

        # Create a mock .app folder inside temporary mount to simulate DMG structure
        with patch("pathlib.Path.glob") as mock_glob:
            mock_app = tmp_path / "SampleApp.app"
            mock_app.mkdir(parents=True, exist_ok=True)
            mock_glob.return_value = [mock_app]

            res = adapter.install_application(str(dmg_file), target_dir=str(tmp_path / "Applications"))
            assert res["status"] == "ok"
            assert res["action"] == "install_application"
            assert res["app_name"] == "SampleApp"


def test_action_executor_permission_gate_for_install(tmp_path: Path) -> None:
    store = SQLiteTaskStore(path=":memory:")
    adapter = OSAdapter(db_store=store)
    pm = PermissionManager()
    pacer = NaturalPacer(enabled=False)
    executor = ActionExecutor(adapter=adapter, permission_manager=pm, pacer=pacer)

    # 1. Without user confirmation -> critical action is DENIED by default risk policy
    dmg_path = str(tmp_path / "tool.dmg")
    denied_res = executor.execute("install_application", {"source_path": dmg_path}, user_confirmed=False)
    assert denied_res["status"] == "denied"
    assert denied_res["action"] == "install_application"

    # 2. With user confirmation -> allowed to proceed
    with patch.object(adapter, "install_application", return_value={"status": "ok", "app_name": "Tool"}):
        allowed_res = executor.execute("install_application", {"source_path": dmg_path}, user_confirmed=True)
        assert allowed_res["status"] == "ok"


def test_action_executor_reminder_and_screenshot_dispatch() -> None:
    store = SQLiteTaskStore(path=":memory:")
    adapter = OSAdapter(db_store=store)
    pacer = NaturalPacer(enabled=False)
    executor = ActionExecutor(adapter=adapter, pacer=pacer)

    # Create reminder
    rem_res = executor.execute("create_reminder", {"title": "Test notification", "due_in_seconds": 60})
    assert rem_res["status"] == "ok"
    assert rem_res["title"] == "Test notification"

    # List reminders
    list_res = executor.execute("list_reminders", {"status": "pending"})
    assert list_res["status"] == "ok"
    assert len(list_res["reminders"]) == 1

    # Screenshot dispatch
    with patch.object(adapter, "capture_screenshot", return_value={"status": "ok", "path": "/tmp/screen.png"}):
        sc_res = executor.execute("capture_screenshot", {"silent": True})
        assert sc_res["status"] == "ok"
