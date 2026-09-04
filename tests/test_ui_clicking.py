from __future__ import annotations

from unittest.mock import patch

from computer_agent.macos.accessibility import AccessibilityBridgeClient
from computer_agent.tools.action_executor import ActionExecutor
from computer_agent.tools.os_adapter import OSAdapter
from computer_agent.tools.pacing import NaturalPacer


def test_accessibility_click_element_by_text() -> None:
    client = AccessibilityBridgeClient()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "button:Save\n"

        res = client.click_element_by_text("Save")
        assert res["status"] == "ok"
        assert res["action"] == "click_element_by_text"
        assert res["target_text"] == "Save"
        assert res["matched_element"] == "button:Save"


def test_accessibility_click_element_not_found() -> None:
    client = AccessibilityBridgeClient()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "not_found\n"

        res = client.click_element_by_text("NonExistentButtonXYZ")
        assert res["status"] == "not_found"
        assert "NonExistentButtonXYZ" in res["reason"]


def test_accessibility_open_menu_item() -> None:
    client = AccessibilityBridgeClient()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "opened_menu\n"

        res = client.open_menu_item("File")
        assert res["status"] == "ok"
        assert res["action"] == "open_menu_item"
        assert res["menu"] == "File"


def test_action_executor_dispatch_ui_clicks() -> None:
    adapter = OSAdapter()
    pacer = NaturalPacer(enabled=False)
    executor = ActionExecutor(adapter=adapter, pacer=pacer)

    with patch.object(adapter, "click_element_by_text", return_value={"status": "ok", "matched_element": "button:OK"}):
        res = executor.execute("click_element_by_text", {"text": "OK"})
        assert res["status"] == "ok"
        assert res["matched_element"] == "button:OK"

    with patch.object(adapter, "open_menu_item", return_value={"status": "ok", "menu": "Edit"}):
        res_menu = executor.execute("open_menu_item", {"menu": "Edit"})
        assert res_menu["status"] == "ok"
        assert res_menu["menu"] == "Edit"
