import json

from computer_agent.macos.accessibility import AccessibilityBridgeClient, AccessibilityTrustChecker
from computer_agent.macos.socket_protocol import UnixSocketProtocol


def test_socket_protocol_round_trip() -> None:
    payload = {"request_id": "req-1", "operation": "health", "arguments": {}}
    encoded = UnixSocketProtocol.encode(payload)
    assert encoded.endswith("\n")
    decoded = UnixSocketProtocol.decode(encoded)
    assert decoded == payload


def test_bridge_client_builds_request() -> None:
    client = AccessibilityBridgeClient(socket_path="/tmp/test.sock")
    request = client.build_request("check_accessibility_trust", {"prompt": True})
    assert request["request_id"]
    assert request["operation"] == "check_accessibility_trust"
    assert request["arguments"]["prompt"] is True


def test_trust_checker_reports_status() -> None:
    result = AccessibilityTrustChecker.check()
    assert "trusted" in result
    assert "checked_at" in result
    assert isinstance(result["trusted"], bool)


def test_accessibility_tree_normalization() -> None:
    tree = {
        "role": "AXWindow",
        "title": "My App",
        "children": [{"role": "AXButton", "title": "Open", "children": []}],
    }
    normalized = AccessibilityBridgeClient.normalize_tree(tree)
    assert normalized["role"] == "AXWindow"
    assert normalized["children"][0]["title"] == "Open"


def test_semantic_element_lookup_by_role_title_and_description() -> None:
    tree = {
        "role": "AXWindow",
        "title": "My App",
        "description": "Primary app window",
        "children": [
            {"role": "AXButton", "title": "Open", "description": "Open the selected file", "children": []},
            {"role": "AXTextField", "title": "Search", "description": "Search box", "children": []},
        ],
    }

    button = AccessibilityBridgeClient.find_element(tree, role="AXButton", title="Open")
    field = AccessibilityBridgeClient.find_element(tree, description="Search box")

    assert button is not None
    assert button["role"] == "AXButton"
    assert field is not None
    assert field["title"] == "Search"


def test_semantic_element_action_execution() -> None:
    element = {"role": "AXButton", "title": "Open", "description": "Open the selected file"}
    result = AccessibilityBridgeClient.perform_action(element, action="click")

    assert result["status"] == "ok"
    assert result["action"] == "click"
    assert result["target"]["title"] == "Open"


def test_screen_capture_payload_is_permission_backed() -> None:
    client = AccessibilityBridgeClient(socket_path="/tmp/test.sock")
    request = client.build_request("capture_screenshot", {"output_path": "/tmp/capture.png"})

    assert request["operation"] == "capture_screenshot"
    assert request["arguments"]["output_path"] == "/tmp/capture.png"


def test_screen_capture_contract_reports_status() -> None:
    result = AccessibilityBridgeClient.capture_screenshot(output_path="/tmp/test_capture.png")

    assert "status" in result
    assert result["status"] in {"ok", "permission_required"}
