from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from computer_agent.agents.document import DocumentAgent
from computer_agent.agents.file import FileAgent
from computer_agent.agents.master import MasterAgent
from computer_agent.agents.supervisor import (
    AgentRegistry,
    ExecutionContext,
    MultiAgentSupervisor,
    TaskGraph,
    TaskNode,
)
from computer_agent.agents.ui_interaction import UIInteractionAgent


def test_agent_registry() -> None:
    registry = AgentRegistry()
    assert registry.get("file") is not None
    assert registry.get("document") is not None
    assert registry.get("ui") is not None
    assert registry.get("application") is not None
    assert "file" in registry.list_agents()


def test_execution_context_state_and_resolution() -> None:
    ctx = ExecutionContext({"initial_key": "val1"})
    ctx.set("name", "Report.pdf")
    ctx.record_step("step1", {"path": "/tmp/docs/Report.pdf", "filename": "Report.pdf"})

    assert ctx.get("name") == "Report.pdf"
    assert ctx.get("path") == "/tmp/docs/Report.pdf"

    # Argument interpolation
    resolved = ctx.resolve_arguments({"input_file": "${path}", "other": "constant"})
    assert resolved["input_file"] == "/tmp/docs/Report.pdf"
    assert resolved["other"] == "constant"

    # Implicit path inheritance
    inherited = ctx.resolve_arguments({"path": None})
    assert inherited["path"] == "/tmp/docs/Report.pdf"


def test_supervisor_planning_patterns() -> None:
    supervisor = MultiAgentSupervisor()

    # Pattern 1: Find and open document with page number
    graph1 = supervisor.plan("find quarterly_report.pdf and open it on page 4")
    assert len(graph1) == 2
    assert graph1.nodes[0].action == "find_file"
    assert graph1.nodes[0].arguments["filename"] == "quarterly_report.pdf"
    assert graph1.nodes[1].action == "jump_to_page"
    assert graph1.nodes[1].arguments["page_num"] == 4

    # Pattern 2: Create file and write text
    graph2 = supervisor.plan("create draft.txt with text 'Important memo' and open it")
    assert len(graph2) == 2
    assert graph2.nodes[0].action == "create_file"
    assert graph2.nodes[1].action == "open_document"

    # Pattern 3: Replace text in file
    graph3 = supervisor.plan("replace 'apple' with 'orange' in fruit.txt")
    assert len(graph3) == 1
    assert graph3.nodes[0].action == "edit_document"
    assert graph3.nodes[0].arguments["old_text"] == "apple"
    assert graph3.nodes[0].arguments["new_text"] == "orange"


def test_multi_agent_sequential_execution_and_hand_off(tmp_path: Path) -> None:
    file_agent = FileAgent()
    doc_agent = DocumentAgent()
    ui_agent = UIInteractionAgent()

    test_file = tmp_path / "summary.txt"
    test_file.write_text("Old Header\nBody text.", encoding="utf-8")

    registry = AgentRegistry(
        file_agent=file_agent,
        document_agent=doc_agent,
        ui_agent=ui_agent,
    )
    supervisor = MultiAgentSupervisor(registry=registry)

    # Construct explicit 3-step task graph
    graph = TaskGraph([
        # Step 1: FileAgent finds the file
        TaskNode(id="s1", agent_name="file", action="find_file", arguments={"filename": str(test_file)}),
        # Step 2: DocumentAgent edits the file using inherited path
        TaskNode(id="s2", agent_name="document", action="edit_document", arguments={"path": "${path}", "old_text": "Old Header", "new_text": "New Header"}),
        # Step 3: DocumentAgent appends text to the file
        TaskNode(id="s3", agent_name="document", action="append_document", arguments={"path": "${path}", "text": "Appended by Supervisor."}),
    ])

    exec_result = supervisor.execute(graph)
    assert exec_result["status"] == "ok"
    assert exec_result["completed_steps"] == 3
    assert exec_result["final_context"]["path"] == str(test_file.resolve())

    # Verify physical file contents updated across agents
    content = test_file.read_text(encoding="utf-8")
    assert "New Header" in content
    assert "Appended by Supervisor." in content


def test_master_agent_delegation_to_supervisor(tmp_path: Path) -> None:
    sample = tmp_path / "plan.txt"
    sample.write_text("Initial Draft", encoding="utf-8")

    master = MasterAgent()
    with patch.object(master.file_agent, "find_file", return_value={"status": "ok", "path": str(sample), "found": True}), \
         patch.object(master.document_agent, "jump_to_page", return_value={"status": "ok", "page": 1}):
        res = master.handle(f"find {sample.name} and open it on page 1")
        assert res["status"] == "ok"
        assert res["route"] == "multi_agent_supervisor"
        assert res["agent"] == "supervisor"
        assert res["result"]["completed_steps"] >= 1


