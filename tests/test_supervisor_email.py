from __future__ import annotations

import tempfile
from pathlib import Path
import pytest

from computer_agent.agents.email import EmailAgent
from computer_agent.agents.file import FileAgent
from computer_agent.agents.master import MasterAgent
from computer_agent.agents.supervisor import AgentRegistry, MultiAgentSupervisor
from computer_agent.persistence.database import SQLiteTaskStore
from computer_agent.persistence.outbox_daemon import EmailOutboxDaemon
from computer_agent.persistence.repositories import EmailOutboxRepository


@pytest.fixture
def temp_db() -> str:
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        db_path = tf.name
    yield db_path
    Path(db_path).unlink(missing_ok=True)


def test_supervisor_email_task_planning() -> None:
    supervisor = MultiAgentSupervisor()
    graph = supervisor.plan("find quarterly_report.pdf and email it to boss@company.com with subject Q4 Report")

    assert len(graph) == 2
    find_node = graph.nodes[0]
    email_node = graph.nodes[1]

    assert find_node.id == "step_1_find"
    assert find_node.agent_name == "file"
    assert find_node.arguments["filename"] == "quarterly_report.pdf"

    assert email_node.id == "step_2_email"
    assert email_node.agent_name == "email"
    assert email_node.arguments["to"] == "boss@company.com"
    assert email_node.arguments["subject"] == "Q4 Report"
    assert email_node.arguments["attachments"] == ["${path}"]
    assert email_node.dependencies == ["step_1_find"]


def test_supervisor_email_task_execution(temp_db: str, tmp_path: Path) -> None:
    # 1. Prepare dummy file
    sample_file = tmp_path / "quarterly_report.pdf"
    sample_file.write_text("Confidential Q4 financial results", encoding="utf-8")

    # 2. Wire isolated test database and outbox
    store = SQLiteTaskStore(temp_db)
    repo = EmailOutboxRepository(store)
    daemon = EmailOutboxDaemon(repo=repo, network_probe_fn=lambda: False)

    file_agent = FileAgent()
    email_agent = EmailAgent(store=store, outbox_repo=repo, outbox_daemon=daemon)

    registry = AgentRegistry(file_agent=file_agent, email_agent=email_agent)
    supervisor = MultiAgentSupervisor(registry=registry)

    # 3. Plan and execute
    prompt = f"find {sample_file.name} and email it to cfo@company.com with subject Financials"
    graph = supervisor.plan(prompt)

    result = supervisor.execute(graph, initial_context={"search_dir": str(tmp_path)})
    assert result["status"] == "ok"
    assert result["total_steps"] == 2
    assert result["completed_steps"] == 2

    # Verify context handoff: file path was passed into email attachments
    assert "path" in result["final_context"]
    assert Path(result["final_context"]["path"]).resolve() == sample_file.resolve()

    # Verify outbox has the email with the attached file path
    pending = repo.get_pending()
    assert len(pending) == 1
    outbox_item = pending[0]
    assert outbox_item["recipient"] == "cfo@company.com"
    assert outbox_item["subject"] == "Financials"
    assert str(sample_file) in outbox_item["attachments"]


def test_master_agent_email_fast_path(temp_db: str) -> None:
    store = SQLiteTaskStore(temp_db)
    repo = EmailOutboxRepository(store)
    daemon = EmailOutboxDaemon(repo=repo, network_probe_fn=lambda: False)
    email_agent = EmailAgent(store=store, outbox_repo=repo, outbox_daemon=daemon)

    master = MasterAgent(email_agent=email_agent)

    # 1. Outbox status check fast path
    res = master.handle("check outbox")
    assert res["status"] == "ok"
    assert res["agent"] == "email"
    assert res["result"]["action"] == "get_outbox_status"
    assert res["result"]["counts"]["total"] == 0

    # 2. Direct send email fast path
    send_res = master.handle("send email to dev@local.test with subject Server Alert saying High CPU")
    assert send_res["status"] == "ok"
    assert send_res["agent"] == "email"
    assert send_res["result"]["recipient"] == "dev@local.test"

    # Outbox should now have 1 item
    outbox_check = master.handle("check outbox")
    assert outbox_check["result"]["counts"]["total"] == 1
    assert outbox_check["result"]["counts"]["pending"] == 1
