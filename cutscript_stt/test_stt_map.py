"""Tests for the shipped STT → editor-words mapper.

These call map_stt_response / transcribe_file directly — not a reimplementation.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stt_map import map_stt_response  # shipped mapper
from transcribe_litellm import transcribe_file  # shipped LiteLLM entry

NAMED_VIDEO = Path("/Users/vas/Downloads/GMT20260808-052109_Recording_2474x1546.mp4")


class MapSttResponseTests(unittest.TestCase):
    def test_words_array_becomes_timed_editor_words(self):
        payload = {
            "text": "The balance is $167,983.15.",
            "language": "en",
            "duration": 3.45,
            "words": [
                {"text": "The", "start": 0.24, "end": 0.48},
                {"text": "balance", "start": 0.48, "end": 0.96},
                {"text": "is", "start": 0.96, "end": 1.12},
                {"text": "$167,983.15.", "start": 1.12, "end": 3.20},
            ],
        }
        out = map_stt_response(payload)
        self.assertEqual(out["provider"], "grok-stt")
        self.assertEqual(out["language"], "en")
        self.assertEqual(len(out["words"]), 4)
        self.assertEqual(out["words"][0]["word"], "The")
        self.assertEqual(out["words"][-1]["word"], "$167,983.15.")
        for word in out["words"]:
            self.assertLess(word["start"], word["end"], msg=word)
            self.assertTrue(word["word"])
        self.assertGreaterEqual(len(out["segments"]), 1)
        self.assertEqual(out["segments"][0]["words"][0]["word"], "The")

    def test_without_words_does_not_invent_timings(self):
        payload = {"text": "hello world", "language": "en", "duration": 2.0}
        out = map_stt_response(payload)
        self.assertEqual(out["words"], [])
        self.assertEqual(len(out["segments"]), 1)
        self.assertEqual(out["segments"][0]["words"], [])
        self.assertEqual(out["segments"][0]["text"], "hello world")

    def test_diarized_speaker_preserved(self):
        payload = {
            "text": "Hi there",
            "words": [
                {"text": "Hi", "start": 0.0, "end": 0.3, "speaker": 0},
                {"word": "there", "start": 0.3, "end": 0.7, "speaker": 1},
            ],
        }
        out = map_stt_response(payload)
        self.assertEqual(out["words"][0]["speaker"], "0")
        self.assertEqual(out["words"][1]["speaker"], "1")
        self.assertEqual(out["words"][1]["word"], "there")
        for word in out["words"]:
            self.assertLess(word["start"], word["end"])

    def test_equal_times_are_nudged_so_start_lt_end(self):
        payload = {"words": [{"text": "ok", "start": 1.5, "end": 1.5}]}
        out = map_stt_response(payload)
        self.assertEqual(len(out["words"]), 1)
        self.assertLess(out["words"][0]["start"], out["words"][0]["end"])
        self.assertEqual(out["words"][0]["word"], "ok")

    def test_offset_is_applied_to_all_times(self):
        payload = {
            "text": "Hi",
            "words": [{"text": "Hi", "start": 0.1, "end": 0.4}],
        }
        out = map_stt_response(payload, offset=45.0)
        self.assertAlmostEqual(out["words"][0]["start"], 45.1)
        self.assertAlmostEqual(out["words"][0]["end"], 45.4)
        self.assertAlmostEqual(out["segments"][0]["start"], 45.1)


class NamedVideoTranscribeTests(unittest.TestCase):
    """Drive the shipped LiteLLM entry on a real chunk of the named Zoom file."""

    def test_named_video_chunk_returns_timed_words(self):
        if not NAMED_VIDEO.is_file():
            self.fail(f"named video missing: {NAMED_VIDEO}")
        key_set = any(
            os.environ.get(n)
            for n in ("LITELLM_API_KEY", "LINTWARE_API_KEY", "CUTSCRIPT_STT_KEY")
        )
        secret = ROOT / ".secrets" / "litellm_key"
        if not key_set and not secret.is_file():
            self.skipTest("no LiteLLM key in env or cutscript_stt/.secrets/litellm_key")

        with tempfile.TemporaryDirectory(prefix="cutscript-named-") as tmp:
            clip = Path(tmp) / "named-chunk.mp4"
            # 20s A/V slice of the named Zoom recording — same file, not a substitute clip.
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    "30",
                    "-t",
                    "20",
                    "-i",
                    str(NAMED_VIDEO),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-c:a",
                    "aac",
                    "-movflags",
                    "+faststart",
                    str(clip),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr[-600:])
            result = transcribe_file(clip, language="en", max_single_seconds=30)
            self.assertEqual(result["provider"], "grok-stt")
            self.assertGreaterEqual(len(result["words"]), 1, msg=json.dumps(result)[:800])
            for word in result["words"]:
                self.assertTrue(word["word"])
                self.assertLess(word["start"], word["end"], msg=word)


if __name__ == "__main__":
    unittest.main()
