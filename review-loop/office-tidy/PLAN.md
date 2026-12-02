# Plan: Automatic Project-Open Stale Clutter Cleanup (`office-tidy` + `work show`)

Frank's settled decisions (2026-12-01):
- Trigger cleanup automatically **whenever an agent checks into a project** that has stale open work — no scheduled background sweep.
- The agent tidies obviously finished/superseded open items and plainly wrong memories itself, leaves genuine judgment calls open, and gives Frank a short summary.
- Also callable manually by name whenever Frank wants (`skills/office-tidy/SKILL.md`).
- Keep zero new database columns/tables and zero changes to `src/init.ts` / the startup section (no churn across ~38 repos).

## 1. `office work show <id>` (read full event trail of one work item)
**Why:** In our live `keydo` cleanup experiment, `office` had no command to show all notes on one work item (only title + last note).
- **`src/work.ts`:** Add `listWorkEvents(db, workId, limit = 50): { events: WorkEvent[]; total: number; omitted: number }` where `WorkEvent` is `{ id, kind, text, author, at }` in chronological order (`ORDER BY id ASC`).
  - Cap `limit` via `clampLimit(limit, 50, 200)`.
  - If `total <= cap`, return all events (`omitted: 0`).
  - If `total > cap`, return the first event (`open`, explaining why the work started) plus the most recent `cap - 1` events, with `omitted: total - cap`.
- **`src/server.ts` (`/work/get`):**
  - Already project-scoped (`item.project === scope.project`).
  - When `item` is in scope, return `{ work: item, events, events_total, events_omitted }`.
  - When missing or out of scope, return `{ work: null, events: [], events_total: 0, events_omitted: 0 }`.
- **`src/cli.ts` (`office work show <id> [--limit n] [--text]`):**
  - Sends `POST /work/get` with `{ id, project: declaredProject(opts), cwd_project: detectCwdProject(), author: declaredAuthor(opts), limit: opts.limit }`.
  - If `!data.work`: prints JSON (or nothing in `--text`), writes `no work #<id> in this project\n` to stderr, returns exit code `1`.
  - In `--text`: prints `#<id> [<open|closed>] <title>`, then each event (`<YYYY-MM-DD HH:MM> <kind><byline>: <text>`), noting omitted middle events if `events_omitted > 0`.
  - Document `office work show <id>` in `help()`.

## 2. Stale-work detection & briefing nudge (`src/work.ts`, `src/session.ts`, `src/cli.ts`)
- **Constants (`src/work.ts`):**
  - `STALE_IDLE_DAYS = 14` (untouched for 14+ days).
  - `STALE_SUPERSEDED_DAYS = 3` and `STALE_SUPERSEDED_CLOSED = 2` (untouched for 3+ days AND at least 2 other work items in the same project closed after this item's `last_at`).
- **Helper (`src/work.ts`):** `staleWorkIds(db, project, now = Date.now()): number[]`
  - Only runs when `project !== null` (never for unscoped callers — respects "a briefing carries only its own project").
  - Checks ALL open work items in `project` (not just the top 10 shown in `open_work`, so an older stale item buried past #10 is still caught), returning stale IDs ordered oldest-touched-first (or newest-first matching `open_work`, capped at e.g. 20).
  - Note: adding a brief `office work note <id> "..."` updates `last_at` to `now`, naturally snoozing a genuinely paused item for 14 days with zero new DB state!
- **Briefing (`src/session.ts`):**
  - Add two fields to `Briefing` right after `open_work_note` (high in the JSON, with project data):
    - `stale_work: number[]` (empty array when none or unscoped).
    - `tidy_note: string | null`:
      - Null when `stale_work.length === 0`.
      - When `readonly === true` (`office peek`): `"this project has stale open work (#...); you were told not to change anything, so leave it alone and mention it only if relevant"`.
      - When `readonly === false` (`office begin`): names the stale IDs, points to `<skillsDir>/office-tidy/SKILL.md`, and instructs the agent to tidy obviously finished/superseded items and outdated memories in this project (and give the human a short summary plus any judgment calls), skipping tidying if the human only asked a quick question that needs an immediate answer.
  - Also print `tidy_note` in `--text` briefing output and on stderr in JSON `begin` (like `section_note`), ONLY when non-null and `!readonly` (or stderr on `begin` only, so `peek` stays quiet — check with critic!).
- **Order check:** Keep `stale_work` and `tidy_note` in the project section of the briefing (before `issues`, `preferences`, `skills`, `tools`), preserving `tests/cli.test.ts:64`.

## 3. New skill: `skills/office-tidy/SKILL.md`
- Standard skill frontmatter (`name: office-tidy`, clear `description` covering both automatic check-in nudges and manual requests like "tidy up the office notes here").
- Strictly follows `skills/unslop` rule 9 (NO em dashes, NO en dashes, NO parentheses in prose — per memory `#248`).
- Clear, short procedure:
  1. Only touch this project's Agent Office records; never edit repository files or another project's records.
  2. Read each stale open item with `office work show <id>` and verify against git log, files, and running services.
  3. Close clearly finished or superseded items (saving any still-important durable fact as a memory first if not already recorded).
  4. Leave genuinely paused or ambiguous items open and flag them for the human; if the human says to keep one open for later, add a brief note so its timestamp refreshes.
  5. While here, scan this project's memories with `office list --project <project> --limit 50`; replace plainly wrong memories via `office forget <id>` then `office remember`, forget pure outdated progress chatter already in git, and never remove a human decision without asking.
  6. Give the human a short summary of what changed and anything needing their decision.
  7. Skip when told not to change anything (`office peek`), or when the human only asked a quick question needing an immediate answer.

## 4. Docs & Tests
- Update `README.md` (briefly mention `office work show <id>` if appropriate, strict `unslop` style) and `AGENTS.md` (no change to init section!).
- Unit + integration tests in `tests/work.test.ts`, `tests/session.test.ts`, `tests/cli.test.ts`, `tests/skills.test.ts`:
  - `listWorkEvents` full list, truncation keeping first + last N-1 with `omitted`, and scope enforcement on `office work show`.
  - `staleWorkIds`: idle >= 14d triggers; idle >= 3d + >= 2 newer closed items in same project triggers; closed items in *another* project do NOT trigger; adding a note refreshes `last_at` and clears staleness; unscoped returns `[]`.
  - `begin` vs `peek` `stale_work` and `tidy_note` behavior (including `tidy_note` pointing at `office-tidy/SKILL.md` and `peek` never telling the agent to mutate).
  - `skills/office-tidy/SKILL.md` loads cleanly via `listSkills()` with zero `problems`.
