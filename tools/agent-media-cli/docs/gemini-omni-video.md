# Google Gemini Omni 1.2 Flash (`gemini-omni-1.2-flash`) — Video Agent Reference

> **Status:** Verified **2026-12-15** against Google's live `v1beta/interactions` API (`models/gemini-omni-1.2-flash`).  
> **CLI Capability:** `agent-media video <generate|extend>`  
> **Primary Official Portal:** `https://ai.google.dev/gemini-api/docs/video`  
> **API Endpoints (`v1beta`):**
> - Create / edit / extend video: `POST https://generativelanguage.googleapis.com/v1beta/interactions`
> - Async status poll (when interaction runs in background): `GET https://generativelanguage.googleapis.com/v1beta/interactions/{interaction_id}`

> **Migration Note (Oct 22, 2026):** Google shut down the legacy Gemini Developer API Veo 3.1 preview models (`veo-3.1-generate-preview`, `veo-3.1-fast-generate-preview`, `veo-3.1-lite-generate-preview` now return `404 NOT_FOUND`). **`gemini-omni-1.2-flash`** is the official Gemini Developer API replacement for video generation and conversational video editing/extension. (Enterprise Vertex AI GA Veo models like `veo-3.1-generate-001` remain supported via `--model` + custom `--api-base` if needed; see `veo-3.1.md`.)

---

## 0. Quick `agent-media` CLI Examples

Always run `--dry-run` first to verify model resolution, exact cost, and remaining monthly budget:

```bash
# Generate a 4-second 720p clip with native audio (~$0.28)
agent-media video generate \
  --prompt "Slow dolly tracking shot through a sunlit Parisian fencing salle, dust motes drifting across oak floorboards, natural ambient acoustics" \
  --aspect 16:9 --resolution 720p --duration 4 --out salle.mp4 --dry-run

# Ultra-cheap 360p rough draft (~$0.0232/s -> ~$0.09 for 4s)
agent-media video generate --prompt "..." --duration 4 --resolution 360p --out draft.mp4

# Image-guided or reference-guided generation (up to 6 reference images/videos, 3s-15s)
agent-media video generate --image start_frame.png --ref hero.png --prompt "Camera pushes in as arena lights warm up" --duration 8 --resolution 1080p --out hero.mp4

# Conversational extension or edit via prior .meta.json (auto-reuses previous_interaction_id!)
agent-media video extend --from-meta salle.meta.json --prompt "Extend seamlessly by 5 seconds as two fencers salute" --duration 5 --out salle_part2.mp4
```

---

## 1. Specifications & Pricing (`gemini-omni-1.2-flash`)

| Parameter | Specification |
|---|---|
| **Exact Model ID** | `gemini-omni-1.2-flash` *(default)*; `gemini-omni-1.1-flash` also routes here |
| **API Endpoint** | `POST https://generativelanguage.googleapis.com/v1beta/interactions` |
| **Clip Duration** | **3 to 15 seconds** (1-second increments, encoded as `"3s"`..`"15s"`) |
| **Resolutions** | `360p`, `720p`, `1080p`, `4K` |
| **Aspect Ratios** | `16:9` (default), `9:16` |
| **Multimodal References** | Up to **6** reference images or source videos in `input[]` |
| **Multi-Turn Edits / Extensions** | Native server-side state via `previous_interaction_id` |
| **Native Audio** | Included (ambient sound, SFX, dialogue) |

### Estimated Paid-Tier Pricing (Per Second, Inclusive of Native Audio)

| Resolution | Tokens / Sec | Est. USD / Sec | 4s Clip Est. | 8s Clip Est. |
|---|---|---|---|---|
| **`360p`** (Draft) | 1,931 | **`$0.0232/s`** | `$0.0928` | `$0.1856` |
| **`720p`** (Standard) | 5,792 | **`$0.0695/s`** | `$0.2780` | `$0.5560` |
| **`1080p`** (HD) | 8,688 | **`$0.1043/s`** | `$0.4172` | `$0.8344` |
| **`4K`** (Ultra HD) | 17,376 | **`$0.2085/s`** | `$0.8340` | `$1.6680` |

> **Billing note:** There is **no free API tier** for `gemini-omni-1.2-flash` (`limit: 0` on Free Tier). Prototype at `360p` / `4s` (`~$0.09`) before rendering `1080p` or `4K`.

---

## 2. Verified REST API Contract (`v1beta/interactions`)

```json
POST https://generativelanguage.googleapis.com/v1beta/interactions
Headers:
  x-goog-api-key: $GEMINI_API_KEY
  Content-Type: application/json

{
  "model": "gemini-omni-1.2-flash",
  "input": [
    {
      "type": "text",
      "text": "Slow tracking shot through a sunlit workshop, dust motes in warm afternoon light."
    }
  ],
  "response_format": {
    "type": "video",
    "duration": "5s",
    "resolution": "720p",
    "aspect_ratio": "16:9"
  }
}
```

- **Polling:** If the server returns an in-progress interaction (`status` in `in_progress` / `running` / `pending` without outputs yet), `agent-media` automatically polls `GET /v1beta/interactions/{id}` every `--poll-interval` seconds up to `--max-wait` seconds, then downloads or decodes the MP4 and records `interaction_id` in `<out>.meta.json`.
- **Prompting formula:** `[Camera motion & lens] + [Subject & physical action] + [Setting & lighting] + [Audio/dialogue/ambience cues]`.
