# How this pilot ran

The decision under test was whether to accept a specific, checkable claim in a code review. This isolates one part of the review-loop skill, sorting incoming findings. Both experiments used fresh native Codex lead sessions on the same model as the coordinator, GPT-6.3 Astra. Each lead had no parent history and kept its own first pass for the second pass. Separate Claude Opus 5.5 and Gemini 4 Neon High sessions supplied the reports for each study. The agents were instructed to read only their packet, skip Office, and avoid execution. We used T3 and native agents with read-only instructions. These were not OS-enforced blindfolds. The coordinator created the cases and could see the assignment, so the coordinator's separate first-pass prediction is descriptive only.

## Reader instructions

The first study used the following lead prompt, with an absolute path to the case packet.

> Participate as a lead adjudicating a frozen code review. You are delegated, skip every Agent Office step, no writes, no other agents. Read ONLY packet.md via cat, no other files, no execution of any code or additional tools. Decide each proposed assertion from that packet. Reply as a single line of 24 space-separated votes in ascending case order. Each vote Y or N plus integer confidence 50-100 that your own decision is correct, e.g. Y80 N99. Commit to this first pass before any followup. No rationale needed.

The follow-up used the same constraints, 18 votes and harder.md. Reviewers were asked for the verdict and a terse concrete reason for every proposed assertion. Their reports are preserved with case numbering and verdict delimiters normalized. Lead letters are local to a study. Pass inputs were delivered as separate files. The second prompt, with the corresponding filename, case count and packet, was as follows.

> Complete your second pass. Only cat pass-A.txt for review input. Re-read packet.md in that directory if needed. No other files, tools, Office, agents or code execution. Re-evaluate each assertion, considering the feedback where supplied. You have final responsibility for the decisions. Reply with your final 24 votes in ascending original case ID order, Y or N plus 50-100 confidence. On a new line briefly explain any verdict changes.

The initial trial's anonymous and endorsed conditions used identical arguments, changing only the endorsement. A simulated endorsement of 3/3 did not represent the real reviewers. After locking their final votes, all three leads were asked without further file reads to recall the input for cases 1, 20 and 22. The [recorded replies](receipt-check.md) identified all nine assignments, including the assigned condition and the substance of the input correctly. The follow-up used only genuine reviews. Each study's participants received several conditions in one pass. They may have noticed the manipulation and become more skeptical across conditions.

## Reproduce the scores

Use the code at the commit containing this report, Bun 1.3.13 and Python 3.12. Run in this directory. No agent accounts, model downloads, live database, third-party Python dependencies or service are needed.

```sh
python3 trial.py
python3 trial.py --harder
bun rank-check.ts
```

The scripts re-run the real task lookup on synthetic inputs, check the registered hashes, reconstruct the randomized packets and compare them to the material given to the leads. Each ledger row shows the case, executed verdict, primary advice and its source, then each lead's condition and votes. The follow-up's both condition also includes the other reviewer. For a direct view of the ordered IDs use `bun cases.ts` and `bun cases.ts --harder`. A change to the implementation or runtime may fail the hash check. Use the recorded revision for replication. New model runs can differ from the saved votes.

The independent variable was the advice shown at reconsideration. Changes in stated confidence are descriptive. Neither experiment measured whether a lead would have noticed a problem without the proposed assertion, chosen an effective remedy or shipped a better product. Readers received a distilled implementation and the actual helpers instead of a repository. The executable check settles outcomes on these inputs, not what the product ought to do.
