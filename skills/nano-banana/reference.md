# Google Nano Banana 3 (`gemini-nano-banana-3`) — Cross-Project Agent Reference

> **Status:** Current as of **2026-12-09** (model released **2026-12-08** by Google DeepMind).  
> **Scope:** Project-agnostic technical reference intended for reuse by any AI agent across repositories (portable to `agent-office` as a shared doc or skill with zero edits).  
> **Primary Portal:** `https://aistudio.google.com/models/nano-banana`  
> **Verification Note:** API payload details below reflect Google DeepMind's Dec 8, 2026 release documentation and `v1beta` specs. Because the model is day-1 fresh and `v1beta` schemas evolve quickly, smoke-test any newly built automated wrapper against a live paid `GEMINI_API_KEY` before relying on it in batch pipelines.

---

## 1. Executive Summary

**Nano Banana 3** (`gemini-nano-banana-3`) is Google DeepMind's natively multimodal image generation, structural editing, and visual perception model. Adapted from **Gemini 3.6 Flash** with extended reasoning capabilities, it replaces flat, single-shot "slot-machine" text-to-image generation with a **scene-aware production engine** that natively outputs:

1. **Standard raster generation & multi-turn edits** (1K & 2K native; up to 14 reference images; server-side edit state).
2. **Native RGBA alpha transparency** (clean transparent-background cutouts without green-screen hacks).
3. **Raster layer decomposition** (splits flat images into **3–6 pixel-registered full-canvas layers**: Layer 0 = inpainted clean background, Layers 1–N = transparent subject/object/text layers).
4. **Editable layered SVGs** (`task: "svg_layering"` — vector layout with separated image layers and live editable text nodes).
5. **Hard binary-mask inpainting** (`BASE_IMAGE` + lossless PNG `MASK`, white = edit, black = preserve).
6. **Promptable Visual Perception** (zero-shot 2D semantic/instance/referring segmentation, monocular metric depth, and camera-space 3D surface normals via RGB-encoded PNGs).
7. **Deterministic non-redraw upscaling** (`task: "upscale"` to 2K, 4K, or 8K / ~67 MP).
8. **Live Google Web + Image Search grounding** for factual, current-event, or real-world visual accuracy.

All outputs automatically carry an invisible **SynthID** watermark and **C2PA Content Credentials**.

---

## 2. Model Family & When to Choose What

| Model | Model ID | Max Res | Strengths | Typical Cost (1K / 2K / 4K / 8K) | When to Pick |
|---|---|---|---|---|---|
| **Nano Banana 3** *(Default)* | `gemini-nano-banana-3` | **8K** | Layer decomposition, native RGBA alpha, layered SVGs, binary masks, promptable perception (seg/depth/normals), 8K upscale, best multi-turn & object edit consistency (Precise Edit 0.824). | `$0.0336` / `$0.0504` / `$0.1130` / `$0.3402` | **Default choice** for nearly all generation, editing, cutouts, layers, SVGs, masks, perception, and print-grade 4K/8K assets. |
| **Nano Banana 2.1** | `gemini-nano-banana-2.1` | 4K | Fast 1K–4K baseline; occasionally scores slightly higher in human SxS on pure abstract stylization. | `$0.0336` / `$0.0504` / `$0.1130` / N/A | Only if A/B testing pure abstract art stylization and v3 feels overly literal. |
| **Nano Banana 2 Lite** | `gemini-3.1-flash-lite-image` | 4K | Ultra-low latency, lowest cost high-volume drafts. | Lower than v3 | High-volume throwaway thumbnails/drafts where precision editing isn't needed. |
| **Nano Banana Pro** | `gemini-3-pro-image-preview` | 4K | Heavy Pro-tier reasoning for dense infographics/diagrams; **no** v3 layers/SVG/8K. | `~$0.134` (1K–2K) / `~$0.24` (4K) (~3–4× v3) | Legacy workflows only, or if a dense reasoning diagram still prefers Pro over v3 `thinking_level: "high"`. |
| **External Alternative (GPT-Image-2.5/2.6)** | Provider-specific | — | Slightly leads v3 on strict multi-constraint color-grading benchmarks. | Varies | Cross-checking strict color-grading specs or when a provider fallback is needed. |

---

## 3. Specifications & Hard Limits

| Parameter | Specification |
|---|---|
| **Model ID** | `gemini-nano-banana-3` |
| **API Version** | `v1beta` (required for transparency, layering, SVG, masks, 8K) |
| **Supported Inputs** | Text, Image, Video, Audio (input context up to 131,072+ tokens / large multimodal context) |
| **Reference Images Limit** | Up to **14 reference images** per request (up to 10 objects + 4 characters recommended) |
| **Thinking Levels** | `minimal` (or `low`), `medium`, `high` |
| **Native Generation Tiers** | `1K` (~1 MP, `1024×1024` baseline) and `2K` (~4 MP, `2048×2048` baseline) |
| **Upscale Tiers** | `2K`, `4K` (~16 MP, `4096×4096`), `8K` (~67 MP, `8192×8192`) |
| **8K Upscale Rule** | Source image **must be at least 2K** before requesting `8K` (step `1K → 2K → 8K` if starting at 1K) |
| **Preset Aspect Ratios (14)** | `1:1`, `4:5`, `3:4`, `2:3`, `9:16`, `5:4`, `4:3`, `3:2`, `16:9`, `21:9`, `1:4`, `4:1`, `1:8`, `8:1` |
| **Custom Dimensions** | Supported natively in the ~`512×512` to `2048×2048` budget before upscaling |
| **Client Timeout** | Set **≥ 300 seconds** (layer decomposition, SVG layering, perception maps, and 8K upscaling are compute-heavy) |
| **Watermarking** | Automatic invisible **SynthID** + **C2PA** metadata |

---

## 4. Pricing, Billing & Subscription Access (`$100/mo` Google AI Ultra 5x)

### 4.1 Gemini API Pay-As-You-Go Rates (`gemini-nano-banana-3`)

> **Important:** There is **no free API tier** for `gemini-nano-banana-3`. Programmatic API calls require a paid Gemini API key (or Google Cloud billing account).

| Component | Standard (PayGo) | Batch API (50% Off, `generateContent` only) |
|---|---|---|
| **Input tokens** (text / image / video / audio) | `$1.50 / 1M tokens` | `~$0.75 / 1M tokens` |
| **Text / Thinking output tokens** | `$7.50 / 1M tokens` | `~$3.75 / 1M tokens` |
| **Image output tokens** | `$30.00 / 1M tokens` | `$15.00 / 1M tokens` |

**Per-Image Output Cost by Resolution:**

| Resolution | Output Tokens / Image | Standard Price / Image | Batch Price / Image |
|---|---|---|---|
| **1K** (~1 MP) | 1,120 | **$0.0336** | $0.0168 |
| **2K** (~4 MP) | 1,680 | **$0.0504** | $0.0252 |
| **4K** (~16 MP) | 3,780 | **$0.1130** | $0.0567 |
| **8K** (~67 MP) | 11,340 | **$0.3402** | $0.1701 |

**Multi-Layer Billing Rule (Critical):**  
In **layer decomposition** (3–6 layers) and **SVG layering**, **each generated raster layer counts as a separate output image**:
- Example: 4-layer decomposition at `1K` = `4 × $0.0336 = $0.1344` (+ minor input/thinking tokens).
- Example: 5-layer decomposition at `2K` = `5 × $0.0504 = $0.2520`.
- Example: 5-layer decomposition at `4K` = `5 × $0.1130 = $0.5650`.
- **Cost strategy:** Iterate at `1K` (`$0.0336`), lock layout/text/edits at `2K` (`$0.0504`), and only invoke `4K`/`8K` upscale or layer decomposition on approved winners.

### 4.2 Google AI Subscriptions vs. API Credits

| Plan | Monthly Cost | Consumer / Interactive Surfaces (5-hr Rolling + Weekly Quota) | Monthly API Credits (Claimed in AI Studio) |
|---|---|---|---|
| **Google AI Pro** | `$19.99/mo` | Gemini app (4× free), AI Studio Playground, Antigravity & Flow quotas | **$10/mo** |
| **Google AI Ultra 5x** | **`$99.99/mo`** | Gemini app (5× Pro), **Antigravity** high agentic quota (incl. built-in `image-generator`), **Google Flow** (10k–25k+ credits), Google Pics/Workspace | **$40/mo** |
| **Google AI Ultra 20x** | `$199.99/mo` | Gemini app (20× Pro), highest Antigravity/Flow quotas | **$100/mo** |

**What the Ultra 5x `$40/mo` API credit covers:**
- ~**1,190** standard `1K` images/month, OR
- ~**790** standard `2K` images/month, OR
- ~**350** standard `4K` images/month, OR
- ~**117** standard `8K` images/month (2× all numbers in Batch mode).

**Key Architectural Distinction for Agents:**
1. **Interactive / Antigravity quota** (Gemini app, AI Studio Playground, Antigravity's built-in `image-generator` subagent) draws from the user's Google AI Ultra subscription quota without needing a separate API key.
2. **Programmatic API / CLI scripts** (any agent on Claude, Codex, or shell scripts) call the Gemini Developer API using `GEMINI_API_KEY` (funded by the claimed `$40/mo` AI Studio credits + Cloud billing fallback) or Vertex AI (Cloud IAM).
3. **Never mix auth paths:** Passing an AI Studio `GEMINI_API_KEY` to a Vertex AI endpoint returns `403 Forbidden`.

---

## 5. API Integration Guide

### 5.1 Choosing an Endpoint: Interactions API vs. `generateContent`

| Criterion | **Interactions API** (`v1beta/interactions`) | **`generateContent`** (`v1beta/models/...:generateContent`) |
|---|---|---|
| **Status** | **Recommended / Standard** for new builds | Legacy (maintained for backward compatibility) |
| **Multi-turn State** | Native server-side via `previous_interaction_id` (no re-uploading raw bytes every turn) | Client must resend full conversation/image history |
| **Advanced Formats** | First-class `response_format` (`background: "transparent"`, `mime_type`, `image_size`, `aspect_ratio`) and `outputs[]` blocks | Via `generationConfig` / `imageConfig` |
| **Batch API (50% off)** | Not yet supported | **Supported** |
| **Hard Binary Masks (`BASE_IMAGE`/`MASK`)** | Verify SDK support; documented natively on `generateContent` with `imageMetadata.referenceType` | **Explicitly documented** with `BASE_IMAGE` + `MASK` |

**SDK requirement (if using Python SDK):** `pip install --upgrade google-genai`  
**Zero-SDK REST option:** Plain `urllib` / `curl` against `https://generativelanguage.googleapis.com/v1beta/...` with header `x-goog-api-key: $GEMINI_API_KEY` works with zero dependency bloat (matches the zero-SDK pattern used in lightweight agent tools).

---

### 5.2 Recipe 1 — Basic Generation & Stateful Multi-Turn Edit (REST / Interactions API)

```bash
# Turn 1: Generate
curl -s --max-time 300 -X POST \
  "https://generativelanguage.googleapis.com/v1beta/interactions" \
  -H "x-goog-api-key: $GEMINI_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Api-Revision: 2026-05-20" \
  -d '{
    "model": "gemini-nano-banana-3",
    "input": [
      {
        "type": "text",
        "text": "Studio product photo of a matte-black espresso tamper on honed walnut, soft north-window side light, 85mm macro lens, shallow depth of field."
      }
    ],
    "response_format": {
      "type": "image",
      "mime_type": "image/png",
      "aspect_ratio": "4:3",
      "image_size": "2K"
    }
  }'

# Turn 2: Spot-edit while preserving scene via previous_interaction_id
curl -s --max-time 300 -X POST \
  "https://generativelanguage.googleapis.com/v1beta/interactions" \
  -H "x-goog-api-key: $GEMINI_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Api-Revision: 2026-05-20" \
  -d '{
    "model": "gemini-nano-banana-3",
    "previous_interaction_id": "<INTERACTION_ID_FROM_TURN_1>",
    "input": "Change the tamper handle anodized color to brushed brass (#C5A059). Keep the wood grain, shadow geometry, camera angle, and lighting completely identical.",
    "response_format": {
      "type": "image",
      "mime_type": "image/png",
      "aspect_ratio": "4:3",
      "image_size": "2K"
    }
  }'
```

**Parsing `Interaction` outputs in Python:**
```python
import base64
from pathlib import Path
from google import genai

client = genai.Client(http_options={"api_version": "v1beta", "timeout": 300_000})

interaction = client.interactions.create(
    model="gemini-nano-banana-3",
    input="Minimalist ceramic vase on limestone plinth, editorial daylight",
    response_format={
        "type": "image",
        "mime_type": "image/png",
        "aspect_ratio": "1:1",
        "image_size": "2K",
    },
)

print("interaction_id:", interaction.id)
for idx, out in enumerate(interaction.outputs):
    if getattr(out, "data", None):
        ext = "svg" if "svg" in (out.mime_type or "") else "png"
        Path(f"out_{idx}.{ext}").write_bytes(base64.b64decode(out.data))
    elif getattr(out, "text", None):
        print(out.text)
```

---

### 5.3 Recipe 2 — Native Transparent Cutout (RGBA PNG)

```json
{
  "model": "gemini-nano-banana-3",
  "input": "Isometric brass steampunk compass game icon, crisp clean silhouette, subtle studio specular highlights",
  "response_format": {
    "type": "image",
    "background": "transparent",
    "mime_type": "image/png",
    "aspect_ratio": "1:1",
    "image_size": "2K"
  }
}
```
> **Gotcha:** Setting `"background": "transparent"` with `"mime_type": "image/jpeg"` throws `400 INVALID_ARGUMENT`. Always use `"image/png"`.

---

### 5.4 Recipe 3 — Raster Layer Decomposition (3–6 Registered Layers)

Splits an input image (or generated scene) into pixel-aligned full-canvas RGBA PNGs:
- **Layer 0:** Clean background with foreground objects removed and **inpainted**.
- **Layers 1–N:** Individual subjects, props, or text elements on full-canvas transparent PNGs at exact spatial coordinates.

```json
{
  "model": "gemini-nano-banana-3",
  "input": [
    {"type": "image", "mime_type": "image/png", "data": "<BASE64_SOURCE_PNG>"},
    {
      "type": "text",
      "text": "Decompose this image into separate full-canvas registered layers: (1) clean inpainted background with foreground removed, (2) isolated foreground subject on transparent RGBA, (3) foreground typography on transparent RGBA."
    }
  ],
  "generation_config": {
    "thinking_level": "medium"
  },
  "response_format": {
    "type": "image",
    "mime_type": "image/png",
    "aspect_ratio": "1:1",
    "image_size": "2K"
  }
}
```
> **Critical Trap:** Do **NOT** pass `"background": "transparent"` during layer decomposition. Leave `background` unset (or `"auto"`). Forcing `"transparent"` strips transparency onto Layer 0 and destroys the inpainted backdrop.

---

### 5.5 Recipe 4 — Editable Layered SVG (`svg_layering`)

Generates a structured SVG containing separated graphic/image layers plus **live editable `<text>` nodes** so downstream code or designers can modify copy, fonts, or colors without regenerating the art.

```json
{
  "model": "gemini-nano-banana-3",
  "input": "Clean modern poster layout for 'AUTUMN COFFEE FESTIVAL — OCT 18', bold geometric sans headline, warm terracotta botanical illustration, generous whitespace",
  "generation_config": {
    "thinking_level": "high",
    "image_config": {
      "task": "svg_layering"
    }
  },
  "response_format": {
    "type": "image",
    "aspect_ratio": "3:4",
    "image_size": "2K"
  }
}
```

---

### 5.6 Recipe 5 — Hard Binary-Mask Inpainting (`BASE_IMAGE` + `MASK`)

When natural-language spot editing isn't strict enough, lock exact pixels with a binary PNG mask (`white > 127` = edit region, `black <= 127` = frozen original pixels).

```python
from google import genai
from google.genai import types

client = genai.Client(http_options={"api_version": "v1beta"})

# Inline bytes (Developer API / AI Studio) or FileData URI (Files API / GCS on Vertex)
base_bytes = open("scene_1024.png", "rb").read()
mask_bytes = open("mask_binary_1024.png", "rb").read()

response = client.models.generate_content(
    model="gemini-nano-banana-3",
    contents=[
        types.Part(
            inline_data=types.Blob(data=base_bytes, mime_type="image/png"),
            image_metadata=types.ImageMetadata(
                reference_type=types.ImageReferenceType.BASE_IMAGE
            ),
        ),
        types.Part(
            inline_data=types.Blob(data=mask_bytes, mime_type="image/png"),
            image_metadata=types.ImageMetadata(
                reference_type=types.ImageReferenceType.MASK
            ),
        ),
        types.Part.from_text(
            text="Replace the masked region with a brushed-brass mid-century floor lamp matching the room's warm side lighting."
        ),
    ],
    config=types.GenerateContentConfig(
        response_modalities=["TEXT", "IMAGE"],
        thinking_config=types.ThinkingConfig(thinking_level="MEDIUM"),
        image_config=types.ImageConfig(
            image_output_options=types.ImageOutputOptions(mime_type="image/png")
        ),
    ),
)
```

**Hard Constraints on Binary Masks:**
1. Mask **must** be lossless `image/png` (JPEG triggers `400 INVALID_ARGUMENT`).
2. `BASE_IMAGE` and `MASK` **must** have identical width and height (`512×512` up to `2K` budget).
3. Maximum **one** `BASE_IMAGE` and **one** `MASK` per turn.
4. **Cannot** combine with `4K`/`8K` output in the same call — edit at native resolution, then upscale in a second call.

---

### 5.7 Recipe 6 — Deterministic Upscaling (`2K` / `4K` / `8K`)

Upsamples an approved image while preserving textures, typography, and geometry without a generative redraw:
- Set `image_config.task = "upscale"` and target resolution (`"2K"`, `"4K"`, or `"8K"`).
- **Mandatory 8K staging rule:** Input must already be at least `2K`. If starting from `1K`, run `1K → 2K` first, then `2K → 8K`.

---

### 5.8 Recipe 7 — Live Google Web & Image Search Grounding

Useful for real-world products, landmarks, current data visualizations, uniforms, architecture, or verified visual entities:

```json
{
  "model": "gemini-nano-banana-3",
  "input": "Create an editorial infographic comparing the current 5-day forecast and recommended jacket layers for Boston.",
  "tools": [
    {
      "google_search": {
        "search_types": ["web_search", "image_search"]
      }
    }
  ],
  "response_format": {
    "type": "image",
    "mime_type": "image/png",
    "aspect_ratio": "16:9",
    "image_size": "2K"
  }
}
```
- `"web_search"`: facts, current events, live numbers.
- `"image_search"`: grounding real-world visual appearance of specific objects/places/species/equipment.

---

### 5.9 Recipe 8 — Promptable Visual Perception (Segmentation, Depth, Surface Normals)

Nano Banana 3 unifies dense computer vision into image-to-image generation by outputting **pixel-aligned RGB-encoded lossless PNGs** that you decode deterministically in Python/NumPy:

1. **Specify an unambiguous RGB contract** in the prompt + request `mime_type: "image/png"` (lossless — never JPEG, which corrupts channel math!).
2. **Decode deterministically** on disk with `PIL` + `numpy`.

**Three Proven Prompt Contracts:**
- **Referring / Instance Segmentation:**
  > *"Output a pixel-aligned lossless segmentation map matching the input dimensions exactly. Paint every distinct instance of `<target>` in a separate flat solid bright color on a pure black (`#000000`) background. No shading, no antialiasing, no borders, no labels."*
  - Works on open-vocabulary or reasoning-heavy queries (e.g., *"only the mug currently being held"*, *"every handwritten letter 'e'"*, *"damaged roof tiles"*).
- **Steerable Monocular Metric Depth:**
  > *"Output a pixel-aligned depth map matching the input dimensions exactly using a smooth linear rainbow/turbo spectrum from near (red, 0.5m) to far (violet, 10m). Measure depth **through** transparent glass panes to the objects behind them."* (Or *"stop at the glass surface"*.)
- **Camera-Space 3D Surface Normals:**
  > *"Output a pixel-aligned camera-space 3D surface normal map matching the input dimensions exactly, encoding unit vectors `(nx, ny, nz)` into RGB `(R=(nx+1)/2, G=(ny+1)/2, B=(nz+1)/2)`. Strip all albedo, textures, and shadows."*

---

## 6. Prompting Best Practices for Agents

1. **Use structured, full-sentence prompts:**  
   `[Shot / Format] + [Subject] + [Setting / Background] + [Lighting] + [Camera / Style / Material Details]`
2. **Wrap exact text in quotation marks:**  
   Always quote literal copy (e.g., `a brass plaque reading "EST. 1984"`). Use `2K`+ or `svg_layering` whenever small text matters.
3. **Label multi-image references explicitly (up to 14 images):**  
   *"Use Image 1 for the character's face and hair, Image 2 for the exact pose and camera framing, and Image 3 for the watercolor texture and palette."*
4. **For edits, always state BOTH what changes AND what stays frozen:**  
   *"Change the ceramic glaze to cobalt blue (`#1D4ED8`), while keeping the table surface, cast shadow, camera lens, and background untouched."*
5. **Use hex codes and named fonts:**  
   Nano Banana 3 responds reliably to explicit hex color codes (`#7C3AED`) and named typography styles.
6. **Choose `thinking_level` deliberately:**
   - `minimal` / `low`: Simple textures, quick drafts, straightforward cutouts.
   - `medium`: Layer decomposition, multi-reference compositing, binary mask edits.
   - `high`: Complex spatial layouts, dense typography, `svg_layering`, multi-object scenes, visual perception with reasoning rules.
7. **Combine with deterministic control where precision is non-negotiable:**  
   Nano Banana 3 still has documented left/right and 3D-physics limitations (Section 7). For domains with strict geometric, anatomical, or brand rules (engineering diagrams, sports biomechanics, UI mockups, exact logos), feed it a **3D render / wireframe / layout blueprint + binary mask** and composite crisp vector typography or telemetry overlays deterministically afterward.

---

## 7. Documented Limitations & Failure Modes (Model Card — Dec 8, 2026)

Agents **must** plan around these official DeepMind Model Card limitations:

1. **Small text degrades at `1K`:** Blurry or misspelled micro-copy at `1K`. **Mitigation:** Generate at `2K`, use `svg_layering`, or composite critical text deterministically with SVG/`resvg`.
2. **Gradual drift over long edit chains:** Much better than v2.1, but 6+ sequential turns can still soften faces or shift small logos. **Mitigation:** Branch from the last clean checkpoint `interaction_id`, or re-anchor with the original reference image.
3. **Doodle / mask boundary artifacts:** Hand-drawn masks or vague regions can leave residual ink/halo edges. **Mitigation:** Use crisp, slightly dilated binary PNG masks and specify lighting/edge integration in the prompt.
4. **Left/Right & spatial confusion:** Complex relative spatial prose (*"to the left of the person facing away on the right"*) still trips the model. **Mitigation:** Supply a reference layout/blueprint image rather than describing geometry purely in text.
5. **Pose stickiness during edits:** Edited subjects tend to cling to their input pose instead of re-posing dramatically. **Mitigation:** Change poses via a reference pose image or generate fresh with character reference images rather than trying to bend an existing figure via spot-edit.
6. **Strict 3D physics & factual edge cases:** Flash-based world knowledge can still miss niche domain physics or fine mechanical details. **Mitigation:** Enable `image_search` grounding or provide ground-truth visual references + run automated/human QA.
7. **Relative benchmark weaknesses:** Slightly behind GPT-Image-2.5/2.6 on strict multi-constraint color grading; occasionally behind Nano Banana 2.1 on pure abstract stylization.

---

## 8. Quick Decision Checklist for Agents

Before making a Nano Banana 3 call:
- [ ] **Drafting / exploring?** Use `1K` (`$0.0336`) and `thinking_level: "low"` or `"medium"`.
- [ ] **Needs transparent background?** Set `background: "transparent"` AND `mime_type: "image/png"`.
- [ ] **Decomposing into layers?** Leave `background` unset/`"auto"`, budget `3–6×` per-image cost, set timeout `≥ 300s`.
- [ ] **Needs editable text / poster / UI layout?** Use `task: "svg_layering"` + `thinking_level: "high"` (or composite deterministic SVG afterward).
- [ ] **Strict region lock?** Use `BASE_IMAGE` + lossless binary PNG `MASK` at identical `512–2K` resolution.
- [ ] **Print / large-format hero?** Lock composition at `2K`, then run `task: "upscale"` to `4K` or `8K`.
- [ ] **Real-world accuracy needed?** Add `tools: [{"google_search": {"search_types": ["web_search", "image_search"]}}]`.
- [ ] **Using automated perception?** Prompt an exact RGB encoding contract, request lossless `image/png`, decode in NumPy.
