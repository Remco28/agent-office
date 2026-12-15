# Google Veo 3.1 (`veo-3.1-generate-001`) — Legacy / Enterprise Video Reference

> **IMPORTANT SHUTDOWN NOTICE (Verified 2026-12-15):** Google shut down the Gemini Developer API Veo 3.1 preview models (`veo-3.1-generate-preview`, `veo-3.1-fast-generate-preview`, `veo-3.1-lite-generate-preview`) on **October 22, 2026** (they now return `404 NOT_FOUND` on `generativelanguage.googleapis.com/v1beta`).  
> **For Gemini API / AI Studio keys, use `gemini-omni-1.2-flash` instead** (now the default for `agent-media video`; run `agent-media docs video` to read `gemini-omni-video.md`).  
> Veo 3.1 GA models (`veo-3.1-generate-001`, `veo-3.1-fast-generate-001`) remain available on Google Cloud Vertex AI / Gemini Enterprise Agent Platform and can still be called via `agent-media video --model veo-3.1-generate-001 --api-base <vertex-endpoint>`.

> **CLI Capability:** `agent-media video <generate|extend>`  
> **Primary Official Portal:** `https://ai.google.dev/gemini-api/docs/video`  
> **API Endpoints (`v1beta`):**
> - Start job: `POST https://generativelanguage.googleapis.com/v1beta/models/<model-id>:predictLongRunning`
> - Poll operation: `GET https://generativelanguage.googleapis.com/v1beta/{operation_name}`
> - Download MP4: `GET {response.generateVideoResponse.generatedSamples[0].video.uri}` (with `x-goog-api-key` header)

---

## 0. Quick `agent-media` CLI Examples

Always run `--dry-run` first! Video generation is billed **per second** and can be the single biggest driver of monthly spend:

```bash
# Text-to-video (default: veo-3.1-generate-preview, 16:9, 720p, 8s)
agent-media video generate \
  --prompt "Slow dolly tracking shot through a sunlit Parisian fencing salle, dust motes drifting across oak floorboards, natural ambient acoustics" \
  --aspect 16:9 --resolution 720p --duration 8 --out salle.mp4 --dry-run

# Lower-cost fast draft with Veo 3.1 Fast (~$0.15/s) or Lite (~$0.05/s)
agent-media video generate --model veo-3.1-fast-generate-preview --prompt "..." --duration 4 --resolution 720p --out draft.mp4
agent-media video generate --model veo-3.1-lite-generate-preview --prompt "..." --duration 4 --resolution 720p --out rough.mp4

# Image-to-video (first frame) + optional last-frame interpolation
agent-media video generate --image start.png --last-frame end.png --prompt "Smooth camera push-in as lights warm up" --duration 8 --out interp.mp4

# Reference-guided generation (up to 3 asset images; Veo 3.1 mandates --duration 8)
agent-media video generate --ref hero_char.png --ref sword_prop.png --prompt "Hero enters en garde under arena spotlights" --duration 8 --out ref_clip.mp4

# Seamless extension of a prior Veo video (auto-reads video_uri, aspect, resolution from .meta.json!)
agent-media video extend --from-meta salle.meta.json --prompt "The camera continues forward as two fencers salute" --out salle_part2.mp4
```

---

## 1. Model Tiers & Estimated Pricing

Veo 3.1 is billed **per second of generated video output** (inclusive of synchronized native audio):

| Model | Exact Model ID | Resolutions | Est. Price / Sec | 8s Clip Est. | When to Pick |
|---|---|---|---|---|---|
| **Veo 3.1 Standard** *(Default)* | `veo-3.1-generate-preview` | `720p`, `1080p`, `4k` | `$0.40/s` (`720p`/`1080p`), `$0.60/s` (`4k`) | `$3.20` (`720p`/`1080p`), `$4.80` (`4k`) | Final hero shots, complex motion, first/last frame interpolation, extensions. |
| **Veo 3.1 Fast** | `veo-3.1-fast-generate-preview` | `720p`, `1080p`, `4k` | `$0.15/s` (`720p`/`1080p`), `$0.35/s` (`4k`) | `$1.20` (`720p`/`1080p`) | Rapid iteration, motion tests, storyboard validation. |
| **Veo 3.1 Lite** | `veo-3.1-lite-generate-preview` | `720p`, `1080p` | `$0.05/s` (`720p`), `$0.08/s` (`1080p`) | `$0.40` (`720p`) | Budget-friendly drafting and rough blocking. |

**Cost strategy:** Prototype camera movement and timing at `4s` + `720p` on `veo-3.1-lite-generate-preview` (`~$0.20`) or `veo-3.1-fast-generate-preview` (`~$0.60`), then render the approved shot on `veo-3.1-generate-preview`.

---

## 2. REST API Contract (`predictLongRunning` + Async Polling)

### Generate Request
```json
POST https://generativelanguage.googleapis.com/v1beta/models/veo-3.1-generate-preview:predictLongRunning
{
  "instances": [
    {
      "prompt": "Cinematic tracking shot...",
      "image": { "mimeType": "image/png", "bytesBase64Encoded": "..." },
      "lastFrame": { "mimeType": "image/png", "bytesBase64Encoded": "..." },
      "referenceImages": [
        {
          "image": { "mimeType": "image/png", "bytesBase64Encoded": "..." },
          "referenceType": "asset"
        }
      ]
    }
  ],
  "parameters": {
    "aspectRatio": "16:9",
    "resolution": "720p",
    "durationSeconds": 8,
    "sampleCount": 1,
    "negativePrompt": "shaky camera, blurry text"
  }
}
```
> **Placement trap:** `image`, `lastFrame`, `referenceImages`, and `video` MUST live inside `instances[0]`, NEVER inside `parameters` (placing them in `parameters` triggers `400 INVALID_ARGUMENT`).

### Extend Request
```json
{
  "instances": [
    {
      "prompt": "The action continues seamlessly as the camera pans right...",
      "video": {
        "uri": "https://generativelanguage.googleapis.com/v1beta/files/<FILE_ID>:download?alt=media"
      }
    }
  ],
  "parameters": {
    "aspectRatio": "16:9",
    "resolution": "720p",
    "sampleCount": 1
  }
}
```

### Polling & Clean Timeouts
1. `predictLongRunning` returns `{"name": "models/.../operations/<id>"}`.
2. `agent-media` polls `GET /v1beta/{operation_name}` every `--poll-interval` seconds (default `10s`) up to `--max-wait` seconds (default `600s`).
3. If `--max-wait` is exceeded, `agent-media` exits cleanly with the exact `operation_name` and polling URL so the running job is never lost.
4. On `"done": true`, `agent-media` extracts `response.generateVideoResponse.generatedSamples[0].video.uri`, downloads the MP4 via `x-goog-api-key`, and saves both `video_uri` and `operation_name` in `<out>.meta.json` so `--from-meta` extensions work seamlessly.

---

## 3. Hard Constraints & Prompting Tips

1. **Extension rules:**
   - Source video **must be a previously generated Veo video** (retained server-side for ~2 days); arbitrary external MP4s cannot be extended directly.
   - `aspectRatio` and `resolution` in `extend` **must match** the source video (using `--from-meta <prev.meta.json>` handles this automatically).
2. **Reference images:** Up to **3** `--ref` images; Veo 3.1 requires `--duration 8` whenever `--ref` images are supplied.
3. **Supported aspect ratios:** `16:9` (landscape) and `9:16` (vertical).
4. **Prompting formula:** `[Camera motion & lens] + [Subject & physical action] + [Setting & lighting] + [Audio/dialogue/ambience cues]` — Veo 3.1 generates synchronized native sound effects, room tone, and dialogue when described explicitly.
