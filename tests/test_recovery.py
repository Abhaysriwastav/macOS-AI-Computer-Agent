from computer_agent.recovery.manager import TaskRecoveryManager


def test_recovery_manager_reconciles_incomplete_tasks() -> None:
    manager = TaskRecoveryManager(task_store=None)
    state = manager.reconcile_incomplete_tasks(
        tasks=[{"id": 1, "status": "running", "title": "Open Downloads"}],
        current_state={"downloads_dir_exists": True},
        checkpoints=[{"task_id": 1, "step_index": 0, "checkpoint_data": {"result": "downloads_ready"}}],
    )

    assert state[0]["status"] == "reconciled"
    assert state[0]["task_id"] == 1
    assert state[0]["recovery_action"] == "resume_verified_state"


def test_recovery_manager_blocks_irreversible_actions() -> None:
    manager = TaskRecoveryManager(task_store=None)
    result = manager.recover(
        task={"id": 2, "status": "running", "title": "Delete critical file"},
        current_state={"file_present": True},
        checkpoint={"task_id": 2, "step_index": 1, "checkpoint_data": {"result": "delete_command_sent"}},
        irreversible=True,
    )

    assert result["status"] == "blocked"
    assert result["decision"] == "ask_user"
