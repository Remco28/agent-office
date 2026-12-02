# Proposed Improvement Plan: Agent Office (2026-12-01)

This plan proposes specific changes (and explicit "do not change" candidates) in response to `PROBLEM.md`. It is written to be challenged by critics for overcorrection, unintended regressions, added complexity, or violations of existing design rules.

## Guiding questions for reviewers
- Which proposals fix real defects cleanly, and which ones overcorrect or undermine an original design rule that had a good reason?
- Which items are policy/owner decisions that should go to Frank rather than being decided unilaterally?
- Does each change make the system simpler and more truthful, or does it add state, flags, and edge cases?

---

## Group A: Proposed code fixes (high confidence)

### A1. Enforce project scope on `/work/note`, `/work/close`, and `/forget` (fixes P1 / Issue #5)
- **Original behavior:** `server.ts` routes `/work/note`, `/work/close`, and `/forget` look up the record by numeric `id` and mutate it without resolving or checking the caller's project scope.
- **Proposed change:**
  - Resolve caller scope (`project`, `cwd_project`) on `/work/note`, `/work/close`, and `/forget` the same way `/work/open` and `/remember` do (the CLI already has `declaredProject` and `detectCwdProject()`).
  - For `/work/note` and `/work/close`:
    - If `item.project !== null` and `scope.project !== item.project`, refuse with HTTP 400 naming both projects and telling the caller how to act intentionally (`--project <item.project>`).
    - If `item.project === null` (unclaimed work), allow when `scope.project === null`, or refuse when inside a specific project unless `--project` is not set? **Open edge case for critics:** should a caller inside a project be blocked from closing an unclaimed (`project = NULL`) work item, or allowed?
  - For `/forget`:
    - If `memory.scope === "project"` and `memory.project !== null` and `scope.project !== memory.project`, refuse with HTTP 400 naming both projects (passing `--project <memory.project>` explicitly succeeds, since `scope.project` then matches).
    - If `memory.scope === "global"`, allow from any project (global memories are in every project's scope).
    - If `memory.project === null` (legacy unattributed memories), allow when `scope.project === null` (or from anywhere? Open edge case for critics).
- **Risk to check:** Does refusing cross-project `note`/`close`/`forget` break any valid workflow (e.g., an agent or human cleaning up stale items in another repo)? With `--project <path>` matching `item.project`, intentional cleanup still works without adding a new `--force` flag.

### A2. Fix `decideFix()` in `src/stats.ts` (fixes P2)
- **Original behavior:** `decideFix()` returns `restart` whenever `snap.warnings.some((w) => w.level === "alert")`.
- **Proposed change:** Remove that catch-all restart branch. `decideFix()` already explicitly handles `!snap.daemon.up` (`start`), `embedder === "stuck" | "down"` (`restart`), and `walBytes >= WARN_WAL` (`checkpoint`). Data/store alerts (`ALERT_BYTES`, `ALERT_COUNT`, `ALERT_HOUR`, `ALERT_OPEN_WORK`) cannot be fixed by restarting the daemon and should return `{ action: "none", reason: "..." }` (or explain that they require human/store attention rather than a restart).
- **Risk to check:** Are there any daemon/embedder alerts NOT already caught by the first three `if` branches?

### A3. Scope open-work warning in `begin`/`peek` briefings (fixes P3)
- **Original behavior:** `server.ts:245` passes the global `warnings()` list (computed from all projects) into every project's briefing.
- **Proposed change:** Keep global `workOpen` warnings in `office status` and the TUI desk (`src/tui.ts`). In `begin`/`peek` briefings, compute the open-work warning against **the current project's open work count** (or omit the global `workOpen` warning from per-project briefings when the current project itself is below threshold, e.g., `< 10` open items). Keep daemon, embedder, DB-size, WAL, and write-rate warnings global in briefings because those affect every project.
- **Risk to check:** If every project has 2–3 stale open items (total 60 across 25 projects), nobody ever sees a warning in `begin`—only in `office` (the desk) or `office status`. Is that right (respecting the "briefing carries only its own project" rule), or will stale work silently pile up unseen?

### A4. Fix `sidecar/embed.py` deprecation warning + timestamp `office.log` (fixes P9 partial)
- **Proposed change:**
  - In `sidecar/embed.py:46`, check `get_embedding_dimension` before falling back to `get_sentence_embedding_dimension`.
  - Prefix daemon `console.error` lines in `src/server.ts` / `src/embed.ts` with ISO timestamps (`new Date().toISOString()`).
- **Risk to check:** Any tests asserting exact `office.log` string format?

---

## Group B: Tradeoff proposals (explicitly seeking critique against overcorrection)

### B1. Guard against rapid duplicate `work open` calls (addresses P4)
- **Observed problem:** Identical `(project, title)` work items opened 1.7–3.2 seconds apart (`backup-monitor` 17 times, `dogspeak` once), leaving the first one orphaned open forever.
- **Options:**
  - **Option 1 (dedup window):** If `openWork()` sees an already-open item with the exact same `project` and `title` opened within the last 60 seconds, return the existing item (with a note/flag like `reused: true`) instead of inserting a second row.
  - **Option 2 (refuse duplicate open title):** Refuse `work open` if an identical open title already exists in the same project (any age), returning the existing ID.
  - **Option 3 (do nothing in `agent-office`):** Leave `openWork()` strictly append-only; fix `backup-monitor`'s cron script in its own repo and accept rare double-calls as human/agent cleanup.
- **Tentative preference:** Option 1 (short 60s idempotency window) or Option 3? Critics: does Option 1 violate append-only / simplicity, or is idempotency on retry genuinely good?

### B2. Briefing payload size (~31 KB / ~7.8k tokens per `begin`) (addresses P5)
- **Original rationale:** Commit `48646ea` intentionally put project data first and global `skills`/`tools` last so truncation wouldn't hide the handoff. `README.md` says tools are always loaded from the DB. `skills.ts` says `begin` lists skills so harnesses without native skill loading (Hermes, Grok, OpenCode) still see them.
- **Options:**
  - **Option 1 (slim fields only, keep all sections):** Keep `tools` and `skills` in `begin`, but:
    - In `begin`'s `tools` list, include `name`, `summary`, `usage` and omit verbose `notes` (or cap `notes` length), keeping full `notes` in `office tools`.
    - Truncate long `notices[].text` (e.g., > 400 chars) in `begin` since `office work log` has the full trail.
    - Keep `skills` intact so non-native harnesses aren't broken.
  - **Option 2 (do not change briefing schema):** Accept ~31 KB (~7.8k tokens) as negligible against 200k–1M context windows, and just prune verbose historical `notes` from the live `tools` rows (e.g., `opencode`'s Oct 29 note).
- **Tentative preference:** Need peer judgment — is Option 1 worth touching `Briefing`, or is Option 2 cleaner?

### B3. FTS `OR` false positives vs "word evidence survives the floor" (addresses P6)
- **Original rationale:** `tests/retrieval.test.ts` explicitly requires `"deploy checkout"` to match `"checkout rate limit is 60/min"` with `similarity = 0` (`via: "fts"`), so exact identifiers / terms work even when embeddings disagree or the embedder is down.
- **Options:**
  - **Option 1 (expand stopwords + AND-before-OR fallback in FTS):** Add high-frequency generic verbs/nouns (`make`, `work`, `use`, `get`, `set`, `run`, `new`, `add`, `need`, `want`, `good`, `way`, `thing`) to `STOPWORDS`. Wait: what about `"quantum computing banana smoothie"` matching `"computers"`? Even with stopwords, 1-of-4 token `OR` still matches `"computers"`. If FTS requires `AND` first and falls back to `OR` only when `< limit`, wait — `"quantum computing banana smoothie"` would STILL fall back to `OR` and match `"computers"`!
  - **Option 2 (for multi-token queries of >=3 tokens, require >=2 matching tokens in FTS OR vector similarity >= 0.15 when embedder is ready):** Preserves 1–2 word queries like `"deploy checkout"` (`similarity = 0`) and embedder-down mode, while eliminating single stray stem matches (`"computing"` in a 4-word query, `"make"` in a 6-word query).
  - **Option 3 (do nothing to FTS):** Leave `memory.ts` and `skill-search.ts` alone; accept occasional low-similarity FTS tail hits since `fts+vector` hits already rank above `fts`-only hits via RRF.
- **Tentative preference:** Need peer judgment — is Option 2 clean and safe, or fragile over-tuning?

### B4. Memory supersession (`--replaces <id>`) and anti-bloat hints (addresses P7)
- **Original rationale:** Commit `48646ea` (2026-11-14) deliberately made `forget` return the deleted memory + `FORGOTTEN_NOTE` so the agent reads what was believed before writing the correction.
- **Options:**
  - **Option 1 (add `remember --replaces <id>` + soft near-duplicate/length warning):** Atomic forget+remember in one command (still returning `forgotten` in JSON), plus a non-blocking `note` on `remember` if content > 600 chars or an existing in-project memory has cosine similarity >= 0.80 (listing its `#id` so the agent notices it may be duplicating or superseding an existing memory).
  - **Option 2 (soft warning only, no `--replaces` flag):** Keep `forget` + `remember` as two commands (no new CLI flag/API surface), and only return a non-blocking `similar_memories` / `note` on `remember` when an existing memory in scope has `sim >= 0.80` (so agents notice stale/duplicate memories like `#371` when writing `#373`).
  - **Option 3 (do nothing in code):** Treat changelog memories as an agent discipline / prompt issue, not a tool feature.
- **Tentative preference:** Option 2 looks minimal and zero-breaking, while directly preventing the `#371`/`#373` stale-contradiction bug! Critics: challenge this!

### B5. `export OFFICE_AUTHOR` wording in `identity_note` and `AGENTS.md` init section (addresses P8)
- **Observed problem:** Stateless agent shells drop `export OFFICE_AUTHOR=...`, leading to ~10% unsigned work events.
- **Cost:** Changing the init section in `src/init.ts` + `AGENTS.md` marks all ~38 repos stale on next `begin`. Changing ONLY `identity_note` in `src/session.ts` costs zero repo churn.
- **Options:**
  - **Option 1:** Update `identity_note` in `src/session.ts` only (emphasize `--by <name>` on every call; note `export` only works in a persistent shell), and leave `src/init.ts` / `AGENTS.md` untouched until there is a bigger reason to refresh 38 repos.
  - **Option 2:** Update both `identity_note` and `src/init.ts` / `AGENTS.md` (and maybe fold in any guidance from open work `#107` if Frank wants).
- **Tentative preference:** Option 1 avoids churning 38 repos for one parenthetical.

### B6. Read-side observability (`context`/`search` counts) (addresses P9)
- **Hard constraint:** `AGENTS.md` says *"Reads never write."* So read counters MUST NOT write to SQLite.
- **Options:**
  - **Option 1 (in-memory daemon counters only):** Track `reads: { begin, peek, context, context_empty, search, search_empty }` in memory in `src/server.ts` and expose them in `/status` (resets on daemon restart, zero DB writes).
  - **Option 2 (do nothing):** Do not add telemetry state to the daemon at all.

### B7. Operational / non-code hygiene (addresses P4 / P10)
- **Not code changes in `agent-office`:**
  - Closing the ~50 stale/finished open work items (including `#4`, `#56`, `#120` in `agent-office`, `#8` in `keydo`, and the 17 orphaned `backup-monitor` items) — **ask Frank first** before bulk-closing records in other projects or deleting `nj-hs-fencing` state!
  - Fixing `backup-monitor`'s cron script belongs in `~/Projects/backup-monitor` (separate agent, separate repo — per "One agent, one repository").
  - Trimming verbose historical notes in `tools` (`opencode`, `resvg`, etc.) is a simple `office tools add` data edit, not a code change.
  - Work log cross-agent handoff rate (1%): accept as natural usage (sessions read `notices` rather than appending to each other's items) rather than trying to force multi-author work items in code.
