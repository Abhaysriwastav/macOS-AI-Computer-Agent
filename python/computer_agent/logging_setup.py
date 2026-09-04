from __future__ import annotations

import logging
import logging.config
from pathlib import Path

import yaml


def configure_logging(config_path: str | None = None) -> None:
    config_file = Path(config_path).expanduser().resolve() if config_path else Path(__file__).resolve().parents[2] / "config" / "logging.yaml"
    if not config_file.exists():
        raise FileNotFoundError(f"Logging config not found: {config_file}")

    with config_file.open("r", encoding="utf-8") as fh:
        config = yaml.safe_load(fh) or {}

    logging.config.dictConfig(config)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
