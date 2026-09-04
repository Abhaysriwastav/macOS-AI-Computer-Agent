from computer_agent.tools.registry import ToolRegistry
from computer_agent.tools.os_adapter import OSAdapter
from computer_agent.tools.action_executor import ActionExecutor
from computer_agent.tools.schema import ToolSchema


def test_tool_registry_registers_and_runs() -> None:
    registry = ToolRegistry()

    def hello() -> str:
        return "ok"

    registry.register("hello", hello)
    assert registry.run("hello") == "ok"


def test_os_adapter_contract_exists() -> None:
    adapter = OSAdapter()
    assert hasattr(adapter, "launch_app")
    assert hasattr(adapter, "read_file")
    assert hasattr(adapter, "write_file")


def test_action_executor_executes_securely() -> None:
    executor = ActionExecutor()
    result = executor.execute("read_file", {"path": "/tmp/example.txt", "content": "hello"})
    assert result["status"] == "ok"
    assert result["path"] == "/tmp/example.txt"


def test_tool_schema_includes_risk_and_confirmation_metadata() -> None:
    schema = ToolSchema(
        name="launch_app",
        description="Launch an app",
        parameters={"bundle_id": {"type": "string"}},
        risk="medium",
        requires_confirmation=True,
    )

    assert schema.name == "launch_app"
    assert schema.risk == "medium"
    assert schema.requires_confirmation is True
    assert schema.to_dict()["requires_confirmation"] is True


def test_registry_tracks_tool_metadata() -> None:
    registry = ToolRegistry()
    schema = ToolSchema(
        name="read_file",
        description="Read a file",
        parameters={"path": {"type": "string"}},
        risk="low",
        requires_confirmation=False,
    )

    registry.register_schema(schema)
    registered = registry.get_schema("read_file")

    assert registered is not None
    assert registered.risk == "low"
    assert registered.requires_confirmation is False
