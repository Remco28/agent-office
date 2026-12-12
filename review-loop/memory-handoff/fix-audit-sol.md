The indicator is in the reviewed source, and the wording fix restores conventions and hard-won discoveries in the guide, generated instructions and README. The guidance asks leads to search for duplicates and explicitly allows a handoff with no new memory. I found no remaining regression.

- The cue counts distinct retained work items closed strictly after the latest project memory. Both sides use the resolved project key. Global memories, unclaimed work and neighboring projects cannot affect the count. Both writers use ISO UTC timestamps.
- Keep `office work --all` in the README. The CLI sends a scoped request that includes closed items. `office work log --all` requests the cross-project trail.
- Previously, the briefing excluded globals from `memories` and returned them separately as `preferences`. An unscoped briefing therefore already showed `NO_PROJECT_NOTE` even with global preferences on file.
- Reusing `note` and showing a factual count on `peek` preserves the approved indicator without new review state or a write on the peek path. A separate field, a threshold of five and suppressing the peek count are design alternatives. Pruning and forgetting can change subsequent counts as expected.

Static review of the supplied exhibits only. I did not rerun the CLI or tests.
