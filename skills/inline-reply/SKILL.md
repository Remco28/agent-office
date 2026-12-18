---
name: inline-reply
description: Present substantive replies in T3 Code (or any inline-HTML client) as clean, scannable HTML with diagrams instead of walls of text, using a switchable Plain (default) / Full (normal reply) two-mode view whenever technical density or repo jargon would slow the human down. Use automatically for milestone handoffs, complex fixes, root-cause explanations, architecture walkthroughs, and structured comparisons when `html_preview` and `html_render` are available. Skip for short updates, casual chat, brainstorming, and plain terminals.
---

# Inline HTML Replies (Plain + Full)

Agents naturally write with file paths, symbol names, and implementation details. A human steering work across several repositories usually wants state, impact, and the next decision first, and only drills into the normal detailed answer when needed.

When the current client supports inline HTML rendering (such as T3 Code's `html_preview` and `html_render`), give the human **one answer with two switchable modes** — **Plain** by default for a 10-second scan, and **Full** (your normal, balanced reply) one click away. If a newer client format makes the reply even easier to read or use, prefer that format while keeping the same Plain-first, Full-on-demand principle.

## When to use which format

| Situation | Format |
|---|---|
| Milestone/commit recaps, multi-file fixes, root-cause diagnoses, architecture or code walkthroughs, hardening/migration plans, dense technical comparisons | **Dual-mode inline HTML (`Plain` default \| `Full`)** |
| Non-technical comparisons, structured summaries, schedules, or charts/diagrams with no code jargon to strip | **Single-mode inline HTML** (no toggle; never invent a fake second tab) |
| Brief status updates (a few lines), quick Q&A, open-ended brainstorming or design chatting, or plain terminals without inline HTML tools | **Ordinary Markdown** |

Do not use this skill when a specialized skill fits better: use `decision-board` for multi-option pre-build choices that return JSON, and `human-feedback` for post-build QA forms.

## Visual house style (settled by Frank)

Start from [`template.html`](template.html) in this folder and keep its visual identity intact rather than inventing generic rounded dark-blue AI cards:

- **Direction — Precision Instrument (locked spec grid):** Touching cells separated by crisp `1px` hairline grid seams and sharp `2px` corners. No floating rounded cards, no drop shadows, no tracked-out uppercase eyebrow labels, and no decorative pill badges.
- **Signature palette — Graphite & Signal Orange (own full palette, dark + light):**
  - *Dark:* ground `#141618`, surface `#1a1d20`, text `#f1f3f5`, muted `#9aa2ad`, seams `#2d3238`, Signal Orange `#f5821f`, Industrial Teal `#2ec4b6`, inverted top dispatch bar `#eceff2` with `#121417` ink.
  - *Light:* ground `#f1f2f4`, surface `#ffffff`, text `#121417`, muted `#525a66`, seams `#c7ccd4`, Signal Orange `#d96300`, Industrial Teal `#0e8a7d`, inverted top dispatch bar `#14171a` with `#f3f5f7` ink.
- **Mode switcher — Inverted dispatch bar:** Solid high-contrast top header bar with `Plain` / `Full` buttons where the active mode gets a solid Signal Orange `#f5821f` block with `#111315` ink (plus `1` / `2` keyboard shortcuts).
- **Readability first (`Inter` + `JetBrains Mono`):** Load `Inter` (`400;500;600;700`) and `JetBrains Mono` (`400;600;700`) via Google Fonts (`display=swap`) with an offline modern OS fallback stack (`"Segoe UI Variable Text", "Segoe UI", "Ubuntu Sans", "Noto Sans", system-ui, -apple-system, sans-serif`). Do **not** rely on T3's iframe `var(--font-sans)` (it injects `"Liberation Sans"` / Arial, which renders jaggedly on 1x external monitors), and do **not** set `-webkit-font-smoothing: antialiased`. Use real weights (`400`/`600`/`700`), `14px` body copy (`1.56` line-height, `tabular-nums`), `12.5px` bordered inline code, and sentence-case section headings with a `6px` Signal Orange square mark.

## Writing `Plain` (the default view)

Compose your normal answer (`Full`) mentally first, then distill `Plain` from it so the human can skim in about ten seconds and immediately steer what happens next.

1. **Lead with state and outcome.** Put a crisp status label in the inverted top bar (for example `Shipped · 27/27 tests passing`) and a single-sentence headline that fits cleanly at desktop width.
2. **Strip repo jargon completely.** Leave out raw file paths, function/variable/table names, commit SHAs, HTTP status codes, and unexplained internal acronyms. Translate mechanics into user or system impact:
   - *Full:* "`renameCachedFolderState` clears cached folder tables and resets triage state when `uidvalidity` changes."
   - *Plain:* "**Clean folder renames:** Renaming a folder clears stale cached data and resets outdated decisions automatically."
3. **Keep facts that matter to a human.** Keep user-facing product or feature names, concrete numbers the human cares about ("27/27 tests passing", "8+ rows visible on laptop"), and real risks or trade-offs.
4. **Make it scannable.** Group related points into 2–3 locked grid cells with short bullets that open with a 2–4 word bold lead-in. Avoid walls of paragraphs.
5. **Highlight the next step.** Put what comes next and any decision needed from the human in the orange-striped **Next step** band at the bottom.

## Writing `Full` (your normal reply)

Write `Full` the exact way you would normally reply to the human in plain chat — **never make it artificially more technical**.

1. **Stay natural, do not inflate jargon.** Include only the file paths, symbols, commands, test counts, or caveats you would naturally mention in an ordinary answer. Do not pad `Full` with extra internal helper names, raw schemas, or low-level minutiae just to justify the second tab.
2. **Mirror the structure of `Plain`.** Keep the same section grouping, order, and shared top schematic diagram so toggling back and forth feels anchored rather than reading two unrelated essays.
3. **Keep the same Next step band.** Pin the decision prompt at the bottom in both modes (adapting phrasing via `data-plain` / `data-full` only when needed).

## HTML hygiene — never mix raw Markdown into HTML

Inside the HTML document, **always write real HTML tags — never raw Markdown**:

- Use `<code>ls -la</code>`, never `` `ls -la` ``.
- Use `<strong>Label</strong>` and `<em>note</em>`, never `**Label**` or `*note*`.
- Use `<a href="https://..." target="_blank" rel="noopener noreferrer">text</a>` for external URLs, never `[text](https://...)`.
- **Local file links:** Links inside `html_render`'s sandboxed iframe do not open T3 Code's file viewer. Show file paths as styled `<span class="file-item">` / `<code>` inside `Full`, and put clickable `[file.ts](/abs/path/file.ts)` links in the compact one-line strip below the render when the human is likely to open those files.

[`template.html`](template.html) also includes a small defensive script (`upgradeStrayMarkdown`) that catches accidentally leaked backticks, `**bold**`, and `[label](url)` inside text nodes — keep that script intact, but still write clean HTML first.

## Diagrams and visuals

Reach for a visual whenever sequence, data flow, state transitions, or architecture is clearer as a picture than as bullets:

- **Schematic blocks & flows:** Draw crisp inline `<svg>` diagrams with sharp `2px` corners, hairline borders (`var(--inst-line)`), `5px` left status accents (`var(--inst-ok)` / `var(--inst-accent)`), and clean connector arrows.
- **Adaptive labels across modes:** Put `data-plain="..."` and `data-full="..."` attributes on SVG `<text>` elements so flipping `Plain` ↔ `Full` swaps plain concepts and normal technical names in place.
- **Theme-safe SVGs:** Always use the `--inst-*` CSS variables inside inline SVGs so diagrams stay legible in both dark and light modes.

## Rendering craft in T3 Code (`html_preview` → `html_render`)

1. **Keep the outer frame clean.** Leave `html` and `body` with `background: transparent` and zero margins/padding so `.sheet` sits cleanly inside T3 Code's reply width (728px desktop, ~360px phone).
2. **Stay fluid on phones.** Collapse `.grid-2` and `.grid-3` to a single column below `580px`, wrap any wide table in `.table-wrap` (`overflow-x: auto`), and never set `vh` or `height: 100%` on `html` or `body`.
3. **Always preview before rendering.** Pass the finished self-contained HTML (inline `<style>` and `<script>`; only Google Fonts `<link>` for `Inter` + `JetBrains Mono` with offline fallbacks, no external JS CDNs) to `html_preview` first (`width: 728`, and check `light` or `390` when layout is complex). Confirm `consoleMessages` is empty and text/fonts render cleanly, then call `html_render` using the `contentHeight` returned by `html_preview`.
4. **Do not restate the rendered HTML in chat.** `html_render` displays the page directly above your reply. Do not repeat the summary in Markdown below it; limit your text reply to clickable file links or a brief line not already in the HTML.
5. **Keep repositories clean.** Pass inline `html` directly to `html_preview` and `html_render`, or use your scratch/temp folder — never leave temporary reply files inside a project repository.
