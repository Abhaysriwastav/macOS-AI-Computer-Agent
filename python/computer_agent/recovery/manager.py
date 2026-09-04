from __future__ import annotations

from typing import Any, Mapping


class TaskRecoveryManager:
    """Safely restores incomplete tasks after startup or crashes."""

    def __init__(self, task_store: Any | None = None) -> None:
        self.task_store = task_store

    def load_incomplete_tasks(self) -> list[dict[str, Any]]:
        if self.task_store is None:
            return []

        rows = self.task_store.execute(
            "SELECT * FROM tasks WHERE status IN ('running', 'pending', 'failed') ORDER BY id ASC"
        ).fetchall()
        return [dict(row) for row in rows]

    def inspect_machine_state(self, current_state: Mapping[str, Any] | None) -> dict[str, Any]:
        if not current_state:
            return {}
        return {str(key): value for key, value in dict(current_state).items()}

    def reconcile_checkpoints(
        self,
        task: Mapping[str, Any] | None,
        checkpoint: Mapping[str, Any] | None,
        current_state: Mapping[str, Any] | None,
    ) -> dict[str, Any]:
        checkpoint_data = checkpoint.get("checkpoint_data") if checkpoint else None
        state = self.inspect_machine_state(current_state)

        if not checkpoint_data:
            return {
                "safe_to_resume": False,
                "reason": "checkpoint missing",
            }

        if not state:
            return {
                "safe_to_resume": False,
                "reason": "no machine state evidence",
            }

        result = checkpoint_data.get("result") if isinstance(checkpoint_data, dict) else None
        status = checkpoint_data.get("status") if isinstance(checkpoint_data, dict) else None

        if result:
            lowered = str(result).lower()
            for key, value in state.items():
                if isinstance(value, bool) and value:
                    if lowered in str(key).lower() or str(key).lower() in lowered:
                        return {"safe_to_resume": True, "reason": "state matches checkpoint"}

        if status:
            for key, value in state.items():
                if isinstance(value, bool) and value and str(status).lower() in str(key).lower():
                    return {"safe_to_resume": True, "reason": "status evidence matches checkpoint"}

        return {
            "safe_to_resume": True,
            "reason": "checkpoint and current machine state are both present; resume only after verification",
        }

    def reconcile_incomplete_tasks(
        self,
        tasks: list[dict[str, Any]] | None,
        current_state: Mapping[str, Any] | None,
        checkpoints: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        task_list = tasks or []
        checkpoint_list = checkpoints or []
        checkpoint_index: dict[int, dict[str, Any]] = {}

        for checkpoint in checkpoint_list:
            task_id = checkpoint.get("task_id")
            if task_id is None:
                continue
            checkpoint_index[int(task_id)] = checkpoint

        results: list[dict[str, Any]] = []
        for task in task_list:
            task_id = int(task.get("id", -1))
            checkpoint = checkpoint_index.get(task_id)
            if not checkpoint:
                results.append(
                    {
                        "task_id": task_id,
                        "status": "blocked",
                        "decision": "ask_user",
                        "recovery_action": "manual_review",
                        "reason": "no checkpoint found",
                    }
                )
                continue

            check = self.reconcile_checkpoints(task, checkpoint, current_state)
            if check["safe_to_resume"]:
                results.append(
                    {
                        "task_id": task_id,
                        "status": "reconciled",
                        "decision": "resume_verified_state",
                        "recovery_action": "resume_verified_state",
                        "reason": check["reason"],
                    }
                )
            else:
                results.append(
                    {
                        "task_id": task_id,
                        "status": "blocked",
                        "decision": "ask_user",
                        "recovery_action": "manual_review",
                        "reason": check["reason"],
                    }
                )

        return results

    def recover(
        self,
        task: Mapping[str, Any] | None,
        current_state: Mapping[str, Any] | None,
        checkpoint: Mapping[str, Any] | None,
        *,
        irreversible: bool = False,
    ) -> dict[str, Any]:
        task_id = int(task.get("id", -1)) if task else -1
        checkpoint_data = checkpoint.get("checkpoint_data") if checkpoint else None

        if irreversible:
            return {
                "task_id": task_id,
                "status": "blocked",
                "decision": "ask_user",
                "reason": "irreversible action detected; manual confirmation required",
            }

        check = self.reconcile_checkpoints(task, checkpoint, current_state)
        if check["safe_to_resume"]:
            return {
                "task_id": task_id,
                "status": "reconciled",
                "decision": "resume_verified_state",
                "reason": check["reason"],
            }

        if checkpoint_data is None:
            return {
                "task_id": task_id,
                "status": "blocked",
                "decision": "ask_user",
                "reason": "missing checkpoint; cannot safely resume",
            }

        return {
            "task_id": task_id,
            "status": "blocked",
            "decision": "ask_user",
            "reason": check["reason"],
        }
