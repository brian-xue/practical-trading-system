"""Shared helpers for scripts: load .env without printing secrets, read YAML configs."""

from __future__ import annotations

import os
from pathlib import Path

import yaml


def load_env() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover
        return
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def alpaca_keys() -> tuple[str, str] | None:
    key, secret = os.getenv("ALPACA_API_KEY_ID"), os.getenv("ALPACA_API_SECRET_KEY")
    return (key, secret) if key and secret else None


def read_yaml(path: str | Path) -> dict:
    return yaml.safe_load(Path(path).read_text())


def deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in override.items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out
