import type { Database } from "bun:sqlite";
import { normalizeProject, scopeProjects } from "./scope";
import { logCap } from "./paths";
import { clampLimit, type WorkEventKind } from "./db";

export type WorkItem = {
  id: number;
  title: string;
  project: string | null;
  author: string | null;
  opened_at: string;
  /** Derived: a `close` event exists. Never a stored status. */
  closed: boolean;
  closed_at: string | null;
  events: number;
  last_at: string;
  last_note: string | null;
  /**
   * Who wrote that last note. Stored since the log existed and dropped by this
   * query until now — which is how a misattributed item stayed invisible:
   * the note was signed and the signature was discarded before anyone read it.
   */
  last_note_author: string | null;
};

const ITEMS_SQL = `
  SELECT w.id, w.title, w.project, w.author, w.created_at,
         (SELECT COUNT(*) FROM work_events e WHERE e.work_id = w.id) AS events,
         (SELECT MAX(e.created_at) FROM work_events e WHERE e.work_id = w.id) AS last_at,
         (SELECT e.text FROM work_events e
           WHERE e.work_id = w.id AND e.kind = 'note'
           ORDER BY e.id DESC LIMIT 1) AS last_note,
         (SELECT e.author FROM work_events e
           WHERE e.work_id = w.id AND e.kind = 'note'
           ORDER BY e.id DESC LIMIT 1) AS last_note_author,
         (SELECT MAX(e.created_at) FROM work_events e
           WHERE e.work_id = w.id AND e.kind = 'close') AS closed_at
  FROM work w
`;

type RawItem = {
  id: number;
  title: string;
  project: string | null;
  author: string | null;
  created_at: string;
  events: number;
  last_at: string | null;
  last_note: string | null;
  last_note_author: string | null;
  closed_at: string | null;
};

function toItem(row: RawItem): WorkItem {
  return {
    id: row.id,
    title: row.title,
    project: row.project,
    author: row.author,
    opened_at: row.created_at,
    closed: row.closed_at !== null,
    closed_at: row.closed_at,
    events: row.events,
    last_at: row.last_at ?? row.created_at,
    last_note: row.last_note,
    last_note_author: row.last_note_author,
  };
}

function insertEvent(
  db: Database,
  workId: number,
  kind: WorkEventKind,
  text: string,
  author: string | null,
): void {
  db.query(
    `INSERT INTO work_events (work_id, kind, text, author, created_at)
     VALUES (?, ?, ?, ?, ?)`,
  ).run(workId, kind, text, author, new Date().toISOString());
}

export type WorkEvent = {
  id: number;
  kind: WorkEventKind;
  text: string;
  author: string | null;
  at: string;
};

export type WorkEventList = {
  events: WorkEvent[];
  total: number;
  omitted: number;
};

/** Days without an event before an open work item is flagged as stale. */
export const STALE_IDLE_DAYS = 14;
const DAY_MS = 86_400_000;

/**
 * Bounded chronological trail for one work item. When an item has more events
 * than `limit`, keeps the opening event and the most recent tail so callers
 * still see why the work began and where it last stopped.
 */
export function listWorkEvents(db: Database, workId: number, limit = 50): WorkEventList {
  const cap = clampLimit(limit, 50, 200);
  const rows = db
    .query(
      `SELECT id, kind, text, author, created_at
       FROM work_events
       WHERE work_id = ?
       ORDER BY id ASC`,
    )
    .all(workId) as Array<{
    id: number;
    kind: WorkEventKind;
    text: string;
    author: string | null;
    created_at: string;
  }>;
  const all: WorkEvent[] = rows.map((row) => ({
    id: row.id,
    kind: row.kind,
    text: row.text,
    author: row.author,
    at: row.created_at,
  }));
  const total = all.length;
  if (total <= cap) return { events: all, total, omitted: 0 };
  if (cap === 1) return { events: [all[0]], total, omitted: total - 1 };
  const tail = all.slice(-(cap - 1));
  return { events: [all[0], ...tail], total, omitted: total - cap };
}

/**
 * Open work IDs in one project untouched for at least `days` days, oldest
 * touched first with ID as tie-breaker. Checks every open item in the project,
 * even those beyond the briefing's `open_work` preview cap. Adding a note
 * updates `last_at` and naturally clears staleness for another window.
 */
export function staleWorkIds(
  db: Database,
  project: string | null | undefined,
  now = Date.now(),
  days = STALE_IDLE_DAYS,
): number[] {
  if (!project) return [];
  const matches = scopeProjects(project);
  if (!matches.length) return [];
  const cutoff = new Date(now - days * DAY_MS).toISOString();
  const rows = db
    .query(
      `SELECT w.id
       FROM work w
       WHERE w.project IN (${matches.map(() => "?").join(",")})
         AND NOT EXISTS (SELECT 1 FROM work_events e WHERE e.work_id = w.id AND e.kind = 'close')
         AND COALESCE(
           (SELECT MAX(e.created_at) FROM work_events e WHERE e.work_id = w.id),
           w.created_at
         ) <= ?
       ORDER BY COALESCE(
         (SELECT MAX(e.created_at) FROM work_events e WHERE e.work_id = w.id),
         w.created_at
       ) ASC, w.id ASC`,
    )
    .all(...matches, cutoff) as Array<{ id: number }>;
  return rows.map((row) => row.id);
}

export function getWork(db: Database, id: number): WorkItem | null {
  const row = db
    .query(`${ITEMS_SQL} WHERE w.id = ?`)
    .get(id) as RawItem | null;
  return row ? toItem(row) : null;
}

export function openWork(
  db: Database,
  input: { title: string; project?: string | null; author?: string | null },
): WorkItem {
  const title = input.title.trim();
  if (!title) throw new Error("work needs a title");
  // Stored as the key every read matches exactly, like every other write.
  const project = input.project?.trim() ? normalizeProject(input.project) : null;
  const author = input.author?.trim() || null;
  const row = db
    .query(
      `INSERT INTO work (title, project, author, created_at)
       VALUES (?, ?, ?, ?)
       RETURNING id`,
    )
    .get(title, project, author, new Date().toISOString()) as { id: number };
  insertEvent(db, row.id, "open", title, author);
  void pruneLog(db);
  return getWork(db, row.id)!;
}

export function noteWork(
  db: Database,
  id: number,
  input: { text: string; author?: string | null },
): WorkItem {
  const text = input.text.trim();
  if (!text) throw new Error("note needs text");
  const item = getWork(db, id);
  if (!item) throw new Error(`no work #${id}`);
  if (item.closed) throw new Error(`work #${id} is already closed`);
  insertEvent(db, id, "note", text, input.author?.trim() || null);
  void pruneLog(db);
  return getWork(db, id)!;
}

export function closeWork(
  db: Database,
  id: number,
  input: { text?: string; author?: string | null } = {},
): WorkItem {
  const item = getWork(db, id);
  if (!item) throw new Error(`no work #${id}`);
  if (item.closed) throw new Error(`work #${id} is already closed`);
  insertEvent(db, id, "close", input.text?.trim() || "closed", input.author?.trim() || null);
  void pruneLog(db);
  return getWork(db, id)!;
}

/**
 * What a caller is allowed to ask the trail for. Each arm is a deliberate
 * choice — the scope used to be optional, and leaving it out meant "every
 * project's loose ends", which is the one read a scoped office is supposed to
 * refuse. So the read is now a required argument and there is no way to ask
 * for work by not asking.
 *
 * - `project` is the handover: what this project left unfinished.
 * - `unclaimed` is what was filed with no project at all. Those items belong
 *   to nobody, so showing them to a caller with no project is not a guess —
 *   it is the only way an orphaned handoff is ever found again.
 * - `all` is the whole trail, asked for by name. It is the human's view, the
 *   same kind of read as `office list`.
 */
export type WorkRead =
  | { kind: "project"; project: string }
  | { kind: "unclaimed" }
  | { kind: "all" };

export function listWork(
  db: Database,
  read: WorkRead,
  opts: { includeClosed?: boolean; limit?: number } = {},
): WorkItem[] {
  const limit = clampLimit(opts.limit, 20, 200);
  const where: string[] = [];
  const params: (string | number)[] = [];
  if (read.kind === "project") {
    const matches = scopeProjects(read.project);
    if (!matches.length) return [];
    where.push(`w.project IN (${matches.map(() => "?").join(",")})`);
    params.push(...matches);
  } else if (read.kind === "unclaimed") {
    where.push("w.project IS NULL");
  }
  if (!opts.includeClosed) {
    where.push(
      `NOT EXISTS (SELECT 1 FROM work_events e WHERE e.work_id = w.id AND e.kind = 'close')`,
    );
  }
  const clause = where.length ? ` WHERE ${where.join(" AND ")}` : "";
  const rows = db
    .query(
      `${ITEMS_SQL}${clause}
       ORDER BY COALESCE(last_at, w.created_at) DESC, w.id DESC
       LIMIT ?`,
    )
    .all(...params, limit) as RawItem[];
  return rows.map(toItem);
}

export type WorkEventSummary = {
  work_id: number;
  title: string;
  /** Which project it belongs to. Carried so an office-wide activity list can
   *  say where each item came from instead of handing it over as if it were
   *  the reader's. */
  project: string | null;
  kind: WorkEventKind;
  text: string;
  author: string | null;
  at: string;
};

/**
 * Trail events written by anyone else since a moment in time — the "what
 * happened while you were out" half of a briefing. Without a watermark there
 * is no such question, so an absent one returns nothing rather than the whole
 * trail.
 */
export function recentEvents(
  db: Database,
  opts: {
    project?: string | null;
    since?: string | null;
    /**
     * The caller has no visit of its own to measure from — a fresh agent. It
     * is given the most recent events instead of nothing, because an empty
     * answer here is exactly what sends a stranger hunting the machine for
     * changes it never made. With no project named the result is the whole
     * office's activity, each item labelled with where it came from; the
     * briefing asks only with a project.
     */
    latest?: boolean;
    excludeAuthor?: string | null;
    limit?: number;
  } = {},
): WorkEventSummary[] {
  const since = opts.since?.trim();
  // No watermark and no request for the recent trail: there is no question to
  // answer, so answer nothing rather than the whole log.
  if (!since && !opts.latest) return [];
  const limit = clampLimit(opts.limit, 10, 200);
  const where: string[] = [];
  const params: (string | number)[] = [];
  if (since) {
    where.push("e.created_at > ?");
    params.push(since);
  }
  if (opts.project) {
    const matches = scopeProjects(opts.project);
    if (!matches.length) return [];
    where.push(`w.project IN (${matches.map(() => "?").join(",")})`);
    params.push(...matches);
  }
  if (opts.excludeAuthor) {
    // An unattributed event could be anyone's, including the caller's, so it
    // is shown rather than hidden.
    where.push("(e.author IS NULL OR e.author <> ?)");
    params.push(opts.excludeAuthor);
  }
  const clause = where.length ? `WHERE ${where.join(" AND ")}` : "";
  const rows = db
    .query(
      `SELECT e.work_id, w.title, w.project, e.kind, e.text, e.author, e.created_at
       FROM work_events e JOIN work w ON w.id = e.work_id
       ${clause}
       ORDER BY e.created_at DESC, e.id DESC
       LIMIT ?`,
    )
    .all(...params, limit) as {
    work_id: number;
    title: string;
    project: string | null;
    kind: WorkEventKind;
    text: string;
    author: string | null;
    created_at: string;
  }[];
  return rows.map((row) => ({
    work_id: row.work_id,
    title: row.title,
    project: row.project,
    kind: row.kind,
    text: row.text,
    author: row.author,
    at: row.created_at,
  }));
}

export function openWorkCount(db: Database): number {
  const row = db
    .query(
      `SELECT COUNT(*) AS n FROM work w
       WHERE NOT EXISTS (
         SELECT 1 FROM work_events e WHERE e.work_id = w.id AND e.kind = 'close'
       )`,
    )
    .get() as { n: number };
  return row.n;
}

export function workCount(db: Database): number {
  const row = db.query("SELECT COUNT(*) AS n FROM work").get() as { n: number };
  return row.n;
}

/**
 * Work filed with no project, open or closed: reachable only by asking for
 * the unclaimed. This is the count of handoffs that a project-scoped read
 * cannot find, which is exactly what makes them worth counting out loud.
 */
export function unclaimedWorkCount(db: Database): number {
  const row = db.query("SELECT COUNT(*) AS n FROM work WHERE project IS NULL").get() as {
    n: number;
  };
  return row.n;
}

/** Characters of trail currently stored (titles + event text). */
export function logChars(db: Database): number {
  const row = db
    .query(
      `SELECT
         (SELECT COALESCE(SUM(LENGTH(title)), 0) FROM work) +
         (SELECT COALESCE(SUM(LENGTH(text)), 0) FROM work_events) AS n`,
    )
    .get() as { n: number };
  return row.n;
}

/**
 * Keep the trail under a size cap by dropping the oldest *closed* work.
 * Open work is the handoff and is never pruned.
 */
export function pruneLog(db: Database, cap = logCap()): number {
  let chars = logChars(db);
  if (chars <= cap) return 0;
  const doomed = db
    .query(
      `SELECT w.id,
              LENGTH(w.title) + COALESCE(
                (SELECT SUM(LENGTH(e.text)) FROM work_events e WHERE e.work_id = w.id), 0
              ) AS size
       FROM work w
       WHERE EXISTS (SELECT 1 FROM work_events e WHERE e.work_id = w.id AND e.kind = 'close')
       ORDER BY w.created_at ASC, w.id ASC`,
    )
    .all() as { id: number; size: number }[];
  let removed = 0;
  for (const row of doomed) {
    if (chars <= cap) break;
    db.query("DELETE FROM work WHERE id = ?").run(row.id);
    chars -= row.size;
    removed += 1;
  }
  return removed;
}
