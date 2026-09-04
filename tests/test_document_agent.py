from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from computer_agent.agents.document import DocumentAgent


def test_document_agent_read_and_edit_document(tmp_path: Path) -> None:
    doc = DocumentAgent()
    sample_file = tmp_path / "sample.txt"
    sample_file.write_text("Hello World! This is an Antigravity document.", encoding="utf-8")

    # Read document
    read_res = doc.read_document(str(sample_file))
    assert read_res["status"] == "ok"
    assert "Antigravity" in read_res["text"]

    # Edit document (inline replacement)
    edit_res = doc.edit_document(str(sample_file), "World", "Universe")
    assert edit_res["status"] == "ok"
    assert edit_res["replaced"] == "World"
    assert edit_res["with"] == "Universe"

    # Verify content updated
    updated_text = sample_file.read_text(encoding="utf-8")
    assert "Hello Universe!" in updated_text


def test_document_agent_append_and_save(tmp_path: Path) -> None:
    doc = DocumentAgent()
    sample_file = tmp_path / "notes.md"

    # Save document
    save_res = doc.save_document(str(sample_file), content="# Notes\nInitial content.")
    assert save_res["status"] == "ok"
    assert sample_file.exists()

    # Append document
    app_res = doc.append_document(str(sample_file), "Additional line.")
    assert app_res["status"] == "ok"

    content = sample_file.read_text(encoding="utf-8")
    assert "Additional line." in content


def test_document_agent_summarize(tmp_path: Path) -> None:
    doc = DocumentAgent()
    sample_file = tmp_path / "article.txt"
    sample_file.write_text("First sentence is important. Second sentence gives context. Third sentence concludes. Extra sentence here.", encoding="utf-8")

    summary_res = doc.summarize_document(str(sample_file), max_sentences=2)
    assert summary_res["status"] == "ok"
    assert "First sentence is important." in summary_res["summary"]
    assert "Second sentence gives context." in summary_res["summary"]
    assert "Extra sentence here" not in summary_res["summary"]


def test_document_agent_jump_to_page() -> None:
    doc = DocumentAgent()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = "jumped\n"

        res = doc.jump_to_page(5, path="/tmp/test.pdf")
        assert res["status"] == "ok"
        assert res["page"] == 5
