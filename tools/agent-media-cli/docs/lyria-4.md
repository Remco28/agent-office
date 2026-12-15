# Google Lyria 4 & Lyria 3.5 (`lyria-4`, `lyria-3.5`) — Agent Reference

> **Status:** Verified **2026-12-15** against Google Gemini `v1beta` Interactions API documentation.  
> **CLI Capability:** `agent-media music generate`  
> **Primary Official Portal:** `https://ai.google.dev/gemini-api/docs/music-generation`  
> **API Endpoint (`v1beta`):** `POST https://generativelanguage.googleapis.com/v1beta/interactions`

---

## 0. Quick `agent-media` CLI Examples

Always run `--dry-run` first to verify model resolution, payload shape, estimated cost, and remaining monthly budget:

```bash
# Generate full stereo MP3 + Song Plan JSON with Lyria 4 (default)
agent-media music generate \
  --prompt "Upbeat 118 BPM indie-synth track with warm analog bass, crisp rimshots, hopeful female lead vocals, verse-chorus-bridge structure" \
  --out track.mp3 --dry-run

# Generate studio-grade uncompressed 48 kHz WAV + instrumental-only cue
agent-media music generate \
  --prompt "Cinematic solo cello and sparse felt piano underscore for a quiet autumn documentary, 74 BPM, D minor" \
  --instrumental --out score.wav

# Multi-turn refinement preserving Song Plan & vocal timbre via previous_interaction_id
agent-media music generate \
  --prev "<INTERACTION_ID>" \
  --prompt "Keep the exact chorus melody and tempo, but replace the synth lead in Verse 2 with muted electric guitar." \
  --out track_v2.wav

# Audio or image conditioning (visual soundtrack or stem reference)
agent-media music generate --ref-image moodboard.png --prompt "Ambient electronic score matching this nocturnal neon rain scene" --out soundtrack.mp3
agent-media music generate --ref-audio motif.wav --prompt "Expand this piano motif into a full orchestral climax" --out expanded.wav

# Target Lyria 3.5 or 30-second clip preview explicitly
agent-media music generate --model lyria-3.5 --prompt "Warm acoustic folk ballad" --out folk.mp3
agent-media music generate --model lyria-3-clip-preview --prompt "30s looping lo-fi study beat" --out loop.mp3
```

---

## 1. Models & Capabilities

| Model | Exact Model ID | Typical Output | Estimated Cost | Strengths & When to Use |
|---|---|---|---|---|
| **Lyria 4** *(Default)* | `lyria-4` | Full-length stereo `.mp3` (192 kbps) or `.wav` (48 kHz) + structured **Song Plan JSON** | `~$0.10 / song` | Default music engine: plans song sections/BPM/instrumentation/lyrics before rendering audio; supports multi-turn `previous_interaction_id` edits, stem/section rewrites, and audio/image conditioning. |
| **Lyria 3.5** | `lyria-3.5` | Full-length stereo `.mp3` or `.wav` + Song Plan | `~$0.08 / song` | Previous-gen full-song generator; good fallback or A/B comparison. |
| **Lyria 3 Clip Preview** | `lyria-3-clip-preview` | 30-second clip / loop | `~$0.04 / clip` | Fast short previews, stingers, and looping background beds. |

All generated tracks carry an imperceptible **SynthID** audio watermark and **C2PA Content Credentials**.

---

## 2. REST API Contract (`v1beta/interactions`)

```json
POST https://generativelanguage.googleapis.com/v1beta/interactions
Headers:
  x-goog-api-key: $GEMINI_API_KEY
  Content-Type: application/json

{
  "model": "lyria-4",
  "input": "An energetic indie-pop anthem with synth-wave basslines and driving drums.",
  "response_format": {
    "type": "audio",
    "mime_type": "audio/wav"
  },
  "store": false
}
```

- **Multimodal inputs:** When `--ref-audio` or `--ref-image` is provided, `input` becomes an array of inline media parts (`{"type": "audio"|"image", "mime_type": ..., "data": "<base64>"}`) followed by `{"type": "text", "text": "..."}`.
- **Response parsing:** The Interactions API returns base64-encoded audio in `outputs[]` or `steps[].content[]` alongside structured Song Plan data (`song_plan` object or structured text/lyrics). `agent-media music generate` automatically writes:
  1. The stereo audio file (`--out <path.mp3|path.wav>`).
  2. The Song Plan sidecar (`<out>.song_plan.json`, or `--song-plan-out <path>`).
  3. The full transparency metadata sidecar (`<out>.meta.json`), including `interaction_id` for follow-up `--prev` edits.

---

## 3. Prompting Best Practices for Lyria 4

1. **Specify musical architecture explicitly:** Include **genre/subgenre**, **tempo (BPM)**, **key/mood**, **lead & rhythm instrumentation**, **vocal style** (or `--instrumental`), and **arrangement arc** (e.g., *"sparse piano intro -> pulsing bass verse -> soaring layered chorus -> stripped acoustic outro"*).
2. **Quote exact lyrics when you want specific lines:** Separate sections with `[Verse 1]`, `[Chorus]`, `[Bridge]` markers inside the prompt.
3. **Use WAV (`--out *.wav`) for downstream mixing/editing**, and MP3 (`--out *.mp3`) for lightweight playback or sharing.
4. **Iterate with `--prev <interaction_id>`** rather than regenerating from scratch when the groove or vocal timbre is right and only one section/instrument needs adjustment.
5. **Client timeout:** Keep timeout `>= 300s` (full-song synthesis is compute-heavy).

---

## 4. Pricing & Guardrails

- **No free tier** for high-fidelity full-song generation; non-2xx responses are not billed.
- Estimated paid-tier rates are tracked in `~/.local/share/agent-media/ledger.jsonl` against the monthly soft budget cap (default `$40.00/mo`).
- Smoke-test one clip/song with your paid `GEMINI_API_KEY` before running batch music pipelines, as `v1beta` Interactions fields evolve rapidly.
