from __future__ import annotations

from unittest.mock import patch

from computer_agent.macos.settings_navigator import SettingsNavigator
from computer_agent.tools.os_adapter import OSAdapter


def test_settings_navigator_url_mappings() -> None:
    nav = SettingsNavigator()
    assert nav.get_pane_url("battery") == "x-apple.systempreferences:com.apple.preference.battery"
    assert nav.get_pane_url("wifi") == "x-apple.systempreferences:com.apple.preference.network?Wi-Fi"
    assert nav.get_pane_url("displays") == "x-apple.systempreferences:com.apple.preference.displays"
    assert nav.get_pane_url("bluetooth") == "x-apple.systempreferences:com.apple.preferences.Bluetooth"
    assert nav.get_pane_url("accessibility") == "x-apple.systempreferences:com.apple.preference.universalaccess"
    assert nav.get_pane_url("general") == "x-apple.systempreferences:com.apple.systempreferences.GeneralSettings"


def test_settings_navigator_normalization() -> None:
    nav = SettingsNavigator()
    assert nav.normalize_pane_name("open battery settings") == "battery"
    assert nav.normalize_pane_name("navigate to wifi preferences") == "wifi"
    assert nav.normalize_pane_name("go to display pane") == "display"
    assert nav.normalize_pane_name("sound") == "sound"


def test_settings_navigator_open_pane() -> None:
    nav = SettingsNavigator()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        res = nav.open_setting_pane("battery")
        assert res["status"] == "ok"
        assert res["action"] == "open_setting_pane"
        assert res["pane"] == "battery"
        assert "x-apple.systempreferences" in str(res["url"])


def test_os_adapter_open_setting_pane() -> None:
    adapter = OSAdapter()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        res = adapter.open_setting_pane("wifi")
        assert res["status"] == "ok"
        assert res["pane"] == "wifi"
