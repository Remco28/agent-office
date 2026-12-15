# Google Lyria 4 & Lyria 3.5 (`lyria-4`, `lyria-3.5`) — Agent Reference

> **Status:** Verified **2026-12-15** against Google's live `v1beta/interactions` API (`models/lyria-4`, `models/lyria-3.5`, `models/lyria-3-pro-preview`, `models/lyria-3-clip-preview`).  
> **CLI Capability:** `agent-media music generate`  
> **Primary Official Portal:** `https://ai.google.dev/gemini-api/docs/music-generation`  
> **API Endpoint (`v1beta`):** `POST https://generativelanguage.googleapis.com/v1beta/interactions`

---

## 0. Quick `agent-media` CLI Examples

Always run `--dry-run` first to verify model resolution, payload shape, estimated cost, and remaining monthly budget:

```bash
# Generate full stereo MP3 (48 kHz studio quality, 45s-5m) + Song Plan JSON with Lyria 4 (default)
agent-media music generate \
  --prompt "3-minute 118 BPM indie-synth track with warm analog bass, crisp rimshots, hopeful female lead vocals, Intro-Verse-Chorus-Bridge-Outro structure" \
  --out track.mp3 --dry-run

# Generate studio-grade uncompressed WAV + instrumental-only cue
agent-media music generate \
  --prompt "Cinematic solo cello and sparse felt piano underscore for a quiet autumn documentary, 74 BPM, D minor" \
  --instrumental --out score.wav

# Multi-turn co-production edits via previous_interaction_id ($0.10 per edit turn)
# Supports: section inpainting, stem swaps, genre swaps, track extension (up to 5m), lyric translation
agent-media music generate \
  --prev "<INTERACTION_ID>" \
  --prompt "In the bridge section, swap the synth lead for muted electric guitar and translate the chorus lyrics to French while keeping the vocalist's timbre and cadence." \
  --out track_v2.wav

# Audio-led conditioning (pass a 5-20s instrumental stem/riff/drum loop to build an arrangement around it)
agent-media music generate --ref-audio riff.wav --prompt "Build a full atmospheric post-rock arrangement around this guitar motif" --out arranged.wav

# Visual soundtrack (image-to-music is supported on lyria-3.5; lyria-4 focuses on audio conditioning)
agent-media music generate --model lyria-3.5 --ref-image moodboard.png --prompt "Ambient electronic score matching this scene" --out soundtrack.mp3
```

---

## 1. What's New in Lyria 4 vs. Lyria 3.5

Google DeepMind positioned **Lyria 4** (`lyria-4`) as *"the Nano Banana for music generation"* — shifting from single-shot clip generation to iterative studio co-production:

1. **Timestamped Song Plans:** Before rendering audio, Lyria 4 creates a structured timestamped outline (Intro/Verse/Chorus/Bridge/Outro, BPM, key, instrumentation, styling, and lyrics) that persists across turns.
2. **Granular Multi-Turn Editing (`--prev <interaction_id>`):**
   - **Section Inpainting:** Rewrite lyrics or change a chord progression in one specific section without regenerating the rest of the track.
   - **Stem Editing:** Isolate, add, remove, or swap individual instruments while keeping vocals/melody intact.
   - **Genre Swaps:** Transform an acoustic ballad into an electronic club mix while preserving the original melody and vocal phrasing.
   - **Track Extension:** Extend compositions seamlessly up to **5 minutes** (tracks range from **45 seconds to 5 minutes**).
   - **Lyric Translation:** Translate vocals into Spanish, French, Italian, Portuguese, or Japanese while preserving cadence and timbre.
3. **Audio-Led Conditioning (`--ref-audio`):** Anchor a full arrangement around an uploaded instrumental stem (drum loop, guitar riff, synth line). *(Note: Image-to-music `--ref-image` was dropped in Lyria 4 on the Gemini API; use `--model lyria-3.5` if you need image conditioning.)*
4. **Studio Quality & Provenance:** **48 kHz stereo** audio with imperceptible **SynthID** audio watermarking and **C2PA** Content Credentials.

---

## 2. Models & Pricing

| Model | Exact Model ID | Typical Output | Paid-Tier Cost | When to Pick |
|---|---|---|---|---|
| **Lyria 4** *(Default)* | `lyria-4` | 48 kHz stereo `.mp3`/`.wav` (45s–5m) + Song Plan JSON | **`$0.10 / request`** (generation or edit turn) | Default for all new songs, multi-turn stem/section edits, extensions, translations, and audio-stem conditioning. |
| **Lyria 3.5** | `lyria-3.5` | Stereo `.mp3`/`.wav` + Song Plan | `~$0.08 / song` | Image-to-music (`--ref-image`) or fallback A/B comparison. |
| **Lyria 3 Clip Preview** | `lyria-3-clip-preview` | 30-second clip / loop | `~$0.04 / clip` | Short 30-second musical loops and stingers. |

> **Billing note:** There is **no free API tier** for `lyria-4` (`limit: 0` on Free Tier). A paid billing tier / claimed AI Studio credits is required. Non-2xx responses are not billed.

---

## 3. Verified REST API Contract (`v1beta/interactions`)

Empirically verified against live `https://generativelanguage.googleapis.com/v1beta/interactions`:
- Supported `response_format.mime_type` values: **`audio/mp3`**, **`audio/wav`**, **`audio/ogg_opus`**, `audio/l16`, `audio/alaw`, `audio/mulaw`.
- **Critical trap:** Sending `"audio/mpeg"` throws `HTTP 400 invalid_request` — always use **`"audio/mp3"`** (handled automatically by `agent-media music generate`).

```json
POST https://generativelanguage.googleapis.com/v1beta/interactions
Headers:
  x-goog-api-key: $GEMINI_API_KEY
  Content-Type: application/json

{
  "model": "lyria-4",
  "input": "A 2-minute upbeat indie-synth track at 118 BPM with warm analog bass and driving drums.",
  "response_format": {
    "type": "audio",
    "mime_type": "audio/mp3"
  },
  "store": false
}
```

`agent-media music generate` writes:
1. Stereo audio (`--out <path.mp3|path.wav|path.ogg>`).
2. Song Plan sidecar (`<stem>.song_plan.json` or `--song-plan-out`).
3. Metadata sidecar (`<out>.meta.json`) including `interaction_id` for follow-up `--prev` edits.
