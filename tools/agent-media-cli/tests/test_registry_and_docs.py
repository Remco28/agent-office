"""Tests for Radical Model Transparency registry (`models` and `docs` commands)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from test_helpers import isolated_env, run_cli
from agent_media.registry import MODEL_REGISTRY, resolve_model_spec


class TestRegistryAndDocs(unittest.TestCase):
    def test_all_registered_docs_exist_and_have_verified_dates(self):
        self.assertGreaterEqual(len(MODEL_REGISTRY), 8)
        for spec in MODEL_REGISTRY:
            self.assertTrue(spec.doc_path.is_file(), f"missing doc for {spec.model_id}: {spec.doc_path}")
            self.assertTrue(spec.official_docs_url.startswith("https://"))
            self.assertRegex(spec.last_verified, r"^\d{4}-\d{2}-\d{2}$")

    def test_models_json_and_filtering(self):
        with isolated_env():
            rc, out, err = run_cli(["models", "--json"])
            self.assertEqual(rc, 0, err)
            data = json.loads(out)
            ids = [m["model_id"] for m in data["models"]]
            for expected in (
                "gemini-nano-banana-3",
                "lyria-4",
                "lyria-3.5",
                "gemini-omni-1.2-flash",
                "veo-3.1-generate-001",
                "gemini-decision-2",
                "gemini-decision-1",
            ):
                self.assertIn(expected, ids)
            for row in data["models"]:
                self.assertTrue(row["doc_exists"])
                self.assertTrue(Path(row["doc_path"]).is_file())
                self.assertIn("last_verified", row)
                self.assertIn("official_docs_url", row)

            rc2, out2, _ = run_cli(["models", "--capability", "music", "--json"])
            self.assertEqual(rc2, 0)
            music_ids = [m["model_id"] for m in json.loads(out2)["models"]]
            self.assertEqual(set(music_ids), {"lyria-4", "lyria-3.5", "lyria-3-clip-preview"})

    def test_docs_by_capability_model_id_and_alias(self):
        with isolated_env():
            for target, snippet in (
                ("image", "gemini-nano-banana-3"),
                ("gemini-nano-banana-3", "svg_layering"),
                ("music", "lyria-4"),
                ("lyria-3.5", "Song Plan"),
                ("video", "gemini-omni-1.2-flash"),
                ("veo-3.1", "veo-3.1-generate-001"),
                ("judge", "v1beta/decisions"),
                ("gemini-decision-1", "noul"),
            ):
                rc, out, err = run_cli(["docs", target])
                self.assertEqual(rc, 0, f"{target}: {err}")
                self.assertIn(snippet, out)

            rc_path, out_path, _ = run_cli(["docs", "veo-3.1", "--path-only"])
            self.assertEqual(rc_path, 0)
            self.assertTrue(Path(out_path.strip()).is_file())

            rc_json, out_json, _ = run_cli(["docs", "lyria-4", "--json"])
            self.assertEqual(rc_json, 0)
            payload = json.loads(out_json)
            self.assertEqual(payload["model_id"], "lyria-4")
            self.assertIn("content", payload)

            rc_bad, _, err_bad = run_cli(["docs", "nonexistent-model-xyz"])
            self.assertEqual(rc_bad, 2)
            self.assertIn("unknown doc target", err_bad)

    def test_explicit_unregistered_model_id_resolves_transparently(self):
        spec = resolve_model_spec("image", provider="google", model="gemini-nano-banana-4-exp")
        self.assertEqual(spec.model_id, "gemini-nano-banana-4-exp")
        self.assertEqual(spec.provider, "google")
        self.assertIn("gemini-nano-banana-4-exp", spec.endpoints["generateContent"])


if __name__ == "__main__":
    unittest.main()
