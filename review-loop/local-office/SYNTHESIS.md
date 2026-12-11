# Design review

Claude Opus 5.5 and Gemini 4 Neon high reviewed the two decisions independently. T3 delivered the briefs as text. No reader needed a shell or Office.

Claude identified the risk of staging local files in bulk, tracked or missing indexed rules, links removed on pull, a changing fallback key and ambiguity about the lead. Preserve tracked paths. Give explicit staging advice, make init restore native links in this checkout and document the upgrade. Make the lead identify itself by its relationship to the user, skip on uncertainty and carry the chosen key or path forward. A saved image takes precedence over the renderer. Changing its path based on Pillow availability would break reuse.

Gemini proposed global harness rules, project enrollment, storing the path on a session row and retaining the Markdown line through compaction. Keep the last idea and local PNGs. Avoid global rules, enrollment and database changes. They affect unrelated projects, depend on the harness or tie a conversation to a single Office check-in. Keep the CLI usable on its own. A separate generated file next to tracked instructions would need explicit loading anyway. Give the lead the manual startup command instead.

These are setup instructions and safeguards. They do not give the daemon authority to identify or authenticate callers. Human decisions remain as recorded in PROBLEM.md.
