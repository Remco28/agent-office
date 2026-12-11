**1. Walkthrough**
- **Non-T3 image chat (no image model, no Pillow):** Pick a harness-qualified opaque key (client conversation ID, or session ID/UUID). `python3 avatar.py "$key"` prints nothing. Skip methods 1–2 and run `python3 avatar.py "$key" --emblem owl` (or `planet`/`sprout`), which builds a 128×128 PNG with stdlib only and prints its absolute path. Embed it on line 1 of regular replies; keep the key and path in handoff notes.
- **After compaction:** Reuse the earlier avatar or look up the saved key with `avatar.py "$key"`. Without a stable client ID, losing both the prior image and handoff prevents recovery (noted in the skill).
- **Fork:** Choose a new key and identity despite inherited history.
- **Plain CLI / delegated worker:** Both skip cleanly under the frontmatter and opening rules.

**2. What worked**
Role/surface gating, compaction-vs-fork handling, read-only lookup, immutable storage, and the zero-dependency `--emblem` path in `avatar.py` align cleanly.

**3. Broken or unclear**
In `SKILL.md`, "Make the picture" lists steps 1–3 as alternatives ("pick a method"), but step 1 (generated scratch art) never says to publish it via step 2 (`--image`), which requires Pillow.

**4. One change**
Explicitly tie step 1 to step 2 (`--image` + Pillow), with `--emblem` as the fallback when Pillow is absent.
