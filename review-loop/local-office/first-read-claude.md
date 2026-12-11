**Comprehension check (read-only; I ran nothing and could not check the code)**

**1. What I'd do after one read**
- **Staging:** I stage project files by exact name. I never stage the generated `AGENTS.md` section, the `CLAUDE.md` link, or the `.agents/skills` and `.claude/skills` links. I check `git status --short --untracked-files=all` and `git diff --cached` first.
- **Project has its own tracked instructions:** I leave them alone, with no ignore rules and no untracking. I run `office begin --by <tool>` directly, which works without init. If rules and setup share a file, or setup is already tracked, I ask the human first.
- **Fresh checkout:** I run `office init`, either at the checkout root or as `office init <path>`. README says to repeat it after a fresh clone or a pull. A new worktree doesn't inherit untracked setup, but the lead can use the CLI there directly.
- **Shared-checkout implementer or reviewer:** I skip all Office use. That means no begin, peek, reads, writes or init. I report to the lead, who records the handoff. The local `AGENTS.md` repeats this, and the lead must also say it in each assignment.

**2. What worked**
- The four documents agree on the lead/worker split and on what stays local.
- The staging table, the tracked-instructions rule and the `office init` restore line are easy to find.
- The tracked/local split is stated the same way in README, Local-guide and Developer-guide.

**3. Broken or inconsistent**
Nothing I'm sure of.
- The local guide's ban on ignoring or untracking the project's rules, and README's allowance for exact-root ignore rules on verified Office-only links, fit together. They apply to different files.
- The local guide and Help.txt differ slightly on `OFFICE_AUTHOR`. Help.txt says it only carries over in a persistent shell. This is a nuance, not a contradiction.

**4. One suggestion (optional)**
Add one sentence to Local-guide's "Keep setup local": "A missing section or link in a fresh checkout is restored by the lead running `office init`." Today that fix appears only in README.

**Not checked:** whether the code matches the prose, and whether the `thread-avatar` helper files exist.
