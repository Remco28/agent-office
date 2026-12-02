**Verdict: nothing HIGH or MEDIUM. The implementation landed cleanly, and I found one LOW item.** I only read the files. I did not run `bun test`, typecheck or any `office` command. I'm relying on your baseline of 196/196 passing and a passing typecheck.

**1. Plan and critic items checked against the diff**

- **`work show`:**
  - The CLI requires a positive integer ID (`src/cli.ts:716`).
  - A non-numeric `--limit` falls back to the default instead of turning into 1 (`src/cli.ts:717-718`).
  - `listWorkEvents` special-cases `cap === 1`, so it never hits `slice(-0)`. Eventless rows return empty with total 0 (`src/work.ts:260-263`).
  - A missing ID and an out-of-scope ID return the same empty response (`src/server.ts:130-132`). Unclaimed work stays reachable, because it compares `item.project === scope.project` and both are null.
  - A daemon that returns `work` without `events` gets a restart message (`src/cli.ts:76-80`).
  - Text mode prints the omitted notice without calling the events "middle" ones, and handles the limit-1 case.
- **`staleWorkIds`:**
  - It ships the 14-day rule alone, as the critic recommended.
  - It scans all open work in the project, not just the `open_work` preview.
  - Ordering is oldest touched first, then ID.
  - The cutoff is an ISO string compared with `<=`, and it falls back to `created_at` for eventless rows.
  - `briefing` passes one `now` clock to both the helper and the session cutoff.
- **`briefing`:**
  - `stale_work` and `tidy_note` are added to the type and the output (`src/session.ts:600-601`).
  - The read-only wording tells the agent to leave the work alone and omits the skill path.
  - When the skill is missing, the note falls back to informational wording and `stale_work` stays populated.
  - `tidy_note` appears in JSON and in `--text` output beside unfinished work, with an `else` branch when there is none. It is not written to stderr.
- **Skill, memory safety:**
  - Memories are only touched when `scope` is `"project"` and `project` matches exactly (`SKILL.md:30`).
  - The correction is saved before the old memory is forgotten (`SKILL.md:33-34`).
  - Memories from other agents are flagged, not deleted (`SKILL.md:35`).
- **Skill, other critic points:**
  - It skips tidying when read-only or when the human asked a quick question.
  - It checks that the repository matches the project, and `--project` and `OFFICE_PROJECT` are warned against.
  - It has a manual-start path through `office work`.
  - It retries with `--limit 200` when the trail is truncated, and leaves the item open if it is still inconclusive.
  - The snooze it promises is the one the code delivers: a note refreshes the date for another two weeks.
- **Tests:**
  - They cover the eleventh open item (items past the preview cap), the one-event limit, eventless rows, the missing skill, read-only wording, and the invalid limit.
  - They cover cross-project and missing IDs.
  - The JSON key-order test includes both new fields.
  - The skills test asserts that `office-tidy` is in the list.

**2. `unslop` rule 9**

- **`skills/office-tidy/SKILL.md`:** clean. I grepped for em dashes, en dashes and parentheses and found none. The only hyphen hits are list bullets and compounds like "read-only" and "numbered-name", none used as a dash. Colons and backticked placeholders such as `<id>` are fine.
- **`README.md` addition:** clean. It has no dashes or parentheses.

**3. Findings**

- **LOW:** `src/session.ts:182` builds the `tidy_note` text with an em dash ("preview cap — inspect") and parentheses. Lines 180 and 183 have parentheses too. This is generated agent-facing output, not prose in `SKILL.md` or `README.md`, so it is outside the stated rule 9 scope. If you want the same style in the runtime strings, swap them for a colon or a period. Nothing breaks either way.
