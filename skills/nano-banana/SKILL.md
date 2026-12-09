---
name: nano-banana
description: Generate, edit, decompose, vectorize, upscale, or analyze images with Google Nano Banana 3 (gemini-nano-banana-3). Covers picking the right mode (native RGBA cutouts, 3-6 layer decomposition, editable layered SVGs, hard binary-mask inpainting, promptable visual perception, 4K/8K upscaling, Search and Image grounding), critical API traps, and Ultra 5x subscription vs. AI Studio API credit billing. Use whenever a task involves generating or editing visual assets, isolating cutouts or layers, creating editable poster or diagram SVGs, or extracting segmentation, depth, or surface normal maps.
---

# Nano Banana 3

Use Google Nano Banana 3 (`gemini-nano-banana-3`, released 2026-12-08) as the default image generation, editing, layering, upscaling, and visual perception model across projects.

Two companion files sit beside this one:

- [`reference.md`](reference.md): full technical reference with `v1beta` REST and Python SDK payloads, prompting contracts, and model card limits.
- [`guide.html`](guide.html): offline visual cheat sheet for the human (clickable in T3 Code), with an architecture diagram, mode decision map, cost ladder, and billing split.

There is intentionally no shared CLI wrapper yet. Experiment directly via Antigravity's built-in `image-generator`, AI Studio Playground, or ad-hoc `curl`/Python calls from `reference.md` before deciding whether a CLI tool is worth maintaining.

## When to reach for Nano Banana 3

- **Default (`gemini-nano-banana-3`):** almost every generation, multi-turn edit, transparent cutout, layer split, editable SVG, binary-mask edit, visual perception map, and 4K/8K upscale.
- **When to pick something else:**
  - `gemini-3.1-flash-lite-image` (Nano Banana 2 Lite) for throwaway high-volume draft thumbnails where edit precision does not matter.
  - `gemini-nano-banana-2.1` only when A/B testing pure abstract stylization if v3 feels too literal.
  - `gemini-3-pro-image-preview` (Nano Banana Pro) only for legacy workflows or if a dense reasoning diagram still beats v3 at `thinking_level: "high"` (costs 3-4x v3 and lacks layers, SVG, and 8K).
  - External fallback (GPT-Image-2.5/2.6) when cross-checking strict multi-constraint color grading.

## Pick the right mode

| Goal | Mode and key parameters | Thinking | Cost note |
|---|---|---|---|
| New image or stateful spot edit | `v1beta/interactions` + `previous_interaction_id` (up to 14 ref images) | `low` / `medium` | Draft at `1K` (`$0.0336`), lock at `2K` (`$0.0504`) |
| Transparent cutout (icon, sprite, sticker) | `response_format.background: "transparent"` + `mime_type: "image/png"` | `low` / `medium` | Same as single `1K`/`2K` image |
| Editable raster stack (3-6 layers) | Prompt for registered full-canvas layers; leave `background` unset or `"auto"` | `medium` | **3-6x** per-image price (each layer bills separately) |
| Poster, diagram, or UI with editable text | `image_config.task: "svg_layering"` (outputs separated layers + live `<text>`) | `high` | Bills per generated raster layer inside the SVG |
| Exact pixel-locked region edit | `generateContent` with `BASE_IMAGE` + lossless binary PNG `MASK` (white = edit, black = keep) | `medium` | Native `512-2K` only; upscale in a second call |
| Print or large-format hero | `image_config.task: "upscale"` to `2K`, `4K`, or `8K` (~67 MP) | `low` | `4K` `$0.1130`, `8K` `$0.3402`; input must be `>= 2K` for `8K` |
| Factual or real-world visual accuracy | `tools: [{"google_search": {"search_types": ["web_search", "image_search"]}}]` | `medium` / `high` | Standard image tier + search grounding |
| Segmentation, metric depth, 3D normals | Prompt an exact RGB encoding contract + lossless `image/png`, decode in NumPy | `high` | Standard image tier; never use JPEG |

Exact JSON and Python payloads for every row above are in [`reference.md`](reference.md).

## Subscription vs. API credits

Frank's **Google AI Ultra 5x (`$99.99/mo`)** subscription and programmatic API calls use two separate lanes:

1. **Interactive and Antigravity quota (no API key):** Gemini app (5x Pro), AI Studio Playground, Antigravity's built-in `image-generator` subagent, and Google Flow draw from the subscription's rolling 5-hour and weekly quota. Use this first for interactive exploration or when running inside Antigravity.
2. **Programmatic API (`GEMINI_API_KEY`, `$40/mo` AI Studio credits):** Shell scripts, Python tools, and Claude or Codex agents call the Gemini Developer API on a paid key. There is **no free API tier** for `gemini-nano-banana-3`. Overflow past the claimed `$40/mo` AI Studio credit falls back to Cloud billing.
3. **Never mix auth paths:** Sending an AI Studio `GEMINI_API_KEY` to a Vertex AI endpoint returns `403 Forbidden`.

### Cost discipline

Standard per-image output pricing (Batch API on `generateContent` is **50% off**; Interactions API does not support Batch yet):

| Tier | Approx. pixels | Standard | Batch (50% off) | Fits in `$40/mo` credit (std) |
|---|---|---|---|---|
| `1K` | ~1 MP (`1024x1024`) | `$0.0336` | `$0.0168` | ~1,190 images |
| `2K` | ~4 MP (`2048x2048`) | `$0.0504` | `$0.0252` | ~790 images |
| `4K` | ~16 MP (`4096x4096`) | `$0.1130` | `$0.0567` | ~350 images |
| `8K` | ~67 MP (`8192x8192`) | `$0.3402` | `$0.1701` | ~117 images |

**Workflow rule:** Iterate at `1K`, lock layout and typography at `2K`, and run `4K`/`8K` upscaling or 3-6 layer decomposition only on approved winners. Remember that a 5-layer decomposition at `4K` costs `5 x $0.1130 = $0.5650`.

## Critical traps and guardrails

- **Always use `v1beta` and a timeout of at least `300s`.** Layering, SVG output, perception maps, and 8K upscales are slow and fail on default HTTP timeouts.
- **Cutouts require PNG.** `background: "transparent"` with `mime_type: "image/jpeg"` throws `400 INVALID_ARGUMENT`.
- **Never set `background: "transparent"` on layer decomposition.** Leave `background` unset or `"auto"`, or Layer 0 loses its inpainted clean backdrop.
- **Stage `8K` upscales from at least `2K`.** Starting from `1K` requires two calls (`1K -> 2K`, then `2K -> 8K`).
- **Binary mask rules are strict.** Mask must be lossless `image/png`, exact same width and height as `BASE_IMAGE` (`512-2K` budget), at most one `BASE_IMAGE` and one `MASK` per turn, and cannot be combined with `4K`/`8K` output in the same call.
- **Perception outputs must be lossless PNG.** JPEG compression corrupts RGB channel math for segmentation IDs, depth ramps, and surface normal vectors.
- **Plan around Model Card limits:**
  - Micro-text blurs at `1K`: generate at `2K`, use `svg_layering`, or composite exact text deterministically with SVG and `resvg`.
  - Long edit chains (6+ turns) drift: branch from the last clean `interaction_id` or re-anchor with the original reference image.
  - Complex left/right prose and dramatic re-posing fail reliably: pass a layout blueprint or pose reference image instead of describing geometry in words.
  - Strict 3D physics or niche mechanical details need `image_search` grounding or ground-truth visual references plus QA.
- **Smoke-test day-1 schemas.** `v1beta` payloads for a new model can shift; test any automated script with one `1K` call before launching a batch.
- **Provenance is always on.** Every output carries an invisible SynthID watermark and C2PA Content Credentials.

## Prompting quick rules

1. Write full structured sentences: `[Shot/Format] + [Subject] + [Setting] + [Lighting] + [Camera/Material details]`.
2. Wrap literal copy in quotation marks (`a brass plaque reading "EST. 1984"`).
3. Label multi-image references explicitly (up to 14 images, recommended max 10 objects + 4 characters): *"Use Image 1 for the face, Image 2 for the pose, Image 3 for the palette."*
4. On edits, state **both** what changes and what stays frozen.
5. Use hex color codes (`#1D4ED8`) and named typography styles, and match `thinking_level` to complexity (`low` for simple cutouts/drafts, `medium` for layers/masks, `high` for dense layouts, `svg_layering`, and reasoning perception).
