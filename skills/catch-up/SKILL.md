---
name: catch-up
description: Orient the human when they return to a project after time away, giving a one-screen summary of the vision, mental model, past decisions, current state, and entry points without dumping file trees. Also saves a short parking note in Agent Office when the human asks to park or pause a project. Use when the human asks to catch up, re-enter, get oriented, asks "remind me how this works" or "where did we leave off", or asks to park a project before stepping away.
---

# Catch up on a project

Only the lead working directly with the human uses Agent Office. If delegated, skip every Office step and report to the lead.

When the human returns to a project after weeks away, they usually remember that the project exists and why they wanted it. What fades is the middle layer: the modes, the main knobs, the decisions already settled, and where they stopped. Give them that middle layer back in one screen, checked against the actual repository, so they can jump straight back in without maintaining manual notes.

## Re-entry: read-only by default

Do not edit repository files or write to Agent Office just to brief the human.

1. **Check Agent Office without writing.** If you have not checked in yet, run `office peek --by <your-tool>` instead of `office begin`. Read open work, recent activity, and project memories. Run `office list --project <this-project-path> --limit 30` if you need older memories, and filter to rows where `scope` is `"project"` and `project` matches this repository. Run `office work show <id>` on any open or recently closed work item that looks central, especially any saved parking note.
2. **Read the project's own context.** Check `README.md`, `AGENTS.md`, `DECISIONS.md` (or design and voice docs under `docs/`), and any project-local `SKILL.md` files if they exist.
3. **Verify against live code and git.** Run `git status -sb`, `git log -n 15 --oneline`, and check branches or stashes if relevant. Skim the top-level layout, entry points, and config files to confirm that the docs and memories still match what is built. Never present stale docs as current truth. If a doc or memory disagrees with the code, trust the code and say in one line what drifted.

## Output shape: one screen, five parts

Keep the whole reply to about one screen. Write in plain English for the person who shaped this project, not for a stranger auditing code. Use these five sections in order:

1. **What it is and the vision.** Two or three plain sentences stating what the project does and why the human built it.
2. **The mental model.** The three to six big concepts, modes, profiles, or main knobs in plain English, for example "two modes, three profiles, and five lenses". Explain how those parts fit together at the level the human thinks in. Leave out directory trees, file listings, and function names unless the human asks for them.
3. **Key decisions and dead ends.** What the human already decided and why, plus earlier approaches that were tried and rejected, pulled from Agent Office memories, `DECISIONS.md`, and git history. This keeps the human from re-litigating solved choices. Note if any old decision looks reversed in recent commits.
4. **Where you parked it.** State plainly what is solid and working, what is half-finished or uncommitted, and what is intentionally waiting, including any parking note saved before stepping away.
5. **How to use it and jump back in.** Give the two or three real commands, URLs, or entry points that work right now, verified against the repository. Finish with a short "Want to drill into...?" menu of three or four items naming the likeliest next threads (for example, a specific unfinished slice, a past tradeoff, or a live smoke run) so the human does not have to remember what questions to ask.

## Parking a project

Run this only when the human explicitly asks to park, pause, or wrap up a project before stepping away. Never write a parking note unasked during a normal catch-up.

1. **Check in to write.** If you checked in with `office peek` or have not checked in yet, run `office begin --by <your-tool>` and pass `--by <numbered-name>` on every write. Do not edit repository files just to park the project.
2. **Verify current state.** Check `git status -sb`, the latest commit, and open work items so the note matches reality.
3. **Save a short parking note in Agent Office** (three to five sentences), starting with `Parked:` so the next catch-up finds it at once:
   - If an open work item covers the paused thread, append `office work note <id> "Parked: ..."` (which also refreshes its activity date).
   - Otherwise save a project memory with `office remember "Parked (<YYYY-MM-DD>): ..."`. If an older project-scoped `Parked:` memory already exists for this repository, save the new one first and only then remove the older one with `office forget <old-id>`. Never touch global memories or another project's memories.
4. **Capture what the human will want later.** In three to five plain sentences, state what excited the human or the direction they were aiming for, what is working right now, and why it is paused (plus what is intentionally waiting).
5. **Show what you saved.** Print the short note in your reply so the human can tweak it in one line, with zero manual note-taking on their part.

## What to avoid

- **No raw file or directory trees.** Never paste `tree`, `ls -R`, folder inventories, or lists of functions unless the human asks for the code layout.
- **No wall of text.** If the briefing grows past a screen, cut detail and put the extra threads into the "Want to drill into...?" menu instead.
- **No pretending stale docs are current.** Always verify `README.md`, `DECISIONS.md`, and stored memories against `git log` and the actual code. When they disagree, say so plainly.
- **No lecturing.** Do not scold the human about uncommitted changes, old branches, or unfinished work, and do not silently run cleanups or edit files during a catch-up.
