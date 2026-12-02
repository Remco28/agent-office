# Problem Statement: Agent Office Audit (2026-12-01)

This document records observed behavior from ~12 weeks of real use of `agent-office` on Linux (`frank-HP-EliteDesk-800-G5-Desktop-Mini`, Ubuntu, 31 GB RAM) as of commit `bfb0747`. It states evidence, constraints, and existing design rules only — no solutions.

## How it is actually used

- Linux only (Frank decided 2026-11-26: never runs on Windows).
- ~38 active repositories under `~/Projects`.
- Agents come from Claude Code (`claude`), Antigravity (`antigravity`), Codex (`codex`), and a daily Hermes cron job (`hermes-cron-*` / `cron-backup-watch-*`) in `~/Projects/backup-monitor`.
- Database (`~/.local/share/agent-office/memory.db`): 2.2 MB total, 325 memories (184 added in the last 30 days, 0 missing embeddings), 315 work items (59 open, 256 closed), 1,503 work events (616,303 log chars vs 1,000,000 `OFFICE_LOG_CAP`), 12 tools, 115 rows in `session_state` (pruned at 30 days), 1 open issue (`#5`), 1 gone project (`~/Projects/nj-hs-fencing`).
- Daemon footprint: ~66 MB Bun + ~500 MB Python (`all-MiniLM-L6-v2` via `sentence_transformers`).
- Baseline checks: `bun test` passes 187/187; `bun run typecheck` passes cleanly.

## Existing design rules and settled decisions (from `AGENTS.md`, `docs/`, and memories)

1. **One agent, one repository.** An agent works in the repository where it started.
2. **The folder is the project.** A command's project is `--project` / `OFFICE_PROJECT`, else the git repo it runs in, else none.
3. **Nothing is decided from memory.** `session_state` never decides where a later command files anything.
4. **Scoping is a rule, not a default.** With no project, reads return only global memories plus a note explaining why.
5. **A briefing carries only its own project** (Frank, 2026-10-27, commit `8cae729`). Everywhere-memories are limited to universal rules.
6. **Nothing is filed where no read can find it.** Memories with no project and not `--global` are refused; unclaimed work is shown only to unscoped callers.
7. **The work log is append-only.** Done is derived from a `close` event, never a stored status. Pruning drops oldest *closed* work only; open work is never pruned.
8. **An empty result is real.** Retrieval never lowers the relevance floor to find something. At the same time, `tests/retrieval.test.ts` explicitly tests *"word evidence survives the floor"* (`similarity = 0` still returns a hit when a query word is present in the text).
9. **Reads never write.** `peek`, `context`, `search`, `work`, `list`, `status`, `tools`, `skills` leave the database and session check-in marks untouched.
10. **The startup section is a copy, and only `office init` changes it.** Changing the wording in `src/init.ts` / `AGENTS.md` marks every existing repo's copy stale (`section_note` on next `begin`), prompting `office init` diffs across ~38 repos.
11. **Briefing order (commit `48646ea`, 2026-11-14):** Project material comes first (`open_work`, `notices`, `memories`), then `issues`, `preferences`, `skills`, `tools`. `forget` returns the deleted memory so a correction can quote what was believed before.
12. **Skills format:** `skills/<name>/SKILL.md` is loaded natively by Claude Code and Codex via `.claude/skills` and `.agents/skills`, and also listed in `office begin` so harnesses without native skill loading (e.g., Hermes, Grok, OpenCode) still discover them.
13. **Doc style (Frank, 2026-11-13):** `README.md`, `AGENTS.md` outside the init section, `docs/`, and `skills/` prose follow `skills/unslop` strictly (no em dashes, en dashes, or parentheses in prose).

## Observed issues and friction in real use

### P1. Cross-project write leaks on ID-based mutations (Open Issue #5)
- `POST /work/note`, `POST /work/close`, and `POST /forget` in `src/server.ts` operate on numeric IDs without checking the caller's project scope.
- Real incident (Issue `#5`, open since 2026-11-09): `hermes-cron-1076` (running in `backup-monitor`) added a note to and closed `teamremco_homepage`'s in-progress work item `#115` with its own daily backup-poll message.

### P2. `decideFix()` recommends daemon restart for non-daemon alerts
- `src/stats.ts:333-335` returns `{ action: "restart", reason: "an alert is showing" }` for *any* `level === "alert"` warning, including `ALERT_OPEN_WORK` (75 open work items), `ALERT_COUNT` (10,000 memories), `ALERT_BYTES` (200 MB DB), and `ALERT_HOUR` (300 writes/hr). Restarting the daemon cannot fix any of those.
- Currently at 59 open work items (16 away from triggering `ALERT_OPEN_WORK`).

### P3. Briefing warnings leak global open-work counts into single-project briefings
- `src/server.ts:245` attaches global `warnings()` to every `office begin` / `office peek`.
- An agent checking into `agent-office` (4 open items) or `fencing-visuals` (1 open item) is warned `"59 pieces of work are open — close the ones that are done"` — items from other projects it cannot see or close.

### P4. Stale open work & rapid duplicate `work open` calls
- 59 of 315 work items are open. 50 of 59 (85%) are either untouched for >14 days (33, many whose last note says "deployed", "pushed", or "completed") or orphaned `backup-monitor` cron polls (17). Only 2 items were touched in the last 3 days.
- Rapid duplicate opens happened repeatedly in real use: `backup-monitor` opened `#314` and `#315` 2.85 seconds apart (same title, both `author=None`), closed `#315`, left `#314` open; same on `#299/#300` (3.17s apart) and 15 other days. `dogspeak` under `claude-4956` also opened `#269` and `#270` 1.78s apart with the exact same title, closed `#270`, and left `#269` open.
- Open items hold 363,406 of 616,303 total `log_chars` (59%). A single open item (`#8` in `keydo`, Oct 13, 402 events) holds 225,449 chars (36.6% of the entire log). Because `pruneLog()` never drops open work, ancient unclosed items permanently eat the 1,000,000-char cap.

### P5. Briefing payload size (~28–33 KB / ~7–8k tokens per check-in)
- Measured via `office peek` across active repos: 27.8 KB to 33.3 KB per briefing.
- Example (`fencing-visuals`, 33.3 KB): `notices` 8.1 KB, `tools` 6.1 KB (several entries have long multi-sentence `notes`), `skills` 4.8 KB, `memories` 4.8 KB, `preferences` 3.5 KB, `open_work` + `sessions` + JSON overhead 6.0 KB.
- ~14.4 KB (~43%) is identical global data (`tools`, `skills`, `preferences`) sent on every check-in. In `vote_2026` on Nov 3, 20+ agents checked in over one afternoon.

### P6. FTS `OR` false positives in `office context` / `office search`
- `src/memory.ts:274-277` joins all non-stopword query tokens with `OR`, and keeps all FTS hits even when vector similarity is near zero.
- Real tests against the live store:
  - `"quantum computing banana smoothie"` (in `agent-office`) returned memory `#231` (`via=fts, sim=0.0604`) because `"computing"` Porter-stemmed to match `"computers"`.
  - `"how to make an installer uninstall cleanly"` returned global memory `#284` (T3 Code HTML formatting, `via=fts, sim=-0.0046`) because `"make"` matched `"makes"`, and `skill-search.ts` returned `desktop-polish` (`via=words, sim=0.0521`) on `"make"`.
  - `"how do controls drag drop work"` returned `desktop-polish` and `models` skills (`via=words, sim=0.07–0.10`) on `"work"`.

### P7. Superseded / stale memories and changelog-style memory bloat
- Searching `"lint knee touch"` in `fencing-visuals` returned `#371` (*"fv.mjs lint and the Studio knee badge can't fail today"*, `sim=0.5456`) as hit `#1`, even though `#373` (*"fv lint/benchmark can now fail for real (v5.6)"*) was saved hours later the same day. `#371` was never forgotten.
- Roughly 20% of November memories (36/184) are multi-hundred-char progress/changelog dumps (e.g., `"Foundry v6.0 Waves 1-3 completed... unpushed"`, up to 1,037 chars), crowding out durable decisions in `begin`'s 6-memory cap.

### P8. Unsigned writes from stateless shells (~10% of Nov work events, ~5% of Nov memories)
- `AGENTS.md` and `identity_note` suggest `pass --by <name> on every call (or export OFFICE_AUTHOR=<name>)`.
- Many agent shell tools (Claude Bash, Antigravity `run_command`, etc.) run each command in a fresh shell where `export` does not persist across calls, causing agents to silently write `author = NULL`.

### P9. Read-side observability gap & log hygiene
- There is no visibility into how often `office context` or `office search` are actually called or whether they return hits vs empty (only writes appear in `memory.db`).
- `sidecar/embed.py:46` emits a `FutureWarning` (`get_sentence_embedding_dimension` renamed to `get_embedding_dimension`) on every daemon start (33 times in `office.log`).
- `office.log` lines have no timestamps (34 daemon starts logged with no dates).

### P10. Work log cross-agent handoff reality
- In the last 30 days (192 work items), 87% of closed items were opened and closed by the same author within 2 hours, 57% had zero notes, and only 2 items (1.0%) were touched by more than one author. (Fresh sessions still see recent closed/open activity in `begin`'s `notices`.)
