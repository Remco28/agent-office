"""Offline tests for `agent-media judge` (gemini-decision-2 default: score, compare, eval, rank)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from test_helpers import FakeHTTPResponse, isolated_env, make_png_file, run_cli


def _write_sample_rubric(path: Path, context_file: Path | None = None) -> Path:
    rubric = {
        "schema": "agent-media-rubric/v1",
        "name": "editorial-test-v1",
        "goal": "Warm editorial clarity with zero generic hype.",
        "context_files": [str(context_file)] if context_file else [],
        "gates": [
            {
                "id": "no_glitches",
                "instructions": "Does the candidate contain broken artifacts or garbled text?",
                "fail_when": "yes",
                "min_conf": 0.75,
            }
        ],
        "axes": [
            {
                "id": "clarity",
                "weight": 2.0,
                "type": "score",
                "instructions": "How clear is the focal point?",
                "criteria": ["Poor", "Fair", "Good", "Excellent"],
            },
            {
                "id": "boldness",
                "weight": 1.0,
                "type": "noul",
                "prefer": "yes",
                "instructions": "Does it show distinctive creative boldness?",
            },
            {
                "id": "tone",
                "weight": 1.0,
                "type": "choice",
                "prefer": "editorial",
                "instructions": "Which style fits best?",
                "criteria": {"editorial": "Warm editorial", "corporate": "Generic corporate"},
            },
        ],
        "compare_criteria": "Warm editorial clarity and hierarchy.",
    }
    path.write_text(json.dumps(rubric, indent=2), encoding="utf-8")
    return path


class TestJudgeGoogle(unittest.TestCase):
    def test_judge_score_defaults_to_decision_2_and_live(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            img = make_png_file(env["work"] / "cand.png", 64, 64)
            report_path = env["work"] / "qa.json"

            rc, stdout, stderr = run_cli([
                "judge", "score", str(img),
                "--question", "Is the text crisp?",
                "--rubric", "Poor", "--rubric", "Good", "--rubric", "Great",
                "--out", str(report_path),
                "--dry-run", "--json",
            ])
            self.assertEqual(rc, 0, stderr)
            dry = json.loads(stdout)
            self.assertEqual(dry["resolved"]["model"], "gemini-decision-2")
            self.assertTrue(dry["resolved"]["endpoint"].endswith("/v1beta/decisions"))
            self.assertEqual(dry["cost_estimate"]["output_tokens"], 0)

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
            self.assertAlmostEqual(res["outputs"]["confidence"], 0.89)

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

    def test_judge_eval_with_rubric_gates_and_context_files(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            brief = env["work"] / "BRAND.md"
            brief.write_text("Warm editorial voice. Zero hype.\n", encoding="utf-8")
            rubric_path = _write_sample_rubric(env["work"] / "rubric.json", context_file=brief)
            d1 = env["work"] / "good.md"
            d2 = env["work"] / "broken.md"
            d1.write_text("Clear, calm product overview.", encoding="utf-8")
            d2.write_text("asdfg GARBLED!!!", encoding="utf-8")
            out_report = env["work"] / "eval.json"

            # Dry-run
            rc_d, out_d, err_d = run_cli([
                "judge", "eval", str(d1), str(d2),
                "--rubric-file", str(rubric_path),
                "--dry-run", "--json",
            ])
            self.assertEqual(rc_d, 0, err_d)
            dry = json.loads(out_d)
            self.assertEqual(dry["resolved"]["model"], "gemini-decision-2")
            self.assertEqual(dry["output_targets"]["questions"], 4)

            def fake_open(req, timeout=None):
                body = json.loads(req.data.decode("utf-8"))
                txt = json.dumps(body["input"])
                if "good.md" in txt:
                    return FakeHTTPResponse({
                        "answers": {
                            "no_glitches": {"noul": 0.05, "confidence": 0.95},
                            "clarity": {"score": 2.8, "confidence": 0.90},
                            "boldness": {"noul": 0.80, "confidence": 0.80},
                            "tone": {"choice": "editorial", "probabilities": {"editorial": 0.92, "corporate": 0.08}, "confidence": 0.92},
                        },
                        "usage": {"total_input_tokens": 400},
                    })
                return FakeHTTPResponse({
                    "answers": {
                        "no_glitches": {"noul": 0.94, "confidence": 0.94},
                        "clarity": {"score": 0.4, "confidence": 0.85},
                        "boldness": {"noul": 0.20, "confidence": 0.80},
                        "tone": {"choice": "corporate", "probabilities": {"editorial": 0.10, "corporate": 0.90}, "confidence": 0.90},
                    },
                    "usage": {"total_input_tokens": 380},
                })

            with mock.patch("urllib.request.urlopen", side_effect=fake_open):
                rc, stdout, stderr = run_cli([
                    "judge", "eval", str(d1), str(d2),
                    "--rubric-file", str(rubric_path),
                    "--workers", "2",
                    "--out", str(out_report),
                    "--json",
                ])
            self.assertEqual(rc, 0, stderr)
            res = json.loads(stdout)
            self.assertEqual(res["outputs"]["summary"], {"total": 2, "pass": 1, "warn": 0, "fail": 1})
            self.assertEqual(res["outputs"]["results"][0]["candidate"], str(d1))
            self.assertEqual(res["outputs"]["results"][0]["status"], "PASS")
            self.assertEqual(res["outputs"]["results"][1]["status"], "FAIL")
            self.assertTrue(out_report.is_file())

    def test_judge_rank_two_stage_funnel_wildcards_and_debiased_pairwise(self):
        with isolated_env({"GEMINI_API_KEY": "test-key"}) as env:
            rubric_path = _write_sample_rubric(env["work"] / "rubric.json")
            files = []
            for name in ("c_best.md", "c_second.md", "c_wild.md", "c_fail.md"):
                p = env["work"] / name
                p.write_text(f"Draft content for {name}", encoding="utf-8")
                files.append(p)
            out_rank = env["work"] / "rank.json"

            # Dry-run estimates both Stage 1 and Stage 2 calls
            rc_d, out_d, err_d = run_cli([
                "judge", "rank", *(str(f) for f in files),
                "--rubric-file", str(rubric_path),
                "--stage1-top", "2", "--wildcards", "1", "--top", "2",
                "--dry-run", "--json",
            ])
            self.assertEqual(rc_d, 0, err_d)
            dry = json.loads(out_d)
            self.assertEqual(dry["cost_estimate"]["stage1_requests"], 4)
            self.assertEqual(dry["cost_estimate"]["stage2_pairs_est"], 3)
            self.assertEqual(dry["cost_estimate"]["stage2_requests_est"], 6)

            # Live mocked 2-stage funnel
            def fake_open(req, timeout=None):
                body = json.loads(req.data.decode("utf-8"))
                qs = body["questions"]
                txt = json.dumps(body["input"])
                if "no_glitches" in qs:
                    # Stage 1 rubric call
                    if "c_best.md" in txt:
                        ans = {"no_glitches": {"noul": 0.02}, "clarity": {"score": 2.9}, "boldness": {"noul": 0.70}, "tone": {"choice": "editorial", "probabilities": {"editorial": 0.90, "corporate": 0.10}}}
                    elif "c_second.md" in txt:
                        ans = {"no_glitches": {"noul": 0.03}, "clarity": {"score": 2.5}, "boldness": {"noul": 0.65}, "tone": {"choice": "editorial", "probabilities": {"editorial": 0.85, "corporate": 0.15}}}
                    elif "c_wild.md" in txt:
                        # Lower clarity, extreme boldness -> selected as wildcard!
                        ans = {"no_glitches": {"noul": 0.05}, "clarity": {"score": 1.2}, "boldness": {"noul": 0.99}, "tone": {"choice": "editorial", "probabilities": {"editorial": 0.75, "corporate": 0.25}}}
                    else:
                        # Hard-fail gate
                        ans = {"no_glitches": {"noul": 0.95}, "clarity": {"score": 3.0}, "boldness": {"noul": 0.90}, "tone": {"choice": "editorial", "probabilities": {"editorial": 0.90, "corporate": 0.10}}}
                    return FakeHTTPResponse({"answers": ans, "usage": {"total_input_tokens": 300}})

                # Stage 2 pairwise choice: rank c_best > c_second > c_wild regardless of position
                order = ["c_best.md", "c_second.md", "c_wild.md"]
                first_txt = body["input"][0]["text"]
                second_txt = body["input"][2]["text"]
                idx_a = next(i for i, nm in enumerate(order) if nm in first_txt)
                idx_b = next(i for i, nm in enumerate(order) if nm in second_txt)
                if idx_a < idx_b:
                    return FakeHTTPResponse({
                        "answers": {"winner": {"choice": "candidate_A", "confidence": 0.88, "probabilities": {"candidate_A": 0.88, "candidate_B": 0.12}}},
                        "usage": {"total_input_tokens": 500},
                    })
                return FakeHTTPResponse({
                    "answers": {"winner": {"choice": "candidate_B", "confidence": 0.88, "probabilities": {"candidate_A": 0.12, "candidate_B": 0.88}}},
                    "usage": {"total_input_tokens": 500},
                })

            with mock.patch("urllib.request.urlopen", side_effect=fake_open):
                rc, stdout, stderr = run_cli([
                    "judge", "rank", *(str(f) for f in files),
                    "--rubric-file", str(rubric_path),
                    "--stage1-top", "2", "--wildcards", "1", "--top", "2",
                    "--workers", "2",
                    "--out", str(out_rank),
                    "--json",
                ])
            self.assertEqual(rc, 0, stderr)
            res = json.loads(stdout)
            funnel = res["outputs"]["funnel"]
            self.assertEqual(funnel["total_candidates"], 4)
            self.assertEqual(funnel["passed_gates"], 3)
            self.assertEqual(funnel["shortlist_count"], 3)  # 2 top + 1 wildcard
            self.assertEqual(funnel["pairwise_matches"], 3)
            # Finalists include top 2 + preserved wildcard = 3
            finalists = res["outputs"]["finalists"]
            self.assertEqual(finalists[0]["candidate"], str(files[0]))
            self.assertEqual(finalists[1]["candidate"], str(files[1]))
            self.assertTrue(any(f["candidate"] == str(files[2]) and f["selection_reason"].startswith("wildcard:") for f in finalists))
            report = json.loads(out_rank.read_text(encoding="utf-8"))
            self.assertTrue(all(m["position_consistent"] for m in report["pairwise_matches"]))


if __name__ == "__main__":
    unittest.main()
