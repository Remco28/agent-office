import type { Database } from "bun:sqlite";
import { clampLimit, dumpTags, parseTags, SCOPE_GLOBAL, SCOPE_PROJECT, type MemoryRow } from "./db";
import { dot, packing, unpacking, type Embedder } from "./embed";
import { compactTask, identifiers } from "./task";
import { minSimilarity } from "./paths";
import { scopeProjects, normalizeProject, scopeClause } from "./scope";

export type Memory = {
  id: number;
  content: string;
  tags: string[];
  project: string | null;
  author: string | null;
  scope: string;
  created_at: string;
};

export type Hit = Memory & {
  /** Rank fusion only — useful for ordering, meaningless as confidence. */
  score: number;
  /** Cosine similarity, or null when no embedding was available. */
  similarity: number | null;
  via: "fts" | "vector" | "fts+vector" | "recent";
};

export type SearchResult = {
  hits: Hit[];
  searched: number;
  floor: number;
  project: string | null;
  /** "project" = that project plus the everywhere notes; "global" = everywhere only. */
  scope: "project" | "global";
};

export type SearchOptions = {
  project?: string | null;
  minSimilarity?: number;
};

const RRF_K = 60;
const COLUMNS = "id, content, tags, project, author, scope, created_at";

/**
 * Function words carry no retrieval signal, and leaving them in makes a
 * meaningless question ("the and for") match half the store. Dropping them is
 * what lets an empty result mean "nothing here" instead of "eight near-misses".
 */
const STOPWORDS = new Set(
  `a about after all also an and any are as at be because been before being but by can
   could did do does doing for from had has have having he her here hers him his how i if
   in into is it its just me might more most must my no nor not of on or our ours out over
   own she should so some such than that the their theirs them then there these they this
   those to too under up us very was we were what when where which while who whom why will
   with would you your yours`
    .split(/\s+/)
    .filter(Boolean),
);

function publicMemory(row: MemoryRow): Memory {
  return {
    id: row.id,
    content: row.content,
    tags: parseTags(row.tags),
    project: row.project,
    author: row.author,
    scope: row.scope,
    created_at: row.created_at,
  };
}

/**
 * The `WHERE` fragment for a scope. Every state has a definite answer.
 *
 * No project is *not* "everything": it means this session never named a
 * target, so only the notes that apply everywhere are in scope. `scopeClause`
 * already states that rule for the empty match list, and a project name the
 * office has never heard of lands on the same rule — an unanswered read is
 * empty, never the whole store. A session that declares nothing therefore gets
 * the same answer in every store, which is what makes it a rule rather than an
 * accident.
 */
function scopeFragment(
  db: Database,
  project: string | null | undefined,
): { sql: string; params: string[] } {
  return scopeClause(project ? scopeProjects(project) : []);
}

/**
 * The ids a read in this scope may touch — always a set, never "no filter",
 * so the ranking stages below cannot leak a memory from outside the scope.
 */
function scopedIds(db: Database, project: string | null | undefined): Set<number> {
  const { sql, params } = scopeFragment(db, project);
  const rows = db
    .query(`SELECT id FROM memories WHERE 1=1${sql}`)
    .all(...params) as { id: number }[];
  return new Set(rows.map((row) => row.id));
}

function loadByIds(db: Database, ids: number[]): MemoryRow[] {
  if (!ids.length) return [];
  const placeholders = ids.map(() => "?").join(",");
  return db
    .query(`SELECT ${COLUMNS} FROM memories WHERE id IN (${placeholders})`)
    .all(...ids) as MemoryRow[];
}

export async function remember(
  db: Database,
  embedder: Embedder | null,
  input: {
    content: string;
    tags?: string[];
    project?: string | null;
    author?: string | null;
    scope?: string | null;
    /** Legacy alias for `project`; the old CLI flag wrote this. */
    source?: string | null;
  },
): Promise<Memory> {
  const content = input.content.trim();
  if (!content) throw new Error("empty memory");
  const tags = dumpTags(input.tags);
  const scope = input.scope === SCOPE_GLOBAL ? SCOPE_GLOBAL : SCOPE_PROJECT;
  const rawProject = input.project ?? input.source ?? null;
  const project = rawProject?.trim() ? normalizeProject(rawProject) : null;
  const author = input.author?.trim() || null;
  const created_at = new Date().toISOString();
  let blob: Buffer | null = null;
  if (embedder) {
    try {
      const vector = await embedder.encode(content);
      if (vector) blob = packing(vector);
    } catch {
      blob = null;
    }
  }
  const row = db
    .query(
      `INSERT INTO memories (content, tags, project, author, scope, created_at, embedding)
       VALUES (?, ?, ?, ?, ?, ?, ?)
       RETURNING ${COLUMNS}`,
    )
    .get(content, tags, project, author, scope, created_at, blob) as MemoryRow;
  return publicMemory(row);
}

export function getMemory(db: Database, id: number): Memory | null {
  const row = db
    .query(`SELECT ${COLUMNS} FROM memories WHERE id = ?`)
    .get(id) as MemoryRow | null;
  return row ? publicMemory(row) : null;
}

export function forget(db: Database, id: number): boolean {
  return forgetMemory(db, id) !== null;
}

/**
 * Delete a memory and hand back what it said. The delete is final and leaves
 * no trace in the store, so the reply is the last place the old text, its
 * author and its date exist. An agent correcting a wrong memory needs them to
 * say in the new one what was believed before.
 */
export function forgetMemory(db: Database, id: number): Memory | null {
  const row = db
    .query(`DELETE FROM memories WHERE id = ? RETURNING ${COLUMNS}`)
    .get(id) as MemoryRow | null;
  return row ? publicMemory(row) : null;
}

export type ScopedForgetResult =
  | { status: "deleted"; memory: Memory }
  | { status: "missing" }
  | { status: "out_of_scope"; memory: Memory };

/**
 * Delete a memory only when it is in the caller's scope, in one transaction.
 * Global memories belong to every scope and stay forgettable from anywhere, as
 * `globalMemoryNote` instructs. Legacy project memories with `project IS NULL`
 * are unreachable by scoped reads and stay forgettable only by an unscoped
 * caller (`project === null`) cleaning up records found through `office list`.
 */
export function forgetMemoryInScope(
  db: Database,
  id: number,
  project: string | null,
): ScopedForgetResult {
  return db.transaction((): ScopedForgetResult => {
    const existing = getMemory(db, id);
    if (!existing) return { status: "missing" };
    if (existing.scope !== SCOPE_GLOBAL && existing.project !== project) {
      return { status: "out_of_scope", memory: existing };
    }
    const deleted = forgetMemory(db, id);
    return deleted ? { status: "deleted", memory: deleted } : { status: "missing" };
  })();
}

/** What `forget` answers with, so a correction keeps its reason. */
export const FORGOTTEN_NOTE =
  "deleted for good; `forgotten` is the last copy. If it was wrong rather than out of date, " +
  "remember the corrected fact now, and say in it what was believed before, who recorded it and why it changed";

/**
 * Every memory, newest first, whatever it belongs to. This is the human's view
 * — `office list` — not a read an agent gets by accident: the reads a session
 * makes (`search`, `context`, `begin`) go through `listMemoriesInScope`.
 */
export function listMemories(db: Database, limit = 20): Memory[] {
  const rows = db
    .query(
      `SELECT ${COLUMNS} FROM memories
       ORDER BY id DESC
       LIMIT ?`,
    )
    .all(clampLimit(limit, 20, 200)) as MemoryRow[];
  return rows.map(publicMemory);
}

/**
 * Recent memories inside a scope, newest first. With no project that is the
 * notes that apply everywhere, so an unscoped session cannot read across
 * projects through the recent-list path either.
 */
export function listMemoriesInScope(
  db: Database,
  limit: number,
  project: string | null | undefined,
  /** Leave out the memories that apply everywhere, before the limit is applied. */
  opts: { excludeGlobal?: boolean } = {},
): Memory[] {
  const { sql, params } = scopeFragment(db, project);
  const notGlobal = opts.excludeGlobal ? ` AND scope != '${SCOPE_GLOBAL}'` : "";
  const rows = db
    .query(
      `SELECT ${COLUMNS} FROM memories
       WHERE 1=1${sql}${notGlobal}
       ORDER BY id DESC
       LIMIT ?`,
    )
    .all(...params, clampLimit(limit, 20, 200)) as MemoryRow[];
  return rows.map(publicMemory);
}

export function listGlobalMemories(db: Database, limit = 20): Memory[] {
  const rows = db
    .query(
      `SELECT ${COLUMNS} FROM memories
       WHERE scope = '${SCOPE_GLOBAL}'
       ORDER BY id DESC
       LIMIT ?`,
    )
    .all(clampLimit(limit, 20, 100)) as MemoryRow[];
  return rows.map(publicMemory);
}

/**
 * What `remember --global` answers with. A global memory is handed to every
 * agent at every check-in, in every project. The store filled with lessons
 * from single projects marked global, and nothing told the writer what the
 * flag costs, so the reply now says it.
 */
export function globalMemoryNote(db: Database, id: number): string {
  const row = db
    .query(`SELECT COUNT(*) AS n FROM memories WHERE scope = '${SCOPE_GLOBAL}'`)
    .get() as { n: number };
  return (
    `saved for every project: every agent that checks in, in any project, is handed this memory ` +
    `(${row.n} are marked this way now). Keep it global only if it is a rule that holds in every project. ` +
    `If it is a lesson from one project or about one skill, run \`office forget ${id}\` and save it ` +
    "in that project without --global, or put it in the skill"
  );
}

export function countMemories(db: Database): number {
  const row = db.query("SELECT COUNT(*) AS n FROM memories").get() as { n: number };
  return row.n;
}

export function countMissingEmbeddings(db: Database): number {
  const row = db
    .query("SELECT COUNT(*) AS n FROM memories WHERE embedding IS NULL")
    .get() as { n: number };
  return row.n;
}

/** Project notes with nothing saying which project — stored, but unfindable by scope. */
export function countUnattributed(db: Database): number {
  const row = db
    .query(
      `SELECT COUNT(*) AS n FROM memories
       WHERE scope = '${SCOPE_PROJECT}' AND project IS NULL`,
    )
    .get() as { n: number };
  return row.n;
}

export function countInScope(db: Database, project: string | null | undefined): number {
  const { sql, params } = scopeFragment(db, project);
  const row = db
    .query(`SELECT COUNT(*) AS n FROM memories WHERE 1=1${sql}`)
    .get(...params) as { n: number };
  return row.n;
}

export function queryTokens(raw: string): string[] {
  const tokens = raw
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .split(/\s+/)
    .map((t) => t.trim().toLowerCase())
    .filter((t) => t.length > 1 && !STOPWORDS.has(t));
  return [...new Set(tokens)];
}

function ftsQuery(raw: string): string | null {
  const tokens = queryTokens(raw);
  return tokens.length ? tokens.map((t) => `"${t}"`).join(" OR ") : null;
}

/**
 * Word matches ranked inside the scope. The scope is applied before the limit,
 * not after: ranking the whole store first let a busy project fill every slot,
 * and a quiet project's own exact match was cut before the filter saw it.
 */
function ftsRank(
  db: Database,
  query: string,
  limit: number,
  scope: { sql: string; params: string[] },
): number[] {
  const match = ftsQuery(query);
  if (!match) return [];
  try {
    const rows = db
      .query(
        `SELECT memories_fts.rowid AS id
         FROM memories_fts JOIN memories ON memories.id = memories_fts.rowid
         WHERE memories_fts MATCH ?${scope.sql}
         ORDER BY memories_fts.rank
         LIMIT ?`,
      )
      .all(match, ...scope.params, limit) as { id: number }[];
    return rows.map((r) => r.id);
  } catch {
    return [];
  }
}

/** Similarity for every embedded memory, plus the best ones in order. */
function vectorRank(
  db: Database,
  queryVec: Float32Array,
  limit: number,
  allowed: Set<number>,
): { ranked: number[]; sims: Map<number, number> } {
  const rows = db
    .query("SELECT id, embedding FROM memories WHERE embedding IS NOT NULL")
    .all() as { id: number; embedding: Uint8Array }[];
  const sims = new Map<number, number>();
  const scored: { id: number; score: number }[] = [];
  for (const row of rows) {
    const vec = unpacking(row.embedding);
    // Out-of-scope rows are skipped before ranking for the same reason as
    // ftsRank: otherwise they take the top slots and are then thrown away.
    if (!vec || !allowed.has(row.id)) continue;
    const score = dot(queryVec, vec);
    sims.set(row.id, score);
    scored.push({ id: row.id, score });
  }
  scored.sort((a, b) => b.score - a.score);
  return { ranked: scored.slice(0, limit).map((s) => s.id), sims };
}

function rrf(rankings: number[][]): Map<number, number> {
  const scores = new Map<number, number>();
  for (const ranking of rankings) {
    ranking.forEach((id, index) => {
      scores.set(id, (scores.get(id) ?? 0) + 1 / (RRF_K + index + 1));
    });
  }
  return scores;
}

/**
 * What to show for this question, given everything known about scope.
 *
 * Two things are filters, not scores. Word matches are kept on their own
 * evidence — an exact term is a real signal regardless of vectors. Meaning-only
 * hits must clear the similarity floor, so a question with no answer returns
 * nothing rather than a page of weak matches.
 */
export async function searchDetailed(
  db: Database,
  embedder: Embedder | null,
  query: string,
  limit = 8,
  opts: SearchOptions = {},
): Promise<SearchResult> {
  const { result } = await rankMemories(db, embedder, query, limit, opts);
  return result;
}

export async function taskContext(
  db: Database,
  embedder: Embedder | null,
  query: string,
  limit = 3,
  opts: SearchOptions = {},
) {
  if (!query.trim()) throw new Error("task description required");
  // Leave room for filtering, duplicates and complete notes that do not fit.
  const { result, literals, embedded } = await rankMemories(db, embedder, query, 50, opts, identifiers(query));
  return compactTask(result, limit, literals, embedded);
}

async function rankMemories(
  db: Database,
  embedder: Embedder | null,
  query: string,
  limit: number,
  opts: SearchOptions,
  names?: Set<string>,
) {
  const literals = new Set<number>();
  const q = query.trim();
  const cap = clampLimit(limit, 8, 50);
  const project = opts.project ? normalizeProject(opts.project) : null;
  const floor = opts.minSimilarity ?? minSimilarity();
  const allowed = scopedIds(db, project);
  const searched = allowed.size;
  const base = { searched, floor, project, scope: project ? "project" : "global" } as const;

  if (!q) {
    const recent = listMemoriesInScope(db, cap, project);
    const result: SearchResult = {
      ...base,
      hits: recent.map((memory, index) => ({
        ...memory,
        score: Number((1 / (index + 1)).toFixed(6)),
        similarity: null,
        via: "recent",
      })),
    };
    return { result, literals, embedded: 0 };
  }

  const fts = ftsRank(db, q, cap * 3, scopeFragment(db, project));
  let vec: number[] = [];
  let sims = new Map<number, number>();
  if (embedder) {
    try {
      const encoded = await embedder.encode(q);
      if (encoded) {
        const ranked = vectorRank(db, encoded, cap * 3, allowed);
        sims = ranked.sims;
        vec = ranked.ranked;
      }
    } catch {
      vec = [];
    }
  }

  // Two kinds of evidence, each judged on its own: a word that is really in
  // the text, and a meaning that clears the floor. A memory that merely ranks
  // low in the vector list has not been endorsed by the vector, so it must
  // only reach the output through the other evidence.
  const meaning = new Set<number>();
  for (const id of vec) {
    const similarity = sims.get(id);
    if (similarity != null && similarity >= floor) meaning.add(id);
  }
  const keptVec = vec.filter((id) => meaning.has(id));
  const scores = rrf([fts, keptVec].filter((ranking) => ranking.length));
  // Literal identifiers can consist entirely of stop words, or be pushed
  // out of the candidate list by a common component of a file name.
  if (names?.size) {
    const { sql, params } = scopeFragment(db, project);
    const rows = db.query(`SELECT id, content FROM memories WHERE 1=1${sql}`);
    for (const row of rows.iterate(...params) as Iterable<{ id: number; content: string }>) {
      if (![...identifiers(row.content)].some(name => names.has(name))) continue;
      literals.add(row.id);
      scores.set(row.id, 1 + (scores.get(row.id) ?? 0));
    }
  }

  const ordered = [...scores.entries()].sort((a, b) => b[1] - a[1]).slice(0, cap);
  const rows = loadByIds(db, ordered.map(([id]) => id));
  const byId = new Map(rows.map((row) => [row.id, row]));
  const hits: Hit[] = [];
  for (const [id, score] of ordered) {
    const row = byId.get(id);
    if (!row) continue;
    const word = fts.includes(id);
    const meaningHit = meaning.has(id);
    const similarity = sims.get(id);
    hits.push({
      ...publicMemory(row),
      score: Number(score.toFixed(6)),
      similarity: similarity == null ? null : Number(similarity.toFixed(4)),
      via: word && meaningHit ? "fts+vector" : word ? "fts" : "vector",
    });
  }
  return { result: { ...base, hits }, literals, embedded: sims.size };
}

export async function search(
  db: Database,
  embedder: Embedder | null,
  query: string,
  limit = 8,
  opts: SearchOptions = {},
): Promise<Hit[]> {
  return (await searchDetailed(db, embedder, query, limit, opts)).hits;
}

/** A briefing is a search for "what should I know for this?" */
export async function context(
  db: Database,
  embedder: Embedder | null,
  query: string,
  limit = 8,
  opts: SearchOptions = {},
): Promise<Hit[]> {
  return (await searchDetailed(db, embedder, query, limit, opts)).hits;
}

export async function backfillEmbeddings(
  db: Database,
  embedder: Embedder,
  max = 50,
): Promise<number> {
  if (!embedder.ready) return 0;
  const rows = db
    .query(
      `SELECT id, content FROM memories
       WHERE embedding IS NULL
       ORDER BY id DESC
       LIMIT ?`,
    )
    .all(max) as { id: number; content: string }[];
  let filled = 0;
  for (const row of rows) {
    const vector = await embedder.encode(row.content);
    if (!vector) continue;
    db.query("UPDATE memories SET embedding = ? WHERE id = ?").run(
      packing(vector),
      row.id,
    );
    filled += 1;
  }
  return filled;
}
