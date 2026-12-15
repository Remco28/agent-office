"""Offline tests for `agent-media video` (Veo 3.1: generate, extend, async polling, timeout)."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from test_helpers import FakeHTTPResponse, isolated_env, make_png_file, run_cli


class TestVideoGoogle(unittest.TestCase):
    def test_video_generate_dry_run_and_constraints(self):
        with isolated_env() as env:
            ref = make_png_file(env["work"] / "char.png", 64, 64)
            out = env["work"] / "clip.mp4"

            # Veo 3.1 requires --duration 8 with --ref
            rc_bad, _, err_bad = run_cli([
                "video", "generate", "--prompt", "hero", "--ref", str(ref),
                "--duration", "4", "--out", str(out), "--dry-run",
            ])
            self.assertEqual(rc_bad, 2)
            self.assertIn("--duration 8", err_bad)

            # Valid dry-run with first frame + ref + fast tier
            rc, stdout, stderr = run_cli([
                "video", "generate",
                "--model", "veo-3.1-fast-generate-preview",
                "--prompt", "Slow camera push-in",
                "--image", str(ref),
                "--ref", str(ref),
                "--aspect", "16:9",
                "--resolution", "720p",
                "--duration", "8",
                "--out", str(out),
                "--dry-run", "--json",
            ])
            self.assertEqual(rc, 0, stderr)
            dry = json.loads(stdout)
            self.assertEqual(dry["resolved"]["model"], "veo-3.1-fast-generate-preview")
            self.assertIn(":predictLongRunning", dry["resolved"]["endpoint"])
            inst = dry["payloads"][0]["instances"][0]
            self.assertIn("image", inst)
            self.assertIn("referenceImages", inst)
            self.assertIn("<base64", inst["image"]["bytesBase64Encoded"])
            self.assertAlmostEqual(dry["cost_estimate"]["total_usd_est"], 1.20)

    def test_video_generate_polls_downloads_and_extends_from_meta(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            out1 = env["work"] / "part1.mp4"
            out2 = env["work"] / "part2.mp4"
            fake_mp4_1 = b"\x00\x00\x00\x18ftypmp42PART1"
            fake_mp4_2 = b"\x00\x00\x00\x18ftypmp42PART2"
            video_uri_1 = "https://generativelanguage.googleapis.com/v1beta/files/veo123:download?alt=media"
            video_uri_2 = "https://generativelanguage.googleapis.com/v1beta/files/veo456:download?alt=media"

            responses = iter([
                # Generate POST -> operation
                FakeHTTPResponse({"name": "models/veo-3.1-generate-preview/operations/op1", "done": False}),
                # Poll 1 -> still running
                FakeHTTPResponse({"name": "models/veo-3.1-generate-preview/operations/op1", "done": False}),
                # Poll 2 -> done with video URI
                FakeHTTPResponse({
                    "name": "models/veo-3.1-generate-preview/operations/op1",
                    "done": True,
                    "response": {
                        "generateVideoResponse": {
                            "generatedSamples": [{"video": {"uri": video_uri_1}}]
                        }
                    },
                }),
                # Download MP4
                FakeHTTPResponse(fake_mp4_1),
            ])

            with mock.patch("urllib.request.urlopen", side_effect=lambda req, timeout=None: next(responses)):
                rc, stdout, stderr = run_cli([
                    "video", "generate",
                    "--prompt", "Sunlit fencing salle dolly shot",
                    "--aspect", "9:16",
                    "--resolution", "1080p",
                    "--duration", "4",
                    "--poll-interval", "0",
                    "--out", str(out1),
                    "--json",
                ])
            self.assertEqual(rc, 0, stderr)
            self.assertEqual(out1.read_bytes(), fake_mp4_1)
            meta1_path = out1.with_suffix(".meta.json")
            meta1 = json.loads(meta1_path.read_text(encoding="utf-8"))
            self.assertEqual(meta1["video_uri"], video_uri_1)
            self.assertEqual(meta1["polls"], 2)
            self.assertEqual(meta1["aspect_ratio"], "9:16")
            self.assertEqual(meta1["resolution"], "1080p")

            # Now test `video extend --from-meta` reuses video_uri, aspect, resolution automatically!
            ext_captured = {}
            ext_responses = iter([
                FakeHTTPResponse({"name": "models/veo-3.1-generate-preview/operations/op2", "done": True,
                                  "response": {"generateVideoResponse": {"generatedSamples": [{"video": {"uri": video_uri_2}}]}}}),
                FakeHTTPResponse(fake_mp4_2),
            ])

            def fake_ext_open(req, timeout=None):
                if req.get_method() == "POST":
                    ext_captured["payload"] = json.loads(req.data.decode("utf-8"))
                return next(ext_responses)

            with mock.patch("urllib.request.urlopen", side_effect=fake_ext_open):
                rc2, _, stderr2 = run_cli([
                    "video", "extend",
                    "--from-meta", str(meta1_path),
                    "--prompt", "Camera continues into the main hall",
                    "--poll-interval", "0",
                    "--out", str(out2),
                ])
            self.assertEqual(rc2, 0, stderr2)
            self.assertEqual(out2.read_bytes(), fake_mp4_2)
            self.assertEqual(ext_captured["payload"]["instances"][0]["video"]["uri"], video_uri_1)
            self.assertEqual(ext_captured["payload"]["parameters"]["aspectRatio"], "9:16")
            self.assertEqual(ext_captured["payload"]["parameters"]["resolution"], "1080p")

    def test_video_polling_timeout_reports_operation_name(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            out = env["work"] / "timeout.mp4"
            # Fake clock advancing past max-wait on second check
            clock = iter([0.0, 0.0, 2.0, 2.0])
            with mock.patch("time.monotonic", side_effect=lambda: next(clock, 999.0)), \
                 mock.patch(
                     "urllib.request.urlopen",
                     return_value=FakeHTTPResponse({"name": "models/veo-3.1-generate-preview/operations/op_slow", "done": False}),
                 ):
                rc, _, stderr = run_cli([
                    "video", "generate",
                    "--prompt", "Slow render",
                    "--poll-interval", "0",
                    "--max-wait", "1",
                    "--out", str(out),
                ])
            self.assertEqual(rc, 1)
            self.assertIn("timed out", stderr)
            self.assertIn("op_slow", stderr)


if __name__ == "__main__":
    unittest.main()
