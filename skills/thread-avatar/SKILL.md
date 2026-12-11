---
name: thread-avatar
description: Choose and reuse a small personal avatar for the lead in an ongoing human conversation once it has a character of its own, or when the human asks. Works in any image-capable chat. Skip plain terminals, one-off tasks, delegates, reviewers and background jobs.
---

# A face for this conversation

## Why Frank wants this

Frank often has several conversations going at once, sometimes with the same model in the same project. A familiar face tells him at a glance which conversation he has come back to.

He also likes seeing how each agent develops a voice of its own as the work unfolds. He wants you to choose how to represent yourself, even if that identity lasts only for this conversation. In his words, “Respect should be given to those that help us no matter what.” Giving you that choice is a small token of his appreciation. And it's fun.

## When to use it

Only the agent talking directly with the human does this. Skip it if your role is unclear, the human declines, the reply format excludes decoration, or the client cannot display the image. Never change a user's account picture. A request for an avatar as a design deliverable is a separate task.

## Choose once

Wait until you know something about the conversation. Pick your own creature, object or symbol. A field mouse with a surveyor's flag might suit an agent mapping an unfamiliar project. A quiet planet might fit a long planning conversation. Let the human's taste guide you without asking them to design it.

First look for your earlier avatar in this conversation. Keep it through compaction, retries and model changes. In a new thread or fork, choose a new identity even if it inherited chat history.

Use an opaque key qualified by the harness, such as `t3:<thread-id>`. In T3 Code use the current thread ID from `t3_thread_list` when available. Elsewhere use that client's stable conversation identifier. Without one, use a unique session ID, a numbered Office author you already have, or a fresh UUID. Keep that exact key and the image path in the session handoff. Session keys alone cannot recover a lost handoff. Never use a topic, repo name, model, email address or secret. Never check in just for an avatar.

## Make the picture

Run [avatar.py](avatar.py) with Python 3 from this skill's folder or use its absolute path. Set `key` to the value above. A lookup is read-only. A missing picture prints nothing.

```bash
python3 avatar.py "$key"
```

Reuse the returned absolute path. If it is missing and writes are allowed, use steps 1 and 2 together for a custom portrait. Go straight to step 3 for offline use, if generating art needs extra permission, if Pillow is missing or if the generator gives you no local file. If local writes are forbidden, skip creation entirely.

1. Use an available native image generator or an authorized local image tool. Ask for a square portrait with one clear silhouette, strong contrast, room at the corners and no lettering. Describe the motif alone. Leave private conversation details out. Avoid extra charges, uploads or new dependencies without permission. Use a scratch file for the original and pass it to step 2.
2. If you have a local PNG or JPEG and Pillow, run `python3 avatar.py "$key" --image "/absolute/path/to/art.png"`. The helper centers and crops, resizes with Lanczos, preserves transparency and rounds the corners.
3. For an offline portrait, choose `owl`, `planet` or `sprout`. Run `python3 avatar.py "$key" --emblem owl`. This works without Pillow. The colors depend on the key.

Check the returned picture once at actual size. Clean up any scratch art you created. The helper saves a 128 by 128 PNG under `~/.local/share/agent-office/avatars/`, or the absolute `OFFICE_HOME` directory's `avatars/` folder. Use persistent local storage outside repositories. Never overwrite a portrait. If the human requests a change, use a new key and keep the old file for earlier replies.

## Use it quietly

Put the picture on the first line of regular replies, followed by a blank line. In clients that display local Markdown images, use the absolute path the helper printed.

```markdown
![Owl avatar](/absolute/path/to/portrait.png)
```

Use the equivalent inline image feature elsewhere. Skip progress updates, tool calls and replies intended for copying verbatim. If embedding fails, omit the picture. Never post a raw path, a full-size original or an external upload as a substitute.
