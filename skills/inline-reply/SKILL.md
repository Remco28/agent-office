---
name: inline-reply
description: Present substantive replies in T3 Code (or any inline-HTML client) as clean, scannable HTML with diagrams instead of walls of text, using a switchable Plain (default) / Technical two-mode view whenever technical density or repo jargon would slow the human down. Use automatically for milestone handoffs, complex fixes, root-cause explanations, architecture walkthroughs, and structured comparisons when `html_preview` and `html_render` are available. Skip for short updates, casual chat, brainstorming, and plain terminals.
---

# Inline HTML Replies (Plain + Technical)

Agents naturally write for completeness and proof: every function name, table, file path, and assertion. A human steering work across several repositories reads for state, impact, and the next decision. Mixing both into one Markdown wall makes the human strip out jargon on every turn.

When the current client supports inline HTML rendering (such as T3 Code's `html_preview` and `html_render`), give the human **one answer with two switchable modes** — **Plain** by default for a 10-second scan, and **Technical** one click away for full receipts. If a newer client format makes the reply even easier to read or use, prefer that format while keeping the same Plain-first, Technical-on-demand principle.

## When to use which format

| Situation | Format |
|---|---|
| Milestone/commit recaps, multi-file fixes, root-cause diagnoses, architecture or code walkthroughs, hardening/migration plans, dense technical comparisons | **Dual-mode inline HTML (`Plain` default \| `Technical`)** |
| Non-technical comparisons, structured summaries, schedules, or charts/diagrams with no code jargon to strip | **Single-mode inline HTML** (no toggle; never invent a fake second tab) |
| Brief status updates (a few lines), quick Q&A, open-ended brainstorming or design chatting, or plain terminals without inline HTML tools | **Ordinary Markdown** |

Do not use this skill when a specialized skill fits better: use `decision-board` for multi-option pre-build choices that return JSON, and `human-feedback` for post-build QA forms.

## Writing `Plain` (the default view)

Design `Plain` so the human can skim it in about ten seconds and immediately steer what happens next.

1. **Lead with state and outcome.** Put a compact status pill at the top (for example `Shipped · 27/27 tests passing`) and a single-sentence headline that fits on one line at desktop width.
2. **Strip repo jargon completely.** Leave out raw file paths, function/variable/table names, commit SHAs, HTTP status codes, and unexplained internal acronyms. Translate mechanics into user or system impact:
   - *Technical:* "`renameCachedFolderState` purges `folder_state`, `messages`, and `ephemeral_bodies` and resets triage state on `uidvalidity` change."
   - *Plain:* "**Clean folder renames:** Renaming a folder clears stale cached data and resets outdated decisions automatically."
3. **Keep facts that matter to a human.** Keep user-facing product or feature names, concrete numbers the human cares about ("27/27 tests passing", "8+ rows visible on laptop"), and real risks or trade-offs.
4. **Make it scannable.** Use 2–3 grouped cards with short bullets that open with a 2–4 word bold lead-in. Avoid multi-sentence prose paragraphs.
5. **Highlight the next step.** Put what comes next and any decision needed from the human in a distinct **Next Step** callout bar at the bottom so it never gets buried.

## Writing `Technical` (the full receipts)

Design `Technical` as the complete engineering record for when the human wants to inspect details, verify edge cases, or check exact symbols.

1. **Include real receipts.** Exact file paths, symbol names, endpoints, schemas, commit hashes, commands run, test/assertion counts, caveats, and known edge cases.
2. **Mirror the structure of `Plain`.** Keep the same section grouping, order, and shared top progress/diagram anchors so toggling back and forth maps plain concepts straight onto real modules and functions rather than reading two unrelated essays.
3. **Keep the same Next Step callout.** The decision prompt stays pinned at the bottom in both modes (optionally adapting phrasing via `data-plain` / `data-tech`).

## Diagrams and visuals

Reach for a visual whenever sequence, data flow, state transitions, or architecture is clearer as a picture than as bullets:

- **Milestone or phase progress:** Use a compact horizontal stepper (3–5 steps) above the tabs.
- **Flows, architectures, and state machines:** Draw a clean inline `<svg>` diagram (boxes, arrows, clear spacing, readable labels).
- **Adaptive labels across modes:** When a stepper or `<svg>` diagram spans both modes, add `data-plain="..."` and `data-tech="..."` attributes on its text elements so flipping `Plain` ↔ `Technical` swaps plain concepts and real module/function names in place.
- **Theme-safe SVGs:** Color SVG strokes, fills, and text with CSS variables (`var(--foreground)`, `var(--muted-foreground)`, `var(--border)`, `var(--card)`, `var(--primary)`, `var(--success)`, `var(--warning)`, `var(--destructive)`) so diagrams stay crisp in both dark and light modes.

## Rendering craft in T3 Code (`html_preview` → `html_render`)

Start from [`template.html`](template.html) in this folder and trim unused sections instead of writing toggle CSS and JS from scratch each time.

1. **Blend natively into the thread.** Leave `html`, `body`, and the outer wrapper with `background: transparent` and no outer card, border, banner title, or side padding. Style inner boxes with `16px` padding, `var(--radius)` corners, and T3's theme variables (`--foreground`, `--muted-foreground`, `--card`, `--secondary`, `--border`, `--ring`, `--primary`, `--primary-foreground`, `--accent-surface`, `--success`, `--warning`, `--destructive`, `--info`, `--code-background`, `--radius`, `--font-sans`, `--font-mono`).
2. **Stay fluid from 728px desktop to ~360px phone.** Collapse multi-column grids to a single column below `560px`, wrap any wide table in `overflow-x: auto`, and never set `vh` or `height: 100%` on `html` or `body`.
3. **Always preview before rendering.** Pass the finished self-contained HTML (inline `<style>` and `<script>`, no external CDNs) to `html_preview` first — check desktop (`width: 728`) and inspect the rendered PNG whenever you add diagrams or non-trivial layout. Confirm `consoleMessages` is empty and text fits cleanly without orphan wraps or clipping, then call `html_render` using the `contentHeight` returned by `html_preview`.
4. **Do not restate the rendered HTML in chat.** `html_render` displays the page directly above your text reply. Do not repeat the summary in Markdown below it. Leave the text reply minimal or empty — only add something the HTML cannot do, such as a compact one-line strip of clickable file links (links inside the sandboxed HTML frame do not open T3 Code's file viewer).
5. **Keep repositories clean.** Pass inline `html` directly to `html_preview` and `html_render`, or write temporary HTML files to your scratch/temp folder — never leave scratch reply files inside a project repository.
