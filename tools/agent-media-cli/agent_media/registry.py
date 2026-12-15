"""Radical Model Transparency Registry.

Every registered model carries:
  - exact model ID (never hidden behind an alias)
  - provider name
  - supported capabilities & verbs
  - exact REST endpoint(s)
  - hard constraints (max refs, aspect ratios, resolution tiers, durations, etc.)
  - pricing metadata
  - bundled Markdown doc path inside tools/agent-media-cli/docs/
  - official upstream docs URL
  - last_verified date
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from .errors import MediaUsageError

CLI_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = CLI_ROOT / "docs"
LAST_VERIFIED_DATE = "2026-12-15"


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    display_name: str
    provider: str
    capabilities: tuple[str, ...]
    verbs: tuple[str, ...]
    is_default_for: tuple[str, ...]
    endpoints: dict[str, str]
    constraints: dict
    pricing: dict
    doc_file: str
    official_docs_url: str
    last_verified: str = LAST_VERIFIED_DATE
    aliases: tuple[str, ...] = field(default_factory=tuple)
    notes: str = ""

    @property
    def doc_path(self) -> Path:
        return DOCS_DIR / self.doc_file

    def to_dict(self) -> dict:
        d = asdict(self)
        d["doc_path"] = str(self.doc_path)
        d["doc_exists"] = self.doc_path.is_file()
        return d


MODEL_REGISTRY: tuple[ModelSpec, ...] = (
    # ------------------------------------------------------------------ Image
    ModelSpec(
        model_id="gemini-nano-banana-3",
        display_name="Google Nano Banana 3",
        provider="google",
        capabilities=("image",),
        verbs=("generate", "edit", "cutout", "decompose", "mask-edit", "upscale", "svg-layout"),
        is_default_for=("image",),
        endpoints={
            "interactions": "https://generativelanguage.googleapis.com/v1beta/interactions",
            "generateContent": "https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-3:generateContent",
        },
        constraints={
            "api_version": "v1beta",
            "api_revision": "2026-05-20",
            "max_ref_images": 14,
            "aspect_ratios": [
                "1:1", "4:5", "3:4", "2:3", "9:16", "5:4", "4:3", "3:2",
                "16:9", "21:9", "1:4", "4:1", "1:8", "8:1",
            ],
            "generation_sizes": ["1K", "2K", "4K"],
            "upscale_sizes": ["2K", "4K", "8K"],
            "upscale_8k_min_source_long_side_px": 2048,
            "decompose_layers_range": [3, 6],
            "thinking_levels": ["minimal", "low", "medium", "high"],
            "grounding_modes": ["web", "image", "both"],
            "min_timeout_s": 300,
        },
        pricing={
            "currency": "USD",
            "per_image_output": {"1K": 0.0336, "2K": 0.0504, "4K": 0.1130, "8K": 0.3402},
            "input_per_1m_tokens": 1.50,
            "batch_discount_pct": 50,
            "notes": "Each decomposed/SVG raster layer bills as one output image; no free API tier.",
        },
        doc_file="nano-banana-3.md",
        official_docs_url="https://ai.google.dev/gemini-api/docs/image-generation",
        aliases=("nano-banana-3", "nano-banana", "nb3"),
        notes="Default image engine: RGBA cutouts, 3-6 registered layers, layered SVG, hard binary-mask edit, 8K upscale, visual perception.",
    ),
    ModelSpec(
        model_id="gemini-nano-banana-2.1",
        display_name="Google Nano Banana 2.1",
        provider="google",
        capabilities=("image",),
        verbs=("generate", "edit"),
        is_default_for=(),
        endpoints={
            "interactions": "https://generativelanguage.googleapis.com/v1beta/interactions",
        },
        constraints={
            "api_version": "v1beta",
            "max_ref_images": 14,
            "generation_sizes": ["1K", "2K", "4K"],
            "min_timeout_s": 300,
        },
        pricing={
            "currency": "USD",
            "per_image_output": {"1K": 0.0336, "2K": 0.0504, "4K": 0.1130},
            "input_per_1m_tokens": 1.50,
            "notes": "Baseline 1K-4K model; useful only for A/B testing pure abstract stylization.",
        },
        doc_file="nano-banana-3.md",
        official_docs_url="https://ai.google.dev/gemini-api/docs/image-generation",
        aliases=("nano-banana-2.1", "nb2.1"),
        notes="Optional secondary image model; lacks v3 layer decomposition, SVG layering, and 8K upscale.",
    ),
    # ------------------------------------------------------------------ Music
    ModelSpec(
        model_id="lyria-4",
        display_name="Google Lyria 4",
        provider="google",
        capabilities=("music",),
        verbs=("generate",),
        is_default_for=("music",),
        endpoints={
            "interactions": "https://generativelanguage.googleapis.com/v1beta/interactions",
        },
        constraints={
            "api_version": "v1beta",
            "output_formats": ["mp3", "wav"],
            "output_mime_types": ["audio/mpeg", "audio/wav"],
            "supports_song_plan": True,
            "supports_multi_turn_prev_id": True,
            "supports_audio_conditioning": True,
            "supports_image_conditioning": True,
            "min_timeout_s": 300,
        },
        pricing={
            "currency": "USD",
            "per_song_est": 0.10,
            "notes": "Estimated paid-tier per-song generation rate (~$0.08-$0.10/song); includes SynthID + C2PA metadata.",
        },
        doc_file="lyria-4.md",
        official_docs_url="https://ai.google.dev/gemini-api/docs/music-generation",
        aliases=("lyria", "lyria4"),
        notes="Default music model: full-length stereo MP3/WAV + timestamped Song Plan JSON + multi-turn edits.",
    ),
    ModelSpec(
        model_id="lyria-3.5",
        display_name="Google Lyria 3.5",
        provider="google",
        capabilities=("music",),
        verbs=("generate",),
        is_default_for=(),
        endpoints={
            "interactions": "https://generativelanguage.googleapis.com/v1beta/interactions",
        },
        constraints={
            "api_version": "v1beta",
            "output_formats": ["mp3", "wav"],
            "output_mime_types": ["audio/mpeg", "audio/wav"],
            "supports_song_plan": True,
            "supports_image_conditioning": True,
            "min_timeout_s": 300,
        },
        pricing={
            "currency": "USD",
            "per_song_est": 0.08,
            "notes": "Estimated paid-tier per-song generation rate (~$0.08/song).",
        },
        doc_file="lyria-4.md",
        official_docs_url="https://ai.google.dev/gemini-api/docs/music-generation",
        aliases=("lyria3.5",),
        notes="Previous-generation full-song Lyria model on v1beta/interactions.",
    ),
    ModelSpec(
        model_id="lyria-3-clip-preview",
        display_name="Google Lyria 3 Clip Preview",
        provider="google",
        capabilities=("music",),
        verbs=("generate",),
        is_default_for=(),
        endpoints={
            "interactions": "https://generativelanguage.googleapis.com/v1beta/interactions",
        },
        constraints={
            "api_version": "v1beta",
            "clip_duration_s": 30,
            "output_formats": ["mp3", "wav"],
            "output_mime_types": ["audio/mpeg", "audio/wav"],
            "min_timeout_s": 180,
        },
        pricing={
            "currency": "USD",
            "per_song_est": 0.04,
            "notes": "Estimated 30-second clip generation rate.",
        },
        doc_file="lyria-4.md",
        official_docs_url="https://ai.google.dev/gemini-api/docs/music-generation",
        aliases=("lyria-clip",),
        notes="Short 30-second musical clip / loop preview model.",
    ),
    # ------------------------------------------------------------------ Video
    ModelSpec(
        model_id="veo-3.1-generate-preview",
        display_name="Google Veo 3.1 (Standard Preview)",
        provider="google",
        capabilities=("video",),
        verbs=("generate", "extend"),
        is_default_for=("video",),
        endpoints={
            "predictLongRunning": "https://generativelanguage.googleapis.com/v1beta/models/veo-3.1-generate-preview:predictLongRunning",
            "pollOperation": "https://generativelanguage.googleapis.com/v1beta/{operation_name}",
        },
        constraints={
            "api_version": "v1beta",
            "aspect_ratios": ["16:9", "9:16"],
            "resolutions": ["720p", "1080p", "4k"],
            "durations_s": [4, 6, 8],
            "max_ref_images": 3,
            "max_sample_count": 2,
            "supports_first_last_frame": True,
            "supports_extend_veo_video_uri": True,
            "native_audio": True,
            "async_polling": True,
            "default_max_wait_s": 600,
        },
        pricing={
            "currency": "USD",
            "per_second_by_resolution": {"720p": 0.40, "1080p": 0.40, "4k": 0.60},
            "notes": "Billed per second of generated video (includes synchronized native audio).",
        },
        doc_file="veo-3.1.md",
        official_docs_url="https://ai.google.dev/gemini-api/docs/video",
        aliases=("veo-3.1", "veo", "veo3.1"),
        notes="Default video engine: text/image/reference-to-video + Veo video extension via predictLongRunning.",
    ),
    ModelSpec(
        model_id="veo-3.1-fast-generate-preview",
        display_name="Google Veo 3.1 Fast",
        provider="google",
        capabilities=("video",),
        verbs=("generate", "extend"),
        is_default_for=(),
        endpoints={
            "predictLongRunning": "https://generativelanguage.googleapis.com/v1beta/models/veo-3.1-fast-generate-preview:predictLongRunning",
            "pollOperation": "https://generativelanguage.googleapis.com/v1beta/{operation_name}",
        },
        constraints={
            "api_version": "v1beta",
            "aspect_ratios": ["16:9", "9:16"],
            "resolutions": ["720p", "1080p", "4k"],
            "durations_s": [4, 6, 8],
            "max_ref_images": 3,
            "max_sample_count": 2,
            "native_audio": True,
            "async_polling": True,
            "default_max_wait_s": 600,
        },
        pricing={
            "currency": "USD",
            "per_second_by_resolution": {"720p": 0.15, "1080p": 0.15, "4k": 0.35},
            "notes": "Faster, lower-cost Veo 3.1 tier for iteration and drafts.",
        },
        doc_file="veo-3.1.md",
        official_docs_url="https://ai.google.dev/gemini-api/docs/video",
        aliases=("veo-3.1-fast", "veo-fast"),
        notes="Speed/cost-optimized Veo 3.1 preview model.",
    ),
    ModelSpec(
        model_id="veo-3.1-lite-generate-preview",
        display_name="Google Veo 3.1 Lite",
        provider="google",
        capabilities=("video",),
        verbs=("generate",),
        is_default_for=(),
        endpoints={
            "predictLongRunning": "https://generativelanguage.googleapis.com/v1beta/models/veo-3.1-lite-generate-preview:predictLongRunning",
            "pollOperation": "https://generativelanguage.googleapis.com/v1beta/{operation_name}",
        },
        constraints={
            "api_version": "v1beta",
            "aspect_ratios": ["16:9", "9:16"],
            "resolutions": ["720p", "1080p"],
            "durations_s": [4, 6, 8],
            "max_sample_count": 2,
            "async_polling": True,
            "default_max_wait_s": 600,
        },
        pricing={
            "currency": "USD",
            "per_second_by_resolution": {"720p": 0.05, "1080p": 0.08},
            "notes": "Lowest-cost Veo 3.1 drafting tier (~$0.05-$0.08/sec).",
        },
        doc_file="veo-3.1.md",
        official_docs_url="https://ai.google.dev/gemini-api/docs/video",
        aliases=("veo-3.1-lite", "veo-lite"),
        notes="Budget-friendly Veo 3.1 drafting model.",
    ),
    # ------------------------------------------------------------------ Judge
    ModelSpec(
        model_id="gemini-decision-1",
        display_name="Google Gemini Decision 1",
        provider="google",
        capabilities=("judge",),
        verbs=("score", "compare"),
        is_default_for=("judge",),
        endpoints={
            "decisions": "https://generativelanguage.googleapis.com/v1beta/decisions",
        },
        constraints={
            "api_version": "v1beta",
            "question_types": ["noul", "choice", "score"],
            "max_questions_per_call": 1000,
            "choice_options_range": [2, 255],
            "score_levels_range": [2, 255],
            "image_resolutions": ["low", "medium", "high", "ultra_high"],
            "output_tokens": 0,
            "min_timeout_s": 30,
        },
        pricing={
            "currency": "USD",
            "input_per_1m_tokens": 0.10,
            "output_per_1m_tokens": 0.00,
            "notes": "Single forward pass with 0 output tokens (~$0.0002/image call). Best with atomic perception questions.",
        },
        doc_file="gemini-decisions.md",
        official_docs_url="https://ai.google.dev/gemini-api/docs/decisions",
        aliases=("decisions", "decision-1", "gemini-decisions"),
        notes="Default judge engine: calibrated probabilities & confidence scores with zero output tokens.",
    ),
    ModelSpec(
        model_id="gemini-decision-2",
        display_name="Google Gemini Decision 2",
        provider="google",
        capabilities=("judge",),
        verbs=("score", "compare"),
        is_default_for=(),
        endpoints={
            "decisions": "https://generativelanguage.googleapis.com/v1beta/decisions",
        },
        constraints={
            "api_version": "v1beta",
            "question_types": ["noul", "choice", "score"],
            "max_questions_per_call": 1000,
            "image_resolutions": ["low", "medium", "high", "ultra_high"],
            "output_tokens": 0,
            "min_timeout_s": 30,
        },
        pricing={
            "currency": "USD",
            "input_per_1m_tokens": 0.10,
            "output_per_1m_tokens": 0.00,
            "notes": "Next-generation Decisions API model on /v1beta/decisions.",
        },
        doc_file="gemini-decisions.md",
        official_docs_url="https://ai.google.dev/gemini-api/docs/decisions",
        aliases=("decision-2",),
        notes="Optional newer Decisions model when explicitly requested via --model gemini-decision-2.",
    ),
)


def list_models(*, provider: str | None = None, capability: str | None = None) -> list[ModelSpec]:
    items = list(MODEL_REGISTRY)
    if provider:
        p = provider.strip().lower()
        items = [m for m in items if m.provider == p]
    if capability:
        c = capability.strip().lower()
        items = [m for m in items if c in m.capabilities]
    return items


def find_model(identifier: str) -> ModelSpec | None:
    needle = identifier.strip().lower()
    for m in MODEL_REGISTRY:
        if m.model_id.lower() == needle:
            return m
    for m in MODEL_REGISTRY:
        if needle in (a.lower() for a in m.aliases):
            return m
    return None


def default_model_for(capability: str, *, provider: str | None = None) -> ModelSpec:
    cap = capability.strip().lower()
    prov = provider.strip().lower() if provider else None
    for m in MODEL_REGISTRY:
        if cap in m.is_default_for and (prov is None or m.provider == prov):
            return m
    for m in MODEL_REGISTRY:
        if cap in m.capabilities and (prov is None or m.provider == prov):
            return m
    raise MediaUsageError(
        f"no registered model supports capability '{capability}'"
        + (f" for provider '{provider}'" if provider else "")
    )


def resolve_model_spec(
    capability: str,
    *,
    provider: str | None = None,
    model: str | None = None,
) -> ModelSpec:
    """Resolve an exact ModelSpec, or synthesize a transparent custom spec for an explicit unknown model ID."""
    cap = capability.strip().lower()
    if model:
        found = find_model(model)
        if found:
            if provider and found.provider != provider.strip().lower():
                raise MediaUsageError(
                    f"model '{found.model_id}' belongs to provider '{found.provider}', "
                    f"not '--provider {provider}'"
                )
            if cap not in found.capabilities:
                raise MediaUsageError(
                    f"model '{found.model_id}' supports {list(found.capabilities)}, not '{capability}'"
                )
            return found
        # Allow callers to pass a brand-new upstream exact model ID without blocking them
        base = default_model_for(cap, provider=provider)
        prov = (provider or base.provider).strip().lower()
        custom_endpoints = {
            k: v.replace(base.model_id, model) for k, v in base.endpoints.items()
        }
        return ModelSpec(
            model_id=model,
            display_name=f"{prov}:{model} (unregistered explicit ID)",
            provider=prov,
            capabilities=(cap,),
            verbs=base.verbs,
            is_default_for=(),
            endpoints=custom_endpoints,
            constraints=base.constraints,
            pricing=base.pricing,
            doc_file=base.doc_file,
            official_docs_url=base.official_docs_url,
            last_verified=base.last_verified,
            notes="Explicitly supplied model ID not yet in static registry; using capability defaults for costing/docs.",
        )
    return default_model_for(cap, provider=provider)


def resolve_doc_target(target: str) -> ModelSpec:
    """Resolve `agent-media docs <model-or-capability>` to its ModelSpec."""
    key = target.strip().lower()
    if key in ("image", "music", "video", "judge"):
        return default_model_for(key)
    found = find_model(key)
    if found:
        return found
    known_caps = ["image", "music", "video", "judge"]
    known_models = [m.model_id for m in MODEL_REGISTRY]
    raise MediaUsageError(
        f"unknown doc target '{target}'. Pass a capability ({', '.join(known_caps)}) "
        f"or model ID ({', '.join(known_models)})."
    )
