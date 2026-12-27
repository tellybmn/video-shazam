"""Tests for the build-step skill's context-check.sh, with made-up transcripts."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / ".claude/skills/build-step/context-check.sh"


def usage(size: int) -> dict[str, object]:
    return {
        "input_tokens": 10,
        "cache_creation_input_tokens": 990,
        "cache_read_input_tokens": size - 1000,
        "output_tokens": 0,
        "cache_creation": {"ephemeral_5m_input_tokens": 990, "ephemeral_1h_input_tokens": 0},
    }


def reply(size: int, **more: object) -> dict[str, object]:
    message = {"model": "claude-opus", "usage": {**usage(size), **more}}
    return {"type": "assistant", "message": message}


COMPACTED = {"type": "system", "subtype": "compact_boundary"}


@unittest.skipUnless(shutil.which("sh"), "needs sh")
class ContextCheck(unittest.TestCase):
    def check(self, *lines: dict[str, object], event: str = "PostToolBatch", **more: str) -> str:
        with tempfile.TemporaryDirectory() as folder:
            transcript = Path(folder, "t.jsonl")
            start = {"type": "user", "message": ".claude/skills/build-step/SKILL.md"}
            rows = [start if more.get("prompt") is None else {}, *lines]
            text = "".join(
                json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n" for row in rows
            )
            transcript.write_text(text, encoding="utf-8", errors="surrogateescape")
            hook = {"hook_event_name": event, "transcript_path": transcript.as_posix(), **more}
            done = subprocess.run(  # noqa: S603
                ["sh", str(SCRIPT)],  # noqa: S607
                input=json.dumps(hook),
                capture_output=True,
                text=True,
                check=True,
                env={**os.environ, "BUILD_STEP_HANDOFF_TOKENS": "200000"},
            )
        return done.stdout and json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]

    def test_quiet_under_the_limit(self) -> None:
        self.assertEqual(self.check(reply(40000), reply(150000)), "")

    def test_shows_the_size_on_a_message(self) -> None:
        self.assertIn("40000 tokens now", self.check(reply(40000), event="UserPromptSubmit"))

    def test_hands_off_past_the_limit(self) -> None:
        said = self.check(reply(40000), reply(201000))
        self.assertIn("holds 201000 tokens", said)
        self.assertIn("follow Hand off to a new session", said)

    def test_one_long_step_still_hands_off(self) -> None:
        # The check says nothing under the limit, so this is the first size the session sees.
        self.assertIn("follow Hand off", self.check(reply(60000), reply(260000)))

    def test_does_not_hand_off_a_session_that_started_full(self) -> None:
        for first in (150000, 230000, 438000):
            with self.subTest(first):
                said = self.check(reply(first), reply(max(first, 210000)))
                self.assertIn("don't hand off", said)
                self.assertIn(f"already held {first}", said)

    def test_counts_only_the_last_call(self) -> None:
        calls = [
            {"type": "message", **usage(110000)},
            {"type": "advisor_message", **usage(99000)},
            {"type": "message", **usage(112000)},
        ]
        self.assertEqual(self.check(reply(40000), reply(222000, iterations=calls)), "")
        calls[-1] = {"type": "message", **usage(205000)}
        said = self.check(reply(40000), reply(415000, iterations=calls))
        self.assertIn("holds 205000 tokens", said)

    def test_starts_over_after_a_compaction(self) -> None:
        self.assertEqual(self.check(reply(40000), reply(250000), COMPACTED), "")

    def test_reads_past_a_broken_character(self) -> None:
        # "\udcff" is written as one stray byte, like a character cut in half.
        said = self.check(reply(40000), reply(201000, text="\udcff"))
        self.assertIn("holds 201000 tokens", said)

    def test_leaves_other_sessions_and_helpers_alone(self) -> None:
        self.assertEqual(self.check(reply(250000), prompt="fix a typo"), "")
        self.assertEqual(self.check(reply(250000), agent_id="a1"), "")


if __name__ == "__main__":
    unittest.main()
