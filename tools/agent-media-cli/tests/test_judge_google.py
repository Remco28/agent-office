"""Offline tests for `agent-media judge` (Gemini Decisions API: score & compare)."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from test_helpers import FakeHTTPResponse, isolated_env, make_png_file, run_cli


class TestJudgeGoogle(unittest.TestCase):
    def test_judge_score_dry_run_and_live(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            img = make_png_file(env["work"] / "cand.png", 64, 64)
            report_path = env["work"] / "qa.json"

            # Dry-run
            rc, stdout, stderr = run_cli([
                "judge", "score", str(img),
                "--question", "Is the text crisp?",
                "--rubric", "Poor", "--rubric", "Good", "--rubric", "Great",
                "--out", str(report_path),
                "--dry-run", "--json",
            ])
            self.assertEqual(rc, 0, stderr)
            dry = json.loads(stdout)
            self.assertEqual(dry["resolved"]["model"], "gemini-decision-1")
            self.assertTrue(dry["resolved"]["endpoint"].endswith("/v1beta/decisions"))
            self.assertEqual(dry["cost_estimate"]["output_tokens"], 0)
            self.assertEqual(dry["payloads"][0]["questions"]["check_1"]["type"], "noul")
            self.assertEqual(dry["payloads"][0]["questions"]["rubric_score"]["type"], "score")

            # Live mocked
            fake_resp = {
                "answers": {
                    "check_1": {"noul": 0.96, "confidence": 0.94},
                    "rubric_score": {"score": 1.85, "confidence": 0.91},
                },
                "usage": {"total_input_tokens": 1240},
            }
            with mock.patch("urllib.request.urlopen", return_value=FakeHTTPResponse(fake_resp)):
                rc2, stdout2, stderr2 = run_cli([
                    "judge", "score", str(img),
                    "--question", "Is the text crisp?",
                    "--rubric", "Poor", "--rubric", "Good", "--rubric", "Great",
                    "--out", str(report_path),
                    "--json",
                ])
            self.assertEqual(rc2, 0, stderr2)
            res = json.loads(stdout2)
            self.assertEqual(res["usage"]["total_input_tokens"], 1240)
            self.assertEqual(res["usage"]["output_tokens"], 0)
            self.assertTrue(report_path.is_file())
            self.assertTrue(report_path.with_suffix(".meta.json").is_file())

    def test_judge_compare_joint_and_rubric_modes(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            a = make_png_file(env["work"] / "a.png", 64, 64, (255, 0, 0))
            b = make_png_file(env["work"] / "b.png", 64, 64, (0, 255, 0))

            # Joint comparison
            fake_joint = {
                "answers": {
                    "winner": {
                        "choice": "candidate_B",
                        "confidence": 0.89,
                        "probabilities": {"candidate_A": 0.11, "candidate_B": 0.89},
                    }
                },
                "usage": {"total_input_tokens": 2300},
            }
            with mock.patch("urllib.request.urlopen", return_value=FakeHTTPResponse(fake_joint)):
                rc, stdout, stderr = run_cli([
                    "judge", "compare", str(a), str(b),
                    "--criteria", "Better color balance",
                    "--mode", "joint", "--json",
                ])
            self.assertEqual(rc, 0, stderr)
            res = json.loads(stdout)
            self.assertEqual(res["outputs"]["winner"], str(b))
            self.assertEqual(res["outputs"]["winner_label"], "candidate_B")
            self.assertAlmostEqual(res["outputs"]["confidence"], 0.89)

            # Rubric comparison (2 independent calls)
            rubric_resps = iter([
                FakeHTTPResponse({"answers": {"quality": {"score": 2.1, "confidence": 0.80}}, "usage": {"total_input_tokens": 1100}}),
                FakeHTTPResponse({"answers": {"quality": {"score": 3.7, "confidence": 0.92}}, "usage": {"total_input_tokens": 1150}}),
            ])
            with mock.patch("urllib.request.urlopen", side_effect=lambda req, timeout=None: next(rubric_resps)):
                rc2, stdout2, stderr2 = run_cli([
                    "judge", "compare", str(a), str(b),
                    "--criteria", "Sharper details",
                    "--mode", "rubric", "--json",
                ])
            self.assertEqual(rc2, 0, stderr2)
            res2 = json.loads(stdout2)
            self.assertEqual(res2["outputs"]["winner"], str(b))
            self.assertAlmostEqual(res2["outputs"]["winner_score"], 3.7)
            self.assertEqual(res2["usage"]["total_input_tokens"], 2250)


if __name__ == "__main__":
    unittest.main()
