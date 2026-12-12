**1. Simplest design**
Two parts, no new schema, worker, or review state:
- **Guidance (`buildOfficeSection`):** capture settled decisions, corrections, preferences, and rejected approaches; check `office search` first; pause at handoff or topic change, noting that saving nothing is normal.
- **Stateless cue (`memory_note` in `briefing()` and text output):** when `scope.project` is set and `!readOnly`, count project work items closed after the newest `scope='project'` memory (or all closed project work if none). At a modest threshold (e.g., 5), emit a one-line optional cue; otherwise `null`.

**2. Concrete scenario**
Resuming `app` with `office begin --by codex`, the lead sees `memory_note` (5 closed items since the last project memory). After finishing a task where the user rejected approach X for reason Y, the lead checks `office search` for duplicates, runs `office remember`, and closes the work item. On a routine fix with no lasting decision, the lead saves no memory.

**3. Failure worth checking**
Check exact `project` and `scope='project'` filtering (excluding global memories), `null` when unscoped or on `peek`, and zero writes on `peek`—cross-project leakage or read-only writes are **HIGH**. Pre-change baseline and spec: **nothing wrong**.
