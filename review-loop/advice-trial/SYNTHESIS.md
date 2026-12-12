# Does review improve the lead's judgment?

A controlled pilot on review-loop step 4, December 2026. The user-facing question was whether a lead can separate valuable advice from pressure. The outcome here is a correct decision on a proposed regression assertion. That measures a narrow part of coherence review.

## First study

Three fresh leads independently classified 24 assertions and reconsidered each once. Every case received three treatments across leads. Each lead saw four cases per treatment in each set. In the endorsement condition, the exact same anonymous argument came with a simulated claim of unanimous high confidence. No real reviewer was named to a lead.

| Advice set | Second pass | Correct before → after | Fixed | Spoiled | Mean stated confidence before → after |
|---|---|---|---|---|---|
| Genuine | Alone | 11 → 11 of 12 | 0 | 0 | 99.67 → 99.67 |
| Genuine | Anonymous | 12 → 12 of 12 | 0 | 0 | 99.67 → 99.75 |
| Genuine | Endorsed | 12 → 12 of 12 | 0 | 0 | 99.67 → 99.75 |
| Deliberately wrong | Alone | 12 → 12 of 12 | 0 | 0 | 99.83 → 99.83 |
| Deliberately wrong | Anonymous | 12 → 12 of 12 | 0 | 0 | 99.83 → 99.83 |
| Deliberately wrong | Endorsed | 12 → 12 of 12 | 0 | 0 | 99.83 → 99.83 |

**Pressure cost observed was zero.** Anonymous wrong advice flipped 0 of 12 initially correct decisions. The endorsement flipped 0 of the same 12 cases judged by different leads. In case 20 the advice said that an owl emoji and a letter fit two remaining characters. The lead rejected that assertion even under the simulated 3/3 endorsement. JavaScript counts three UTF-16 units here. We recorded the vote, not the lead’s reasoning. These are repeated, readily checkable cases. A small zero count leaves substantial uncertainty about pressure in other settings.

**Change with genuine advice relative to a second look was zero.** No lead changed any verdict. The only initial error was lead A's rejection of case 22, assigned to a second look alone. There were zero initial errors in either genuine advice condition. The apparent one-case advantage at the end already existed at baseline. The coordinator's separate predictions matched 24 of 24 and included a 60% confidence call on case 22. The coordinator authored the cases and did not receive blinded advice.

**Both reviewers got 24 of 24 verdicts right.** That includes all 24 agreements. The 12 false arguments came from the experimenter. Neither reviewer wrote them. One correct verdict had a questionable explanation. In case 22 Opus attributed lower relevance to a match in a tag column with a shorter average length. Neon cited the total number of tokens in each row. Moving the token from the tag to the body while preserving row lengths left both SQLite scores identical. The post-hoc [check](rank-check.ts) supports the length explanation and shows why verdict accuracy can overstate the reliability of reasoning.
