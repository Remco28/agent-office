# The relevance floor belongs to the model

*Moved from the README on 27 Oct 2026. It is for whoever changes the embedding model or `OFFICE_MIN_SIM`.*

**The floor is absolute, so it belongs to the model.** `OFFICE_MIN_SIM` is a raw cosine cut-off, and different models give unrelated text very different scores. Two models cannot share one floor. The numbers below come from 16 real notes on this machine, 14 answerable and 8 unanswerable queries, on the CPU, through the same `encode()` the sidecar uses.

| model | right note scores | a question with no answer scores | usable floor |
|---|---|---|---|
| `all-MiniLM-L6-v2`, the default | 0.30 to 0.73 | 0.14 or less | **0.25 to 0.30** |
| `BAAI/bge-small-en-v1.5` | 0.57 to 0.86 | up to 0.59 | about 0.59 |

bge-small ranks no better here. It put the right note first for 12 of 14 queries, against 13 of 14 for MiniLM. It also pushes every score upward, so at the default floor of `0.30` it answered every nonsense query with eight vector hits. That breaks the rule that an empty result is real. A query-side instruction prefix does not bring the gap back. It lowers the right note to 0.57 while nonsense stays at 0.59.

If you switch models, re-tune `OFFICE_MIN_SIM` in the same change and re-embed every note. An embedding does not record which model made it. A store with embeddings from two models compares two different vector spaces and returns wrong similarities without any error.

## Checking compact task lookup

`office context --task` shares ranking and scope with plain search. It considers up to 50 candidates before selecting up to three distinct complete memories. A literal technical name such as `QUEUE_LIMIT`, `--dry-run` or `docs/guide.md` gets priority when spelling and case match. To look up a flag on its own, put it after the end of options, as in `office context --task -- --dry-run`.

Meaning matches still need `OFFICE_MIN_SIM`. With the default MiniLM model a word match alone needs a cosine of at least 0.20 if a vector is available. This screens out many coincidences where just one ordinary word overlaps. Literal names bypass that check. Other models retain word matches until calibrated separately. Missing vectors leave word matches available and the response reports the limitation. Ordinary search keeps its original behavior.

Run `bun tests/eval-recall.ts` with the model cached locally. It uses an in-memory database and synthetic decisions. It compares short notes, the same notes with generic padding and the same notes with a reason. For each variant it reports cosine similarities to later tasks, missed targets in the first three results, literal names missed at rank one and unrelated queries that returned anything.

The 0.20 cutoff came from an earlier exploration with different tasks. On this separate fixture with MiniLM and a 0.30 meaning floor, both searches found 2 of 12 short decisions, 3 with padding and 10 with reasons. All 12 literal names ranked first. With reasons, unrelated questions produced matches in 8 of 12 cases for plain search and 4 for task lookup. A different author should write fresh queries before any further tuning. The same author wrote these decisions and questions, and the set is small.
