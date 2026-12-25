"""Unit tests for video_shazam.config."""

from __future__ import annotations

import os
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from video_shazam.config import Settings, SettingsError, load_settings


def test_defaults_when_file_missing_and_empty_environ(tmp_path: Path) -> None:
    settings = load_settings(env_file=tmp_path / "missing.env", environ={})

    assert settings.whisper_model == "large-v3-turbo"
    assert settings.whisper_device == "auto"
    assert settings.opensubtitles_api_key is None
    assert settings.opensubtitles_username is None
    assert settings.opensubtitles_password is None


def test_defaults_match_env_example(tmp_path: Path) -> None:
    example_path = Path(__file__).resolve().parent.parent / ".env.example"
    example_values: dict[str, str] = {}
    for line in example_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, value = stripped.split("=", 1)
        example_values[key.strip()] = value.strip()

    settings = load_settings(env_file=tmp_path / "missing.env", environ={})

    assert settings.whisper_model == example_values["WHISPER_MODEL"]
    assert settings.whisper_device == example_values["WHISPER_DEVICE"]


def test_settings_is_frozen(tmp_path: Path) -> None:
    settings = load_settings(env_file=tmp_path / "missing.env", environ={})

    with pytest.raises(FrozenInstanceError):
        settings.whisper_model = "small"  # type: ignore[misc]


def test_reads_all_settings_from_env_file(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "WHISPER_MODEL=small",
                "WHISPER_DEVICE=cuda",
                "OPENSUBTITLES_API_KEY=fake-key-123",
                "OPENSUBTITLES_USERNAME=fake-user",
                "OPENSUBTITLES_PASSWORD=fake-pass",
            ]
        ),
        encoding="utf-8",
    )

    settings = load_settings(env_file=env_file, environ={})

    assert settings.whisper_model == "small"
    assert settings.whisper_device == "cuda"
    assert settings.opensubtitles_api_key == "fake-key-123"
    assert settings.opensubtitles_username == "fake-user"
    assert settings.opensubtitles_password == "fake-pass"  # noqa: S105


def test_parses_comments_blanks_spaces_equals_and_quotes(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "",
                "# Full-line comment",
                "   # Indented comment",
                "  WHISPER_MODEL  =  medium.en  ",
                'WHISPER_DEVICE = "cpu"',
                "OPENSUBTITLES_API_KEY='a=b=c'",
                'OPENSUBTITLES_USERNAME = "user with spaces"',
                "OPENSUBTITLES_PASSWORD=pass=word=123",
                "UNRELATED_SETTING=ignored",
            ]
        ),
        encoding="utf-8",
    )

    settings = load_settings(env_file=env_file, environ={})

    assert settings.whisper_model == "medium.en"
    assert settings.whisper_device == "cpu"
    assert settings.opensubtitles_api_key == "a=b=c"
    assert settings.opensubtitles_username == "user with spaces"
    assert settings.opensubtitles_password == "pass=word=123"  # noqa: S105


@pytest.mark.parametrize(
    "bad_line",
    [
        "NOT_A_KEY_VALUE_LINE",
        "=missing_key",
        "INVALID KEY=value",
        'WHISPER_MODEL="unclosed',
        "WHISPER_MODEL='unclosed",
    ],
)
def test_invalid_line_raises_with_line_number_only(tmp_path: Path, bad_line: str) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        f"# header\nWHISPER_MODEL=small\n{bad_line}\n",
        encoding="utf-8",
    )

    with pytest.raises(SettingsError) as exc_info:
        load_settings(env_file=env_file, environ={})

    message = str(exc_info.value)
    assert "3" in message
    assert bad_line not in message


def test_environ_wins_over_env_file_and_does_not_mutate_os_environ(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "WHISPER_MODEL=small",
                "WHISPER_DEVICE=cpu",
                "OPENSUBTITLES_API_KEY=file-key",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.delenv("WHISPER_MODEL", raising=False)
    monkeypatch.delenv("OPENSUBTITLES_API_KEY", raising=False)
    before = dict(os.environ)

    custom_env = {
        "WHISPER_MODEL": "base",
        "OPENSUBTITLES_API_KEY": "env-key",
    }
    settings = load_settings(env_file=env_file, environ=custom_env)

    assert settings.whisper_model == "base"
    assert settings.whisper_device == "cpu"
    assert settings.opensubtitles_api_key == "env-key"
    assert dict(os.environ) == before


def test_uses_os_environ_by_default(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WHISPER_MODEL", "tiny")
    monkeypatch.setenv("WHISPER_DEVICE", "cuda")

    settings = load_settings(env_file=tmp_path / "missing.env")

    assert settings.whisper_model == "tiny"
    assert settings.whisper_device == "cuda"


@pytest.mark.parametrize("device", ["auto", "cpu", "cuda"])
def test_valid_whisper_devices(tmp_path: Path, device: str) -> None:
    settings = load_settings(
        env_file=tmp_path / "missing.env",
        environ={"WHISPER_DEVICE": device},
    )
    assert settings.whisper_device == device


@pytest.mark.parametrize("bad_device", ["mps", "gpu", "AUTO", ""])
def test_invalid_whisper_device_raises_without_value(
    tmp_path: Path,
    bad_device: str,
) -> None:
    with pytest.raises(SettingsError) as exc_info:
        load_settings(
            env_file=tmp_path / "missing.env",
            environ={"WHISPER_DEVICE": bad_device},
        )

    message = str(exc_info.value)
    assert "WHISPER_DEVICE" in message
    if bad_device:
        assert bad_device not in message


def test_empty_whisper_model_raises(tmp_path: Path) -> None:
    with pytest.raises(SettingsError) as exc_info:
        load_settings(
            env_file=tmp_path / "missing.env",
            environ={"WHISPER_MODEL": "   "},
        )

    assert "WHISPER_MODEL" in str(exc_info.value)


def test_secrets_omitted_from_repr(tmp_path: Path) -> None:
    secret_key = "super-secret-api-key-999"  # noqa: S105
    secret_user = "super-secret-user-999"  # noqa: S105
    secret_pass = "super-secret-pass-999"  # noqa: S105

    settings = load_settings(
        env_file=tmp_path / "missing.env",
        environ={
            "OPENSUBTITLES_API_KEY": secret_key,
            "OPENSUBTITLES_USERNAME": secret_user,
            "OPENSUBTITLES_PASSWORD": secret_pass,
        },
    )

    rendered = repr(settings)
    assert secret_key not in rendered
    assert secret_user not in rendered
    assert secret_pass not in rendered
    assert "large-v3-turbo" in rendered


def test_require_opensubtitles_succeeds_when_all_present() -> None:
    settings = Settings(
        opensubtitles_api_key="real-key",
        opensubtitles_username="real-user",
        opensubtitles_password="real-password",  # noqa: S106
    )

    settings.require_opensubtitles()


def test_require_opensubtitles_fails_for_missing_empty_or_placeholders() -> None:
    settings = Settings(
        opensubtitles_api_key=None,
        opensubtitles_username="   ",
        opensubtitles_password="your-password",  # noqa: S106
    )

    with pytest.raises(SettingsError) as exc_info:
        settings.require_opensubtitles()

    message = str(exc_info.value)
    assert "OPENSUBTITLES_API_KEY" in message
    assert "OPENSUBTITLES_USERNAME" in message
    assert "OPENSUBTITLES_PASSWORD" in message
    assert ".env.example" in message


def test_require_opensubtitles_error_never_contains_present_secrets() -> None:
    secret_key = "secret-key-do-not-leak"  # noqa: S105
    settings = Settings(
        opensubtitles_api_key=secret_key,
        opensubtitles_username="your-username",
        opensubtitles_password="",
    )

    with pytest.raises(SettingsError) as exc_info:
        settings.require_opensubtitles()

    message = str(exc_info.value)
    assert "OPENSUBTITLES_API_KEY" not in message
    assert "OPENSUBTITLES_USERNAME" in message
    assert "OPENSUBTITLES_PASSWORD" in message
    assert secret_key not in message
    assert "your-username" not in message


def test_reads_utf8_with_bom(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment on line 1\nWHISPER_MODEL=small\nWHISPER_DEVICE=cpu\n",
        encoding="utf-8-sig",
    )

    settings = load_settings(env_file=env_file, environ={})

    assert settings.whisper_model == "small"
    assert settings.whisper_device == "cpu"


def test_utf16_file_raises_utf8_guidance_without_content(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    secret_value = "secret-utf16-value"  # noqa: S105
    env_file.write_text(f"OPENSUBTITLES_API_KEY={secret_value}\n", encoding="utf-16")

    with pytest.raises(SettingsError) as exc_info:
        load_settings(env_file=env_file, environ={})

    message = str(exc_info.value)
    assert "UTF-8" in message
    assert secret_value not in message


def test_unreadable_path_raises_read_error(tmp_path: Path) -> None:
    with pytest.raises(SettingsError) as exc_info:
        load_settings(env_file=tmp_path, environ={})

    message = str(exc_info.value)
    assert "Could not read" in message
    assert "UTF-8" not in message


def test_crlf_and_unicode_line_separators_inside_value(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    content = (
        "# header\r\n"
        "WHISPER_MODEL=small\r\n"
        "WHISPER_DEVICE=cpu\r\n"
        "OPENSUBTITLES_PASSWORD=ab\u0085cd\u2028ef\r\n"
    )
    env_file.write_bytes(content.encode("utf-8"))

    settings = load_settings(env_file=env_file, environ={})

    assert settings.whisper_model == "small"
    assert settings.whisper_device == "cpu"
    assert settings.opensubtitles_password == "ab\u0085cd\u2028ef"  # noqa: S105


def test_strips_whisper_model_and_device_from_environ(tmp_path: Path) -> None:
    settings = load_settings(
        env_file=tmp_path / "missing.env",
        environ={"WHISPER_MODEL": " small ", "WHISPER_DEVICE": " cpu "},
    )

    assert settings.whisper_model == "small"
    assert settings.whisper_device == "cpu"
