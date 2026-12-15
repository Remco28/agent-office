---
name: agent-media
description: Generate, edit, cutout, decompose, mask-edit, upscale, vectorize images, compose stereo music with Song Plans, generate or extend video clips, and run calibrated visual QA judgments via the shared `agent-media` CLI. Use whenever a task across any project needs programmatic media generation (Nano Banana 3, Lyria 4/3.5, Gemini Omni 1.2 Flash video) or fast zero-output-token media judging (Gemini Decisions API). Always inspect `agent-media models`, read `agent-media docs <model>`, and run `--dry-run` first.
---

# `agent-media` — Shared Media CLI

Use `agent-media` (`~/.local/bin/agent-media`, living in `tools/agent-media-cli/` inside `agent-office`) whenever a task needs programmatic image, music, video, or media-judging API calls across any repository.

## Required 3-Step Routine Before Spending Credits

1. **Discover exact models & limits first:**
   ```bash
   agent-media models --json
   ```
   Never guess a model ID, resolution tier, duration, or reference limit.
2. **Read the bundled model doc before writing prompts:**
   ```bash
   agent-media docs image        # gemini-nano-banana-3
   agent-media docs music        # lyria-4 / lyria-3.5
   agent-media docs video        # gemini-omni-1.2-flash (default) / veo-3.1-generate-001 (Vertex GA)
   agent-media docs judge        # gemini-decision-2 (default) / gemini-decision-1
   ```
   You can pass either a capability (`image`, `music`, `video`, `judge`) or an exact model ID.
3. **Always `--dry-run` first (zero network, no API key needed):**
   Every network command supports `--dry-run`, which prints the exact resolved `provider`, exact `model` ID, `endpoint`, `doc_path`, redacted payload, estimated USD cost, and remaining monthly budget without making any network call.

## Capabilities & Common Commands

- **Image (`gemini-nano-banana-3` default):**
  - `agent-media image generate --prompt "..." --aspect 16:9 --size 1K --out draft.png --dry-run`
  - `agent-media image edit --image draft.png --prompt "..." --size 2K --out edited.png` (or `--prev <interaction_id>`)
  - `agent-media image cutout --prompt "..." --size 2K --clean-rgba --out icon.png` (lossless PNG only)
  - `agent-media image decompose --image scene.png --layers 4 --size 1K --out-dir ./layers/` (3–6 registered layers; never sets transparent background on Layer 0)
  - `agent-media image mask-edit --base scene.png --mask mask.png --prompt "..." --out masked.png` (lossless binary PNG mask, byte-exact outside mask)
  - `agent-media image upscale --image hero_1k.png --to 8K --out hero_8k.png` (auto-stages `1K -> 2K -> 8K`)
  - `agent-media image svg-layout --prompt "..." --aspect 3:4 --size 2K --out-dir ./poster/`
- **Music (`lyria-4` default, also `--model lyria-3.5` / `lyria-3-clip-preview`):**
  - `agent-media music generate --prompt "..." --out track.mp3 --dry-run` (48 kHz stereo `.mp3`/`.wav`/`.ogg`, 45s–5m, `<stem>.song_plan.json`, and `<stem>.meta.json`; `$0.10/request` flat on `lyria-4`)
  - Supports `--instrumental`, `--ref-audio` (stem/riff conditioning), and multi-turn `--prev <interaction_id>` for stem swaps, section inpainting, genre swaps, extensions, and lyric translation. (`--ref-image` requires `--model lyria-3.5`.)
- **Video (`gemini-omni-1.2-flash` default via `v1beta/interactions`; Vertex GA `veo-3.1-generate-001` also supported):**
  - `agent-media video generate --prompt "..." --aspect 16:9 --resolution 720p --duration 5 --out clip.mp4 --dry-run` (`3..15s`, `360p|720p|1080p|4K`, up to 6 `--ref` images/videos, native audio)
  - `agent-media video extend --from-meta clip.meta.json --prompt "..." --out clip_ext.mp4` (auto-reuses `interaction_id`, aspect, and resolution).
- **Judge (`gemini-decision-2` default, zero output tokens, up to 1,000 atomic questions per call):**
  - `agent-media judge eval candidates/* --rubric-file rubrics/site.json --out eval.json --dry-run`
  - `agent-media judge rank iterations/* --rubric-file rubrics/site.json --stage1-top 8 --wildcards 1 --top 4 --out ranking.json --dry-run`
  - `agent-media judge score a.png b.png --question "..." --rubric "Bad" --rubric "Good" --out qa.json --dry-run`
  - `agent-media judge compare a.png b.png --criteria "..." --mode joint --out verdict.json`
  - For conversational taste-to-rubric interviews, multi-variant ranking funnels, and `decision-board` handoffs, follow [`decision-judge`](../decision-judge/SKILL.md).
- **Budget & Ledger:**
  - `agent-media budget [--history 10] [--json]`
  - `agent-media budget --set-cap 40.00`

## Key Safety & Budget Discipline

- **Key lookup order:** `--api-key-file <path>` → `GEMINI_API_KEY` env → `~/.config/agent-media/keys.env` (must be `chmod 600`; world/group-readable files are refused). Never store keys inside any repository, and never echo keys to stdout/stderr or logs.
- **Monthly soft cap:** Defaults to `$40.00/mo` (matching Google AI Ultra API credits) tracked in `~/.local/share/agent-media/ledger.jsonl`. Calls exceeding the remaining cap fail with exit code `3` unless `--allow-over-budget` is explicitly passed.
- **Cost ladder:** Draft images at `1K` (`$0.0336`) before `2K`/`4K`/`8K` or multi-layer decomposition; draft videos on `gemini-omni-1.2-flash` at `360p`/`4s` (`~$0.09`) or `720p`/`4s` (`~$0.28`) before `1080p`/`4K`; use `agent-media judge` (`~$0.0002/image`, `0` output tokens, Free Tier eligible) with atomic perception questions for automated QA.
- **Interactive Antigravity note:** When running interactively inside Antigravity for quick ad-hoc image exploration, Antigravity's built-in `image-generator` uses subscription quota without spending API credits. Use `agent-media` for repeatable CLI pipelines, advanced modes (`decompose`, `mask-edit`, `svg-layout`, `upscale`), music, video, judging, and cross-harness work (Claude, Codex, scripts).
