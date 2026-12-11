Still reading. One finding is confirmed so far.

**Finding 1: a tracked old Office block makes `begin` tell the lead to run `init` on every session, and `init` will never act on it. Severity: medium. New in this change.**

- **Code:** `startupSectionStale` in `src/init.ts` (around lines 139–146) still returns `true` for a tracked `AGENTS.md` whose marked section is out of date. Its own comment says anything init would leave alone "is not reported, because there would be nothing the agent could run to fix it". `initProject` now leaves a tracked `AGENTS.md` unchanged. With an old block it sets `sectionPresent=false` and only warns, as the new test "init preserves tracked rules and legacy tracked blocks" confirms.
- **Why it matters:** earlier docs told every project to commit `AGENTS.md`, and this change rewords `buildOfficeSection`. So every project set up before now has a tracked, out-of-date block.
- **Steps to reproduce:**
  1. Make a repo with a committed `AGENTS.md` holding an older marked section.
  2. Run `office begin`. `section_note` says "Lead: run `office init` here".
  3. Run `office init`. It reports "Git tracks AGENTS.md… Left it unchanged" and exits with `sectionPresent=false`.
  4. Run `begin` again. The same note appears, and it repeats on every session.
- **Mitigation:** the note does say "Flag any tracked block to the human", so this is noise and a contradiction, not lost data.
- **Fix:** in `startupSectionStale`, check `git ls-files -- AGENTS.md` (or reuse `trackedSetupPaths`) and either return false or send a separate "tracked: ask the human" note. Add a CLI test for it.

**Checked, no issue:**
- **`.gitignore`:** `/.agents/skills` followed by `!/.agents/skills/` ignores the symlink but leaves a real directory visible, which is what you want. `/CLAUDE.md` only ignores the local link. This is the repo's own rule, not something init writes, so it doesn't break "init never hides anything from git".
- **Deleting the tracked skills links:** this removes them on other machines when they pull. The README tells people to run `office init` again, and the new test "fresh copy of the developer guide" covers restoring them.
- **Office checkout special case removed:** the developer guide counts as present (`hasOfficeInstructions` and no marker). That is consistent with `sectionState` = `none`, so it is never reported out of date.
- **Linking `CLAUDE.md`:** this now requires `sectionPresent`. The create and append paths set it, so a fresh init still links.
- **`avatar.py`:** `OFFICE_HOME` means the same as `dataDir()`. The hard-link publish is atomic, a lookup writes nothing, and a missing image is refused before the folder is created.

**Your declined suggestions:** I could not disprove any of the four.
- **No user-level config or DB/session avatar fields:** the avatar stays outside the repo and the DB and takes an opaque key. That keeps it opt-in and independent of any harness.
- **No sidecar file:** when `AGENTS.md` is tracked, the warning and the README both send the lead to `office begin`. That is enough, apart from Finding 1, which affects the same group of projects.
- **No separate renderer keys:** the stored image wins, and the test confirms `--image` doesn't overwrite an existing portrait.
- **No role flags:** the CLI cannot authenticate a role, and the README says so.

**Not checked:** I didn't run the tests. I didn't fully trace `hasOfficeInstructions` against the live guide text; the test result is my evidence there.
