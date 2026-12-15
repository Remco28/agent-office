"""Offline tests for `agent-media video` (default gemini-omni-1.2-flash + legacy Veo 3.1)."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from test_helpers import FakeHTTPResponse, b64, isolated_env, make_png_file, run_cli


class TestVideoGoogle(unittest.TestCase):
    def test_omni_default_generate_poll_and_extend_from_meta(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            ref = make_png_file(env["work"] / "char.png", 64, 64)
            out1 = env["work"] / "omni1.mp4"
            out2 = env["work"] / "omni2.mp4"

            # Dry-run defaults to gemini-omni-1.2-flash on v1beta/interactions
            rc, stdout, stderr = run_cli([
                "video", "generate",
                "--prompt", "Sunlit fencing salle dolly shot",
                "--image", str(ref),
                "--resolution", "360p",
                "--duration", "4",
                "--out", str(out1),
                "--dry-run", "--json",
            ])
            self.assertEqual(rc, 0, stderr)
            dry = json.loads(stdout)
            self.assertEqual(dry["resolved"]["model"], "gemini-omni-1.2-flash")
            self.assertTrue(dry["resolved"]["endpoint"].endswith("/v1beta/interactions"))
            rf = dry["payloads"][0]["response_format"]
            self.assertEqual(rf["type"], "video")
            self.assertEqual(rf["duration"], "4s")
            self.assertEqual(rf["resolution"], "360p")
            self.assertAlmostEqual(dry["cost_estimate"]["total_usd_est"], 0.0928)

            # Live with async interaction polling -> inline video blob
            fake_mp4_1 = b"\x00\x00\x00\x18ftypmp42OMNI1"
            fake_mp4_2 = b"\x00\x00\x00\x18ftypmp42OMNI2"
            responses = iter([
                FakeHTTPResponse({"id": "int_vid_1", "status": "in_progress"}),
                FakeHTTPResponse({
                    "id": "int_vid_1",
                    "status": "completed",
                    "outputs": [{"type": "video", "mime_type": "video/mp4", "data": b64(fake_mp4_1)}],
                }),
            ])
            with mock.patch("urllib.request.urlopen", side_effect=lambda req, timeout=None: next(responses)):
                rc1, _, stderr1 = run_cli([
                    "video", "generate",
                    "--prompt", "Sunlit salle",
                    "--aspect", "9:16",
                    "--resolution", "720p",
                    "--duration", "5",
                    "--poll-interval", "0",
                    "--out", str(out1),
                ])
            self.assertEqual(rc1, 0, stderr1)
            self.assertEqual(out1.read_bytes(), fake_mp4_1)
            meta1_path = out1.with_suffix(".meta.json")
            meta1 = json.loads(meta1_path.read_text(encoding="utf-8"))
            self.assertEqual(meta1["interaction_id"], "int_vid_1")
            self.assertEqual(meta1["polls"], 1)

            # Extend via --from-meta automatically sends previous_interaction_id + matching aspect/res
            captured = {}

            def fake_ext(req, timeout=None):
                captured["payload"] = json.loads(req.data.decode("utf-8"))
                return FakeHTTPResponse({
                    "id": "int_vid_2",
                    "status": "completed",
                    "outputs": [{"type": "video", "mime_type": "video/mp4", "data": b64(fake_mp4_2)}],
                })

            with mock.patch("urllib.request.urlopen", side_effect=fake_ext):
                rc2, _, stderr2 = run_cli([
                    "video", "extend",
                    "--from-meta", str(meta1_path),
                    "--prompt", "Continue camera push-in",
                    "--duration", "6",
                    "--out", str(out2),
                ])
            self.assertEqual(rc2, 0, stderr2)
            self.assertEqual(out2.read_bytes(), fake_mp4_2)
            self.assertEqual(captured["payload"]["previous_interaction_id"], "int_vid_1")
            self.assertEqual(captured["payload"]["response_format"]["aspect_ratio"], "9:16")
            self.assertEqual(captured["payload"]["response_format"]["duration"], "6s")

    def test_legacy_veo_generate_constraints_poll_extend_and_timeout(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            ref = make_png_file(env["work"] / "char.png", 64, 64)
            out1 = env["work"] / "veo1.mp4"
            out2 = env["work"] / "veo2.mp4"

            # Veo requires --duration 8 with --ref
            rc_bad, _, err_bad = run_cli([
                "video", "generate", "--model", "veo-3.1-fast-generate-001",
                "--prompt", "hero", "--ref", str(ref),
                "--duration", "4", "--out", str(out1), "--dry-run",
            ])
            self.assertEqual(rc_bad, 2)
            self.assertIn("--duration 8", err_bad)

            # Valid Veo predictLongRunning + multi-poll + download + extend
            fake_mp4_1 = b"\x00\x00\x00\x18ftypmp42VEO1"
            fake_mp4_2 = b"\x00\x00\x00\x18ftypmp42VEO2"
            uri1 = "https://generativelanguage.googleapis.com/v1beta/files/veo1:download?alt=media"
            uri2 = "https://generativelanguage.googleapis.com/v1beta/files/veo2:download?alt=media"

            responses = iter([
                FakeHTTPResponse({"name": "models/veo-3.1-generate-001/operations/op1", "done": False}),
                FakeHTTPResponse({
                    "name": "models/veo-3.1-generate-001/operations/op1",
                    "done": True,
                    "response": {"generateVideoResponse": {"generatedSamples": [{"video": {"uri": uri1}}]}},
                }),
                FakeHTTPResponse(fake_mp4_1),
            ])
            with mock.patch("urllib.request.urlopen", side_effect=lambda req, timeout=None: next(responses)):
                rc, _, stderr = run_cli([
                    "video", "generate", "--model", "veo-3.1-generate-001",
                    "--prompt", "Dolly shot", "--aspect", "9:16", "--resolution", "1080p",
                    "--duration", "4", "--poll-interval", "0", "--out", str(out1),
                ])
            self.assertEqual(rc, 0, stderr)
            self.assertEqual(out1.read_bytes(), fake_mp4_1)
            meta1_path = out1.with_suffix(".meta.json")

            ext_captured = {}
            ext_resps = iter([
                FakeHTTPResponse({
                    "name": "models/veo-3.1-generate-001/operations/op2",
                    "done": True,
                    "response": {"generateVideoResponse": {"generatedSamples": [{"video": {"uri": uri2}}]}},
                }),
                FakeHTTPResponse(fake_mp4_2),
            ])

            def fake_ext_open(req, timeout=None):
                if req.get_method() == "POST":
                    ext_captured["payload"] = json.loads(req.data.decode("utf-8"))
                return next(ext_resps)

            with mock.patch("urllib.request.urlopen", side_effect=fake_ext_open):
                rc2, _, stderr2 = run_cli([
                    "video", "extend", "--model", "veo-3.1-generate-001",
                    "--from-meta", str(meta1_path),
                    "--prompt", "Continue", "--poll-interval", "0", "--out", str(out2),
                ])
            self.assertEqual(rc2, 0, stderr2)
            self.assertEqual(ext_captured["payload"]["instances"][0]["video"]["uri"], uri1)
            self.assertEqual(ext_captured["payload"]["parameters"]["aspectRatio"], "9:16")

            # Timeout reporting
            clock = iter([0.0, 0.0, 2.0, 2.0])
            with mock.patch("time.monotonic", side_effect=lambda: next(clock, 999.0)), \
                 mock.patch(
                     "urllib.request.urlopen",
                     return_value=FakeHTTPResponse({"name": "models/veo-3.1-generate-001/operations/op_slow", "done": False}),
                 ):
                rc_to, _, err_to = run_cli([
                    "video", "generate", "--model", "veo-3.1-generate-001",
                    "--prompt", "Slow", "--duration", "4", "--poll-interval", "0", "--max-wait", "1",
                    "--out", str(env["work"] / "timeout.mp4"),
                ])
            self.assertEqual(rc_to, 1)
            self.assertIn("op_slow", err_to)


if __name__ == "__main__":
    unittest.main()
