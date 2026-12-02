**Verdict: C1, C2, C3 and C5 are sound. C4 needs one scope decision, and C1 needs a few wording fixes. No HIGH defects.** I only read the plan, `REPO-AGENTS.md`, `src/`, `sidecar/` and `tests/`. I didn't run `bun test`, which the brief gave as 187/187, or any other command.

## Your three questions

**(a) C1 and the project/unclaimed/global/legacy cases.** The cases are handled cleanly, with two wording points.
- **Matching rule.** Strict equality (`item.project === scope.project`) is right. `scopeProjects()` (`src/scope.ts:329`) returns exactly one normalized key, so there are no alias spellings to miss.
- **Reads vs. forget.** Reads see `scope='global' OR project IN (key)` (`scope.ts:342`). The plan's forget rule (global first, then project equality) mirrors that, with legacy `project IS NULL` rows forgettable only by unscoped callers. That is a deliberate widening: no read can ever return those rows, and forget is the only way to clean them up. Say so in a code comment.
- **Exit codes.** A not-found forget still exits 1 with the `{ok:false,…}` JSON on stdout (`cli.ts:629-632`). A refused forget goes through `fail()`, a 400. `api()` (`cli.ts:105`) turns that into a thrown error, so it also exits 1 but prints no JSON on stdout. Both are exit 1 and neither prints `ok:true`, so that is acceptable. The plan should state it, and tests should assert it.
- **LOW:** `/work/get` returning 400 on a mismatch is inconsistent with its "no such item" case, which returns `{work:null}` with HTTP 200. That leaks nothing, but a caller can tell "exists elsewhere" from "doesn't exist". Nothing calls `/work/get` today (grep over `src/` and `tests/`), so returning `{work:null}` on a mismatch would be simpler. This is your call, not a defect.
- **LOW, interaction with O2.** After C1, the bulk-cleanup in O2 needs `--project <owner>` per item. Orphaned items from the gone project `~/Projects/nj-hs-fencing` also need an explicit `--project`. Note this in O2 so Frank isn't surprised.
- **Test coverage.** The only existing test that breaks is `tests/cli.test.ts:85`, which the plan already covers. Nothing else in `tests/` calls `forget` or `work note|close`, so there are no hidden breakages.

**(b) C4's stderr warning and existing tests.** There is no conflict.
- The helper at `tests/cli.test.ts:16-28` only throws on a non-zero exit, and `lastStderr` is only checked with `toContain`.
- The exact-equality stderr assertions are `project-scope.test.ts:265` and `init-safety.test.ts:366`. Neither runs a write command.
- `session.test.ts:150` checks for `"unsigned"` and `review.test.ts:96` checks for `--by agent-1000`. Both survive the rewording.

Remaining C4 issues:
- **MEDIUM (scope inconsistency).** The plan covers `remember`, `work open|note|close` and `issue open|note|close`. It omits `forget`, which C1 now signs via `author`, and `tools add|remove`. Either include `forget` or state why it is excluded. `tools` never sends an author, so excluding it is fine.
- **LOW (wording).** The warning says "export OFFICE_AUTHOR does not carry over in fresh shells". It fires exactly when `OFFICE_AUTHOR` is unset, including for agents in persistent shells. Use the same hedged wording as the other two messages: "(or set OFFICE_AUTHOR in a persistent shell)".
- **LOW (init section contradiction).** `src/init.ts:69` and `REPO-AGENTS.md:31` still tell agents to "export OFFICE_AUTHOR". The plan leaves them alone on purpose to avoid churn across about 38 repos. Runtime messages will now contradict the startup section. Mention this to Frank so it's a conscious choice.
- **Housekeeping.** Removing the orphaned docstring at `cli.ts:416-419` is correct.

**(c) C3's split of `serviceWarnings`.** It is faithful to the desk and the briefing, with two minor points.
- **Desk behavior.** `tui.ts:89` keeps calling `warningsFor`, and `stats.test.ts` only asserts `generic[0]` (the embedder warning), which stays first.
- **LOW (ordering).** The "no embedding" warning moves ahead of the db-size, WAL and count warnings (it is currently last, `stats.ts:306`). The plan says the desk stays "identical", but the order changes. No test depends on the order. Either keep it last in `warningsFor`, or accept the change and say so.
- **LOW (churn).** The plan avoids `fileStats()` and `queryStore()` on `/begin`. `queryStore` is just COUNT queries (`stats.ts:150-162`). The simplest change is to keep `queryStore(db)` and drop only `fileStats`. A new light-count helper is extra code for little gain. `server.ts:130-135` is the only `warnings()` caller (`server.ts:245`).
- **Briefing rule.** The rule at `REPO-AGENTS.md:111` (an embedder-down warning in `begin`) is still satisfied.

## Other findings

**C2: fine.** Existing `decideFix` tests (`stats.test.ts:121-130`) don't hit the removed branch. The TUI hint condition is correct.

**C5:**
- **LOW.** `sidecar/embed.py:46` rewritten as planned still runs `int(get_dim())`. Newer sentence-transformers can return `None` from the dimension getter. That would raise `TypeError` outside any try block, after the model has loaded but before the ready message, and the embedder would die with a confusing error. Use `int(get_dim() or 384)`.
- **Trivial.** The `log()` change needs `from datetime import datetime, timezone`. The plan doesn't list the import.
- **Timestamps.** Neither timestamp change touches the JSONL protocol or `embedder_error`, which is correct. No test greps `office listening`.

## Verdict

C1, C2, C3 and C5 can go to Frank and be built as written, with the small wording and test additions above. C4 needs one decision first: whether `forget` is a write that gets the unsigned warning. C4 also needs its stderr text aligned with the "persistent shell" hedge. Neither is a blocker.
