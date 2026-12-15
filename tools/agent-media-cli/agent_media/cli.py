"""agent-media CLI entrypoint.

Capability-first verbs with Radical Model Transparency:
  agent-media models [--provider P] [--capability C] [--json]
  agent-media docs <model-or-capability> [--path-only] [--json]
  agent-media budget [--month YYYY-MM] [--set-cap USD] [--history N] [--json]
  agent-media image <generate|edit|cutout|decompose|mask-edit|upscale|svg-layout> ...
  agent-media music <generate> ...
  agent-media video <generate|extend> ...
  agent-media judge <score|compare> ...
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .config import load_api_key, set_monthly_budget_usd
from .errors import MediaError, MediaUsageError
from .ledger import check_budget_guard, monthly_summary, project_budget, read_entries, record_spend
from .providers import get_provider
from .providers.google import (
    IMAGE_ASPECTS,
    IMAGE_BACKGROUNDS,
    IMAGE_GEN_SIZES,
    IMAGE_GROUNDING,
    IMAGE_UPSCALE_SIZES,
    JUDGE_RESOLUTIONS,
    MUSIC_FORMATS,
    VIDEO_ASPECTS,
    VIDEO_DURATIONS,
    VIDEO_RESOLUTIONS,
)
from .registry import list_models, resolve_doc_target, resolve_model_spec


def _write_json(path: Path, data: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


# ------------------------------------------------------------------ Introspection commands
def cmd_models(args: argparse.Namespace) -> int:
    specs = list_models(provider=args.provider, capability=args.capability)
    if args.json:
        print(json.dumps({"models": [m.to_dict() for m in specs]}, indent=2))
        return 0

    if not specs:
        print("No matching models registered.")
        return 0

    print("Registered agent-media models:")
    for m in specs:
        caps = ", ".join(m.capabilities)
        verbs = ", ".join(m.verbs)
        default_tag = f" [default for: {', '.join(m.is_default_for)}]" if m.is_default_for else ""
        print(f"\n  {m.model_id}  ({m.provider} · {m.display_name}){default_tag}")
        print(f"    capabilities : {caps}  |  verbs: {verbs}")
        print(f"    endpoints    : {', '.join(f'{k}={v}' for k, v in m.endpoints.items())}")
        print(f"    pricing      : {json.dumps(m.pricing)}")
        print(f"    doc_path     : {m.doc_path}")
        print(f"    official_url : {m.official_docs_url}  (verified {m.last_verified})")
        if m.notes:
            print(f"    notes        : {m.notes}")
    return 0


def cmd_docs(args: argparse.Namespace) -> int:
    spec = resolve_doc_target(args.target)
    doc_path = spec.doc_path
    if not doc_path.is_file():
        raise MediaUsageError(f"bundled doc not found for {spec.model_id}: {doc_path}")
    if args.path_only:
        print(str(doc_path))
        return 0
    content = doc_path.read_text(encoding="utf-8")
    if args.json:
        print(json.dumps({
            "model_id": spec.model_id,
            "provider": spec.provider,
            "capabilities": list(spec.capabilities),
            "doc_path": str(doc_path),
            "official_docs_url": spec.official_docs_url,
            "last_verified": spec.last_verified,
            "content": content,
        }, indent=2))
        return 0
    print(content, end="" if content.endswith("\n") else "\n")
    return 0


def cmd_budget(args: argparse.Namespace) -> int:
    if args.set_cap is not None:
        cfg_path = set_monthly_budget_usd(float(args.set_cap))
        if not args.json:
            print(f"Updated monthly budget soft cap to ${float(args.set_cap):.2f} ({cfg_path})")
    summary = monthly_summary(month=args.month)
    history_n = int(args.history or 0)
    recent = read_entries(month=summary["month"])[-history_n:] if history_n > 0 else []
    payload = {**summary, **({"recent": recent} if history_n > 0 else {})}
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    print(f"agent-media budget ({summary['month']}):")
    print(f"  ledger     : {summary['ledger_path']}")
    print(f"  spent      : ${summary['spent_usd']:.4f} ({summary['calls']} call(s))")
    print(f"  monthly cap: ${summary['monthly_budget_usd']:.2f}")
    print(f"  remaining  : ${summary['remaining_usd']:.4f}" + ("  [OVER BUDGET]" if summary["over_budget"] else ""))
    if summary["by_model"]:
        print("  by model:")
        for model_id, row in sorted(summary["by_model"].items()):
            print(f"    - {model_id}: {row['calls']} call(s), est ${row['estimated_usd']:.4f}")
    if recent:
        print(f"  recent ({len(recent)}):")
        for e in recent:
            print(
                f"    - {e.get('ts')}  {e.get('provider')}/{e.get('model')}  "
                f"{e.get('capability')} {e.get('verb')}  est=${float(e.get('estimated_usd', 0)):.4f}"
            )
    return 0


# ------------------------------------------------------------------ Unified Media Execution
def _run_media_command(
    capability: str,
    verb: str,
    args: argparse.Namespace,
    params: dict[str, Any],
    *,
    default_timeout: float,
) -> int:
    spec = resolve_model_spec(capability, provider=args.provider, model=args.model)
    provider = get_provider(spec.provider)
    plan = provider.plan(capability, verb, spec, params, api_base=args.api_base)

    est_usd = float(plan.cost_estimate.get("total_usd_est", 0.0) or 0.0)
    budget_proj = project_budget(est_usd)
    resolved = plan.resolved_metadata()

    if args.dry_run:
        report = plan.dry_run_dict(budget_proj)
        print(json.dumps(report, indent=2))
        if not args.json:
            print(
                f"AGENT_MEDIA_DRY_RUN_OK: {capability} {verb} | "
                f"provider={resolved['provider']} model={resolved['model']} | "
                f"endpoint={resolved['endpoint']} | doc={resolved['doc_path']} | "
                f"est=${est_usd:.4f} | remaining_after=${budget_proj['remaining_after_est_usd']:.4f} "
                f"(cap=${budget_proj['monthly_budget_usd']:.2f}, no network call)"
            )
        return 0

    # Enforce monthly soft budget cap BEFORE touching keys or network
    check_budget_guard(est_usd, allow_over_budget=bool(args.allow_over_budget))

    api_key, key_source = load_api_key(provider.api_key_env, key_file=args.api_key_file)
    timeout = float(args.timeout) if args.timeout is not None else default_timeout
    result = provider.execute(plan, api_key=api_key, timeout=timeout)

    # Record spend in append-only ledger
    out_ref = plan.output_targets.get("out") or plan.output_targets.get("out_dir")
    ledger_entry = record_spend(
        provider=resolved["provider"],
        capability=capability,
        verb=verb,
        model=resolved["model"],
        endpoint=resolved["endpoint"],
        estimated_usd=est_usd,
        usage=result.usage,
        out=str(out_ref) if out_ref else None,
        status="ok",
    )
    post_budget = monthly_summary(month=ledger_entry["month"])

    # Attach non-secret key source & post-call budget to sidecar metadata
    meta_data = {
        **result.meta,
        "auth_source": key_source,
        "budget_after": {
            "month": post_budget["month"],
            "spent_usd": post_budget["spent_usd"],
            "monthly_budget_usd": post_budget["monthly_budget_usd"],
            "remaining_usd": post_budget["remaining_usd"],
        },
    }
    meta_target = plan.output_targets.get("meta")
    meta_written: str | None = None
    if meta_target:
        mp = _write_json(Path(meta_target), meta_data)
        meta_written = str(mp)

    for wmsg in result.warnings:
        print(f"AGENT_MEDIA_WARN: {wmsg}", file=sys.stderr)

    if args.json:
        print(json.dumps({
            "ok": True,
            "resolved": resolved,
            "outputs": result.outputs,
            "meta_path": meta_written,
            "cost_estimate": plan.cost_estimate,
            "usage": result.usage,
            "budget": meta_data["budget_after"],
            "warnings": result.warnings,
            "elapsed_ms": result.elapsed_ms,
        }, indent=2))
        return 0

    print(result.summary_line)
    print(
        f"  resolved : provider={resolved['provider']} model={resolved['model']} "
        f"endpoint={resolved['endpoint']}"
    )
    print(f"  docs     : {resolved['doc_path']}")
    if meta_written:
        print(f"  meta     : {meta_written}")
    print(
        f"  budget   : spent=${post_budget['spent_usd']:.4f} / ${post_budget['monthly_budget_usd']:.2f} "
        f"(remaining=${post_budget['remaining_usd']:.4f})"
    )
    return 0


# ------------------------------------------------------------------ Parser Setup
def _add_common_network_flags(p: argparse.ArgumentParser, *, default_timeout: float) -> None:
    p.add_argument("--provider", default=None, help="provider name (default: inferred from model or 'google')")
    p.add_argument("--model", default=None, help="exact model ID (e.g. gemini-nano-banana-3, lyria-4, veo-3.1-generate-preview)")
    p.add_argument("--api-key-file", default=None, help="file containing API key (else env var, else ~/.config/agent-media/keys.env)")
    p.add_argument("--api-base", default=None, help=argparse.SUPPRESS)
    p.add_argument("--timeout", type=float, default=default_timeout, help=f"HTTP timeout seconds (default {default_timeout:.0f})")
    p.add_argument("--dry-run", action="store_true", help="validate + print exact model, payload summary, cost & budget; no network/key")
    p.add_argument("--allow-over-budget", action="store_true", help="proceed even if call exceeds monthly soft budget cap")
    p.add_argument("--json", action="store_true", help="emit pure JSON to stdout")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="agent-media",
        description="Provider-agnostic, self-describing shared media CLI (image, music, video, judge).",
    )
    ap.add_argument("--version", action="version", version=f"agent-media {__version__}")
    top = ap.add_subparsers(dest="top_cmd", required=True)

    # models
    p_models = top.add_parser("models", help="List all registered models, exact IDs, constraints, pricing, and doc paths")
    p_models.add_argument("--provider", default=None, help="filter by provider (e.g. google)")
    p_models.add_argument("--capability", choices=("image", "music", "video", "judge"), default=None)
    p_models.add_argument("--json", action="store_true", help="emit JSON")
    p_models.set_defaults(func=cmd_models)

    # docs
    p_docs = top.add_parser("docs", help="Print (or locate) the bundled agent reference Markdown doc for a model or capability")
    p_docs.add_argument("target", help="model ID, alias, or capability (e.g. image, gemini-nano-banana-3, lyria-4, veo-3.1, judge)")
    p_docs.add_argument("--path-only", action="store_true", help="print only the absolute file path to the bundled Markdown doc")
    p_docs.add_argument("--json", action="store_true", help="emit JSON metadata + doc content")
    p_docs.set_defaults(func=cmd_docs)

    # budget
    p_budget = top.add_parser("budget", help="Inspect monthly spend ledger or update the monthly soft budget cap")
    p_budget.add_argument("--month", default=None, help="target month YYYY-MM (default: current UTC month)")
    p_budget.add_argument("--set-cap", type=float, default=None, help="update monthly soft cap in USD (default $40.00)")
    p_budget.add_argument("--history", type=int, default=0, help="show the last N ledger entries for the month")
    p_budget.add_argument("--json", action="store_true", help="emit JSON")
    p_budget.set_defaults(func=cmd_budget)

    # -------------------------------------------------------------- IMAGE
    p_img = top.add_parser("image", help="Generate, edit, cutout, decompose, mask-edit, upscale, or vectorize images")
    img_sub = p_img.add_subparsers(dest="verb", required=True)

    for verb_name in ("generate", "edit", "cutout"):
        sp = img_sub.add_parser(verb_name)
        _add_common_network_flags(sp, default_timeout=300.0)
        sp.add_argument("--prompt", required=True)
        if verb_name == "edit":
            sp.add_argument("--image", default=None, help="source image to edit (optional when --prev is given)")
        sp.add_argument("--ref", action="append", default=[], help="reference image path (repeatable, up to 14)")
        sp.add_argument("--aspect", choices=IMAGE_ASPECTS, default=None)
        sp.add_argument("--size", choices=IMAGE_GEN_SIZES, default="1K")
        sp.add_argument("--thinking", choices=("minimal", "low", "medium", "high"), default=None)
        sp.add_argument("--prev", default=None, help="previous_interaction_id for stateful multi-turn edit")
        sp.add_argument("--grounding", choices=tuple(IMAGE_GROUNDING), default=None)
        if verb_name in ("generate", "edit"):
            sp.add_argument("--background", choices=IMAGE_BACKGROUNDS, default=None)
        else:
            sp.add_argument("--clean-rgba", action="store_true", help="zero near-transparent RGBA fringe pixels (requires Pillow)")
        sp.add_argument("--out", required=True, help="output .png path")

        def _make_img_handler(vn: str):
            def _h(a: argparse.Namespace) -> int:
                return _run_media_command(
                    "image",
                    vn,
                    a,
                    {
                        "prompt": a.prompt,
                        "image": getattr(a, "image", None),
                        "ref": a.ref,
                        "aspect": a.aspect,
                        "size": a.size,
                        "thinking": a.thinking,
                        "prev": a.prev,
                        "grounding": a.grounding,
                        "background": getattr(a, "background", None),
                        "clean_rgba": getattr(a, "clean_rgba", False),
                        "out": a.out,
                    },
                    default_timeout=300.0,
                )
            return _h

        sp.set_defaults(func=_make_img_handler(verb_name))

    sp_dec = img_sub.add_parser("decompose", help="Decompose image into 3-6 pixel-registered full-canvas layers")
    _add_common_network_flags(sp_dec, default_timeout=300.0)
    sp_dec.add_argument("--image", required=True)
    sp_dec.add_argument("--layers", type=int, default=4, help="number of layers (3-6)")
    sp_dec.add_argument("--prompt", default=None, help="extra decomposition guidance")
    sp_dec.add_argument("--aspect", choices=IMAGE_ASPECTS, default=None)
    sp_dec.add_argument("--size", choices=IMAGE_GEN_SIZES, default="1K")
    sp_dec.add_argument("--thinking", choices=("minimal", "low", "medium", "high"), default="medium")
    sp_dec.add_argument("--out-dir", required=True)
    sp_dec.set_defaults(func=lambda a: _run_media_command(
        "image", "decompose", a,
        {"image": a.image, "layers": a.layers, "prompt": a.prompt, "aspect": a.aspect, "size": a.size, "thinking": a.thinking, "out_dir": a.out_dir},
        default_timeout=300.0,
    ))

    sp_mask = img_sub.add_parser("mask-edit", help="Hard binary-mask inpainting (white=edit, black=byte-exact frozen)")
    _add_common_network_flags(sp_mask, default_timeout=300.0)
    sp_mask.add_argument("--base", required=True, help="base image path (512x512 .. ~2K)")
    sp_mask.add_argument("--mask", required=True, help="lossless binary PNG mask matching base dimensions")
    sp_mask.add_argument("--prompt", required=True)
    sp_mask.add_argument("--dilate", type=int, default=0, help="binary mask dilation radius in pixels")
    sp_mask.add_argument("--size", default=None, help="1K|2K (4K/8K rejected: upscale afterward)")
    sp_mask.add_argument("--thinking", choices=("minimal", "low", "medium", "high"), default="medium")
    sp_mask.add_argument("--out", required=True, help="output .png path")
    sp_mask.set_defaults(func=lambda a: _run_media_command(
        "image", "mask-edit", a,
        {"base": a.base, "mask": a.mask, "prompt": a.prompt, "dilate": a.dilate, "size": a.size, "thinking": a.thinking, "out": a.out},
        default_timeout=300.0,
    ))

    sp_up = img_sub.add_parser("upscale", help="Deterministic non-redraw upscale to 2K, 4K, or 8K (auto-stages 1K->2K->8K)")
    _add_common_network_flags(sp_up, default_timeout=300.0)
    sp_up.add_argument("--image", required=True)
    sp_up.add_argument("--to", choices=IMAGE_UPSCALE_SIZES, required=True)
    sp_up.add_argument("--out", required=True, help="output .png path")
    sp_up.set_defaults(func=lambda a: _run_media_command(
        "image", "upscale", a,
        {"image": a.image, "to": a.to, "out": a.out},
        default_timeout=300.0,
    ))

    sp_svg = img_sub.add_parser("svg-layout", help="Generate editable layered SVG with live <text> nodes")
    _add_common_network_flags(sp_svg, default_timeout=300.0)
    sp_svg.add_argument("--prompt", required=True)
    sp_svg.add_argument("--ref", action="append", default=[])
    sp_svg.add_argument("--aspect", choices=IMAGE_ASPECTS, default=None)
    sp_svg.add_argument("--size", choices=IMAGE_GEN_SIZES, default="2K")
    sp_svg.add_argument("--est-layers", type=int, default=3, help="estimated raster layers for costing")
    sp_svg.add_argument("--out-dir", required=True)
    sp_svg.set_defaults(func=lambda a: _run_media_command(
        "image", "svg-layout", a,
        {"prompt": a.prompt, "ref": a.ref, "aspect": a.aspect, "size": a.size, "est_layers": a.est_layers, "out_dir": a.out_dir},
        default_timeout=300.0,
    ))

    # -------------------------------------------------------------- MUSIC
    p_music = top.add_parser("music", help="Generate full stereo music tracks + Song Plan JSON")
    music_sub = p_music.add_subparsers(dest="verb", required=True)

    sp_mg = music_sub.add_parser("generate", help="Generate stereo .mp3/.wav track + Song Plan JSON")
    _add_common_network_flags(sp_mg, default_timeout=300.0)
    sp_mg.add_argument("--prompt", required=True)
    sp_mg.add_argument("--out", required=True, help="output .mp3, .wav, or .ogg path")
    sp_mg.add_argument("--format", choices=tuple(MUSIC_FORMATS), default=None, help="mp3|wav|ogg (inferred from --out if omitted)")
    sp_mg.add_argument("--instrumental", action="store_true", help="request instrumental-only track with no vocals")
    sp_mg.add_argument("--ref-audio", default=None, help="optional reference audio file for Lyria 4 conditioning")
    sp_mg.add_argument("--ref-image", default=None, help="optional reference image for visual soundtrack conditioning")
    sp_mg.add_argument("--prev", default=None, help="previous_interaction_id for stateful multi-turn track edits")
    sp_mg.add_argument("--temperature", type=float, default=None)
    sp_mg.add_argument("--no-store", action="store_true", help="do not persist server-side interaction state (disables follow-up --prev edits)")
    sp_mg.add_argument("--song-plan-out", default=None, help="explicit path for Song Plan JSON (default: <stem>.song_plan.json)")
    sp_mg.set_defaults(func=lambda a: _run_media_command(
        "music", "generate", a,
        {
            "prompt": a.prompt,
            "out": a.out,
            "format": a.format,
            "instrumental": a.instrumental,
            "ref_audio": a.ref_audio,
            "ref_image": a.ref_image,
            "prev": a.prev,
            "temperature": a.temperature,
            "no_store": a.no_store,
            "song_plan_out": a.song_plan_out,
        },
        default_timeout=300.0,
    ))

    # -------------------------------------------------------------- VIDEO
    p_vid = top.add_parser("video", help="Generate or extend MP4 video clips with async operation polling")
    vid_sub = p_vid.add_subparsers(dest="verb", required=True)

    sp_vg = vid_sub.add_parser("generate", help="Generate an MP4 clip (default: gemini-omni-1.2-flash, 3-15s, 360p-4K)")
    _add_common_network_flags(sp_vg, default_timeout=300.0)
    sp_vg.add_argument("--prompt", required=True)
    sp_vg.add_argument("--image", default=None, help="optional first-frame image")
    sp_vg.add_argument("--last-frame", default=None, help="optional last-frame image")
    sp_vg.add_argument("--ref", action="append", default=[], help="reference images/videos (up to 6 on gemini-omni-1.2-flash; up to 3 on Veo)")
    sp_vg.add_argument("--negative-prompt", default=None)
    sp_vg.add_argument("--aspect", choices=VIDEO_ASPECTS, default="16:9")
    sp_vg.add_argument("--resolution", choices=VIDEO_RESOLUTIONS, default="720p")
    sp_vg.add_argument("--duration", type=int, default=None, help="clip length in seconds (3-15s on gemini-omni-1.2-flash [default 5]; 4|6|8 on Veo)")
    sp_vg.add_argument("--sample-count", type=int, default=1)
    sp_vg.add_argument("--poll-interval", type=float, default=10.0, help="seconds between async polls")
    sp_vg.add_argument("--max-wait", type=float, default=600.0, help="maximum total wait seconds before clean timeout")
    sp_vg.add_argument("--out", required=True, help="output .mp4 path")
    sp_vg.set_defaults(func=lambda a: _run_media_command(
        "video", "generate", a,
        {
            "prompt": a.prompt,
            "image": a.image,
            "last_frame": a.last_frame,
            "ref": a.ref,
            "negative_prompt": a.negative_prompt,
            "aspect": a.aspect,
            "resolution": a.resolution,
            "duration": a.duration,
            "sample_count": a.sample_count,
            "poll_interval": a.poll_interval,
            "max_wait": a.max_wait,
            "out": a.out,
        },
        default_timeout=300.0,
    ))

    sp_ve = vid_sub.add_parser("extend", help="Extend or conversationally edit a previously generated video")
    _add_common_network_flags(sp_ve, default_timeout=300.0)
    sp_ve.add_argument("--prompt", required=True)
    sp_ve.add_argument("--prev", default=None, help="previous_interaction_id from a prior gemini-omni-1.2-flash run")
    sp_ve.add_argument("--video-uri", default=None, help="server-side Veo video URI (for enterprise Veo models)")
    sp_ve.add_argument("--from-meta", default=None, help="prior .meta.json (auto-reads interaction_id or video_uri, aspect, resolution)")
    sp_ve.add_argument("--aspect", choices=VIDEO_ASPECTS, default=None)
    sp_ve.add_argument("--resolution", choices=VIDEO_RESOLUTIONS, default=None)
    sp_ve.add_argument("--duration", type=int, default=None, help="extension duration in seconds")
    sp_ve.add_argument("--poll-interval", type=float, default=10.0)
    sp_ve.add_argument("--max-wait", type=float, default=600.0)
    sp_ve.add_argument("--out", required=True, help="output .mp4 path")
    sp_ve.set_defaults(func=lambda a: _run_media_command(
        "video", "extend", a,
        {
            "prompt": a.prompt,
            "prev": a.prev,
            "video_uri": a.video_uri,
            "from_meta": a.from_meta,
            "aspect": a.aspect,
            "resolution": a.resolution,
            "duration": a.duration,
            "poll_interval": a.poll_interval,
            "max_wait": a.max_wait,
            "out": a.out,
        },
        default_timeout=300.0,
    ))

    # -------------------------------------------------------------- JUDGE
    p_judge = top.add_parser("judge", help="Score or compare media assets with calibrated zero-output-token Decisions API")
    judge_sub = p_judge.add_subparsers(dest="verb", required=True)

    sp_js = judge_sub.add_parser("score", help="Score one or more media files against atomic questions or rubrics")
    _add_common_network_flags(sp_js, default_timeout=60.0)
    sp_js.add_argument("inputs", nargs="*", help="media file paths (image/audio/video/pdf/text)")
    sp_js.add_argument("--text", default=None, help="optional inline text input to evaluate")
    sp_js.add_argument("--questions-file", default=None, help="JSON file defining Decisions API questions map")
    sp_js.add_argument("--question", action="append", default=[], help="atomic yes/no (noul) check (repeatable)")
    sp_js.add_argument("--rubric", action="append", default=[], help="ordered rubric level from worst to best (repeatable, 2+)")
    sp_js.add_argument("--choice", action="append", default=[], help="choice option as 'key:description' (repeatable, 2+)")
    sp_js.add_argument("--criteria", default=None, help="instruction text for --rubric or --choice")
    sp_js.add_argument("--instruction", default=None, help="shared instruction accompanying each input")
    sp_js.add_argument("--resolution", choices=JUDGE_RESOLUTIONS, default="high")
    sp_js.add_argument("--out", default=None, help="optional JSON report path")
    sp_js.set_defaults(func=lambda a: _run_media_command(
        "judge", "score", a,
        {
            "inputs": a.inputs,
            "text": a.text,
            "questions_file": a.questions_file,
            "question": a.question,
            "rubric": a.rubric,
            "choice": a.choice,
            "criteria": a.criteria,
            "instruction": a.instruction,
            "resolution": a.resolution,
            "out": a.out,
        },
        default_timeout=60.0,
    ))

    sp_jc = judge_sub.add_parser("compare", help="Compare 2+ media candidates and pick a calibrated winner")
    _add_common_network_flags(sp_jc, default_timeout=60.0)
    sp_jc.add_argument("candidates", nargs="+", help="2 or more candidate media file paths")
    sp_jc.add_argument("--criteria", required=True, help="evaluation criteria to compare candidates on")
    sp_jc.add_argument("--mode", choices=("joint", "rubric"), default="joint", help="joint (single multi-image choice) or rubric (independent 0-4 scores)")
    sp_jc.add_argument("--resolution", choices=JUDGE_RESOLUTIONS, default="high")
    sp_jc.add_argument("--out", default=None, help="optional JSON report path")
    sp_jc.set_defaults(func=lambda a: _run_media_command(
        "judge", "compare", a,
        {
            "candidates": a.candidates,
            "criteria": a.criteria,
            "mode": a.mode,
            "resolution": a.resolution,
            "out": a.out,
        },
        default_timeout=60.0,
    ))

    sp_je = judge_sub.add_parser("eval", help="Evaluate 1..N candidates in parallel against a project-local rubric.json")
    _add_common_network_flags(sp_je, default_timeout=60.0)
    sp_je.add_argument("candidates", nargs="+", help="1 or more candidate file paths (images, docs, markdown, PDFs, code, audio, video)")
    sp_je.add_argument("--rubric-file", required=True, help="project-local rubric.json path (gates + weighted axes)")
    sp_je.add_argument("--resolution", choices=JUDGE_RESOLUTIONS, default="high")
    sp_je.add_argument("--workers", type=int, default=6, help="parallel HTTP workers (default 6)")
    sp_je.add_argument("--out", default=None, help="optional JSON report path")
    sp_je.set_defaults(func=lambda a: _run_media_command(
        "judge", "eval", a,
        {
            "candidates": a.candidates,
            "rubric_file": a.rubric_file,
            "resolution": a.resolution,
            "workers": a.workers,
            "out": a.out,
        },
        default_timeout=60.0,
    ))

    sp_jr = judge_sub.add_parser("rank", help="2-stage funnel (rubric triage + position-debiased pairwise tournament) for ranking 2..50+ candidates")
    _add_common_network_flags(sp_jr, default_timeout=60.0)
    sp_jr.add_argument("candidates", nargs="+", help="2 or more candidate file paths")
    sp_jr.add_argument("--rubric-file", required=True, help="project-local rubric.json path")
    sp_jr.add_argument("--stage1-top", type=int, default=8, help="Stage 1 top passing candidates advancing to pairwise tournament (default 8)")
    sp_jr.add_argument("--wildcards", type=int, default=1, help="extra high-variance/single-axis champion slots to prevent safe-average collapse (default 1)")
    sp_jr.add_argument("--top", type=int, default=4, help="finalists to surface for decision-board review (default 4)")
    sp_jr.add_argument("--no-pairwise", action="store_true", help="skip Stage 2 pairwise tournament and rank by Stage 1 rubric score only")
    sp_jr.add_argument("--criteria", default=None, help="override rubric compare_criteria for Stage 2 pairwise matches")
    sp_jr.add_argument("--resolution", choices=JUDGE_RESOLUTIONS, default="high")
    sp_jr.add_argument("--workers", type=int, default=6, help="parallel HTTP workers (default 6)")
    sp_jr.add_argument("--out", default=None, help="optional JSON report path")
    sp_jr.set_defaults(func=lambda a: _run_media_command(
        "judge", "rank", a,
        {
            "candidates": a.candidates,
            "rubric_file": a.rubric_file,
            "stage1_top": a.stage1_top,
            "wildcards": a.wildcards,
            "top": a.top,
            "no_pairwise": a.no_pairwise,
            "criteria": a.criteria,
            "resolution": a.resolution,
            "workers": a.workers,
            "out": a.out,
        },
        default_timeout=60.0,
    ))

    return ap


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except MediaError as err:
        print(f"agent-media: {err}", file=sys.stderr)
        return err.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
