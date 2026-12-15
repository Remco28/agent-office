"""Google Gemini Developer API (`v1beta`) provider adapter.

Implements all 4 v1 capabilities with zero SDK dependencies (`urllib.request`):
  - image:  Nano Banana 3 (`gemini-nano-banana-3`) via `/v1beta/interactions` and `:generateContent`
  - music:  Lyria 4 / Lyria 3.5 (`lyria-4`, `lyria-3.5`) via `/v1beta/interactions`
  - video:  Veo 3.1 (`veo-3.1-generate-preview` et al.) via `:predictLongRunning` + async polling
  - judge:  Gemini Decisions API (`gemini-decision-1`, `gemini-decision-2`) via `/v1beta/decisions`
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import json
import time
from pathlib import Path
from typing import Any

from ..errors import MediaApiError, MediaUsageError
from ..http_util import http_download_bytes, http_get_json, http_post_json, redact_payload
from ..media_util import (
    clean_rgba_alpha_pil,
    composite_outside_mask_pil,
    encode_pil_png,
    guess_image_mime,
    guess_media_mime,
    has_alpha_channel,
    image_size,
    load_binary_mask_pil,
    nearest_aspect,
    read_image_part,
    save_png_bytes,
)
from ..registry import ModelSpec
from ..rubric import (
    aggregate_pairwise_results,
    evaluate_rubric_answers,
    generate_swiss_pairs,
    load_rubric,
    rubric_to_decisions_questions,
    select_stage1_shortlist,
)
from .base import ExecutionPlan, ExecutionResult, MediaProvider

DEFAULT_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
INTERACTIONS_API_REVISION = "2026-05-20"

# Nano Banana 3 constants (verified against docs/nano-banana-3.md)
IMAGE_ASPECTS = (
    "1:1", "4:5", "3:4", "2:3", "9:16", "5:4", "4:3", "3:2",
    "16:9", "21:9", "1:4", "4:1", "1:8", "8:1",
)
IMAGE_GEN_SIZES = ("1K", "2K", "4K")
IMAGE_UPSCALE_SIZES = ("2K", "4K", "8K")
IMAGE_THINKING = ("minimal", "medium", "high")
IMAGE_THINKING_ALIASES = {"low": "minimal"}
IMAGE_BACKGROUNDS = ("auto", "transparent", "opaque")
IMAGE_GROUNDING = {
    "web": ["web_search"],
    "image": ["image_search"],
    "both": ["web_search", "image_search"],
}
IMAGE_MAX_REFS = 14
IMAGE_MIN_LAYERS, IMAGE_MAX_LAYERS = 3, 6
IMAGE_TWO_K_LONG_SIDE = 2048
MASK_EDIT_MIN_PX = 512 * 512
MASK_EDIT_MAX_PX = 4_500_000
IMAGE_PRICE_USD = {"1K": 0.0336, "2K": 0.0504, "4K": 0.1130, "8K": 0.3402}
IMAGE_INPUT_USD_PER_TOKEN = 1.50 / 1_000_000
EST_TOKENS_PER_INPUT_IMAGE = 1120
EST_CHARS_PER_TEXT_TOKEN = 4

# Lyria constants (verified live against v1beta/interactions: audio/mp3, audio/wav, audio/ogg_opus)
MUSIC_FORMATS = {"mp3": "audio/mp3", "wav": "audio/wav", "ogg": "audio/ogg_opus"}
MUSIC_DEFAULT_PRICE_USD = {
    "lyria-4": 0.10,
    "lyria-3.5": 0.08,
    "lyria-3-clip-preview": 0.04,
}

# Video constants (Gemini Omni 1.2 Flash via v1beta/interactions + legacy Veo 3.1 via predictLongRunning)
VIDEO_ASPECTS = ("16:9", "9:16")
VIDEO_RESOLUTIONS = ("360p", "720p", "1080p", "4K", "4k")
OMNI_VIDEO_RESOLUTIONS = ("360p", "720p", "1080p", "4K")
OMNI_VIDEO_MIN_S, OMNI_VIDEO_MAX_S = 3, 15
OMNI_VIDEO_MAX_REFS = 6
VEO_VIDEO_RESOLUTIONS = ("720p", "1080p", "4k")
VIDEO_DURATIONS = (4, 6, 8)
VIDEO_MAX_REFS = 3
VIDEO_MAX_SAMPLES = 2

# Decisions constants
JUDGE_RESOLUTIONS = ("low", "medium", "high", "ultra_high")
DECISIONS_INPUT_USD_PER_TOKEN = 0.10 / 1_000_000


def _check_png_out(out: Path, what: str) -> Path:
    if out.suffix.lower() != ".png":
        raise MediaUsageError(f"{what} --out must be a .png path (lossless PNG output), got '{out.name}'")
    return out


def _normalize_thinking(val: str | None) -> str | None:
    if val is None:
        return None
    mapped = IMAGE_THINKING_ALIASES.get(val, val)
    if mapped not in IMAGE_THINKING:
        raise MediaUsageError(f"--thinking must be one of minimal|low|medium|high, got '{val}'")
    return mapped


def _image_response_format(
    aspect: str | None,
    size: str | None,
    *,
    mime: str | None = "image/png",
    background: str | None = None,
) -> dict:
    rf: dict[str, Any] = {"type": "image"}
    if background:
        rf["background"] = background
    if mime:
        rf["mime_type"] = mime
    if aspect:
        rf["aspect_ratio"] = aspect
    if size:
        rf["image_size"] = size
    return rf


def _count_image_payload_inputs(payloads: list[dict]) -> tuple[int, int]:
    chars, images = 0, 0
    for payload in payloads:
        items = list(payload.get("input") or []) if isinstance(payload.get("input"), list) else []
        if isinstance(payload.get("input"), str):
            chars += len(payload["input"])
        for c in payload.get("contents") or []:
            items.extend(c.get("parts") or [])
        for it in items:
            if isinstance(it, dict):
                if it.get("type") == "image" or "inlineData" in it:
                    images += 1
                chars += len(it.get("text") or "")
    return chars, images


def _estimate_image_cost(payloads: list[dict], output_sizes: list[str], spec: ModelSpec) -> dict:
    price_map = spec.pricing.get("per_image_output") or IMAGE_PRICE_USD
    chars, images = _count_image_payload_inputs(payloads)
    in_tokens = chars // EST_CHARS_PER_TEXT_TOKEN + images * EST_TOKENS_PER_INPUT_IMAGE
    out_usd = sum(float(price_map.get(s, IMAGE_PRICE_USD[s])) for s in output_sizes)
    in_usd = in_tokens * IMAGE_INPUT_USD_PER_TOKEN
    return {
        "currency": "USD",
        "output_images": len(output_sizes),
        "output_sizes": list(output_sizes),
        "output_usd": round(out_usd, 4),
        "input_tokens_est": int(in_tokens),
        "input_usd_est": round(in_usd, 6),
        "total_usd_est": round(out_usd + in_usd, 4),
        "basis": (
            f"{spec.model_id} standard PayGo; each raster layer bills as one output image; "
            f"input ~{EST_TOKENS_PER_INPUT_IMAGE} tokens/image + chars/{EST_CHARS_PER_TEXT_TOKEN}; "
            "excludes thinking tokens"
        ),
    }


def _decompose_prompt(layers: int, extra: str | None = None) -> str:
    txt = (
        f"Decompose this image into exactly {layers} separate full-canvas, pixel-registered layers at the exact "
        "input dimensions: layer 0 = the clean background with every foreground element removed and inpainted; "
        f"layers 1-{layers - 1} = each distinct foreground subject, prop or text element isolated on its own "
        "transparent RGBA canvas at its exact original position. Do not move, redraw or restyle anything."
    )
    return f"{txt} {extra.strip()}" if extra and extra.strip() else txt


def _upscale_stages(w: int, h: int, to: str) -> list[str]:
    if to not in IMAGE_UPSCALE_SIZES:
        raise MediaUsageError(f"--to must be one of {', '.join(IMAGE_UPSCALE_SIZES)}")
    if to == "8K" and max(w, h) < IMAGE_TWO_K_LONG_SIDE:
        return ["2K", "8K"]
    return [to]


def _parse_interaction(body: dict) -> tuple[str | None, list[dict], list[str], dict | None]:
    """Parse Interactions API output across both `outputs[]` and `steps[].content[]` shapes.

    Returns (interaction_id, blobs, texts, song_plan_obj_or_none).
    """
    blobs: list[dict] = []
    texts: list[str] = []
    song_plan: dict | None = body.get("song_plan") if isinstance(body.get("song_plan"), dict) else None

    def _visit_item(item: Any) -> None:
        nonlocal song_plan
        if not isinstance(item, dict):
            return
        if isinstance(item.get("song_plan"), dict) and song_plan is None:
            song_plan = item["song_plan"]
        if item.get("data"):
            blobs.append({
                "mime_type": item.get("mime_type") or item.get("mimeType") or "application/octet-stream",
                "bytes": base64.b64decode(item["data"]),
                "type": item.get("type"),
            })
        inline = item.get("inline_data") or item.get("inlineData")
        if isinstance(inline, dict) and inline.get("data"):
            blobs.append({
                "mime_type": inline.get("mime_type") or inline.get("mimeType") or "application/octet-stream",
                "bytes": base64.b64decode(inline["data"]),
                "type": item.get("type"),
            })
        if isinstance(item.get("text"), str) and item["text"].strip():
            texts.append(item["text"])

    for out in body.get("outputs") or []:
        _visit_item(out)
    for step in body.get("steps") or []:
        if isinstance(step, dict):
            if isinstance(step.get("song_plan"), dict) and song_plan is None:
                song_plan = step["song_plan"]
            for content_item in step.get("content") or []:
                _visit_item(content_item)
            for out_item in step.get("outputs") or []:
                _visit_item(out_item)
    return body.get("id"), blobs, texts, song_plan


def _parse_generate_content(body: dict) -> tuple[str | None, list[dict], list[str]]:
    blobs: list[dict] = []
    texts: list[str] = []
    for cand in body.get("candidates") or []:
        for part in (cand.get("content") or {}).get("parts") or []:
            if part.get("thought"):
                continue
            inline = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline, dict) and inline.get("data"):
                blobs.append({
                    "mime_type": inline.get("mimeType") or inline.get("mime_type") or "image/png",
                    "bytes": base64.b64decode(inline["data"]),
                })
            elif isinstance(part.get("text"), str) and part["text"].strip():
                texts.append(part["text"])
    return body.get("responseId"), blobs, texts


def _extract_usage(body: dict) -> dict | None:
    return body.get("usage") or body.get("usageMetadata") or None


def _first_raster(blobs: list[dict], what: str) -> dict:
    rasters = [b for b in blobs if b["mime_type"].startswith("image/") and "svg" not in b["mime_type"]]
    if not rasters:
        raise MediaApiError(f"{what}: response contained no raster image output")
    return rasters[0]


def _extract_song_plan(song_plan: dict | None, texts: list[str], *, prompt: str, model: str) -> dict | None:
    if song_plan is not None:
        return song_plan
    for t in texts:
        stripped = t.strip()
        # Try direct JSON or fenced JSON block
        candidate = stripped
        if "```json" in candidate:
            try:
                candidate = candidate.split("```json", 1)[1].split("```", 1)[0].strip()
            except IndexError:
                pass
        if candidate.startswith("{") and candidate.endswith("}"):
            try:
                parsed = json.loads(candidate)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
    if texts:
        return {
            "model": model,
            "prompt": prompt,
            "raw_text_sections": texts,
        }
    return None


def _extract_video_sample(op_body: dict) -> tuple[str | None, bytes | None]:
    """Extract (video_uri, inline_bytes) from a completed Veo predictLongRunning operation."""
    resp = op_body.get("response") or {}
    gvr = resp.get("generateVideoResponse") or resp.get("generate_video_response") or {}
    samples = gvr.get("generatedSamples") or gvr.get("generated_samples") or []
    if not samples and isinstance(resp.get("videos"), list):
        samples = [{"video": v} for v in resp["videos"]]
    if not samples:
        raise MediaApiError(
            "video operation completed with no generatedSamples in response.generateVideoResponse"
        )
    sample = samples[0]
    video_obj = sample.get("video") if isinstance(sample, dict) else None
    if not isinstance(video_obj, dict):
        video_obj = sample if isinstance(sample, dict) else {}
    uri = video_obj.get("uri") or video_obj.get("fileUri")
    b64 = video_obj.get("bytesBase64Encoded") or video_obj.get("data")
    raw = base64.b64decode(b64) if isinstance(b64, str) and b64 else None
    if not uri and raw is None:
        raise MediaApiError("video operation completed but sample has neither video.uri nor inline bytes")
    return uri, raw


def _media_input_part_for_decisions(path: Path, resolution: str) -> dict:
    if not path.is_file():
        raise MediaUsageError(f"input file not found: {path}")
    mime = guess_media_mime(path)
    raw = path.read_bytes()
    if mime.startswith("text/"):
        return {"type": "text", "text": raw.decode("utf-8", errors="replace")}
    b64 = base64.b64encode(raw).decode("ascii")
    if mime.startswith("image/"):
        return {"type": "image", "data": b64, "mime_type": mime, "resolution": resolution}
    if mime.startswith("audio/"):
        return {"type": "audio", "data": b64, "mime_type": mime}
    if mime.startswith("video/"):
        return {"type": "video", "data": b64, "mime_type": mime}
    return {"type": "document", "data": b64, "mime_type": mime}


class GoogleProvider(MediaProvider):
    name = "google"
    api_key_env = "GEMINI_API_KEY"
    default_api_base = DEFAULT_API_BASE

    # ------------------------------------------------------------------ Dispatch
    def plan(
        self,
        capability: str,
        verb: str,
        spec: ModelSpec,
        params: dict[str, Any],
        *,
        api_base: str | None = None,
    ) -> ExecutionPlan:
        base = (api_base or self.default_api_base).rstrip("/")
        handler = getattr(self, f"_plan_{capability}_{verb.replace('-', '_')}", None)
        if handler is None:
            raise MediaUsageError(f"Google provider does not support `{capability} {verb}`")
        return handler(spec, params, base)

    def execute(
        self,
        plan: ExecutionPlan,
        *,
        api_key: str,
        timeout: float,
    ) -> ExecutionResult:
        handler = getattr(self, f"_exec_{plan.capability}_{plan.verb.replace('-', '_')}", None)
        if handler is None:
            raise MediaUsageError(f"Google provider cannot execute `{plan.capability} {plan.verb}`")
        return handler(plan, api_key=api_key, timeout=timeout)

    # ================================================================== IMAGE
    def _plan_image_generate_common(
        self,
        spec: ModelSpec,
        params: dict[str, Any],
        base: str,
        *,
        verb: str,
        cutout: bool = False,
    ) -> ExecutionPlan:
        prompt = (params.get("prompt") or "").strip()
        if not prompt:
            raise MediaUsageError("--prompt is required")
        out = Path(params["out"])
        if cutout and out.suffix.lower() in (".jpg", ".jpeg"):
            raise MediaUsageError(
                "cutout requires a transparent PNG (background 'transparent' + JPEG -> 400 INVALID_ARGUMENT); use --out <path.png>"
            )
        _check_png_out(out, f"image {verb}")

        refs: list[Path] = []
        if params.get("image"):
            refs.append(Path(params["image"]))
        for r in params.get("ref") or []:
            refs.append(Path(r))
        prev = params.get("prev")
        if verb == "edit" and not refs and not prev:
            raise MediaUsageError("image edit requires --image <path> and/or --prev <interaction_id>")
        if len(refs) > IMAGE_MAX_REFS:
            raise MediaUsageError(f"at most {IMAGE_MAX_REFS} reference images per request (got {len(refs)})")

        size = params.get("size") or "1K"
        if size not in IMAGE_GEN_SIZES:
            raise MediaUsageError(f"--size must be one of {' | '.join(IMAGE_GEN_SIZES)} (use `image upscale` for 8K)")

        aspect = params.get("aspect")
        if aspect is None:
            aspect = nearest_aspect(*image_size(refs[0]), IMAGE_ASPECTS) if refs else "1:1"
        elif aspect not in IMAGE_ASPECTS:
            raise MediaUsageError(f"--aspect must be one of {', '.join(IMAGE_ASPECTS)}")

        background = "transparent" if cutout else params.get("background")
        if background is not None and background not in IMAGE_BACKGROUNDS:
            raise MediaUsageError(f"--background must be one of {' | '.join(IMAGE_BACKGROUNDS)}")

        thinking = _normalize_thinking(params.get("thinking"))
        grounding = params.get("grounding")
        if grounding is not None and grounding not in IMAGE_GROUNDING:
            raise MediaUsageError(f"--grounding must be one of {' | '.join(IMAGE_GROUNDING)}")

        payload: dict[str, Any] = {
            "model": spec.model_id,
            "input": [read_image_part(r) for r in refs] + [{"type": "text", "text": prompt}],
            "response_format": _image_response_format(aspect, size, mime="image/png", background=background),
        }
        if prev:
            payload["previous_interaction_id"] = prev
        if thinking:
            payload["generation_config"] = {"thinking_level": thinking}
        if grounding:
            payload["tools"] = [{"google_search": {"search_types": list(IMAGE_GROUNDING[grounding])}}]

        cost = _estimate_image_cost([payload], [size], spec)
        endpoint = f"{base}/interactions"
        return ExecutionPlan(
            provider=self.name,
            capability="image",
            verb=verb,
            model_spec=spec,
            endpoint=endpoint,
            payloads=[payload],
            cost_estimate=cost,
            output_targets={"out": str(out), "meta": str(out.with_suffix(".meta.json"))},
            api_base=base,
            context={
                "out": out,
                "cutout": cutout,
                "clean_rgba": bool(params.get("clean_rgba", False)),
            },
        )

    def _plan_image_generate(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        return self._plan_image_generate_common(spec, params, base, verb="generate", cutout=False)

    def _plan_image_edit(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        return self._plan_image_generate_common(spec, params, base, verb="edit", cutout=False)

    def _plan_image_cutout(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        return self._plan_image_generate_common(spec, params, base, verb="cutout", cutout=True)

    def _exec_image_generate_common(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        payload = plan.payloads[0]
        body = http_post_json(
            plan.endpoint,
            payload,
            api_key=api_key,
            timeout=max(300.0, float(timeout)),
            headers={"Api-Revision": INTERACTIONS_API_REVISION},
        )
        iid, blobs, texts, _ = _parse_interaction(body)
        blob = _first_raster(blobs, f"image {plan.verb}")
        if plan.context.get("cutout") and blob["mime_type"] != "image/png":
            raise MediaApiError(f"image cutout returned {blob['mime_type']}, expected transparent image/png")
        out: Path = plan.context["out"]
        w, h = save_png_bytes(blob["bytes"], blob["mime_type"], out)
        clean_report = None
        if plan.context.get("cutout") and plan.context.get("clean_rgba"):
            clean_report = clean_rgba_alpha_pil(out)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        usage = _extract_usage(body)
        meta = {
            "resolved": plan.resolved_metadata(),
            "interaction_id": iid,
            "out": str(out),
            "width": w,
            "height": h,
            "texts": texts,
            "extra_outputs": max(0, len(blobs) - 1),
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": usage,
            "request": redact_payload(payload),
            **({"clean_rgba": clean_report} if clean_report else {}),
        }
        return ExecutionResult(
            outputs={"out": str(out), "width": w, "height": h, "interaction_id": iid},
            usage=usage,
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK image {plan.verb} [{plan.provider}/{plan.model_spec.model_id}] "
                f"{out} ({w}x{h}) interaction_id={iid} est=${plan.cost_estimate['total_usd_est']:.4f}"
            ),
            meta=meta,
        )

    _exec_image_generate = _exec_image_generate_common
    _exec_image_edit = _exec_image_generate_common
    _exec_image_cutout = _exec_image_generate_common

    def _plan_image_decompose(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        src = Path(params["image"])
        if not src.is_file():
            raise MediaUsageError(f"--image not found: {src}")
        layers = int(params.get("layers") or 4)
        if not IMAGE_MIN_LAYERS <= layers <= IMAGE_MAX_LAYERS:
            raise MediaUsageError(f"--layers must be {IMAGE_MIN_LAYERS}-{IMAGE_MAX_LAYERS}")
        size = params.get("size") or "1K"
        if size not in IMAGE_GEN_SIZES:
            raise MediaUsageError(f"--size must be one of {' | '.join(IMAGE_GEN_SIZES)}")
        aspect = params.get("aspect") or nearest_aspect(*image_size(src), IMAGE_ASPECTS)
        if aspect not in IMAGE_ASPECTS:
            raise MediaUsageError(f"--aspect must be one of {', '.join(IMAGE_ASPECTS)}")
        thinking = _normalize_thinking(params.get("thinking") or "medium")
        out_dir = Path(params["out_dir"])

        # Critical trap: background MUST be omitted so Layer 0 keeps its inpainted backdrop!
        payload = {
            "model": spec.model_id,
            "input": [
                read_image_part(src),
                {"type": "text", "text": _decompose_prompt(layers, params.get("prompt"))},
            ],
            "generation_config": {"thinking_level": thinking},
            "response_format": _image_response_format(aspect, size, mime="image/png", background=None),
        }
        cost = _estimate_image_cost([payload], [size] * layers, spec)
        endpoint = f"{base}/interactions"
        return ExecutionPlan(
            provider=self.name,
            capability="image",
            verb="decompose",
            model_spec=spec,
            endpoint=endpoint,
            payloads=[payload],
            cost_estimate=cost,
            output_targets={"out_dir": str(out_dir), "meta": str(out_dir / "manifest.json")},
            api_base=base,
            context={"src": src, "out_dir": out_dir, "layers": layers},
        )

    def _exec_image_decompose(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        payload = plan.payloads[0]
        body = http_post_json(
            plan.endpoint,
            payload,
            api_key=api_key,
            timeout=max(300.0, float(timeout)),
            headers={"Api-Revision": INTERACTIONS_API_REVISION},
        )
        iid, blobs, texts, _ = _parse_interaction(body)
        rasters = [b for b in blobs if b["mime_type"].startswith("image/") and "svg" not in b["mime_type"]]
        if not rasters:
            raise MediaApiError("image decompose: response contained no layer images")
        out_dir: Path = plan.context["out_dir"]
        out_dir.mkdir(parents=True, exist_ok=True)
        layer_rows = []
        sizes = set()
        for i, blob in enumerate(rasters):
            p = out_dir / f"layer_{i:02d}.png"
            w, h = save_png_bytes(blob["bytes"], blob["mime_type"], p)
            sizes.add((w, h))
            layer_rows.append({
                "index": i,
                "file": p.name,
                "width": w,
                "height": h,
                "rgba": has_alpha_channel(p),
                "role": "background (inpainted)" if i == 0 else "foreground layer",
            })
        warnings: list[str] = []
        req_layers = int(plan.context["layers"])
        if len(rasters) != req_layers:
            warnings.append(f"requested {req_layers} layers, received {len(rasters)}")
        if len(sizes) > 1:
            warnings.append(f"layers have mismatched dimensions: {sorted(sizes)}")
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        usage = _extract_usage(body)
        meta = {
            "resolved": plan.resolved_metadata(),
            "interaction_id": iid,
            "source": str(plan.context["src"]),
            "out_dir": str(out_dir),
            "requested_layers": req_layers,
            "layers": layer_rows,
            "warnings": warnings,
            "texts": texts,
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": usage,
            "request": redact_payload(payload),
        }
        return ExecutionResult(
            outputs={"out_dir": str(out_dir), "layers": layer_rows, "interaction_id": iid},
            usage=usage,
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK image decompose [{plan.provider}/{plan.model_spec.model_id}] "
                f"{out_dir} ({len(layer_rows)} layers) interaction_id={iid} est=${plan.cost_estimate['total_usd_est']:.4f}"
            ),
            meta=meta,
            warnings=warnings,
        )

    def _plan_image_mask_edit(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        from PIL import Image

        prompt = (params.get("prompt") or "").strip()
        if not prompt:
            raise MediaUsageError("--prompt is required")
        size = params.get("size")
        if size not in (None, "1K", "2K", "4K", "8K"):
            raise MediaUsageError("mask-edit --size must be 1K or 2K")
        if size in ("4K", "8K"):
            raise MediaUsageError(
                "mask-edit cannot request 4K/8K output in the same call: edit at native resolution, then run `agent-media image upscale`"
            )
        out = _check_png_out(Path(params["out"]), "image mask-edit")
        base_path = Path(params["base"])
        if not base_path.is_file():
            raise MediaUsageError(f"--base not found: {base_path}")
        with Image.open(base_path) as im:
            mode = "RGBA" if ("A" in im.getbands() or "transparency" in im.info) else "RGB"
            base_img = im.convert(mode)
        w, h = base_img.size
        if not MASK_EDIT_MIN_PX <= w * h <= MASK_EDIT_MAX_PX:
            raise MediaUsageError(
                f"BASE_IMAGE {w}x{h} is outside the mask-edit budget (512x512 px .. ~4.5 MP 2K); resize first"
            )
        dilate = int(params.get("dilate") or 0)
        mask_path = Path(params["mask"])
        mask_l = load_binary_mask_pil(mask_path, (w, h), dilate=dilate)
        mask_px = sum(1 for px in mask_l.tobytes() if px > 127)
        if mask_px == 0:
            raise MediaUsageError("the binary mask selects no pixels (white > 127 = edit region)")

        thinking = _normalize_thinking(params.get("thinking") or "medium")
        base_png = base_path.read_bytes() if base_path.suffix.lower() == ".png" else encode_pil_png(base_img)
        mask_png = encode_pil_png(mask_l)

        payload = {
            "contents": [{
                "role": "user",
                "parts": [
                    {
                        "inlineData": {
                            "mimeType": "image/png",
                            "data": base64.b64encode(base_png).decode("ascii"),
                        },
                        "imageMetadata": {"referenceType": "BASE_IMAGE"},
                    },
                    {
                        "inlineData": {
                            "mimeType": "image/png",
                            "data": base64.b64encode(mask_png).decode("ascii"),
                        },
                        "imageMetadata": {"referenceType": "MASK"},
                    },
                    {"text": prompt},
                ],
            }],
            "generationConfig": {
                "responseModalities": ["TEXT", "IMAGE"],
                "thinkingConfig": {"thinkingLevel": (thinking or "medium").upper()},
                "imageConfig": {"imageOutputOptions": {"mimeType": "image/png"}},
            },
        }
        inferred_size = size or ("2K" if max(w, h) > 1024 else "1K")
        cost = _estimate_image_cost([payload], [inferred_size], spec)
        endpoint = f"{base}/models/{spec.model_id}:generateContent"
        mask_info = {
            "mask": str(mask_path),
            "dilate": dilate,
            "width": w,
            "height": h,
            "mask_px": mask_px,
            "mask_frac": round(mask_px / float(w * h), 5),
        }
        return ExecutionPlan(
            provider=self.name,
            capability="image",
            verb="mask-edit",
            model_spec=spec,
            endpoint=endpoint,
            payloads=[payload],
            cost_estimate=cost,
            output_targets={
                "out": str(out),
                "mask_png": str(out.with_name(out.stem + ".mask.png")),
                "meta": str(out.with_suffix(".meta.json")),
            },
            api_base=base,
            context={
                "out": out,
                "base_img": base_img,
                "mask_l": mask_l,
                "mask_info": mask_info,
            },
        )

    def _exec_image_mask_edit(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        payload = plan.payloads[0]
        body = http_post_json(
            plan.endpoint,
            payload,
            api_key=api_key,
            timeout=max(300.0, float(timeout)),
        )
        rid, blobs, texts = _parse_generate_content(body)
        blob = _first_raster(blobs, "image mask-edit")
        base_img = plan.context["base_img"]
        mask_l = plan.context["mask_l"]
        out: Path = plan.context["out"]
        result_im, rep = composite_outside_mask_pil(base_img, blob["bytes"], mask_l)
        out.parent.mkdir(parents=True, exist_ok=True)
        result_im.save(out, format="PNG")
        mask_out = out.with_name(out.stem + ".mask.png")
        mask_l.save(mask_out, format="PNG")
        w, h = base_img.size
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        usage = _extract_usage(body)
        meta = {
            "resolved": plan.resolved_metadata(),
            "response_id": rid,
            "out": str(out),
            "mask_png": str(mask_out),
            "mask": plan.context["mask_info"],
            "composite": rep,
            "texts": texts,
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": usage,
            "request": redact_payload(payload),
        }
        return ExecutionResult(
            outputs={"out": str(out), "mask_png": str(mask_out), "width": w, "height": h, "response_id": rid},
            usage=usage,
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK image mask-edit [{plan.provider}/{plan.model_spec.model_id}] "
                f"{out} ({w}x{h}, {rep['mask_px']} masked px, 0 px changed outside) "
                f"id={rid} est=${plan.cost_estimate['total_usd_est']:.4f}"
            ),
            meta=meta,
        )

    def _plan_image_upscale(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        src = Path(params["image"])
        if not src.is_file():
            raise MediaUsageError(f"--image not found: {src}")
        out = _check_png_out(Path(params["out"]), "image upscale")
        w, h = image_size(src)
        to = params["to"]
        stages = _upscale_stages(w, h, to)
        first_b64 = base64.b64encode(src.read_bytes()).decode("ascii")
        first_mime = guess_image_mime(src)
        first_payload = {
            "model": spec.model_id,
            "input": [{"type": "image", "mime_type": first_mime, "data": first_b64}],
            "generation_config": {"image_config": {"task": "upscale"}},
            "response_format": _image_response_format(None, stages[0], mime="image/png"),
        }
        planned = [first_payload] + [
            {
                "model": spec.model_id,
                "input": [{"type": "image", "mime_type": "image/png", "data": "<output of previous stage>"}],
                "generation_config": {"image_config": {"task": "upscale"}},
                "response_format": _image_response_format(None, s, mime="image/png"),
            }
            for s in stages[1:]
        ]
        cost = _estimate_image_cost(planned, stages, spec)
        endpoint = f"{base}/interactions"
        stage_plan = {
            "source": str(src),
            "source_size": [w, h],
            "to": to,
            "stages": stages,
            "auto_staged": len(stages) > 1,
        }
        return ExecutionPlan(
            provider=self.name,
            capability="image",
            verb="upscale",
            model_spec=spec,
            endpoint=endpoint,
            payloads=planned,
            cost_estimate=cost,
            output_targets={"out": str(out), "meta": str(out.with_suffix(".meta.json")), "plan": stage_plan},
            api_base=base,
            context={"out": out, "stages": stages, "first_b64": first_b64, "first_mime": first_mime, "stage_plan": stage_plan},
        )

    def _exec_image_upscale(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        stages: list[str] = plan.context["stages"]
        out: Path = plan.context["out"]
        cur_b64: str = plan.context["first_b64"]
        cur_mime: str = plan.context["first_mime"]
        stage_meta = []
        last_usage = None
        for idx, stage_size in enumerate(stages):
            payload = {
                "model": plan.model_spec.model_id,
                "input": [{"type": "image", "mime_type": cur_mime, "data": cur_b64}],
                "generation_config": {"image_config": {"task": "upscale"}},
                "response_format": _image_response_format(None, stage_size, mime="image/png"),
            }
            body = http_post_json(
                plan.endpoint,
                payload,
                api_key=api_key,
                timeout=max(300.0, float(timeout)),
                headers={"Api-Revision": INTERACTIONS_API_REVISION},
            )
            iid, blobs, _, _ = _parse_interaction(body)
            blob = _first_raster(blobs, f"image upscale stage {stage_size}")
            is_last = idx == len(stages) - 1
            dest = out if is_last else out.with_name(f"{out.stem}.stage{idx + 1}_{stage_size}.png")
            sw, sh = save_png_bytes(blob["bytes"], blob["mime_type"], dest)
            last_usage = _extract_usage(body)
            stage_meta.append({
                "stage": idx + 1,
                "image_size": stage_size,
                "interaction_id": iid,
                "out": str(dest),
                "width": sw,
                "height": sh,
                "usage": last_usage,
            })
            cur_b64 = base64.b64encode(dest.read_bytes()).decode("ascii")
            cur_mime = "image/png"
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        final = stage_meta[-1]
        meta = {
            "resolved": plan.resolved_metadata(),
            "interaction_id": final["interaction_id"],
            "out": str(out),
            "width": final["width"],
            "height": final["height"],
            "plan": plan.context["stage_plan"],
            "stages": stage_meta,
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": last_usage,
            "request": redact_payload(plan.payloads[0]),
        }
        return ExecutionResult(
            outputs={"out": str(out), "width": final["width"], "height": final["height"], "stages": stage_meta},
            usage=last_usage,
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK image upscale [{plan.provider}/{plan.model_spec.model_id}] "
                f"{out} ({' -> '.join(stages)}; {final['width']}x{final['height']}) "
                f"est=${plan.cost_estimate['total_usd_est']:.4f}"
            ),
            meta=meta,
        )

    def _plan_image_svg_layout(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        prompt = (params.get("prompt") or "").strip()
        if not prompt:
            raise MediaUsageError("--prompt is required")
        refs = [Path(r) for r in params.get("ref") or []]
        if len(refs) > IMAGE_MAX_REFS:
            raise MediaUsageError(f"at most {IMAGE_MAX_REFS} reference images per request (got {len(refs)})")
        size = params.get("size") or "2K"
        if size not in IMAGE_GEN_SIZES:
            raise MediaUsageError(f"--size must be one of {' | '.join(IMAGE_GEN_SIZES)}")
        aspect = params.get("aspect") or (nearest_aspect(*image_size(refs[0]), IMAGE_ASPECTS) if refs else "3:4")
        if aspect not in IMAGE_ASPECTS:
            raise MediaUsageError(f"--aspect must be one of {', '.join(IMAGE_ASPECTS)}")
        est_layers = max(1, int(params.get("est_layers") or 3))
        out_dir = Path(params["out_dir"])

        payload = {
            "model": spec.model_id,
            "input": [read_image_part(r) for r in refs] + [{"type": "text", "text": prompt}],
            "generation_config": {"thinking_level": "high", "image_config": {"task": "svg_layering"}},
            "response_format": _image_response_format(aspect, size, mime=None),
        }
        cost = _estimate_image_cost([payload], [size] * est_layers, spec)
        endpoint = f"{base}/interactions"
        return ExecutionPlan(
            provider=self.name,
            capability="image",
            verb="svg-layout",
            model_spec=spec,
            endpoint=endpoint,
            payloads=[payload],
            cost_estimate=cost,
            output_targets={"out_dir": str(out_dir), "meta": str(out_dir / "manifest.json")},
            api_base=base,
            context={"out_dir": out_dir},
        )

    def _exec_image_svg_layout(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        payload = plan.payloads[0]
        body = http_post_json(
            plan.endpoint,
            payload,
            api_key=api_key,
            timeout=max(300.0, float(timeout)),
            headers={"Api-Revision": INTERACTIONS_API_REVISION},
        )
        iid, blobs, texts, _ = _parse_interaction(body)
        svgs = [b for b in blobs if "svg" in b["mime_type"]]
        if not svgs:
            raise MediaApiError("image svg-layout: response contained no image/svg+xml output")
        out_dir: Path = plan.context["out_dir"]
        out_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for i, blob in enumerate(svgs):
            p = out_dir / ("layout.svg" if i == 0 else f"layout_{i:02d}.svg")
            p.write_bytes(blob["bytes"])
            files.append({"file": p.name, "mime_type": blob["mime_type"]})
        for i, blob in enumerate(b for b in blobs if "svg" not in b["mime_type"]):
            p = out_dir / f"layer_{i:02d}.png"
            w, h = save_png_bytes(blob["bytes"], blob["mime_type"], p)
            files.append({"file": p.name, "mime_type": "image/png", "width": w, "height": h})
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        usage = _extract_usage(body)
        meta = {
            "resolved": plan.resolved_metadata(),
            "interaction_id": iid,
            "out_dir": str(out_dir),
            "files": files,
            "texts": texts,
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": usage,
            "request": redact_payload(payload),
        }
        return ExecutionResult(
            outputs={"out_dir": str(out_dir), "svg": str(out_dir / "layout.svg"), "files": files, "interaction_id": iid},
            usage=usage,
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK image svg-layout [{plan.provider}/{plan.model_spec.model_id}] "
                f"{out_dir / 'layout.svg'} (+{len(files) - 1} companion file(s)) interaction_id={iid} "
                f"est=${plan.cost_estimate['total_usd_est']:.4f}"
            ),
            meta=meta,
        )

    # ================================================================== MUSIC
    def _plan_music_generate(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        prompt = (params.get("prompt") or "").strip()
        if not prompt:
            raise MediaUsageError("--prompt is required")
        out = Path(params["out"])
        fmt = params.get("format")
        if not fmt:
            ext = out.suffix.lower().lstrip(".")
            fmt = ext if ext in MUSIC_FORMATS else "mp3"
        if fmt not in MUSIC_FORMATS:
            raise MediaUsageError(f"--format must be one of {', '.join(MUSIC_FORMATS)} (got '{fmt}')")
        if out.suffix.lower() not in (".mp3", ".wav", ".ogg"):
            raise MediaUsageError(f"music --out must end in .mp3, .wav, or .ogg (got '{out.name}')")
        if out.suffix.lower().lstrip(".") != fmt:
            raise MediaUsageError(f"--format {fmt} conflicts with output extension '{out.suffix}'")

        effective_prompt = prompt
        if params.get("instrumental"):
            effective_prompt = f"{prompt} [Instrumental only, no vocals or lyrics.]"

        if params.get("ref_image") and spec.constraints.get("supports_image_conditioning") is False:
            raise MediaUsageError(
                f"{spec.model_id} does not support --ref-image (use --ref-audio on lyria-4, or --model lyria-3.5 for image-to-music)"
            )

        input_parts: list[dict[str, Any]] = []
        if params.get("ref_audio"):
            ap = Path(params["ref_audio"])
            if not ap.is_file():
                raise MediaUsageError(f"--ref-audio not found: {ap}")
            amime = guess_media_mime(ap)
            if not amime.startswith("audio/"):
                raise MediaUsageError(f"--ref-audio must be an audio file (.mp3/.wav/.flac/.ogg), got {amime}")
            input_parts.append({
                "type": "audio",
                "mime_type": amime,
                "data": base64.b64encode(ap.read_bytes()).decode("ascii"),
            })
        if params.get("ref_image"):
            input_parts.append(read_image_part(Path(params["ref_image"])))
        input_parts.append({"type": "text", "text": effective_prompt})

        mime_type = MUSIC_FORMATS[fmt]
        payload: dict[str, Any] = {
            "model": spec.model_id,
            "input": input_parts if len(input_parts) > 1 else effective_prompt,
            "response_format": {
                "type": "audio",
                "mime_type": mime_type,
            },
        }
        if params.get("no_store"):
            payload["store"] = False
        if params.get("prev"):
            payload["previous_interaction_id"] = params["prev"]
        if params.get("temperature") is not None:
            payload["generation_config"] = {"temperature": float(params["temperature"])}

        song_plan_out = (
            Path(params["song_plan_out"])
            if params.get("song_plan_out")
            else out.with_name(f"{out.stem}.song_plan.json")
        )
        per_song = float(
            spec.pricing.get("per_song_est")
            or MUSIC_DEFAULT_PRICE_USD.get(spec.model_id, 0.10)
        )
        cost = {
            "currency": "USD",
            "tracks": 1,
            "format": fmt,
            "total_usd_est": round(per_song, 4),
            "basis": f"{spec.model_id} estimated paid-tier per-song rate (~${per_song:.2f}/song)",
        }
        endpoint = f"{base}/interactions"
        return ExecutionPlan(
            provider=self.name,
            capability="music",
            verb="generate",
            model_spec=spec,
            endpoint=endpoint,
            payloads=[payload],
            cost_estimate=cost,
            output_targets={
                "out": str(out),
                "song_plan": str(song_plan_out),
                "meta": str(out.with_suffix(".meta.json")),
            },
            api_base=base,
            context={
                "out": out,
                "format": fmt,
                "mime_type": mime_type,
                "song_plan_out": song_plan_out,
                "prompt": effective_prompt,
            },
        )

    def _exec_music_generate(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        payload = plan.payloads[0]
        body = http_post_json(
            plan.endpoint,
            payload,
            api_key=api_key,
            timeout=max(300.0, float(timeout)),
        )
        iid, blobs, texts, raw_song_plan = _parse_interaction(body)
        audio_blobs = [b for b in blobs if b["mime_type"].startswith("audio/") or b.get("type") == "audio"]
        if not audio_blobs:
            raise MediaApiError("music generate: response contained no audio output blob")
        audio = audio_blobs[0]
        out: Path = plan.context["out"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(audio["bytes"])

        song_plan = _extract_song_plan(
            raw_song_plan, texts, prompt=plan.context["prompt"], model=plan.model_spec.model_id
        )
        song_plan_path: str | None = None
        if song_plan is not None:
            sp_out: Path = plan.context["song_plan_out"]
            sp_out.parent.mkdir(parents=True, exist_ok=True)
            sp_out.write_text(json.dumps(song_plan, indent=2) + "\n", encoding="utf-8")
            song_plan_path = str(sp_out)

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        usage = _extract_usage(body)
        meta = {
            "resolved": plan.resolved_metadata(),
            "interaction_id": iid,
            "out": str(out),
            "audio_mime_type": audio["mime_type"],
            "audio_bytes": len(audio["bytes"]),
            "song_plan_path": song_plan_path,
            "has_song_plan": song_plan is not None,
            "texts": texts,
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": usage,
            "request": redact_payload(payload),
        }
        return ExecutionResult(
            outputs={
                "out": str(out),
                "audio_bytes": len(audio["bytes"]),
                "song_plan_path": song_plan_path,
                "interaction_id": iid,
            },
            usage=usage,
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK music generate [{plan.provider}/{plan.model_spec.model_id}] "
                f"{out} ({len(audio['bytes'])} bytes"
                + (f", song_plan={song_plan_path}" if song_plan_path else "")
                + f") interaction_id={iid} est=${plan.cost_estimate['total_usd_est']:.4f}"
            ),
            meta=meta,
        )

    # ================================================================== VIDEO
    @staticmethod
    def _is_veo_model(spec: ModelSpec) -> bool:
        return spec.constraints.get("protocol") == "predictLongRunning" or spec.model_id.lower().startswith("veo")

    def _estimate_video_cost(self, spec: ModelSpec, duration_s: int, resolution: str, sample_count: int) -> dict:
        rates = spec.pricing.get("per_second_by_resolution") or {"720p": 0.0695, "1080p": 0.1043, "4K": 0.2085}
        rate = float(rates.get(resolution) or rates.get(resolution.upper()) or rates.get(resolution.lower()) or 0.0695)
        total = round(rate * duration_s * sample_count, 4)
        return {
            "currency": "USD",
            "duration_seconds": duration_s,
            "resolution": resolution,
            "sample_count": sample_count,
            "usd_per_second": rate,
            "total_usd_est": total,
            "basis": f"{spec.model_id} estimated PayGo (${rate:.4f}/s at {resolution} x {duration_s}s x {sample_count} sample(s))",
        }

    def _plan_video_generate(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        prompt = (params.get("prompt") or "").strip()
        if not prompt:
            raise MediaUsageError("--prompt is required")
        out = Path(params["out"])
        if out.suffix.lower() != ".mp4":
            raise MediaUsageError(f"video generate --out must be a .mp4 path, got '{out.name}'")

        aspect = params.get("aspect") or "16:9"
        if aspect not in VIDEO_ASPECTS:
            raise MediaUsageError(f"--aspect must be one of {' | '.join(VIDEO_ASPECTS)}")
        duration = 5 if params.get("duration") is None else int(params["duration"])

        if not self._is_veo_model(spec):
            # Gemini Omni 1.2 Flash via v1beta/interactions
            raw_res = params.get("resolution") or "720p"
            resolution = "4K" if raw_res.lower() == "4k" else raw_res
            if resolution not in OMNI_VIDEO_RESOLUTIONS:
                raise MediaUsageError(
                    f"--resolution '{raw_res}' is not supported by {spec.model_id} "
                    f"(allowed: {', '.join(OMNI_VIDEO_RESOLUTIONS)})"
                )
            if not OMNI_VIDEO_MIN_S <= duration <= OMNI_VIDEO_MAX_S:
                raise MediaUsageError(
                    f"{spec.model_id} requires --duration between {OMNI_VIDEO_MIN_S} and {OMNI_VIDEO_MAX_S} seconds"
                )
            refs: list[Path] = []
            if params.get("image"):
                refs.append(Path(params["image"]))
            if params.get("last_frame"):
                refs.append(Path(params["last_frame"]))
            refs.extend(Path(r) for r in params.get("ref") or [])
            if len(refs) > OMNI_VIDEO_MAX_REFS:
                raise MediaUsageError(
                    f"{spec.model_id} supports at most {OMNI_VIDEO_MAX_REFS} reference images/videos (got {len(refs)})"
                )
            input_parts: list[dict[str, Any]] = []
            for rp in refs:
                if not rp.is_file():
                    raise MediaUsageError(f"reference media not found: {rp}")
                mime = guess_media_mime(rp)
                if mime.startswith("image/"):
                    input_parts.append(read_image_part(rp))
                elif mime.startswith("video/"):
                    input_parts.append({
                        "type": "video",
                        "mime_type": mime,
                        "data": base64.b64encode(rp.read_bytes()).decode("ascii"),
                    })
                else:
                    raise MediaUsageError(f"unsupported video reference media type '{mime}': {rp}")
            prompt_text = prompt
            if params.get("negative_prompt"):
                prompt_text = f"{prompt}\nAvoid: {params['negative_prompt']}"
            input_parts.append({"type": "text", "text": prompt_text})

            payload: dict[str, Any] = {
                "model": spec.model_id,
                "input": input_parts,
                "response_format": {
                    "type": "video",
                    "duration": f"{duration}s",
                    "resolution": resolution,
                    "aspect_ratio": aspect,
                },
            }
            cost = self._estimate_video_cost(spec, duration, resolution, 1)
            endpoint = f"{base}/interactions"
            return ExecutionPlan(
                provider=self.name,
                capability="video",
                verb="generate",
                model_spec=spec,
                endpoint=endpoint,
                payloads=[payload],
                cost_estimate=cost,
                output_targets={"out": str(out), "meta": str(out.with_suffix(".meta.json"))},
                api_base=base,
                context={
                    "protocol": "interactions",
                    "out": out,
                    "aspect": aspect,
                    "resolution": resolution,
                    "duration": duration,
                    "poll_interval": 10.0 if params.get("poll_interval") is None else float(params["poll_interval"]),
                    "max_wait": 600.0 if params.get("max_wait") is None else float(params["max_wait"]),
                },
            )

        # Legacy / Vertex GA Veo 3.1 via :predictLongRunning
        raw_res = params.get("resolution") or "720p"
        resolution = "4k" if raw_res.lower() == "4k" else raw_res
        allowed_res = tuple(spec.constraints.get("resolutions") or VEO_VIDEO_RESOLUTIONS)
        if resolution not in allowed_res:
            raise MediaUsageError(
                f"--resolution '{resolution}' is not supported by {spec.model_id} (allowed: {', '.join(allowed_res)})"
            )
        if duration not in VIDEO_DURATIONS:
            raise MediaUsageError(f"Veo --duration must be one of {', '.join(map(str, VIDEO_DURATIONS))} seconds")
        sample_count = int(params.get("sample_count") or 1)
        if not 1 <= sample_count <= VIDEO_MAX_SAMPLES:
            raise MediaUsageError(f"--sample-count must be 1..{VIDEO_MAX_SAMPLES}")

        refs = [Path(r) for r in params.get("ref") or []]
        if len(refs) > VIDEO_MAX_REFS:
            raise MediaUsageError(f"Veo 3.1 supports at most {VIDEO_MAX_REFS} --ref asset images (got {len(refs)})")
        if refs and duration != 8:
            raise MediaUsageError("Veo 3.1 requires --duration 8 when passing --ref reference images")

        instance: dict[str, Any] = {"prompt": prompt}
        if params.get("image"):
            ip = Path(params["image"])
            if not ip.is_file():
                raise MediaUsageError(f"--image not found: {ip}")
            instance["image"] = {
                "mimeType": guess_image_mime(ip),
                "bytesBase64Encoded": base64.b64encode(ip.read_bytes()).decode("ascii"),
            }
        if params.get("last_frame"):
            lp = Path(params["last_frame"])
            if not lp.is_file():
                raise MediaUsageError(f"--last-frame not found: {lp}")
            instance["lastFrame"] = {
                "mimeType": guess_image_mime(lp),
                "bytesBase64Encoded": base64.b64encode(lp.read_bytes()).decode("ascii"),
            }
        if refs:
            ref_items = []
            for rp in refs:
                if not rp.is_file():
                    raise MediaUsageError(f"--ref image not found: {rp}")
                ref_items.append({
                    "image": {
                        "mimeType": guess_image_mime(rp),
                        "bytesBase64Encoded": base64.b64encode(rp.read_bytes()).decode("ascii"),
                    },
                    "referenceType": "asset",
                })
            instance["referenceImages"] = ref_items

        parameters: dict[str, Any] = {
            "aspectRatio": aspect,
            "resolution": resolution,
            "durationSeconds": duration,
            "sampleCount": sample_count,
        }
        if params.get("negative_prompt"):
            parameters["negativePrompt"] = str(params["negative_prompt"])

        payload = {"instances": [instance], "parameters": parameters}
        cost = self._estimate_video_cost(spec, duration, resolution, sample_count)
        endpoint = f"{base}/models/{spec.model_id}:predictLongRunning"
        return ExecutionPlan(
            provider=self.name,
            capability="video",
            verb="generate",
            model_spec=spec,
            endpoint=endpoint,
            payloads=[payload],
            cost_estimate=cost,
            output_targets={"out": str(out), "meta": str(out.with_suffix(".meta.json"))},
            api_base=base,
            context={
                "protocol": "predictLongRunning",
                "out": out,
                "aspect": aspect,
                "resolution": resolution,
                "duration": duration,
                "poll_interval": 10.0 if params.get("poll_interval") is None else float(params["poll_interval"]),
                "max_wait": 600.0 if params.get("max_wait") is None else float(params["max_wait"]),
            },
        )

    def _plan_video_extend(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        prompt = (params.get("prompt") or "").strip()
        if not prompt:
            raise MediaUsageError("--prompt is required")
        out = Path(params["out"])
        if out.suffix.lower() != ".mp4":
            raise MediaUsageError(f"video extend --out must be a .mp4 path, got '{out.name}'")

        prev_meta: dict[str, Any] = {}
        if params.get("from_meta"):
            mp = Path(params["from_meta"])
            if not mp.is_file():
                raise MediaUsageError(f"--from-meta not found: {mp}")
            prev_meta = json.loads(mp.read_text(encoding="utf-8"))

        if not self._is_veo_model(spec):
            prev_id = params.get("prev") or prev_meta.get("interaction_id")
            if not prev_id:
                raise MediaUsageError(
                    f"{spec.model_id} video extend requires --prev <interaction_id> or --from-meta <prev.meta.json> (with interaction_id)"
                )
            aspect = params.get("aspect") or prev_meta.get("aspect_ratio") or "16:9"
            raw_res = params.get("resolution") or prev_meta.get("resolution") or "720p"
            resolution = "4K" if raw_res.lower() == "4k" else raw_res
            duration = 5 if params.get("duration") is None else int(params["duration"])
            if aspect not in VIDEO_ASPECTS:
                raise MediaUsageError(f"--aspect must be one of {' | '.join(VIDEO_ASPECTS)}")
            if resolution not in OMNI_VIDEO_RESOLUTIONS:
                raise MediaUsageError(f"--resolution must be one of {', '.join(OMNI_VIDEO_RESOLUTIONS)}")
            if not OMNI_VIDEO_MIN_S <= duration <= OMNI_VIDEO_MAX_S:
                raise MediaUsageError(f"--duration must be {OMNI_VIDEO_MIN_S}..{OMNI_VIDEO_MAX_S} seconds")

            payload = {
                "model": spec.model_id,
                "previous_interaction_id": prev_id,
                "input": [{"type": "text", "text": prompt}],
                "response_format": {
                    "type": "video",
                    "duration": f"{duration}s",
                    "resolution": resolution,
                    "aspect_ratio": aspect,
                },
            }
            cost = self._estimate_video_cost(spec, duration, resolution, 1)
            endpoint = f"{base}/interactions"
            return ExecutionPlan(
                provider=self.name,
                capability="video",
                verb="extend",
                model_spec=spec,
                endpoint=endpoint,
                payloads=[payload],
                cost_estimate=cost,
                output_targets={"out": str(out), "meta": str(out.with_suffix(".meta.json"))},
                api_base=base,
                context={
                    "protocol": "interactions",
                    "out": out,
                    "previous_interaction_id": prev_id,
                    "aspect": aspect,
                    "resolution": resolution,
                    "duration": duration,
                    "poll_interval": 10.0 if params.get("poll_interval") is None else float(params["poll_interval"]),
                    "max_wait": 600.0 if params.get("max_wait") is None else float(params["max_wait"]),
                },
            )

        # Legacy / Vertex Veo extend via video URI
        video_uri = params.get("video_uri") or prev_meta.get("video_uri")
        if not video_uri:
            raise MediaUsageError("Veo video extend requires --video-uri <uri> or --from-meta <prev.meta.json> (with video_uri)")

        aspect = params.get("aspect") or prev_meta.get("aspect_ratio") or "16:9"
        raw_res = params.get("resolution") or prev_meta.get("resolution") or "720p"
        resolution = "4k" if raw_res.lower() == "4k" else raw_res
        if aspect not in VIDEO_ASPECTS:
            raise MediaUsageError(f"--aspect must be one of {' | '.join(VIDEO_ASPECTS)}")
        if resolution not in VEO_VIDEO_RESOLUTIONS:
            raise MediaUsageError(f"--resolution must be one of {' | '.join(VEO_VIDEO_RESOLUTIONS)}")
        duration = 8 if params.get("duration") is None else int(params["duration"])
        if duration not in VIDEO_DURATIONS:
            raise MediaUsageError(f"Veo --duration must be one of {', '.join(map(str, VIDEO_DURATIONS))}")

        payload = {
            "instances": [{
                "prompt": prompt,
                "video": {"uri": video_uri},
            }],
            "parameters": {
                "aspectRatio": aspect,
                "resolution": resolution,
                "sampleCount": 1,
            },
        }
        cost = self._estimate_video_cost(spec, duration, resolution, 1)
        endpoint = f"{base}/models/{spec.model_id}:predictLongRunning"
        return ExecutionPlan(
            provider=self.name,
            capability="video",
            verb="extend",
            model_spec=spec,
            endpoint=endpoint,
            payloads=[payload],
            cost_estimate=cost,
            output_targets={"out": str(out), "meta": str(out.with_suffix(".meta.json"))},
            api_base=base,
            context={
                "protocol": "predictLongRunning",
                "out": out,
                "source_video_uri": video_uri,
                "aspect": aspect,
                "resolution": resolution,
                "duration": duration,
                "poll_interval": 10.0 if params.get("poll_interval") is None else float(params["poll_interval"]),
                "max_wait": 600.0 if params.get("max_wait") is None else float(params["max_wait"]),
            },
        )

    def _exec_video_interactions(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        payload = plan.payloads[0]
        req_timeout = max(300.0, float(timeout))
        body = http_post_json(plan.endpoint, payload, api_key=api_key, timeout=req_timeout)
        iid = body.get("id")
        poll_interval = max(0.0, float(plan.context.get("poll_interval", 10.0)))
        max_wait = max(1.0, float(plan.context.get("max_wait", 600.0)))
        polls = 0
        deadline = time.monotonic() + max_wait

        while str(body.get("status") or "").lower() in ("in_progress", "running", "pending", "queued"):
            if not iid:
                raise MediaApiError("video interaction is in progress but missing 'id' for polling")
            poll_url = f"{plan.api_base}/interactions/{iid}"
            if time.monotonic() >= deadline:
                raise MediaApiError(
                    f"video {plan.verb} timed out after {max_wait:.0f}s while polling interaction '{iid}'. "
                    f"You can check it manually via GET {poll_url}."
                )
            if poll_interval > 0:
                time.sleep(min(poll_interval, max(0.0, deadline - time.monotonic())))
            polls += 1
            body = http_get_json(poll_url, api_key=api_key, timeout=req_timeout)

        if str(body.get("status") or "").lower() == "failed" or body.get("error"):
            raise MediaApiError(f"video {plan.verb} interaction '{iid}' failed: {json.dumps(body.get('error') or body)}")

        iid, blobs, texts, _ = _parse_interaction(body)
        video_blobs = [b for b in blobs if b["mime_type"].startswith("video/") or b.get("type") == "video"]
        video_uri = None
        if video_blobs:
            video_bytes = video_blobs[0]["bytes"]
        else:
            # Check for URI output inside outputs[] / steps[]
            for item in (body.get("outputs") or []):
                if isinstance(item, dict) and (item.get("uri") or item.get("file_uri")):
                    video_uri = item.get("uri") or item.get("file_uri")
                    break
            if not video_uri:
                raise MediaApiError(f"video {plan.verb}: interaction response contained no video output or URI")
            video_bytes = http_download_bytes(video_uri, api_key=api_key, timeout=req_timeout)

        out: Path = plan.context["out"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(video_bytes)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        usage = _extract_usage(body)
        meta = {
            "resolved": plan.resolved_metadata(),
            "interaction_id": iid,
            "previous_interaction_id": plan.context.get("previous_interaction_id"),
            "polls": polls,
            "video_uri": video_uri,
            "aspect_ratio": plan.context["aspect"],
            "resolution": plan.context["resolution"],
            "duration_seconds": plan.context["duration"],
            "out": str(out),
            "video_bytes": len(video_bytes),
            "texts": texts,
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": usage,
            "request": redact_payload(payload),
        }
        return ExecutionResult(
            outputs={
                "out": str(out),
                "video_bytes": len(video_bytes),
                "interaction_id": iid,
                "video_uri": video_uri,
                "polls": polls,
            },
            usage=usage,
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK video {plan.verb} [{plan.provider}/{plan.model_spec.model_id}] "
                f"{out} ({len(video_bytes)} bytes, {plan.context['resolution']} {plan.context['aspect']}, "
                f"{plan.context['duration']}s) interaction_id={iid} est=${plan.cost_estimate['total_usd_est']:.4f}"
            ),
            meta=meta,
        )

    def _exec_video_common(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        if plan.context.get("protocol") == "interactions":
            return self._exec_video_interactions(plan, api_key=api_key, timeout=timeout)
        t0 = time.perf_counter()
        payload = plan.payloads[0]
        req_timeout = max(60.0, float(timeout))
        op = http_post_json(plan.endpoint, payload, api_key=api_key, timeout=req_timeout)
        op_name = op.get("name")
        if not op_name:
            raise MediaApiError("video predictLongRunning response missing long-running operation 'name'")

        poll_interval = max(0.0, float(plan.context.get("poll_interval", 10.0)))
        max_wait = max(1.0, float(plan.context.get("max_wait", 600.0)))
        poll_url = f"{plan.api_base}/{op_name.lstrip('/')}"
        polls = 0
        deadline = time.monotonic() + max_wait

        while not op.get("done"):
            if time.monotonic() >= deadline:
                raise MediaApiError(
                    f"video {plan.verb} timed out after {max_wait:.0f}s while polling operation '{op_name}'. "
                    f"You can check it manually via GET {poll_url}."
                )
            if poll_interval > 0:
                time.sleep(min(poll_interval, max(0.0, deadline - time.monotonic())))
            polls += 1
            op = http_get_json(poll_url, api_key=api_key, timeout=req_timeout)

        if op.get("error"):
            raise MediaApiError(f"video {plan.verb} operation '{op_name}' failed: {json.dumps(op['error'])}")

        video_uri, inline_bytes = _extract_video_sample(op)
        if inline_bytes is not None:
            video_bytes = inline_bytes
        else:
            assert video_uri is not None
            video_bytes = http_download_bytes(video_uri, api_key=api_key, timeout=req_timeout)

        out: Path = plan.context["out"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(video_bytes)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        usage = _extract_usage(op) or _extract_usage(op.get("response") or {})
        meta = {
            "resolved": plan.resolved_metadata(),
            "operation_name": op_name,
            "polls": polls,
            "video_uri": video_uri,
            "source_video_uri": plan.context.get("source_video_uri"),
            "aspect_ratio": plan.context["aspect"],
            "resolution": plan.context["resolution"],
            "duration_seconds": plan.context["duration"],
            "out": str(out),
            "video_bytes": len(video_bytes),
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": usage,
            "request": redact_payload(payload),
        }
        return ExecutionResult(
            outputs={
                "out": str(out),
                "video_bytes": len(video_bytes),
                "operation_name": op_name,
                "video_uri": video_uri,
                "polls": polls,
            },
            usage=usage,
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK video {plan.verb} [{plan.provider}/{plan.model_spec.model_id}] "
                f"{out} ({len(video_bytes)} bytes, {plan.context['resolution']} {plan.context['aspect']}, "
                f"{polls} poll(s)) op={op_name} est=${plan.cost_estimate['total_usd_est']:.4f}"
            ),
            meta=meta,
        )

    _exec_video_generate = _exec_video_common
    _exec_video_extend = _exec_video_common

    # ================================================================== JUDGE
    def _estimate_judge_cost(self, payloads: list[dict], spec: ModelSpec) -> dict:
        chars, media_items = 0, 0
        q_count = 0
        for p in payloads:
            for it in p.get("input") or []:
                if isinstance(it, dict):
                    if it.get("type") == "text":
                        chars += len(it.get("text") or "")
                    else:
                        media_items += 1
            qs = p.get("questions") or {}
            q_count += len(qs)
            chars += len(json.dumps(qs))
        in_tokens = chars // EST_CHARS_PER_TEXT_TOKEN + media_items * EST_TOKENS_PER_INPUT_IMAGE
        in_usd = in_tokens * DECISIONS_INPUT_USD_PER_TOKEN
        return {
            "currency": "USD",
            "requests": len(payloads),
            "questions_total": q_count,
            "input_tokens_est": int(in_tokens),
            "output_tokens": 0,
            "total_usd_est": round(in_usd, 6),
            "basis": f"{spec.model_id} Decisions API: $0.10/1M input tokens, $0.00 output tokens (single forward pass)",
        }

    def _build_score_questions(self, params: dict[str, Any]) -> dict[str, dict]:
        if params.get("questions_file"):
            qf = Path(params["questions_file"])
            if not qf.is_file():
                raise MediaUsageError(f"--questions-file not found: {qf}")
            data = json.loads(qf.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not data:
                raise MediaUsageError("--questions-file must contain a non-empty JSON object mapping question names to definitions")
            return data

        questions: dict[str, dict] = {}
        rubric = params.get("rubric") or []
        if rubric:
            if len(rubric) < 2:
                raise MediaUsageError("--rubric requires at least 2 ordered levels (lowest to highest)")
            questions["rubric_score"] = {
                "type": "score",
                "instructions": params.get("criteria") or "Rate the overall quality of the input against the rubric.",
                "criteria": list(rubric),
            }
        for i, qtext in enumerate(params.get("question") or [], start=1):
            questions[f"check_{i}"] = {"type": "noul", "instructions": qtext}
        choices = params.get("choice") or []
        if choices:
            crit_map: dict[str, str] = {}
            for item in choices:
                if ":" in item:
                    k, desc = item.split(":", 1)
                    crit_map[k.strip()] = desc.strip()
                else:
                    crit_map[item.strip()] = item.strip()
            if len(crit_map) < 2:
                raise MediaUsageError("--choice requires at least 2 options")
            questions["category"] = {
                "type": "choice",
                "instructions": params.get("criteria") or "Select the best-matching category.",
                "criteria": crit_map,
            }
        if not questions:
            raise MediaUsageError(
                "judge score requires --questions-file <json> OR at least one of --rubric (2+ levels), --question, or --choice (2+ options)"
            )
        return questions

    def _plan_judge_score(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        resolution = params.get("resolution") or "high"
        if resolution not in JUDGE_RESOLUTIONS:
            raise MediaUsageError(f"--resolution must be one of {' | '.join(JUDGE_RESOLUTIONS)}")
        questions = self._build_score_questions(params)
        instruction = (params.get("instruction") or "Evaluate the provided input accurately.").strip()

        raw_inputs = list(params.get("inputs") or [])
        text_input = params.get("text")
        if not raw_inputs and not text_input:
            raise MediaUsageError("judge score requires at least one input file path or --text <string>")

        payloads: list[dict] = []
        labels: list[str] = []
        if text_input:
            payloads.append({
                "model": spec.model_id,
                "input": [{"type": "text", "text": f"{instruction}\n\n{text_input}"}],
                "questions": questions,
            })
            labels.append("<text>")
        for item in raw_inputs:
            p = Path(item)
            part = _media_input_part_for_decisions(p, resolution)
            payloads.append({
                "model": spec.model_id,
                "input": [part, {"type": "text", "text": instruction}],
                "questions": questions,
            })
            labels.append(str(p))

        cost = self._estimate_judge_cost(payloads, spec)
        endpoint = f"{base}/decisions"
        out_path = Path(params["out"]) if params.get("out") else None
        targets: dict[str, Any] = {"inputs": labels}
        if out_path:
            targets["out"] = str(out_path)
            targets["meta"] = str(out_path.with_suffix(".meta.json"))
        return ExecutionPlan(
            provider=self.name,
            capability="judge",
            verb="score",
            model_spec=spec,
            endpoint=endpoint,
            payloads=payloads,
            cost_estimate=cost,
            output_targets=targets,
            api_base=base,
            context={"labels": labels, "out": out_path},
        )

    def _exec_judge_score(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        rows = []
        total_in_tokens = 0
        for label, payload in zip(plan.context["labels"], plan.payloads):
            t_req = time.perf_counter()
            body = http_post_json(plan.endpoint, payload, api_key=api_key, timeout=max(30.0, float(timeout)))
            req_ms = round((time.perf_counter() - t_req) * 1000.0, 1)
            usage = _extract_usage(body) or {}
            in_tok = int(usage.get("total_input_tokens") or usage.get("inputTokenCount") or 0)
            total_in_tokens += in_tok
            rows.append({
                "input": label,
                "answers": body.get("answers") or {},
                "latency_ms": req_ms,
                "usage": usage,
            })

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        out: Path | None = plan.context.get("out")
        report = {
            "resolved": plan.resolved_metadata(),
            "results": rows,
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": {"total_input_tokens": total_in_tokens, "output_tokens": 0},
        }
        if out:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        meta = {**report, "requests": [redact_payload(p) for p in plan.payloads]}
        return ExecutionResult(
            outputs={"results": rows, **({"out": str(out)} if out else {})},
            usage={"total_input_tokens": total_in_tokens, "output_tokens": 0},
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK judge score [{plan.provider}/{plan.model_spec.model_id}] "
                f"evaluated {len(rows)} input(s) ({total_in_tokens} in / 0 out tokens) "
                f"est=${plan.cost_estimate['total_usd_est']:.6f}"
            ),
            meta=meta,
        )

    def _plan_judge_compare(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        candidates = [Path(c) for c in params.get("candidates") or []]
        if len(candidates) < 2:
            raise MediaUsageError("judge compare requires at least 2 candidate file paths")
        criteria = (params.get("criteria") or "").strip()
        if not criteria:
            raise MediaUsageError("judge compare requires --criteria <what to compare>")
        mode = params.get("mode") or "joint"
        if mode not in ("joint", "rubric"):
            raise MediaUsageError("--mode must be 'joint' or 'rubric'")
        resolution = params.get("resolution") or "high"
        if resolution not in JUDGE_RESOLUTIONS:
            raise MediaUsageError(f"--resolution must be one of {' | '.join(JUDGE_RESOLUTIONS)}")

        labels = [f"candidate_{chr(65 + i)}" if i < 26 else f"candidate_{i + 1}" for i in range(len(candidates))]
        payloads: list[dict] = []
        if mode == "joint":
            input_parts: list[dict[str, Any]] = []
            choice_criteria: dict[str, str] = {}
            for lbl, cp in zip(labels, candidates):
                input_parts.append({"type": "text", "text": f"=== {lbl} ({cp.name}) ==="})
                input_parts.append(_media_input_part_for_decisions(cp, resolution))
                choice_criteria[lbl] = f"{lbl} ({cp.name}) best satisfies: {criteria}"
            input_parts.append({
                "type": "text",
                "text": f"Compare the candidates above strictly according to this criterion: {criteria}",
            })
            payloads.append({
                "model": spec.model_id,
                "input": input_parts,
                "questions": {
                    "winner": {
                        "type": "choice",
                        "instructions": f"Which candidate best satisfies the criteria: {criteria}?",
                        "criteria": choice_criteria,
                    },
                },
            })
        else:
            rubric_levels = [
                "0 - Fails the criteria clearly.",
                "1 - Weak match with notable defects.",
                "2 - Acceptable match with minor issues.",
                "3 - Strong match with high quality.",
                "4 - Outstanding match, best-in-class.",
            ]
            for cp in candidates:
                payloads.append({
                    "model": spec.model_id,
                    "input": [
                        _media_input_part_for_decisions(cp, resolution),
                        {"type": "text", "text": f"Evaluate this candidate strictly on: {criteria}"},
                    ],
                    "questions": {
                        "quality": {
                            "type": "score",
                            "instructions": f"How well does this candidate satisfy: {criteria}?",
                            "criteria": rubric_levels,
                        },
                    },
                })

        cost = self._estimate_judge_cost(payloads, spec)
        endpoint = f"{base}/decisions"
        out_path = Path(params["out"]) if params.get("out") else None
        targets: dict[str, Any] = {"candidates": [str(c) for c in candidates], "mode": mode}
        if out_path:
            targets["out"] = str(out_path)
            targets["meta"] = str(out_path.with_suffix(".meta.json"))
        return ExecutionPlan(
            provider=self.name,
            capability="judge",
            verb="compare",
            model_spec=spec,
            endpoint=endpoint,
            payloads=payloads,
            cost_estimate=cost,
            output_targets=targets,
            api_base=base,
            context={
                "candidates": [str(c) for c in candidates],
                "labels": labels,
                "mode": mode,
                "criteria": criteria,
                "out": out_path,
            },
        )

    def _exec_judge_compare(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        mode = plan.context["mode"]
        candidates: list[str] = plan.context["candidates"]
        labels: list[str] = plan.context["labels"]
        label_to_path = dict(zip(labels, candidates))
        total_in_tokens = 0

        if mode == "joint":
            body = http_post_json(plan.endpoint, plan.payloads[0], api_key=api_key, timeout=max(30.0, float(timeout)))
            usage = _extract_usage(body) or {}
            total_in_tokens = int(usage.get("total_input_tokens") or usage.get("inputTokenCount") or 0)
            ans = (body.get("answers") or {}).get("winner") or {}
            winner_label = ans.get("choice") or ans.get("value")
            winner_path = label_to_path.get(winner_label)
            confidence = float(ans.get("confidence", 0.0))
            probs = ans.get("probabilities") or {}
            rankings = [
                {
                    "label": lbl,
                    "candidate": label_to_path[lbl],
                    "probability": float(probs.get(lbl, 1.0 if lbl == winner_label else 0.0)),
                }
                for lbl in labels
            ]
            rankings.sort(key=lambda r: (-r["probability"], r["label"]))
            comparison = {
                "mode": "joint",
                "criteria": plan.context["criteria"],
                "winner_label": winner_label,
                "winner": winner_path,
                "confidence": round(confidence, 4),
                "rankings": rankings,
                "raw_answers": body.get("answers") or {},
            }
        else:
            rankings = []
            for lbl, cpath, payload in zip(labels, candidates, plan.payloads):
                body = http_post_json(plan.endpoint, payload, api_key=api_key, timeout=max(30.0, float(timeout)))
                usage = _extract_usage(body) or {}
                total_in_tokens += int(usage.get("total_input_tokens") or usage.get("inputTokenCount") or 0)
                q = (body.get("answers") or {}).get("quality") or {}
                score = float(q.get("score", q.get("value", 0.0)))
                conf = float(q.get("confidence", 0.0))
                rankings.append({
                    "label": lbl,
                    "candidate": cpath,
                    "score": round(score, 4),
                    "confidence": round(conf, 4),
                    "raw_answers": body.get("answers") or {},
                })
            rankings.sort(key=lambda r: (-r["score"], -r["confidence"], r["candidate"]))
            top = rankings[0]
            comparison = {
                "mode": "rubric",
                "criteria": plan.context["criteria"],
                "winner_label": top["label"],
                "winner": top["candidate"],
                "winner_score": top["score"],
                "confidence": top["confidence"],
                "rankings": rankings,
            }

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        out: Path | None = plan.context.get("out")
        report = {
            "resolved": plan.resolved_metadata(),
            "comparison": comparison,
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": {"total_input_tokens": total_in_tokens, "output_tokens": 0},
        }
        if out:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        meta = {**report, "requests": [redact_payload(p) for p in plan.payloads]}
        return ExecutionResult(
            outputs={**comparison, **({"out": str(out)} if out else {})},
            usage={"total_input_tokens": total_in_tokens, "output_tokens": 0},
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK judge compare [{plan.provider}/{plan.model_spec.model_id}] "
                f"winner={comparison['winner']} ({comparison['winner_label']}, conf={comparison['confidence']:.2f}) "
                f"est=${plan.cost_estimate['total_usd_est']:.6f}"
            ),
            meta=meta,
        )

    def _build_rubric_input_parts(
        self, candidate_path: Path, rubric: dict[str, Any], resolution: str
    ) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = []
        if rubric.get("goal"):
            parts.append({"type": "text", "text": f"Evaluation goal: {rubric['goal']}"})
        for cf in rubric.get("context_files") or []:
            cp = Path(cf)
            parts.append({"type": "text", "text": f"=== Reference context ({cp.name}) ==="})
            parts.append(_media_input_part_for_decisions(cp, resolution))
        parts.append({"type": "text", "text": f"=== Candidate ({candidate_path.name}) ==="})
        parts.append(_media_input_part_for_decisions(candidate_path, resolution))
        instr = rubric.get("instruction") or "Evaluate the candidate accurately against every atomic question."
        parts.append({"type": "text", "text": instr})
        return parts

    def _plan_judge_eval(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        candidates = [Path(c) for c in params.get("candidates") or []]
        if not candidates:
            raise MediaUsageError("judge eval requires at least one candidate file path")
        resolution = params.get("resolution") or "high"
        if resolution not in JUDGE_RESOLUTIONS:
            raise MediaUsageError(f"--resolution must be one of {' | '.join(JUDGE_RESOLUTIONS)}")
        rubric = load_rubric(Path(params["rubric_file"]))
        questions = rubric_to_decisions_questions(rubric)
        workers = max(1, min(32, int(params.get("workers") or 6)))

        payloads = [
            {
                "model": spec.model_id,
                "input": self._build_rubric_input_parts(cp, rubric, resolution),
                "questions": questions,
            }
            for cp in candidates
        ]
        cost = self._estimate_judge_cost(payloads, spec)
        endpoint = f"{base}/decisions"
        out_path = Path(params["out"]) if params.get("out") else None
        targets: dict[str, Any] = {
            "rubric": rubric["path"],
            "rubric_name": rubric["name"],
            "questions": rubric["question_count"],
            "candidates": [str(c) for c in candidates],
        }
        if out_path:
            targets["out"] = str(out_path)
            targets["meta"] = str(out_path.with_suffix(".meta.json"))
        return ExecutionPlan(
            provider=self.name,
            capability="judge",
            verb="eval",
            model_spec=spec,
            endpoint=endpoint,
            payloads=payloads,
            cost_estimate=cost,
            output_targets=targets,
            api_base=base,
            context={
                "rubric": rubric,
                "candidates": [str(c) for c in candidates],
                "workers": workers,
                "out": out_path,
            },
        )

    def _run_stage1_eval(
        self,
        *,
        endpoint: str,
        candidates: list[str],
        payloads: list[dict[str, Any]],
        rubric: dict[str, Any],
        api_key: str,
        timeout: float,
        workers: int,
    ) -> tuple[list[dict[str, Any]], int]:
        def _eval_one(item: tuple[str, dict[str, Any]]) -> tuple[dict[str, Any], int]:
            cpath, payload = item
            t_req = time.perf_counter()
            body = http_post_json(endpoint, payload, api_key=api_key, timeout=max(30.0, float(timeout)))
            req_ms = round((time.perf_counter() - t_req) * 1000.0, 1)
            usage = _extract_usage(body) or {}
            in_tok = int(usage.get("total_input_tokens") or usage.get("inputTokenCount") or 0)
            scored = evaluate_rubric_answers(rubric, body.get("answers") or {})
            return {
                "candidate": cpath,
                **scored,
                "latency_ms": req_ms,
                "input_tokens": in_tok,
                "raw_answers": body.get("answers") or {},
            }, in_tok

        items = list(zip(candidates, payloads))
        if workers == 1 or len(items) == 1:
            results_pairs = [_eval_one(it) for it in items]
        else:
            with ThreadPoolExecutor(max_workers=min(workers, len(items))) as pool:
                results_pairs = list(pool.map(_eval_one, items))

        rows = [r for r, _ in results_pairs]
        total_tokens = sum(t for _, t in results_pairs)
        rows.sort(key=lambda r: (not r["passed_gates"], -r["score"], r["candidate"]))
        return rows, total_tokens

    def _exec_judge_eval(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        rubric = plan.context["rubric"]
        rows, total_in_tokens = self._run_stage1_eval(
            endpoint=plan.endpoint,
            candidates=plan.context["candidates"],
            payloads=plan.payloads,
            rubric=rubric,
            api_key=api_key,
            timeout=timeout,
            workers=int(plan.context["workers"]),
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        passed = sum(1 for r in rows if r["status"] == "PASS")
        warned = sum(1 for r in rows if r["status"] == "WARN")
        failed = sum(1 for r in rows if r["status"] == "FAIL")
        out: Path | None = plan.context.get("out")
        report = {
            "resolved": plan.resolved_metadata(),
            "rubric": {
                "name": rubric["name"],
                "path": rubric["path"],
                "goal": rubric["goal"],
                "gates": len(rubric["gates"]),
                "axes": len(rubric["axes"]),
                "questions": rubric["question_count"],
            },
            "summary": {"total": len(rows), "pass": passed, "warn": warned, "fail": failed},
            "results": rows,
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": {"total_input_tokens": total_in_tokens, "output_tokens": 0},
        }
        if out:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        meta = {**report, "requests_sample": redact_payload(plan.payloads[0]) if plan.payloads else None}
        top_row = rows[0]
        return ExecutionResult(
            outputs={"summary": report["summary"], "results": rows, **({"out": str(out)} if out else {})},
            usage={"total_input_tokens": total_in_tokens, "output_tokens": 0},
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK judge eval [{plan.provider}/{plan.model_spec.model_id}] "
                f"rubric={rubric['name']} ({rubric['question_count']} q) | "
                f"{passed} PASS, {warned} WARN, {failed} FAIL | top={top_row['candidate']} ({top_row['score']:.1f}/100) "
                f"est=${plan.cost_estimate['total_usd_est']:.6f}"
            ),
            meta=meta,
        )

    def _plan_judge_rank(self, spec: ModelSpec, params: dict[str, Any], base: str) -> ExecutionPlan:
        candidates = [Path(c) for c in params.get("candidates") or []]
        if len(candidates) < 2:
            raise MediaUsageError("judge rank requires at least 2 candidate file paths")
        resolution = params.get("resolution") or "high"
        if resolution not in JUDGE_RESOLUTIONS:
            raise MediaUsageError(f"--resolution must be one of {' | '.join(JUDGE_RESOLUTIONS)}")
        rubric = load_rubric(Path(params["rubric_file"]))
        questions = rubric_to_decisions_questions(rubric)
        workers = max(1, min(32, int(params.get("workers") or 6)))
        stage1_top = max(2, min(len(candidates), int(params.get("stage1_top") or 8)))
        wildcards = max(0, int(params.get("wildcards") if params.get("wildcards") is not None else 1))
        top_n = max(1, min(len(candidates), int(params.get("top") or 4)))
        run_pairwise = not bool(params.get("no_pairwise", False))
        compare_criteria = (params.get("criteria") or rubric.get("compare_criteria") or rubric.get("goal") or "").strip()
        if run_pairwise and not compare_criteria:
            compare_criteria = f"Overall best match to rubric '{rubric['name']}'."

        stage1_payloads = [
            {
                "model": spec.model_id,
                "input": self._build_rubric_input_parts(cp, rubric, resolution),
                "questions": questions,
            }
            for cp in candidates
        ]
        s1_cost = self._estimate_judge_cost(stage1_payloads, spec)

        # Estimate Stage 2 position-debiased pairwise calls (2 calls per pair: A-vs-B and B-vs-A)
        est_shortlist_n = min(len(candidates), stage1_top + wildcards)
        est_pairs = len(generate_swiss_pairs([{}] * est_shortlist_n)) if run_pairwise else 0
        est_s2_calls = est_pairs * 2
        per_cand_tokens = max(1, s1_cost["input_tokens_est"] // max(1, len(candidates)))
        est_s2_tokens = est_s2_calls * (per_cand_tokens * 2 + 120)
        est_s2_usd = est_s2_tokens * DECISIONS_INPUT_USD_PER_TOKEN

        total_tokens_est = s1_cost["input_tokens_est"] + est_s2_tokens
        total_usd_est = round(s1_cost["total_usd_est"] + est_s2_usd, 6)
        cost = {
            "currency": "USD",
            "stage1_requests": len(stage1_payloads),
            "stage2_requests_est": est_s2_calls,
            "stage2_pairs_est": est_pairs,
            "questions_per_stage1_call": rubric["question_count"],
            "input_tokens_est": int(total_tokens_est),
            "output_tokens": 0,
            "total_usd_est": total_usd_est,
            "basis": (
                f"{spec.model_id} 2-stage funnel: Stage 1 ({len(stage1_payloads)} calls x {rubric['question_count']} q) "
                f"+ Stage 2 ({est_s2_calls} position-debiased pairwise calls); $0.10/1M input, $0.00 output"
            ),
        }
        endpoint = f"{base}/decisions"
        out_path = Path(params["out"]) if params.get("out") else None
        targets: dict[str, Any] = {
            "rubric": rubric["path"],
            "rubric_name": rubric["name"],
            "candidates_count": len(candidates),
            "stage1_top": stage1_top,
            "wildcards": wildcards,
            "finalists_top": top_n,
            "pairwise_enabled": run_pairwise,
        }
        if out_path:
            targets["out"] = str(out_path)
            targets["meta"] = str(out_path.with_suffix(".meta.json"))
        return ExecutionPlan(
            provider=self.name,
            capability="judge",
            verb="rank",
            model_spec=spec,
            endpoint=endpoint,
            payloads=stage1_payloads[:2],  # Sample payloads for dry-run inspection without bloating 50-item stdout
            cost_estimate=cost,
            output_targets=targets,
            api_base=base,
            context={
                "rubric": rubric,
                "candidates": [str(c) for c in candidates],
                "stage1_payloads": stage1_payloads,
                "resolution": resolution,
                "workers": workers,
                "stage1_top": stage1_top,
                "wildcards": wildcards,
                "top_n": top_n,
                "run_pairwise": run_pairwise,
                "compare_criteria": compare_criteria,
                "out": out_path,
            },
        )

    def _exec_judge_rank(
        self, plan: ExecutionPlan, *, api_key: str, timeout: float
    ) -> ExecutionResult:
        t0 = time.perf_counter()
        rubric = plan.context["rubric"]
        candidates: list[str] = plan.context["candidates"]
        workers = int(plan.context["workers"])
        resolution = plan.context["resolution"]

        # Stage 1: parallel rubric evaluation across all candidates
        stage1_rows, s1_tokens = self._run_stage1_eval(
            endpoint=plan.endpoint,
            candidates=candidates,
            payloads=plan.context["stage1_payloads"],
            rubric=rubric,
            api_key=api_key,
            timeout=timeout,
            workers=workers,
        )
        shortlist, dropped = select_stage1_shortlist(
            stage1_rows,
            stage1_top=int(plan.context["stage1_top"]),
            wildcards=int(plan.context["wildcards"]),
        )

        # Stage 2: position-debiased pairwise tournament (A-vs-B AND B-vs-A)
        match_records: list[dict[str, Any]] = []
        s2_tokens = 0
        if plan.context["run_pairwise"] and len(shortlist) >= 2:
            pairs = generate_swiss_pairs(shortlist)
            criteria = plan.context["compare_criteria"]
            part_cache = {
                row["candidate"]: _media_input_part_for_decisions(Path(row["candidate"]), resolution)
                for row in shortlist
            }

            def _pair_payload(first_path: str, second_path: str) -> dict[str, Any]:
                p1, p2 = Path(first_path), Path(second_path)
                return {
                    "model": plan.model_spec.model_id,
                    "input": [
                        {"type": "text", "text": f"=== candidate_A ({p1.name}) ==="},
                        part_cache[first_path],
                        {"type": "text", "text": f"=== candidate_B ({p2.name}) ==="},
                        part_cache[second_path],
                        {"type": "text", "text": f"Compare candidate_A and candidate_B strictly on: {criteria}"},
                    ],
                    "questions": {
                        "winner": {
                            "type": "choice",
                            "instructions": f"Which candidate is stronger according to: {criteria}?",
                            "criteria": {
                                "candidate_A": f"candidate_A ({p1.name}) best satisfies: {criteria}",
                                "candidate_B": f"candidate_B ({p2.name}) best satisfies: {criteria}",
                            },
                        },
                    },
                }

            def _extract_p_first(body: dict[str, Any]) -> tuple[float, str | None, int]:
                usage = _extract_usage(body) or {}
                in_tok = int(usage.get("total_input_tokens") or usage.get("inputTokenCount") or 0)
                w = (body.get("answers") or {}).get("winner") or {}
                choice = w.get("choice") or w.get("value")
                probs = w.get("probabilities") or {}
                if "candidate_A" in probs:
                    p_first = float(probs["candidate_A"])
                else:
                    conf = float(w.get("confidence", 0.5))
                    p_first = conf if choice == "candidate_A" else (1.0 - conf)
                return p_first, choice, in_tok

            def _run_match(pair: tuple[int, int]) -> tuple[dict[str, Any], int]:
                i, j = pair
                ca, cb = shortlist[i]["candidate"], shortlist[j]["candidate"]
                body_ab = http_post_json(plan.endpoint, _pair_payload(ca, cb), api_key=api_key, timeout=max(30.0, float(timeout)))
                body_ba = http_post_json(plan.endpoint, _pair_payload(cb, ca), api_key=api_key, timeout=max(30.0, float(timeout)))
                p_a_in_ab, ch_ab, tok_ab = _extract_p_first(body_ab)
                p_b_in_ba, ch_ba, tok_ba = _extract_p_first(body_ba)
                p_a_in_ba = 1.0 - p_b_in_ba
                debiased_p_a = round((p_a_in_ab + p_a_in_ba) / 2.0, 4)
                debiased_p_b = round(1.0 - debiased_p_a, 4)
                winner_ab = ca if ch_ab == "candidate_A" else cb
                winner_ba = cb if ch_ba == "candidate_A" else ca
                return {
                    "candidate_a": ca,
                    "candidate_b": cb,
                    "debiased_p_a": debiased_p_a,
                    "debiased_p_b": debiased_p_b,
                    "winner": ca if debiased_p_a >= debiased_p_b else cb,
                    "position_consistent": winner_ab == winner_ba,
                }, tok_ab + tok_ba

            if workers == 1 or len(pairs) == 1:
                m_pairs = [_run_match(p) for p in pairs]
            else:
                with ThreadPoolExecutor(max_workers=min(workers, len(pairs))) as pool:
                    m_pairs = list(pool.map(_run_match, pairs))
            match_records = [m for m, _ in m_pairs]
            s2_tokens = sum(t for _, t in m_pairs)
            ranked_shortlist = aggregate_pairwise_results(shortlist, match_records)
        else:
            ranked_shortlist = [
                {**row, "rank": idx, "pairwise_win_rate": None, "composite_score": row["score"], "margin_over_next": None, "close_call_with_next": False}
                for idx, row in enumerate(shortlist, start=1)
            ]

        # Build finalists slice: top_n overall, ensuring at least one wildcard stays visible if selected
        top_n = int(plan.context["top_n"])
        finalists = list(ranked_shortlist[:top_n])
        finalist_paths = {f["candidate"] for f in finalists}
        for row in ranked_shortlist[top_n:]:
            if str(row.get("selection_reason") or "").startswith("wildcard:") and row["candidate"] not in finalist_paths:
                finalists.append(row)
                finalist_paths.add(row["candidate"])
                break

        total_in_tokens = s1_tokens + s2_tokens
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        out: Path | None = plan.context.get("out")
        report = {
            "resolved": plan.resolved_metadata(),
            "rubric": {
                "name": rubric["name"],
                "path": rubric["path"],
                "goal": rubric["goal"],
                "gates": len(rubric["gates"]),
                "axes": len(rubric["axes"]),
                "questions": rubric["question_count"],
            },
            "funnel": {
                "total_candidates": len(candidates),
                "passed_gates": sum(1 for r in stage1_rows if r["passed_gates"]),
                "shortlist_count": len(shortlist),
                "pairwise_matches": len(match_records),
                "finalists_count": len(finalists),
            },
            "finalists": finalists,
            "ranked_shortlist": ranked_shortlist,
            "pairwise_matches": match_records,
            "stage1_dropped_count": len(dropped),
            "stage1_results": stage1_rows,
            "elapsed_ms": elapsed_ms,
            "cost_estimate": plan.cost_estimate,
            "usage": {
                "stage1_input_tokens": s1_tokens,
                "stage2_input_tokens": s2_tokens,
                "total_input_tokens": total_in_tokens,
                "output_tokens": 0,
            },
        }
        if out:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        meta = {**report, "stage1_sample_request": redact_payload(plan.payloads[0]) if plan.payloads else None}
        leader = finalists[0]
        return ExecutionResult(
            outputs={"funnel": report["funnel"], "finalists": finalists, **({"out": str(out)} if out else {})},
            usage=report["usage"],
            elapsed_ms=elapsed_ms,
            summary_line=(
                f"AGENT_MEDIA_OK judge rank [{plan.provider}/{plan.model_spec.model_id}] "
                f"{len(candidates)} -> {len(shortlist)} -> {len(finalists)} finalists | "
                f"#1={leader['candidate']} (rubric={leader['score']:.1f}"
                + (f", win_rate={leader['pairwise_win_rate']:.2f}" if leader.get("pairwise_win_rate") is not None else "")
                + f") est=${plan.cost_estimate['total_usd_est']:.6f}"
            ),
            meta=meta,
        )
