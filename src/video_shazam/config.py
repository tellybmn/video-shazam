"""Load and validate application settings from .env and environment variables."""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

VALID_WHISPER_DEVICES: frozenset[str] = frozenset({"auto", "cpu", "cuda"})

_OPENSUBTITLES_PLACEHOLDERS: tuple[tuple[str, str, str], ...] = (
    ("OPENSUBTITLES_API_KEY", "opensubtitles_api_key", "your-api-key"),
    ("OPENSUBTITLES_USERNAME", "opensubtitles_username", "your-username"),
    ("OPENSUBTITLES_PASSWORD", "opensubtitles_password", "your-password"),
)


class SettingsError(ValueError):
    """Raised when configuration is invalid or a required setting is missing."""


@dataclass(frozen=True)
class Settings:
    """Validated settings for Whisper transcription and OpenSubtitles access."""

    whisper_model: str = "large-v3-turbo"
    whisper_device: str = "auto"
    opensubtitles_api_key: str | None = field(default=None, repr=False)
    opensubtitles_username: str | None = field(default=None, repr=False)
    opensubtitles_password: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        model = self.whisper_model.strip()
        device = self.whisper_device.strip()
        if not model:
            raise SettingsError("WHISPER_MODEL must not be empty.")
        if device not in VALID_WHISPER_DEVICES:
            raise SettingsError("WHISPER_DEVICE must be one of: auto, cpu, cuda.")
        object.__setattr__(self, "whisper_model", model)
        object.__setattr__(self, "whisper_device", device)

    def require_opensubtitles(self) -> None:
        """Raise SettingsError if any OpenSubtitles setting is missing or a placeholder."""
        missing: list[str] = []
        for env_name, attr_name, placeholder in _OPENSUBTITLES_PLACEHOLDERS:
            value: str | None = getattr(self, attr_name)
            if value is None or not value.strip() or value.strip() == placeholder:
                missing.append(env_name)
        if missing:
            names = ", ".join(missing)
            raise SettingsError(
                f"Missing OpenSubtitles settings: {names}. "
                "Copy .env.example to .env and fill them in."
            )


def _strip_matching_quotes(value: str, line_number: int) -> str:
    if value.startswith(('"', "'")):
        if len(value) < 2 or value[-1] != value[0]:
            raise SettingsError(f"Invalid syntax in settings file on line {line_number}.")
        return value[1:-1]
    return value


def _parse_env_line(line: str, line_number: int) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#"):
        return None
    if "=" not in stripped:
        raise SettingsError(f"Invalid syntax in settings file on line {line_number}.")

    raw_key, raw_value = stripped.split("=", 1)
    key = raw_key.strip()
    if not key.isidentifier():
        raise SettingsError(f"Invalid setting name in settings file on line {line_number}.")

    value = _strip_matching_quotes(raw_value.strip(), line_number)
    return key, value


def _parse_env_file(env_file: Path) -> dict[str, str]:
    try:
        content = env_file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise SettingsError("Settings file must be saved as UTF-8.") from None
    except OSError:
        raise SettingsError("Could not read settings file.") from None

    values: dict[str, str] = {}
    for line_number, line in enumerate(content.split("\n"), start=1):
        parsed = _parse_env_line(line, line_number)
        if parsed is not None:
            key, value = parsed
            values[key] = value
    return values


def _pick_optional(
    key: str, environ: Mapping[str, str], file_values: Mapping[str, str]
) -> str | None:
    if key in environ:
        raw = environ[key]
    elif key in file_values:
        raw = file_values[key]
    else:
        return None
    return raw if raw else None


def load_settings(
    env_file: Path = Path(".env"),
    environ: Mapping[str, str] | None = None,
) -> Settings:
    """Load settings from env_file if present, letting environment variables override."""
    env = os.environ if environ is None else environ
    file_values = _parse_env_file(env_file) if env_file.exists() else {}

    def pick_str(key: str, default: str) -> str:
        if key in env:
            return env[key]
        if key in file_values:
            return file_values[key]
        return default

    settings = Settings(
        whisper_model=pick_str("WHISPER_MODEL", "large-v3-turbo"),
        whisper_device=pick_str("WHISPER_DEVICE", "auto"),
        opensubtitles_api_key=_pick_optional("OPENSUBTITLES_API_KEY", env, file_values),
        opensubtitles_username=_pick_optional("OPENSUBTITLES_USERNAME", env, file_values),
        opensubtitles_password=_pick_optional("OPENSUBTITLES_PASSWORD", env, file_values),
    )
    logger.debug("Settings loaded.")
    return settings
