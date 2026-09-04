from __future__ import annotations

from unittest.mock import MagicMock

from computer_agent.agents.ui_interaction import UIInteractionAgent
from computer_agent.macos.accessibility import AccessibilityBridgeClient
from computer_agent.macos.vision_ocr import VisionOCRBridge
from computer_agent.tools.os_adapter import OSAdapter


def test_vision_ocr_bridge_mock_match() -> None:
    bridge = VisionOCRBridge()
    mock_recognize = MagicMock(return_value={
        "status": "ok",
        "matches": [
            {
                "text": "Submit Form",
                "confidence": 0.96,
                "box": {
                    "x": 200.0,
                    "y": 400.0,
                    "width": 100.0,
                    "height": 40.0,
                    "center_x": 250.0,
                    "center_y": 420.0,
                },
            }
        ],
    })
    bridge.recognize = mock_recognize

    elem = bridge.find_element("Submit Form", image_path="/tmp/fake.png")
    assert elem is not None
    assert elem["text"] == "Submit Form"
    assert elem["center_x"] == 250.0
    assert elem["center_y"] == 420.0


def test_ui_interaction_agent_falls_back_to_vision_ocr() -> None:
    mock_accessibility = MagicMock(spec=AccessibilityBridgeClient)
    # Simulate accessibility tree failure (e.g. custom Electron button)
    mock_accessibility.click_element_by_text.return_value = {
        "status": "not_found",
        "action": "click_element_by_text",
        "target_text": "Custom Button",
        "reason": "Element not found in accessibility tree",
    }

    mock_vision_ocr = MagicMock(spec=VisionOCRBridge)
    mock_vision_ocr.click_text.return_value = {
        "status": "ok",
        "action": "click_element_by_ocr",
        "target_text": "Custom Button",
        "matched_text": "Custom Button",
        "confidence": 0.95,
        "coordinates": (340.0, 560.0),
        "ocr_fallback": True,
    }

    agent = UIInteractionAgent(
        accessibility_client=mock_accessibility,
        vision_ocr=mock_vision_ocr,
    )

    res = agent.click_element("Custom Button")

    mock_accessibility.click_element_by_text.assert_called_once_with("Custom Button", role=None, app=None)
    mock_vision_ocr.click_text.assert_called_once_with("Custom Button")

    assert res["status"] == "ok"
    assert res["ocr_fallback"] is True
    assert res["result"]["action"] == "click_element_by_ocr"
    assert res["result"]["coordinates"] == (340.0, 560.0)


def test_os_adapter_click_element_by_text_ocr_fallback() -> None:
    adapter = OSAdapter()
    adapter._accessibility_client = MagicMock()
    adapter._accessibility_client.click_element_by_text.return_value = {"status": "not_found"}

    adapter._vision_ocr = MagicMock()
    adapter._vision_ocr.click_text.return_value = {
        "status": "ok",
        "action": "click_element_by_ocr",
        "coordinates": (500.0, 300.0),
    }

    res = adapter.click_element_by_text("Save As")
    assert res["status"] == "ok"
    assert res["ocr_fallback"] is True
    adapter._vision_ocr.click_text.assert_called_once_with("Save As")
