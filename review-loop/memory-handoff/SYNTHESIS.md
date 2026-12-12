# Light review of project memory handoffs

The review covered the six files changed from ed24e72 to f4f0211. The initial judgment and scope were frozen in e0b8031. The follow-up wording fix is f8df936. Frank wanted restrained, lead-only capture, a pause at handoff and a factual cue about possible gaps. Ten closures is the implementer's default. The review evaluated coherence and whether a fresh reader could understand the handoff. It did not measure how often a real agent will save a useful memory.

## Judgment and evidence

- **New, LOW, fixed.** I was concerned about dropping conventions and discoveries. [Opus](critic-opus.md) also flagged the difference after seeing the plan. Generating the prior and new guides confirmed the loss of both examples. The handoff still implied them, but a lead could miss a useful discovery before handoff. Restored both in the generator, developer guide and README. A test checks both instruction sources. A real refresh from the reviewed wording produced the corrected local guide.
- **README command, declined.** Opus questioned whether `office work --all` works. In a two-project fixture it returned all ten items from the current project. The suggested replacement, `office work log --all`, returned eleven including the other project's work. Keep the project-scoped command.
- **No-project behavior, declined.** With a global preference and no declared project, both versions returned the same no-project note and one preference. Both exclude global memories from the project list before building the note.
- **Timestamp concern, checked.** The memory and event writers both use UTC ISO strings. Real writes produced comparable timestamps. Sixteen boundary checks varied the latest local memory and read mode. A closure at the exact memory timestamp did not count. A neighboring project and a global memory did not affect the cue. Removing the last local memory restored the full retained count. Pruning below ten cleared the reminder.
- **Blind design.** [Neon](blind-neon.md) converged on the same lead workflow and a stateless count. Keep ten over its illustrative five to limit reminders. Reuse the briefing's existing note field. Keep the facts on peek so a read-only lead sees the same project context, with no request for action. No project means no count. A missed decision cannot be inferred from the count alone.

## Checks and limits

The original scratch setup failures described in [the plan](PLAN.md) reproduced on both sides and disappeared with the missing fixture inputs. Type checking passed on the baseline, original change and corrected change. The corresponding Bun suites passed 210, 212 and 212 tests. An isolated CLI run with a disposable database verified local guide refresh, JSON and text at the threshold, a quiet project, a preserved peek session mark, project-only work history and reset after a local memory. No product storage or threshold changes were needed.

T3 and native readers received separate frozen materials with read-only instructions to skip Office. The blind solver received the problem and access to pre-change reference files only. The readers operated under instructions without shell sandbox enforcement. I ran the executable checks in separate scratch copies.

Claude Opus 5.5 was the critic and Gemini 4 Neon High the blind solver. A fresh [GPT-6.2 Sol auditor](fix-audit-sol.md) checked the original diff, wording fix, generated guide and decisions against the source, including each declined point. No remaining regression was found. All review scratch copies, logs, probes and temporary databases were removed. Only the review records and wording correction remain.
