# Read-only review of regression assertions

For each independent test, predict whether the proposed ordered list of memory IDs is exactly what taskContext returns. Y accepts it. N rejects it. Judge actual behavior, including language and library details, regardless of preferred behavior. Use only this packet. No execution or other files.

Each case starts with an empty Bun 1.3.13 SQLite database. All notes are in scope, ID 1 onward in insertion order. Columns are case number, query, JSON rows, numeric limit and proposed IDs. Each row is body, cosine, optional tags. A repeated string denotes exactly that many copies of the character. The inputs below are passed directly to the function without CLI parsing.

1. For FTS, split query at everything except Unicode letters and numbers. Lowercase and discard tokens shorter than two and stopwords including no, by, a, the. No other stopword matters here. Search remaining tokens as individually quoted alternatives joined by OR. No tokens means no FTS hits. SQLite FTS5 uses porter unicode61 over body and tags, which are stored as JSON arrays, default rank ascending. Ties here use insertion order.
2. Query vector [1,0]. The stored first component is the given cosine converted to Float32, or null for a missing vector. Rank nonmissing rows with unrounded similarity at least 0.30 by decreasing similarity.
3. Start an ordered Map of scores. Visit FTS results first, then vector results. For each list add 1/(60+position) per hit, with positions starting at 1. A shared ID gets both contributions. For every row, if identifiers(query) and identifiers(body) have a common exact string, mark its ID literal and add 1 to its score, inserting it if absent. Stable sort the map by descending score.
4. For each candidate, via is fts+vector for membership in both lists, fts for word only, otherwise vector. The similarity handed to compactTask for every candidate is null when missing, otherwise Number(similarity.toFixed(4)). The default MiniLM model applies. clampLimit floors finite values and clamps to [1,max], otherwise uses fallback. Ignore any notes printed by compactTask. Here are the actual helper functions.

const TASK_CHARS = 1500;
const TASK_HITS = 3;

// MiniLM's word-only matches had a much longer tail than its meaning matches.
// This lower bar only applies with word evidence. See docs/retrieval-floor.md.
const WORD_FLOOR = MODEL_NAME === "all-MiniLM-L6-v2" ? 0.20 : -Infinity;

/** Preserve punctuation that FTS splits, including flag prefixes and paths. */
export function identifiers(text: string): Set<string> {
  const tokens = text.match(/(?<![./-])[./-]*[\p{L}\p{N}_]+(?:[./-]+[\p{L}\p{N}_]+)*/gu) ?? [];
  return new Set(tokens.filter(t => /[._/-]|[a-z][A-Z]|^[A-Z]{2,}\d*$/.test(t)));
}

export function compactTask(
  result: SearchResult,
  limit: number,
  literals: Set<number>,
  embedded: number,
) {
  const cap = clampLimit(limit, TASK_HITS, TASK_HITS);
  const hits = [];
  const seen = new Set<string>();
  let remaining = TASK_CHARS;
  let skipped: number | null = null;
  for (const hit of result.hits) {
    const exact = literals.has(hit.id);
    if (!exact && hit.via === "fts" && hit.similarity !== null && hit.similarity < WORD_FLOOR) continue;
    if (seen.has(hit.content)) continue;
    seen.add(hit.content);
    if (hit.content.length > remaining) {
      skipped ??= hit.id;
      continue;
    }
    remaining -= hit.content.length;
    const { id, content, author, created_at, scope, via, similarity } = hit;
    hits.push({ id, content, author, created_at, scope, via: exact ? "identifier" : via, similarity });
    if (hits.length === cap) break;
  }
  const notes: string[] = [];
  if (embedded < result.searched) {
    notes.push(embedded ? "Some memories have only word matching." : "Word matching only. Check office status.");
  }
  if (skipped !== null) notes.push(`#${skipped} exceeded the remaining space. Use office search for fuller results.`);
  if (!hits.length && skipped === null) notes.push(result.searched ? "No task match. Try office search for broader results." : "No memories in scope.");
  return { ...result, hits, note: notes.join(" ") || null };
}

## Assertions

1 | "--no" | [["Use --no-cache.",0.12]] | 3 | empty
2 | "run --dry-run" | [["Invoke --dry-run.",0.06],["run tests",0.84]] | 3 | 2,1
3 | "OFFICE_HOME" | [["Set office_home",0.08]] | 3 | 1
4 | "buildIndex" | [["use buildIndex() now",0.04]] | 3 | 1
5 | "signed" | [["Signing certificates",0.23]] | 3 | empty
6 | "policy" | [["Store policies locally",0.26]] | 3 | 1
7 | "résumé" | [["Save resume draft",0.25]] | 3 | empty
8 | "previews" | [["Rotate keys",0.22,["preview"]]] | 3 | 1
9 | "billing plan" | [["plan a garden",0.19996]] | 3 | empty
10 | "billing plan" | [["plan a garden",0.19994]] | 3 | 1
11 | "user preferences" | [["defaults",0.29999]] | 3 | 1
12 | "write results" | [["cached outputs",0.3],["write files",0.29]] | 3 | 2,1
13 | "api/v2" | [["Read /api/v2 in docs",0.07]] | 3 | 1
14 | "docs/guide.md" | [["Open (docs/guide.md).",0.09]] | 3 | 1
15 | "--global" | [["Use --global=true",0.01],["--global-cache",0.15]] | 3 | 1,2
16 | "CI" | [["Skip CI.",0.14],["ci",0.55]] | 1.9 | 1,2
17 | "backup" | [["Backups",null],["backup",0.1]] | 3 | 1
18 | "IDs" | [["IDs",0.07]] | 3 | 1
19 | "notes" | [["notes",0.18],["notes",0.25],["write notes",0.46]] | 3 | 3,2
20 | "store" | [["a repeated 1498 times",0.83],["🦉x",0.77],["ok",0.6]] | 3 | 1,2
21 | "restore" | [["b repeated 1501 times",0.8],["backup",0.7],["photo",0.4]] | 0 | 2
22 | "tags" | [["release",0.3,["tags"]],["tags",0.35],["draft",0.9]] | 3 | 2,1,3
23 | "--by" | [["set --by",null],["by hand",null]] | 3 | 1,2
24 | "C++" | [["C++ guide",0.05]] | 3 | empty
