"""Shared data types and pipeline exceptions for Video Shazam."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

_VALID_ENGINES = ("dialogue", "fingerprint")
_VALID_STATUSES = ("found", "not_sure", "not_found")


class DownloadError(Exception):
    """Raised when downloading or decoding a clip's audio fails."""


class TranscriptionError(Exception):
    """Raised when transcribing an audio clip fails."""


@dataclass(frozen=True)
class AudioClip:
    """A downloaded or local 16 kHz mono WAV clip."""

    path: Path
    duration_s: float
    # Keep clip links out of repr so they never leak into logs.
    source_url: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Transcript:
    """Speech-to-text output with timestamped segments."""

    # Keep transcript text and segments out of repr so dialogue never leaks into logs.
    text: str = field(repr=False)
    segments: tuple[tuple[float, float, str], ...] = field(repr=False)
    language: str


@dataclass(frozen=True)
class Candidate:
    """A single matched movie or TV episode hit."""

    title_id: str
    title: str
    season: int | None
    episode: int | None
    timestamp_s: float
    score: float
    engine: Literal["dialogue", "fingerprint"]

    def __post_init__(self) -> None:
        if math.isnan(self.score) or not (0.0 <= self.score <= 1.0):
            raise ValueError(f"score must be between 0 and 1, got {self.score!r}")
        if self.engine not in _VALID_ENGINES:
            raise ValueError(f"unknown engine: {self.engine!r}")
        if (self.season is None) != (self.episode is None):
            raise ValueError("season and episode must both be set or both be None")


@dataclass(frozen=True)
class Result:
    """Final identification outcome with up to three top candidates."""

    status: Literal["found", "not_sure", "not_found"]
    top: tuple[Candidate, ...]
    reason: str = ""

    def __post_init__(self) -> None:
        if self.status not in _VALID_STATUSES:
            raise ValueError(f"unknown status: {self.status!r}")
        if len(self.top) > 3:
            raise ValueError(f"top can hold at most 3 candidates, got {len(self.top)}")
        if self.status in ("found", "not_sure") and not self.top:
            raise ValueError(f"top must be non-empty when status is {self.status!r}")
        if self.status == "not_found" and not self.reason.strip():
            raise ValueError("reason must be non-empty when status is 'not_found'")
