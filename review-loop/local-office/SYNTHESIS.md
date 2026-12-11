# Design review

Claude Opus 5.5 and Gemini 4 Neon high reviewed the two decisions independently. T3 delivered the briefs as text. No reader needed a shell or Office.

Claude identified the risk of staging local files in bulk, tracked or missing indexed rules, links removed on pull, a changing fallback key and ambiguity about the lead. Preserve tracked paths. Give explicit staging advice, make init restore native links in this checkout and document the upgrade. Make the lead identify itself by its relationship to the user, skip on uncertainty and carry the chosen key or path forward. A saved image takes precedence over the renderer. Changing its path based on Pillow availability would break reuse.

Gemini proposed global harness rules, project enrollment, storing the path on a session row and retaining the Markdown line through compaction. Keep the last idea and local PNGs. Avoid global rules, enrollment and database changes. They affect unrelated projects, depend on the harness or tie a conversation to a single Office check-in. Keep the CLI usable on its own. A separate generated file next to tracked instructions would need explicit loading anyway. Give the lead the manual startup command instead.

These are setup instructions and safeguards. They do not give the daemon authority to identify or authenticate callers. Human decisions remain as recorded in PROBLEM.md.

## What fresh readers understood

The light review covered the change from `ce1fef4` through `96473c8`. The pre-change checkout passed 196 tests. An archive of the built work passed 203. I ran setup using the installed CLI on a new folder, repeated it, checked which files git saw, and tested the developer guide and links in a separate checkout. The avatar runs used a real generated portrait, a transparent input, and all three offline motifs with site packages disabled.

- [Claude Opus 5.5 critic](design-claude.md) and [Gemini 4 Neon high blind solver](design-gemini.md) got independent text briefs before implementation.
- [Claude Sonnet 5.5](first-read-claude.md) read the README, generated instructions, developer guide, help and avatar instructions. The staging, tracked file and delegation answers matched Frank's decisions. I added the requested reminder about restoring setup on a fresh clone.
- [Gemini 4 Neon medium](walkthrough-gemini.md) walked through the avatar skill and helper. It correctly distinguished resuming from forking, and knew when to skip. It identified a missing link between generating art and importing it. I clarified the two steps and the offline alternative.
- [Claude Opus 5.5](patch-audit-claude.md) checked the diff against the decisions, including the declined suggestions. It found a new medium issue in the startup prompt for projects following the old advice. A tracked block would trigger a refresh request that init could never fulfill. Verified by tracing the two paths. Fixed in `6b60c73` with a CLI regression test covering begin, peek and a different project. The new message leaves tracked content for the human. The local refresh path still works.

The reading packets were frozen exports with the instructions renamed as reading material. T3 ran the readers in plan mode with reading instructions, without the shell recipe's operating system fence. No reader was asked to execute project code. The lead ran the tests. This checked comprehension and consistency. Frank decides whether the result suits him.

## Final check

[Claude Sonnet 5.5](final-audit-claude.md) independently checked the correction and the review decisions. It confirmed the medium issue was resolved. Tracked setup intentionally remains visible until the human decides how to separate it, even when its wording is current. Removed the redundant tracked-file reminder on the untracked path, clarified the fallback for a generator that needs permission or supplies no local file, and exercised text output too.

Checked with Bun and TypeScript, the skill validator and live skill discovery. Source images and badges are outside git. No other repository was migrated. After pulling, run `office init` in the Office checkout to restore its local links.
