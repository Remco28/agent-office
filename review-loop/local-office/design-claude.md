**Design review: local-office plan**

1. **Generated files can't stay local if nothing in git hides them.** The plan leaves git visibility unchanged, and init may not write ignore rules. So the generated block, the `CLAUDE.md` link and the skills links will show up as untracked. A routine `git add -A` will commit them. And if `AGENTS.md` is tracked, appending the marked block edits a tracked file, which is not local at all. **Fix:** when the instructions file is tracked, write the generated text to a separate untracked file and print a one-line notice that it is untracked. Don't edit the tracked file.

2. **Untracking the two skills links deletes them on other clones.** When another machine pulls the commit that untracks them, git deletes the working-tree links there. **Fix:** say in the plan, and in the commit message, that every other checkout must rerun `office init` after pulling. Check that init recreates the links without complaining about the new ignore entries.

3. **The avatar isn't stable when the fallback key is used.** A retained session key usually changes when the chat resumes or restarts, so the "stable" avatar changes too. **Fix:** derive the image file's path from the key, not from its bytes. If only the fallback key is available, say the avatar may change, rather than claiming it's stable.

4. **Pillow present or missing gives different images for the same key.** **Fix:** put the resize mode in the file path, or always use the fallback without Pillow, so the output doesn't depend on what's installed.

5. **Telling the lead from a worker isn't specified.** If the skill guesses from the prompt text, it can misfire either way. **Fix:** use a definite signal, such as a declared environment variable or flag. With no signal, do nothing.

Otherwise the plan holds together.
