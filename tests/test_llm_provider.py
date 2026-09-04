import os
from types import SimpleNamespace

import pytest

from computer_agent.llm.provider import LLMProvider, Message, ToolCall
from computer_agent.llm.openrouter_provider import OpenRouterProvider


def test_provider_protocol_and_messages() -> None:
    provider: LLMProvider = OpenRouterProvider(model="openai/gpt-4o-mini")
    assert hasattr(provider, "generate")
    assert hasattr(provider, "stream")

    msg = Message(role="user", content="hello")
    assert msg.role == "user"
    assert msg.content == "hello"

    tool = ToolCall(name="search", arguments={"q": "test"})
    assert tool.name == "search"
    assert tool.arguments == {"q": "test"}


def test_openrouter_uses_env_model_when_not_provided(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "google/gemini-flash-1.5")

    provider = OpenRouterProvider()
    assert provider.model == "google/gemini-flash-1.5"
    assert provider.api_key == "test-key"


def test_openrouter_builds_chat_payload_for_json_and_tools() -> None:
    provider = OpenRouterProvider(model="anthropic/claude-3.5-sonnet", api_key="abc")

    payload = provider.build_payload(
        messages=[{"role": "user", "content": "hello"}],
        response_format={"type": "json_object"},
        tools=[{"type": "function", "function": {"name": "lookup", "parameters": {"type": "object", "properties": {"q": {"type": "string"}}}}}],
        tool_choice="auto",
    )

    assert payload["model"] == "anthropic/claude-3.5-sonnet"
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["tools"][0]["function"]["name"] == "lookup"
    assert payload["tool_choice"] == "auto"
