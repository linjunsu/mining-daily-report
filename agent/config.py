""".env file management for API keys and provider configuration."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

# Project root = parent of agent/
PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = PROJECT_ROOT / ".env"

# All known config keys with their defaults
CONFIG_DEFAULTS: dict[str, str] = {
    "OPENAI_API_KEY": "",
    "OPENAI_BASE_URL": "https://api.openai.com/v1",
    "OPENAI_MODEL": "gpt-4o-mini",
    "NEWS_PROVIDER": "mock",
    "NEWS_API_KEY": "",
    "NEWS_API_BASE_URL": "https://api.tavily.com",
    "PRICE_PROVIDER": "mock",
    "PRICE_API_KEY": "",
    "PRICE_API_BASE_URL": "https://api.metalpriceapi.com/v1",
}

CONFIG_LABELS: dict[str, str] = {
    "OPENAI_API_KEY": "OpenAI / LLM API Key",
    "OPENAI_BASE_URL": "OpenAI / LLM Base URL",
    "OPENAI_MODEL": "OpenAI / LLM 模型名",
    "NEWS_PROVIDER": "新闻数据源 (mock / web)",
    "NEWS_API_KEY": "新闻搜索 API Key",
    "NEWS_API_BASE_URL": "新闻搜索 API 地址",
    "PRICE_PROVIDER": "价格数据源 (mock / public)",
    "PRICE_API_KEY": "价格行情 API Key",
    "PRICE_API_BASE_URL": "价格行情 API 地址",
}


def load_dotenv() -> dict[str, str]:
    """Load config from .env file and apply to os.environ. Returns loaded values."""
    if not ENV_FILE.exists():
        return {}

    loaded: dict[str, str] = {}
    with open(ENV_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key:
                os.environ[key] = value
                loaded[key] = value
    return loaded


def get_config() -> dict[str, str]:
    """Return current effective config (from env, fallback to defaults)."""
    result: dict[str, str] = {}
    for key, default in CONFIG_DEFAULTS.items():
        result[key] = os.getenv(key, default)
    return result


def set_config(key: str, value: str) -> str:
    """Set a config value, persisting to .env and updating os.environ.

    Returns a short confirmation message.
    """
    key = key.upper()
    if key not in CONFIG_DEFAULTS:
        available = ", ".join(CONFIG_DEFAULTS.keys())
        return f"未知配置项: {key}。可用: {available}"

    os.environ[key] = value

    # Read existing .env, update or append
    lines: list[str] = []
    if ENV_FILE.exists():
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            lines = [line.rstrip("\n") for line in f]

    key_found = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            existing_key = stripped.split("=", 1)[0].strip()
            if existing_key.upper() == key:
                lines[i] = f"{key}={value}"
                key_found = True
                break

    if not key_found:
        lines.append(f"{key}={value}")

    # Sort: comments first, then config keys
    comment_lines = [l for l in lines if l.strip().startswith("#") or not l.strip()]
    config_lines = [l for l in lines if l.strip() and not l.strip().startswith("#")]
    # Deduplicate config lines by key
    seen: set[str] = set()
    deduped: list[str] = []
    for line in reversed(config_lines):
        k = line.split("=", 1)[0].strip()
        if k not in seen:
            seen.add(k)
            deduped.append(line)
    deduped.reverse()
    config_lines = deduped

    with open(ENV_FILE, "w", encoding="utf-8") as f:
        for line in comment_lines:
            f.write(line + "\n")
        if comment_lines and config_lines:
            f.write("\n")
        for line in config_lines:
            f.write(line + "\n")

    label = CONFIG_LABELS.get(key, key)
    masked = value if key != "OPENAI_API_KEY" or not value else value[:8] + "..." + value[-4:]
    return f"{label} 已更新 → {masked}"


def masked(value: str, key: str) -> str:
    """Mask API keys for display."""
    if key.endswith("_API_KEY") and value:
        return value[:8] + "***" + value[-4:] if len(value) > 12 else "***"
    return value or "(未设置)"


# Auto-load on import
load_dotenv()
