"""Tests for secure key lookup, 0600 permissions, key-leak scrubbing, and spend ledger/budget guard."""

from __future__ import annotations

import io
import json
import os
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from test_helpers import FakeHTTPResponse, b64, isolated_env, make_png_bytes, run_cli
from agent_media.config import load_api_key
from agent_media.errors import MediaAuthError
from agent_media.ledger import ledger_path, monthly_summary, record_spend


class TestConfigAndLedger(unittest.TestCase):
    def test_key_lookup_priority_and_permissions(self):
        with isolated_env() as env:
            keys_file = env["config"] / "keys.env"
            keys_file.write_text('export GEMINI_API_KEY="from-keys-env"\n', encoding="utf-8")

            # Insecure 0644 permissions MUST be refused
            os.chmod(keys_file, 0o644)
            with self.assertRaises(MediaAuthError) as ctx:
                load_api_key("GEMINI_API_KEY")
            self.assertIn("chmod 600", str(ctx.exception))

            # Secure 0600 works
            os.chmod(keys_file, 0o600)
            key, src = load_api_key("GEMINI_API_KEY")
            self.assertEqual(key, "from-keys-env")
            self.assertIn("keys.env", src)

            # Env overrides keys.env
            os.environ["GEMINI_API_KEY"] = "from-env-var"
            key, src = load_api_key("GEMINI_API_KEY")
            self.assertEqual(key, "from-env-var")
            self.assertEqual(src, "env:GEMINI_API_KEY")

            # --api-key-file overrides env
            kf = env["work"] / "override.key"
            kf.write_text("from-key-file\n", encoding="utf-8")
            key, src = load_api_key("GEMINI_API_KEY", key_file=str(kf))
            self.assertEqual(key, "from-key-file")
            self.assertIn("api-key-file", src)

    def test_key_never_leaks_on_http_error_or_meta_or_ledger(self):
        secret = "AIzaSySUPER_SECRET_DO_NOT_LEAK_987654321"
        with isolated_env({"GEMINI_API_KEY": secret}) as env:
            out_png = env["work"] / "leak_test.png"

            # 1. Error response echoing the secret must scrub it completely
            err_body = f'{{"error": "bad key {secret}"}}'.encode("utf-8")
            http_err = urllib.error.HTTPError(
                url=f"https://example.test/v1beta/interactions?key={secret}",
                code=403,
                msg="Forbidden",
                hdrs={},
                fp=io.BytesIO(err_body),
            )
            with mock.patch("urllib.request.urlopen", side_effect=http_err):
                rc, stdout, stderr = run_cli([
                    "image", "generate", "--prompt", "test", "--out", str(out_png),
                ])
            self.assertEqual(rc, 1)
            self.assertNotIn(secret, stdout)
            self.assertNotIn(secret, stderr)
            self.assertIn("<redacted>", stderr)

            # 2. Successful call must never write secret into stdout, stderr, .meta.json, or ledger.jsonl
            fake_resp = {
                "id": "int_123",
                "outputs": [{"mime_type": "image/png", "data": b64(make_png_bytes(32, 32))}],
            }
            with mock.patch("urllib.request.urlopen", return_value=FakeHTTPResponse(fake_resp)):
                rc, stdout, stderr = run_cli([
                    "image", "generate", "--prompt", "clean apple", "--out", str(out_png),
                ])
            self.assertEqual(rc, 0, stderr)
            self.assertNotIn(secret, stdout)
            self.assertNotIn(secret, stderr)
            meta_text = out_png.with_suffix(".meta.json").read_text(encoding="utf-8")
            ledger_text = ledger_path().read_text(encoding="utf-8")
            self.assertNotIn(secret, meta_text)
            self.assertNotIn(secret, ledger_text)

    def test_budget_soft_cap_guard_and_override_and_dry_run_no_write(self):
        with isolated_env({"GEMINI_API_KEY": "fake-key-123"}) as env:
            # Set tight monthly cap to $0.05 via CLI
            rc, out, err = run_cli(["budget", "--set-cap", "0.05", "--json"])
            self.assertEqual(rc, 0, err)
            b = json.loads(out)
            self.assertAlmostEqual(b["monthly_budget_usd"], 0.05)

            # Dry-run of a 2K image (~$0.0504) warns would_exceed_budget, needs NO key, writes NO ledger
            os.environ.pop("GEMINI_API_KEY", None)
            out_png = env["work"] / "over.png"
            rc, out, err = run_cli([
                "image", "generate", "--prompt", "poster", "--size", "2K", "--out", str(out_png), "--dry-run", "--json",
            ])
            self.assertEqual(rc, 0, err)
            dry = json.loads(out)
            self.assertTrue(dry["budget"]["would_exceed_budget"])
            self.assertFalse(ledger_path().exists())

            # Live call without --allow-over-budget MUST fail with exit code 3 before network call
            os.environ["GEMINI_API_KEY"] = "fake-key-123"
            with mock.patch("urllib.request.urlopen") as mocked:
                rc, _, stderr = run_cli([
                    "image", "generate", "--prompt", "poster", "--size", "2K", "--out", str(out_png),
                ])
            self.assertEqual(rc, 3)
            self.assertIn("monthly budget soft cap", stderr)
            mocked.assert_not_called()

            # With --allow-over-budget, call succeeds and appends to ledger
            fake_resp = {
                "id": "int_over",
                "outputs": [{"mime_type": "image/png", "data": b64(make_png_bytes(32, 32))}],
            }
            with mock.patch("urllib.request.urlopen", return_value=FakeHTTPResponse(fake_resp)):
                rc, _, stderr = run_cli([
                    "image", "generate", "--prompt", "poster", "--size", "2K", "--out", str(out_png),
                    "--allow-over-budget",
                ])
            self.assertEqual(rc, 0, stderr)
            summary = monthly_summary()
            self.assertEqual(summary["calls"], 1)
            self.assertTrue(summary["over_budget"])
            self.assertGreater(summary["spent_usd"], 0.05)

    def test_budget_history_listing(self):
        with isolated_env():
            record_spend(
                provider="google",
                capability="music",
                verb="generate",
                model="lyria-4",
                endpoint="https://generativelanguage.googleapis.com/v1beta/interactions",
                estimated_usd=0.10,
                out="song.mp3",
            )
            rc, out, err = run_cli(["budget", "--history", "5", "--json"])
            self.assertEqual(rc, 0, err)
            data = json.loads(out)
            self.assertEqual(data["calls"], 1)
            self.assertEqual(len(data["recent"]), 1)
            self.assertEqual(data["recent"][0]["model"], "lyria-4")


if __name__ == "__main__":
    unittest.main()
