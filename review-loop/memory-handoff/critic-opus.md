**Review of the memory-handoff change (ed24e72→f4f0211)**

**1. Goal and scope:** Yes, it meets both. It adds no new state, flag, worker or model. The cue reuses the existing `note` field, peek stays factual and writes nothing, global memories are excluded, and projects stay isolated. "Often that is nothing" makes it clear that a lead can finish without saving a memory.

**2. Issues:**
- **README command (new, LOW).** The README says `office work --all`, but the house rules name `office work log --all`. If the README is wrong, a lead who follows it gets an error. Fix: change it to `office work log --all`.
- **Discoveries dropped from the wording (new, LOW).** The Memories line no longer mentions conventions or discoveries. The handoff line's "would otherwise rediscover" partly makes up for this, so I would leave it alone. If anything, add "or a costly discovery" to the handoff line.
- **No-project note (new, LOW, arguably better).** With no project, the note now always shows `NO_PROJECT_NOTE`, even when global memories are present. Before, it was null in that case. This is harmless.
- **Timestamp formats (unverified).** `e.created_at > latest` compares strings. The second test sets both timestamps by hand to ISO format, so it would not catch a format mismatch between `memories` and `work_events`. Check that both tables write the same format.

**3. Smallest correction:** Fix the README command and leave everything else as it is.

**Limitations:** I read only the four frozen files. I did not run the code, check the CLI command list or look at the table schemas.
