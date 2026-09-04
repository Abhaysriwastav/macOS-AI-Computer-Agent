from pathlib import Path

from computer_agent.agents.browser import BrowserAgent
from computer_agent.agents.document import DocumentAgent
from computer_agent.agents.email import EmailAgent


def test_browser_agent_uses_executor_and_returns_state() -> None:
    agent = BrowserAgent()
    result = agent.execute("inspect the current page")

    assert result["status"] == "ok"
    assert result["agent"] == "browser"
    assert result["result"]["status"] == "ok"


def test_email_agent_is_read_only_by_default() -> None:
    agent = EmailAgent()
    result = agent.execute("summarize recent mail")

    assert result["status"] == "ok"
    assert result["agent"] == "email"
    assert "emails" in result["result"]


def test_email_send_requires_explicit_confirmation() -> None:
    agent = EmailAgent()
    result = agent.execute("send an update", to="user@example.com", subject="Status", body="All good")

    assert result["status"] == "confirm_required"
    assert result["agent"] == "email"


def test_document_agent_extracts_and_summarizes_local_text(tmp_path: Path) -> None:
    document = tmp_path / "notes.txt"
    document.write_text("hello world\nthis is a sample document for summarization\n", encoding="utf-8")

    agent = DocumentAgent()
    result = agent.execute("summarize the document", path=str(document), max_sentences=2)

    assert result["status"] == "ok"
    assert result["agent"] == "document"
    assert "summary" in result["result"]
    assert result["result"]["summary"]["path"] == str(document)
