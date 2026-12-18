---
name: models
description: Which model to use for each job when you start another agent, such as a review-loop reader or a Codex, Gemini or Claude agent you hand work to. One table by job and provider, and how to check it against what each CLI offers before you start. Use it whenever you pick a model for another agent.
---

# Models

Skills name the job, and this table names the model. No other skill or recipe names a model. A recipe that starts an agent, such as one in `../review-loop/readers.md`, has `<model>` where the name goes, and you fill it in from here.

The choices are the human's. Models change every few weeks, so the table is checked each time it is used, not on a schedule.

## The table

| Job | Codex | Claude | Gemini |
|---|---|---|---|
| Read prose or screenshots | `gpt-6.2-sol` | `claude-sonnet-5-5` | `gemini-4-neon-medium` |
| Review code | `gpt-6.2-sol` | `claude-opus-5-5` | `gemini-4-neon-high` |
| Code a well-specced task | `gpt-6.2-sol` | `claude-opus-5-5` or `claude-sonnet-5-5`, high reasoning | `gemini-4-neon-high` |
| Design (look, layout, taste) | `gpt-6.3-astra` | `claude-fable-5-2` | `gemini-4-neon-high` |
| Hard reasoning (an open problem, a plan critique, a stubborn bug, deep analysis) | `gpt-6.3-astra` | `claude-fable-5-2` | `gemini-4-neon-high` |
| Use the app in a browser | none | `claude-sonnet-5-5` | none |

Reasons, all chosen by Frank on 2026-11-15 unless dated otherwise:

- Reading needs a solid model, not the strongest. For Codex it is `gpt-6.2-sol`, because `gpt-6.1-terra` turned out to be a poor model (Frank, 2026-12-01). `gpt-6-luna` is also fine for it.
- Code review gets each provider's strongest coding model. For Claude, `claude-sonnet-5-5` is the second choice.
- `gpt-6.2-sol` is cheap, follows directions very well and is highly intelligent, though below Astra. Frank's early read (2026-11-18, provisional) is that it suits code review and coding a task that is already well specified. Give it a clear spec, not an open problem.
- `gpt-6.3-astra` is OpenAI's strongest model and very capable at almost anything, deeper reasoning most of all. It is not cheap, so use it only where the job needs it: design and hard reasoning, not reading, routine review or well-specced coding, which stay on `gpt-6.2-sol`. It replaced `gpt-6.2-astra` for design (Frank, 2026-12-11).
- `gpt-6.2-astra`, the design pick before 6.3, had good taste at moderate cost but was erratic and weaker at coding and at following directions (Frank, 2026-11-18). Whether 6.3 shares those faults is not yet tested, so until it is, treat what it returns for design as a proposal to check.
- Hard reasoning gets each provider's strongest model. Astra and Fable are expensive, so start one only when a cheaper reader has failed or the problem is plainly hard, and say in your work note why you did (Frank, 2026-12-11).
- For Claude, design gets `claude-fable-5-2`, which Frank chose for sure but which is expensive. Use it where design matters, not for every small tweak. A well-specced coding task gets Opus 5.5 or Sonnet 5.5 at a higher reasoning level (Frank, 2026-11-18).
- The `gpt-6.2-sol` rows are a gut call from the first days. They need more evaluation. When one is tested, correct the row and say what you saw.
- Gemini uses Neon for every job in the table: `gemini-4-neon-medium` for reading, `gemini-4-neon-high` for review, well-specced coding, design and hard reasoning (Frank, 2026-12-01; hard reasoning added 2026-12-11). It replaced Hydrogen for reading and review. Design was `gemini-4-argon-high` until agy 1.5.20 stopped offering it; agy still lists Argon only as `gemini-pro-orchestrator-argon`, which is not a model to pick here.
- Among Gemini's cheaper offerings, `gemini-helium-*` (`low`, `medium`, `high`, `xhigh` in `agy`; `gemini-helium` in T3 Code) supersedes `gemini-4-hydrogen-*` (Frank, 2026-12-18). Google's own team says Helium is better across the board while remaining cheap, so pick Helium rather than Hydrogen whenever a cheap Gemini model is wanted.
- Screenshots count as reading. Any model in the table can see images, so a UI reader is a prose reader that is given images.
- Using the app means driving a browser against a local server. In the review-loop sandbox only Claude can start one (see `../review-loop/readers.md`), so the other columns are empty for that job.

The CLI has to pass the image to the model too. On 2026-11-15, Codex 0.169.0 (read-only sandbox), Grok 1.0.77 (strict sandbox, now unavailable) and agy 1.5.9 each opened a PNG from their folder and read a random code in it correctly. If you add a provider, test it the same way before you give it screenshots.

## Unavailable

Do not start an agent on a provider listed here, even if its CLI is installed or its recipe is still in a skill. If a plan or a profile needs another reader, use a provider from the table and say so. Bring one back only when the human says so.

| Provider | Why | Date |
|---|---|---|
| Grok | It now needs a billing plan Frank does not have. It may return. Before the change it read and reviewed code with `grok-4.7` and had no design, coding or browser pick | 2026-12-02 |

## Before you start an agent

1. **Find the row for the job.** If no row fits, ask the human which model to use for each provider, and add a row with their reason and the date.
2. **Check that each model is still offered.** List what each CLI has:
   ```bash
   codex debug models | jq -r '.models[].slug'
   agy models
   ```
   Claude Code has no list command. A model it does not offer fails at once, so start the agent and read the error.
3. **If a model in the table is gone**, use the nearest one from the same provider, meaning the same family at a newer version or the same tier. Say which you used in the ledger or your work note, and tell the human.
4. **If a provider offers a newer model than the table has**, ask the human before you use it, in one line. For example: "Codex now offers gpt-6.2-sol. Use it for code review in place of gpt-6.1-sol?" Newer means a higher version of a family in the table, or a family that is new. Skip anything listed under *Passed over*.
5. **Record the answer.** On a yes, change the cell, its reason and the date. On a no, add the model to *Passed over* with the reason. Then commit, so the other computer gets it. Pushing is the human's call.

When the human says a model is poor, change the table the same way, even if no agent is being started.

## Passed over

| Model | Why | Date |
|---|---|---|
| `gemini-4-argon-*` for reading and review | Weaker than Hydrogen. No longer offered by agy 1.5.20 (2026-12-01) | 2026-11-15 |
| `gpt-6.1-terra` | A poor model, in Frank's words "terrible". Reading now uses `gpt-6.2-sol` | 2026-12-01 |
| `gemini-4-hydrogen-*` | Superseded by `gemini-helium-*`, which Google's team says is better across the board while remaining cheap. Table jobs currently use Neon | 2026-12-18 |
