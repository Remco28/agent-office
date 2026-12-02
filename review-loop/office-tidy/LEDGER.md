# Review-loop ledger: automatic project-open stale cleanup (`office-tidy` + `work show`)
*Kept by the review-loop skill. Safe to delete this folder once the work is done.*

Success question: Does `office begin` automatically flag stale open work in the current project and guide an agent through `skills/office-tidy/SKILL.md` and `office work show <id>` without breaking any design rule, touching global memories by mistake, or churning other repos' `AGENTS.md`?
Rules confirmed with: Frank, 2026-12-01 (clean on project open, no scheduled sweep, tidy obvious items itself and give a short summary, callable manually too).
Reviewing: a change, from `99f4bf8`.

## Light review, 2026-12-01, `99f4bf8`
Cast:
- Plan critic: `critic-codex.md` — Codex `gpt-6.2-sol` (read-only fenced)
- Fix auditor: `fix-auditor-claude.md` — Claude `claude-sonnet-5-5` (read-only fenced)

Key changes taken from plan critic before building:
- **HIGH:** Guarded `skills/office-tidy/SKILL.md` memory sweep to require `scope === "project"` and exact `project` match, preventing accidental deletion of global memories returned by `office list --project`.
- **MEDIUM:** Dropped the 3-day superseded heuristic (which broke the 14-day snooze promise via `work note`) and shipped the 14-day idle rule alone.
- **MEDIUM:** Required saving a memory correction before forgetting the old row, dropped blanket deletion of progress chatter, and defined the manual entry point and checkout scope check.
- **LOW:** Handled `limit = 1` (no `slice(-0)`), eventless rows, invalid `--limit`, older running daemon missing `events`, missing `office-tidy` skill fallback, and keeping `tidy_note` out of stderr.

Fix auditor verdict: **0 HIGH, 0 MEDIUM**, 1 optional LOW (`tidy_note` runtime string punctuation, outside Markdown `unslop` scope — declined). All 196/196 tests (793 assertions) and `tsc --noEmit` pass; live daemon restarted and verified.
