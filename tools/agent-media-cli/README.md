# `agent-media` — Shared Provider-Agnostic Media CLI

`agent-media` is a zero-SDK Python CLI bundled inside `agent-office` (`tools/agent-media-cli/`) so every agent (Claude, Codex, Antigravity) across all projects gets unified, self-describing access to generative media & visual QA engines via a single `git pull` per machine.

## Capabilities (v1 — Google Provider Day 1)

| Capability | Verbs | Default Underlying Model | Endpoint |
|---|---|---|---|
| `image` | `generate`, `edit`, `cutout`, `decompose`, `mask-edit`, `upscale`, `svg-layout` | `gemini-nano-banana-3` | `v1beta/interactions` & `:generateContent` |
| `music` | `generate` | `lyria-4` (also `lyria-3.5`, `lyria-3-clip-preview`) | `v1beta/interactions` |
| `video` | `generate`, `extend` | `gemini-omni-1.2-flash` (plus legacy/Vertex `veo-3.1-generate-001`) | `v1beta/interactions` (or `:predictLongRunning`) |
| `judge` | `score`, `compare`, `eval`, `rank` | `gemini-decision-2` (also `gemini-decision-1`) | `v1beta/decisions` |

## Radical Model Transparency

Agents never call a black-box abstraction:
- `agent-media models [--json]` prints every exact model ID, constraints, pricing, bundled doc path, official upstream docs URL, and `last_verified` date.
- `agent-media docs <model-or-capability>` prints the bundled Markdown reference inside `tools/agent-media-cli/docs/`.
- Every `--dry-run`, live call, and `<out>.meta.json` sidecar reports the exact resolved `provider`, `model`, `endpoint`, `doc_path`, estimated USD cost, and remaining monthly budget.

## Install

```bash
./tools/agent-media-cli/install.sh
```

This symlinks `~/.local/bin/agent-media`, creates `~/.config/agent-media/` (`0700`) and `~/.local/share/agent-media/`, and registers `agent-media` in `office tools`.

## Key Safety & Monthly Budget

- Key lookup order: `--api-key-file <path>` → `GEMINI_API_KEY` env → `~/.config/agent-media/keys.env` (**must be `0600`**; group/other-readable files are refused).
- Keys are sent only in request headers (`x-goog-api-key`) and never printed, logged, or stored in repos or `.meta.json`.
- Spend is tracked in `~/.local/share/agent-media/ledger.jsonl` with a configurable monthly soft cap (default `$40.00/mo`, matching Google AI Ultra API credits; inspect with `agent-media budget`, adjust with `--set-cap`, override a single call with `--allow-over-budget`).
- Every network command supports `--dry-run` with zero network access and no API key required.

## Running Offline Tests

```bash
python3 -m unittest discover -s tools/agent-media-cli/tests -v
```

## Adding a New Provider Later (OpenAI, ElevenLabs, Local FLUX/Kokoro)

1. Implement a `MediaProvider` subclass in `agent_media/providers/<name>.py` following the two-phase `plan()` -> `execute()` contract in `providers/base.py`.
2. Register it in `agent_media/providers/__init__.py`.
3. Add its `ModelSpec` entries in `agent_media/registry.py` and its bundled Markdown reference in `docs/`.

Zero CLI verb changes required.
