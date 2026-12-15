# Google Gemini Decisions API (`gemini-decision-1`) — Agent Reference

> **Status:** Verified **2026-12-15** (and empirically validated live against `/v1beta/decisions`).  
> **CLI Capability:** `agent-media judge <score|compare>`  
> **Primary Official Portal:** `https://ai.google.dev/gemini-api/docs/decisions`  
> **API Endpoint (`v1beta`):** `POST https://generativelanguage.googleapis.com/v1beta/decisions`

---

## 0. Quick `agent-media` CLI Examples

```bash
# Score one or more images with atomic yes/no checks + ordered rubric
agent-media judge score candidate_a.png candidate_b.png \
  --question "Is all rendered text crisp and free of spelling gibberish?" \
  --question "Are hands and anatomy free of visible defects?" \
  --rubric "Unusable" --rubric "Needs rework" --rubric "Good" --rubric "Publication ready" \
  --out qa_report.json --dry-run

# Score using a full custom questions JSON file (noul + choice + score)
agent-media judge score frame1.png frame2.png --questions-file rubric.json --out scores.json

# Compare 2+ candidates jointly in a single calibrated forward pass
agent-media judge compare cand_a.png cand_b.png \
  --criteria "Cleaner typography, sharper lighting contrast, and closer match to studio editorial style" \
  --out verdict.json

# Compare candidates independently on a 0-4 rubric (avoids position bias across many candidates)
agent-media judge compare c1.png c2.png c3.png c4.png \
  --mode rubric --criteria "Visual clarity and balanced composition"
```

---

## 1. What Makes the Decisions API Different

Unlike generative LLMs that stream text token-by-token, **Gemini Decision 1** (`gemini-decision-1`, plus optional `gemini-decision-2`) performs a **single forward pass** over shared multimodal input (text, images, audio, video, PDFs) and evaluates up to **1,000 discrete closed-set questions** simultaneously:

- **Zero output tokens (`0` output tokens billed, `0` thinking tokens).**
- **Ultra-low latency:** Typically ~200–1,000 ms end-to-end.
- **Calibrated probabilities & confidence scores:** Built for deterministic `if/else` QA gates, candidate ranking, and corpus filtering without fragile JSON parsing.
- **Pricing:** **`$0.10 / 1M input tokens`**, **`$0.00` output tokens** (~`$0.0002` per high-res image evaluation; shared input is billed only once across all questions in a single request).

---

## 2. Supported Question Types (`noul`, `choice`, `score`)

1. **`noul` (Yes / No):**
   ```json
   "has_text_artifacts": {
     "type": "noul",
     "instructions": "Does the image contain garbled lettering or stray markdown asterisks?"
   }
   ```
   Returns calibrated yes-probability (`noul` / `probability`) and `confidence`.

2. **`choice` (Single-Select, 2–255 unordered options):**
   ```json
   "lighting_mood": {
     "type": "choice",
     "instructions": "What best describes the scene lighting?",
     "criteria": {
       "studio_soft": "Soft diffused studio lighting with clean specular highlights",
       "dramatic_rim": "High-contrast dramatic rim lighting",
       "flat_washed": "Flat, muddy, or overexposed lighting"
     }
   }
   ```
   Returns `choice` (top option), per-option `probabilities`, and `confidence`.

3. **`score` (Ordered Rubric, 2–255 levels indexed from `0` lowest to `N-1` highest):**
   ```json
   "typography_quality": {
     "type": "score",
     "instructions": "Rate the legibility and alignment of the poster text.",
     "criteria": [
       "Illegible or severely misspelled.",
       "Readable but noticeably warped or misaligned.",
       "Clean, crisp, and accurately spelled."
     ]
   }
   ```
   Returns probability-weighted expected `score`, `probabilities`, `legend`, and `confidence`.

---

## 3. Empirically Proven Best Practice: Atomic Perception + Deterministic Rules

Live evaluation on complex visual domains (e.g., Olympic fencing QA) proved a critical design principle:

- **Avoid compound multi-step logic questions** in a single full-frame query (e.g., *"Does the left fencer's score match the green light according to FIE rules?"*) — those degrade into noisy coin flips.
- **DO ask atomic perception questions** (ideally on tight ROI crops when inspecting small details like hands, text, or gauges), and combine those calibrated probabilities with **deterministic Python rules** in your pipeline. That pattern achieves ~0.98–1.00 accuracy at fractions of a cent per image.

---

## 4. REST Request Shape

```json
POST https://generativelanguage.googleapis.com/v1beta/decisions
Headers:
  x-goog-api-key: $GEMINI_API_KEY
  Content-Type: application/json

{
  "model": "gemini-decision-1",
  "input": [
    {
      "type": "image",
      "data": "<BASE64_BYTES>",
      "mime_type": "image/png",
      "resolution": "high"
    },
    {
      "type": "text",
      "text": "Inspect this image carefully."
    }
  ],
  "questions": { ... }
}
```
Image `resolution` supports `low`, `medium`, `high` (default), and `ultra_high`.
