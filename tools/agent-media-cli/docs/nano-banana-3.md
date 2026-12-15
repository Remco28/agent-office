# Google Nano Banana 3 (`gemini-nano-banana-3`) — Agent Reference

> **Status:** Verified **2026-12-15** (model released **2026-12-08** by Google DeepMind).  
> **CLI Capability:** `agent-media image <generate|edit|cutout|decompose|mask-edit|upscale|svg-layout>`  
> **Primary Official Portal:** `https://ai.google.dev/gemini-api/docs/image-generation` and `https://aistudio.google.com/models/nano-banana`  
> **API Endpoints (`v1beta`):**
> - Interactions API (recommended): `POST https://generativelanguage.googleapis.com/v1beta/interactions` (header `Api-Revision: 2026-05-20`)
> - `generateContent` (hard binary masks & batch): `POST https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-3:generateContent`

---

## 0. Quick `agent-media` CLI Examples

Always start with `--dry-run` to inspect the exact resolved model, payload summary, estimated USD cost, and remaining monthly budget before spending credits:

```bash
# Draft generation at 1K ($0.0336)
agent-media image generate --prompt "Editorial studio photo of a matte-black espresso tamper on honed walnut, north window light" --aspect 4:3 --size 1K --out tamper.png --dry-run

# Stateful multi-turn edit (or reference-based edit)
agent-media image edit --prev "<INTERACTION_ID>" --prompt "Change the tamper handle to brushed brass (#C5A059); keep lighting, wood grain, and camera identical." --size 2K --out tamper_brass.png

# Native transparent RGBA cutout (always PNG)
agent-media image cutout --prompt "Isometric brass compass game icon, clean silhouette" --size 2K --clean-rgba --out compass.png

# Raster layer decomposition (3-6 pixel-registered layers; Layer 0 = inpainted background)
agent-media image decompose --image scene.png --layers 4 --size 1K --out-dir ./layers/

# Hard binary-mask inpainting (white > 127 = edit, black <= 127 = byte-exact frozen)
agent-media image mask-edit --base scene.png --mask mask_binary.png --prompt "Replace the masked area with a brushed-brass floor lamp" --out edited.png

# Deterministic non-redraw upscale (auto-stages 1K -> 2K -> 8K if needed)
agent-media image upscale --image hero_1k.png --to 8K --out hero_8k.png

# Editable layered SVG with live <text> nodes
agent-media image svg-layout --prompt "Minimalist poster reading 'AUTUMN COFFEE FESTIVAL — OCT 18'" --aspect 3:4 --size 2K --out-dir ./poster/
```

---

## 1. Executive Summary

**Nano Banana 3** (`gemini-nano-banana-3`) is Google DeepMind's natively multimodal image generation, structural editing, and visual perception model. Adapted from **Gemini 3.6 Flash** with extended reasoning capabilities, it natively outputs:

1. **Standard raster generation & multi-turn edits** (`1K`, `2K`, `4K` native; up to 14 reference images; server-side edit state via `previous_interaction_id`).
2. **Native RGBA alpha transparency** (`background: "transparent"` + `mime_type: "image/png"`).
3. **Raster layer decomposition** (3–6 pixel-registered full-canvas layers: Layer 0 = inpainted clean background, Layers 1–N = transparent foreground layers).
4. **Editable layered SVGs** (`task: "svg_layering"` with `thinking_level: "high"` — vector layout with separated layers and live `<text>` nodes).
5. **Hard binary-mask inpainting** (`BASE_IMAGE` + lossless PNG `MASK`, white = edit, black = preserve).
6. **Promptable Visual Perception** (zero-shot 2D semantic/instance/referring segmentation, monocular metric depth, and camera-space 3D surface normals via RGB-encoded lossless PNGs).
7. **Deterministic non-redraw upscaling** (`task: "upscale"` to `2K`, `4K`, or `8K` / ~67 MP).
8. **Live Google Web + Image Search grounding** (`web_search`, `image_search`, or `both`).

All outputs automatically carry an invisible **SynthID** watermark and **C2PA Content Credentials**.

---

## 2. Model Family & When to Choose What

| Model | Model ID | Max Res | Strengths | Typical Cost (1K / 2K / 4K / 8K) | When to Pick |
|---|---|---|---|---|---|
| **Nano Banana 3** *(Default)* | `gemini-nano-banana-3` | **8K** | Layer decomposition, native RGBA alpha, layered SVGs, binary masks, promptable perception, 8K upscale, best edit consistency. | `$0.0336` / `$0.0504` / `$0.1130` / `$0.3402` | **Default choice** for almost all image generation, editing, cutouts, layers, SVGs, masks, perception, and print-grade assets. |
| **Nano Banana 2.1** | `gemini-nano-banana-2.1` | 4K | Fast 1K–4K baseline; occasionally preferred on pure abstract stylization. | `$0.0336` / `$0.0504` / `$0.1130` / N/A | Only when A/B testing pure abstract stylization. |
| **Nano Banana 2 Lite** | `gemini-3.1-flash-lite-image` | 4K | Ultra-low latency drafts. | Lower than v3 | High-volume throwaway thumbnails/drafts. |
| **Nano Banana Pro** | `gemini-3-pro-image-preview` | 4K | Legacy Pro-tier diagrams; **no** v3 layers/SVG/8K. | `~$0.134` / `~$0.24` | Legacy workflows only. |

---

## 3. Specifications & Hard Limits

| Parameter | Specification |
|---|---|
| **Model ID** | `gemini-nano-banana-3` |
| **API Version** | `v1beta` (required for transparency, layering, SVG, masks, 8K) |
| **Reference Images Limit** | Up to **14 reference images** per request (recommended: up to 10 objects + 4 characters) |
| **Thinking Levels** | `minimal` (alias `low`), `medium`, `high` |
| **Native Generation Tiers** | `1K` (~1 MP), `2K` (~4 MP), `4K` (~16 MP) |
| **Upscale Tiers** | `2K`, `4K` (~16 MP), `8K` (~67 MP) |
| **8K Upscale Rule** | Source image **must be >= 2K** (long side >= 2048 px); `agent-media image upscale` auto-stages `1K -> 2K -> 8K` |
| **Preset Aspect Ratios (14)** | `1:1`, `4:5`, `3:4`, `2:3`, `9:16`, `5:4`, `4:3`, `3:2`, `16:9`, `21:9`, `1:4`, `4:1`, `1:8`, `8:1` |
| **Client Timeout** | Set **>= 300 seconds** (layer decomposition, SVG layering, perception maps, and 8K upscaling are compute-heavy) |
| **Watermarking** | Automatic invisible **SynthID** + **C2PA** metadata |

---

## 4. Pricing & Cost Discipline

> **No free API tier** for `gemini-nano-banana-3`. Programmatic calls require a paid `GEMINI_API_KEY` (funded by Google AI Ultra `$40/mo` AI Studio credits + Cloud billing fallback). Never send an AI Studio key to a Vertex AI endpoint (`403 Forbidden`).

| Resolution | Output Tokens / Image | Standard (PayGo) | Batch (`generateContent` only, 50% off) |
|---|---|---|---|
| **1K** (~1 MP) | 1,120 | **$0.0336** | $0.0168 |
| **2K** (~4 MP) | 1,680 | **$0.0504** | $0.0252 |
| **4K** (~16 MP) | 3,780 | **$0.1130** | $0.0567 |
| **8K** (~67 MP) | 11,340 | **$0.3402** | $0.1701 |

- **Input tokens:** `$1.50 / 1M` tokens.
- **Multi-Layer Billing Rule:** Each generated raster layer in `decompose` (3–6 layers) or `svg-layout` counts as a separate output image (e.g., 4 layers at `1K` = `4 × $0.0336 = $0.1344`).
- **Workflow rule:** Draft at `1K`, lock layout/copy at `2K`, and run `4K`/`8K` upscaling or layer decomposition only on approved winners.

---

## 5. Critical API Traps & Guardrails

1. **Cutouts require PNG:** Setting `background: "transparent"` with `mime_type: "image/jpeg"` throws `400 INVALID_ARGUMENT`. Always use `image/png`.
2. **Never set `background: "transparent"` during `decompose`:** Leave `background` unset so Layer 0 keeps its inpainted clean backdrop (`agent-media image decompose` enforces this automatically).
3. **Binary mask rules (`mask-edit`):**
   - Mask must be lossless `image/png` (JPEG throws `400 INVALID_ARGUMENT`).
   - `BASE_IMAGE` and `MASK` must have identical width and height within the `512×512` .. ~`4.5 MP` (`2K`) budget.
   - Cannot combine with `4K`/`8K` output in the same call — edit at native resolution, then `agent-media image upscale`.
   - `agent-media image mask-edit` re-composites pixels outside the mask byte-exact from `BASE_IMAGE` and verifies `changed_outside_px == 0`.
4. **8K upscaling requires >= 2K input:** `agent-media image upscale --to 8K` automatically stages `1K -> 2K -> 8K` when the source's long side is `< 2048 px`.
5. **Promptable Visual Perception:** Always request lossless `image/png` (never JPEG) and specify an exact RGB encoding contract in the prompt so downstream Python can decode IDs/depth/normals deterministically.

---

## 6. Prompting Best Practices & Model Card Limits

1. **Structured full sentences:** `[Shot/Format] + [Subject] + [Setting/Background] + [Lighting] + [Camera/Material Details]`.
2. **Quote exact copy:** Wrap literal text in quotation marks (`a brass plaque reading "EST. 1984"`). Use `2K`+ or `svg-layout` when small text matters (micro-text blurs at `1K`).
3. **Label references explicitly:** *"Use Image 1 for the character's face, Image 2 for the exact pose and framing, Image 3 for the palette."*
4. **State both what changes AND what stays frozen** on edits.
5. **Match `thinking_level` to complexity:** `low`/`minimal` for drafts/cutouts, `medium` for layers/masks, `high` for dense layouts, `svg-layout`, and perception.
6. **Plan around Model Card limits:** Long edit chains (6+ turns) drift (branch from clean `interaction_id` checkpoints); complex left/right prose and dramatic re-posing fail reliably (supply a reference layout or pose image instead).
