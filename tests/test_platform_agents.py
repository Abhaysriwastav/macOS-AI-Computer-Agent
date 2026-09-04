from computer_agent.agents.browser import BrowserAgent
from computer_agent.agents.document import DocumentAgent
from computer_agent.agents.email import EmailAgent
from computer_agent.platform.windows import WindowsAdapter
from computer_agent.tools.os_adapter import OSAdapter


def test_optional_agents_expose_capabilities() -> None:
    browser = BrowserAgent()
    email = EmailAgent()
    document = DocumentAgent()

    assert browser.execute("open google")['status'] == 'ok'
    assert email.execute("compose draft")['status'] == 'ok'
    assert document.execute("summarize draft")['status'] == 'ok'


def test_windows_adapter_boundaries_are_clear() -> None:
    adapter = WindowsAdapter()
    assert isinstance(adapter, OSAdapter)
    assert adapter.platform == 'windows'
    assert adapter.launch_app('notepad')['status'] == 'ok'
