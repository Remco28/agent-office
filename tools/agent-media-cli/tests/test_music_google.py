"""Offline tests for `agent-media music` (Lyria 4 / Lyria 3.5)."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from test_helpers import FakeHTTPResponse, b64, isolated_env, make_png_file, run_cli


class TestMusicGoogle(unittest.TestCase):
    def test_music_dry_run_default_lyria4_and_explicit_lyria35(self):
        with isolated_env() as env:
            out_wav = env["work"] / "score.wav"
            audio_ref = env["work"] / "riff.wav"
            audio_ref.write_bytes(b"RIFF0000WAVEfmt ")
            img_ref = make_png_file(env["work"] / "mood.png", 32, 32)

            # lyria-4 rejects --ref-image (directs to --ref-audio or lyria-3.5)
            rc_img, _, err_img = run_cli([
                "music", "generate", "--prompt", "Ambient", "--ref-image", str(img_ref),
                "--out", str(out_wav), "--dry-run",
            ])
            self.assertEqual(rc_img, 2)
            self.assertIn("lyria-3.5", err_img)

            # lyria-4 accepts --ref-audio + --instrumental
            rc, stdout, stderr = run_cli([
                "music", "generate",
                "--prompt", "Cinematic solo cello underscore, 74 BPM",
                "--instrumental",
                "--ref-audio", str(audio_ref),
                "--out", str(out_wav),
                "--dry-run", "--json",
            ])
            self.assertEqual(rc, 0, stderr)
            dry = json.loads(stdout)
            self.assertEqual(dry["resolved"]["model"], "lyria-4")
            self.assertEqual(dry["payloads"][0]["response_format"]["mime_type"], "audio/wav")
            self.assertIsInstance(dry["payloads"][0]["input"], list)
            self.assertIn("Instrumental only", dry["payloads"][0]["input"][-1]["text"])

            # Explicit lyria-3.5 with --ref-image and verified audio/mp3 mime type
            out_mp3 = env["work"] / "folk.mp3"
            rc2, stdout2, stderr2 = run_cli([
                "music", "generate", "--model", "lyria-3.5",
                "--ref-image", str(img_ref),
                "--prompt", "Warm acoustic ballad",
                "--out", str(out_mp3),
                "--dry-run", "--json",
            ])
            self.assertEqual(rc2, 0, stderr2)
            dry2 = json.loads(stdout2)
            self.assertEqual(dry2["resolved"]["model"], "lyria-3.5")
            self.assertEqual(dry2["payloads"][0]["response_format"]["mime_type"], "audio/mp3")
            self.assertAlmostEqual(dry2["cost_estimate"]["total_usd_est"], 0.08)

    def test_music_live_extracts_audio_and_song_plan_from_steps_shape(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            out_mp3 = env["work"] / "anthem.mp3"
            fake_mp3 = b"ID3FAKE_MP3_STREAM_BYTES_0123456789"
            song_plan_obj = {
                "bpm": 118,
                "key": "A minor",
                "sections": [
                    {"name": "intro", "start_s": 0, "end_s": 12},
                    {"name": "chorus", "start_s": 12, "end_s": 36},
                ],
            }
            fake_resp = {
                "id": "int_music_42",
                "steps": [{
                    "song_plan": song_plan_obj,
                    "content": [
                        {"type": "audio", "mime_type": "audio/mpeg", "data": b64(fake_mp3)},
                        {"type": "text", "text": "[Chorus] Coding late into the night"},
                    ],
                }],
            }
            with mock.patch("urllib.request.urlopen", return_value=FakeHTTPResponse(fake_resp)):
                rc, stdout, stderr = run_cli([
                    "music", "generate",
                    "--prompt", "Upbeat indie-synth coding anthem",
                    "--out", str(out_mp3),
                    "--json",
                ])
            self.assertEqual(rc, 0, stderr)
            self.assertEqual(out_mp3.read_bytes(), fake_mp3)
            sp_path = env["work"] / "anthem.song_plan.json"
            self.assertTrue(sp_path.is_file())
            self.assertEqual(json.loads(sp_path.read_text(encoding="utf-8"))["bpm"], 118)
            meta = json.loads(out_mp3.with_suffix(".meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["resolved"]["model"], "lyria-4")
            self.assertEqual(meta["interaction_id"], "int_music_42")
            self.assertTrue(meta["has_song_plan"])

    def test_music_rejects_mismatched_extension(self):
        with isolated_env() as env:
            rc, _, err = run_cli([
                "music", "generate", "--prompt", "test", "--format", "wav",
                "--out", str(env["work"] / "mismatch.mp3"), "--dry-run",
            ])
            self.assertEqual(rc, 2)
            self.assertIn("conflicts", err)


if __name__ == "__main__":
    unittest.main()
