# Light review of the memory handoff change

Reviewed change ed24e72 to f4f0211, already built. Check just the capture and handoff wording, reminder calculation, docs and tests. The lead instructions in the developer guide and generator say to search first, save durable information with reasons and reflect before a handoff, close or subject change. The README describes the workflow. The briefing uses its existing note field. It counts distinct retained work items with a close strictly later than the latest remaining project memory, or all retained closes when none exists. Ten is the chosen starting threshold. Peek gives the facts and begin adds an optional prompt. There is no acknowledgement flag.

## Lead judgment before peer feedback

I expect the scoped query to hold. It uses the resolved key for both tables and excludes global rules. Repeat prompts and changes after pruning or forgetting are consequences of the agreed approach. A quiet history or a busy one is not evidence by itself of a missed decision. I would keep one cue and avoid more state. The area I am least sure of is the new wording. The old guide named conventions and discoveries. The replacement focuses on human decisions and could narrow what the lead saves. I will check whether it still clearly covers useful discoveries, especially for a lead who reads only the generated section.

The first direct CLI probe refreshed a local guide from the prior version, counted nine then ten closures, checked JSON and text, isolated a neighboring project, preserved the check-in mark on peek and reset after a project memory. A global preference had no effect. Initial scratch archives lacked Git metadata and the root ignore file. Three tests failed on both versions due to that setup. Recheck using complete fixtures before relying on either suite.

Both corrected fixtures passed type checking. Bun passed 210 tests before and 212 after. The original failures disappeared without any source change.
