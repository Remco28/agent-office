# Decision board patterns

Every decision board follows the core contract in [`SKILL.md`](SKILL.md), then adapts its layout and controls to what the human is actually judging. Pick one pattern below or combine them in a hybrid board.

## 1. Interactive prototype / live sandbox

**Use for:** Desktop or web UI flows, overlays, menus, shortcuts, animations, window chrome, density and interaction timing — anywhere the human has to *feel* the behavior to decide.

**How to build it:**
- **Never stack a tall vertical list of decision cards below a live stage.** The human should see every pick update the live stage immediately, without scrolling back to the top:
  - **Wide desktop / standalone viewports (`>= 1000px`):** Use a **two-column sticky split-pane** — keep the live stage sticky on one side and scroll the decision controls/cards on the other.
  - **Narrower viewports and inline chat frames (`~728px`, for example inline HTML renderers):** Use a **tabbed single-card deck** (step tabs showing picked status plus **Prev / Next** controls) directly beneath the live stage so clicking an option updates the preview immediately above with zero scrolling, keeping the entire board roughly one screen tall (~800–1000px). An optional **All Cards** toggle is fine on wide screens.
- Build a compact live stage (for example a simulated desktop, app frame or widget preview) with toggles for relevant environment states such as dark vs. light wallpaper or compact vs. spacious viewport, wired directly to the decision controls so picking Option A, B or C updates the preview live.
- Support real interactions inside the stage when they are the point of the decision: dragging, keyboard shortcuts, opening/closing panels, hover/focus states or testing a secondary view via tabs (for example Overlay vs. Settings).
- Keep the decision state honest: even if the live stage renders a preview on initial load so it is not blank, keep each question's *recorded decision* at `undecided` until the human explicitly picks an option (or clearly separate "Previewing" from "Decided").
- Re-measure positioned elements on `resize` and after initial layout (`requestAnimationFrame`) so panels never clip outside the stage.

**Bespoke JSON additions:** Include any multi-select feature checkboxes (`extras`) or live tuned parameters (`sandbox_state`) alongside the per-question `items[]`.

```json
{
  "id": "trigger-style",
  "title": "Floating trigger button style",
  "choice": "A",
  "choice_label": "Minimal circle icon",
  "note": "Snap to screen edge on drag release.",
  "preview_state": { "pinned": false, "wallpaper": "dark" }
}
```

## 2. Visual side-by-side + lightbox

**Use for:** Brand style sheets, logos, icons, illustration styles, photography direction, UI mockups and before/after visual comparisons.

**How to build it:**
- **Isolate one variable per card.** Do not ask the human to judge nine visual dimensions on three dense full-page images. Slice the source boards into matched crops so each card shows Option A, Option B and Option C for *one* element (mark, typography, palette, card framing, icons, photography).
- Keep the original full boards available in a collapsed `<details>` accordion at the top for holistic context.
- Add a sticky top bar with jump pills (`1. Mark`, `2. Type`, ...) that highlight once picked, plus the live `X / N decided` badge and export buttons.
- **Click-to-zoom lightbox:** Clicking any crop or full board opens a full-screen overlay with option caption, close button, and keyboard navigation (`←` / `→` to flip between Option A/B/C in the same row, `Esc` to close) without losing scroll position.
- **Pre-flight crop verification:** Before writing the HTML, overlay a temporary 5% or 10% coordinate grid on the source images to pick exact crop rectangles, then generate one contact sheet of all crops and visually inspect it so no title, icon or edge is clipped.

**Bespoke JSON additions:** Progressive disclosure toggles when a project has sub-contexts (for example splitting a pick between two sub-brands or mobile vs. desktop) that stay collapsed unless checked.

```json
{
  "id": "icon-style",
  "title": "Iconography",
  "choice": "blend",
  "choice_label": "Blend / Mix",
  "blend_of": ["B", "C"],
  "note": "Use B for crisp utility icons and C for illustrated category marks.",
  "split": {
    "retail": "C",
    "wholesale": "B"
  }
}
```

## 3. Token / swatch / typography calibrator

**Use for:** Color palettes, surface elevations, type pairings, font scales, corner radii, border weights and spacing density.

**How to build it:**
- Render real swatches, live contrast ratios (text on surface, WCAG AA/AAA badges where relevant), type specimens at actual sizes (`12px` caption through display heading) and a small real component sample (a button, input, card and badge) styled by each option.
- Include a light/dark surface switcher whenever the product ships both themes, so the human judges contrast and warmth on both grounds.
- Where a continuous value matters (such as base font size or border radius), offer 3–4 concrete named presets (`Compact`, `Balanced`, `Roomy`) rather than unbounded sliders, unless fine tuning is the explicit goal.

**Bespoke JSON additions:** Record the exact token values (`tokens`) of the chosen preset so implementation reads numbers directly without re-deriving them.

```json
{
  "id": "surface-palette",
  "title": "Surface and accent palette",
  "choice": "B",
  "choice_label": "Warm Paper + Deep Crimson",
  "tokens": { "bg": "#f6f4ef", "surface": "#ffffff", "accent": "#98272b" }
}
```

## 4. Copy / architecture / trade-off matrix

**Use for:** Product naming, landing-page headlines, voice/tone samples, API ergonomics, folder layouts, migration plans or engineering trade-offs with 3+ dimensions.

**How to build it:**
- Show each option in context — for copy, render it inside a realistic card, button or hero block rather than plain bullet text; for architecture, include a crisp inline SVG diagram of data flow or module boundaries.
- Put comparable trade-offs in aligned rows (`Best for`, `Cost / risk`, `Reversibility`) using plain English rather than walls of prose.
- Keep each card scannable in under 30 seconds. If an option takes three paragraphs to explain, add a small inline SVG diagram and cut the text.

## 5. Hybrid boards

Real projects often mix patterns: for example, a live interactive prototype at the top, two visual side-by-side cards below it, a multi-select checklist for v1 scope extras, and a progressive split toggle on one dimension.

Keep a hybrid board cohesive:
- Use the same choice bar (`Option A`, `Option B`, `Option C`, plus `Blend / Mix` and `None / Rethink` where relevant) across every single-choice item.
- When a hybrid board includes a live prototype, keep the live stage paired with the controls that drive it (sticky split-pane on wide viewports, tabbed single-card deck on narrower/inline viewports) rather than forcing the human to scroll back up to see changes.
- Keep all items inside the same `items[]` array in the exported JSON, using a `kind` field (for example `"single"`, `"multi_select"`, `"parameters"`) only when the board mixes different item shapes.
- Put the overall summary and export bar at the bottom (and optionally mirror Copy/Download in a sticky top bar for long boards) so the human can export at any point with one click.
