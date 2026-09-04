from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class AppConfig:
    app_name: str = "computer-agent"
    debug: bool = False
    environment: str = "local"
    permissions_mode: str = "least_privilege"
    default_log_level: str = "INFO"
    healthcheck_interval_seconds: int = 30


def _resolve_config_dir() -> Path:
    env_dir = os.getenv("COMPUTER_AGENT_CONFIG_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return Path(__file__).resolve().parents[2] / "config"


def load_config(config_path: str | None = None) -> AppConfig:
    resolved = Path(config_path).expanduser().resolve() if config_path else _resolve_config_dir() / "default.yaml"
    if not resolved.exists():
        raise FileNotFoundError(f"Configuration file not found: {resolved}")

    with resolved.open("r", encoding="utf-8") as fh:
        data: dict[str, Any] = yaml.safe_load(fh) or {}

    app_data = data.get("app", {})
    runtime_data = data.get("runtime", {})
    return AppConfig(
        app_name=app_data.get("name", "computer-agent"),
        debug=bool(app_data.get("debug", False)),
        environment=app_data.get("environment", "local"),
        permissions_mode=app_data.get("permissions_mode", "least_privilege"),
        default_log_level=runtime_data.get("default_log_level", "INFO"),
        healthcheck_interval_seconds=int(runtime_data.get("healthcheck_interval_seconds", 30)),
    )
