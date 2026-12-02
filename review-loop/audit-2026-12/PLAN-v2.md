# Revised Plan (v2): Agent Office Improvements (2026-12-01)

Revised after Pass 1 peer review (`pass1-critic-codex.md`, `pass1-critic-claude.md`, `pass1-solver-claude.md`). The plan got substantially smaller: four Group B proposals were dropped as overcorrections or deferred as owner decisions.

## Dropped from v1 (do not change in code)
- **B2 (Briefing truncation / schema trimming):** `48646ea` already puts project material first; truncating `notices[].text` risks losing handoff details that `work log` does not show; `skills` are needed for non-native harnesses; 7.8k tokens is modest. Shortening verbose `tools.notes` is a live DB edit, not a code change.
- **B3 (FTS 3-token rule / secondary `0.15` floor):** Directly violates `"word evidence survives the floor"` (`tests/retrieval.test.ts:43`), hurts long `office context "<task>"` queries where a single distinctive term is the signal, and adds a second uncalibrated model-dependent floor (`docs/retrieval-floor.md`).
- **B4 (`remember --replaces <id>` + 600-char / `0.80` similarity hints):** `--replaces` breaks the read-before-correct design of `forget` (`48646ea`) and introduces a SQLite max-ID reuse hazard; measured `cos(#371, #373) = 0.4419`, so `0.80` would not have prevented the reported contradiction.
- **B6 (Read counters):** Fragmentary in-memory state resets on every daemon restart and mixes human/test calls; DB logging would violate "Reads never write."

## Deferred to Frank (owner decisions — not in this change)
- **O1 (Duplicate `work open`, v1 B1):** Reviewers split 2–1 against changing `openWork()` (Codex & Claude critics: leave append-only, fix `backup-monitor` in its own repo; Blind solver: same-project + trimmed-title + same-author open reuse). Putting to Frank before deciding.
- **O2 (Operational cleanup, v1 B7):** Bulk-closing ~50 stale/orphaned open work items (noting that closing makes old items like `keydo #8` eligible for oldest-first `pruneLog()`), handling gone project `~/Projects/nj-hs-fencing` (design rule says the office never deletes it), trimming verbose `tools.notes`, and optionally adding 3–4 generic verbs (`make`, `get`, `want`, `need`) to `STOPWORDS`.

---

## Surviving Changes (C1–C5)

### C1. Enforce project scope on ID-based work and memory calls (fixes P1 / Issue #5)
**Rule:** A read or write by ID reaches only records in the caller's read scope (`AGENTS.md` Design rules, added outside the init markers in `unslop` style).

1. **CLI (`src/cli.ts`):**
   - On `forget` (`cli.ts:622`) and `work note|close` (`cli.ts:715-719`), send `project: declaredProject(opts)`, `cwd_project: detectCwdProject()`, and `author: declaredAuthor(opts)`.
   - Call `printScopeNote(data)` on those responses (matching `work open` and `remember`).
2. **Server — Work (`src/server.ts` `/work/note`, `/work/close`, `/work/get`):**
   - Resolve `scope = resolveScope(db, { project, author, cwdProject })`.
   - Look up `item = getWork(db, id)`. If missing:
     - `/work/get`: return `{ work: null }` (preserving shape).
     - `/work/note` and `/work/close`: existing `no work #<id>` 400 error.
   - Check scope: allowed iff `item.project === scope.project` (so `null === null` allows unscoped callers to read/note/close unclaimed work, and blocks project callers from touching unclaimed or other-project items).
   - On mismatch:
     - `/work/note` and `/work/close`: return HTTP 400 with `{ error: ... }` naming both projects (`item.project ?? "unclaimed"` vs `scope.project ?? "no project"`) and stating `"One agent works in one repository; leave it for an agent there, or tell the human"`. Do NOT tell the caller to retry with `--project` in the error text (so automated callers like cron bots do not blindly bypass the guard; explicit `--project <path>` still works intentionally for human/admin cleanup and emits `scope_note`).
     - `/work/get`: return HTTP 400 with the same scope mismatch message (nothing in CLI or tests currently calls `/work/get`).
   - Pass `scope.author` (already normalized) into `noteWork`/`closeWork` and include `scope_note: scope.scope_note` in the JSON reply.
   - Keep `noteWork`/`closeWork` signatures in `src/work.ts` unchanged so unit tests stay untouched.
   - Do **not** scope `/issues/note`, `/issues/close`, or `/issues/get` (issues are intentionally office-wide).
3. **Server & Memory — Forget (`src/server.ts` `/forget`, `src/memory.ts`):**
   - Resolve `scope = resolveScope(db, { project, author, cwdProject })`.
   - Add a helper (or synchronous lookup+delete inside one SQLite transaction / `forgetMemoryInScope(db, id, scope.project)`) that:
     - Looks up the memory by `id`. If not found -> existing `{ ok: false, id, forgotten: null, note: null }` (CLI prints `no memory #<id>` and exits 1).
     - Allowed iff `row.scope === "global" || row.project === scope.project` (check `scope === "global"` first, so global memories stay forgettable from any project per `globalMemoryNote`; legacy `scope = "project"` with `project IS NULL` is forgettable only when `scope.project === null`).
     - If out of scope -> delete nothing, return HTTP 400 naming both projects with the same `"One agent works in one repository..."` message.
     - If allowed -> delete and return existing `{ ok: true, id, forgotten, note: FORGOTTEN_NOTE, scope_note: scope.scope_note }`.
4. **Tests:**
   - Update `tests/cli.test.ts:85` (`forget` test currently runs outside a repo and deletes a `/p/alpha` memory; pass `--project /p/alpha`).
   - Add tests covering: cross-project `work note`, `work close`, `work get`, and `forget` refused (event count / memory untouched, error names owner); unclaimed work note/close allowed unscoped and refused inside a project; global memory forget allowed from any project; legacy null-project memory forget allowed unscoped and refused inside a project; worktree shares main checkout's scope and succeeds; explicit `--project <owner>` succeeds with `scope_note`.

### C2. Fix `decideFix()` and TUI alert hint (fixes P2)
1. **`src/stats.ts` (`decideFix`):**
   - Delete the catch-all `if (snap.warnings.some((w) => w.level === "alert")) return { action: "restart", ... }` branch (`stats.ts:333-335`).
   - Replace it with: if `snap.warnings.some((w) => w.level === "alert")`, return `{ action: "none", reason: "no automatic fix for this alert — see Look at" }` (so the TUI desk never displays `"nothing looks broken"` right below a red alert).
   - Keep `start` -> `restart` (embedder stuck/down) -> `checkpoint` (WAL) precedence unchanged.
2. **`src/tui.ts:146-148`:**
   - Show `office logs — the daemon's own side of it` only when `snap.embedder === "stuck" || snap.embedder === "down"` (not for store-only alerts like 75 open work items).
3. **Tests (`tests/stats.test.ts`):**
   - Add regression tests: store-only alerts (`workOpen >= ALERT_OPEN_WORK`, `memories >= ALERT_COUNT`) with a healthy daemon/embedder return `{ action: "none" }` with a non-"nothing looks broken" reason.

### C3. Keep `begin`/`peek` `warnings` to service and embedder health (fixes P3)
1. **`src/stats.ts`:**
   - Extract `serviceWarnings(input: { daemonUp, embedder, embedderError?, missingEmbeddings?, memories? }): Warning[]` containing:
     - daemon down
     - embedder stuck / loading / down (quoting `embedderError`)
     - `memories >= 10 && missingEmbeddings / memories >= 0.5 && embedder !== "loading"` (because that also means search is FTS-only)
   - Implement `warningsFor(input)` as `[...serviceWarnings(...), ...storeWarnings(...)]` so the desk (`tui.ts`) and all existing `stats.test.ts` expectations stay identical.
2. **`src/server.ts` (`/begin`):**
   - Compute `briefingWarnings()` using `serviceWarnings()` (only needs `embedderState`, `embedder.lastError`, and lightweight memory/missing-embedding counts — no `fileStats()` or full `queryStore()` on every `begin`).
   - Keep the `warnings` key at the same early position in the `/begin` JSON response (`tests/cli.test.ts:64`).
   - Do not add a per-project open-work threshold (`open_work` in the briefing already surfaces the current project's open items).
3. **Tests:**
   - Add a test confirming `/begin` warnings include embedder problems and exclude global open-work / DB-size warnings, while `warningsFor()` still emits them for the desk.

### C4. Fix stateless-shell `OFFICE_AUTHOR` wording and warn on unsigned writes (fixes P8)
1. **Runtime messages and CLI help (no change to `src/init.ts` or `AGENTS.md`'s init section — zero churn across ~38 repos):**
   - `src/session.ts:569` (`identity_note`): lead with `pass --by ${scope.author} on every call` and qualify `(or export OFFICE_AUTHOR=${scope.author} if your shell keeps env vars between commands); begin with that name again to resume`. (Keeps `--by ${scope.author}` substring checked by `tests/review.test.ts:96`.)
   - `src/session.ts:313` (`authorWarnings`): `no --by declared, so what you write is unsigned. Pass --by <agent> on each call (or set OFFICE_AUTHOR in a persistent shell).`
   - `src/cli.ts:211` (`help()`): reword `Export OFFICE_AUTHOR instead of repeating the flag.` to `Pass --by on each command (export OFFICE_AUTHOR only carries over in a persistent shell).`
2. **Unsigned write stderr warning (`src/cli.ts`):**
   - Remove the orphaned docstring at `src/cli.ts:416-419`.
   - On write commands (`remember`, `work open|note|close`, `issue open|note|close`), when `declaredAuthor(opts)` is null, write one warning line to stderr: `warn: unsigned write — pass --by <name> on each command (export OFFICE_AUTHOR does not carry over in fresh shells)\n`.
   - **Check for Pass 2 critic:** verify whether any existing test in `tests/cli.test.ts` asserts empty stderr on an unsigned write command!

### C5. Clear `sidecar/embed.py` deprecation warning and timestamp `office.log` (fixes P9 partial)
1. **`sidecar/embed.py:46`:**
   - Use `get_dim = getattr(model, "get_embedding_dimension", None) or getattr(model, "get_sentence_embedding_dimension", None); dim = int(get_dim()) if callable(get_dim) else 384`.
2. **Timestamps in `office.log` (never in JSONL protocol or `embedder_error`):**
   - `src/server.ts:514`: `${startedAt} office listening on 127.0.0.1:${server.port} (pid ${process.pid})`.
   - `src/embed.ts:105`: `${new Date().toISOString()} office embedder: ${lastError}`.
   - `sidecar/embed.py:13` (`log()`): prefix stderr message with UTC ISO timestamp (`datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")`).
