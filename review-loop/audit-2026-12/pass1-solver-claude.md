# agent-office audit: which of P1–P10 need code changes

**Verdict:** Five issues need code: P1, P2, P3, P4 (the duplicate opens only) and P8, plus two one-line changes for P9. P5, P6, P7 and P10 should be left alone or handled by hand. All the fixes are small, and none adds a column, a table, a flag or remembered state. I read the code and tests but ran nothing; these are designs, not code.

| # | Classification | One line |
|---|---|---|
| P1 | **FIX IN CODE** | Note, close and forget by ID never check the caller's project, and the CLI doesn't even send one. |
| P2 | **FIX IN CODE** | Delete the branch that sends every alert to "restart". |
| P3 | **FIX IN CODE** | `begin`/`peek` should carry only embedder warnings, not machine-wide store warnings. |
| P4 | **FIX IN CODE** for duplicate opens; **NON-CODE** for stale items and the log cap | Opening a title that is already open should return the existing item. Old items need a one-time cleanup. |
| P5 | **LEAVE ALONE**, plus some tool notes to shorten by hand | The size comes from the briefing-order rule doing its job. |
| P6 | **LEAVE ALONE**, or **ASK THE HUMAN** to revisit | It conflicts directly with a tested owner rule. |
| P7 | **NON-CODE / OPERATIONAL** | The guidance already forbids this. It needs a cleanup, not a feature. |
| P8 | **FIX IN CODE**, text and stderr only | The CLI's own help tells agents to rely on `export`. |
| P9 | **FIX IN CODE** for the warning and the timestamp; **LEAVE ALONE** for read metrics | Logging reads into the database would break "reads never write". |
| P10 | **LEAVE ALONE** | It is information, not a defect. It argues against building more handoff machinery. |

---

## P1. Cross-project note, close and forget: FIX IN CODE

**What is wrong:**
- The CLI sends only `{id, text, author}` for `work note|close` (`cli.ts:715-719`) and only `{id}` for `forget` (`cli.ts:622`).
- The server never resolves scope for these routes (`server.ts:332-338`, `425-449`).
- So nothing could stop `hermes-cron-1076`. This breaks "Scoping is a rule" and "One agent, one repository" on the write side, even though every read is scoped.

**Rule to adopt:** a write by number reaches only what this caller's own scoped read could return. That mirrors rule 6 and needs no new state.

**Design:**
1. **`cli.ts`.** For `work note|close` and `forget`, also send `project: declaredProject(opts)` and `cwd_project: detectCwdProject()`, and call `printScopeNote(data)`. This uses the same helpers as `work open`.
2. **`/work/note` and `/work/close` in `server.ts`:**
   - Call `resolveScope(db, {project, author, cwdProject})`, then `getWork(db, id)`.
   - Refuse with a 400 and write nothing if `item.project !== scope.project`. Null equals null, so the unclaimed case falls out on its own.
   - Use the resolved `scope.author` as the signature, as `work open` already does.
   - Example error: `work #115 belongs to <path>, not <this project>. One agent works in one repository; leave it for an agent there, or tell the human`.
   - Keep the check in the route, not in `noteWork`/`closeWork`. About ten unit tests call those directly and need no change.
3. **`/forget` and `memory.ts`:**
   - Allow the delete only `WHERE id = ? AND (scope = 'global' OR project IS ?)`, with the caller's project as the parameter.
   - Global memories stay forgettable from anywhere. `globalMemoryNote` tells the writer to `office forget <id>` from wherever it is, so this must keep working.
   - An unscoped caller can forget project-less legacy memories, which nobody owns.
   - When the delete matches nothing but the row exists, return an error naming the owning project instead of "no memory".

**Edge cases:**
- Worktrees share the main checkout's key (`detectCwdProject` returns `repoRoot`), so they pass.
- A gone project such as `nj-hs-fencing`: `--project <old path>` normalizes to the stored key, so a human can still close its items from anywhere, and the scope note warns.
- Unclaimed items can be closed only by unscoped callers, which matches rule 6.
- Issues are deliberately office-wide (`issues.ts:149`). **Do not** scope `issue note|close`.
- No `--force` flag. Declaring `--project` already is the explicit, visible way through.

**Tests:**
- Update `tests/cli.test.ts:87`. It forgets an `/p/alpha` memory from a folder that is not a repository, so it needs `--project /p/alpha`.
- Add refusal tests for a note, a close and a forget from another project, checking that the event count is unchanged and the error names the owner.
- Add an allowed case for an unclaimed item from an unscoped caller, and for a global forget from any project.

**Docs:** add the rule to `REPO-AGENTS.md` Design rules, which is *outside* the init markers, so no repository's copy goes stale. Write it to `unslop` style. Leave the startup section alone.

## P2. `decideFix` restarts for any alert: FIX IN CODE

After the embedder and WAL branches, the only alerts left are database size, memory count, writes per hour and open work. A restart fixes none of them.

It is worse than wasted effort. Once open work reaches 75, the alert never clears, so pressing `f` restarts the daemon every time. During the 45 seconds the model is loading, that also kills the load in progress.

**Design:**
- Delete `stats.ts:333-335`.
- When an alert is showing and nothing above applies, return `{action: "none", reason: "no automatic fix for this; see Look at"}`.
- Small related fix: `tui.ts:146-148` adds "office logs — the daemon's own side of it" under *any* alert. Show that hint only when the embedder is stuck or down.

**Test:** in `stats.test.ts`, an open-work alert with a ready embedder should give `none`.

## P3. Machine-wide store warnings in a project's briefing: FIX IN CODE

The comment at `server.ts:242-243` says warnings ride near the top of `begin` so that a reader who cuts the briefing short still learns the **embedder is down**. That is the only reason they are there. A machine-wide open-work count ("59 open, close the ones that are done") breaks "a briefing carries only its own project", and the agent cannot act on it.

The advice may even have *invited* P1-style closes of other projects' items.

**Design:**
- Split the start of `warningsFor` into `serviceWarnings({daemonUp, embedder, embedderError})`, covering daemon down and embedder stuck, loading or down.
- Keep `warningsFor = [...serviceWarnings, ...store warnings]`, so the desk and the existing tests are unchanged.
- In `server.ts`, `begin` uses `serviceWarnings` plus the warning for more than half of memories having no embedding, since that also means "only exact words match".
- Keep the `warnings` key, even when it is empty. `cli.test.ts:64` checks its position.
- Side benefit: `begin` no longer calls `fileStats` and `queryStore` on every check-in.

**Rejected:** a per-project open-work warning. The `open_work` list already is that signal.

The same cleanup could also drop `store.work_open` and `store.memories` from the briefing (`session.ts:611-623`). They are machine-wide counts with no advice attached, so this is optional.

## P4. Duplicate opens: FIX IN CODE. Stale items and the log cap: NON-CODE

**Duplicate opens.** The 17 orphaned `backup-monitor` items match the 17 duplicate-open days exactly (#314/#315, #299/#300 and 15 others), so duplicates are the main source of orphans.

**Design:** in `/work/open`, before inserting, look for an item with the same project, trimmed title and author (comparing with `IS`, so two unsigned opens match), and no close event. If one exists, return it instead of creating a new one, with `existing: true` and a note: `#N with this title is already open here since <date>; use that one`.
- No time window is needed. If yesterday's cron item is closed, today's open creates a new one. If it was left open, today's close lands on it, so the orphans clear themselves.
- Matching the author keeps one agent from silently joining another agent's similarly titled work.
- Nothing is appended, so the log stays append-only, and no schema changes.
- Put the lookup in a `work.ts` helper so `openWork`'s signature and its tests are untouched.

**Stale items and the cap.** Never auto-close or prune open work. That would be the office deciding "done", which breaks rule 7, and dropping events from open items breaks "append-only". The fix is operational:
- Have an agent in each project, or the human, review and close the 33 stale items.
- Above all, read and close `keydo` #8. It holds 402 events and 36.6% of the cap.

## P5. Briefing is about 30 KB: LEAVE ALONE

- The briefing puts global material last on purpose (rule 11), so truncation drops tools and skills first.
- Listing skills is required for harnesses that don't load them natively (rule 12).
- Sending "only what changed since you were last here" would add per-reader state, which is an overcorrection.
- About 8k tokens per check-in fits comfortably in current context windows.

Operational step: shorten the long `notes` on the few tools by re-running `office tools add <name> --note "<shorter>"`. The text view already omits notes.

## P6. Word-match false positives: LEAVE ALONE, or ASK THE HUMAN

- "Word evidence survives the floor" is an owner decision pinned by `retrieval.test.ts:43`.
- Porter stemming is part of the schema (`db.ts:104`). Removing it means rebuilding the FTS index and losing matches like deploy/deployed.
- Any minimum similarity for word hits contradicts that test.
- The bad examples came from deliberately nonsensical probe queries. The cost is one stray hit, and `via` and `similarity` are already returned so an agent can discount it.
- If Frank wants to revisit, the least invasive option is adding very common verbs such as "make" to `STOPWORDS`. Even that is risky: "work" is a real term here ("work log"). That is his call.

## P7. Stale and changelog memories: NON-CODE

The startup section already says "never store … progress chatter" and "if a memory is wrong, correct it". Options in code, like a length cap, "supersedes" links or auto-expiry, would add state or refuse real long decisions. Changing the section wording marks ~38 repositories stale (rule 10).

Do a one-time human-guided cleanup instead:
- Forget #371, quoting it in a correction.
- Move the roughly 36 changelog memories into work notes, or forget them.

## P8. Unsigned writes from shells that don't keep state: FIX IN CODE (text and stderr only)

Inferring the author from the session row is ruled out by "Nothing is decided from memory". Refusing unsigned writes is ruled out by the documented position that "a hard stop is a burden, and agents work around burdens".

**Design:**
- **Stderr warning.** On `remember`, `work open|note|close` and `issue open|note|close`, when `declaredAuthor(opts)` is null, the CLI prints `warn: unsigned: pass --by <the numbered name begin gave you> on this command; an exported OFFICE_AUTHOR does not carry over when each command runs in a fresh shell`. The orphaned comment at `cli.ts:416-419` ("told so, on stderr, every time") shows this was the original intent, and nothing implements it now.
- **Help text.** Reword `cli.ts:211`, which currently says "Export OFFICE_AUTHOR instead of repeating the flag".
- **`identity_note`.** Reword `session.ts:569` to lead with `--by` and give `export` only as conditional advice. Keep the substring `--by <name>`, which `review.test.ts:96` checks.

None of these are the startup section, so no repository goes stale. Leave `README.md:168`, which is for launchers, as it is.

## P9. Logs and observability: FIX two one-liners, LEAVE the read metrics

- **FutureWarning.** In `embed.py:46`, prefer `get_embedding_dimension` and fall back to the old name.
- **No dates in the log.** At `server.ts:514`, add `pid` and the existing `startedAt` to the "office listening" line. That gives every daemon start a date, which is what was missing.
- **Read metrics.** Storing them in `memory.db` would break "reads never write". If Frank wants usage data, the most that fits the rules is one log line per `/search` and `/context` (hit counts only) written to `office.log`, which is not the record. That is his choice, and it is not needed to fix anything.

## P10. How handoffs actually happen: LEAVE ALONE

There is no defect. The data argues *against* adding `--to`, an inbox or other handoff machinery. It also makes P4's same-author dedupe low-risk.

---

## Q4. Related bugs PROBLEM.md did not mention

1. **`POST /work/get` (`server.ts:451-454`)** is an unscoped read by ID. It returns any project's item and its last note to anyone. Nothing in the CLI or tests calls it. Delete it, or give it the P1 check.
2. **The restart loop in P2.** With the alert stuck on, each press of `f` restarts the daemon and kills any model load still in progress. The TUI's "office logs" hint is misleading for store alerts in the same way.
3. **The P3 advice may cause P1.** Telling every agent "59 open, close the ones that are done" is a plausible reason an agent went looking at other projects' items.
4. **`pruneLog` (`work.ts:324`) is latent.** If open work alone ever exceeds the cap (it is at 363k of 1M), every write deletes *all* closed history. It is safe for now; P4's cleanup keeps it that way.
5. **Leftover comment.** `cli.ts:416-419` is a docstring with no function under it, sitting directly on top of another docstring.

**Not checked:** I did not run `bun test` or `typecheck` again, since no code was written. I did not look at the live database, so the counts above are PROBLEM.md's. I also did not find out why Hermes picked #115; the P1 fix blocks it either way.
