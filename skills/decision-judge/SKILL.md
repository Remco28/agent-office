---
name: decision-judge
description: Turn free-form human preferences, goals, and taste into a structured project rubric and run fast, calibrated evaluation or multi-variant ranking with `agent-media judge` powered by `gemini-decision-2`. Covers designing candidate sweeps sized to generator cost, asking broad clarifying questions when rubric criteria are thin, decomposing taste into atomic gates and weighted axes, saving rubrics inside the project repository, running two-stage ranking funnels with wildcard slots, handing finalists to `decision-board`, and calibrating rubrics from returned human picks. Use whenever the human wants to judge, filter, or rank images, designs, writing, docs, models, audio, or video.
---

# Decision judge

Use this workflow when the human wants fast, repeatable judgment across one or many candidates such as generated images, UI iterations, prose drafts, technical docs, model responses, audio, or video. It pairs your reasoning with `agent-media judge` backed by `gemini-decision-2`.

## Why this split works

- **You act as the taste compiler.** You turn free-form conversation, project docs, and past feedback into crisp atomic criteria that capture real goals and deal-breakers.
- **`gemini-decision-2` acts as the fast scoring engine.** It evaluates up to 1,000 discrete closed-set questions against a single shared multimodal input in one forward pass at `$0.10` per million input tokens and `$0` output tokens. Shared input is billed once per candidate, so 15 to 25 well-chosen atomic questions cost nearly the same as 2 vague questions while producing far sharper separation.
- **[`decision-board`](../decision-board/SKILL.md) handles the final human taste call.** Instead of showing the human 50 candidates, narrow the field to the top 3 to 5 finalists plus 1 or 2 bold wildcards and let the human pick cleanly in HTML.

## Designing the experiment (skip if candidates already exist)

Rubrics only work as well as the candidates you feed them. When you are generating variants to tune code, visuals, or prompts:
- **Size the batch to generator cost, not judge cost:** Judging is fractions of a cent per item, so go wide (50–200+) when candidate generation is free or cheap (code sweeps, Blender renders, CSS/HTML, prose) and stay narrow (6–20) when generation is paid (image/video APIs).
- **Isolate one layer at a time:** Do not bury a small deterministic parameter tweak inside stochastic generation noise. Tune the cheap, deterministic layer directly first, then sweep stylization or prompts separately.
- **Prefer coarse-to-fine over giant flat grids:** Two or three focused rounds of 30–50 beat 1,000 blind samples. Stop once finalists sit inside the judge's noise floor — past that, more variants reward-hack the judge instead of improving real craft. Hand the top 3 to 5 plus wildcards to `decision-board` for the human tie-breaker.
- **Anchor against a target when one exists:** When matching a real photo, spec, or reference, pass `[Reference | Candidate]` together rather than judging in a vacuum.

## Step 1: Gather intent and check coverage

1. Read any existing rubric in the project repository first, such as `rubrics/*.json` or `docs/rubrics/*.json`, along with relevant project docs or Agent Office memories on taste and constraints.
2. Listen to what the human asked for in free-form speech and draft candidate gates and craft axes mentally.
3. **Check whether you have enough concrete parameters.** A strong rubric usually has 8 to 25 crisp atomic questions split across hard gates and weighted axes. Do not pad with filler questions just to reach a big number, and do not try to use all 1,000 slots.
4. **If you cannot fill out a solid set of specific gates and axes without guessing, ask the human 2 to 5 broad clarifying questions first.** Good broad prompts uncover:
   - Hard deal-breakers that instantly disqualify a candidate.
   - Audience, context, or goal the candidate must serve.
   - Trade-offs between competing virtues such as restraint versus boldness, speed versus depth, or literal accuracy versus mood.
   - Concrete dislikes or clichés the human wants eliminated.
   - Reference examples or existing project docs to judge against.

Break each answer down into small, observable, atomic questions. Compound multi-step logic questions produce noisy probabilities; atomic perception and craft questions produce calibrated, high-accuracy signals.

## Step 2: Write the rubric in the project repository

Save the rubric inside the current project repository, for example `rubrics/<topic>.json` or `docs/rubrics/<topic>.json`, so git tracks how taste evolves across rounds.

Use the `agent-media-rubric/v1` schema:

```json
{
  "schema": "agent-media-rubric/v1",
  "name": "homepage-copy-v1",
  "goal": "Direct, trustworthy homepage copy with specific proof and zero generic hype.",
  "context_files": ["docs/BRAND.md"],
  "gates": [
    {
      "id": "no_buzzword_hype",
      "instructions": "Does the text rely on generic marketing buzzwords or hollow hype claims?",
      "fail_when": "yes",
      "min_conf": 0.75
    },
    {
      "id": "no_factual_contradiction",
      "instructions": "Does the text contradict any concrete fact in the reference context?",
      "fail_when": "yes",
      "min_conf": 0.75
    }
  ],
  "axes": [
    {
      "id": "clarity_of_opening",
      "weight": 2.0,
      "type": "score",
      "instructions": "How quickly does the opening tell the reader what this product actually does?",
      "criteria": [
        "Vague or throat-clearing; reader still does not know what it does.",
        "Somewhat clear after a slow setup.",
        "Clear in the first two sentences.",
        "Immediate, concrete, and unmistakable in the first line."
      ]
    },
    {
      "id": "voice_restraint",
      "weight": 1.5,
      "type": "noul",
      "prefer": "yes",
      "instructions": "Does the prose sound calm, specific, and human rather than pushy or AI-generated?"
    },
    {
      "id": "primary_tone",
      "weight": 1.0,
      "type": "choice",
      "prefer": "grounded",
      "instructions": "Which tone best describes the draft?",
      "criteria": {
        "grounded": "Plainspoken, specific, and restrained",
        "corporate": "Formal, safe, and generic",
        "salesy": "Over-excited, breathless, or promotional"
      }
    }
  ],
  "compare_criteria": "Best overall fit for direct, specific, restrained copy that earns trust immediately."
}
```

Rubric design rules:
- Put binary deal-breakers in `gates` with `fail_when` set to `"yes"` or `"no"`.
- Put quality and taste dimensions in `axes` using `score` for ordered 3 to 5 level rubrics, `noul` for yes or no craft checks with `prefer`, and `choice` for categorical distinctions with `prefer` or `option_scores`.
- Attach project briefs or style guides in `context_files` so every question evaluates against the project's actual intent.
- Show the human a short plain-English summary of the gates and axes before running a large batch so they can add, drop, or reweight anything in seconds.

## Step 3: Dry-run and execute with `agent-media judge`

Always run `--dry-run` first to verify model resolution, question count, estimated USD cost, and remaining monthly budget.

For checking or scoring a batch against the rubric:

```bash
agent-media judge eval candidates/* \
  --rubric-file rubrics/<topic>.json \
  --out explorations/<round>/eval.json --dry-run
```

For narrowing many candidates such as 10 to 50+ design or writing iterations down to finalists:

```bash
agent-media judge rank candidates/* \
  --rubric-file rubrics/<topic>.json \
  --stage1-top 8 --wildcards 1 --top 4 \
  --out explorations/<round>/ranking.json --dry-run
```

How `judge rank` works:
1. **Stage 1 triage** runs `rubric.json` in parallel across all candidates, drops hard-gate failures, scores every passing candidate from 0 to 100, and keeps the top `--stage1-top` items plus `--wildcards` single-axis champions or high-dispersion outliers so bold options do not get flattened by averages.
2. **Stage 2 pairwise tournament** runs position-debiased head-to-head `A vs B` and `B vs A` comparisons on the shortlist, computes calibrated win probabilities, and flags `close_call_with_next` when the top contenders sit within a `0.10` margin.

Remove `--dry-run` once the plan looks right.

## Step 4: Hand finalists to `decision-board`

When `judge rank` finishes, do not dump 50 candidates into chat. Follow [`decision-board`](../decision-board/SKILL.md) to build an offline HTML board for the `finalists` array:
- Present the top 3 to 5 finalists plus any tagged wildcard side by side.
- Put a subtle `Recommended` badge on rank `#1` without pre-selecting it, and leave every choice `undecided`.
- Surface key per-axis scores or gate warnings concisely so the human can see why each finalist made the cut.
- Call out any `close_call_with_next` pairs explicitly as pure taste calls.

## Step 5: Calibrate taste when the decision JSON returns

After the human exports JSON from `decision-board`:
1. Archive the returned JSON beside the board and ranking report per `decision-board`.
2. Compare the human's actual pick and notes against `gemini-decision-2`'s axis scores.
3. If the human rejected rank `#1` or called out a missing flaw or strength, update the project's `rubric.json` immediately by adding a new gate, adjusting axis weights, or sharpening question wording.
4. Save only durable, recurring taste rules to the project's design docs or Agent Office memory so the next round starts smarter.
