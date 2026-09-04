from __future__ import annotations

from unittest.mock import MagicMock

from computer_agent.agents.supervisor import AgentRegistry, MultiAgentSupervisor, TaskGraph, TaskNode


class FlakyWorker:
    def __init__(self, fail_count: int = 1) -> None:
        self.call_count = 0
        self.fail_count = fail_count

    def do_work(self, item: str) -> dict[str, str]:
        self.call_count += 1
        if self.call_count <= self.fail_count:
            return {"status": "error", "error": f"Temporary UI focus delay (attempt {self.call_count})"}
        return {"status": "ok", "path": f"/tmp/{item}.txt", "text": f"processed {item}"}


def test_supervisor_self_heals_transient_failure() -> None:
    flaky = FlakyWorker(fail_count=1)
    registry = AgentRegistry()
    registry.register("flaky", flaky)

    supervisor = MultiAgentSupervisor(registry=registry)

    graph = TaskGraph()
    graph.add_node(TaskNode(
        id="step_flaky",
        agent_name="flaky",
        action="do_work",
        arguments={"item": "report"},
        max_retries=3,
        retry_delay_seconds=0.01,
    ))

    res = supervisor.execute(graph)

    assert res["status"] == "ok"
    assert res["total_steps"] == 1
    assert res["completed_steps"] == 1

    step_info = res["steps"][0]
    assert step_info["status"] == "completed"
    assert step_info["retries"] == 1
    assert step_info["self_healed"] is True
    assert flaky.call_count == 2
    assert res["final_context"]["path"] == "/tmp/report.txt"


def test_supervisor_stops_after_exceeding_max_retries() -> None:
    flaky = FlakyWorker(fail_count=10)  # Always fails
    registry = AgentRegistry()
    registry.register("flaky", flaky)

    supervisor = MultiAgentSupervisor(registry=registry)

    graph = TaskGraph()
    graph.add_node(TaskNode(
        id="step_flaky",
        agent_name="flaky",
        action="do_work",
        arguments={"item": "data"},
        max_retries=2,
        retry_delay_seconds=0.01,
    ))
    graph.add_node(TaskNode(
        id="step_subsequent",
        agent_name="flaky",
        action="do_work",
        arguments={"item": "next"},
    ))

    res = supervisor.execute(graph)

    assert res["status"] == "failed"
    assert res["completed_steps"] == 1  # Subsequent step was not executed
    step_info = res["steps"][0]
    assert step_info["status"] == "failed"
    assert step_info["retries"] == 1
    assert "self_healed" not in step_info
    assert flaky.call_count == 2
