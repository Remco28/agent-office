# Plan review: agent-office improvements A1–A4, B1–B7

**Bottom line:** Group A is mostly sound. The real risk of overcorrecting is in Group B. Two of its proposals would undo choices the code made on purpose: B3 Option 2 and B4 `--replaces`. Two more add a time threshold or daemon state for a small gain: B1 Option 1 and B6. And B7 mentions deleting a gone project's state, which conflicts with a written rule.

I didn't run `office`, `bun test`, or the typecheck. Everything below comes from reading the plan, the evidence, the design rules, the source, the tests, the README and the docs.

## 1. Awkward-looking behavior that has a real purpose

- **`/forget` deletes first and then hands back `forgotten` plus `FORGOTTEN_NOTE`** (`memory.ts:152-168`). It looks like two steps where one would do. The order is deliberate: the agent reads what was believed *before* writing the correction. B4's `remember --replaces` returns `forgotten` only *after* the new memory is written, so it removes the one moment that design exists for.
- **Word hits survive the similarity floor** (`memory.ts:346-349`, `:395-398`, and the test "word evidence survives the floor"). Words and meaning are judged separately on purpose. A query that names an exact identifier keeps working when the embedder is down or disagrees. `docs/retrieval-floor.md` says the only floor belongs to the model and must be retuned whenever the model changes. B3 Option 2 would add a second floor that depends on the model (0.15), plus a rule that depends on how many tokens the query has.
- **`context` queries are long by design.** The startup section tells agents to run `office context "<task>"`. Those are exactly the 3+ token queries where a single distinctive word is the signal. B3 Option 2 would hit the main use of `context` hardest.
- **`openWork()` is a plain insert** with no dedup. The trail is append-only and nothing in it is a guess. The CLI doesn't retry (`cli.ts:95-113`: one `fetch`, no retry). So the 1.7–3.2 s duplicates come from the callers, not from agent-office.
- **The open-work warning exists on purpose** (`stats.ts:285-286`). Open work is never pruned, so it is "the one thing that goes stale silently." The goal of that warning is fine. Only where it is delivered is wrong (see A3).
- **The office never deletes a gone project** (REPO-AGENTS "Notes never move by themselves", README:136). B7 mentions "deleting `nj-hs-fencing` state". That isn't hygiene. It would be the human acting by hand against a written rule, so it needs Frank explicitly.
- **Issue `note`/`close` routes are not project-scoped** (`server.ts:492-504`). This is deliberate because issues belong to the office, not to a project. The plan rightly leaves them alone. A1 should not grow to cover them.

## 2. Verdicts

**A1 Enforce scope on `work note|close` and `forget`: TAKE, with one simplification.** It fixes open issue #5 using the existing `resolveScope`. There's no new flag, because `--project` is already the deliberate override. Both open edge cases go away with a single rule: **a write by id is allowed only when the record is in the caller's read scope.**
- **Work:** allowed when `item.project === scope.project`, with null equal to null. Unclaimed work is shown only to sessions with no project (design rule 6), so an agent inside a project can't close it by accident.
- **Memory:** allowed when `memory.scope === "global"` or `memory.project === scope.project`. That covers the "run `office forget <id>`" advice in `globalMemoryNote`. It also covers old memories with no project, which stay forgettable from a session with no project.

The CLI change is needed too. `cli.ts:622` and `:718` currently send only `{id, text, author}`, so they must also send `project` and `cwd_project`. Watch the wording of the refusal. If it says "pass `--project <item.project>`", an eager agent (like the cron one behind #5) will just retry with it. The message should name both projects and say that one agent works in one repository, and that cleanup elsewhere is for the human or an agent started there. No existing test covers these HTTP routes, so add one.

**A2 Remove the catch-all restart in `decideFix()`: TAKE.** I checked the plan's risk question. Every `alert` from `warningsFor` is one of:
- embedder stuck
- embedder down
- DB size
- memory count
- writes per hour
- open work

The first two are already handled before `stats.ts:333`. The rest can't be fixed by a restart. When the action is none, the TUI shows `plan.reason` (`tui.ts:162`), so the reason text should name the alert and say a restart won't fix it. The change makes the code smaller and more truthful.

**A3 Scope the open-work warning in briefings: NARROW.** Don't add a per-project threshold such as `< 10`. That's a new constant and a new edge case. Instead, compute the briefing's warnings with `workOpen` left out, and keep the warning in `office status` and the desk. Two reasons:
- The briefing's `open_work` list already shows each agent its own project's loose ends, which is the right nudge.
- After A1, "59 open, close the ones that are done" tells an agent to do the very cross-project close A1 refuses. It invites #5 again.

`store.work_open` stays as a bare global number, which is harmless. Whether agents should see the global count at all is Frank's call (see section 3).

**A4 Sidecar deprecation fix and log timestamps: TAKE the sidecar fix, NARROW the timestamps.**
- The `get_embedding_dimension` check at `embed.py:46` is trivial and right.
- On timestamps: the sidecar's stderr is inherited straight into `office.log` (`embed.ts:64`), so prefixing `console.error` will never date Python's lines. Wrapping `console.error` globally is more change than this needs. Timestamping the startup line `office listening…` (`server.ts:514`) and the embedder-error line answers "when did it start" and touches two strings.
- No test asserts the log format.

**B1 Duplicate `work open`: Option 3 (DROP the in-code change).**
- Option 1 adds a 60 s time heuristic and changes the reply shape (`reused`) to cover for a caller's bug.
- Option 2 is worse. A recurring cron title would be refused whenever yesterday's item is still open, which pushes the caller onto stale items.

Fix the script in `backup-monitor`, in its own repo. The `dogspeak` case happened once in 12 weeks.

**B2 Briefing size: Option 2.** About 7.8k tokens is minor, and the briefing order from commit `48646ea` already protects the handoff from truncation. Most of the 6.1 KB in `tools` is wordy notes, which is a data cleanup, not a schema change. Cutting `notices[].text` would add a cap and a "where's the rest" edge case to the handoff itself. Revisit only if Frank considers the per-check-in cost real.

**B3 FTS `OR` false positives: Option 3.**
- Option 2 breaks the two principles above.
- Option 1's stopword list includes `work`, `run`, `set` and `new`. Those are real domain words here ("work log", "run", identifiers).
- `fts+vector` hits already rank above `fts`-only hits.

If Frank wants something, the only in-spirit move is a very short stopword addition limited to generic verbs (`make`, `get`, `want`, `need`). That's Frank's call, not a default.

**B4 Supersession: DROP Option 1. Option 2 is an OWNER DECISION, and the plan overclaims it.**
- `--replaces` undoes the read-before-correct design (section 1).
- The 600-char length warning is another made-up constant. `WARN_MAX_CHARS` (20,000) already exists for source dumps.
- Option 2's claim that it "directly prevents #371/#373" is unproven. Those two texts differ a lot, and nobody has shown they reach cosine 0.80 under MiniLM. It would also be a third threshold tied to the model.
- If Frank wants it, first measure #371 against #373. If the gap is real, reuse the existing search and floor instead of inventing 0.80.
- The changelog dumps already break the startup section's "never store… progress chatter", so this is a discipline problem first.

**B5 `OFFICE_AUTHOR` wording: TAKE Option 1, slightly widened.** Change it everywhere the advice appears that costs no repo churn:
- `identity_note` (`session.ts:569-570`)
- `authorWarnings` (`session.ts:313`)
- the help text (`cli.ts:211`, "Export OFFICE_AUTHOR instead of repeating the flag")

Leave `init.ts`/`AGENTS.md` alone, since changing them would flag all 38 repos as stale. Don't add any "last author for this folder" fallback, because that would break "Nothing is decided from memory".

**B6 Read counters: DROP (Option 2), unless Frank wants it.** It doesn't break "Reads never write" literally, but it adds daemon state that resets about every 2.5 days (33 starts in 12 weeks). It would also mix the human's own calls and tests into the counts. The result would be fragmentary numbers that answer a one-off audit question. If Frank wants it, timing a short trial is cheaper than permanent state.

**B7 Operational hygiene: TAKE as non-code, with two corrections.**
- Deleting `nj-hs-fencing` state conflicts with "the office never deletes it", so it's Frank's call explicitly.
- Tell Frank that closing old items makes them prunable *first*, because pruning drops the oldest closed work. Closing `keydo #8` means its 225k chars (36.6% of the log) will eventually be deleted. That's probably what he wants, but he should know.
- After A1 lands, bulk-closing other projects' items needs `--project` for each one, which is fine.

## 3. Owner decisions for Frank

1. **A1:** the refusal wording, and whether cleanup across projects with `--project` is for agents or only for the human.
2. **A3:** whether agents should ever see the global open-work count, or only the human on the desk and in `status`.
3. **B3:** do nothing, or add a short generic-verb stopword list. No new floor either way.
4. **B4:** whether to add any similar-memory hint at all, after a measured check on #371 and #373.
5. **B2:** whether the briefing cost matters enough to change its fields, beyond trimming tool notes.
6. **B6:** whether read counters in memory are worth keeping.
7. **B7:**
   - bulk-closing about 50 items across other projects, knowing that closing makes them prunable
   - anything touching `nj-hs-fencing`
   - whether `init.ts` wording waits for a bigger refresh (B5 Option 2)

## 4. Strengths this change must not break

1. **Scope is decided in one place and mirrors the reads.** `scopeClause` and `resolveScope` take the project only from what the call declared or the folder it runs in, never from stored state. A1 should reuse this rule, not add a second one.
2. **"An empty result is real" together with "word evidence survives".** There's one floor tied to the model, documented in `docs/retrieval-floor.md`, and the two kinds of evidence are judged separately. B3 and B4 are where a new threshold would most likely creep in.
3. **The append-only trail and correcting before forgetting.** Done is derived from a `close` event, open work is never pruned, and `forget` returns the last copy before the correction is written. B1 Option 1/2 and B4 `--replaces` would wear these down.
