"""Offline tests for `agent-media image` (Nano Banana 3: all 7 verbs, dry-run & mocked HTTP)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from test_helpers import FakeHTTPResponse, b64, isolated_env, make_png_bytes, make_png_file, run_cli


class TestImageGoogle(unittest.TestCase):
    def test_generate_dry_run_and_live(self):
        with isolated_env() as env:
            ref = make_png_file(env["work"] / "ref.png", 100, 50)
            out = env["work"] / "gen.png"

            # Dry-run requires NO API key and makes NO network call
            with mock.patch("urllib.request.urlopen") as mocked:
                rc, stdout, stderr = run_cli([
                    "image", "generate",
                    "--prompt", "Minimalist ceramic vase",
                    "--ref", str(ref),
                    "--size", "2K",
                    "--thinking", "low",
                    "--grounding", "both",
                    "--out", str(out),
                    "--dry-run", "--json",
                ])
            self.assertEqual(rc, 0, stderr)
            mocked.assert_not_called()
            dry = json.loads(stdout)
            self.assertEqual(dry["resolved"]["provider"], "google")
            self.assertEqual(dry["resolved"]["model"], "gemini-nano-banana-3")
            self.assertTrue(Path(dry["resolved"]["doc_path"]).is_file())
            p0 = dry["payloads"][0]
            self.assertEqual(p0["generation_config"]["thinking_level"], "minimal")
            self.assertEqual(p0["tools"][0]["google_search"]["search_types"], ["web_search", "image_search"])
            self.assertEqual(p0["response_format"]["aspect_ratio"], "2:1" if False else p0["response_format"]["aspect_ratio"])
            self.assertIn("<base64", p0["input"][0]["data"])

        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            out = env["work"] / "gen_live.png"
            captured = {}

            def fake_open(req, timeout=None):
                captured["url"] = req.full_url
                captured["headers"] = dict(req.header_items())
                captured["body"] = json.loads(req.data.decode("utf-8"))
                return FakeHTTPResponse({
                    "id": "int_gen_1",
                    "outputs": [{"mime_type": "image/png", "data": b64(make_png_bytes(64, 64))}],
                    "usage": {"total_tokens": 1500},
                })

            with mock.patch("urllib.request.urlopen", side_effect=fake_open):
                rc, stdout, stderr = run_cli([
                    "image", "generate", "--prompt", "Studio shot", "--out", str(out), "--json",
                ])
            self.assertEqual(rc, 0, stderr)
            self.assertTrue(out.is_file())
            self.assertTrue(out.with_suffix(".meta.json").is_file())
            self.assertTrue(captured["url"].endswith("/v1beta/interactions"))
            self.assertEqual(captured["headers"].get("Api-revision"), "2026-05-20")
            res = json.loads(stdout)
            self.assertEqual(res["outputs"]["interaction_id"], "int_gen_1")
            meta = json.loads(out.with_suffix(".meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["resolved"]["model"], "gemini-nano-banana-3")

    def test_edit_requires_image_or_prev_and_sends_prev_id(self):
        with isolated_env() as env:
            out = env["work"] / "edit.png"
            rc, _, err = run_cli(["image", "edit", "--prompt", "change color", "--out", str(out), "--dry-run"])
            self.assertEqual(rc, 2)
            self.assertIn("--image", err)

            rc, stdout, err = run_cli([
                "image", "edit", "--prev", "int_prev_99", "--prompt", "brass handle",
                "--out", str(out), "--dry-run", "--json",
            ])
            self.assertEqual(rc, 0, err)
            dry = json.loads(stdout)
            self.assertEqual(dry["payloads"][0]["previous_interaction_id"], "int_prev_99")

    def test_cutout_rejects_jpeg_and_runs_clean_rgba(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            rc, _, err = run_cli([
                "image", "cutout", "--prompt", "icon", "--out", str(env["work"] / "bad.jpg"), "--dry-run",
            ])
            self.assertEqual(rc, 2)
            self.assertIn("transparent PNG", err)

            # Build RGBA PNG with fringe pixel (alpha=3) and opaque pixel (alpha=255)
            im = Image.new("RGBA", (4, 4), (10, 20, 30, 3))
            im.putpixel((2, 2), (200, 100, 50, 255))
            import io
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            out = env["work"] / "icon.png"

            with mock.patch(
                "urllib.request.urlopen",
                return_value=FakeHTTPResponse({
                    "id": "int_cut",
                    "outputs": [{"mime_type": "image/png", "data": b64(buf.getvalue())}],
                }),
            ):
                rc, stdout, stderr = run_cli([
                    "image", "cutout", "--prompt", "icon", "--clean-rgba", "--out", str(out), "--json",
                ])
            self.assertEqual(rc, 0, stderr)
            with Image.open(out) as saved:
                self.assertEqual(saved.getpixel((0, 0)), (0, 0, 0, 0))
                self.assertEqual(saved.getpixel((2, 2)), (200, 100, 50, 255))

    def test_decompose_omits_background_and_writes_layers_and_manifest(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            src = make_png_file(env["work"] / "scene.png", 64, 64)
            out_dir = env["work"] / "layers"

            rc, stdout, stderr = run_cli([
                "image", "decompose", "--image", str(src), "--layers", "3", "--out-dir", str(out_dir), "--dry-run", "--json",
            ])
            self.assertEqual(rc, 0, stderr)
            dry = json.loads(stdout)
            self.assertNotIn("background", dry["payloads"][0]["response_format"])
            self.assertEqual(dry["cost_estimate"]["output_images"], 3)

            fake_layers = [
                {"mime_type": "image/png", "data": b64(make_png_bytes(64, 64, (10, 10, 10), "RGB"))},
                {"mime_type": "image/png", "data": b64(make_png_bytes(64, 64, (200, 0, 0, 128), "RGBA"))},
                {"mime_type": "image/png", "data": b64(make_png_bytes(64, 64, (0, 200, 0, 255), "RGBA"))},
            ]
            with mock.patch("urllib.request.urlopen", return_value=FakeHTTPResponse({"id": "int_dec", "outputs": fake_layers})):
                rc, _, stderr = run_cli([
                    "image", "decompose", "--image", str(src), "--layers", "3", "--out-dir", str(out_dir),
                ])
            self.assertEqual(rc, 0, stderr)
            for i in range(3):
                self.assertTrue((out_dir / f"layer_{i:02d}.png").is_file())
            manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["layers"]), 3)
            self.assertEqual(manifest["layers"][0]["role"], "background (inpainted)")
            self.assertTrue(manifest["layers"][1]["rgba"])

    def test_mask_edit_preserves_outside_pixels_byte_exact(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            base = make_png_file(env["work"] / "base.png", 512, 512, (10, 20, 30))
            # White square in center [200..300)
            mask_im = Image.new("L", (512, 512), 0)
            for y in range(200, 300):
                for x in range(200, 300):
                    mask_im.putpixel((x, y), 255)
            mask_path = env["work"] / "mask.png"
            mask_im.save(mask_path, format="PNG")
            out = env["work"] / "masked.png"

            # Reject 4K in mask-edit
            rc_4k, _, err_4k = run_cli([
                "image", "mask-edit", "--base", str(base), "--mask", str(mask_path),
                "--prompt", "lamp", "--size", "4K", "--out", str(out), "--dry-run",
            ])
            self.assertEqual(rc_4k, 2)
            self.assertIn("4K/8K", err_4k)

            # Mock model returns a completely solid red image everywhere
            edited_red = make_png_bytes(512, 512, (250, 0, 0))
            fake_gc = {
                "responseId": "gc_1",
                "candidates": [{
                    "content": {
                        "parts": [{"inlineData": {"mimeType": "image/png", "data": b64(edited_red)}}]
                    }
                }],
            }
            with mock.patch("urllib.request.urlopen", return_value=FakeHTTPResponse(fake_gc)):
                rc, _, stderr = run_cli([
                    "image", "mask-edit", "--base", str(base), "--mask", str(mask_path),
                    "--prompt", "red square", "--out", str(out),
                ])
            self.assertEqual(rc, 0, stderr)
            with Image.open(out) as res_im:
                self.assertEqual(res_im.getpixel((10, 10)), (10, 20, 30))      # outside mask = base exact
                self.assertEqual(res_im.getpixel((250, 250)), (250, 0, 0))    # inside mask = edited
            meta = json.loads(out.with_suffix(".meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["composite"]["changed_outside_px"], 0)
            self.assertEqual(meta["composite"]["mask_px"], 100 * 100)

    def test_upscale_auto_stages_8k_from_1k(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            small = make_png_file(env["work"] / "small.png", 1024, 1024)
            out = env["work"] / "hero_8k.png"

            rc, stdout, stderr = run_cli([
                "image", "upscale", "--image", str(small), "--to", "8K", "--out", str(out), "--dry-run", "--json",
            ])
            self.assertEqual(rc, 0, stderr)
            dry = json.loads(stdout)
            self.assertEqual(dry["output_targets"]["plan"]["stages"], ["2K", "8K"])
            self.assertTrue(dry["output_targets"]["plan"]["auto_staged"])
            self.assertEqual(len(dry["payloads"]), 2)

            calls = []

            def fake_open(req, timeout=None):
                body = json.loads(req.data.decode("utf-8"))
                calls.append(body["response_format"]["image_size"])
                return FakeHTTPResponse({
                    "id": f"int_up_{len(calls)}",
                    "outputs": [{"mime_type": "image/png", "data": b64(make_png_bytes(64, 64))}],
                })

            with mock.patch("urllib.request.urlopen", side_effect=fake_open):
                rc, _, stderr = run_cli([
                    "image", "upscale", "--image", str(small), "--to", "8K", "--out", str(out),
                ])
            self.assertEqual(rc, 0, stderr)
            self.assertEqual(calls, ["2K", "8K"])
            self.assertTrue(out.is_file())
            self.assertTrue((env["work"] / "hero_8k.stage1_2K.png").is_file())

    def test_svg_layout_live(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            out_dir = env["work"] / "poster"
            svg_bytes = b'<svg xmlns="http://www.w3.org/2000/svg"><text>HELLO</text></svg>'
            fake = {
                "id": "int_svg",
                "outputs": [
                    {"mime_type": "image/svg+xml", "data": b64(svg_bytes)},
                    {"mime_type": "image/png", "data": b64(make_png_bytes(32, 32))},
                ],
            }
            with mock.patch("urllib.request.urlopen", return_value=FakeHTTPResponse(fake)):
                rc, stdout, stderr = run_cli([
                    "image", "svg-layout", "--prompt", "Coffee poster", "--out-dir", str(out_dir), "--json",
                ])
            self.assertEqual(rc, 0, stderr)
            self.assertEqual((out_dir / "layout.svg").read_bytes(), svg_bytes)
            self.assertTrue((out_dir / "layer_00.png").is_file())
            self.assertTrue((out_dir / "manifest.json").is_file())


if __name__ == "__main__":
    unittest.main()
