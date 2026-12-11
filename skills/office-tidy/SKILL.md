---
name: office-tidy
description: Clean up stale open work items and plainly wrong project memories in Agent Office for the current repository. Use automatically when `office begin` flags `stale_work` in `tidy_note` unless the human only asked a quick question needing an immediate answer, or whenever the human asks to tidy up this project's office notes.
---

# Tidying this project's Agent Office notes

Only the lead working directly with the human uses Agent Office. If delegated, skip every Office step and report to the lead.

Check stale open work and project memories against the actual repository, fix what is clearly settled or wrong, and leave real judgment calls to the human. Never modify files in the repository and never touch another project's records.

## Before changing anything

1. **Skip when read-only.** If you were told not to change anything, or checked in with `office peek` or `office begin --readonly`, do not close work or edit memories. Mention stale clutter only if relevant.
2. **Skip when in the way.** If `office begin` triggered this automatically and the human only asked a quick question that needs an immediate answer, answer first and skip tidying this session.
3. **Verify scope.** Confirm that the repository you are standing in matches the project you checked in to. Never use `--project` or `OFFICE_PROJECT` to close work in a different repository using evidence from this checkout. Pass `--by <your-numbered-name>` on every `office` call.

## Checking open work

1. **Find the candidates.** Use the IDs listed in `stale_work` from `office begin`. When started manually by the human without a fresh `stale_work` list, run `office work` and inspect any open items that look old or finished.
2. **Read the trail.** Run `office work show <id>` for each candidate. This returns a bounded trail, by default up to 50 events. If `events_omitted` is non-zero and earlier context matters, re-run with `--limit 200`. If the trail is still inconclusive, do not guess; leave the item open.
3. **Verify against reality.** Check `git log`, current files, branches, and any relevant running services or later closed work items in `office work log`.
4. **Act conservatively:**
   - **Clearly finished or superseded:** If the open item holds a lasting technical fact not already in git or this project's memories, save that fact with `office remember` first. Then close the item with `office work close <id> "<short reason naming the commit, service or later work that settled it>"`.
   - **Genuinely paused or ambiguous:** Leave it open and flag it for the human. If the human confirms it should stay open for later, add a brief `office work note <id> "Still open per human: <brief context>"` so its last activity date refreshes and it stops flagging for another two weeks.

## Checking this project's memories

While you are here, do a quick check of this project's stored memories.

1. Run `office list --project <this-project-path> --limit 50`.
2. **Filter strictly to this project.** `office list --project` also returns global memories where `scope` is `"global"`. Never forget or replace a memory whose `scope` is not `"project"` or whose `project` does not match this repository exactly.
3. Verify concrete factual claims such as ports, URLs, commands, file paths, or tool behaviour against the current repo and machine.
4. **When a memory is plainly contradicted by current code or live state:**
   - Save the corrected memory **first** with `office remember`, noting what was believed before, who recorded it, and why it changed.
   - Only after the replacement succeeds, delete the outdated row with `office forget <id>`.
5. **Leave judgment calls alone.** Do not delete human decisions whose reversal was never stated, and do not delete other agents' memories just for being wordy. Flag questionable ones for the human instead.

## Reporting to the human

Give the human a short summary of what you closed or corrected, plus any ambiguous items or judgment calls that need their decision. If nothing changed and nothing needs a decision, say nothing extra.
