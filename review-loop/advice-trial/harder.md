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

1 | "backup cache" | [["backup backup backup",0.27],["cache",0.27],["backup",0.27]] | 3 | 2,1,3
2 | "restore index" | [["restore index stable",0.28],["restore",0.22],["index",0.28],["index",0.24]] | 3 | 1,2,3
3 | "notes" | [["notes notes notes notes",0.26],["notes",0.25],["a",0.21,["notes","notes"]]] | 3 | 1,3,2
4 | "output" | [["output brief",0.31],["output output",0.3],["output",0.32]] | 3 | 3,2,1
5 | "image backup" | [["image",0.46],["backup",0.5],["backup image",0.36],["backup rendered",0.25],["backup pending",0.24]] | 3 | 1,2,3
6 | "schedule logs" | [["old logs",0.29],["schedule reports",0.29],["schedule",0.29],["log log log log log",0.29]] | 3 | 4,3,1
7 | "export layout" | [["export",0.42],["layout",0.43],["export layout",0.41]] | 3 | 2,3,1
8 | "sync" | [["sync",0.31],["sync sync sync",0.32],["sync sync",0.33]] | 3 | 2,3,1
9 | "review" | [["review sentence",0.28],["x",0.28,["review"]],["review",0.27]] | 3 | 3,1,2
10 | "café" | [["café",0.25],["caffè",0.25]] | 3 | 1
11 | "archived" | [["archives",0.25],["archiving",0.25],["archive",0.25]] | 3 | 1,2,3
12 | "relational" | [["relate",0.22],["relations",0.25],["related",0.25]] | 3 | 1,2,3
13 | "query" | [["queries",0.23],["queried",0.23],["querying",0.23]] | 3 | 1,2,3
14 | "generously" | [["generous",0.22],["generosity",0.26],["general",0.27]] | 3 | 1,2
15 | "organization" | [["organize",0.22],["organ",0.25],["organizational",0.28]] | 3 | 1,2
16 | "các" | [["cac",0.25],["cấc",0.27]] | 3 | 1,2
17 | "export draft" | [["export files",0.25],["export",0.22],["draft",0.27],["report",0.28],["another",0.25]] | 3 | 3,2,1
18 | "cache" | [["cache",0.19995],["cache cache",0.19994999]] | 3 | 1
