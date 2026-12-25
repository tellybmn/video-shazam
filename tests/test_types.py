"""Tests for shared pipeline data types and exceptions."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from video_shazam.types import (
    AudioClip,
    Candidate,
    DownloadError,
    Result,
    Transcript,
    TranscriptionError,
)


def _make_candidate(
    *,
    title_id: str = "tt0111161",
    title: str = "The Shawshank Redemption",
    season: int | None = None,
    episode: int | None = None,
    timestamp_s: float = 120.5,
    score: float = 0.85,
    engine: str = "dialogue",
) -> Candidate:
    return Candidate(
        title_id=title_id,
        title=title,
        season=season,
        episode=episode,
        timestamp_s=timestamp_s,
        score=score,
        engine=engine,  # type: ignore[arg-type]
    )


def test_audio_clip_fields_frozen_and_hides_source_url_in_repr(tmp_path: Path) -> None:
    clip_url = "https://www.tiktok.com/@user/video/1234567890"
    clip_path = tmp_path / "clip.wav"
    clip = AudioClip(path=clip_path, duration_s=15.0, source_url=clip_url)

    assert clip.path == clip_path
    assert clip.duration_s == 15.0
    assert clip.source_url == clip_url
    assert clip_url not in repr(clip)
    assert "source_url" not in repr(clip)

    with pytest.raises(FrozenInstanceError):
        clip.duration_s = 20.0  # type: ignore[misc]


def test_audio_clip_allows_none_source_url(tmp_path: Path) -> None:
    clip_path = tmp_path / "local.wav"
    clip = AudioClip(path=clip_path, duration_s=8.5, source_url=None)
    assert clip.source_url is None


def test_transcript_fields_frozen_and_hides_dialogue_in_repr() -> None:
    segments = ((0.0, 2.5, "made-up line one"), (2.5, 5.0, "made-up line two"))
    transcript = Transcript(
        text="made-up line one made-up line two", segments=segments, language="en"
    )

    assert transcript.text == "made-up line one made-up line two"
    assert transcript.segments == segments
    assert isinstance(transcript.segments, tuple)
    assert transcript.language == "en"

    rendered = repr(transcript)
    assert "made-up line one" not in rendered
    assert "made-up line two" not in rendered
    assert "text" not in rendered
    assert "segments" not in rendered
    assert "language='en'" in rendered

    with pytest.raises(FrozenInstanceError):
        transcript.language = "es"  # type: ignore[misc]


def test_candidate_movie_has_empty_season_and_episode() -> None:
    candidate = _make_candidate(season=None, episode=None)
    assert candidate.season is None
    assert candidate.episode is None

    with pytest.raises(FrozenInstanceError):
        candidate.score = 0.5  # type: ignore[misc]


def test_candidate_episode_with_season_and_episode() -> None:
    candidate = _make_candidate(
        title_id="tt1632701",
        title="Suits",
        season=1,
        episode=1,
        engine="fingerprint",
    )
    assert candidate.season == 1
    assert candidate.episode == 1
    assert candidate.engine == "fingerprint"


@pytest.mark.parametrize("score", [0.0, 1.0])
def test_candidate_accepts_score_edges(score: float) -> None:
    candidate = _make_candidate(score=score)
    assert candidate.score == score


@pytest.mark.parametrize("score", [-0.01, 1.01, float("nan"), float("inf"), float("-inf")])
def test_candidate_rejects_invalid_score(score: float) -> None:
    with pytest.raises(ValueError, match="score"):
        _make_candidate(score=score)


def test_candidate_rejects_unknown_engine() -> None:
    with pytest.raises(ValueError, match="engine"):
        _make_candidate(engine="audio")


@pytest.mark.parametrize(
    ("season", "episode"),
    [(1, None), (None, 1)],
)
def test_candidate_rejects_half_set_season_or_episode(
    season: int | None, episode: int | None
) -> None:
    with pytest.raises(ValueError, match="season"):
        _make_candidate(season=season, episode=episode)


def test_result_found_not_sure_and_frozen() -> None:
    c1 = _make_candidate(title_id="ep1", title="Suits", season=1, episode=1, score=0.88)
    c2 = _make_candidate(title_id="ep2", title="Suits", season=1, episode=2, score=0.86)

    found = Result(status="found", top=(c1, c2), reason="")
    not_sure = Result(status="not_sure", top=(c1, c2), reason="")

    assert found.status == "found"
    assert found.top == (c1, c2)
    assert isinstance(found.top, tuple)
    assert found.reason == ""
    assert not_sure.status == "not_sure"

    with pytest.raises(FrozenInstanceError):
        found.status = "not_found"  # type: ignore[misc]


def test_result_allows_up_to_three_candidates() -> None:
    candidates = tuple(_make_candidate(title_id=f"tt000{i}") for i in range(3))
    result = Result(status="not_sure", top=candidates, reason="")
    assert len(result.top) == 3


def test_result_not_found_with_reason() -> None:
    result = Result(status="not_found", top=(), reason="not enough talking")
    assert result.status == "not_found"
    assert result.top == ()
    assert result.reason == "not enough talking"

    candidate = _make_candidate(score=0.4)
    with_candidate = Result(status="not_found", top=(candidate,), reason="score too low")
    assert with_candidate.top == (candidate,)


@pytest.mark.parametrize("status", ["found", "not_sure"])
def test_result_rejects_empty_top_for_found_or_not_sure(status: str) -> None:
    with pytest.raises(ValueError, match="top"):
        Result(status=status, top=(), reason="")  # type: ignore[arg-type]


def test_result_rejects_unknown_status() -> None:
    with pytest.raises(ValueError, match="status"):
        Result(status="maybe", top=(), reason="")  # type: ignore[arg-type]


def test_result_rejects_more_than_three_in_top() -> None:
    candidates = tuple(_make_candidate(title_id=f"tt000{i}") for i in range(4))
    with pytest.raises(ValueError, match="top"):
        Result(status="not_sure", top=candidates, reason="")


@pytest.mark.parametrize("reason", ["", "   "])
def test_result_rejects_not_found_with_empty_reason(reason: str) -> None:
    with pytest.raises(ValueError, match="reason"):
        Result(status="not_found", top=(), reason=reason)


def test_errors_are_exceptions_with_docstrings() -> None:
    assert issubclass(DownloadError, Exception)
    assert issubclass(TranscriptionError, Exception)
    assert DownloadError.__doc__
    assert TranscriptionError.__doc__
