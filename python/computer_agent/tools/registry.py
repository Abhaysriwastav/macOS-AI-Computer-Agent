from __future__ import annotations

from typing import Any, Callable

from .schema import ToolSchema


class ToolRegistry:
    """Simple registry for platform-neutral tool execution."""

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., Any]] = {}
        self._schemas: dict[str, ToolSchema] = {}

    def register(self, name: str, func: Callable[..., Any]) -> None:
        self._tools[name] = func

    def register_schema(self, schema: ToolSchema) -> None:
        self._schemas[schema.name] = schema

    def get_schema(self, name: str) -> ToolSchema | None:
        return self._schemas.get(name)

    def unregister(self, name: str) -> None:
        self._tools.pop(name, None)
        self._schemas.pop(name, None)

    def run(self, name: str, *args: Any, **kwargs: Any) -> Any:
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' is not registered")
        return self._tools[name](*args, **kwargs)
