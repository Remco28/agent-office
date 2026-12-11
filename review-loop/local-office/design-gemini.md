**1. Local-only integration and roles**
Move all generated integration out of project repos into machine-local user scope:
- **User-level harness config**: Keep one marked Office block and absolute skill links in user harness dirs (`~/.claude/`, `~/.codex/`, `~/.agents/`), never touching repo files, gitignore/exclude, or git config.
- **Explicit enrollment**: `office init` records the repo's canonical git root in the Linux private store without writing repo files or migrating other projects. Worktrees inherit enrollment via git common-dir; un-enrolled or shared checkouts stay untouched. In `agent-office`, keep only developer rules in `AGENTS.md`; drop tracked generated copies/symlinks.
- **Roles**: The user-level block defines two roles: *human-facing lead* (checks in via `office begin` if enrolled; uses live Office) and *sub-agent/worker* (skips Office; reports to lead).

**2. Stable optional avatars across compaction**
Store avatars outside chat context in `<store>/avatars/<author-id>.png`, rendered once via Python3/Pillow as a rounded 128px RGBA PNG when chosen.
- Save the absolute path on the session row; return `![<id>](/abs/path.png)` from `office begin` and reads.
- Instruct leads to keep `<author-id>` and that exact Markdown line across compaction, never overwrite an existing PNG, and reload it from their active session if lost.
