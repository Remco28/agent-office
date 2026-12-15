---
name: repo-cleanup
description: Audit and clean up a repository and its workspace without changing features or intended behavior. Covers git and workspace clutter, leftover files, unused packages and config templates, conservative dead-code and duplication removal, doc accuracy, optional structural ideas, and full-strength review-loop verification. Use only when the human asks to clean up, tidy, or declutter a repository or codebase. Never run unasked during ordinary work. Not for Agent Office notes (use office-tidy) or prose style (use unslop).
---

# Clean up a repository

Clean up a repository and its workspace without changing features or intended behavior. The method is language-agnostic and conservative with code.

Write every check-in, proposal, and summary in plain English for a non-developer. Avoid unnecessary jargon, say what each option does in concrete terms, and explain tradeoffs simply.

## Boundaries with other skills

- This skill cleans repository files, workspace clutter, and git hygiene.
- [`office-tidy`](../office-tidy/SKILL.md) cleans Agent Office open work items and project memories, not repository files.
- [`unslop`](../unslop/SKILL.md) edits prose style.
- [`review-loop`](../review-loop/SKILL.md) runs the verification review at step 5. Compose with `review-loop` instead of duplicating or shrinking its protocol.

## Routine cleanup versus asking first

Sort every finding into one of two buckets before changing anything.

- **Routine cleanup (after the check-in).** Clearly unused dead code, large obvious duplicates doing the exact same job, and syncing docs, comments, and type definitions with how the project runs today.
- **Always ask the human first.** Deleting files or folders (especially anything you did not create), removing local or remote git branches, stashes, or worktrees, pushing commits, uninstalling packages or dependencies, and making structural reorganizations.

## The six areas to audit

1. **Git and workspace clutter.**
   - Already-merged local branches and remote branches (for example on `origin` or GitHub).
   - Forgotten stashes.
   - Leftover git worktrees from finished parallel tasks.
   - Untracked scratch files, logs, or temporary folders that should be deleted or added to `.gitignore`.
   - **Leave Agent Office local setup alone.** Never treat Agent Office's local setup files (the generated Office block in `AGENTS.md`, a local `CLAUDE.md` link, `.agents/skills`, or `.claude/skills`) as untracked clutter. Never delete, stage, or commit them.
   - **Quick safety check.** Flag any private or secret files that look like they could be committed by mistake. Never print, quote, or expose secret contents.
   - Unpushed local commits and remote git clutter, so you can offer to push and clean up the remote after the human approves.

2. **Leftover files, packages, and settings.**
   - Old prototypes, unused images or mockups, and one-off scripts nobody runs anymore.
   - Unused installed packages and dependencies.
   - Dead project scripts or commands (for example broken or obsolete entries in `package.json`, `Makefile`, or build scripts).
   - Out-of-date config templates such as `.env.example`. Before editing a template, check how the code parses blank values versus unset environment variables.

3. **Dead code and obvious repetition (conservative, behavior-preserving).**
   - Unused functions, styles, markup, dead exports, and stale type declarations.
   - Large, obvious copy-pasted blocks doing the exact same job in multiple places.
   - **Hard rule against risky rewrites.** Do not micro-golf or rewrite tricky working code (locks, concurrency, timing, retries, error recovery, rollback flows) just to shave off a few lines. Simplify only when the win is clear and the risk is low.

4. **Docs, comments, and accuracy.**
   - Sync `README.md`, setup steps, keyboard shortcuts, architecture and decision docs, and type definitions with how the project actually runs today.
   - Remove stale or misleading comments and outdated instructions.
   - Verify documented behavior against actual code paths (for example mode-specific shortcuts) rather than guessing.

5. **Bigger structural ideas (proposed, never forced).**
   - If a larger structural change serves the cleanup (such as splitting a huge monolithic file or tidying folder layout), bring it up as an optional choice with plain-English tradeoffs. Never apply it silently.

6. **Bugs and loose ends.**
   - Do not fix pre-existing bugs mid-cleanup. Log them for later in `BUGS.md` (or wherever the repository already tracks bugs) so the cleanup stays purely behavior-preserving. Never file project bugs in Agent Office issues.
   - If the project runs a local background service or daemon, note it so you can check whether it needs a restart at the end and verify its health.

## Six-step workflow

1. **Set a clean starting line.**
   Check `git status`. If unrelated uncommitted work is present, commit it first (or ask the human what to do with it) before starting the cleanup. Record the baseline commit SHA so the cleanup diff (`baseline..cleanup`) is isolated, easy to review, and easy to revert.

2. **Run a single-pass audit across all six areas.**
   Build one complete inventory across all six areas. If you delegate read-only inspection to helper agents, split the areas cleanly so nobody reads the same files twice, and keep helpers out of Agent Office. Sort every finding into *Safe routine cleanup* and *Needs your call*.

3. **Hold one plain-English check-in.**
   Present the inventory simply and ask for yes or no decisions on file deletions, local and remote git clutter, pushing commits, package removals, and any optional structural ideas. Wait for the human's answers before changing files.

4. **Execute the approved cleanup and verify.**
   Apply only the approved changes, conservatively. Run the project's full test, typecheck, lint, build, and browser check suite. Save the cleanup as its own clean commit (`cleanup`) so `baseline..cleanup` contains only cleanup work.

5. **Run [`review-loop`](../review-loop/SKILL.md) at full strength on the cleanup commit.**
   Hand the exact `baseline..cleanup` diff to `review-loop` (using its [`code-review`](../review-loop/profiles/code-review.md) profile where applicable) to catch subtle regressions that tests miss. Keep `review-loop` at full council strength. Do not downscale it to a light review or drop readers. If the approved cleanup only tidied git metadata (such as branches, stashes, or worktrees) and changed no repository files, skip `review-loop`.

6. **Wrap up cleanly.**
   - Fix any **new** regressions caught by `review-loop` in a separate follow-up commit, adding targeted regression tests where sensible.
   - Log any **pre-existing** bugs in `BUGS.md` (or the repository's existing bug tracker) to fix later.
   - Re-run the full verification suite.
   - Restart any local background service or daemon if the cleanup touched code it runs, and verify its health so the human is not testing stale code.
   - Perform any human-approved local or remote git cleanup, and push only if the human approved it.
   - Give the human a concise plain-English summary covering what changed, net lines of code added or removed, local and remote clutter cleaned, the `review-loop` outcome (including any regressions fixed), and any pre-existing bugs logged.
