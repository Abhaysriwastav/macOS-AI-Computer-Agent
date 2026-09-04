from __future__ import annotations

from unittest.mock import MagicMock

from computer_agent.cli import main
from computer_agent.ui.status_bar import StatusBarApp


def test_status_bar_state_indicators() -> None:
    app = StatusBarApp(headless=True)
    assert app.current_state == "idle"
    assert app.daemon_active is False

    app.set_state("listening")
    assert app.current_state == "listening"

    app.set_state("processing")
    assert app.current_state == "processing"

    app.set_state("unknown_state")
    assert app.current_state == "idle"


def test_status_bar_daemon_toggle() -> None:
    callback = MagicMock()
    app = StatusBarApp(on_toggle_daemon=callback, headless=True)

    active = app.toggle_daemon()
    assert active is True
    assert app.daemon_active is True
    assert app.current_state == "listening"
    callback.assert_called_once_with(True)

    active_second = app.toggle_daemon()
    assert active_second is False
    assert app.daemon_active is False
    assert app.current_state == "idle"
    assert callback.call_count == 2


def test_cli_statusbar_test_mode(capsys) -> None:
    exit_code = main(["statusbar", "--test"])
    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Status bar test completed successfully" in output
