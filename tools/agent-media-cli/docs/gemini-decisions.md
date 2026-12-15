# Google Gemini Decisions API (`gemini-decision-2`) — Agent Reference

> **Status:** Verified **2026-12-15** against live `/v1beta/decisions` (`models/gemini-decision-2` default, `models/gemini-decision-1` optional).  
> **CLI Capability:** `agent-media judge <score|compare|eval|rank>`  
> **Primary Official Portal:** `https://ai.google.dev/gemini-api/docs/decisions`  
> **API Endpoint (`v1beta`):** `POST https://generativelanguage.googleapis.com/v1beta/decisions`

---

## 0. Quick `agent-media` CLI Examples

```bash
# Evaluate 1..N files (images, docs, markdown, PDFs, code, audio, video) against a project-local rubric.json
agent-media judge eval drafts/*.md --rubric-file rubrics/copy-rubric.json --out qa.json --dry-run

# Rank 2..50+ design or writing variants with a 2-stage funnel (Stage 1 triage + Stage 2 position-debiased tournament)
agent-media judge rank iterations/*.png \
  --rubric-file rubrics/hero-rubric.json \
  --stage1-top 8 --wildcards 1 --top 4 \
  --out ranking.json --dry-run

# Ad-hoc scoring with inline questions and rubric levels
agent-media judge score candidate_a.png candidate_b.png \
  --question "Is all rendered text crisp and free of spelling gibberish?" \
  --rubric "Unusable" --rubric "Acceptable" --rubric "Publication ready" \
  --out qa_report.json

# Direct head-to-head comparison of 2+ candidates
agent-media judge compare cand_a.png cand_b.png \
  --criteria "Cleaner typography, sharper lighting contrast, and closer match to studio editorial style" \
  --out verdict.json
```

---

## 1. Why `gemini-decision-2` Changes Evaluation Workflows

Unlike generative LLMs that stream text token-by-token, **Gemini Decision 2** (`gemini-decision-2`, frontier Dec 2026 release, +13 points on the Artificial Analysis Decision Index over `gemini-decision-1`) performs a **single forward pass** over a shared multimodal input (up to **256K tokens**: text, Markdown, images, audio, video, PDFs, CSVs, Office docs) and evaluates up to **1,000 discrete closed-set questions** simultaneously:

- **Zero output tokens:** `$0.10 / 1M input tokens`, **`$0.00` output tokens**.
- **Shared input billed once:** Asking 20 crisp atomic questions costs virtually the same (`~$0.0002/image` or `~$0.0001/doc`) as asking 2 vague questions, while delivering far higher precision.
- **Fast:** ~120–170 ms typical latency; `agent-media judge eval` and `rank` parallelize across `--workers` (default `6`).
- **Calibrated probabilities & confidence scores:** Built for deterministic gates, weighted rubrics, and Swiss/pairwise tournaments.

---

## 2. Project-Local `rubric.json` Schema (`agent-media-rubric/v1`)

Store rubrics inside the project repository (for example `rubrics/<name>.json` or `docs/rubrics/<name>.json`) so git tracks taste evolution across rounds:

```json
{
  "schema": "agent-media-rubric/v1",
  "name": "landing-hero-v1",
  "goal": "Warm, editorial hero with unmistakable visual hierarchy and zero generic SaaS clichés.",
  "context_files": ["docs/BRAND.md"],
  "gates": [
    {
      "id": "no_garbled_text",
      "instructions": "Does the image contain garbled lettering, typos, or stray visual artifacts?",
      "fail_when": "yes",
      "min_conf": 0.75
    }
  ],
  "axes": [
    {
      "id": "visual_hierarchy",
      "weight": 2.0,
      "type": "score",
      "instructions": "How clear is the primary focal point and visual hierarchy?",
      "criteria": [
        "Chaotic with no clear focal point.",
        "Crowded; multiple elements compete.",
        "Clear focal point with minor clutter.",
        "Effortless hierarchy and generous breathing room."
      ]
    },
    {
      "id": "editorial_warmth",
      "weight": 1.5,
      "type": "noul",
      "prefer": "yes",
      "instructions": "Does this feel warm and editorial rather than cold corporate SaaS?"
    },
    {
      "id": "tone_fit",
      "weight": 1.0,
      "type": "choice",
      "prefer": "grounded",
      "instructions": "Which voice best characterizes the copy?",
      "criteria": {
        "grounded": "Direct, specific, plainspoken",
        "hype": "Over-excited marketing buzzwords",
        "dry": "Robotic or overly academic"
      }
    }
  ],
  "compare_criteria": "Overall taste fit: warm editorial restraint, unmistakable focal hierarchy, and zero generic clichés."
}
```

### Question Types
1. **`noul` (Yes/No):** Used for `gates` (hard `PASS`/`WARN`/`FAIL`) and binary `axes` (`prefer: "yes"|"no"`).
2. **`score` (Ordered Rubric, 2–255 levels indexed from `0` lowest to `N-1` highest):** Returns probability-weighted expected score normalized to `0..1`.
3. **`choice` (Single-Select, 2–255 options):** Specify either `prefer: "<key>"` or `option_scores: {"k1": 1.0, "k2": 0.5, "k3": 0.0}`.

---

## 3. Two-Stage Funnel (`agent-media judge rank`)

Never stuff 50 candidates into a single prompt. `agent-media judge rank` executes a calibrated 2-stage funnel:

1. **Stage 1 (Parallel Triage):** Runs `rubric.json` across every candidate in parallel. Drops hard-gate failures, scores all passing items (`0..100`), and picks `--stage1-top K` (default `8`) plus `--wildcards W` (default `1`, reserving slots for single-axis champions or high-dispersion outliers so bold taste isn't averaged away).
2. **Stage 2 (Position-Debiased Pairwise / Swiss Tournament):** Runs head-to-head `A vs B` AND swapped `B vs A` `choice` comparisons on the shortlist to eliminate position bias, averages win probabilities, flags `position_consistent` and `close_call_with_next` (`< 0.10` margin), and surfaces the Top `--top N` finalists (plus any wildcard) ready for `decision-board` review.
