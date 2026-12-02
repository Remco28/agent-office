# Review-loop ledger: agent-office post-usage audit improvements
*Kept by the review-loop skill. Safe to delete this folder once the work is done.*

Success question: Do the planned changes fix the verified defects from 12 weeks of real use without overcorrecting, adding unnecessary state or flags, or breaking any settled design rule?
Rules confirmed with: Frank (via AGENTS.md, docs/, and agent-office memories); open owner decisions listed for Frank before implementation.
Reviewing: a planned change, from `bfb0747ccc3486e31e5853bcd320ed57d3328944`; old bugs filed in: `office issues` / `BUGS.md` if any.

## Step 0 baseline (2026-12-01, `bfb0747`)
- `bun test`: 187 pass, 0 fail (701 expect calls across 19 files).
- `bun run typecheck`: clean (`tsc --noEmit`).
- Live DB read-only audit: 325 memories (0 missing embeddings), 315 work items (59 open), 1 open issue (#5), 1 gone project (`nj-hs-fencing`).

## Peer Pass 1 (Plan v1), 2026-12-01, `bfb0747`
Predictions: Critics will cut at least half of Group B as overcorrection (especially B3 FTS floor and B4 `--replaces`), and confirm A1–A4 with concrete CLI/test edge cases.
Cast:
- `pass1-critic-codex.md`: Codex `gpt-6.2-sol` (read-only fenced), got `PROBLEM.md` + `PLAN.md` + repo copy.
- `pass1-critic-claude.md`: Claude `claude-opus-5-5` (read-only fenced), got `PROBLEM.md` + `PLAN.md` + repo copy.
- `pass1-solver-claude.md`: Claude `claude-opus-5-5` (read-only fenced, blind), got `PROBLEM.md` + repo copy only (no `PLAN.md`).

| Finding | Reader (their rating) | Ours | From | How checked | Done |
|---|---|---|---|---|---|
| A1 missing CLI changes: `cli.ts:622` and `:715-719` omit `project`/`cwd_project` | Codex (HIGH), Claude critic (HIGH), Blind solver (HIGH) | HIGH | plan v1 gap | read `src/cli.ts:619-722` | fixed in PLAN-v2 (C1) |
| A1 breaks `tests/cli.test.ts:85` (`forget` outside repo) | Codex (HIGH), Blind solver | HIGH | plan v1 gap | read `tests/cli.test.ts` | fixed in PLAN-v2 (C1) |
| A1 refusal text mentioning `--project` could make cron bots blindly bypass the guard | Claude critic (MEDIUM), Blind solver | MEDIUM | plan v1 gap | read & agreed | fixed in PLAN-v2 (C1) |
| `POST /work/get` (`server.ts:451`) is also an unscoped read by ID | Blind solver | MEDIUM | old (related code path) | `rg work/get src/ tests/` — unused elsewhere | folded into PLAN-v2 (C1) |
| A2 `decideFix()` fallback `"nothing looks broken"` contradicts red alert on desk | Codex (LOW), Claude critic, Blind solver | MEDIUM | plan v1 gap | read `src/stats.ts:322-337`, `src/tui.ts:160-162` | fixed in PLAN-v2 (C2) |
| TUI `"office logs"` hint appears for non-embedder alerts | Blind solver | LOW | old (same code path) | read `src/tui.ts:146-148` | folded into PLAN-v2 (C2) |
| A3 per-project `< 10` threshold is unnecessary; `begin` should carry service/embedder warnings only | Claude critic, Blind solver (Codex: scoped count) | MEDIUM | plan v1 over-engineering | read `src/server.ts:242-245`, `tests/cli.test.ts:64` | simplified in PLAN-v2 (C3) |
| B1 duplicate `work open` dedup risks cross-agent reuse / breaks append-only | Codex (HIGH), Claude critic (DROP); Blind solver (same-author reuse) | OWNER DECISION | plan v1 tradeoff | verified `src/cli.ts:95` (no retries), `src/work.ts:90` | moved to Owner Decision O1 |
| B2 truncating `notices[].text` loses handoff details `work log` does not show | Codex (MEDIUM), Claude critic (DROP), Blind solver (LEAVE ALONE) | MEDIUM | plan v1 overcorrection | read `src/work.ts:26-39` | dropped in PLAN-v2 |
| B3 3-token FTS rule / `0.15` floor breaks "word evidence survives" and `docs/retrieval-floor.md` | Codex (HIGH), Claude critic (DROP), Blind solver (LEAVE ALONE) | HIGH | plan v1 overcorrection | read `tests/retrieval.test.ts:43`, `docs/retrieval-floor.md` | dropped in PLAN-v2 |
| B4 `--replaces` breaks read-before-correct and has SQLite max-ID reuse hazard; `0.80` claim on `#371/#373` unproven | Codex (HIGH), Claude critic (DROP), Blind solver (NON-CODE) | HIGH | plan v1 overcorrection | measured `cos(#371, #373) = 0.4419` on live DB! | dropped in PLAN-v2 |
| B5 `authorWarnings` (`session.ts:313`) and `help()` (`cli.ts:211`) also need update; orphaned comment at `cli.ts:416-419` | Codex (LOW), Claude critic, Blind solver | LOW | plan v1 gap | read `src/cli.ts:211,416-419`, `src/session.ts:313,569` | fixed in PLAN-v2 (C4) |
| B6 read counters reset on restart, mix calls; `/health` is what `status` reads | Claude critic (DROP), Blind solver (LEAVE ALONE), Codex (MEDIUM `/health`) | MEDIUM | plan v1 overcorrection | read `src/cli.ts:493`, `src/daemon.ts:39` | dropped in PLAN-v2 |
| B7 closing old items makes them prunable first; deleting `nj-hs-fencing` breaks written rule | Codex (HIGH), Claude critic | HIGH | plan v1 gap | read `src/work.ts:320`, `src/moves.ts:83` | moved to Owner Decision O2 |

What happened against predictions: Confirmed — critics killed B2, B3, B4, B6 cleanly and caught critical CLI/test gaps in A1 and the TUI/desk UX gap in A2.
Believed, and wrong:
- "A `0.80` near-duplicate warning on `remember` directly prevents the `#371`/`#373` stale-contradiction bug." Actual measured cosine similarity between `#371` and `#373` in live `memory.db` is `0.4419`.
- "`office work log` has the full trail so truncating `notices[].text` in `begin` is lossless." `listWork` returns only `last_note`, not earlier notes or close text.
- "`office status` reads `/status`." `cli.ts:494` calls `health()`, which hits `/health`.
- "Only `server.ts` needed scope enforcement for A1." `cli.ts:622` and `cli.ts:718` do not even send `project` or `cwd_project`.

## Peer Pass 2 (Plan v2), 2026-12-01, `bfb0747`
Predictions (written before checking): 0 HIGH findings; small contract/test details on C1 (`forget` / `/work/get`), C3 warning ordering, or C4 stderr warning.
Cast (fresh group):
- `pass2-critic-codex.md`: Codex `gpt-6.2-sol` (read-only fenced), got `PROBLEM.md` + `PLAN-v2.md` + repo copy.
- `pass2-critic-claude.md`: Claude `claude-sonnet-5-5` (read-only fenced), got `PROBLEM.md` + `PLAN-v2.md` + repo copy.

| Finding | Reader (their rating) | Ours | From | How checked | Done |
|---|---|---|---|---|---|
| C1 legacy `project IS NULL` memories are outside normal unscoped memory reads (global only); state explicitly / put exception to Frank | Codex (MEDIUM), Claude (note) | MEDIUM (owner call / explicit rule) | plan v2 | checked `src/scope.ts:342`, `tests/migration.test.ts:56`; live DB has 0 such rows | surfaced to Frank; keep unscoped cleanup exception documented |
| C1 preserve `/work/note` blank-text validation before ID lookup; `/work/get` returning `{work:null}` on mismatch avoids leaking existence | Codex (LOW), Claude (LOW) | LOW | plan v2 | read `src/work.ts:111`, `src/server.ts:425,451` | folded into implementation spec |
| C2 TUI log hint needs `snap.daemon.up` (stopped daemon also has `embedder: "down"`) | Codex (LOW) | LOW | plan v2 | read `src/stats.ts:339`, `src/tui.ts:146` | folded into implementation spec |
| C3 concatenating `serviceWarnings` first shifts missing-embeddings warning ahead of store warnings on desk | Codex (LOW), Claude (LOW) | LOW | plan v2 | read `src/stats.ts:241-317` | preserve existing desk order in `warningsFor()` |
| C4 check whitespace-only author (`!author?.trim()`); align stderr hedge text; clarify `forget` excluded (stores no author) | Codex (LOW), Claude (MEDIUM/LOW) | LOW | plan v2 | read `src/cli.ts:123`, `src/session.ts:58` | folded into implementation spec |
| C5 `get_dim()` can return `None` in newer sentence-transformers -> `int(get_dim() or 384)` | Codex (LOW), Claude (LOW) | LOW | plan v2 | checked `sidecar/embed.py:46` | folded into implementation spec |

What happened against predictions: Confirmed — 0 HIGH findings from both fresh readers; all findings were concrete contract polish. Plan converged and shrank; ready for Frank's sign-off before implementation.
Believed, and wrong:
- "`int(get_dim())` is safe if `get_embedding_dimension` is callable." Newer `sentence-transformers` can return `None`, which raises `TypeError` before the sidecar sends `ready`.
- "Checking `snap.embedder === 'down'` is enough for the TUI `office logs` hint." A stopped daemon also produces `embedder: "down"`; needs `snap.daemon.up && ...`.

## Fix Auditor (post-implementation), 2026-12-01
Cast: `fix-auditor-codex.md` — Codex `gpt-6.2-sol` (read-only fenced), got `DIFF.patch` + `PLAN-v2.md` + updated copy.
Result: **0 HIGH findings.** `C2`, `C4`, `C5` GONE; 1 MEDIUM + 4 LOW findings:

| Finding | Reader (their rating) | Ours | From | How checked | Done |
|---|---|---|---|---|---|
| C3 `server.ts` warnings path still called full `queryStore()` instead of only memory + missing-embedding counts | Codex (MEDIUM) | MEDIUM | pre-existing, left by C3 | read `src/server.ts:138`, `src/stats.ts:115` | fixed: added `countMissingEmbeddings(db)` and passed 2 counts |
| C1 malformed `/work/note` or `/work/close` JSON body could throw before `try` block | Codex (LOW) | LOW | new (C1) | read `src/server.ts:456-496` | fixed: wrapped full handlers in `try/catch` |
| C1 missing-memory `/forget` JSON included `scope_note` even when nothing happened | Codex (LOW) | LOW | new (C1) | read `src/server.ts:363` | fixed: omitted `scope_note` on `missing` |
| Missing test cases (unclaimed `work note`, `ALERT_COUNT` in `decideFix`) | Codex (LOW) | LOW | new | read `tests/cli.test.ts`, `tests/stats.test.ts` | fixed: added both cases |
| `begin --text` / `peek --text` does not print `warnings` | Codex (LOW) | LOW (declined: pre-existing, outside C3 scope) | old | read `src/cli.ts:322` | declined (old, out of scope) |

## Mistakes the next author will make
- Adding a new ID-based route in `src/server.ts` without calling `resolveScope()` and checking `project` match — every ID route for work or memories must stay scoped (only office-wide `issues` stay unscoped).
- Adding a new store-only warning or alert to `warningsFor()` and accidentally routing it into `begin`/`peek` briefings or `decideFix()`'s restart branch.
- Adding a second similarity floor or changing FTS `OR` matching without re-testing `tests/retrieval.test.ts` ("word evidence survives the floor") and `docs/retrieval-floor.md`.


