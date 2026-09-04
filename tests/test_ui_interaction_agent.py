from __future__ import annotations

from unittest.mock import MagicMock, patch

from computer_agent.agents.ui_interaction import UIInteractionAgent
from computer_agent.macos.accessibility import AccessibilityBridgeClient
from computer_agent.tools.pacing import NaturalPacer


def test_ui_interaction_agent_click() -> None:
    client = AccessibilityBridgeClient()
    pacer = NaturalPacer(enabled=False)
    ui_agent = UIInteractionAgent(accessibility_client=client, pacer=pacer)

    with patch.object(client, "click_element_by_text", return_value={"status": "ok", "matched_element": "button:Submit"}):
        res = ui_agent.click_element("Submit")
        assert res["status"] == "ok"
        assert res["action"] == "click_element"
        assert res["text"] == "Submit"


def test_ui_interaction_agent_menu() -> None:
    client = AccessibilityBridgeClient()
    pacer = NaturalPacer(enabled=False)
    ui_agent = UIInteractionAgent(accessibility_client=client, pacer=pacer)

    with patch.object(client, "open_menu_item", return_value={"status": "ok", "menu": "File", "item": "Save"}):
        res = ui_agent.open_menu("File", item_name="Save")
        assert res["status"] == "ok"
        assert res["action"] == "open_menu"
        assert res["menu"] == "File"
        assert res["item"] == "Save"


def test_ui_interaction_agent_type_text() -> None:
    pacer = NaturalPacer(enabled=False)
    ui_agent = UIInteractionAgent(pacer=pacer)

    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        res = ui_agent.type_text("Hello AI")
        assert res["status"] == "ok"
        assert res["chars_typed"] == 8


def test_ui_interaction_agent_press_hotkey() -> None:
    ui_agent = UIInteractionAgent()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        res = ui_agent.press_hotkey(["command", "shift", "s"])
        assert res["status"] == "ok"
        assert res["keys"] == ["command", "shift", "s"]
