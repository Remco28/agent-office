---
name: web-design-bold
description: Design and build a website or browser app with one strong, deliberate visual direction instead of template defaults. Covers the first screen, layout, colour, type, imagery, motion and copy, and ends with a screenshot check on desktop and phone sizes. Use when creating or redesigning a site or web app that runs in a browser. Not for desktop apps, including Electron and Tauri ones, which use desktop-polish. Not for creating a brand identity, which is brand-kit. When the project already has a brand kit or design tokens, they win over this skill's taste. When the copy itself is the deliverable, run voice-brief first.
license: Apache-2.0
metadata:
  origin: adapted from google-gemini/demolab skills/gemini-frontend-design 1.0.0, commit 6a5e364
---

# Web design, bold

This is the bold web design approach. A good site commits to one clear visual point of view. Its first screen fits what the page is for. Type, proportion, colour, imagery and motion carry the page, not decoration. Pick the direction before writing code, hold it to the footer, and look at the rendered page before calling it done.

Where a project already has a brand kit, design tokens or a `docs/DESIGN.md`, follow those. This skill fills the gaps they leave. It never overrides them.

## 1. Choose a visual direction for this subject

- If the human asked for a look, mood, era or level of restraint, such as minimalist, brutalist or editorial, commit to it fully.
- If the look is open, take the palette, contrast and rhythm from the subject's real materials, setting and audience, not from what sites in that category usually do.
- Avoid the two colour schemes models fall into. One is warm beige or cream with rust or terracotta, which appears whenever a brief says artisanal, craft, food, warm or names an old decade. The other is dark slate with a neon purple glow. Use them only when the brief asks. Otherwise try something else, such as bold blocks of colour, deep roast, forest, ink or marine darks, cool stone or silver, sunlit pastels, or bright gallery white.

### Navigation and colour

- Keep desktop navigation on one compact line. Make the brand name or wordmark larger or bolder than the menu links.
- On a page that opens with a hero, let the hero's image, colour or gradient run up to the top edge behind a header with no border. If the header stays fixed while scrolling, give it a background once the page scrolls, so content never shows through behind the links.
- In an existing codebase, use its framework and design tokens. When starting fresh, define tokens as `:root` CSS variables or a Tailwind `@theme`. Define the page background, a slightly different second surface, main text, muted text at WCAG AA contrast of `4.5:1` or better, and one accent colour. Add further colours only for real states, such as an error or a selected item.

### Typography

- Use at most two font families. Either use one sans family in several weights, or pair two fonts on purpose. Load them with `<link rel="preconnect">`, `@font-face` or `next/font`.
- Do not add a monospace font for prices, timers or counts. Use `font-variant-numeric: tabular-nums` on the body font. A code, documentation or terminal tool is the exception.
- Pick typefaces for the subject. Do not default every creative or consumer brief to a display serif with a plain sans. A geometric, neo-grotesk or expressive sans is often the stronger choice.
- Use at most three font sizes in the body of the page, for example `--text-heading`, `--text-body` and `--text-sm`. Tell subheadings, buttons and labels apart by weight, family and colour, not by adding sizes in between. A fourth size is allowed only when the human asked for a dense dashboard or data table.
- The hero headline or main `<h1>` and the navbar wordmark do not count against the three sizes. Make them large. Never put text smaller than `13px` above the fold.
- Set all body paragraphs and body lists at the same size. Do not make the first paragraph a larger lead paragraph, and do not shrink lists to caption size.
- Use sentence case for labels and table headers, not tracked-out capitals. Keep body lines to `65ch` or less. Tighten display type tracking to between `-0.02em` and `-0.05em`.

## 2. Fit the first screen to the page

- Some pages should open straight into their content with no hero. These are news front pages, blogs, dashboards, analytics consoles, documentation, search and directory pages, tools and plain résumés. Open with the masthead and story grid, the workspace or the document itself. Never push articles, controls or data below a full-height banner. A strong title, a tight grid and a lead image do the work instead.
- Pages for brands, products, shops, events, portfolios and long stories can open with a hero. Do not use the half-and-half template, where a left column holds the headline, a paragraph, a button, a link, a rule and a row of stats, beside a box of media on the right. A headline squeezed into half the width loses its weight, and every site built this way looks the same. Give the headline and the main visual the full width, the centre or the depth of the screen.
- Keep hero copy short so the scale leads. Set display type large, for example `clamp(3.5rem, 7.5vw, 8rem)` with a line height of `0.9` to `1.0` when the words fit. Under the `<h1>`, write at most one or two short lines, 25 words or fewer, and one main action or a live interactive area. Never add a row of three or four stats or a divider at the bottom of the hero.

### Hero layouts to adapt

These are starting points. Combine them or invent another. Never assign one by type of business.

- A wide centred headline across 70% to 92% of the screen, sometimes with a cutout portrait, small live visual or animated word set inside the headline line itself. One or two centred lines and one button sit below it, above a wide interactive area, product preview or full-width stage that shows above the fold.
- A photograph, portrait or interactive canvas filling the whole screen from the top, at `width: 100%` and `min-height: 100dvh`, behind a header with no border. The headline and action sit in a clear, high-contrast area, such as the lower third or the dead centre.
- Very large lettering running edge to edge behind a cutout subject, product or object, layered with `z-index`, with the title and main action along the bottom.
- Poster-style stacked type filling most of the screen, over blocks of strong colour, a painted gradient along the top, shapes running off the edges, or a headline stretched diagonally from corner to corner.

### Moving headline type

Where it improves a hero, animate the type with purpose. Words or lines can enter one after another, run along a curved `<svg><textPath>`, or respond with a small change in weight or tracking. The headline must be readable before any animation runs, never stuck at `opacity: 0`, and must respect `prefers-reduced-motion`. Follow the motion rules in section 3.

### Below the fold

Keep the first screen's colour, surface craft and interactivity going to the footer. Vary the pace with full-width sections, interactive tools, uneven editorial splits and quiet reading sections. Do not drop into rows of three identical cards after the first screen.

## 3. Imagery and motion

### Images

- Leave decorative photos out of dense workspaces, where they compete with the controls.
- Where an image earns its place, use a custom one, one image per item, never one reused for several. If an image generation tool is available on this machine, use it. The office briefing lists this machine's tools. Save generated images inside the project and reference them by project-relative path. Otherwise draw the visual as inline SVG, CSS or canvas, or use images the human supplied. Never guess external image URLs and never reference a file path that exists only on this computer.
- Generate each image at the aspect ratio of its container, such as 16:9, 4:5, 3:2 or 1:1. Keep lighting and palette the same across a set. Describe each image in one to three plain sentences about the subject's real world.
- For a full-screen photo or a cutout behind text, compose the image with clear empty space or a clean edge between subject and background, so the text meets WCAG AA contrast without a dark overlay across the whole image.

### Motion

- Use scroll effects only where they tell the story, such as a pinned section that steps through a diagram or product view, or reveals driven by `animation-timeline` or `requestAnimationFrame`. Size them for laptops and phones. On tools, news feeds, recipes, data views and sidebar menus, keep scrolling native and immediate.
- Keep interface transitions short, `140ms` to `240ms`, with an ease-out curve such as `cubic-bezier(0.22, 1, 0.36, 1)`. Never use `ease-in` or `transition: all`.
- Animate only `transform` and `opacity` on ordinary HTML elements. The browser hands those to the graphics card. Never animate `clip-path`, `filter`, blur, shadows, sizes or positions, and never animate a transform on a group inside an SVG or on a blurred element. The browser redraws those on the main thread every frame, and on a past project a single such animation held a CPU core at 20% to 50%, even while scrolled out of view. Put the animation on the outer element, not on what it contains.
- A canvas or shader background redraws every frame. Pause it when it is off screen or the tab is hidden, and check the page's CPU use in the browser's performance panel.
- No looping idle animation, such as bobbing or pulsing. Honour `@media (prefers-reduced-motion: reduce)`.

## 4. Patterns to avoid

- No small labels above headings. Start each section with its `<h1>` or `<h2>`. Do not put an eyebrow or kicker label, a line in capitals, or a "Location · Batch · Status" line above a heading.
- No decorative chips, badges or tags of any shape above headings, on images or inside cards. Show metadata with plain type. Keep bordered and pill shapes for things you can click, and for real status cells in data tables and API references.
- No walls of buttons. Give each marketing or content section at most one main button. Do not pair every button with a second link or outline button unless the task really has two separate actions. When visitors choose a mode, size, filter or setting, use a segmented toggle, tabs, radio buttons, switches, a `<select>` or direct interaction, not a row of separate buttons.
- No cards inside cards. Group content with space, `1px` dividers or a tinted surface.
- No decorative numbering. Do not put `01`, `02`, `[ 01 / 04 ]` or Roman numerals before headings unless the steps really happen in that order. Leave out fake "LIVE" dots, "SCROLL" hints and rotated text along the edge.
- Write copy for the customer. Say what the product does and how it helps. Cut manifestos, filler words such as seamless, elevate and reimagined, piles of adjectives, and remarks about the design itself. Lead headings with the benefit, not the spec: "Lightweight shell", not "2.6 kg Cabin Mass". Keep each headline whole, without a `<br><em>` italic split. Use no em dashes or spaced en dashes in generated copy, in the HTML or in JavaScript strings. Keep text the human supplied exactly as given.

## 5. Check before finishing

### Check the code and copy

Go through every item:

- [ ] **First screen.** Content pages, workspaces, docs, dashboards, tools and résumés open straight into their content with no hero. Hero pages use a full-width layout that reaches the top edge, with 25 words or fewer of supporting copy, one main action and no stats row.
- [ ] **Type.** At most two font families, with `tabular-nums` instead of a monospace font unless the site is a code, docs or terminal tool. At most three body sizes below the hero, or four for a requested dense dashboard or table. The hero `<h1>` and the wordmark are exempt. Paragraphs and lists share one size. Labels use sentence case. Nothing above the fold is smaller than `13px`.
- [ ] **No clutter.** Sections start with their heading and no eyebrow label. No decorative chips, badges or tags of any shape. No decorative `01`, `02` or Roman numeral prefixes, and no fake "LIVE" or "SCROLL" cues. At most one main button per section, with non-button controls for choices. No cards inside cards.
- [ ] **Copy and motion.** Headings lead with benefits, not numbers or specs. Headlines are whole, with no `<br><em>` split. Generated copy in HTML and JavaScript has no em dashes or spaced en dashes. Transitions name their properties and never use `transition: all`. Only `transform` and `opacity` are animated. Reduced motion is honoured.

### Look at the rendered page

If you can drive a browser or take screenshots on this machine, check the briefing's tool list, then:

1. Run the project's dev server or a local HTTP server so web fonts and assets load. A page opened from a file path often renders without them.
2. Capture the desktop first screen, then scroll and capture the sections below it at real desktop window height. Capture the phone view at `390×844`.
3. Look at each screenshot yourself. Check that the desktop navigation fits on one line, the fixed header separates cleanly once scrolled, nothing overlaps, the three body sizes hold to the footer, nothing scrolls sideways and no display word is cut off, on desktop or phone.
4. Fix what you find in one focused pass.

If you cannot render the page, say so in your report and list what you could not check.

## Source

Adapted from `gemini-frontend-design` 1.0.0 in [google-gemini/demolab](https://github.com/google-gemini/demolab), commit `6a5e364`, under the Apache License 2.0, a copy of which is in [`LICENSE`](LICENSE). Changes made here: renamed, rewritten in this repository's house style, scoped to browser sites and apps with pointers to desktop-polish, brand-kit and voice-brief, tool names replaced with general guidance, and the motion rules limited to properties the browser can animate cheaply.
