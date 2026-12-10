"""Application configuration loaded from environment variables / .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ConfigError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


def _int_env(name: str, default: int) -> int:
    """Read an integer environment variable, raising ConfigError if it isn't a whole number."""
    raw = os.getenv(name, str(default)).strip()
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"Environment variable {name} must be an integer, got {raw!r}") from exc


def _float_env(name: str, default: float) -> float:
    """Read a numeric environment variable, raising ConfigError if it isn't a number."""
    raw = os.getenv(name, str(default)).strip()
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"Environment variable {name} must be a number, got {raw!r}") from exc


@dataclass(frozen=True)
class Settings:
    """All configuration for one run, read from .env (see .env.example for what each value means)."""

    google_api_key: str
    model_name: str
    temperature: float
    max_workers: int
    max_retries: int
    max_input_chars: int
    company_name: str
    data_dir: Path
    output_dir: Path
    log_dir: Path
    log_level: str


def load_settings(data_dir: str | None = None, output_dir: str | None = None,
                  max_workers: int | None = None) -> Settings:
    """Load settings from the environment. CLI arguments override .env values."""
    load_dotenv(PROJECT_ROOT / ".env")

    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key or api_key.startswith("your-"):
        raise ConfigError(
            "GOOGLE_API_KEY is not set. Copy .env.example to .env and add your free "
            "Gemini API key from https://aistudio.google.com/apikey"
        )

    # Defaults are tuned for the Gemini free tier (15 requests/min, 3 requests per document):
    # one worker, and enough retries that the backoff outlasts the one-minute window.
    workers = max_workers if max_workers is not None else _int_env("MAX_WORKERS", 1)
    if workers < 1:
        raise ConfigError("MAX_WORKERS must be at least 1")

    def _path(value: str | None, env_name: str, default: str) -> Path:
        path = Path(value or os.getenv(env_name, default))
        return path if path.is_absolute() else PROJECT_ROOT / path

    return Settings(
        google_api_key=api_key,
        model_name=os.getenv("MODEL_NAME", "gemini-3.5-flash-lite").strip(),
        temperature=_float_env("TEMPERATURE", 0.2),
        max_workers=workers,
        max_retries=_int_env("MAX_RETRIES", 5),
        max_input_chars=_int_env("MAX_INPUT_CHARS", 20000),
        company_name=os.getenv("COMPANY_NAME", "BrightHome Electronics").strip(),
        data_dir=_path(data_dir, "DATA_DIR", "data"),
        output_dir=_path(output_dir, "OUTPUT_DIR", "output"),
        log_dir=_path(None, "LOG_DIR", "logs"),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
    )
