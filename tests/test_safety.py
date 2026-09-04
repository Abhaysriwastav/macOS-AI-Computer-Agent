from computer_agent.safety.permission_manager import PermissionManager
from computer_agent.safety.verifier import ActionVerifier


def test_permission_policy_matrix() -> None:
    manager = PermissionManager()

    assert manager.evaluate("read_file", "low")["decision"] == "ALLOW"
    assert manager.evaluate("launch_app", "medium")["decision"] == "CONFIRM"
    assert manager.evaluate("delete_file", "critical")["decision"] == "DENY"


def test_verifier_retries_failed_action() -> None:
    verifier = ActionVerifier()
    result = verifier.verify(
        action_name="click_button",
        action_args={"target": "Open"},
        expected_state={"result": "clicked"},
        observed_state={"result": "not_clicked"},
    )

    assert result["status"] == "retry"
    assert result["retriable"] is True
